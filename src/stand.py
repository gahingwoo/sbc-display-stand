"""Parametric display stand model (build123d).

Entry points:
  build_test_plate()   - small plate with the enabled boards' mounts, for a
                         test print of the bosses and inserts.
  build_display_case() - frame (holds the touch display) + back plate (holds
                         the boards), unsplit and split into bed-sized halves.
  build_stand()        - the stand. Raises until its dimensions are filled in.

Coordinates of the display case: FRONT view, landscape, origin at the cover
glass's lower-left corner, X right, Y up, Z towards the viewer. The frame's
back face is z = 0; the back plate sits behind it (z < 0) in the assembly.

Print orientations (no supports, no overhangs):
  test plate  - flat, bosses up.
  frame       - back face down, glass recess up.
  back plate  - inner face down, slot collars and rib up.
"""

import math
from math import cos, radians

from build123d import (Align, Box, Compound, Cone, Cylinder, Face, Line, Pos, RectangleRounded, Rot,
                       ThreePointArc, Vector, Wire, extrude, sweep)

import boards as B
import params as P

_A = (Align.MIN, Align.MIN, Align.MIN)


def board_hole_d(board=None):
    """Board-mount hole diameter: insert hole or SCREW clearance (HOLE_MODE).
    Every board uses the same SCREW, so `board` is only kept for callers."""
    if P.HOLE_MODE == "insert":
        return P.INSERT_HOLE_D
    if P.HOLE_MODE == "through":
        return P.SCREW_CLEAR_D
    raise ValueError(f"params.HOLE_MODE must be 'insert' or 'through', got {P.HOLE_MODE!r}")


def test_plate_size(boards=None):
    boards = boards if boards is not None else B.ENABLED_BOARDS
    for b in boards:
        b.check()
    w = max(b.outline[0] for b in boards) + 2 * P.WALL
    h = max(b.outline[1] for b in boards) + 2 * P.WALL
    return w, h


def boss_d(hole_d):
    """Boss outer diameter: insert hole plus one WALL on each side."""
    return hole_d + 2 * P.WALL


def add_board_mounts(plate, holes, t):
    """Add board mounting features to `plate` (top face at z = t).

    holes: [(board, x, y)], shared holes already removed.
    HOLE_MODE "insert": a boss BOSS_H tall on the plate's top face, with a blind
      insert hole from the boss top down to the plate surface (BOSS_H deep).
    HOLE_MODE "through": a clearance hole through the plate, no boss.
    """
    for b, x, y in holes:
        d = board_hole_d(b)
        if P.HOLE_MODE == "insert":
            plate += Pos(x, y, t) * Cylinder(boss_d(d) / 2, P.BOSS_H, align=(Align.CENTER, Align.CENTER, Align.MIN))
            plate -= Pos(x, y, t) * Cylinder(d / 2, P.BOSS_H + 1, align=(Align.CENTER, Align.CENTER, Align.MIN))
        else:
            # Cylinder is centred on its origin; make it taller than the plate.
            plate -= Pos(x, y, t / 2) * Cylinder(d / 2, t * 3)
    return plate


def build_test_plate(boards=None):
    """Plate with the mounts of every enabled board.

    Returns (part, notes). `notes` lists things the plate does not cover yet.
    """
    boards = boards if boards is not None else B.ENABLED_BOARDS
    if not boards:
        raise ValueError("boards.ENABLED_BOARDS is empty")
    w, h = test_plate_size(boards)
    t = P.PLATE_T
    plate = Box(w, h, t, align=_A)
    plate = add_board_mounts(plate, B.unique_holes(boards, w, h), t)

    notes = []
    if P.HOLE_MODE == "through":
        notes.append(f"Board mounts: {P.SCREW_CLEAR_D} mm holes for M2.5 brass standoffs ({P.STANDOFF_H} mm), "
                     "screwed from the plate's other side.")
    plate.label = "back_plate_test"
    return plate, notes


# ---------------------------------------------------------------------------
# Display case
# ---------------------------------------------------------------------------
def _box(x0, y0, x1, y1, z0, z1):
    return Pos(x0, y0, z0) * Box(x1 - x0, y1 - y0, z1 - z0, align=_A)


def _rbox(x0, y0, x1, y1, r, z0, z1):
    sketch = Pos((x0 + x1) / 2, (y0 + y1) / 2, z0) * RectangleRounded(x1 - x0, y1 - y0, r)
    return extrude(sketch, amount=z1 - z0)


def _grow(rect, d):
    x0, y0, x1, y1 = rect
    return (x0 - d, y0 - d, x1 + d, y1 + d)


def to_back(x):
    """Front-view X <-> back-view X (the back plate is seen from behind)."""
    return P.COVER_W - x


