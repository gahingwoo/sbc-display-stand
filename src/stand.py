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

from build123d import (Align, Box, Part, Circle, Compound, Cone, Cylinder, Face, Kind, Line, Plane, Polygon, Polyline,
                       Pos, RectangleRounded, Rot, ThreePointArc, Vector, Wire, extrude, make_face, offset, sweep)

import boards as B
import params as P

_A = (Align.MIN, Align.MIN, Align.MIN)


def board_hole_d(board=None):
    """Board-mount hole diameter: insert hole or SCREW clearance (HOLE_MODE).
    Every board uses the same SCREW, so `board` is only kept for callers."""
    if P.HOLE_MODE == "selftap":
        import board_mounts
        return board_mounts.hole_d()
    if P.HOLE_MODE == "insert":
        return P.INSERT_HOLE_D
    if P.HOLE_MODE == "through":
        return P.SCREW_CLEAR_D
    raise ValueError(f"params.HOLE_MODE must be 'selftap', 'insert' or 'through', got {P.HOLE_MODE!r}")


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
    if P.HOLE_MODE == "selftap":  # printed boss + pilot (board_mounts), no ribs on a test plate
        import board_mounts
        L = {"mounts": {"ribs": [], "rib_h": [], "bosses": [(x, y) for _, x, y in holes]}}
        return board_mounts.add_to_plate(plate, L, lambda v: v, t)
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
    if P.HOLE_MODE == "selftap":
        notes.append(f"Board mounts: printed bosses {P.BOSS_PRINT_D:g} x {P.STANDOFF_H:g}, self-tap pilot "
                     f"{P.SELF_TAP_HOLE:g} (as on the back plate).")
    plate.label = "back_plate_test"
    return plate, notes


# ---------------------------------------------------------------------------
# Display case
# ---------------------------------------------------------------------------
def _box(x0, y0, x1, y1, z0, z1):
    return Pos(x0, y0, z0) * Box(x1 - x0, y1 - y0, z1 - z0, align=_A)


def _pocket(x0, y0, x1, y1, z0, z1):
    """A rectangular pocket for a square-cornered part (LCM, sensor glass,
    FPC reliefs): a plain box. For CNC add _corner_reliefs() afterwards."""
    return _box(x0, y0, x1, y1, z0, z1)


def _corner_reliefs(rects, z0, z1):
    """CNC only: a "dog-bone" relief at each corner of each pocket rect, a
    CNC_TOOL_R cylinder centred CNC_TOOL_R / sqrt(2) out along the diagonal,
    so the cutter clears the corner and the square part still fits. Cut after
    the bosses, so a boss next to a corner can't fill it again."""
    if P.MANUFACTURE != "cnc":
        return None
    r = P.CNC_TOOL_R + 0.01
    k = P.CNC_TOOL_R / math.sqrt(2)
    cut = None
    for x0, y0, x1, y1 in rects:
        for cx, cy, sx, sy in ((x0, y0, -1, -1), (x1, y0, 1, -1), (x1, y1, 1, 1), (x0, y1, -1, 1)):
            c = Pos(cx + sx * k, cy + sy * k, z0) * Cylinder(r, z1 - z0, align=(Align.CENTER, Align.CENTER, Align.MIN))
            cut = c if cut is None else cut + c
    return cut


def cnc_concave_z_edges(part, axis=(0, 0, 1)):
    """Sharp concave edges along `axis` (two faces meeting at an inside,
    non-tangent corner): the corners a cutter on that axis can't reach."""
    from collections import defaultdict
    ax = Vector(*axis).normalized()
    owners, edges = defaultdict(list), {}
    for f in part.faces():
        for e in f.edges():
            edges.setdefault(hash(e), e)
            owners[hash(e)].append(f)
    out = []
    for h, e in edges.items():
        fs = owners[h]
        if len(fs) != 2 or e.geom_type.name != "LINE":
            continue
        d = e.end_point() - e.start_point()
        if d.length < 0.2 or abs(d.normalized().dot(ax)) < 0.999:
            continue
        mid = e.position_at(0.5)
        n0, n1 = fs[0].normal_at(mid), fs[1].normal_at(mid)
        if n0.dot(n1) > 0.995:
            continue
        if part.is_inside(mid - n0 * 0.05 + n1 * 0.05):
            out.append(e)
    return out


def cnc_round_inside(part, keep_clear=()):
    """MANUFACTURE cnc: round every sharp inside corner along Z to the cutter
    radius (CNC_TOOL_R). A rounding that would put material into a
    `keep_clear` solid (the glass stack) is skipped; those corners stay sharp
    and show in the DFM report."""
    if P.MANUFACTURE != "cnc":
        return part
    from build123d import fillet
    label = part.label

    def clear(p):
        return all((p & k).volume < 1e-6 for k in keep_clear)

    edges = cnc_concave_z_edges(part)
    if not edges:
        return part
    try:
        trial = fillet(edges, P.CNC_TOOL_R)
        if clear(trial):
            trial.label = label
            return trial
    except Exception:  # noqa: BLE001
        pass
    for e in edges:  # one at a time, keep what works and stays clear
        m = e.position_at(0.5)
        cur = [x for x in cnc_concave_z_edges(part) if (x.position_at(0.5) - m).length < 1e-3]
        if not cur:
            continue
        try:
            trial = fillet(cur, P.CNC_TOOL_R)
        except Exception:  # noqa: BLE001
            continue
        if clear(trial):
            part = trial
    part.label = label
    return part


def _opening(x0, y0, x1, y1, z0, z1):
    """A rectangular through opening that holds nothing square (clearance
    around a rounded feature). CNC: corners rounded to the cutter radius."""
    if P.MANUFACTURE != "cnc":
        return _box(x0, y0, x1, y1, z0, z1)
    return _rbox(x0, y0, x1, y1, P.CNC_TOOL_R + 0.01, z0, z1)


def _rbox(x0, y0, x1, y1, r, z0, z1):
    sketch = Pos((x0 + x1) / 2, (y0 + y1) / 2, z0) * RectangleRounded(x1 - x0, y1 - y0, r)
    return extrude(sketch, amount=z1 - z0)


def _grow(rect, d):
    x0, y0, x1, y1 = rect
    return (x0 - d, y0 - d, x1 + d, y1 + d)


def to_back(x):
    """Front-view X <-> back-view X (the back plate is seen from behind)."""
    return P.COVER_W - x


