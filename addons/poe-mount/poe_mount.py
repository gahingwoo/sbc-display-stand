"""Optional PoE splitter mount: a printed cradle on the back plate's outer
face for a small 802.3af PoE -> USB-C splitter (params "PoE splitter").

Cradle (display front coords, x right, y up, z towards the viewer; the back
plate's outer face is z = -PLATE_T, the cradle grows towards -z):
  floor      - on the plate, 4 M2.5 heat-set inserts in through-holes,
               screwed from inside the case (heads in the gap behind the
               LCM, like the board standoff screws)
  side walls - locate the splitter in x, half its height
  end lips   - POE_END_LIP_H stops at both ends, below the RJ45 / USB-C
               openings: the bottom one takes the pull of unplugging, the
               top one the push of plugging the RJ45 in
  tie tunnels- 2 tunnels across the floor, open to the plate side, with a
               45-degree roof: a cable tie goes under the floor, up outside
               the side walls and over the splitter. No glue, and the tie
               takes up the tolerance of the ASSUMED outline.
The RJ45 entry faces DOWN (-y); the USB-C cable leaves the top end.

Placement (rule, not by hand): left of the stand, as far left as the
short-edge frame screw head allows (one WALL), as high as the left wall-mount
keyhole and the USB-C exit allow, because the RJ45 plug + bend space below
it must clear the table when standing.

Printing: floor down (the face against the plate on the bed). Walls are
vertical, holes vertical, the tunnels' roofs are 45 degrees: no supports.
"""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _d in (os.path.join(_HERE, "..", "..", "src"), _HERE):
    _d = os.path.abspath(_d)
    if _d not in sys.path:
        sys.path.insert(0, _d)

import math

from build123d import Align, Cone, Cylinder, Polyline, Pos, Rot, extrude, make_face

import boards as B  # noqa: E402
import poe_params as P  # noqa: E402  (core params + this add-on's)
import stand as S  # noqa: E402


def _prism_yz(pts, x0, x1):
    """Polygon in the (y, z) plane, extruded along X from x0 to x1."""
    face = make_face(Polyline(*[(x0, y, z) for y, z in pts], close=True))
    return extrude(face, amount=x1 - x0, dir=(1, 0, 0))


def _seg_dist(p, q, a, b):
    """Shortest distance between segments p-q and a-b (plan view)."""
    def pt_seg(c, s0, s1):
        dx, dy = s1[0] - s0[0], s1[1] - s0[1]
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((c[0] - s0[0]) * dx + (c[1] - s0[1]) * dy) / L2))
        return math.hypot(c[0] - s0[0] - t * dx, c[1] - s0[1] - t * dy)

    def cross(o, u, v):
        return (u[0] - o[0]) * (v[1] - o[1]) - (u[1] - o[1]) * (v[0] - o[0])
    d1, d2 = cross(a, b, p), cross(a, b, q)
    d3, d4 = cross(p, q, a), cross(p, q, b)
    if d1 * d2 < 0 and d3 * d4 < 0:
        return 0.0
    return min(pt_seg(p, a, b), pt_seg(q, a, b), pt_seg(a, p, q), pt_seg(b, p, q))


def _seg_rect_dist(p, q, rect, step=0.25):
    n = max(2, int(math.hypot(q[0] - p[0], q[1] - p[1]) / step))
    return min(S._rect_dist(p[0] + (q[0] - p[0]) * i / n, p[1] + (q[1] - p[1]) * i / n, rect) for i in range(n + 1))


def keyhole_openings(L):
    """Keyhole cut-outs on the outer face: head hole + shank slot (rects)."""
    kr, sw = P.KEYHOLE_HEAD_D / 2, P.KEYHOLE_SLOT_W / 2
    return [(x - kr, y - kr, x + kr, y + P.KEYHOLE_SLOT_L + sw) for x, y in L["keyholes"]]


def clip_arm_zone(L):
    """Where the optional top clip's snap arm + hook sit behind the back plate
    (whole width, conservative): from the hook's lead-in up to the top edge."""
    return (L["outline"][0], L["outline"][3] - P.TOP_EDGE_KEEP, L["outline"][2], L["outline"][3])