def case_layout(boards=None):
    """Every derived number of the display case, in one dict (front coords)."""
    boards = boards if boards is not None else B.ENABLED_BOARDS
    problems = P.check_display_stack()
    if problems:
        raise ValueError("Display drawing values disagree: " + "; ".join(problems))
    if P.GLASS_CLEARANCE < P.COVER_TOL / 2:
        raise ValueError(f"GLASS_CLEARANCE {P.GLASS_CLEARANCE} < cover tolerance {P.COVER_TOL / 2} per side")

    fit = P.FIT_CLEARANCE or 0.0
    adhesive = P.ADHESIVE_T or 0.0
    gc = P.GLASS_CLEARANCE
    lip = gc + P.WALL  # outer edge: recess wall + one WALL
    L = {}
    L["outline"] = (-lip, -lip, P.COVER_W + lip, P.COVER_H + lip)
    L["outline_r"] = P.COVER_R + lip
    L["recess"] = (-gc, -gc, P.COVER_W + gc, P.COVER_H + gc)
    L["recess_r"] = P.COVER_R + gc
    # Stack under the cover glass at max material: SCA + sensor + OCA + LCM.
    L["below_cover_max"] = P.STACK_T + P.STACK_TOL - P.COVER_T
    L["z_ledge"] = P.GAP_BEHIND_LCM + L["below_cover_max"]
    L["recess_depth"] = P.COVER_T + adhesive
    L["z_top"] = L["z_ledge"] + L["recess_depth"]
    sensor = (P.SENSOR_X, P.SENSOR_Y, P.SENSOR_X + P.SENSOR_W, P.SENSOR_Y + P.SENSOR_H)
    lcm = (P.LCM_X, P.LCM_Y, P.LCM_X + P.LCM_W, P.LCM_Y + P.LCM_H)
    L["pocket_sensor"] = _grow(sensor, P.SENSOR_TOL / 2 + fit)
    L["pocket_lcm"] = _grow(lcm, P.LCM_TOL / 2 + fit)

    # Boards: placed in back-view coords on the cover-sized area (centred),
    # converted to front coords.
    hole_d = {b.name: board_hole_d(b) for b in boards}
    L["board_holes"] = [(b, to_back(x), y) for b, x, y in B.unique_holes(boards, P.COVER_W, P.COVER_H)]
    gw = max(b.outline[0] for b in boards)
    L["board_x"] = (P.COVER_W / 2 - gw / 2, P.COVER_W / 2 + gw / 2)  # symmetric

    # Splits. Frame: cover centre. Back plate: one WALL past the board group's
    # left edge (front view), so every board sits on one back-plate half.
    L["split_frame"] = P.COVER_W / 2
    L["split_back"] = L["board_x"][0] - P.WALL

    # Frame screws (insert in frame boss, clearance hole in back plate):
    # the 4 sensor-pocket corners, plus top and bottom screws that tie the
    # staggered halves together.
    sb = boss_d(P.INSERT_HOLE_D)
    px0, py0, px1, py1 = L["pocket_sensor"]
    xb, xf = L["split_back"], L["split_frame"]
    lo, hi = min(xb, xf), max(xb, xf)
    # X: corners a quarter hole diameter inside the sensor pocket's ends (so
    # no hole axis lies on a wall plane: OCC makes an invalid solid when the
    # drill-point apex touches one), plus the joint screws.
    # Y: OUTSIDE the LCM's worst-case back projection (= the LCM pocket, since
    # the LCM can sit anywhere in it), with LCM_BOSS_CLEARANCE to spare.
    k = P.INSERT_HOLE_D / 4
    xs = [px0 + k, lo - sb, (lo + hi) / 2, hi + sb, px1 - k]
    _, ly0, _, ly1 = L["pocket_lcm"]
    yb = ly0 - sb / 2 - P.LCM_BOSS_CLEARANCE
    yt = ly1 + sb / 2 + P.LCM_BOSS_CLEARANCE
    L["frame_screws"] = [(x, y) for x in xs for y in (yb, yt)]
    L["frame_boss_d"] = sb

    # FPC slots in the back plate (front coords). Width = FPC width +
    # FPC_SLOT_MARGIN per side. Plan corners and both mouth edges are rounded
    # with FPC_MIN_BEND_R, so the plate is thickened to 2 R by a collar there.
    R, mg = P.FPC_MIN_BEND_R, P.FPC_SLOT_MARGIN
    zx0, zy0, zx1, zy1 = P.LCM_FPC_ZONE
    L["slots"] = {
        # LCM FPC: over the "LCM 座子" zone; stops at the LCM pocket wall,
        # beyond which the frame wall sits on the plate
        "lcm": (zx0 - mg, zy0 - mg, min(zx1 + mg, L["pocket_lcm"][2]), zy1 + mg),
        # touch FPC: drops behind the LCM's bottom edge, next to the frame wall;
        # 2 R + margins long so both mouth rounds fit
        "touch": (P.TOUCH_FPC_X[0] - mg, py0, P.TOUCH_FPC_X[1] + mg, py0 + 2 * R + 2 * mg),
    }
    L["slot_t"] = max(P.PLATE_T, 2 * R)
    L["collar_w"] = R + P.WALL
    L["collars"] = {k: _grow(v, L["collar_w"]) for k, v in L["slots"].items()}

    # Long edges: add bosses until neighbouring screws are <= LONG_EDGE_MAX_SPAN
    # apart. A spot is blocked if the frame boss would sit over an FPC slot or
    # the screw head (back plate outer face) would sit on a slot collar.
    head_r = P.SCREW_HEAD_D / 2

    def blocked(x, y):
        return any(_rect_dist(x, y, L["slots"][k]) < sb / 2 or _rect_dist(x, y, L["collars"][k]) < head_r
                   for k in L["slots"])

    for y in (yb, yt):
        while True:
            row = sorted(x for x, yy in L["frame_screws"] if yy == y)
            g, a, b = max((b - a, a, b) for a, b in zip(row, row[1:]))
            if g <= P.LONG_EDGE_MAX_SPAN:
                break
            mid, found = (a + b) / 2, None
            for i in range(int((b - a) / 0.2)):
                for x in (mid - i * 0.1, mid + i * 0.1):
                    if max(x - a, b - x) <= P.LONG_EDGE_MAX_SPAN and not blocked(x, y):
                        found = x
                        break
                if found is not None:
                    break
            if found is None:
                raise AssertionError(f"long edge y={y:.2f}: no free boss spot between x {a:.2f} and {b:.2f}")
            L["frame_screws"].append((found, y))

    # Short edges: try one boss at mid-height, outside the LCM projection.
    # Where none fits (check_frame_bosses fails), the back plate gets a rib.
    lx0, _, lx1, _ = L["pocket_lcm"]
    L["short_edges"] = {}
    for side, x in (("left", lx0 - sb / 2 - P.LCM_BOSS_CLEARANCE),
                    ("right", lx1 + sb / 2 + P.LCM_BOSS_CLEARANCE)):
        trial = dict(L, frame_screws=[(x, P.COVER_H / 2)])
        try:
            check_frame_bosses(trial)
            L["frame_screws"].append((x, P.COVER_H / 2))
            L["short_edges"][side] = ("boss", x)
        except AssertionError as e:
            L["short_edges"][side] = ("rib", str(e).splitlines()[-1].strip())
    ox0, oy0, ox1, oy1 = L["outline"]
    r = L["outline_r"]
    L["ribs"] = []  # (x0, y0, x1, y1) front coords, on the back plate's outer face
    for side, (kind, _) in L["short_edges"].items():
        if kind == "rib":
            x0 = ox0 if side == "left" else ox1 - P.RIB_W
            L["ribs"].append((x0, oy0 + r, x0 + P.RIB_W, oy1 - r))

    # Features that a split line must not cross: (name, x, radius)
    feats = [(f"{b.name} mount", x, board_mount_r()) for b, x, y in L["board_holes"]]
    feats += [("frame screw boss", x, sb / 2) for x, y in L["frame_screws"]]
    feats += [("rib", (a + c) / 2, (c - a) / 2) for a, b, c, d in L["ribs"]]
    feats += [(f"{k} FPC slot + collar", (a + c) / 2, (c - a) / 2) for k, (a, b, c, d) in L["collars"].items()]
    feats += [("vent", x, r) for x, r in L.get("vents_x", [])]  # vents not modelled yet
    L["split_features"] = feats
    check_splits(L)
    check_frame_bosses(L)
    check_fpc_slots(L)
    L["standoff_warnings"] = check_standoffs(L, boards)
    L["edge_spans"] = edge_spans(L)
    return L