def case_layout(boards=None, thermal_check=True):
    """Every derived number of the display case, in one dict (front coords)."""
    boards = boards if boards is not None else B.ENABLED_BOARDS
    problems = P.check_display_stack()
    if problems:
        raise ValueError("Display drawing values disagree: " + "; ".join(problems))
    if P.GLASS_CLEARANCE < P.COVER_TOL / 2:
        raise ValueError(f"GLASS_CLEARANCE {P.GLASS_CLEARANCE} < cover tolerance {P.COVER_TOL / 2} per side")

    fit = P.FIT_CLEARANCE or 0.0
    adhesive = P.ADHESIVE_T or 0.0
    # Glass clearance per side. The PETG frame shrinks more than the glass
    # when cold; each side must keep room at T_MIN (glass centred), plus the
    # glass tolerance. Short edges (Y) use GLASS_CLEARANCE and are checked;
    # long edges (X) take whichever is larger.
    dcte = P.PRINT_CTE - P.GLASS_CTE
    shrink_x = dcte * (P.T_ASSEMBLY - P.T_MIN) * P.COVER_W / 2
    shrink_y = dcte * (P.T_ASSEMBLY - P.T_MIN) * P.COVER_H / 2
    gcy = P.GLASS_CLEARANCE
    gcx = max(gcy, shrink_x + P.COVER_TOL / 2)
    if thermal_check and gcy < shrink_y + P.COVER_TOL / 2 - 1e-9:
        raise AssertionError(f"GLASS_CLEARANCE {gcy} < thermal shrink {shrink_y:.3f} + tolerance at T_MIN")
    gc = gcy
    lipx, lipy = gcx + P.WALL, gcy + P.WALL  # outer edge: recess wall + one WALL
    L = {"glass_gap": (gcx, gcy), "thermal": {
        "shrink_x": shrink_x, "shrink_y": shrink_y,
        "grow_x": dcte * (P.T_MAX - P.T_ASSEMBLY) * P.COVER_W / 2}}
    L["outline"] = (-lipx, -lipy, P.COVER_W + lipx, P.COVER_H + lipy)
    L["outline_r"] = P.COVER_R + min(lipx, lipy)
    L["recess"] = (-gcx, -gcy, P.COVER_W + gcx, P.COVER_H + gcy)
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

    sb = boss_d(P.INSERT_HOLE_D)
    px0, py0, px1, py1 = L["pocket_sensor"]

    # FPC slots in the back plate (front coords). Width = FFC width +
    # FPC_SLOT_MARGIN per side; length along the FFC = 2 R + margins so both
    # mouth rounds fit. Plan corners and both mouth edges are rounded with
    # FPC_MIN_BEND_R, so the plate is thickened to 2 R by a collar there.
    R, mg = P.FPC_MIN_BEND_R, P.FPC_SLOT_MARGIN
    zx0 = P.LCM_FPC_ZONE[0]
    # widest DSI FFC that crosses: the panel's 31P (LCM_FFC_W), or a board's
    # own DSI FFC after an adapter on the LCM side (e.g. Raspberry Pi 22P)
    ffc_w = max([P.LCM_FFC_W] + [c.ffc_w for b in boards for c in (b.connectors or ())
                                 if c.kind == "dsi" and c.ffc_w])
    L["lcm_ffc_w"] = ffc_w
    L["slots"] = {
        # LCM: only the DSI FFC crosses. Centred on the "LCM 座子" zone in Y,
        # at the zone's edge facing the boards in X.
        "lcm": (zx0 - mg, P.FPC_EXIT_Y - ffc_w / 2 - mg,
                zx0 - mg + 2 * R + 2 * mg, P.FPC_EXIT_Y + ffc_w / 2 + mg),
        # touch FPC: drops behind the LCM's bottom edge, next to the frame wall
        "touch": (P.TOUCH_FPC_X[0] - mg, py0, P.TOUCH_FPC_X[1] + mg, py0 + 2 * R + 2 * mg),
    }
    L["slot_t"] = max(P.PLATE_T, 2 * R)
    L["collar_w"] = R + P.WALL
    L["collars"] = {k: _grow(v, L["collar_w"]) for k, v in L["slots"].items()}

    # FPC bend reliefs in the frame (cut through the glass ledge, z 0..ledge):
    #  - touch FPC: leaves the sensor edge in the glass plane at the bottom;
    #    room to bend down: FPC_MIN_BEND_R below the sensor edge
    #  - LCM FPC: folds round the LCM's right edge towards the back;
    #    FPC_MIN_BEND_R past the LCM edge, over the "LCM 座子" zone height
    ts = L["slots"]["touch"]
    # bend room measured from the part's own edge (sensor / LCM), not the pocket
    lcm_x1 = P.LCM_X + P.LCM_W
    L["reliefs"] = {
        "touch FPC": (ts[0], min(P.SENSOR_Y - R, py0), ts[2], py0 + 0.01),
        "LCM FPC": (L["pocket_lcm"][2] - 0.01, P.LCM_FPC_ZONE[1], max(lcm_x1 + R, L["pocket_lcm"][2]),
                    P.LCM_FPC_ZONE[3]),
    }

    # VESA 75 (stand attachment) at the back plate's centre, front coords.
    # The M4 screws go in from the inside (heads in the gap behind the LCM).
    L["stand_margin"] = max(P.M4_CLEAR_D / 2 + P.WALL, P.M4_NUT_S / math.cos(math.radians(30)) / 2)
    vx, vy = P.COVER_W / 2, P.COVER_H / 2
    h = P.VESA_PITCH / 2
    sm = L["stand_margin"]
    if P.VESA_ENABLED:
        L["vesa_centre"] = (vx, vy)
        L["vesa_holes"] = [(vx + dx, vy + dy) for dx in (-h, h) for dy in (-h, h)]
        L["stand_rect"] = (vx - h - sm, vy - h - sm, vx + h + sm, vy + h + sm)
    else:
        L["vesa_holes"], L["stand_rect"] = [], None
    sr = (vx - h - sm, vy - h - sm, vx + h + sm, vy + h + sm)  # stand footprint even if VESA is off

    # Board bay (fixed; the case body does not depend on the enabled boards).
    # Portrait: the board's long X (BAY_W, 85) runs along front Y, its X = 85
    # short edge (USB / Ethernet on a Pi) at the bottom, its Y = 0 long edge
    # at the bay's right edge. BOARD_SIDE "right" puts the bay one WALL right
    # of the stand (front view): that long edge faces the outer edge. "left":
    # one WALL left of the stand; the board cannot be mirrored, so with USB
    # down its Y = 0 long edge then faces the stand (see DECISIONS.md).
    # Vertically centred on the cover.
    if P.BOARD_SIDE == "right":
        bx0 = sr[2] + P.WALL
    elif P.BOARD_SIDE == "left":
        bx0 = sr[0] - P.WALL - P.BAY_H
    else:
        raise ValueError(f"BOARD_SIDE must be 'right' or 'left', got {P.BOARD_SIDE!r}")
    # Vertically: as high as the wall-mount keyholes allow (one WALL below the
    # keyhole head travel): the bay sits close to the top edge.
    kr0 = P.KEYHOLE_HEAD_D / 2
    keyhole_y0 = L["pocket_lcm"][3] - kr0 - P.KEYHOLE_SLOT_L - P.WALL - kr0  # head travel bottom
    by0 = min(keyhole_y0 - P.WALL, L["pocket_lcm"][3] - kr0) - P.BAY_W
    L["board_origin"] = {"x0": bx0, "y0": by0, "side": P.BOARD_SIDE}
    L["bay"] = (bx0, by0, bx0 + P.BAY_H, by0 + P.BAY_W)
    L["board_x"] = (L["bay"][0], L["bay"][2])
    bay_board = B.Board("bay", (P.BAY_W, P.BAY_H), list(P.BAY_HOLES), pcb_hole_d=P.SCREW_D + 0.25)
    L["board_holes"] = [(bay_board, *bay_map(L["board_origin"], x, y)) for x, y in P.BAY_HOLES]
    # Boards in another format, placed into the bay frame by boards.in_bay()
    # (e.g. TaishanPi 1M): their own standoff holes go into the plate too.
    # Only the four standoffs of the board in use are fitted.
    for b in boards:
        if not B.fits_bay(b) and b.body is not None and b.holes:
            L["board_holes"] += [(b, *bay_map(L["board_origin"], x, y)) for x, y in b.holes]
    L["bay_warnings"] = [f"{b.name}: does not fit the board bay, needs an adapter plate (boards.py hook)"
                         for b in boards if not B.fits_bay(b) and b.body is None]

    # Splits: frame at the cover centre; back plate one WALL outside the stand
    # on the side away from the board, so stand + board share one back plate
    # half. Stagger >= 2 frame-boss diameters.
    L["split_frame"] = P.COVER_W / 2
    L["split_back"] = sr[0] - P.WALL if P.BOARD_SIDE == "right" else sr[2] + P.WALL
    if abs(L["split_frame"] - L["split_back"]) < 2 * sb - 1e-9:
        raise AssertionError(f"split stagger {abs(L['split_frame'] - L['split_back']):.2f} < 2 boss diameters")

    # Frame screws (insert in frame boss, clearance hole in back plate):
    # the 4 sensor-pocket corners, plus top and bottom screws that tie the
    # staggered halves together.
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

    # Long edges: add bosses until neighbouring screws are <= LONG_EDGE_MAX_SPAN
    # apart. A spot is blocked if the frame boss would sit over an FPC slot or
    # the screw head (back plate outer face) would sit on a slot collar.
    head_r = P.SCREW_HEAD_KEEP_D / 2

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

    # Vents: slots inside the standoff rectangle of the bay (one WALL clear
    # of every standoff), along its longer side.
    sr_w = board_mount_r() + P.WALL
    hxs = [x for b, x, y in L["board_holes"] if b.name == "bay"]
    hys = [y for b, x, y in L["board_holes"] if b.name == "bay"]
    vx0, vx1 = min(hxs) + sr_w, max(hxs) - sr_w
    vy0, vy1 = min(hys) + sr_w, max(hys) - sr_w
    n = int((vx1 - vx0 + P.WALL) // P.VENT_PITCH)
    span = n * P.VENT_PITCH - P.WALL
    xs0 = (vx0 + vx1) / 2 - span / 2
    L["vent_slot_l"] = vy1 - vy0
    vents = [(xs0 + i * P.VENT_PITCH, vy0, xs0 + i * P.VENT_PITCH + P.VENT_SLOT_W, vy1) for i in range(n)]
    # no vent through a slot collar (it would leave a ceiling inside the collar)
    keep_out = [_grow(c, P.WALL) for c in L["collars"].values()]
    n_all = len(vents)
    vents = [v for v in vents if not any(_overlap(v, k) for k in keep_out)]
    # standoffs of boards in another format (boards.in_bay) may sit over a
    # vent: cut that vent around them (mount radius + WALL), keep pieces
    # >= 2 slot widths long
    d = board_mount_r() + P.WALL
    for b, x, y in L["board_holes"]:
        if b.name == "bay":
            continue
        cut = []
        for v in vents:
            if v[0] - d < x < v[2] + d and v[1] - d < y < v[3] + d:
                for a, c in ((v[1], y - d), (y + d, v[3])):
                    if c - a >= 2 * P.VENT_SLOT_W:
                        cut.append((v[0], a, v[2], c))
            else:
                cut.append(v)
        vents = cut
    L["vents"] = vents
    L["vents_dropped"] = n_all - len({(v[0], v[2]) for v in vents})

    # Keyholes: symmetric about the cover centre; the head hole low, the
    # shank slot above it (the case drops onto the screws). The head slides
    # behind the plate, so its whole travel stays inside the LCM pocket.
    kr = P.KEYHOLE_HEAD_D / 2
    yh = L["pocket_lcm"][3] - kr - P.KEYHOLE_SLOT_L - P.WALL
    L["keyholes"] = [(P.COVER_W / 2 + d * P.KEYHOLE_SPACING / 2, yh) for d in (-1, 1)]

    # Frame split joint: 45-degree stepped lap (ramp from x = xf + a at the
    # bottom to xf - a at the top, over z1 .. z1 + 2a, centred in the gap
    # layer) and 2 dowel pins across the ramp, one in each long wall. The
    # bottom wall is too thin for a pin with WALL around it, so it gets a pad
    # in the gap layer, outside the LCM projection by LCM_BOSS_CLEARANCE.
    xf = L["split_frame"]
    a = P.DOWEL_D
    gap = P.GAP_BEHIND_LCM
    z1 = gap / 2 - a
    pad_hx = a + P.DOWEL_HOLE_D / 2 + P.WALL
    pad_y1 = L["pocket_lcm"][1] - P.LCM_BOSS_CLEARANCE
    oy0, oy1 = L["outline"][1], L["outline"][3]
    L["lap"] = {
        "a": a, "z1": z1, "zc": gap / 2,
        "pads": [(xf - pad_hx, py0 - 0.01, xf + pad_hx, pad_y1)],
        "pins": [(xf, (oy0 + pad_y1) / 2), (xf, (py1 + oy1) / 2)],
    }
    for x, y in L["lap"]["pins"]:
        wall_lo, wall_hi = (oy0, pad_y1) if y < P.COVER_H / 2 else (py1, oy1)
        side = min(y - wall_lo, wall_hi - y) - P.DOWEL_HOLE_D / 2
        if side < P.WALL - 1e-9:
            raise AssertionError(f"dowel at ({x:.2f}, {y:.2f}): {side:.2f} mm wall < WALL")
    if z1 < 0 or gap / 2 + P.DOWEL_L / 2 > gap + 1e-9:
        raise AssertionError("lap ramp / dowel do not fit the gap layer")

    # Features that each part's split line must not cross: (part, name, x, half-width).
    # "frame" = frame split, "back" = back plate split.
    feats = [("frame", "frame screw boss", x, sb / 2) for x, y in L["frame_screws"]]
    feats += [("back", "frame screw hole + head", x, P.SCREW_HEAD_KEEP_D / 2) for x, y in L["frame_screws"]]
    feats += [("back", "board standoff", x, board_mount_r()) for b, x, y in L["board_holes"]]
    feats += [("back", "rib", (a + c) / 2, (c - a) / 2) for a, b, c, d in L["ribs"]]
    feats += [("back", f"{k} FPC slot + collar", (a + c) / 2, (c - a) / 2)
              for k, (a, b, c, d) in L["collars"].items()]
    feats += [("back", "VESA hole / stand", (a + c) / 2, (c - a) / 2)
              for a, b, c, d in ([L["stand_rect"]] if L["stand_rect"] else [])]
    feats += [("back", "vent", (a + c) / 2, (c - a) / 2) for a, b, c, d in L["vents"]]
    feats += [("back", "keyhole", x, kr) for x, y in L["keyholes"]]
    L["split_features"] = feats
    check_splits(L)
    check_frame_bosses(L)
    check_fpc_slots(L)
    L["standoff_warnings"] = check_standoffs(L, boards)
    check_vesa(L)
    touch_run(L)
    check_vents_keyholes(L)
    check_screws(L)
    if P.HOLE_MODE == "selftap":  # printed bosses + ribs on the back plate (board_mounts.py)
        import board_mounts
        L["mounts"] = board_mounts.layout(L)
    check_reliefs(L)
    if P.FEET_ENABLED:  # feet for lying flat (case_feet.py); first: the lid's pillars keep clear of them
        import case_feet
        L["feet"] = case_feet.feet_layout(L, boards)
    if P.BOARD_COVER_ENABLED:  # lid on its own pillars (board_cover.py)
        import board_cover
        L["cover"] = board_cover.cover_layout(L, boards)
        L["cover_report"] = board_cover.check_cover(L)
        if L.get("feet"):  # the lid clear of every foot (pillar_spots chose so), asserted
            for f in L["feet"]["feet"]:
                if any(_rect_dist(f["x"], f["y"], r) < L["feet"]["r"] + P.FOOT_GAP - 1e-9
                       for r in board_cover.lid_rects(L["cover"])):
                    raise AssertionError(f"board cover lid over the foot at ({f['x']:.1f}, {f['y']:.1f})")
    if "mounts" in L:  # ribs cut around the foot seats, then the checks (deflection with the cut ribs)
        board_mounts.cut_at_feet(L)
        board_mounts.check(L, boards)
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


def touch_run(L):
    """Touch FPC route: through the touch slot, then flat on the back plate's
    outer face in +Y (front view), its end plugging into a 6P adapter. The
    6P FFC extension from the adapter to the board is purchased, any length.

    Length budget (conservative, bends counted as square corners):
      TOUCH_FPC_TAIL (66.27, from the cover edge; the 3.07 under the cover is
      not counted) = offset sensor edge -> slot centre + drop from the sensor
      back plane to the collar top + flat run on the plate.
    Asserts the run is long enough to clear the collar and that its band (the
    stiffener width, DWG) is clear of standoffs (by FFC_STANDOFF_CLEARANCE),
    frame screw heads, ribs, the LCM slot collar and the stand."""
    s = L["slots"]["touch"]
    sx, sy = (s[0] + s[2]) / 2, (s[1] + s[3]) / 2
    z_sensor = L["z_ledge"] - P.SCA_T - P.SENSOR_T
    drop = z_sensor + L["slot_t"]  # sensor back plane down to the collar top
    offset = abs(sy - P.SENSOR_Y)
    run = P.TOUCH_FPC_TAIL - offset - drop
    x0 = P.COVER_W - P.TOUCH_FPC_RIGHT - P.TOUCH_FPC_W
    band = (x0, sy, x0 + P.TOUCH_FPC_W, sy + run)
    L["touch_run"] = {"drop": drop, "offset": offset, "run": run, "band": band,
                      "adapter": (x0 + P.TOUCH_FPC_W / 2, sy + run)}
    bad = []
    need = L["collar_w"] + P.FPC_MIN_BEND_R + P.TOUCH_FPC_STIFF_L
    if run < need:
        bad.append(f"touch FPC run {run:.1f} mm < {need:.1f} (collar + bend + stiffener)")
    c = P.FFC_STANDOFF_CLEARANCE
    for b, x, y in L["board_holes"]:
        d = _rect_dist(x, y, band) - board_mount_r()
        if d < c - 1e-9:
            bad.append(f"standoff ({x:.2f}, {y:.2f}) {d:.2f} mm from the touch FPC run (< {c})")
    for x, y in L["frame_screws"]:
        if _rect_dist(x, y, band) < P.SCREW_HEAD_KEEP_D / 2:
            bad.append(f"frame screw head ({x:.2f}, {y:.2f}) under the touch FPC run")
    for r in L["ribs"] + [L["collars"]["lcm"]] + ([L["stand_rect"]] if L["stand_rect"] else []):
        if _overlap(r, band):
            bad.append(f"{r} overlaps the touch FPC run")
    ox0, oy0, ox1, oy1 = L["outline"]
    if band[3] > oy1:
        bad.append("touch FPC run leaves the back plate")
    # [DWG] the touch FPC carries a component area up to COMPONENT_T_MAX thick;
    # it lies on the plate's outer face, so nothing may sit lower above it
    if _overlap(band, L["bay"]) and P.STANDOFF_H - P.COMPONENT_T_MAX < P.LCM_BOSS_CLEARANCE:
        bad.append("touch FPC component area under the board without clearance")
    if bad:
        raise AssertionError("Touch FPC run:\n  " + "\n  ".join(bad))


def check_vents_keyholes(L):
    """Assert vents and keyholes keep clear of everything else on the back
    plate, and the keyhole screw heads fit the gap behind the LCM."""
    bad = []
    mr = board_mount_r()
    for v in L["vents"]:
        for k, c in L["collars"].items():
            if _overlap(v, _grow(c, P.WALL)):
                bad.append(f"vent {v} within WALL of the {k} slot collar")
        for b, x, y in L["board_holes"]:
            if _rect_dist(x, y, v) < mr + P.WALL - 1e-9:
                bad.append(f"vent {v} within WALL of a standoff ({x:.2f}, {y:.2f})")
        if _rect_dist(*L["touch_run"]["adapter"], v) < 1e-9:
            bad.append("vent under the touch adapter")
    kr, sw = P.KEYHOLE_HEAD_D / 2, P.KEYHOLE_SLOT_W / 2
    lcm_low = L["z_ledge"] + P.COVER_T - (P.STACK_T + P.STACK_TOL)
    if lcm_low - P.KEYHOLE_HEAD_K < P.LCM_BOSS_CLEARANCE - 1e-9:
        bad.append(f"keyhole screw head: {lcm_low - P.KEYHOLE_HEAD_K:.2f} mm to the LCM")
    others = [("stand", L["stand_rect"]), ("bay", L["bay"]), ("touch run", L["touch_run"]["band"])]
    others += [(f"{k} collar", c) for k, c in L["collars"].items()] + [("rib", r) for r in L["ribs"]]
    for x, y in L["keyholes"]:
        travel = (x - kr, y - kr, x + kr, y + P.KEYHOLE_SLOT_L + kr)  # head sweep, behind the plate
        if _rect_dist(x, y, _grow(L["pocket_lcm"], -kr)) > 0 or \
                _rect_dist(x, y + P.KEYHOLE_SLOT_L, _grow(L["pocket_lcm"], -kr)) > 0:
            bad.append(f"keyhole ({x:.2f}, {y:.2f}): head travel leaves the LCM pocket")
        for name, r in others:
            if r and _overlap(_grow(travel, P.WALL), r):
                bad.append(f"keyhole ({x:.2f}, {y:.2f}) within WALL of the {name}")
        for fx, fy in L["frame_screws"]:
            if _rect_dist(fx, fy, travel) < max(P.SCREW_HEAD_KEEP_D / 2, L["frame_boss_d"] / 2) + P.WALL:
                bad.append(f"keyhole ({x:.2f}, {y:.2f}) too close to frame screw ({fx:.2f}, {fy:.2f})")
    if bad:
        raise AssertionError("Vents / keyholes:\n  " + "\n  ".join(bad))


def check_reliefs(L):
    """FPC bend reliefs keep WALL to the outer edge and miss the frame bosses;
    reports the glass ledge left on each edge (glass shifted fully away)."""
    bad = []
    ox0, oy0, ox1, oy1 = L["outline"]
    r = L["frame_boss_d"] / 2
    for name, (a, b, c, d) in L["reliefs"].items():
        wall = min(a - ox0, b - oy0, ox1 - c, oy1 - d)
        if wall < P.WALL - 1e-9:
            bad.append(f"{name} relief leaves {wall:.2f} mm wall (< WALL)")
        for x, y in L["frame_screws"]:
            if _rect_dist(x, y, (a, b, c, d)) < r:
                bad.append(f"{name} relief cuts the frame boss at ({x:.2f}, {y:.2f})")
    gx, gy = L["glass_gap"]
    rx0, ry0, rx1, ry1 = L["recess"]
    sx0, sy0, sx1, sy1 = L["pocket_sensor"]
    lx1 = L["pocket_lcm"][2]
    L["ledge"] = {  # glass overlap on the ledge with the glass pushed to the far side
        "bottom": sy0 - (ry0 + 2 * gy), "top": (ry1 - 2 * gy) - sy1,
        "left": sx0 - (rx0 + 2 * gx), "right": (rx1 - 2 * gx) - max(sx1, lx1),
        "lost": {n: (c - a if n.startswith("touch") else d - b) for n, (a, b, c, d) in L["reliefs"].items()},
    }
    if bad:
        raise AssertionError("FPC reliefs:\n  " + "\n  ".join(bad))


def plate_deflection(L, t=None):
    """Back plate deflection under BOARD_PRESS_N on the board (4 standoffs),
    two models (E = PRINT_E, ASSUMED):
      A, used for the check: the back plate halves are only held by the
        frame, so the bay half has a free edge at the split. Bound: a one-way
        strip spanning the frame walls (pocket height), BAY_W wide, load at
        mid-span.
      B, for comparison: one continuous plate, simply supported on the
        pocket outline (Navier series, loads at the standoffs).
    Allowed: the inside board screw heads must keep LCM_BOSS_CLEARANCE to the
    LCM worst case."""
    t = t or P.PLATE_T
    E, nu = P.PRINT_E, P.PRINT_NU
    x0, y0, x1, y1 = L["pocket_sensor"]
    a, b = x1 - x0, y1 - y0
    I = P.BAY_W * t ** 3 / 12
    w_a = P.BOARD_PRESS_N * b ** 3 / (48 * E * I)
    D = E * t ** 3 / (12 * (1 - nu * nu))
    pts = [(x - x0, y - y0) for b, x, y in L["board_holes"] if b.name == "bay"]
    Pi = P.BOARD_PRESS_N / len(pts)
    w_b = 0.0
    for xe, ye in pts:  # deflection at each standoff, take the largest
        w = 0.0
        for m in range(1, 60):
            for n in range(1, 60):
                k = ((m / a) ** 2 + (n / b) ** 2) ** 2
                sx, sy = math.sin(m * math.pi * xe / a), math.sin(n * math.pi * ye / b)
                for xl, yl in pts:
                    w += (4 * Pi / (a * b * D * math.pi ** 4) * math.sin(m * math.pi * xl / a)
                          * math.sin(n * math.pi * yl / b) * sx * sy / k)
        w_b = max(w_b, w)
    lcm_low = L["z_ledge"] + P.COVER_T - (P.STACK_T + P.STACK_TOL)
    allowed = L.get("head_lcm_gap", lcm_low - (P.SCREW_HEAD_K + P.WASHER_T)) - P.LCM_BOSS_CLEARANCE
    # plate thickness that would pass each model (deflection ~ 1 / t^3)
    return {"A": w_a, "B": w_b, "allowed": allowed, "t": t,
            "t_needed_A": t * (w_a / allowed) ** (1 / 3), "t_needed_B": t * (w_b / allowed) ** (1 / 3)}


def check_screws(L):
    """Screw lengths: standard lengths; no screw tip reaches into the cavity
    behind the LCM. Frame screws end inside their insert; the board and VESA
    screws go in from the cavity side (only their heads are in the cavity,
    checked elsewhere)."""
    bad, rep = [], {}
    eng = P.FRAME_SCREW_L - P.WASHER_T - P.PLATE_T
    rep["frame"] = (f"M2.5x{P.FRAME_SCREW_L} + washer: {eng:.1f} mm into the {P.INSERT_LENGTH:g} mm insert, "
                    f"tip at z = {eng:.1f}")
    if P.FRAME_SCREW_L not in P.SCREW_LENGTHS:
        bad.append(f"FRAME_SCREW_L {P.FRAME_SCREW_L} not a standard length")
    if not (P.INSERT_LENGTH / 2 <= eng <= P.INSERT_LENGTH):
        bad.append(f"frame screw engagement {eng:.1f} outside {P.INSERT_LENGTH / 2}..{P.INSERT_LENGTH} "
                   "(longer would leave the insert and enter the cavity)")
    eng_b = P.BOARD_SCREW_L - P.WASHER_T - P.PLATE_T
    rep["board"] = (f"M2.5x{P.BOARD_SCREW_L} + washer: {eng_b:.1f} mm into the {P.STANDOFF_H:g} mm standoff "
                    "(from inside)")
    if P.HOLE_MODE == "selftap":
        pass  # printed bosses: board screws checked in board_mounts.check
    elif P.BOARD_SCREW_L not in P.SCREW_LENGTHS:
        bad.append(f"BOARD_SCREW_L {P.BOARD_SCREW_L} not a standard length")
    elif not (P.INSERT_LENGTH / 2 <= eng_b <= P.STANDOFF_H / 2):
        bad.append(f"board screw engagement {eng_b:.1f} outside {P.INSERT_LENGTH / 2}..{P.STANDOFF_H / 2} "
                   "(leave half the standoff thread for the board-side screw)")
    grip = P.M4_WASHER_T + P.PLATE_T + P.STAND_T + P.M4_WASHER_T + P.M4_NUT_M
    rep["vesa"] = (f"M4x{P.VESA_SCREW_L}: 2 washers + plate {P.PLATE_T} + stand {P.STAND_T:g} + nut {P.M4_NUT_M} "
                   f"= {grip:.1f}, "
                   f"{P.VESA_SCREW_L - grip:.1f} mm past the nut (inside the stand frame)")
    if P.VESA_SCREW_L not in P.M4_LENGTHS:
        bad.append(f"VESA_SCREW_L {P.VESA_SCREW_L} not a standard M4 length")
    if P.VESA_SCREW_L < grip:
        bad.append(f"VESA_SCREW_L {P.VESA_SCREW_L} < grip + nut {grip:.1f}")
    if P.VESA_SCREW_L - grip > P.STAND_T:
        bad.append(f"VESA screw sticks out {P.VESA_SCREW_L - grip:.1f} mm past the nut (> STAND_T)")
    L["screws"] = rep
    if bad:
        raise AssertionError("Screw lengths:\n  " + "\n  ".join(bad))


def check_vesa(L):
    """Assert the VESA screws and the stand footprint fit:
    - screw heads (inside, in the gap) clear the LCM worst case, sit inside
      the LCM pocket and miss the frame bosses;
    - the stand footprint on the outer face misses the boards (+ standoffs),
      the frame screw heads, the slot collars and the ribs."""
    if not L["vesa_holes"]:
        return
    bad = []
    hr = P.M4_HEAD_KEEP_D / 2
    lcm_low = L["z_ledge"] + P.COVER_T - (P.STACK_T + P.STACK_TOL)
    if lcm_low - (P.M4_HEAD_K + P.M4_WASHER_T) < P.LCM_BOSS_CLEARANCE - 1e-9:
        bad.append(f"VESA M4 screw heads: {lcm_low - (P.M4_HEAD_K + P.M4_WASHER_T):.2f} mm to the LCM")
    for x, y in L["vesa_holes"]:
        if _rect_dist(x, y, _grow(L["pocket_lcm"], -hr)) > 0:
            bad.append(f"VESA hole ({x:.2f}, {y:.2f}): head not inside the LCM pocket")
        for fx, fy in L["frame_screws"]:
            if math.hypot(x - fx, y - fy) < hr + L["frame_boss_d"] / 2:
                bad.append(f"VESA hole ({x:.2f}, {y:.2f}) on frame boss ({fx:.2f}, {fy:.2f})")
    sr = L["stand_rect"]
    if _overlap(sr, L["bay"]):
        bad.append(f"stand footprint {sr} overlaps the board bay {L['bay']}")
    for b, x, y in L["board_holes"]:
        if _rect_dist(x, y, sr) < board_mount_r() + P.WALL - 1e-9:
            bad.append(f"stand footprint within WALL of the standoff ({x:.2f}, {y:.2f})")
    for fx, fy in L["frame_screws"]:
        if _rect_dist(fx, fy, sr) < P.SCREW_HEAD_KEEP_D / 2:
            bad.append(f"stand footprint on frame screw head ({fx:.2f}, {fy:.2f})")
    for k, c in L["collars"].items():
        if _overlap(sr, c):
            bad.append(f"stand footprint overlaps the {k} slot collar")
    for r in L["ribs"]:
        if _overlap(sr, r):
            bad.append("stand footprint overlaps a rib")
    if bad:
        raise AssertionError("VESA / stand check:\n  " + "\n  ".join(bad))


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
    head_r = P.SCREW_HEAD_KEEP_D / 2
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


def bay_map(origin, bx, by):
    """Board coords (top view, the component side seen from behind the case)
    -> front coords. Portrait bay: board X = 85 at the bottom, board Y = 0 at
    the bay's right edge (front view). Seen from behind this is a proper
    rotation (board coords x, y -> back view y, -x), not a mirror."""
    return (origin["x0"] + P.BAY_H - by, origin["y0"] + P.BAY_W - bx)


def bay_dir(d):
    """Board-coords direction (dx, dy) -> front-coords direction."""
    return (-d[1], -d[0])


def mounts_for(L, board):
    """Standoff positions (front coords) fitted for `board`: the bay's
    Pi-format set, or the board's own set (boards.in_bay())."""
    own = [(x, y) for b, x, y in L["board_holes"] if b.name == board.name]
    return own or [(x, y) for b, x, y in L["board_holes"] if b.name == "bay"]


def _front_rect(board, rect, boards, origin=None):
    """Board-coords rect -> front coords on the back plate."""
    x0, y0, x1, y1 = rect
    (ax, ay), (bx, by) = bay_map(origin, x0, y0), bay_map(origin, x1, y1)
    return (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))


