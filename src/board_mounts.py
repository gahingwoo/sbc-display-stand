"""Printed board bosses and their ribs on the back plate (owner feedback,
DECISIONS.md 86): no board tray, no brass standoffs, no inserts at the
board. Front coords like the rest of the case (x right, y up, the back
plate's outer face at z = -PLATE_T, behind the case is z < 0).

Bosses: one per hole of every hole set in L["board_holes"] (the 58 x 49
bay set: Raspberry Pi 5, TaishanPi 3M, driver board; and the TaishanPi 1M
set), BOSS_PRINT_D across, STANDOFF_H tall (the board stays where it was),
a blind SELF_TAP_HOLE pilot from the boss top down to the plate (the
plate's inner face stays closed: no screw tip in the cavity behind the
LCM), BOSS_ROOT_R fillet at the root. The outer diameter leaves room for an
M2.5 heat-set insert (INSERT_REPAIR_HOLE_D) as the repair for a stripped
pilot (checked, reported).

Ribs (BOARD_RIB_T x BOARD_RIB_H, on the outer face):
  - a ring through the bay set's four bosses;
  - short spokes from each TaishanPi 1M boss to the ring;
  - the ring's lines run on outwards: left to the stand footprint (the VESA
    area, clamped by the stand), right to the edge rib, up to the plate's
    top edge, down to the plate's bottom edge or the touch slot collar.
  Each rib line is cut (BOARD_RIB_GAP each side) where it would cross a
  vent, an FPC slot collar, the touch FPC run, a keyhole's travel or a frame
  screw head; FFC paths are checked against the ribs in
  stand.board_connector_report().

Deflection: the grillage model of the earlier board tray, applied to the
back plate half that carries the bay, with the ribs as extra beams.
"""

import math

import numpy as np
from build123d import Align, Cylinder, Pos, Torus
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve

import params as P


def _S():
    import stand
    return stand


def boss_r():
    return P.BOSS_PRINT_D / 2


def footprint_r():
    """Plan radius of a boss incl. its root fillet."""
    return P.BOSS_PRINT_D / 2 + P.BOSS_ROOT_R


def hole_d():
    """Pilot (fdm / molded: self-tap) or tap drill (cnc: tapped M2.5)."""
    return P.INSERT_HOLE_D if P.MANUFACTURE == "cnc" else P.SELF_TAP_HOLE


def sets(L):
    """{set name: [(x, y)]} and the unique boss positions."""
    out, pos = {}, []
    for b, x, y in L["board_holes"]:
        out.setdefault(b.name, []).append((x, y))
        if not any(abs(x - a) < 1e-3 and abs(y - c) < 1e-3 for a, c in pos):
            pos.append((x, y))
    return out, pos


def _cut(seg, lo, hi):
    """Remove [lo, hi] from the 1D segment list."""
    out = []
    for a, b in seg:
        if hi <= a or lo >= b:
            out.append((a, b))
            continue
        if lo - a > 1e-6:
            out.append((a, lo))
        if b - hi > 1e-6:
            out.append((hi, b))
    return out