def route_channel_y(L):
    """Centre of the free band above the keyhole openings and below the top
    row of frame screw heads: where the USB-C cable crosses the case."""
    top_k = max(r[3] for r in keyhole_openings(L))
    y_top_row = max(y for _, y in L["frame_screws"])
    heads = y_top_row - P.SCREW_HEAD_KEEP_D / 2
    lim = min(heads, clip_arm_zone(L)[1])
    return (top_k + lim) / 2, top_k, lim


def mount_layout(L):
    """Every derived number of the PoE mount (front coords). Runs the plan
    checks (asserts). """
    T, fit = P.WALL, P.POE_FIT_CLEARANCE
    sw, sl, sh = P.POE_SPLITTER
    tie_w = P.POE_TIE[0] + 2 * P.POE_TIE_CLEARANCE
    tie_h = P.POE_TIE[1] + 2 * P.POE_TIE_CLEARANCE
    floor = max(P.BOSS_H, tie_h + tie_w / 2 + T)  # derived: insert / tunnel + roof + WALL above it
    W, H = sw + 2 * fit + 2 * T, sl + 2 * fit + 2 * T  # cradle outer footprint
    zp = -P.PLATE_T  # plate outer face
    head_r = P.SCREW_HEAD_KEEP_D / 2
    y_row_lo = min(y for _, y in L["frame_screws"])
    y_row_hi = max(y for _, y in L["frame_screws"])

    # x: one WALL right of the left short-edge frame screw head(s)
    left = [x for x, y in L["frame_screws"] if x < L["split_back"] and y_row_lo < y < y_row_hi]
    x0 = max([L["outline"][0] + L["outline_r"]] + [x + head_r + T for x in left])
    x1 = x0 + W
    cx = (x0 + x1) / 2

    # y: as high as the keyholes (one WALL below a head hole whose column the
    # cradle overlaps) and the USB-C exit + bend space below the cable channel allow
    y_c, _, _ = route_channel_y(L)
    y1_lim = [y_c - P.PLUG_BEND_SPACE - P.POE_USBC_EXIT[2] + fit + T]  # cradle top from the exit
    for k in keyhole_openings(L):
        if k[0] - T < x1 and x0 < k[2] + T:
            y1_lim.append(k[1] - T)
    y1 = min(y1_lim)
    y0 = y1 - H
    body = (x0 + T + fit, y0 + T + fit, x1 - T - fit, y1 - T - fit)  # splitter in plan
    z_floor = zp - floor  # splitter rests here
    zc = z_floor - sh / 2  # splitter centre (jack / exit centred on the end faces, ASSUMED)

    # RJ45 plug + bend space below the splitter, USB-C exit above it (3D boxes)
    rw, rt, rl = P.POE_RJ45_PLUG
    rj45 = (cx - rw / 2, body[1] - rl - P.PLUG_BEND_SPACE, zc - rt / 2, cx + rw / 2, body[1], zc + rt / 2)
    ew, et, el = P.POE_USBC_EXIT
    exit_ = (cx - ew / 2, body[3], zc - et / 2, cx + ew / 2, body[3] + el, zc + et / 2)

    # 4 inserts, one WALL clear of the walls / lips (through the floor)
    k = T + P.INSERT_HOLE_D / 2 + T
    screws = [(x, y) for x in (x0 + k, x1 - k) for y in (y0 + k, y1 - k)]
    # tie tunnels at the quarter points of the splitter
    tunnels = [body[1] + sl * f for f in (0.25, 0.75)]

    M = {"footprint": (x0, y0, x1, y1), "body": body, "cx": cx, "floor": floor, "zp": zp, "z_floor": z_floor,
         "zc": zc, "wall_h": sh / 2, "lip_h": P.POE_END_LIP_H, "rj45": rj45, "exit": exit_, "screws": screws,
         "tunnels": tunnels, "tie_slot": (tie_w, tie_h), "y_c": y_c,
         "z_body": (z_floor - sh, z_floor)}
    M["plan_checks"] = check_plan(L, M)
    return M


