"""Case feet (owner decision, DECISIONS.md 67-69): four feet on the back of
the case, so it can lie flat on its back with the board (or the driver board
and its cables) plugged in. Front coords like the rest of the case; the
feet stick out of the back (z < 0), and lying flat the table is the plane
through the foot ends.

Height (derived): the foot end must be FOOT_MARGIN below the lowest thing
behind the case: the bay envelope (board top + BOARD_TOP_H) and every
enabled board's cable plug + PLUG_BEND_SPACE (plug_envelope).

Removable (owner decision): the case carries only a seat per foot, an M2.5
heat-set insert in a FOOT_SEAT_H boss on the back plate, or straight in the
board tray (TRAY_T thick). Each foot is a separate printed post
(`case_foot`, 4 off, one STL), fixed by one M2.5 x FOOT_SCREW_L from its
free end, the head sunk in a counterbore. Fit them to lie the case flat;
take them off to stand it or hang it on the wall.

FEET_STYLE:
  "printed" - the post end is the foot;
  "bumper"  - the post is shorter by the pad's protrusion and has a shallow
              seat (BUMPER_SEAT_DEPTH) for a silicone bumper pad, which also
              covers the screw head.
The foot prints seat face down (no overhang: a cylinder, a counterbore that
opens upwards).

Placement: one foot per quarter of the case, as close to that corner as
the clearance rules allow (feet_layout docstring).
"""

import math

from build123d import Align, Cylinder, Pos

import params as P
import stand as S


def collar_top():
    return max(P.PLATE_T, 2 * P.FPC_MIN_BEND_R) - P.PLATE_T


def lowest_behind(L, boards):
    """Lowest z (display coords, most negative) of anything behind the case
    that must not touch the table: [(what, z)]."""
    out = [("bay envelope (board top + BOARD_TOP_H)", -(P.PLATE_T + P.STANDOFF_H + P.PCB_T + P.BOARD_TOP_H))]
    if L.get("cover"):  # the board cover's lid sits further out than the board
        out.append(("board cover lid", L["cover"]["z"]["lid_top"]))
    for b in boards:
        for con in (b.connectors or ()):
            if con.kind in P.PLUGS:
                e = S.plug_envelope(L, b, con, boards)
                out.append((f"{b.name} {con.name} plug + bend space", e[2]))
    return out