def standoff_corner_d():
    """Across-corners width of the hex standoff."""
    return P.STANDOFF_HEX_AF / math.cos(math.radians(30))


def board_mount_r():
    """Plan radius of a board mount on the back plate's outer face."""
    if P.HOLE_MODE == "selftap":  # the boss body; its root fillet (BOSS_ROOT_R) is lower than any clearance
        import board_mounts          # measured from here (FFC_STANDOFF_CLEARANCE, WALL)
        return board_mounts.boss_r()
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
            if con.kind in ("dsi", "touch") and con.side == "bottom" and con.height is not None:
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
    for b in boards if P.HOLE_MODE == "through" else ():  # printed bosses: board_mounts.check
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
        if P.STANDOFF_H not in P.STANDOFF_COMMON_H and P.HOLE_MODE == "through":  # printed bosses: any height
            bad.append(f"STANDOFF_H {P.STANDOFF_H} is not a common length {P.STANDOFF_COMMON_H}")
    # an M2.5 head + washer on the plate's inner face (board screws in "through"
    # mode, add-on screws from inside) vs the LCM worst case
    lcm_low = L["z_ledge"] + P.COVER_T - (P.STACK_T + P.STACK_TOL)  # above the plate's inner face
    gap = lcm_low - (P.SCREW_HEAD_K + P.WASHER_T)
    L["head_lcm_gap"] = gap
    if gap < P.LCM_BOSS_CLEARANCE - 1e-9:
        bad.append(f"M2.5 heads inside: {gap:.2f} mm to the LCM < {P.LCM_BOSS_CLEARANCE}")
    if P.HOLE_MODE == "through":
        hr = P.SCREW_HEAD_KEEP_D / 2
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