def edge_spans(L):
    """Largest distance between neighbouring frame screws along each back
    plate edge: the longest stretch where the plate edge is not held down."""
    pts = L["frame_screws"]
    xs = sorted(x for x, _ in pts)
    ys = sorted(y for _, y in pts)
    groups = {
        "bottom": sorted(x for x, y in pts if y == ys[0]),
        "top": sorted(x for x, y in pts if y == ys[-1]),
        "left": sorted(y for x, y in pts if x <= xs[0] + L["frame_boss_d"]),
        "right": sorted(y for x, y in pts if x >= xs[-1] - L["frame_boss_d"]),
    }
    return {k: (v, max(b - a for a, b in zip(v, v[1:]))) for k, v in groups.items()}


def _overlap(a, b):
    """Do two (x0, y0, x1, y1) rectangles overlap (touching does not count)?"""
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def check_fpc_slots(L):
    """Assert the FPC slots are buildable and nothing sits in their way:
    - ribs do not overlap LCM_FPC_ZONE or any slot (plan view);
    - each slot is at least 2 R in both directions (plan corners radius R);
    - each slot's mouth round (slot grown by R) stays inside the plate and
      clear of every frame screw head;
    - no frame boss sits over a slot (it would block the FPC in the frame)."""
    R = P.FPC_MIN_BEND_R
    head_r = P.SCREW_HEAD_D / 2
    bad = []
    for rib in L["ribs"]:
        if _overlap(rib, P.LCM_FPC_ZONE):
            bad.append(f"rib {rib} overlaps LCM_FPC_ZONE")
        for k, s in L["slots"].items():
            if _overlap(rib, s):
                bad.append(f"rib {rib} overlaps {k} FPC slot")
    ox0, oy0, ox1, oy1 = L["outline"]
    for k, s in L["slots"].items():
        if min(s[2] - s[0], s[3] - s[1]) < 2 * R - 1e-9:
            bad.append(f"{k} slot {s} smaller than 2 R = {2 * R}")
        g = _grow(s, R)
        if g[0] < ox0 or g[1] < oy0 or g[2] > ox1 or g[3] > oy1:
            bad.append(f"{k} slot mouth round {g} leaves the plate outline")
        for x, y in L["frame_screws"]:
            if _rect_dist(x, y, g) < head_r - 1e-9:
                bad.append(f"{k} slot mouth round hits screw head at ({x:.2f}, {y:.2f})")
            if _rect_dist(x, y, s) < L["frame_boss_d"] / 2 - 1e-9:
                bad.append(f"frame boss at ({x:.2f}, {y:.2f}) over the {k} FPC slot")
    if bad:
        raise AssertionError("FPC slot check:\n  " + "\n  ".join(bad))