def _obstacles(L, boards=None):
    """Plan-view keep-outs on the back plate's outer face: [(name, rect)]."""
    boards = boards if boards is not None else B.ENABLED_BOARDS
    bx0, by0, bx1, by1 = L["bay"]
    reach = max(v[2] for v in P.PLUGS.values()) + P.PLUG_BEND_SPACE
    out = [("stand footprint", L["stand_rect"]), ("board bay", L["bay"]),
           ("bay outer-edge plug zone", (bx1, by0, bx1 + reach, by1)),
           ("touch FPC run", L["touch_run"]["band"]), ("top clip rail", (L["outline"][0], L["outline"][3] - P.TOP_RAIL_W,
                                                                          L["outline"][2], L["outline"][3]))]
    out += [(f"{k} FPC slot collar", c) for k, c in L["collars"].items()]
    out += [("rib", r) for r in L["ribs"]]
    out += [("vent", v) for v in L["vents"]]
    out += [("keyhole", r) for r in keyhole_openings(L)]
    return out


def check_plan(L, M):
    """Assert the cradle, the splitter, the RJ45 plug space and the USB-C
    exit keep one WALL clear of every keep-out on the back plate, the screws
    are placed like the board screws, and the end lips stay below the plug
    openings. Returns the report lines."""
    T = P.WALL
    head_r = P.SCREW_HEAD_KEEP_D / 2
    bad, rep = [], []
    fp = M["footprint"]
    plan = {"cradle": fp, "RJ45 plug + bend space": M["rj45"][:2] + M["rj45"][3:5],
            "USB-C exit": M["exit"][:2] + M["exit"][3:5]}
    ox0, oy0, ox1, oy1 = L["outline"]
    if fp[0] < ox0 or fp[2] > ox1 or fp[1] < oy0 or fp[3] > oy1:
        bad.append(f"cradle {fp} leaves the back plate")
    for what, r in plan.items():
        gap = 1e9
        for name, o in _obstacles(L):
            if _rect_gap(r, o) < T - 1e-9:
                bad.append(f"{what} {tuple(round(v, 2) for v in r)} within WALL of the {name}")
            gap = min(gap, _rect_gap(r, o))
        for fx, fy in L["frame_screws"]:
            d = S._rect_dist(fx, fy, r) - head_r
            if d < T - 1e-9:
                bad.append(f"{what} within WALL of the frame screw head ({fx:.2f}, {fy:.2f})")
            gap = min(gap, d)
        rep.append(f"{what}: nearest keep-out {gap:.2f} mm (min WALL {T:g})")
    # screws from inside: like the board screws (same head, already checked
    # against the LCM: head_lcm_gap), inside the LCM pocket, off frame bosses,
    # VESA heads, the keyhole head travel and the back plate split
    kr = P.KEYHOLE_HEAD_D / 2
    m4 = P.M4_HEAD_KEEP_D / 2
    for x, y in M["screws"]:
        if S._rect_dist(x, y, S._grow(L["pocket_lcm"], -head_r)) > 0:
            bad.append(f"screw ({x:.2f}, {y:.2f}): head not inside the LCM pocket")
        for fx, fy in L["frame_screws"]:
            if math.hypot(x - fx, y - fy) < head_r + L["frame_boss_d"] / 2:
                bad.append(f"screw ({x:.2f}, {y:.2f}) head on the frame boss ({fx:.2f}, {fy:.2f})")
        for vx, vy in L["vesa_holes"]:
            if math.hypot(x - vx, y - vy) < head_r + m4:
                bad.append(f"screw ({x:.2f}, {y:.2f}) head on a VESA M4 head")
        for _, bx, by in L["board_holes"]:
            if math.hypot(x - bx, y - by) < 2 * head_r:
                bad.append(f"screw ({x:.2f}, {y:.2f}) head on a board screw head")
        for kx, ky in L["keyholes"]:
            travel = (kx - kr, ky - kr, kx + kr, ky + P.KEYHOLE_SLOT_L + kr)
            if S._rect_dist(x, y, travel) < head_r + T:
                bad.append(f"screw ({x:.2f}, {y:.2f}) within WALL of the keyhole head travel")
        if abs(x - L["split_back"]) < head_r + T:
            bad.append(f"screw ({x:.2f}, {y:.2f}) on the back plate split")
    eng = P.POE_SCREW_L - P.WASHER_T - P.PLATE_T - (M["floor"] - P.INSERT_LENGTH)
    rep.append(f"M2.5x{P.POE_SCREW_L} + washer from inside: {eng:.1f} mm into the {P.INSERT_LENGTH:g} mm insert "
               f"(insert flush with the floor top, floor {M['floor']:.1f}); head as the board screws, "
               f"{L['head_lcm_gap']:.2f} mm to the LCM")
    if P.POE_SCREW_L not in P.SCREW_LENGTHS:
        bad.append(f"POE_SCREW_L {P.POE_SCREW_L} not a standard length")
    if not (P.INSERT_LENGTH / 2 <= eng <= P.INSERT_LENGTH):
        bad.append(f"PoE screw engagement {eng:.1f} outside {P.INSERT_LENGTH / 2}..{P.INSERT_LENGTH}")
    # end lips below the openings (plugs centred on the end faces, ASSUMED)
    sh = P.POE_SPLITTER[2]
    for what, t in (("RJ45 plug", P.POE_RJ45_PLUG[1]), ("USB-C exit", P.POE_USBC_EXIT[1])):
        low = sh / 2 - t / 2
        if M["lip_h"] > low - 1e-9:
            bad.append(f"end lip {M['lip_h']:g} reaches the {what} ({low:.2f} above the floor)")
        rep.append(f"end lip {M['lip_h']:g} mm, {what} starts {low:.2f} mm above the floor")
    # tunnel roof leaves WALL of floor above it
    tw, th = M["tie_slot"]
    if M["floor"] - (th + tw / 2) < T - 1e-9:
        bad.append("tie tunnel roof leaves less than WALL of floor")
    for y in M["tunnels"]:
        for sx, sy in M["screws"]:
            if abs(y - sy) < tw / 2 + P.INSERT_HOLE_D / 2 + T:
                bad.append(f"tie tunnel at y {y:.2f} within WALL of the insert at ({sx:.2f}, {sy:.2f})")
    if bad:
        raise AssertionError("PoE mount (plan):\n  " + "\n  ".join(bad))
    return rep