def _band_gap(p0, p1, hw, centres, r, step=0.1):
    """Smallest gap between a band (segment p0-p1, half width hw) and circles."""
    best, where = 1e9, None
    n = max(2, int(math.hypot(p1[0] - p0[0], p1[1] - p0[1]) / step))
    for i in range(n + 1):
        px = p0[0] + (p1[0] - p0[0]) * i / n
        py = p0[1] + (p1[1] - p0[1]) * i / n
        for cx, cy in centres:
            g = math.hypot(px - cx, py - cy) - r - hw
            if g < best:
                best, where = g, (cx, cy)
    return best, where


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
    head_r = P.SCREW_HEAD_KEEP_D / 2
    mr = board_mount_r()
    problems, warnings, ok = [], [], []
    for b in boards:
        if b.connectors is None:
            warnings.append(f"{b.name}: DSI/touch connector positions unknown (TODO in boards.py); the 31-pin "
                            f"panel needs an adapter board for it, path not checked")
            continue
        if not any(c.kind == "dsi" for c in b.connectors):
            other = [c.name for c in b.connectors if c.kind.startswith("dsi")]
            warnings.append(f"{b.name}: no 31P DSI connector" + (f" ({', '.join(other)} is 15P 2-lane, top entry)"
                            if other else "") + ": the panel needs a DSI adapter board (TODO), FFC path not checked")
        bw, bh = b.outline
        mounts = mounts_for(L, b)
        for con in b.connectors:
            rect = _front_rect(b, con.rect, boards, L["board_origin"])
            if con.side == "bottom":
                for x, y in mounts:
                    d = _rect_dist(x, y, rect)
                    if d < mr - 1e-9:
                        problems.append(f"{b.name} {con.name}: standoff at ({x:.2f}, {y:.2f}) overlaps the "
                                        f"bottom-side connector by {mr - d:.2f} mm")
            if con.kind not in ("dsi", "touch"):
                continue  # cable plugs: checked by plug_report()
            slot_key = "lcm" if con.kind == "dsi" else "touch"
            s = L["slots"][slot_key]
            slot_key = slot_key + " slot"
            p0 = ((s[0] + s[2]) / 2, (s[1] + s[3]) / 2)
            if con.kind == "touch" and "touch_run" in L:
                p0 = L["touch_run"]["adapter"]  # 6P FFC extension starts at the adapter
                slot_key = "touch adapter"
            cx0, cy0, cx1, cy1 = con.rect
            hw = (con.ffc_w if con.ffc_w else max(cx1 - cx0, cy1 - cy0)) / 2
            # approach point (board coords): connector centre pushed out past the
            # board edge on the entry side by half the band width
            ccx, ccy = (cx0 + cx1) / 2, (cy0 + cy1) / 2
            dx, dy = _ENTRY[con.entry]
            c = P.FFC_STANDOFF_CLEARANCE
            ax = ccx if dx == 0 else (bw + hw + c if dx > 0 else -hw - c)
            ay = ccy if dy == 0 else (bh + hw + c if dy > 0 else -hw - c)
            pa = bay_map(L["board_origin"], ax, ay)
            pc = bay_map(L["board_origin"], ccx, ccy)
            circles = [("frame screw head", x, y, head_r) for x, y in L["frame_screws"]]
            if L.get("cover"):  # the board cover's pillars (+ gussets), full height
                circles += [("lid pillar", x, y, P.LID_PILLAR_D / 2 + P.LID_PILLAR_GUSSET_L)
                            for x, y in L["cover"]["pillars"].values()]
            rects = [("rib", r) for r in L["ribs"]]
            if "mounts" in L:  # board ribs: notched under every final FFC path (board_mounts.rib_layout)
                rects += [("board rib", r) for r, h in zip(L["mounts"]["ribs"], L["mounts"]["rib_h"])
                          if h >= P.BOARD_RIB_H - 1e-9]
            rects += [(f"{k} slot collar", c) for k, c in L["collars"].items()
                      if f"{k} slot" != slot_key and not (k == "touch" and slot_key == "touch adapter")]
            hits = _band_hits(p0, pa, hw, circles, rects) + _band_hits(pa, pc, hw, circles, rects)
            # standoffs: FFC band edge to the standoff's across-corners circle
            gap, where = _band_gap(p0, pa, hw, mounts, mr)
            gap2, where2 = _band_gap(pa, pc, hw, mounts, mr)
            seg = "slot -> board edge"
            if gap2 < gap:
                gap, where, seg = gap2, where2, "board edge -> connector"
            if gap < c - 1e-9:
                hits.append(f"standoff at ({where[0]:.2f}, {where[1]:.2f}) only {gap:.2f} mm from the FFC "
                            f"({seg}; need >= {c})")
            L.setdefault("ffc_gaps", {})[f"{b.name} {con.name}"] = (gap, seg)
            length = math.hypot(pa[0] - p0[0], pa[1] - p0[1]) + math.hypot(pc[0] - pa[0], pc[1] - pa[1])
            what = (f"{b.name} {con.name} ({con.kind}, entry {con.entry}): from {slot_key} "
                    f"({p0[0]:.1f}, {p0[1]:.1f}) -> ({pa[0]:.1f}, {pa[1]:.1f}) -> connector "
                    f"({pc[0]:.1f}, {pc[1]:.1f}), {2 * hw:.1f} wide, {length:.1f} mm, "
                    f"nearest standoff {gap:.2f} mm ({seg})")
            if slot_key == "touch adapter" and length > P.TOUCH_EXT_LEN:
                hits.append(f"6P FFC extension needs {length:.1f} mm > TOUCH_EXT_LEN {P.TOUCH_EXT_LEN:g}")
            if hits and b.route_via_adapter:  # adapters not chosen yet: the route is not final
                warnings.append(what + ", route not final (adapter TODO), conservative check hits: "
                                + "; ".join(sorted(set(hits))))
            elif hits:
                problems.append(what + ", blocked by: " + "; ".join(sorted(set(hits))))
            else:
                ok.append(what + ", clear")
            L.setdefault("ffc_paths", []).append((b.name, con.name, [p0, pa, pc], hw, not hits))
    return problems, warnings, ok