def rib_layout(L):
    """Rib rectangles (x0, y0, x1, y1), front coords, and the named lines
    they come from (for the report)."""
    S = _S()
    hw = P.BOARD_RIB_T / 2
    g = P.BOARD_RIB_GAP
    st, _ = sets(L)
    bay = st["bay"]
    xs = sorted({round(x, 6) for x, _ in bay})
    ys = sorted({round(y, 6) for _, y in bay})
    xl, xr, yb, yt = xs[0], xs[-1], ys[0], ys[-1]
    ox0, oy0, ox1, oy1 = L["outline"]
    edge = P.WALL  # ribs stop one WALL inside the plate edge
    right_end = min([r[0] for r in L["ribs"] if r[0] > xr] or [ox1 - edge])
    left_end = (L["stand_rect"][2] + g) if L["stand_rect"] else ox0 + edge
    lines = [  # (name, axis, fixed coord, from, to)
        ("ring bottom", "x", yb, xl, xr), ("ring top", "x", yt, xl, xr),
        ("ring left", "y", xl, yb, yt), ("ring right", "y", xr, yb, yt),
        ("to the stand, bottom", "x", yb, left_end, xl), ("to the stand, top", "x", yt, left_end, xl),
        ("to the edge rib, bottom", "x", yb, xr, right_end), ("to the edge rib, top", "x", yt, xr, right_end),
        ("left, up to the top edge", "y", xl, yt, oy1 - edge), ("right, up to the top edge", "y", xr, yt, oy1 - edge),
        ("left, down to the bottom edge", "y", xl, oy0 + edge, yb),
        ("right, down to the touch collar", "y", xr, oy0 + edge, yb),
    ]
    if P.BOARD_RIB_OUTER:
        # The plate half bends as a strip between the top and bottom frame
        # screw rows; the bay's own vertical ribs are cut by the slot collars.
        # One more full-height rib, midway between the LCM slot collar and the
        # heads of the frame screws on that side, carries most of it.
        c = L["collars"]["lcm"]
        hr = P.SCREW_HEAD_KEEP_D / 2
        if P.BOARD_SIDE == "right":
            fx = min(x for x, _ in L["frame_screws"] if x > c[2])
            xo = (c[2] + fx - hr) / 2
        else:
            fx = max(x for x, _ in L["frame_screws"] if x < c[0])
            xo = (c[0] + fx + hr) / 2
        lines.append(("outer, full height", "y", xo, oy0 + edge, oy1 - edge))
    for name, pts in st.items():  # spokes: other hole sets to the nearest ring line
        if name == "bay":
            continue
        for x, y in pts:
            if xl < x < xr:
                to = yb if abs(y - yb) <= abs(y - yt) else yt
                lines.append((f"{name} spoke", "y", x, min(y, to), max(y, to)))
            else:
                to = xl if abs(x - xl) <= abs(x - xr) else xr
                lines.append((f"{name} spoke", "x", y, min(x, to), max(x, to)))
    # obstacles: (rect, gap)
    kr = P.KEYHOLE_HEAD_D / 2
    obst = [(v, g) for v in L["vents"]]
    obst += [(c, 0.0) for c in L["collars"].values()]  # a rib may end against a collar
    obst.append((L["touch_run"]["band"], P.FFC_STANDOFF_CLEARANCE))
    ax, ay = L["touch_run"]["adapter"]
    aw, ah = 12.0, 8.0  # the drawn adapter mark (TOUCH_ADAPTER_SIZE is TODO)
    obst.append(((ax - aw / 2, ay - ah / 2, ax + aw / 2, ay + ah / 2), P.FFC_STANDOFF_CLEARANCE))
    obst += [((x - kr, y - kr, x + kr, y + P.KEYHOLE_SLOT_L + kr), P.WALL) for x, y in L["keyholes"]]
    hr = P.SCREW_HEAD_KEEP_D / 2
    obst += [((x - hr, y - hr, x + hr, y + hr), g) for x, y in L["frame_screws"]]
    if L["stand_rect"]:
        obst.append((L["stand_rect"], g))
    bands = ffc_bands(L)
    low_zones = []  # bottom-side connectors: the rib keeps LCM_BOSS_CLEARANCE under them
    import boards as B
    for b in B.ENABLED_BOARDS:
        body = b.body or (0, 0, *b.outline)  # small bottom-side parts anywhere under the board
        low_zones.append((S._front_rect(b, body, B.ENABLED_BOARDS, L["board_origin"]),
                          P.STANDOFF_H - P.BOARD_BOTTOM_PARTS_H - P.LCM_BOSS_CLEARANCE))
        for con in (b.connectors or ()):
            if con.side == "bottom" and con.height:
                r = S._front_rect(b, con.rect, B.ENABLED_BOARDS, L["board_origin"])
                low_zones.append((S._grow(r, g), P.STANDOFF_H - con.height - P.LCM_BOSS_CLEARANCE))
            if con.kind in P.PLUGS:  # cable plug + bend space: TABLE_CLEARANCE round it (as plug_report)
                e = S.plug_envelope(L, b, con, B.ENABLED_BOARDS)
                m = P.TABLE_CLEARANCE
                low_zones.append((S._grow((e[0], e[1], e[3], e[4]), m + g), -e[5] - P.PLATE_T - m - 0.1))
    rects, heights, used = [], [], []
    for name, axis, c, a, b in lines:
        if b - a < 1e-6:
            continue
        seg = [(a, b)]
        for (x0, y0, x1, y1), gp in obst:
            if axis == "x" and y0 - gp < c + hw and y1 + gp > c - hw:
                seg = _cut(seg, x0 - gp, x1 + gp)
            if axis == "y" and x0 - gp < c + hw and x1 + gp > c - hw:
                seg = _cut(seg, y0 - gp, y1 + gp)
        notches = []
        for p0, p1, bw, h0, h1 in bands:  # FFC bands over the rib: a notch below the FFC, or a gap
            lo = hi = None
            hmin = None
            n = int((b - a) / 0.25) + 1
            spans = []
            for i in range(n + 1):
                u = a + (b - a) * i / n
                q = (u, c) if axis == "x" else (c, u)
                dd, tt = _seg_dist(q, p0, p1, True)
                if dd < bw + hw:
                    lo = u if lo is None else lo
                    hi = u
                    hf = h0 + (h1 - h0) * tt
                    hmin = hf if hmin is None else min(hmin, hf)
                elif lo is not None:
                    spans.append((lo - 0.25, hi + 0.25, hmin))
                    lo = hi = hmin = None
            if lo is not None:
                spans.append((lo - 0.25, hi + 0.25, hmin))
            for s0, s1, hf in spans:
                nh = hf - P.FFC_STANDOFF_CLEARANCE  # the rib stays this far under the FFC
                if nh < P.BOARD_RIB_NOTCH_MIN:
                    seg = _cut(seg, s0, s1)
                else:
                    notches.append((s0, s1, nh))
        for (x0, y0, x1, y1), nh in low_zones:  # under bottom-side connectors and plugs: lower
            if axis == "x" and y0 < c + hw and y1 > c - hw:
                if nh < P.BOARD_RIB_NOTCH_MIN:
                    seg = _cut(seg, x0, x1)
                elif nh < P.BOARD_RIB_H:
                    notches.append((x0, x1, nh))
            if axis == "y" and x0 < c + hw and x1 > c - hw:
                if nh < P.BOARD_RIB_NOTCH_MIN:
                    seg = _cut(seg, y0, y1)
                elif nh < P.BOARD_RIB_H:
                    notches.append((y0, y1, nh))
        for s0, s1 in seg:
            # split the segment at the notches: [(from, to, height)]
            parts = [(s0, s1, P.BOARD_RIB_H)]
            for n0, n1, nh in notches:
                new = []
                for q0, q1, qh in parts:
                    if n1 <= q0 or n0 >= q1:
                        new.append((q0, q1, qh))
                        continue
                    if n0 > q0:
                        new.append((q0, n0, qh))
                    new.append((max(q0, n0), min(q1, n1), min(qh, nh)))
                    if n1 < q1:
                        new.append((n1, q1, qh))
                parts = new
            if s1 - s0 < 2 * P.BOARD_RIB_T:  # stubs are left out
                continue
            merged = []
            for q in sorted(parts):
                if merged and abs(merged[-1][2] - q[2]) < 0.05 and q[0] - merged[-1][1] < 1e-6:
                    merged[-1] = (merged[-1][0], q[1], min(merged[-1][2], q[2]))
                else:
                    merged.append(q)
            for q0, q1, qh in merged:
                r = (q0, c - hw, q1, c + hw) if axis == "x" else (c - hw, q0, c + hw, q1)
                rects.append(r)
                heights.append(qh)
                used.append((name, axis, c, q0, q1, qh))
    return {"rects": rects, "heights": heights, "lines": used}