def _rect_gap(a, b):
    """Gap between two rects (0 if they touch or overlap)."""
    dx = max(b[0] - a[2], a[0] - b[2], 0)
    dy = max(b[1] - a[3], a[1] - b[3], 0)
    return math.hypot(dx, dy)


def build_mount(M):
    """The cradle in display coords (assembly position)."""
    x0, y0, x1, y1 = M["footprint"]
    zp, zf = M["zp"], M["z_floor"]
    T = P.WALL
    part = S._box(x0, y0, x1, y1, zf, zp)  # floor
    zw = zf - M["wall_h"]
    part += S._box(x0, y0, x0 + T, y1, zw, zf) + S._box(x1 - T, y0, x1, y1, zw, zf)  # side walls
    zl = zf - M["lip_h"]
    part += S._box(x0, y0, x1, y0 + T, zl, zf) + S._box(x0, y1 - T, x1, y1, zl, zf)  # end lips
    tw, th = M["tie_slot"]
    for y in M["tunnels"]:  # open towards the plate, 45-degree roof
        part -= _prism_yz([(y - tw / 2, zp + 0.01), (y + tw / 2, zp + 0.01), (y + tw / 2, zp - th),
                           (y, zp - th - tw / 2), (y - tw / 2, zp - th)], x0 - 1, x1 + 1)
    r, c = P.INSERT_HOLE_D / 2, P.EF_CHAMFER
    for x, y in M["screws"]:
        part -= Pos(x, y, zp + 1) * Cylinder(r, M["floor"] + 2, align=(Align.CENTER, Align.CENTER, Align.MAX))
        # elephant-foot chamfer on the bed side (the face against the plate)
        part -= Pos(x, y, zp + 0.01) * Cone(r, r + c + 0.01, c + 0.01, align=(Align.CENTER, Align.CENTER, Align.MAX))
    part.label = "poe_mount"
    return part


def splitter_dummy(M):
    b = M["body"]
    d = S._box(b[0], b[1], b[2], b[3], *M["z_body"])
    d.label = "poe_splitter"
    return d


def mount_to_print(part):
    """Display coords -> print orientation: the face against the plate on the
    bed (180 degrees about Y)."""
    p = Rot(0, 180, 0) * part
    bb = p.bounding_box()
    p = Pos(-bb.min.X, -bb.min.Y, -bb.min.Z) * p
    p.label = part.label
    return p