def dsi_ffc_length(L, boards=None):
    """Full length of the 31P DSI FFC per board, as a (min, max) range in mm,
    bends counted as square corners (long side):
      inside run: from the LCM-side joint to the slot centre along X. The
        joint is somewhere in LCM_FPC_ZONE (its part is not chosen yet), so
        0 .. zone far edge - slot centre;
      vertical: half the gap behind the LCM + plate + collar + FPC_MIN_BEND_R
        up to the flat run, then up to the connector (board bottom - 0.5);
      plan run: the checked FFC path (slot -> approach -> connector);
      FFC_INSERT_L in each connector.
    Needs L["ffc_paths"] (board_connector_report). Returns {board: (lo, hi, plan)}."""
    s = L["slots"]["lcm"]
    scx = (s[0] + s[2]) / 2
    inside_max = max(0.0, P.LCM_FPC_ZONE[2] - scx)
    collar = L["slot_t"] - P.PLATE_T
    flat_h = collar + P.FPC_MIN_BEND_R
    conn_h = P.STANDOFF_H - 0.5
    vert = P.GAP_BEHIND_LCM / 2 + P.PLATE_T + collar + P.FPC_MIN_BEND_R + max(0.0, conn_h - flat_h)
    out = {}
    for bn, cn, pts, hw, _ in L.get("ffc_paths", []):
        if not any(c.name == cn and c.kind == "dsi" for b in (boards or B.ENABLED_BOARDS) if b.name == bn
                   for c in (b.connectors or ())):
            continue
        plan = sum(math.hypot(b_[0] - a[0], b_[1] - a[1]) for a, b_ in zip(pts, pts[1:]))
        base = vert + plan + 2 * P.FFC_INSERT_L
        out[bn] = (base, base + inside_max, plan)
    return out