def _seg_dist(q, p0, p1, with_t=False):
    (x, y), (ax, ay), (bx, by) = q, p0, p1
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
    d = math.hypot(x - ax - t * dx, y - ay - t * dy)
    return (d, t) if with_t else d


def ffc_flat_h(L):
    """Lowest height of a DSI FFC above the back plate's outer face: it
    leaves the slot collar upwards and bends flat with FPC_MIN_BEND_R."""
    return L["slot_t"] - P.PLATE_T + P.FPC_MIN_BEND_R


def ffc_bands(L):
    """The planned FFC paths of every enabled board whose route is final
    (not route_via_adapter), as (p0, p1, half width + FFC_STANDOFF_CLEARANCE,
    FFC height at p0, at p1) segments: the same paths
    stand.board_connector_report checks. Heights above the plate's outer
    face: a DSI FFC runs flat at ffc_flat_h() or higher (taken as that all
    along); the 6P touch extension starts on the plate at the adapter
    (height 0, conservative) and rises linearly along the path to its
    connector (board bottom - connector height)."""
    import boards as B
    S = _S()
    L2 = {k: v for k, v in L.items() if k not in ("mounts", "ffc_paths", "ffc_gaps")}
    S.board_connector_report(L2)
    adapter = {b.name for b in B.ENABLED_BOARDS if b.route_via_adapter}
    out = []
    for bn, cn, pts, hw, _ in L2.get("ffc_paths", []):
        if bn in adapter:
            continue
        con = next(c for b in B.ENABLED_BOARDS if b.name == bn for c in (b.connectors or ()) if c.name == cn)
        total = sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(pts, pts[1:]))
        h_end = P.STANDOFF_H - (con.height or 0.0)
        run = 0.0
        for p0, p1 in zip(pts, pts[1:]):
            ln = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
            if con.kind == "dsi":
                h0 = h1 = ffc_flat_h(L)
            else:
                h0, h1 = h_end * run / total, h_end * (run + ln) / total
            out.append((p0, p1, hw + P.FFC_STANDOFF_CLEARANCE, h0, h1))
            run += ln
    return out