def _front_rect(board, rect, boards):
    """Board-coords rect -> front coords on the back plate (board seen from behind)."""
    ox, oy = B.group_placement(board, boards, P.COVER_W, P.COVER_H)
    x0, y0, x1, y1 = rect
    return (to_back(ox + x1), oy + y0, to_back(ox + x0), oy + y1)


def standoff_corner_d():
    """Across-corners width of the hex standoff."""
    return P.STANDOFF_HEX_AF / math.cos(math.radians(30))


def board_mount_r():
    """Plan radius of a board mount on the back plate's outer face."""
    if P.HOLE_MODE == "insert":
        return boss_d(P.INSERT_HOLE_D) / 2
    return max(P.SCREW_CLEAR_D, standoff_corner_d()) / 2


def standoff_h_min(L, boards=None):
    """Minimum standoff length from the FFC bend (see params.STANDOFF_H):
    collar top above the outer face + FPC_MIN_BEND_R + connector height.
    Returns (value, [(board, connector, need)])."""
    boards = boards if boards is not None else B.ENABLED_BOARDS
    collar = L["slot_t"] - P.PLATE_T
    rows = []
    for b in boards:
        for con in (b.connectors or ()):
            if con.side == "bottom" and con.height is not None:
                rows.append((b.name, con.name, collar + P.FPC_MIN_BEND_R + con.height))
    return (max(r[2] for r in rows) if rows else None), rows


def check_standoffs(L, boards=None):
    """Assert: hex standoff fits each board's mounting-hole keep-out;
    STANDOFF_H >= the FFC-bend minimum and is a common length; the screw
    heads inside (through mode) clear the LCM worst case and the frame
    bosses. Returns warnings for boards whose keep-out is unknown."""
    boards = boards if boards is not None else B.ENABLED_BOARDS
    bad, warn = [], []
    cd = standoff_corner_d()
    for b in boards:
        if b.keepout_d is None:
            warn.append(f"{b.name}: mounting-hole keep-out unknown, standoff ({cd:.3f} across corners) not checked")
        elif cd > b.keepout_d + 1e-9:
            bad.append(f"{b.name}: standoff {cd:.3f} across corners > PCB keep-out {b.keepout_d:.3f}")
    hmin, _ = standoff_h_min(L, boards)
    if P.STANDOFF_H is None:
        bad.append("STANDOFF_H is None")
    else:
        if hmin is not None and P.STANDOFF_H < hmin - 1e-9:
            bad.append(f"STANDOFF_H {P.STANDOFF_H} < FFC-bend minimum {hmin:.2f}")
        if P.STANDOFF_H not in P.STANDOFF_COMMON_H:
            bad.append(f"STANDOFF_H {P.STANDOFF_H} is not a common length {P.STANDOFF_COMMON_H}")
    if P.HOLE_MODE == "through":
        lcm_low = L["z_ledge"] + P.COVER_T - (P.STACK_T + P.STACK_TOL)  # above the plate's inner face
        gap = lcm_low - P.SCREW_HEAD_K
        L["head_lcm_gap"] = gap
        if gap < P.LCM_BOSS_CLEARANCE - 1e-9:
            bad.append(f"board screw heads inside: {gap:.2f} mm to the LCM < {P.LCM_BOSS_CLEARANCE}")
        hr = P.SCREW_HEAD_D / 2
        for bb, x, y in L["board_holes"]:
            if _rect_dist(x, y, L["pocket_lcm"]) > 0 or any(
                    _rect_dist(x, y, (fx, fy, fx, fy)) < hr + L["frame_boss_d"] / 2 for fx, fy in L["frame_screws"]):
                bad.append(f"board screw head at ({x:.2f}, {y:.2f}) outside the frame pocket or on a frame boss")
    if bad:
        raise AssertionError("Standoff check:\n  " + "\n  ".join(bad))
    return warn


_ENTRY = {"+x": (1, 0), "-x": (-1, 0), "+y": (0, 1), "-y": (0, -1)}


def _band_hits(p0, p1, hw, circles, rects, step=0.25):
    hits = {}
    n = max(2, int(math.hypot(p1[0] - p0[0], p1[1] - p0[1]) / step))
    for i in range(n + 1):
        px = p0[0] + (p1[0] - p0[0]) * i / n
        py = p0[1] + (p1[1] - p0[1]) * i / n
        for name, cx, cy, r in circles:
            if math.hypot(px - cx, py - cy) < r + hw - 1e-9:
                hits[f"{name} at ({cx:.2f}, {cy:.2f})"] = 1
        for name, r in rects:
            if _rect_dist(px, py, r) < hw - 1e-9:
                hits[name] = 1
    return list(hits)