def feet_layout(L, boards=None):
    """Foot positions and heights. Every candidate on a 0.5 mm grid in a
    quarter of the case is tested against (plan view, foot circle grown by
    FOOT_GAP): the board bay, the outer-edge plug zone and the cables-down
    zone of the stand check (feet reach past the board), the stand footprint
    (+ WALL), the FPC slot collars, ribs, vents, keyholes (+ WALL), frame screw
    heads and washers, the touch FPC run and adapter, the top-edge band's
    arm zone, the back plate split; a foot is either fully on the board tray
    (clear of its openings, inserts and screw pads) or fully off it; standing
    on the stand, a foot must not be lower than the case's own bottom edge.
    The valid candidate nearest the quarter's outline corner is used."""
    import boards as B
    boards = boards if boards is not None else B.ENABLED_BOARDS
    r = P.FOOT_D / 2
    gp = P.FOOT_GAP
    low = lowest_behind(L, boards)
    z_low = min(z for _, z in low)
    z_table = z_low - P.FOOT_MARGIN  # foot end (incl. a bumper pad)
    pad = (P.BUMPER_H - P.BUMPER_SEAT_DEPTH) if P.FEET_STYLE == "bumper" else 0.0
    if P.FEET_STYLE not in ("printed", "bumper"):
        raise ValueError(f"FEET_STYLE must be 'printed' or 'bumper', got {P.FEET_STYLE!r}")
    z_post = z_table + pad  # end of the printed post
    ox0, oy0, ox1, oy1 = L["outline"]
    orr = L["outline_r"]
    tray = L.get("tray")
    bx0, by0, bx1, by1 = L["bay"]
    reach = max(v[2] for v in P.PLUGS.values()) + P.PLUG_BEND_SPACE
    rects = [("board bay", L["bay"]),
             ("outer-edge plug zone", (bx1, by0, bx1 + reach, by1)),
             ("cables-down zone", (bx0, oy0 - 80, bx1, by0)),
             ("touch FPC run", L["touch_run"]["band"])]
    if L["stand_rect"]:
        rects.append(("stand footprint", S._grow(L["stand_rect"], P.WALL)))
    rects += [(f"{k} slot collar", c) for k, c in L["collars"].items()]
    rects += [("rib", rb) for rb in L["ribs"]] + [("vent", v) for v in L["vents"]]
    kr = P.KEYHOLE_HEAD_D / 2
    rects += [("keyhole", S._grow((x - kr, y - kr, x + kr, y + P.KEYHOLE_SLOT_L + kr), P.WALL))
              for x, y in L["keyholes"]]
    # top-edge band kept free for an add-on hook (params.TOP_EDGE_KEEP)
    arm_y = L["outline"][3] - P.TOP_EDGE_KEEP
    rects.append(("top-edge band", (ox0, arm_y - P.TOP_EDGE_GAP, ox1, oy1)))
    circles = [("frame screw head", x, y, P.SCREW_HEAD_KEEP_D / 2) for x, y in L["frame_screws"]]
    circles.append(("touch adapter", *L["touch_run"]["adapter"], 0.0))
    # standing: no lower than the plate's bottom edge with the collar height
    a = math.radians(P.TILT_DEG)
    ref = oy0 * math.sin(a) - (P.PLATE_T + collar_top()) * math.cos(a)

    def why_not(x, y):
        if x - r < ox0 + orr or x + r > ox1 - orr or y - r < oy0 + orr or y + r > oy1 - orr:
            return "outline"
        for n, rc in rects:
            if S._rect_dist(x, y, rc) < r + gp:
                return n
        for n, cx, cy, cr in circles:
            if math.hypot(x - cx, y - cy) < r + cr + gp:
                return n
        if (y - r) * math.sin(a) + z_table * math.cos(a) < ref:
            return "standing: lower than the case's bottom edge"
        if tray:
            tb = tray["box"]
            on = tb[0] + r <= x <= tb[2] - r and tb[1] + r <= y <= tb[3] - r
            if on:
                for n, op in tray["openings"]:
                    if S._rect_dist(x, y, op) < r + gp:
                        return f"tray {n} opening"
                for mx, my in tray["mounts"]:
                    if math.hypot(x - mx, y - my) < r + tray["boss_r"]:
                        return "tray insert"
                for sx, sy in tray["supports"]:
                    if math.hypot(x - sx, y - sy) < r + tray["pad_r"] + gp:
                        return "tray screw"
                return None
            if S._rect_dist(x, y, tb) < r + gp:
                return "tray edge"
        if abs(x - L["split_back"]) < r + gp:
            return "back plate split"
        return None

    cx, cy = P.COVER_W / 2, P.COVER_H / 2
    feet = []
    step = 0.5
    for qx, qy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        corner = (ox0 if qx < 0 else ox1, oy0 if qy < 0 else oy1)
        best = None
        nx, ny = int((ox1 - ox0) / 2 / step), int((oy1 - oy0) / 2 / step)
        for i in range(nx):
            x = cx + qx * (i * step)
            for j in range(ny):
                y = cy + qy * (j * step)
                d = math.hypot(x - corner[0], y - corner[1])
                if best is not None and d >= best[0]:
                    continue
                if why_not(x, y) is None:
                    best = (d, x, y)
        if best is None:
            raise AssertionError(f"case feet: no free spot in the quarter towards {corner}")
        x, y = best[1], best[2]
        on_tray = bool(tray) and tray["box"][0] + r <= x <= tray["box"][2] - r and \
            tray["box"][1] + r <= y <= tray["box"][3] - r
        base = tray["z1"] if on_tray else -P.PLATE_T
        feet.append({"x": x, "y": y, "host": "tray" if on_tray else "back_plate", "z_base": base})
    return {"feet": feet, "r": r, "z_table": z_table, "z_post": z_post, "pad": pad, "low": low, "z_low": z_low,
            "height": -P.PLATE_T - z_table, "why_not": why_not}