def layout(L):
    st, pos = sets(L)
    R = rib_layout(L)
    return {"sets": st, "bosses": pos, "ribs": R["rects"], "rib_h": R["heights"], "rib_lines": R["lines"],
            "rib_t": [P.BOARD_RIB_T] * len(R["rects"])}


def cut_at_feet(L):
    """Where a rib runs into a case-foot seat (the feet keep their places),
    the rib stops at the seat boss and joins it; the foot (same diameter)
    sits on the seat, clear of the rib ends. Through the seat the deflection
    model counts the seat as a rib piece FOOT_SEAT_H high and pi/4 x its
    diameter wide (the disc's mean width)."""
    M = L["mounts"]
    feet = L.get("feet", {}).get("feet", [])
    if not feet:
        return
    R = L["feet"]["r"]
    hw = P.BOARD_RIB_T / 2
    rects, hs, lines, ts = [], [], [], []
    for (x0, y0, x1, y1), h, ln, t in zip(M["ribs"], M["rib_h"], M["rib_lines"], M["rib_t"]):
        along_x = ln[1] == "x"
        seg = [(x0, x1)] if along_x else [(y0, y1)]
        c = (y0 + y1) / 2 if along_x else (x0 + x1) / 2
        seats = []
        Rg = R + P.FOOT_GAP  # the foot post (radius R) keeps FOOT_GAP to a full-height rib
        for f in feet:
            fc, fa = (f["y"], f["x"]) if along_x else (f["x"], f["y"])
            off = max(0.0, abs(fc - c) - hw)  # the rib edge nearest the foot axis
            if off < Rg:
                half = math.sqrt(Rg ** 2 - off ** 2)
                seg = _cut(seg, fa - half, fa + half)
                inner = math.sqrt(max(0.0, R ** 2 - abs(fc - c) ** 2))
                seats.append((fa - half, fa + half, fa - inner, fa + inner))
        for s0, s1 in seg:
            if seats and s1 - s0 < 2 * P.BOARD_RIB_T:  # a stub left by a seat cut
                continue
            rects.append((s0, y0, s1, y1) if along_x else (x0, s0, x1, s1))
            hs.append(h)
            ts.append(t)
            lines.append((ln[0], ln[1], ln[2], s0, s1, ln[5]))
        lo_, hi_ = (x0, x1) if along_x else (y0, y1)
        for o0, o1, i0, i1 in seats:  # under the foot: FOOT_SEAT_H high, into the seat boss
            for a_, b_, tt in ((o0, i0, P.BOARD_RIB_T), (i0, i1, math.pi / 4 * 2 * R), (i1, o1, P.BOARD_RIB_T)):
                a_, b_ = max(a_, lo_), min(b_, hi_)
                if b_ - a_ > 1e-6:
                    rects.append((a_, y0, b_, y1) if along_x else (x0, a_, x1, b_))
                    hs.append(min(h, P.FOOT_SEAT_H))
                    ts.append(tt)  # the seat disc: its mean width pi/4 D in the deflection model
                    lines.append((ln[0] + " (under a foot)", ln[1], ln[2], a_, b_, min(h, P.FOOT_SEAT_H)))
    M["ribs"], M["rib_h"], M["rib_lines"], M["rib_t"] = rects, hs, lines, ts