def mass_items(L, dz):
    """[(grams, world centre)] of the splitter and the cradle, for the tip check."""
    M = mount_layout(L)
    out = []
    for g, part in ((P.POE_SPLITTER_MASS, splitter_dummy(M)),
                    (None, build_mount(M))):
        c = part.center()
        m = g if g is not None else part.volume / 1000 * P.PRINT_DENSITY
        wy, wz = S._world_yz(c.Y, c.Z, dz)
        out.append((m, (c.X, wy, wz)))
    return out


def world_checks(M, R, C):
    """Standing posture: cradle, splitter, RJ45 plug + bend space and the
    USB-C exit >= TABLE_CLEARANCE above the table; their envelopes, grown by
    TABLE_CLEARANCE, clear of the stand; cradle and splitter clear of the case.
    Returns (problems, ok)."""
    w = R["to_world"]
    problems, ok = [], []
    m = P.TABLE_CLEARANCE
    boxes = {"poe_mount": build_mount(M), "splitter": splitter_dummy(M),
             "RJ45 plug + bend space": S._box(M["rj45"][0], M["rj45"][1], M["rj45"][3], M["rj45"][4],
                                              M["rj45"][2], M["rj45"][5]),
             "USB-C exit": S._box(M["exit"][0], M["exit"][1], M["exit"][3], M["exit"][4], M["exit"][2], M["exit"][5])}
    M["table"] = {}
    for name, b in boxes.items():
        z = min(v.Z for v in w(b).vertices())
        M["table"][name] = z
        if z < P.TABLE_CLEARANCE - 1e-9:
            problems.append(f"{name}: {z:.2f} mm above the table (< TABLE_CLEARANCE {P.TABLE_CLEARANCE:g})")
        else:
            ok.append(f"{name}: lowest point {z:.2f} mm above the table")
        bb = b.bounding_box()
        keep = S._box(bb.min.X - m, bb.min.Y - m, bb.max.X + m, bb.max.Y + m, bb.min.Z - m, bb.max.Z + m)
        v = (w(keep) & R["stand"]).volume
        if v > 1e-3:
            problems.append(f"{name} (+{m:g} mm) reaches into the stand ({v:.0f} mm^3)")
    # for the record: a straight USB-C plug would push everything down by the
    # extra plug length (the cradle top is set by the cable channel)
    extra = P.PLUGS["usb_c"][2] - P.POE_USBC_EXIT[2]
    r = M["rj45"]
    alt = S._box(r[0], r[1] - extra, r[3], r[4] - extra, r[2], r[5])
    M["table_straight_plug"] = min(v.Z for v in w(alt).vertices())
    hits = S.interference([boxes["poe_mount"], boxes["splitter"]], [C["frame"], C["back_asm"]] + C["dummy"])
    if hits:
        problems += [f"{a} x {b} {v:.2f} mm^3" for a, b, v in hits]
    else:
        ok.append("cradle and splitter: no interference with frame, back plate, glass; clear of the stand")
    return problems, ok