def plug_envelope(L, board, con, boards=None):
    """Box (display coords) a cable plug occupies: the overmold (PLUGS) from
    the receptacle at the board edge outwards in the entry direction, plus
    PLUG_BEND_SPACE, centred on the receptacle housing height."""
    boards = boards if boards is not None else B.ENABLED_BOARDS
    w, t, length = P.PLUGS[con.kind]
    x0, y0, x1, y1 = con.rect
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    bw, bh = board.outline
    run = length + P.PLUG_BEND_SPACE
    dx, dy = _ENTRY[con.entry]
    if dy:  # along board y
        ey = bh if dy > 0 else 0.0
        bx = (cx - w / 2, cx + w / 2)
        by = (ey, ey + run) if dy > 0 else (ey - run, ey)
    else:
        ex = bw if dx > 0 else 0.0
        by = (cy - w / 2, cy + w / 2)
        bx = (ex, ex + run) if dx > 0 else (ex - run, ex)
    r = _front_rect(board, (bx[0], by[0], bx[1], by[1]), boards, L["board_origin"])
    fx, fy = (r[0], r[2]), (r[1], r[3])
    zb = -(P.PLATE_T + P.STANDOFF_H)  # board bottom (side facing the plate)
    zc = zb + con.height / 2 if con.side == "bottom" else zb - P.PCB_T - con.height / 2
    return (fx[0], fy[0], zc - t / 2, fx[1], fy[1], zc + t / 2)


def plug_report(L, case_parts_display, stand_world=None, world=None, boards=None):
    """Cable plugs (USB-C, mini HDMI): each plug envelope, grown by
    TABLE_CLEARANCE, must not be blocked by the stand, the VESA seat or a rib,
    in two postures (the case near the receptacle is excluded by design):
      - flat: lying on its back, stand removed; obstacles = the VESA seat
        (the stand's footprint on the plate, STAND_T deep), ribs, case parts.
        Also reports (warning only) if a plug reaches below the board's top
        side, i.e. would touch the table without feet.
      - standing on the stand: obstacles = stand, case parts, table.
    world: callable(display Part) -> world Part (same transform as the stand)."""
    boards = boards if boards is not None else B.ENABLED_BOARDS
    problems, warnings, ok = [], [], []
    seat = None
    if L["stand_rect"]:
        a, b_, c, d = L["stand_rect"]
        seat = _box(a, b_, c, d, -P.PLATE_T - P.STAND_T, -P.PLATE_T)
    ribs = [_box(a, b_, c, d, -P.PLATE_T - P.RIB_H, -P.PLATE_T) for a, b_, c, d in L["ribs"]]
    for b in boards:
        for con in (b.connectors or ()):
            if con.kind not in P.PLUGS:
                continue
            e = plug_envelope(L, b, con, boards)
            box = _box(e[0], e[1], e[3], e[4], e[2], e[5])
            m = P.TABLE_CLEARANCE  # keep-off margin around the plug
            keep = _box(e[0] - m, e[1] - m, e[3] + m, e[4] + m, e[2] - m, e[5] + m)
            tag = f"{b.name} {con.name} ({con.kind}, plug +{P.PLUG_BEND_SPACE:g} mm bend, entry {con.entry})"
            hits = []
            for name, obs in [("VESA seat", seat)] + [("rib", r) for r in ribs] + \
                    [(p.label, p) for p in case_parts_display]:
                if obs is not None and (keep & obs).volume > 1e-3:
                    hits.append(name)
            # FFC paths on the same board (plan view, FFC_STANDOFF_CLEARANCE).
            # The FFCs run between the back plate and the board, so they only
            # meet plugs on the board's bottom side.
            for bn, cn, pts, hw, _ in L.get("ffc_paths", []):
                if bn != b.name or con.side != "bottom":
                    continue
                rect = (e[0], e[1], e[3], e[4])
                for (p0x, p0y), (p1x, p1y) in zip(pts, pts[1:]):
                    n = max(2, int(math.hypot(p1x - p0x, p1y - p0y) / 0.25))
                    if any(_rect_dist(p0x + (p1x - p0x) * i / n, p0y + (p1y - p0y) * i / n, rect)
                           < hw + P.FFC_STANDOFF_CLEARANCE for i in range(n + 1)):
                        hits.append(f"{cn} FFC")
                        break
            if hits:
                problems.append(f"{tag}, flat: blocked by {', '.join(hits)}")
            else:
                ok.append(f"{tag}, flat: clear")
            board_top = -(P.PLATE_T + P.STANDOFF_H + P.PCB_T)
            if e[2] < board_top - 1e-9 and not L.get("feet"):  # with feet: case_feet.check_feet_flat
                warnings.append(f"{tag}, flat: plug reaches {board_top - e[2]:.2f} mm below the board's top side "
                                "(touches the table unless the case has feet)")
            if stand_world is not None and world is not None:
                wb, wk = world(box), world(keep)
                hits = []
                if (wk & stand_world).volume > 1e-3:
                    hits.append("stand")
                if wb.bounding_box().min.Z < P.TABLE_CLEARANCE:
                    hits.append("table")
                if hits:
                    problems.append(f"{tag}, standing: blocked by {', '.join(hits)}")
                else:
                    ok.append(f"{tag}, standing: clear")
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
    for split_name, part in (("split_frame", "frame"), ("split_back", "back")):
        x = L[split_name]
        band = L["lap"]["a"] if split_name == "split_frame" else 0.0
        for fpart, name, cx, r in L["split_features"]:
            if fpart == part and abs(x - cx) <= r + band:
                bad.append(f"{split_name} x={x:.2f} crosses {name} at x={cx:.2f} (r={r:.2f})")
    if bad:
        raise AssertionError("Split line crosses a feature:\n  " + "\n  ".join(bad))


def _ef_chamfer(x, y, r, z0):
    """45-degree chamfer EF_CHAMFER deep on the bed-side edge of a round hole
    whose bed face is at z0 (cutting tool). FDM only; other processes get an
    empty Part (nothing cut)."""
    if not P.FDM:
        return Part()
    c = P.EF_CHAMFER
    return Pos(x, y, z0 - 0.01) * Cone(r + c + 0.01, r, c + 0.01, align=(Align.CENTER, Align.CENTER, Align.MIN))


def build_frame(L):
    """Frame in print orientation (= assembly position): back face on z = 0."""
    x0, y0, x1, y1 = L["outline"]
    frame = _rbox(x0, y0, x1, y1, L["outline_r"], 0, L["z_top"])
    rx0, ry0, rx1, ry1 = L["recess"]
    frame -= _rbox(rx0, ry0, rx1, ry1, L["recess_r"], L["z_ledge"], L["z_top"] + 1)
    for key in ("pocket_sensor", "pocket_lcm"):
        a, b, c, d = L[key]
        frame -= _pocket(a, b, c, d, -1, L["z_ledge"] + 0.5)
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
    for a_, b_, c_, d_ in (L["lap"]["pads"] if P.FDM else ()):  # lap joint: printed split only
        frame += _box(a_, b_, c_, d_, 0, P.GAP_BEHIND_LCM)
    for a_, b_, c_, d_ in L["reliefs"].values():
        frame -= _pocket(a_, b_, c_, d_, -1, L["z_ledge"] + 0.5)
    if P.MANUFACTURE == "cnc":  # corner reliefs after the bosses, so they can't fill a corner again
        k = P.CNC_TOOL_R / math.sqrt(2)
        r = P.CNC_TOOL_R + 0.01
        z_hole_top = P.GAP_BEHIND_LCM  # boss top = LCM back: the thread (INSERT_LENGTH) ends below it
        for x0, y0, x1, y1 in [L["pocket_sensor"], L["pocket_lcm"]] + list(L["reliefs"].values()):
            for cx, cy, sx, sy in ((x0, y0, -1, -1), (x1, y0, 1, -1), (x1, y1, 1, 1), (x0, y1, -1, 1)):
                px, py = cx + sx * k, cy + sy * k
                near = any(math.hypot(px - x, py - y) < r + P.INSERT_HOLE_D / 2 + P.WALL for x, y in L["frame_screws"])
                z0 = z_hole_top if near else -1  # next to a tapped hole: the boss fills the corner below
                if z0 < L["z_ledge"] + 0.5:
                    frame -= Pos(px, py, z0) * Cylinder(r, L["z_ledge"] + 0.5 - z0,
                                                        align=(Align.CENTER, Align.CENTER, Align.MIN))
    for x, y in L["frame_screws"]:  # elephant-foot chamfer, bed side (back face)
        frame -= _ef_chamfer(x, y, P.INSERT_HOLE_D / 2, 0)
    lap = L["lap"]
    r = P.DOWEL_HOLE_D / 2
    for x, y in (lap["pins"] if P.FDM else ()):  # dowels: printed split only
        z0 = lap["zc"] - P.DOWEL_L / 2
        tool = Pos(x, y, z0) * Cylinder(r, P.DOWEL_L, align=(Align.CENTER, Align.CENTER, Align.MIN))
        tool += Pos(x, y, z0 + P.DOWEL_L) * Cone(r, 0, r, align=(Align.CENTER, Align.CENTER, Align.MIN))
        frame -= tool
    frame.label = "frame"
    return cnc_round_inside(frame, keep_clear=build_display_dummy(L) if P.MANUFACTURE == "cnc" else ())