def add_to_plate(plate, L, to_back, t):
    """Bosses, root fillets, pilots and ribs on the back plate in PRINT
    orientation (outer face at z = t, back-view x)."""
    M = L["mounts"]
    up = (Align.CENTER, Align.CENTER, Align.MIN)
    h, rr, R = P.STANDOFF_H, boss_r(), P.BOSS_ROOT_R
    S = _S()
    for (x0, y0, x1, y1), rh in zip(M["ribs"], M["rib_h"]):
        plate += S._box(to_back(x1), y0, to_back(x0), y1, t, t + rh)
    for x, y in M["bosses"]:
        bx = to_back(x)
        plate += Pos(bx, y, t) * Cylinder(rr, h, align=up)
        ring = Pos(bx, y, t) * Cylinder(rr + R, R, align=up)
        ring -= Pos(bx, y, t + R) * Torus(rr + R, R)
        plate += ring
    for x, y in M["bosses"]:  # pilots after the ribs (a rib runs through every boss)
        plate -= Pos(to_back(x), y, t) * Cylinder(hole_d() / 2, h + 1, align=up)
    return plate


# ---------------------------------------------------------------- checks
def check(L, boards):
    """Fit, screws, ribs vs the board's bottom side, deflection. Fills
    L["mounts_report"] and L["plate_ribbed"], adds the board screws to
    L["screws"]."""
    S = _S()
    M = L["mounts"]
    bad, rep = [], []
    if P.STANDOFF_H - P.BOARD_RIB_H < 0:
        bad.append("ribs taller than the bosses")
    # bottom-side connectors over a rib
    room = P.STANDOFF_H - P.BOARD_RIB_H
    for b in boards:
        for con in (b.connectors or ()):
            if con.side != "bottom" or con.height is None:
                continue
            r = S._front_rect(b, con.rect, boards, L["board_origin"])
            for rb, rh in zip(M["ribs"], M["rib_h"]):
                left = P.STANDOFF_H - rh - con.height
                if S._overlap(r, rb) and left < P.LCM_BOSS_CLEARANCE - 1e-9:
                    bad.append(f"{b.name} {con.name} ({con.height:g} high, bottom side) over a rib: {left:.2f} mm left")
    hb = max([c.height for b in boards for c in (b.connectors or ()) if c.side == "bottom" and c.height] or [0])
    rep.append(f"board bottom {P.STANDOFF_H:g} above the plate, ribs {P.BOARD_RIB_H:g}: {room:g} mm under the "
               f"board over a rib (tallest known bottom-side connector {hb:g})")
    # boss vs each board's keep-out, repair insert wall
    for b in boards:
        if b.keepout_d is None:
            rep.append(f"{b.name}: hole keep-out unknown, boss {P.BOSS_PRINT_D:g} not checked")
        elif P.BOSS_PRINT_D > b.keepout_d + 1e-9:
            bad.append(f"{b.name}: boss {P.BOSS_PRINT_D:g} > PCB keep-out {b.keepout_d:.3f}")
    wall = (P.BOSS_PRINT_D - P.INSERT_REPAIR_HOLE_D) / 2
    rep.append(f"repair: an M2.5 heat-set insert ({P.INSERT_REPAIR_HOLE_D:g} hole) leaves {wall:.2f} mm boss wall")
    if wall < P.INSERT_REPAIR_WALL_MIN - 1e-9:
        bad.append(f"boss wall around a repair insert {wall:.2f} < {P.INSERT_REPAIR_WALL_MIN:g}")
    # bosses of different sets apart (root fillets must not merge into one lump)
    for i, (x, y) in enumerate(M["bosses"]):
        for a, c in M["bosses"][i + 1:]:
            if math.hypot(x - a, y - c) < 2 * boss_r() + P.WALL:
                bad.append(f"bosses ({x:.1f}, {y:.1f}) and ({a:.1f}, {c:.1f}) closer than 2 boss radii + WALL")
    # board screws (self-tap; cnc: tapped)
    eng = P.BOARD_SCREW_ST_L - P.WASHER_T - P.PCB_T
    L["screws"]["board"] = (f"M2.5x{P.BOARD_SCREW_ST_L} self-tapping (captive washer) through the board: {eng:.1f} mm "
                            f"into the {P.STANDOFF_H:g} mm boss (with or without the board cover)")
    if P.BOARD_SCREW_ST_L not in P.SELF_TAP_LENGTHS:
        bad.append(f"BOARD_SCREW_ST_L {P.BOARD_SCREW_ST_L} not in SELF_TAP_LENGTHS")
    if not P.SELF_TAP_ENGAGE_MIN <= eng <= P.STANDOFF_H - 1.0:
        bad.append(f"board screw engagement {eng:.1f} outside {P.SELF_TAP_ENGAGE_MIN:g}..{P.STANDOFF_H - 1:g}")
    # FFC bands are checked in stand.board_connector_report (ribs are obstacles there)
    d = deflection(L)
    L["plate_ribbed"] = d
    if d["hard"] > d["allowed"] + 1e-9 and not getattr(P, "_SKIP_DEFL", False):
        bad.append(f"back plate deflects {d['hard']:.2f} mm (set {d['worst']}, {d['hard_basis']}) > "
                   f"{d['allowed']:.2f} (plate inner face to the LCM worst case - LCM_BOSS_CLEARANCE)")
    L["mounts_report"] = rep
    if bad:
        raise AssertionError("Board bosses / ribs:\n  " + "\n  ".join(bad))