def usbc_routes(L, M, boards=None):
    """USB-C cable, splitter top end -> each board's USB-C power input.
    Route: straight up out of the exit into the channel above the keyholes,
    along it to the plug's bend-space end (past the case's outer edge), down
    to the plug. Checked like the FFC / wake-lead routes:
      - length (plan + z hops + the plug's bend space) <= POE_USBC_CABLE_LEN;
      - the band (cable diameter + FFC_STANDOFF_CLEARANCE) clear of the
        stand footprint, the board bay and its other plugs, the FFC slots and
        collars, the touch FPC run, the bay's FFC bands, keyholes, vents,
        frame screw heads, the top clip rail and snap-arm zone;
      - straight bend space at both ends.
    Boards whose power input is unknown: WARNING (TODO), not a failure.
    Returns (problems, warnings, ok); routes in M["routes"]."""
    boards = boards if boards is not None else B.ENABLED_BOARDS
    problems, warnings, ok = [], [], []
    hw = P.POE_USBC_CABLE_D / 2
    c = P.FFC_STANDOFF_CLEARANCE
    head_r = P.SCREW_HEAD_KEEP_D / 2
    z_plate = M["zp"] - hw
    M["routes"] = []
    for b in boards:
        cons = [k for k in (b.connectors or ()) if k.kind == "usb_c"]
        if not cons:
            warnings.append(f"{b.name}: USB-C power input position unknown (TODO in boards.py): "
                            "PoE USB-C route not checked")
            continue
        con = cons[0]
        e = S.plug_envelope(L, b, con, boards)
        dx, dy = S.bay_dir(S._ENTRY[con.entry])
        ex = (e[0] + e[3]) / 2 if dx == 0 else (e[3] if dx > 0 else e[0])
        ey = (e[1] + e[4]) / 2 if dy == 0 else (e[4] if dy > 0 else e[1])
        z_plug = (e[2] + e[5]) / 2
        p0 = (M["cx"], M["exit"][4])
        pts = [p0, (M["cx"], M["y_c"]), (ex, M["y_c"]), (ex, ey)]
        length = sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(pts, pts[1:]))
        length += abs(M["zc"] - z_plate) + abs(z_plug - z_plate) + P.PLUG_BEND_SPACE
        tag = f"{b.name} {con.name}"
        hits = []
        if length > P.POE_USBC_CABLE_LEN:
            hits.append(f"{length:.0f} mm > POE_USBC_CABLE_LEN {P.POE_USBC_CABLE_LEN:g}")
        first = math.hypot(pts[1][0] - p0[0], pts[1][1] - p0[1])
        if first < P.PLUG_BEND_SPACE - 1e-9:
            hits.append(f"only {first:.1f} mm straight after the splitter exit (< PLUG_BEND_SPACE)")
        rects = _obstacles(L, boards) + [("PoE cradle", M["footprint"]), ("top clip snap arm", clip_arm_zone(L))]
        others = [k for k in b.connectors if k.kind in P.PLUGS and k is not con]
        rects += [(f"{k.name} plug", (lambda q: (q[0], q[1], q[3], q[4]))(S.plug_envelope(L, b, k, boards)))
                  for k in others]
        ox1 = L["outline"][2]
        over_rib = False
        gaps = {}
        for p, q in zip(pts, pts[1:]):
            for name, r in rects:
                if name == "rib":
                    if _seg_rect_dist(p, q, r) < hw:
                        over_rib = True  # where the cable leaves the plate over the edge rib
                    continue
                if name == "PoE cradle" and p == p0:
                    continue  # starts at the cradle (exit above it)
                if name == "bay outer-edge plug zone":
                    continue  # that is where the target plug sits; other plugs are listed by name
                d = _seg_rect_dist(p, q, r) - hw
                gaps[name] = min(gaps.get(name, 1e9), d)
                if d < c - 1e-9:
                    hits.append(f"{name} ({d:.2f} mm)")
            for fx, fy in L["frame_screws"]:
                d = _seg_dist(p, q, (fx, fy), (fx, fy)) - hw - head_r
                gaps["frame screw head"] = min(gaps.get("frame screw head", 1e9), d)
                if d < c - 1e-9:
                    hits.append(f"frame screw head ({fx:.2f}, {fy:.2f}) {d:.2f} mm")
            for bn, cn, fpts, fhw, _ in L.get("ffc_paths", []):
                if bn != b.name:
                    continue
                for a, a2 in zip(fpts, fpts[1:]):
                    d = _seg_dist(p, q, a, a2) - hw - fhw
                    gaps[f"{cn} FFC"] = min(gaps.get(f"{cn} FFC", 1e9), d)
                    if d < c - 1e-9:
                        hits.append(f"{cn} FFC band ({d:.2f} mm)")
        near = sorted(gaps.items(), key=lambda kv: kv[1])[:3]
        what = (f"{tag}: up {first:.1f} mm, along y {M['y_c']:.2f} to x {ex:.1f}, down to the plug end "
                f"({ex:.1f}, {ey:.1f}); {length:.0f} mm of {P.POE_USBC_CABLE_LEN:g}; nearest: "
                + ", ".join(f"{n} {d:.2f}" for n, d in near) + f" (min {c:g})"
                + ("; lifts over the edge rib where it leaves the plate" if over_rib else "")
                + (f"; past the case edge (x > {ox1:.1f}) to the plug" if ex > ox1 else ""))
        if hits:
            problems.append(what + ", blocked by: " + "; ".join(sorted(set(hits))))
        else:
            ok.append(what + ", clear")
        M["routes"].append((b.name, con.name, pts, length, not hits))
    return problems, warnings, ok