def build_back_plate(L, extra_holes=()):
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
            collar -= Pos(to_back(x), y, t) * Cylinder(P.SCREW_HEAD_KEEP_D / 2, T,
                                                       align=(Align.CENTER, Align.CENTER, Align.MIN))
        plate += collar
    for k, (a, b, c, d) in L["slots"].items():
        plate -= _slot_cutter((to_back(c), b, to_back(a), d), R, T)
    for x, y in L["vesa_holes"]:
        plate -= Pos(to_back(x), y, t / 2) * Cylinder(P.M4_CLEAR_D / 2, t * 3)
        plate -= _ef_chamfer(to_back(x), y, P.M4_CLEAR_D / 2, 0)
    for x, y in L["frame_screws"]:
        plate -= _ef_chamfer(to_back(x), y, P.SCREW_CLEAR_D / 2, 0)
    for b, x, y in L["board_holes"] if P.HOLE_MODE != "selftap" else ():  # selftap: blind pilots
        plate -= _ef_chamfer(to_back(x), y, board_hole_d(b) / 2, 0)
    for a_, b_, c_, d_ in L["vents"]:
        plate -= _rbox(to_back(c_), b_, to_back(a_), d_, P.VENT_SLOT_W / 2 - 0.01, -1, t + 1)
    kr, sw = P.KEYHOLE_HEAD_D / 2, P.KEYHOLE_SLOT_W / 2
    for x, y in L["keyholes"]:
        plate -= Pos(to_back(x), y, t / 2) * Cylinder(kr, t * 3)
        plate -= _rbox(to_back(x) - sw, y, to_back(x) + sw, y + P.KEYHOLE_SLOT_L + sw, sw - 0.01, -1, t + 1)
    if P.HOLE_MODE == "selftap":
        import board_mounts
        plate = board_mounts.add_to_plate(plate, L, to_back, t)
        if L.get("cover"):  # the board cover's pillars
            import board_cover
            plate = board_cover.add_pillars(plate, L, to_back, t)
    else:
        plate = add_board_mounts(plate, [(b, to_back(x), y) for b, x, y in L["board_holes"]], t)
    for x, y, d in extra_holes:  # through holes asked for by a caller (e.g. an add-on's variant)
        plate -= Pos(to_back(x), y, t / 2) * Cylinder(d / 2, t * 3)
        plate -= _ef_chamfer(to_back(x), y, d / 2, 0)
    if L.get("feet"):
        import case_feet
        plate = case_feet.add_feet(plate, L, "back_plate")
    plate.label = "back_plate"
    if P.MANUFACTURE == "cnc" and P.HOLE_MODE == "selftap":  # ribs + bosses: round the inside corners
        plate = cnc_round_inside(plate)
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


def split_lap(part, L, names):
    """Cut the frame at the split with the 45-degree stepped lap (see
    case_layout). Left half keeps the lower toe, right half overhangs it on
    a 45-degree ramp (printable)."""
    xf, lap = L["split_frame"], L["lap"]
    a, z1 = lap["a"], lap["z1"]
    bb = part.bounding_box()
    y0, ztop, xm = bb.min.Y - 5, bb.max.Z + 5, bb.min.X - 5
    pts = [(xm, -5), (xf + a, -5), (xf + a, z1), (xf - a, z1 + 2 * a), (xf - a, ztop), (xm, ztop)]
    face = make_face(Polyline(*[(x, y0, z) for x, z in pts], close=True))
    tool = extrude(face, amount=bb.size.Y + 10, dir=(0, 1, 0))
    left, right = part & tool, part - tool
    left.label, right.label = names
    return left, right


def split_x(part, x, names):
    """Cut `part` at X = x into (left, right)."""
    bb = part.bounding_box()
    big = 10
    left = part & _box(bb.min.X - big, bb.min.Y - big, x, bb.max.Y + big, bb.min.Z - big, bb.max.Z + big)
    right = part & _box(x, bb.min.Y - big, bb.max.X + big, bb.max.Y + big, bb.min.Z - big, bb.max.Z + big)
    left.label, right.label = names
    return left, right