def seat_z(f):
    """Display z of a foot's seat face (where the foot's base sits)."""
    return -(P.PLATE_T + (P.TRAY_T if f["host"] == "tray" else P.FOOT_SEAT_H))


def foot_length(L):
    """Length of the removable foot (one part for all four)."""
    F = L["feet"]
    lens = {round(seat_z(f) - F["z_post"], 6) for f in F["feet"]}
    if len(lens) != 1:
        raise AssertionError(f"case feet: different foot lengths {sorted(lens)} (TRAY_T != FOOT_SEAT_H)")
    return lens.pop()


def check_foot_screw(L):
    """M2.5 x FOOT_SCREW_L + washer through the foot floor into the seat
    insert: a standard length, 2..INSERT_LENGTH engagement, blind seat hole."""
    eng = P.FOOT_SCREW_L - P.WASHER_T - P.FOOT_FLOOR
    bad = []
    if P.FOOT_SCREW_L not in P.SCREW_LENGTHS:
        bad.append(f"FOOT_SCREW_L {P.FOOT_SCREW_L} not a standard length")
    if not P.INSERT_LENGTH / 2 <= eng <= P.INSERT_LENGTH:
        bad.append(f"foot screw engagement {eng:.1f} outside {P.INSERT_LENGTH / 2}..{P.INSERT_LENGTH}")
    if seat_hole_depth() > min(P.FOOT_SEAT_H, P.TRAY_T) - 0.4:
        bad.append("foot seat hole would break through into the case")
    if foot_length(L) - P.FOOT_FLOOR < P.SCREW_HEAD_K + P.WASHER_T + (P.BUMPER_SEAT_DEPTH if L["feet"]["pad"] else 0):
        bad.append("foot too short for the counterbore")
    if bad:
        raise AssertionError("Case foot screw:\n  " + "\n  ".join(bad))
    return eng


def seat_hole_depth():
    return P.INSERT_LENGTH + 0.5  # insert + 0.5 below it, blind


def add_feet(part, L, host, to_print=None):
    """Add the foot SEATS of `host` ("back_plate" / "tray") to `part`: a boss
    with an insert hole on the back plate, an insert hole in the tray.
    Back plate: print coords (back view, outer face at z = PLATE_T, up);
    tray: assembly coords (plate side at z1, outer face at z1 - TRAY_T)."""
    F = L["feet"]
    r = F["r"]
    up = (Align.CENTER, Align.CENTER, Align.MIN)
    down = (Align.CENTER, Align.CENTER, Align.MAX)
    hd = seat_hole_depth()
    for f in F["feet"]:
        if f["host"] != host:
            continue
        if host == "back_plate":
            x, z0 = S.to_back(f["x"]), P.PLATE_T
            part += Pos(x, f["y"], z0) * Cylinder(r, P.FOOT_SEAT_H, align=up)
            part -= Pos(x, f["y"], z0 + P.FOOT_SEAT_H - hd) * Cylinder(P.INSERT_HOLE_D / 2, hd + 1, align=up)
        else:
            zo = f["z_base"] - P.TRAY_T  # tray outer face
            part -= Pos(f["x"], f["y"], zo - 1) * Cylinder(P.INSERT_HOLE_D / 2, hd + 1, align=up)
    return part


def build_foot(L):
    """One removable foot in PRINT orientation: seat face on the bed (z = 0),
    free end up; clearance hole through the floor, counterbore from the
    free end, bumper seat at the free end for FEET_STYLE "bumper"."""
    F = L["feet"]
    r, h = F["r"], foot_length(L)
    up = (Align.CENTER, Align.CENTER, Align.MIN)
    foot = Cylinder(r, h, align=up)
    foot -= Pos(0, 0, -1) * Cylinder(P.SCREW_CLEAR_D / 2, h + 2, align=up)
    foot -= Pos(0, 0, P.FOOT_FLOOR) * Cylinder(P.FOOT_CB_D / 2, h, align=up)
    foot -= S._ef_chamfer(0, 0, P.SCREW_CLEAR_D / 2, 0)
    if F["pad"]:
        seat_r = P.BUMPER_D / 2 + P.FOOT_SEAT_GAP
        foot -= Pos(0, 0, h - P.BUMPER_SEAT_DEPTH) * Cylinder(seat_r, P.BUMPER_SEAT_DEPTH + 1, align=up)
    foot.label = "case_foot"
    return foot