def board_connector_report(L, boards=None):
    """Check every enabled board's display connectors.

    (1) no standoff under a bottom-side connector (plan view);
    (2) the FFC path is clear: slot centre -> approach point just outside the
        board edge on the connector's entry side -> connector centre, as a band
        as wide as the mating FFC (datasheet) or else the connector's long side. Obstacles: standoffs (full
        height), frame screw heads, ribs and the other slot's collar
        (conservative: the FFC runs higher than those).
    Returns (problems, warnings, ok). Boards without connector data are
    warnings: the panel is 31-pin and e.g. a Raspberry Pi needs an adapter."""
    boards = boards if boards is not None else B.ENABLED_BOARDS
    head_r = P.SCREW_HEAD_D / 2
    mr = board_mount_r()
    problems, warnings, ok = [], [], []
    mounts = [(x, y) for bb, x, y in L["board_holes"]]
    for b in boards:
        if b.connectors is None:
            warnings.append(f"{b.name}: DSI/touch connector positions unknown (TODO in boards.py); the 31-pin "
                            f"panel needs an adapter board for it, path not checked")
            continue
        ox, oy = B.group_placement(b, boards, P.COVER_W, P.COVER_H)
        bw, bh = b.outline
        for con in b.connectors:
            rect = _front_rect(b, con.rect, boards)
            if con.side == "bottom":
                for x, y in mounts:
                    d = _rect_dist(x, y, rect)
                    if d < mr - 1e-9:
                        problems.append(f"{b.name} {con.name}: standoff at ({x:.2f}, {y:.2f}) overlaps the "
                                        f"bottom-side connector by {mr - d:.2f} mm")
            slot_key = "lcm" if con.kind == "dsi" else "touch"
            s = L["slots"][slot_key]
            p0 = ((s[0] + s[2]) / 2, (s[1] + s[3]) / 2)
            cx0, cy0, cx1, cy1 = con.rect
            hw = (con.ffc_w if con.ffc_w else max(cx1 - cx0, cy1 - cy0)) / 2
            # approach point (board coords): connector centre pushed out past the
            # board edge on the entry side by half the band width
            ccx, ccy = (cx0 + cx1) / 2, (cy0 + cy1) / 2
            dx, dy = _ENTRY[con.entry]
            ax = ccx if dx == 0 else (bw + hw if dx > 0 else -hw)
            ay = ccy if dy == 0 else (bh + hw if dy > 0 else -hw)
            pa = (to_back(ox + ax), oy + ay)
            pc = (to_back(ox + ccx), oy + ccy)
            circles = [("standoff", x, y, mr) for x, y in mounts]
            circles += [("frame screw head", x, y, head_r) for x, y in L["frame_screws"]]
            rects = [("rib", r) for r in L["ribs"]]
            rects += [(f"{k} slot collar", c) for k, c in L["collars"].items() if k != slot_key]
            hits = _band_hits(p0, pa, hw, circles, rects) + _band_hits(pa, pc, hw, circles, rects)
            length = math.hypot(pa[0] - p0[0], pa[1] - p0[1]) + math.hypot(pc[0] - pa[0], pc[1] - pa[1])
            what = (f"{b.name} {con.name} ({con.kind}, entry {con.entry}): {slot_key} slot "
                    f"({p0[0]:.1f}, {p0[1]:.1f}) -> ({pa[0]:.1f}, {pa[1]:.1f}) -> connector "
                    f"({pc[0]:.1f}, {pc[1]:.1f}), {2 * hw:.1f} wide, {length:.1f} mm")
            if hits:
                problems.append(what + ", blocked by: " + "; ".join(sorted(set(hits))))
            else:
                ok.append(what + ", clear")
            L.setdefault("ffc_paths", []).append((b.name, con.name, [p0, pa, pc], hw, not hits))
    return problems, warnings, ok


def check_board_connectors(L, boards=None):
    """Assert version of board_connector_report() (warnings do not fail)."""
    problems, _, _ = board_connector_report(L, boards)
    if problems:
        raise AssertionError("Board connector check:\n  " + "\n  ".join(problems))


def _rect_dist(x, y, rect):
    """Distance from point (x, y) to an axis-aligned rectangle (0 inside)."""
    x0, y0, x1, y1 = rect
    dx = max(x0 - x, 0, x - x1)
    dy = max(y0 - y, 0, y - y1)
    return (dx * dx + dy * dy) ** 0.5