def build_display_case(boards=None, extra_holes=()):
    """Returns dict with layout, unsplit parts, split parts, assembly, notes."""
    L = case_layout(boards)
    frame = build_frame(L)
    back = build_back_plate(L, extra_holes)
    frame_l, frame_r = split_lap(frame, L, ("frame_left", "frame_right"))
    # back plate is in back-view coords: front-left half is back-view right.
    back_r, back_l = split_x(back, to_back(L["split_back"]), ("back_plate_right", "back_plate_left"))
    dummy = build_display_dummy(L)
    back_asm = back_plate_to_assembly(back)
    back_asm.label = "back_plate"
    feet = []
    if L.get("feet"):  # removable feet, fitted (lying-flat configuration)
        import case_feet
        case_feet.check_foot_screw(L)
        feet = case_feet.feet_in_assembly(L)
    cover = None
    if L.get("cover"):  # board cover: the lid with its posts (selected board)
        import board_cover
        cover = board_cover.cover_to_assembly(board_cover.build_cover(L), L)
    assembly = Compound(label="display_case_assembly",
                        children=[frame, back_asm, *dummy] + feet
                        + ([cover] if cover else []))

    notes = []
    if P.FIT_CLEARANCE is None:
        notes.append("FIT_CLEARANCE is None: sensor/LCM pocket = drawing max-material size, no print clearance.")
    if P.ADHESIVE_T is None:
        notes.append("ADHESIVE_T is None: recess depth = glass only; the glass stands proud by the adhesive thickness.")
    notes.append(f"FPC slots use FPC_MIN_BEND_R = {P.FPC_MIN_BEND_R} mm (ASSUMED, verify at assembly).")
    return {
        "layout": L, "frame": frame, "back_plate": back,
        "split": [frame_l, frame_r, back_l, back_r],
        "assembly": assembly, "dummy": dummy, "back_asm": back_asm, "notes": notes,
        "feet": feet, "cover": cover,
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
            L = case_layout(thermal_check=False)  # fit test pieces, room temperature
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


# ---------------------------------------------------------------------------
# Stand (separate part on the VESA pattern) and tip-over check
# ---------------------------------------------------------------------------
# World frame: X = display width, Y = backwards (away from the viewer),
# Z = up from the table. The display leans back TILT_DEG from horizontal:
# world = Rot about X by TILT_DEG applied to display coords, then lifted so
# the lowest point of the case touches the table (Z = 0).

def _tilt():
    return Rot(P.TILT_DEG, 0, 0)


def _world_yz(y, z, dz):
    a = math.radians(P.TILT_DEG)
    return (y * math.cos(a) - z * math.sin(a), y * math.sin(a) + z * math.cos(a) + dz)


def _low_points(parts, z_min, tol=0.05):
    pts = []
    for p in parts:
        for v in p.vertices():
            if v.Z < z_min + tol:
                pts.append((v.X, v.Y))
        for e in p.edges():
            for q in e.positions([i / 8 for i in range(9)]):
                if q.Z < z_min + tol:
                    pts.append((q.X, q.Y))
    return pts


def _hull(pts):
    pts = sorted(set((round(x, 4), round(y, 4)) for x, y in pts))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _inside_margin(pt, hull):
    """Signed distance from pt to the convex hull boundary (> 0 inside)."""
    best = 1e9
    inside = True
    n = len(hull)
    for i in range(n):
        a, b = hull[i], hull[(i + 1) % n]
        ex, ey = b[0] - a[0], b[1] - a[1]
        L2 = ex * ex + ey * ey
        cr = ex * (pt[1] - a[1]) - ey * (pt[0] - a[0])
        if cr < 0:
            inside = False
        t = max(0, min(1, ((pt[0] - a[0]) * ex + (pt[1] - a[1]) * ey) / L2))
        best = min(best, math.hypot(pt[0] - a[0] - t * ex, pt[1] - a[1] - t * ey))
    return best if inside else -best


def _com(items):
    m = sum(w for w, _ in items)
    return m, tuple(sum(w * c[i] for w, c in items) / m for i in range(3))


def _teardrop_cutter(origin, axis, r, depth, tip=(1, 0, 0)):
    """Horizontal-in-print hole: circle + 45-degree point towards `tip` (the
    print's up direction in the part's coords; default world +X, which is up
    after stand_to_print). FDM only; other processes get a round hole."""
    pl = Plane(origin=origin, x_dir=tip, z_dir=axis)
    if not P.FDM:
        return extrude(pl * Circle(r), amount=depth)
    k = 1 / math.sqrt(2)
    td = pl * (Circle(r) + Polygon((r * math.sqrt(2), 0), (r * k, r * k), (r * k, -r * k), align=None))
    return extrude(td, amount=depth)


def build_stand(C=None, extra_masses=None):
    """Stand part + tip-over check. Returns a dict with the part (world
    coords), the print-oriented part, the world assembly and the report."""
    C = C or build_display_case()
    L = C["layout"]
    if not L["vesa_holes"]:
        raise ValueError("VESA_ENABLED is False: the stand attaches to the VESA holes")
    tilt = _tilt()
    case_parts = [tilt * C["frame"], tilt * C["back_asm"]] + ([tilt * C["tray"]] if C.get("tray") else []) \
        + ([tilt * C["cover"]] if C.get("cover") else [])
    glass = [tilt * d for d in C["dummy"]]
    z_min = min(p.bounding_box(optimal=True).min.Z for p in case_parts)
    dz = -z_min + P.TABLE_CLEARANCE  # only the stand touches the table
    lift = Pos(0, 0, dz)
    case_parts = [lift * p for p in case_parts]
    glass = [lift * g for g in glass]

    # payload masses (g) and centres (world)
    items = []
    gv = sum(g.volume for g in glass)
    for g in glass:
        c = g.center()
        items.append((P.MASS_DISPLAY * g.volume / gv, (c.X, c.Y, c.Z)))
    for p in case_parts:
        c = p.center()
        items.append((p.volume / 1000 * P.PRINT_DENSITY, (c.X, c.Y, c.Z)))
    bx = (L["bay"][0] + L["bay"][2]) / 2
    by = (L["bay"][1] + L["bay"][3]) / 2
    wy, wz = _world_yz(by, -P.PLATE_T - P.STANDOFF_H, dz)
    items.append((P.MASS_BOARD, (bx, wy, wz)))
    if extra_masses is not None:  # caller-supplied payload, e.g. an add-on: callable(L, dz) -> [(g, (x, y, z))]
        items += extra_masses(L, dz)
    m_pay, com_pay = _com(items)

    case_low = min(p.bounding_box(optimal=True).min.Z for p in case_parts + glass)
    if case_low < P.TABLE_CLEARANCE - 1e-6:
        raise AssertionError(f"case is {case_low:.2f} mm above the table (< {P.TABLE_CLEARANCE})")
    feet_note = None
    if L.get("feet"):  # removable: taken off to stand; report how low they would be if left on
        F = L["feet"]
        foot_low = min(_world_yz(f["y"] - F["r"], F["z_table"], dz)[1] for f in F["feet"])
        feet_note = (f"standing with the feet left on, the lowest foot is {foot_low:.1f} mm above the table "
                     f"({'OK' if foot_low >= case_low else 'lower than the case: take the feet off to stand'})")

    # stand profile in the world YZ plane, extruded along X
    T = P.STAND_T
    sx0, sy0, sx1, sy1 = L["stand_rect"]
    q0 = _world_yz(sy0, -P.PLATE_T, dz)
    q1 = _world_yz(sy1, -P.PLATE_T, dz)
    # Front end of the base: as far forward as the case allows. Every case
    # point lower than the foot bar (STAND_T) + TABLE_CLEARANCE must stay
    # TABLE_CLEARANCE in front of it. The front brace runs q0 -> g.
    low = [(y, z) for p in case_parts for v in p.vertices() for y, z in [(v.Y, v.Z)]
           if z <= T + P.TABLE_CLEARANCE]
    y_lim = (max(y for y, _ in low) + P.TABLE_CLEARANCE) if low else q0[0]
    g = (y_lim, 0.0)
    y_front = g[0]  # the stand base's front end is the front table contact
    y_foot = 2 * com_pay[1] - y_front  # payload CoM midway front contact .. foot
    y_foot = max(y_foot, g[0] + 3 * T, q1[0] + T)
    f = (y_foot, 0.0)
    pts = [q0, q1, f, g]
    outer = make_face(Polyline(*[(sx0, yy, zz) for yy, zz in pts], close=True))
    inner = offset(outer, -T, kind=Kind.INTERSECTION)
    stand = extrude(outer - inner, amount=sx1 - sx0, dir=(1, 0, 0))
    a = math.radians(P.TILT_DEG)
    axis = Vector(0, math.sin(a), -math.cos(a))  # display -z in world
    for x, y in L["vesa_holes"]:
        oy_, oz_ = _world_yz(y, -P.PLATE_T, dz)
        stand -= _teardrop_cutter(Vector(x, oy_, oz_) - axis * 1, axis, P.M4_CLEAR_D / 2, T + 2)
    # Base / foot bar: by default the stand's own width. If the payload CoM
    # is closer than LATERAL_MARGIN to a side end, the foot bar is lengthened
    # on the side AWAY from the board (cables from the board go down on its
    # side), keeping the total length <= the bed size (it is the print height).
    xc = com_pay[0]
    fx0, fx1 = sx0, sx1
    away_left = P.BOARD_SIDE == "right"
    for _ in range(2):  # payload CoM first; the stand mass shifts it a little
        need = P.LATERAL_MARGIN + 1.0
        if away_left and xc - fx0 < need:
            fx0 = max(xc - need, L["outline"][0], fx1 - min(P.BED_W, P.BED_D))
        if not away_left and fx1 - xc < need:
            fx1 = min(xc + need, L["outline"][2], fx0 + min(P.BED_W, P.BED_D))
        if fx1 - xc < need and away_left or xc - fx0 < need and not away_left:
            break  # the board side would have to grow: reported by the check below
    if (fx0, fx1) != (sx0, sx1):
        foot_face = make_face(Polyline(*[(fx0, yy, zz) for yy, zz in
                                         [(g[0], 0), (f[0], 0), (f[0], T), (g[0], T)]], close=True))
        stand += extrude(foot_face, amount=fx1 - fx0, dir=(1, 0, 0))
    stand.label = "stand"

    m_stand = stand.volume / 1000 * P.PRINT_DENSITY
    c = stand.center()
    contacts = _low_points(case_parts + [stand], 0.0)
    hull = _hull(contacts)
    report = {"payload_mass": m_pay, "payload_com": com_pay, "stand_mass": m_stand, "case_low": case_low,
              "feet_note": feet_note,
              "y_front": y_front, "y_foot": y_foot, "hull": hull, "cases": []}
    for name, its in (("with stand mass", items + [(m_stand, (c.X, c.Y, c.Z))]),
                      ("without stand mass", items)):
        m, com = _com(its)
        report["cases"].append((name, m, com, _inside_margin((com[0], com[1]), hull),
                                com[1] - y_front, y_foot - com[1]))
    bad = [f"{n}: centre of mass {mg:.1f} mm outside the support area" for n, _, _, mg, _, _ in report["cases"]
           if mg <= 0]
    # side-to-side: CoM to the base's X ends (the board sits off to one side)
    report["lateral"] = []
    for n, m, com, *_ in report["cases"]:
        lat = min(com[0] - fx0, fx1 - com[0])
        report["lateral"].append((n, lat))
        if lat < P.LATERAL_MARGIN - 1e-9:
            bad.append(f"{n}: CoM {lat:.1f} mm from the base's side end (< LATERAL_MARGIN {P.LATERAL_MARGIN:g})")
    report["foot_x"] = (fx0, fx1)
    # the stand must not reach into the board, the cables going down from it,
    # or the plug space of its outer long edge (standing posture)
    zb_top = -(P.PLATE_T + P.STANDOFF_H + P.PCB_T + P.BOARD_TOP_H)
    zb_bot = -P.PLATE_T
    bx0, by0, bx1, by1 = L["bay"]
    reach = max(v[2] for v in P.PLUGS.values()) + P.PLUG_BEND_SPACE
    # the board's Y = 0 long edge (ports) is always the bay's right edge (bay_map);
    # with BOARD_SIDE "left" that edge faces the stand
    out_rng = (bx1, bx1 + reach)
    zones = {
        "board (incl. BOARD_TOP_H)": _box(bx0, by0, bx1, by1, zb_top, zb_bot),
        "cables going down": _box(bx0, L["outline"][1] - 80, bx1, by0, zb_top, -(P.PLATE_T + P.STANDOFF_H)),
        "outer-edge plugs": _box(out_rng[0], by0, out_rng[1], by1, zb_top, -(P.PLATE_T + P.STANDOFF_H)),
    }
    report["zones"] = {}
    for name, z in zones.items():
        v = ((lift * (tilt * z)) & stand).volume
        report["zones"][name] = v
        if v > 1e-3:
            bad.append(f"stand reaches into the {name} space ({v:.0f} mm^3)")
    if bad:
        raise AssertionError("Tip-over check:\n  " + "\n  ".join(bad))

    assembly = Compound(label="full_assembly", children=case_parts + glass + [stand])
    return {"stand": stand, "stand_print": stand_to_print(stand), "assembly": assembly,
            "report": report, "case": C, "to_world": lambda part: lift * (tilt * part)}


def stand_to_print(stand):
    """World -> print orientation: on its side, profile flat, world X up."""
    p = Rot(0, -90, 0) * stand
    bb = p.bounding_box()
    p = Pos(-bb.min.X, -bb.min.Y, -bb.min.Z) * p
    p.label = "stand"
    return p


def tip_over_check():
    """Kept for export.py's blocked-items loop: the check now runs in build_stand()."""
    return build_stand()["report"]


# ---------------------------------------------------------------------------
# Printability checks
# ---------------------------------------------------------------------------
def overhang_faces(part, max_deg=P.MAX_OVERHANG_DEG, bed_tol=1e-3):
    """Faces (not on the bed) whose normal points down more than allowed.

    A face is an overhang steeper than `max_deg` (measured from vertical)
    when its normal's Z component < -cos(max_deg). Plane faces: one normal.
    Curved faces: the centre plus a 5 x 5 (u, v) grid, skipping points on
    the bed.
    """
    zmin = part.bounding_box().min.Z
    limit = -cos(radians(max_deg))
    bad = []
    grid = [0.05, 0.27, 0.5, 0.73, 0.95]
    for f in part.faces():
        if f.bounding_box().max.Z <= zmin + bed_tol:
            continue  # sits on the bed
        samples = [f.normal_at(f.center())]
        if f.geom_type.name != "PLANE":  # curved: sample a 5 x 5 grid in (u, v)
            for u in grid:
                for v in grid:
                    try:
                        p = f.position_at(u, v)
                    except Exception:
                        continue
                    if p.Z <= zmin + bed_tol:
                        continue
                    samples.append(f.normal_at(u, v))
        if any(n.Z < limit - 1e-6 for n in samples):
            bad.append(f)
    return bad


def fits_bed(part):
    bb = part.bounding_box()
    w, d = sorted((bb.size.X, bb.size.Y))
    bw, bd = sorted((P.BED_W, P.BED_D))
    return w <= bw and d <= bd, (bb.size.X, bb.size.Y, bb.size.Z)