def feet_in_assembly(L, foot=None):
    """The four feet placed on their seats (display coords), for the
    assembly and the interference check."""
    from build123d import Rot
    foot = foot or build_foot(L)
    out = []
    for i, f in enumerate(L["feet"]["feet"]):
        p = Pos(f["x"], f["y"], seat_z(f)) * Rot(180, 0, 0) * foot
        p.label = f"case_foot_{i + 1}"
        out.append(p)
    return out


def check_feet_flat(L, boards=None):
    """Flat posture (lying on the feet, stand removed): nothing but the feet
    touches the table. Asserts (returns problems, ok lines):
      - the bay envelope (board + BOARD_TOP_H) and every plug + bend space
        stay >= FOOT_MARGIN above the table;
      - the frame, back plate, collars, ribs, rail, tray and every other case
        feature stay above the foot ends (they are all within the slot collar
        / tray / rib height of the plate);
      - the centre of the display and the board bay centre lie inside the
        feet's support polygon with at least a foot radius to spare;
      - no foot sits on an FFC path (band + FFC_STANDOFF_CLEARANCE) or on a
        plug envelope (plan view)."""
    import boards as B
    boards = boards if boards is not None else B.ENABLED_BOARDS
    F = L["feet"]
    problems, ok = [], []
    zt = F["z_table"]
    for what, z in lowest_behind(L, boards):
        gap = z - zt
        (ok if gap >= P.FOOT_MARGIN - 1e-9 else problems).append(
            f"flat on the feet: {what} {gap:.2f} mm above the table (min FOOT_MARGIN {P.FOOT_MARGIN:g})")
    case_low = -(P.PLATE_T + max(collar_top(), P.RIB_H, P.TOP_RAIL_H,
                                 (P.TRAY_T if P.TRAY_ENABLED else 0.0)))
    if case_low - zt < P.FOOT_MARGIN - 1e-9:
        problems.append(f"flat: a case feature is only {case_low - zt:.2f} mm above the table")
    pts = [(f["x"], f["y"]) for f in F["feet"]]
    hull = S._hull(pts)
    for name, p in (("display centre", (P.COVER_W / 2, P.COVER_H / 2)),
                    ("board bay centre", ((L["bay"][0] + L["bay"][2]) / 2, (L["bay"][1] + L["bay"][3]) / 2))):
        m = S._inside_margin(p, hull)
        (ok if m >= F["r"] else problems).append(f"flat: {name} {m:.1f} mm inside the feet (min a foot radius "
                                                 f"{F['r']:.2f})")
    for f in F["feet"]:
        for bn, cn, path, hw, _ in L.get("ffc_paths", []):
            for (p0x, p0y), (p1x, p1y) in zip(path, path[1:]):
                n = max(2, int(math.hypot(p1x - p0x, p1y - p0y) / 0.25))
                d = min(math.hypot(p0x + (p1x - p0x) * i / n - f["x"], p0y + (p1y - p0y) * i / n - f["y"])
                        for i in range(n + 1))
                if d < F["r"] + hw + P.FFC_STANDOFF_CLEARANCE:
                    problems.append(f"foot ({f['x']:.1f}, {f['y']:.1f}) on the {bn} {cn} FFC path")
        for b in boards:
            for con in (b.connectors or ()):
                if con.kind in P.PLUGS:
                    e = S.plug_envelope(L, b, con, boards)
                    if S._rect_dist(f["x"], f["y"], (e[0], e[1], e[3], e[4])) < F["r"] + P.TABLE_CLEARANCE:
                        problems.append(f"foot ({f['x']:.1f}, {f['y']:.1f}) in the {b.name} {con.name} plug space")
    return problems, ok