# ---------------------------------------------------------------- deflection
def _region(L):
    """The back plate half that carries the bay: x from the split to the
    outline's right edge (BOARD_SIDE right)."""
    ox0, oy0, ox1, oy1 = L["outline"]
    if P.BOARD_SIDE == "right":
        return (L["split_back"], oy0, ox1, oy1)
    return (ox0, oy0, L["split_back"], oy1)


def _material(L, x, y):
    S = _S()
    x0, y0, x1, y1 = _region(L)
    r = L["outline_r"]
    ox0, oy0, ox1, oy1 = L["outline"]
    if not (x0 <= x <= x1 and y0 <= y <= y1):
        return False
    cx = ox0 + r if x < ox0 + r else (ox1 - r if x > ox1 - r else None)
    cy = oy0 + r if y < oy0 + r else (oy1 - r if y > oy1 - r else None)
    if cx is not None and cy is not None and math.hypot(x - cx, y - cy) > r:
        return False  # outside a rounded corner
    holes = list(L["vents"]) + list(L["slots"].values())
    kr = P.KEYHOLE_HEAD_D / 2
    holes += [(x_ - kr, y_ - kr, x_ + kr, y_ + P.KEYHOLE_SLOT_L + kr) for x_, y_ in L["keyholes"]]
    return not any(a <= x <= c and b <= y <= d for a, b, c, d in holes)


def _rib_I(h, t, rib_t, rib_h):
    """Extra bending stiffness (mm^4) of a plate strip h wide with a rib on
    it: I of the T section minus the strip's own h t^3 / 12."""
    a1, z1 = h * t, t / 2
    a2, z2 = rib_t * rib_h, t + rib_h / 2
    zc = (a1 * z1 + a2 * z2) / (a1 + a2)
    i = h * t ** 3 / 12 + a1 * (z1 - zc) ** 2 + rib_t * rib_h ** 3 / 12 + a2 * (z2 - zc) ** 2
    return i - h * t ** 3 / 12