def check_frame_bosses(L):
    """Assert every frame boss clears the LCM and the sensor glass by at least
    LCM_BOSS_CLEARANCE in the worst tolerance case, and stays inside the frame.

    A boss passes a body if it is laterally outside the body's worst-case back
    projection (its pocket) by the clearance, or else if the body's lowest
    possible underside is at least the clearance above the boss top.
    Worst case: no adhesive (glass lowest), thickest stack, body anywhere in
    its pocket.
    """
    c = P.LCM_BOSS_CLEARANCE
    r = L["frame_boss_d"] / 2
    boss_top = P.GAP_BEHIND_LCM
    cover_front_min = L["z_ledge"] + P.COVER_T  # adhesive >= 0
    bodies = {
        "LCM": (L["pocket_lcm"], cover_front_min - (P.STACK_T + P.STACK_TOL)),
        "sensor": (L["pocket_sensor"], cover_front_min - (P.TP_T + P.TP_TOL)),
    }
    bad, report = [], []
    ox0, oy0, ox1, oy1 = L["outline"]
    for x, y in L["frame_screws"]:
        for name, (rect, z_low) in bodies.items():
            lateral = _rect_dist(x, y, rect) - r
            vertical = z_low - boss_top
            ok = lateral >= c - 1e-9 or vertical >= c - 1e-9
            report.append((name, lateral, vertical))
            if not ok:
                bad.append(f"boss ({x:.2f}, {y:.2f}) vs {name}: lateral {lateral:.3f}, vertical {vertical:.3f} < {c}")
        # boss inside the frame outline, insert hole with >= WALL to the outside
        edge = min(x - ox0, ox1 - x, y - oy0, oy1 - y)
        if edge < r or edge - P.INSERT_HOLE_D / 2 < P.WALL - 1e-9:
            bad.append(f"boss ({x:.2f}, {y:.2f}) too close to the frame edge ({edge:.2f} mm from centre)")
    if bad:
        raise AssertionError("Frame boss clearance:\n  " + "\n  ".join(bad))
    L["boss_clearance"] = {
        name: min(max(lat, vert) for n, lat, vert in report if n == name) for name in bodies
    }


def check_splits(L):
    """Assert that no split line crosses a board hole, a boss or a vent."""
    bad = []
    for split_name in ("split_frame", "split_back"):
        x = L[split_name]
        for name, cx, r in L["split_features"]:
            if abs(x - cx) <= r:
                bad.append(f"{split_name} x={x:.2f} crosses {name} at x={cx:.2f} (r={r:.2f})")
    if bad:
        raise AssertionError("Split line crosses a feature:\n  " + "\n  ".join(bad))


