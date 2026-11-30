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
  back plate  - inner face down, board bosses up.
"""

from math import cos, radians

from build123d import Align, Box, Compound, Cone, Cylinder, Pos, RectangleRounded, Rot, extrude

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
    if P.STANDOFF_H is not None and P.HOLE_MODE == "insert" and P.BOSS_H < P.STANDOFF_H:
        notes.append(f"BOSS_H {P.BOSS_H} < STANDOFF_H {P.STANDOFF_H}: board underside may hit the plate.")
    if P.STANDOFF_H is None:
        notes.append("STANDOFF_H (clearance needed under the boards) unknown; boards sit on the bosses.")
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
    feats = [(f"{b.name} mount", x, (boss_d(hole_d[b.name]) if P.HOLE_MODE == "insert" else hole_d[b.name]) / 2)
             for b, x, y in L["board_holes"]]
    feats += [("frame screw boss", x, sb / 2) for x, y in L["frame_screws"]]
    feats += [("rib", (a + c) / 2, (c - a) / 2) for a, b, c, d in L["ribs"]]
    feats += [("vent", x, r) for x, r in L.get("vents_x", [])]  # vents not modelled yet
    L["split_features"] = feats
    check_splits(L)
    check_frame_bosses(L)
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
    board bosses up. Use back_plate_to_assembly() to place it behind the frame."""
    x0, y0, x1, y1 = L["outline"]
    t = P.PLATE_T
    plate = _rbox(to_back(x1), y0, to_back(x0), y1, L["outline_r"], 0, t)
    for x, y in L["frame_screws"]:
        plate -= Pos(to_back(x), y, t / 2) * Cylinder(P.SCREW_CLEAR_D / 2, t * 3)
    for x0, y0, x1, y1 in L["ribs"]:
        plate += _box(to_back(x1), y0, to_back(x0), y1, t, t + P.RIB_H)
    plate = add_board_mounts(plate, [(b, to_back(x), y) for b, x, y in L["board_holes"]], t)
    plate.label = "back_plate"
    return plate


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
    notes.append("Touch FPC and LCM FPC pass-throughs not cut yet (FPC_MIN_BEND_R is None; exit zone known: LCM_FPC_ZONE).")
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