def _grillage(L, ribs, supports, loads, h, t):
    """The board tray's grillage (Hambly: strips h wide, I = b t^3 / 12,
    J = b t^3 / 6, dofs w, dw/dx, dw/dy), on the back plate half; a rib adds
    _rib_I() to the beams along it (its torsion is left out: errs high)."""
    E = P.PRINT_E
    G = E / (2 * (1 + P.PRINT_NU))
    gx0, gy0, gx1, gy1 = _region(L)
    nx, ny = int(math.ceil((gx1 - gx0) / h)) + 1, int(math.ceil((gy1 - gy0) / h)) + 1
    rows, cols, vals = [], [], []
    active = np.zeros(nx * ny, bool)
    samp = (-0.4, -0.2, 0.0, 0.2, 0.4)
    kb0 = np.array([[12, 6 * h, -12, 6 * h], [6 * h, 4 * h * h, -6 * h, 2 * h * h],
                    [-12, -6 * h, 12, -6 * h], [6 * h, 2 * h * h, -6 * h, 4 * h * h]]) / h ** 3
    kt0 = np.array([[1.0, -1.0], [-1.0, 1.0]]) / h

    def add(d, k):
        for a in range(len(d)):
            for b in range(len(d)):
                rows.append(d[a])
                cols.append(d[b])
                vals.append(k[a, b])

    def rib_extra(xm, ym, along_x):
        """Extra I of the beam whose middle is (xm, ym), if a rib runs along it."""
        for (x0, y0, x1, y1), rt, rh, ax in ribs:
            if along_x and ax == "x" and abs(ym - (y0 + y1) / 2) <= h / 2 and x0 <= xm <= x1:
                return _rib_I(h, t, rt, rh)
            if not along_x and ax == "y" and abs(xm - (x0 + x1) / 2) <= h / 2 and y0 <= ym <= y1:
                return _rib_I(h, t, rt, rh)
        return 0.0

    for j in range(ny):
        for i in range(nx):
            x, y = gx0 + i * h, gy0 + j * h
            for along_x in (True, False):
                if (along_x and i + 1 >= nx) or (not along_x and j + 1 >= ny):
                    continue
                if along_x:
                    xm, ym, n2, bd, td = x + h / 2, y, j * nx + i + 1, 1, 2
                    fr = sum(_material(L, xm, ym + s * h) for s in samp) / len(samp)
                else:
                    xm, ym, n2, bd, td = x, y + h / 2, (j + 1) * nx + i, 2, 1
                    fr = sum(_material(L, xm + s * h, ym) for s in samp) / len(samp)
                if fr <= 0:
                    continue
                b = h * fr
                I = b * t ** 3 / 12 + rib_extra(xm, ym, along_x)
                J = b * t ** 3 / 6
                n1 = j * nx + i
                active[n1] = active[n2] = True
                add([3 * n1, 3 * n1 + bd, 3 * n2, 3 * n2 + bd], E * I * kb0)
                add([3 * n1 + td, 3 * n2 + td], G * J * kt0)
    N = 3 * nx * ny
    K = coo_matrix((vals, (rows, cols)), shape=(N, N)).tocsr()
    xy = np.array([(gx0 + (n % nx) * h, gy0 + (n // nx) * h) for n in range(nx * ny)])
    F = np.zeros(N)
    fixed = set()
    for sx, sy, r in supports:
        d = np.hypot(xy[:, 0] - sx, xy[:, 1] - sy)
        ns = np.nonzero(active & (d <= r + 1e-9))[0]
        if len(ns) == 0:
            ns = [int(np.argmin(np.where(active, d, np.inf)))]
        fixed.update(3 * int(n) for n in ns)
    for lx, ly, r, f in loads:
        d = np.hypot(xy[:, 0] - lx, xy[:, 1] - ly)
        ns = np.nonzero(active & (d <= r + 1e-9))[0]
        if len(ns) == 0:
            raise AssertionError(f"plate model: no plate under the boss at ({lx:.2f}, {ly:.2f})")
        F[3 * ns] += f / len(ns)
    free = np.array([dd for dd in range(N) if active[dd // 3] and dd not in fixed])
    u = np.zeros(N)
    u[free] = spsolve(K[free][:, free].tocsc(), F[free])
    return u[0::3], xy, active


def deflection(L, rib_h=None):
    """Back plate deflection under BOARD_PRESS_N on one board's bosses, the
    same load case and method as the earlier board tray (tray_deflection):
    grillage on PLATE_GRID, pinned (w = 0 at the nearest node) at each frame
    screw of the bay half, the split joint a free edge (the other half is
    not counted), the load spread over each boss of one hole set, the worst
    set governs. Ribs: the board ribs (BOARD_RIB_T x rib_h) and the edge
    rib(s). Allowed: as before, LCM_BOSS_CLEARANCE kept to the LCM worst case
    from a screw head + washer on the inner face (there is none now: the
    pilots are blind; the geometric limit is reported too)."""
    S = _S()
    rib_h = P.BOARD_RIB_H if rib_h is None else rib_h
    M = L["mounts"]
    x0, _, x1, _ = _region(L)
    ribs = [(r, t, rib_h if h >= P.BOARD_RIB_H - 1e-9 else min(h, rib_h), ln[1])
            for r, h, t, ln in zip(M["ribs"], M["rib_h"], M["rib_t"], M["rib_lines"])]
    ribs += [(r, P.RIB_W, P.RIB_H, "x" if r[2] - r[0] >= r[3] - r[1] else "y")
             for r in L["ribs"] if x0 <= (r[0] + r[2]) / 2 <= x1]
    sup = [(x, y, 0.0) for x, y in L["frame_screws"] if x0 <= x <= x1]
    res = {"sets": {}, "supports": sup, "rib_h": rib_h}
    for name, pts in M["sets"].items():
        loads = [(x, y, boss_r(), P.BOARD_PRESS_N / len(pts)) for x, y in pts]
        w, xy, act = _grillage(L, ribs, sup, loads, P.PLATE_GRID, P.PLATE_T)
        at = []
        for x, y in pts:
            d = np.hypot(xy[:, 0] - x, xy[:, 1] - y)
            at.append(float(w[act & (d <= boss_r() + 1e-9)].max()))
        res["sets"][name] = {"max": float(w[act].max()), "bosses": at}
    worst = max(res["sets"], key=lambda k: res["sets"][k]["max"])
    res["worst"], res["max"] = worst, res["sets"][worst]["max"]
    pts = M["sets"][worst]
    loads = [(x, y, boss_r(), P.BOARD_PRESS_N / len(pts)) for x, y in pts]
    w, xy, act = _grillage(L, [], sup, loads, P.PLATE_GRID, P.PLATE_T)
    res["no_ribs"] = float(w[act].max())
    lcm_low = L["z_ledge"] + P.COVER_T - (P.STACK_T + P.STACK_TOL)
    # Hard limit (DECISIONS 89): the plate's inner face must keep
    # LCM_BOSS_CLEARANCE to the LCM worst case. The old 1.75 (an inside screw
    # head + washer keeping that clearance) is a soft target now: the pilots
    # are blind, no head is inside.
    res["allowed"] = res["geometric"] = lcm_low - P.LCM_BOSS_CLEARANCE
    res["target"] = lcm_low - (P.SCREW_HEAD_K + P.WASHER_T) - P.LCM_BOSS_CLEARANCE
    if P.FDM:  # printed: softer than PRINT_E; the hard check takes the owner's low bound
        res["fdm"] = res["max"] / P.PRINT_E_FDM_FACTOR
        res["hard"] = res["max"] / P.PRINT_E_FDM_MIN
        res["hard_basis"] = f"E x {P.PRINT_E_FDM_MIN:g}"
    else:
        res["fdm"] = res["hard"] = res["max"]
        res["hard_basis"] = "solid"
    return res


# ---------------------------------------------------------------- test print
def build_selftap_test():
    """A strip of bosses, one per SELF_TAP_TEST_HOLES, as tall as the real
    ones on a PLATE_T base, the pilot size embossed as notches (1..4 from
    the left), and at the right end one board-cover pillar as on the back
    plate (pilot SELF_TAP_HOLE): screw the lid screw in and bend it by hand
    to see whether it breaks at the root. Print orientation, base on the bed."""
    S = _S()
    import board_cover
    n = len(P.SELF_TAP_TEST_HOLES)
    pitch = P.BOSS_PRINT_D + 2 * P.BOSS_ROOT_R + 6.0
    pw = P.LID_PILLAR_D + 2 * P.LID_PILLAR_GUSSET_L + 2 * P.WALL  # the pillar's own square of base
    w = n * pitch + pw
    d = max(P.BOSS_PRINT_D + 2 * P.BOSS_ROOT_R + 2 * P.WALL, pw)
    t = P.PLATE_T
    part = S._rbox(0, 0, w, d, 2.0, 0, t)
    up = (Align.CENTER, Align.CENTER, Align.MIN)
    rr, R = boss_r(), P.BOSS_ROOT_R
    for i, hd in enumerate(P.SELF_TAP_TEST_HOLES):
        x, y = pitch * (i + 0.5), d / 2
        part += S._box(x - pitch / 2 + 0.01, y - P.BOARD_RIB_T / 2, x + pitch / 2 - 0.01, y + P.BOARD_RIB_T / 2,
                       t, t + P.BOARD_RIB_H)  # a rib through it, as on the plate
        part += Pos(x, y, t) * Cylinder(rr, P.STANDOFF_H, align=up)
        ring = Pos(x, y, t) * Cylinder(rr + R, R, align=up)
        ring -= Pos(x, y, t + R) * Torus(rr + R, R)
        part += ring
        part -= Pos(x, y, t) * Cylinder(hd / 2, P.STANDOFF_H + 1, align=up)
        for k in range(i + 1):  # notches on the base edge: 1..4
            part -= S._box(x - 3 + 1.6 * k, -1, x - 3 + 1.6 * k + 0.8, 0.8, t - 0.6, t + 1)
    p, cut = board_cover.pillar(n * pitch + pw / 2, d / 2, t, board_cover.pillar_h(), hole_d())
    part += p
    part -= cut
    part.label = "test_selftap_bosses"
    return part