def build_frame(L):
    """Frame in print orientation (= assembly position): back face on z = 0."""
    x0, y0, x1, y1 = L["outline"]
    frame = _rbox(x0, y0, x1, y1, L["outline_r"], 0, L["z_top"])
    rx0, ry0, rx1, ry1 = L["recess"]
    frame -= _rbox(rx0, ry0, rx1, ry1, L["recess_r"], L["z_ledge"], L["z_top"] + 1)
    for key in ("pocket_sensor", "pocket_lcm"):
        a, b, c, d = L[key]
        frame -= _box(a, b, c, d, -1, L["z_ledge"] + 0.5)
    hd = P.INSERT_HOLE_D
    for x, y in L["frame_screws"]:
        frame += Pos(x, y, 0) * Cylinder(L["frame_boss_d"] / 2, P.GAP_BEHIND_LCM,
                                         align=(Align.CENTER, Align.CENTER, Align.MIN))
    for x, y in L["frame_screws"]:
        # insert from the back face, INSERT_LENGTH + 1 deep (= BOSS_H), with a
        # 45-degree drill-point top so the hole ceiling is not a flat overhang
        tool = Pos(x, y, -1) * Cylinder(hd / 2, P.BOSS_H + 1, align=(Align.CENTER, Align.CENTER, Align.MIN))
        tool += Pos(x, y, P.BOSS_H) * Cone(hd / 2, 0, hd / 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
        frame -= tool
    frame.label = "frame"
    return frame


def build_back_plate(L):
    """Back plate in PRINT orientation, back-view coords: inner face on z = 0,
    collars and rib up. Use back_plate_to_assembly() to place it behind the frame."""
    x0, y0, x1, y1 = L["outline"]
    t = P.PLATE_T
    plate = _rbox(to_back(x1), y0, to_back(x0), y1, L["outline_r"], 0, t)
    for x, y in L["frame_screws"]:
        plate -= Pos(to_back(x), y, t / 2) * Cylinder(P.SCREW_CLEAR_D / 2, t * 3)
    for x0, y0, x1, y1 in L["ribs"]:
        plate += _box(to_back(x1), y0, to_back(x0), y1, t, t + P.RIB_H)
    # FPC slot collars (outer face, up in print), clipped to the plate outline
    # and kept clear of the frame screw heads
    R, T = P.FPC_MIN_BEND_R, L["slot_t"]
    ox0, oy0, ox1, oy1 = L["outline"]  # (the rib loop above reuses x0..y1)
    outline = _rbox(to_back(ox1), oy0, to_back(ox0), oy1, L["outline_r"], t, T)
    for k, (a, b, c, d) in L["collars"].items():
        collar = _rbox(to_back(c), b, to_back(a), d, L["collar_w"] + R, t, T) & outline
        for x, y in L["frame_screws"]:
            collar -= Pos(to_back(x), y, t) * Cylinder(P.SCREW_HEAD_D / 2, T,
                                                       align=(Align.CENTER, Align.CENTER, Align.MIN))
        plate += collar
    for k, (a, b, c, d) in L["slots"].items():
        plate -= _slot_cutter((to_back(c), b, to_back(a), d), R, T)
    plate = add_board_mounts(plate, [(b, to_back(x), y) for b, x, y in L["board_holes"]], t)
    plate.label = "back_plate"
    return plate


def _slot_cutter(rect, R, T, d=0.5):
    """Through-slot with plan corners R and rounded mouths, as a cutting tool.

    Cross-section across the slot wall (h outward from the wall, z up, print
    orientation): top mouth = quarter round R; bottom (bed-side) mouth = R
    round down to 45 degrees, then a 45-degree line to the bed, so no face
    overhangs more than 45 degrees. Needs a plate (+ collar) of T >= 2 R."""
    x0, y0, x1, y1 = rect
    sk = Pos((x0 + x1) / 2, (y0 + y1) / 2, 0) * RectangleRounded(x1 - x0, y1 - y0, R)
    path = sk.wires()[0]
    p0, t0 = path.position_at(0), path.tangent_at(0)
    n = t0.cross(Vector(0, 0, 1)).normalized()
    c = Vector((x0 + x1) / 2, (y0 + y1) / 2, 0)
    if (p0 + n * 0.5 - c).length < (p0 - c).length:
        n = -n  # point away from the slot centre
    z = Vector(0, 0, 1)

    def p3(h, zz):
        return p0 + n * h + z * zz

    def on(cx, cz, ang):
        return (cx + R * math.cos(math.radians(ang)), cz + R * math.sin(math.radians(ang)))

    c225 = on(R, R, 225)
    hb = c225[0] + c225[1]  # where the 45-degree line meets the bed
    edges = [Line(p3(-d, -d), p3(hb + d, -d)), Line(p3(hb + d, -d), p3(*c225)),
             ThreePointArc(p3(*c225), p3(*on(R, R, 202.5)), p3(0, R))]
    if T - 2 * R > 1e-9:
        edges.append(Line(p3(0, R), p3(0, T - R)))
    edges += [ThreePointArc(p3(0, T - R), p3(*on(R, T - R, 135)), p3(R, T)),
              Line(p3(R, T), p3(R, T + d)), Line(p3(R, T + d), p3(-d, T + d)),
              Line(p3(-d, T + d), p3(-d, -d))]
    return _rbox(x0, y0, x1, y1, R, -1, T + 1) + sweep(Face(Wire(edges)), path=path)


def back_plate_to_assembly(part):
    """Print orientation -> assembly: mirror X about the cover centre, flip Z."""
    c = P.COVER_W / 2
    return Pos(c, 0, 0) * Rot(0, 180, 0) * Pos(-c, 0, 0) * part


def build_display_dummy(L):
    """Nominal glass stack, for the assembly and interference checks only."""
    z = L["z_ledge"] + (P.ADHESIVE_T or 0.0)
    cover = _rbox(0, 0, P.COVER_W, P.COVER_H, P.COVER_R, z, z + P.COVER_T)
    zs = z - P.SCA_T
    sensor = _box(P.SENSOR_X, P.SENSOR_Y, P.SENSOR_X + P.SENSOR_W, P.SENSOR_Y + P.SENSOR_H, zs - P.SENSOR_T, zs)
    zl = zs - P.SENSOR_T - P.OCA_T
    lcm = _box(P.LCM_X, P.LCM_Y, P.LCM_X + P.LCM_W, P.LCM_Y + P.LCM_H, zl - P.LCM_T, zl)
    for p, n in ((cover, "cover_glass"), (sensor, "touch_sensor"), (lcm, "lcm")):
        p.label = n
    return [cover, sensor, lcm]


def split_x(part, x, names):
    """Cut `part` at X = x into (left, right)."""
    bb = part.bounding_box()
    big = 10
    left = part & _box(bb.min.X - big, bb.min.Y - big, x, bb.max.Y + big, bb.min.Z - big, bb.max.Z + big)
    right = part & _box(x, bb.min.Y - big, bb.max.X + big, bb.max.Y + big, bb.min.Z - big, bb.max.Z + big)
    left.label, right.label = names
    return left, right


def build_display_case(boards=None):
    """Returns dict with layout, unsplit parts, split parts, assembly, notes."""
    L = case_layout(boards)
    frame = build_frame(L)
    back = build_back_plate(L)
    frame_l, frame_r = split_x(frame, L["split_frame"], ("frame_left", "frame_right"))
    # back plate is in back-view coords: front-left half is back-view right.
    back_r, back_l = split_x(back, to_back(L["split_back"]), ("back_plate_right", "back_plate_left"))
    dummy = build_display_dummy(L)
    back_asm = back_plate_to_assembly(back)
    back_asm.label = "back_plate"
    assembly = Compound(label="display_case_assembly", children=[frame, back_asm, *dummy])

    notes = []
    if P.FIT_CLEARANCE is None:
        notes.append("FIT_CLEARANCE is None: sensor/LCM pocket = drawing max-material size, no print clearance.")
    if P.ADHESIVE_T is None:
        notes.append("ADHESIVE_T is None: recess depth = glass only; the glass stands proud by the adhesive thickness.")
    notes.append(f"FPC slots use FPC_MIN_BEND_R = {P.FPC_MIN_BEND_R} mm (ASSUMED, verify at assembly).")
    notes.append("Vents not cut yet (VENT_* are None).")
    return {
        "layout": L, "frame": frame, "back_plate": back,
        "split": [frame_l, frame_r, back_l, back_r],
        "assembly": assembly, "dummy": dummy, "back_asm": back_asm, "notes": notes,
    }


def build_corner_tests(clearances=None):
    """30 x 30 corner of the frame (glass recess + one insert boss), one part
    per clearance value. Returns [(clearance, part)]. Params are restored."""
    clearances = clearances if clearances is not None else P.CORNER_TEST_CLEARANCES
    saved = (P.FIT_CLEARANCE, P.GLASS_CLEARANCE)
    out = []
    try:
        for c in clearances:
            P.FIT_CLEARANCE = P.GLASS_CLEARANCE = c
            L = case_layout()
            frame = build_frame(L)
            x0, y0 = L["outline"][0], L["outline"][1]
            s = P.CORNER_TEST_SIZE
            part = frame & _box(x0, y0, x0 + s, y0 + s, -1, L["z_top"] + 1)
            bosses = [(x, y) for x, y in L["frame_screws"] if x0 < x < x0 + s and y0 < y < y0 + s]
            if len(bosses) != 1:
                raise AssertionError(f"corner test c={c}: expected 1 boss, got {len(bosses)}")
            part.label = f"corner_test_c{round(c * 100):03d}"
            out.append((c, part))
    finally:
        P.FIT_CLEARANCE, P.GLASS_CLEARANCE = saved
    return out


def build_strip_tests(clearances=None):
    """Thin strip across the glass's short edge: the frame's left end, full
    height (Y), only the glass-recess layer on a STRIP_TEST_BASE_T base.
    The glass rests on the base; both long-edge recess walls and the left
    wall with its corners are there. One part per GLASS_CLEARANCE value."""
    clearances = clearances if clearances is not None else P.STRIP_TEST_CLEARANCES
    out = []
    for c in clearances:
        lip = c + P.WALL
        x0, y0, x1, y1 = -lip, -lip, P.COVER_W + lip, P.COVER_H + lip
        base = P.STRIP_TEST_BASE_T
        depth = P.COVER_T + (P.ADHESIVE_T or 0.0)
        body = _rbox(x0, y0, x1, y1, P.COVER_R + lip, 0, base + depth)
        body -= _rbox(-c, -c, P.COVER_W + c, P.COVER_H + c, P.COVER_R + c, base, base + depth + 1)
        part = body & _box(x0, y0, x0 + P.STRIP_TEST_W, y1, -1, base + depth + 1)
        part.label = f"strip_test_c{round(c * 100):03d}"
        out.append((c, part))
    return out


def interference(parts_a, parts_b):
    """[(a, b, volume)] for every overlapping pair."""
    out = []
    for a in parts_a:
        for b in parts_b:
            v = (a & b).volume
            if v > 1e-3:
                out.append((a.label, b.label, v))
    return out


def build_stand():
    """Full stand. Stops with a clear error while dimensions are missing."""
    P.require(
        ADHESIVE_T=P.ADHESIVE_T,
        FPC_EXIT_X_FROM_RIGHT_BACK=P.FPC_EXIT_X_FROM_RIGHT_BACK,
        FPC_EXIT_W=P.FPC_EXIT_W,
        FPC_MIN_BEND_R=P.FPC_MIN_BEND_R,
        STANDOFF_H=P.STANDOFF_H,
        FOOT_DEPTH=P.FOOT_DEPTH,
        FOOT_W=P.FOOT_W,
        VENT_SLOT_W=P.VENT_SLOT_W,
        VENT_SLOT_L=P.VENT_SLOT_L,
        VENT_PITCH=P.VENT_PITCH,
    )
    raise NotImplementedError("Full stand geometry comes after the dimensions are confirmed.")


def tip_over_check():
    """Centre of mass vs footprint. Needs the mass and foot parameters."""
    P.require(
        MASS_DISPLAY=P.MASS_DISPLAY,
        MASS_BOARD=P.MASS_BOARD,
        MASS_STAND=P.MASS_STAND,
        COVER_H=P.COVER_H,
        FOOT_DEPTH=P.FOOT_DEPTH,
    )
    raise NotImplementedError


# ---------------------------------------------------------------------------
# Printability checks
# ---------------------------------------------------------------------------
def overhang_faces(part, max_deg=P.MAX_OVERHANG_DEG, bed_tol=1e-3):
    """Faces (not on the bed) whose normal points down more than allowed.

    A face is an overhang steeper than `max_deg` (measured from vertical)
    when its normal's Z component < -cos(max_deg). Normals are sampled at the
    face centre, so curved faces are approximated.
    """
    zmin = part.bounding_box().min.Z
    limit = -cos(radians(max_deg))
    bad = []
    for f in part.faces():
        if f.bounding_box().max.Z <= zmin + bed_tol:
            continue  # sits on the bed
        n = f.normal_at(f.center())
        if n.Z < limit - 1e-9:
            bad.append(f)
    return bad


def fits_bed(part):
    bb = part.bounding_box()
    w, d = sorted((bb.size.X, bb.size.Y))
    bw, bd = sorted((P.BED_W, P.BED_D))
    return w <= bw and d <= bd, (bb.size.X, bb.size.Y, bb.size.Z)
