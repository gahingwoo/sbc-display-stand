"""Case feet (owner decision, DECISIONS.md 67-69): four feet on the back of
the case, so it can lie flat on its back with the board (or the driver board
and its cables) plugged in. Front coords like the rest of the case; the
feet stick out of the back (z < 0), and lying flat the table is the plane
through the foot ends.

Height (derived): the foot end must be FOOT_MARGIN below the lowest thing
behind the case: the bay envelope (board top + BOARD_TOP_H) and every
enabled board's cable plug + PLUG_BEND_SPACE (plug_envelope).

FEET_STYLE:
  "printed" - the post end is the foot;
  "bumper"  - the post is shorter by the pad's protrusion and has a shallow
              seat (BUMPER_SEAT_DEPTH) for a silicone bumper pad.
Feet over the board tray grow from the tray, the others from the back
plate; both print with the feet up (no overhang: a cylinder and a seat that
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
    heads and washers, the touch FPC run and adapter, the top clip's snap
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
    # top clip: snap arm + hook zone along the whole top edge
    arm_y = L["outline"][3] - P.RAIL_W - P.CLIP_GAP - P.CLIP_ARM_T - P.CLIP_HOOK
    rects.append(("top clip snap arm", (ox0, arm_y - P.CLIP_GAP, ox1, oy1)))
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


def add_feet(part, L, host, to_print=None):
    """Add the feet of `host` ("back_plate" / "tray") to `part`.
    Back plate: print coords (back view, outer face at z = PLATE_T, up);
    tray: assembly coords (board side at z1, posts towards -z)."""
    F = L["feet"]
    r = F["r"]
    up = (Align.CENTER, Align.CENTER, Align.MIN)
    down = (Align.CENTER, Align.CENTER, Align.MAX)
    seat_r = P.BUMPER_D / 2 + P.FOOT_SEAT_GAP
    for f in F["feet"]:
        if f["host"] != host:
            continue
        h = f["z_base"] - F["z_post"]  # post length
        if host == "back_plate":
            x, z0 = S.to_back(f["x"]), P.PLATE_T
            part += Pos(x, f["y"], z0) * Cylinder(r, h, align=up)
            if F["pad"]:
                part -= Pos(x, f["y"], z0 + h - P.BUMPER_SEAT_DEPTH) * Cylinder(
                    seat_r, P.BUMPER_SEAT_DEPTH + 1, align=up)
        else:
            z0 = f["z_base"]
            part += Pos(f["x"], f["y"], z0 + 0.01) * Cylinder(r, h + 0.01, align=down)
            if F["pad"]:
                part -= Pos(f["x"], f["y"], z0 - h + P.BUMPER_SEAT_DEPTH) * Cylinder(
                    seat_r, P.BUMPER_SEAT_DEPTH + 1, align=down)
    return part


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
    case_low = -(P.PLATE_T + max(collar_top(), P.RIB_H, P.CLIP_HOOK,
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
