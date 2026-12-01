"""Board cover (owner decisions, DECISIONS.md 78, 86, 90): a printed lid
over the board bay, on its own pillars; the board is fixed without it.

- Board: M2.5 x BOARD_SCREW_ST_L self-tapping screws into the printed bosses
  (board_mounts.py), with or without the cover: one screw length for the
  board whatever is fitted.
- Pillars: LID_PILLAR_N printed with the back plate, outside the bay,
  LID_PILLAR_D across, up to the lid's underside, R LID_PILLAR_ROOT_R root
  fillet and triangular gussets at the root, a blind self-tap pilot from the
  top. Placed by rule (pillar_spots): the free spot nearest to each of the
  bay's corners except the stand side (the stand takes the left, the cables
  going down take the bottom between the bay's edges).
- Lid: LID_T thick, over the bay + LID_MARGIN and over the pillars; screwed
  to each pillar with an M2.5 x LID_SCREW_L self-tapping screw: the pillar
  top enters a pocket on the lid's underside, leaving LID_UNDER_HEAD of lid
  under the head (>= 2 d of thread in the pillar). The pocket opens upwards
  as the lid prints (top on the bed), so there is no overhang; the head sits
  on the flat lid top. Posts printed on its underside (LID_POST_D, on the
  board's hole keep-outs) stand on the board screws' heads, so a press on the
  lid goes down the posts into the bosses, not into the board's parts. The
  posts follow one hole set: board_cover_58x49 (Raspberry Pi 5, TaishanPi
  3M, driver board) and board_cover_taishanpi_1m.
- Vent slots over the board, a cut-out at a wall keyhole the lid would
  cover. Open sides: left (stand, DSI FFC in), the port sides; per-board side
  panels go through the `io_panel` hook in boards.py (not made yet).

Front coords like the rest of the case; behind the case z < 0. The lid is
printed flat, lid top on the bed, posts up; the pillars print with the back
plate, along Z.
"""

import math

from build123d import Align, Cylinder, Polyline, Pos, Rot, Torus, extrude, make_face

import params as P
import stand as S


def lid_standoff_h():
    """Lid underside above the board's top side (the name is kept from the
    brass lid standoffs)."""
    return P.BOARD_TOP_H + P.LID_GAP_MIN


def post_h():
    """Lid post: from the lid's underside down to the board screw's head."""
    return lid_standoff_h() - (P.WASHER_T + P.SCREW_HEAD_K)


def z_levels():
    """Display z of the board top, the bay envelope, the lid underside and top."""
    z_board_top = -(P.PLATE_T + P.STANDOFF_H + P.PCB_T)
    z_env = z_board_top - P.BOARD_TOP_H
    z_under = z_board_top - lid_standoff_h()
    return {"board_top": z_board_top, "envelope": z_env, "lid_under": z_under, "lid_top": z_under - P.LID_T}


def pillar_h():
    """Pillar from the back plate's outer face up into the lid's pocket."""
    return -z_levels()["lid_under"] - P.PLATE_T + (P.LID_T - P.LID_UNDER_HEAD)


def pocket_r():
    return P.LID_PILLAR_D / 2 + P.LID_POCKET_GAP


def _obstacles(L, boards):
    """Plan-view keep-outs for a pillar centre: [(name, rect, grow)]."""
    import boards as B
    boards = boards if boards is not None else B.ENABLED_BOARDS
    bx0, by0, bx1, by1 = L["bay"]
    g = P.LID_PILLAR_GAP
    out = [("board bay", L["bay"], g), ("cables-down zone", (bx0, L["outline"][1] - 80, bx1, by0), g)]
    if L["stand_rect"]:
        out.append(("stand", L["stand_rect"], g + P.WALL))
    for b in boards:
        for con in (b.connectors or ()):
            if con.kind in P.PLUGS:
                e = S.plug_envelope(L, b, con, boards)
                out.append((f"{b.name} {con.name} plug", (e[0], e[1], e[3], e[4]), P.TABLE_CLEARANCE))
    kr = P.KEYHOLE_HEAD_D / 2
    out += [("keyhole", (x - kr, y - kr, x + kr, y + P.KEYHOLE_SLOT_L + kr), P.WALL) for x, y in L["keyholes"]]
    out += [(f"{k} slot collar", c, g) for k, c in L["collars"].items()]
    out.append(("touch FPC run", L["touch_run"]["band"], P.FFC_STANDOFF_CLEARANCE))
    hr = P.SCREW_HEAD_KEEP_D / 2
    out += [("frame screw head", (x - hr, y - hr, x + hr, y + hr), g) for x, y in L["frame_screws"]]
    return out


def _ffc_clear(L, x, y, r):
    for _bn, _cn, pts, hw, _ in L.get("ffc_paths", []):
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            dx, dy = bx - ax, by - ay
            t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
            if math.hypot(x - ax - t * dx, y - ay - t * dy) < r + hw + P.FFC_STANDOFF_CLEARANCE:
                return False
    return True


def pillar_spots(L, boards=None):
    """One pillar per bay corner (not on the stand side): the free spot
    nearest that corner on a 0.5 mm grid, its footprint (pillar + gussets)
    clear of every keep-out and of the FFC paths. The lid's left edge may not
    pass the stand, so a pillar there keeps its lid edge inside."""
    import boards as B
    boards = boards if boards is not None else B.ENABLED_BOARDS
    L2 = {k: v for k, v in L.items() if k not in ("ffc_paths", "ffc_gaps")}
    S.board_connector_report(L2, boards)  # the FFC paths, on a copy
    obst = _obstacles(L, boards)
    R = P.LID_PILLAR_D / 2 + P.LID_PILLAR_GUSSET_L  # footprint incl. gussets
    edge = pocket_r() + P.WALL  # lid material round the pillar pocket
    bx0, by0, bx1, by1 = L["bay"]
    ox0, oy0, ox1, oy1 = L["outline"]
    left_lid = (L["stand_rect"][2] + P.WALL) if L["stand_rect"] else ox0
    m = P.LID_MARGIN
    base = (bx0, by0 - m, min(bx1 + m, ox1 - L["outline_r"]), by1 + m)  # the lid without pillars
    corners = {"top-left": (bx0, by1), "top-right": (bx1, by1), "bottom-right": (bx1, by0),
               "bottom-left": (bx0, by0)}
    if P.BOARD_SIDE != "right":
        raise NotImplementedError("pillar_spots: BOARD_SIDE left")
    out, why = {}, {}
    step = 0.5
    for name, (cx, cy) in corners.items():
        if name == "bottom-left":
            continue  # stand to the left, cables down below
        best = None
        for i in range(-60, 61):
            for j in range(-60, 61):
                x, y = cx + i * step, cy + j * step
                d = math.hypot(x - cx, y - cy)
                if best is not None and d >= best[0]:
                    continue
                if x - edge < left_lid or x + R > ox1 - P.WALL or y - R < oy0 + P.WALL or y + R > oy1 - P.WALL:
                    continue
                if any(S._rect_dist(x, y, rc) < R + gr for _, rc, gr in obst):
                    continue
                if L.get("feet"):  # the pillar, and the lid's tab to it, clear of the feet
                    box = tab(base, x, y, edge)
                    if any(math.hypot(x - f["x"], y - f["y"]) < R + L["feet"]["r"] + P.FOOT_GAP
                           or S._rect_dist(f["x"], f["y"], box) < L["feet"]["r"] + P.FOOT_GAP
                           or S._rect_dist(f["x"], f["y"], base) < L["feet"]["r"] + P.FOOT_GAP
                           for f in L["feet"]["feet"]):
                        continue
                if not _ffc_clear(L2, x, y, R):
                    continue
                best = (d, x, y)
        if best is None:
            raise AssertionError(f"board cover: no pillar spot near the bay's {name} corner")
        out[name] = (best[1], best[2])
        why[name] = best[0]
    return out, why


def tab(base, x, y, e):
    """Lid tab out to a pillar at (x, y): the pillar's square (half width e)
    joined to the base rectangle (the base clamped to the pillar's band)."""
    cx = min(max(x, base[0] + e), base[2] - e)
    cy = min(max(y, base[1] + e), base[3] - e)
    return (min(x, cx) - e, min(y, cy) - e, max(x, cx) + e, max(y, cy) + e)


def lid_rects(Cv):
    """The lid's footprint: the base rectangle and one tab per pillar."""
    return [Cv["lid"]] + list(Cv["tabs"])


def cover_layout(L, boards=None):
    """Lid outline, pillars, holes, vents, keyhole cut-outs."""
    bx0, by0, bx1, by1 = L["bay"]
    m = P.LID_MARGIN
    ox0, oy0, ox1, oy1 = L["outline"]
    pillars, dist = pillar_spots(L, boards)
    e = pocket_r() + P.WALL
    lid = (bx0, by0 - m, min(bx1 + m, ox1 - L["outline_r"]), by1 + m)  # base rectangle over the bay
    tabs = [tab(lid, x, y, e) for x, y in pillars.values()]
    holes = sorted({(round(x, 4), round(y, 4)) for _, x, y in L["board_holes"]})
    kr = P.KEYHOLE_HEAD_D / 2 + P.WALL
    keyholes = [(x, y) for x, y in L["keyholes"]
                if any(S._overlap((x - kr, y - kr, x + kr, y + P.KEYHOLE_SLOT_L + kr), r) for r in [lid] + tabs)]
    hr = P.SCREW_HEAD_KEEP_D / 2 + P.WALL  # vents a WALL clear of every post / screw
    vw, vp = P.VENT_SLOT_W, P.VENT_PITCH
    n = int((bx1 - bx0 - 2 * P.WALL + P.WALL) // vp)
    span = n * vp - P.WALL
    v0 = (bx0 + bx1) / 2 - span / 2
    vents = []
    for i in range(n):  # slots along Y over the board, split around the posts they would cross
        a, c = v0 + i * vp, v0 + i * vp + vw
        segs = [(by0 + P.WALL, by1 - P.WALL)]
        for x, y in holes:
            if a - hr < x < c + hr:
                new = []
                for s0, s1 in segs:
                    for p0, p1 in ((s0, min(s1, y - hr)), (max(s0, y + hr), s1)):
                        if p1 - p0 >= 2 * vw:
                            new.append((p0, p1))
                segs = new
        for x, y in keyholes:  # and around a keyhole cut-out
            k = (x - kr - P.WALL, y - kr - P.WALL, x + kr + P.WALL, y + P.KEYHOLE_SLOT_L + kr + P.WALL)
            if a < k[2] and c > k[0]:
                segs = [(s0, min(s1, k[1])) for s0, s1 in segs if min(s1, k[1]) - s0 >= 2 * vw]
        vents += [(a, s0, c, s1) for s0, s1 in segs]
    return {"lid": lid, "tabs": tabs, "holes": holes, "pillars": pillars, "pillar_dist": dist, "keyholes": keyholes,
            "vents": vents, "z": z_levels(), "standoff_h": lid_standoff_h(), "post_h": post_h(),
            "pillar_h": pillar_h()}


def check_cover(L):
    """Screws, pillars and clearances. Raises on failure; returns report lines."""
    import boards as B
    Cv = L["cover"]
    z = Cv["z"]
    bad = []
    eng = P.LID_SCREW_L - P.WASHER_T - P.LID_UNDER_HEAD  # into the pillar
    if P.LID_SCREW_L not in P.SELF_TAP_LENGTHS:
        bad.append(f"LID_SCREW_L {P.LID_SCREW_L} not in SELF_TAP_LENGTHS")
    if eng < P.SELF_TAP_ENGAGE_MIN - 1e-9:
        bad.append(f"lid screw {eng:.1f} mm into the pillar < {P.SELF_TAP_ENGAGE_MIN:g}")
    if P.LID_PILOT_DEPTH < eng + 0.5 or P.LID_PILOT_DEPTH > Cv["pillar_h"] - P.WALL:
        bad.append(f"pillar pilot depth {P.LID_PILOT_DEPTH:g} not in {eng + 0.5:.1f}..{Cv['pillar_h'] - P.WALL:.1f}")
    if P.LID_UNDER_HEAD < P.WALL - 1e-9 or P.LID_UNDER_HEAD >= P.LID_T:
        bad.append(f"LID_UNDER_HEAD {P.LID_UNDER_HEAD} outside WALL..LID_T")
    wall = (P.LID_PILLAR_D - P.SELF_TAP_HOLE) / 2
    if wall < P.WALL - 1e-9:
        bad.append(f"pillar wall {wall:.2f} < WALL")
    for b in B.ENABLED_BOARDS:  # the posts stand on the board's hole keep-out
        if b.keepout_d is not None and P.LID_POST_D > b.keepout_d + 1e-9:
            bad.append(f"{b.name}: lid post {P.LID_POST_D:g} > hole keep-out {b.keepout_d:.3f}")
    if P.LID_POST_D < P.SCREW_HEAD_D:
        bad.append("lid post narrower than the screw head it stands on")
    gap = z["envelope"] - z["lid_under"]
    if gap < P.LID_GAP_MIN - 1e-9:
        bad.append(f"lid only {gap:.2f} mm above the bay envelope (< LID_GAP_MIN {P.LID_GAP_MIN:g})")
    rs = lid_rects(Cv)
    lx0, ly0 = min(r[0] for r in rs), min(r[1] for r in rs)
    lx1, ly1 = max(r[2] for r in rs), max(r[3] for r in rs)
    if L["stand_rect"] and lx0 < L["stand_rect"][2] + P.WALL - 1e-9:
        bad.append("lid reaches over the stand")
    if bad:
        raise AssertionError("Board cover:\n  " + "\n  ".join(bad))
    return [f"lid {lx1 - lx0:.1f} x {ly1 - ly0:.1f} x {P.LID_T:g} (over the bay, a tab to each pillar) on "
            f"{len(Cv['pillars'])} pillars printed with the back plate (Ø{P.LID_PILLAR_D:g} x {Cv['pillar_h']:.1f}, "
            f"R{P.LID_PILLAR_ROOT_R:g} root + {P.LID_PILLAR_GUSSETS} gussets) at "
            + ", ".join(f"{n} ({x:.1f}, {y:.1f})" for n, (x, y) in Cv["pillars"].items())
            + f": M2.5x{P.LID_SCREW_L} self-tapping, {eng:.1f} mm in (pillar top in a {P.LID_T - P.LID_UNDER_HEAD:g} "
              f"mm pocket under the lid, {P.LID_UNDER_HEAD:g} of lid under the head)",
            f"posts Ø{P.LID_POST_D:g} x {Cv['post_h']:.2f} on the board screws' heads; the board is held by its own "
            f"M2.5x{P.BOARD_SCREW_ST_L} self-tapping screws",
            f"lid underside {gap:.1f} mm above the bay envelope (board top + BOARD_TOP_H {P.BOARD_TOP_H:g}); "
            f"lid top {-z['lid_top'] - P.PLATE_T:.1f} mm past the back plate",
            "one lid per hole set (" + ", ".join(variants(L)) + f"), {len(Cv['vents'])} vent slots"
            + (f", cut-out at {len(Cv['keyholes'])} keyhole(s)" if Cv["keyholes"] else "")]


def variants(L):
    """{lid file name: post positions}: one lid per board hole set."""
    out = {}
    for b in __import__("boards").ENABLED_BOARDS:
        pos = tuple(sorted((round(x, 4), round(y, 4)) for x, y in S.mounts_for(L, b)))
        name = "board_cover_taishanpi_1m" if b.name == "taishanpi_1m" else "board_cover_58x49"
        out.setdefault(name, pos)
    return out


def variant_for(L, board):
    pos = tuple(sorted((round(x, 4), round(y, 4)) for x, y in S.mounts_for(L, board)))
    return next(n for n, v in variants(L).items() if v == pos)


def build_cover(L, board=None, posts=True):
    """The lid for `board`'s hole set (default: params.BOARD), PRINT
    orientation: lid top on the bed (z = 0), posts up; x / y are display
    coords and z_display = lid_top + z. posts=False: the plate alone (the 3D
    viewer adds the fitted board's posts)."""
    import boards as B
    Cv = L["cover"]
    board = board or B.selected()
    up = (Align.CENTER, Align.CENTER, Align.MIN)
    t, h = P.LID_T, Cv["post_h"]
    lx0, ly0, lx1, ly1 = Cv["lid"]
    lid = S._rbox(lx0, ly0, lx1, ly1, 2.0, 0, t)
    for a, b, c, d in Cv["tabs"]:
        lid += S._rbox(a, b, c, d, 2.0, 0, t)
    rr, R = P.LID_POST_D / 2, P.BOSS_ROOT_R
    for x, y in (variants(L)[variant_for(L, board)] if posts else ()):  # solid posts, root fillet
        lid += Pos(x, y, t) * Cylinder(rr, h, align=up)
        ring = Pos(x, y, t) * Cylinder(rr + R, R, align=up)
        ring -= Pos(x, y, t + R) * Torus(rr + R, R)
        lid += ring
    for x, y in Cv["pillars"].values():  # pillar screws: clearance hole + the pillar's pocket (opens up in print)
        lid -= Pos(x, y, -1) * Cylinder(P.SCREW_CLEAR_D / 2, t + 2, align=up)
        lid -= Pos(x, y, P.LID_UNDER_HEAD) * Cylinder(pocket_r(), t, align=up)
        lid -= S._ef_chamfer(x, y, P.SCREW_CLEAR_D / 2, 0)
    for x, y in Cv["keyholes"]:
        kr = P.KEYHOLE_HEAD_D / 2 + P.WALL
        lid -= S._rbox(x - kr, y - kr, x + kr, y + P.KEYHOLE_SLOT_L + kr, kr - 0.01, -1, t + 1)
    for a, b, c, d in Cv["vents"]:
        lid -= S._rbox(a, b, c, d, P.VENT_SLOT_W / 2 - 0.01, -1, t + 1)
    lid.label = variant_for(L, board) if posts else "board_cover"
    return lid


def cover_to_assembly(part, L):
    """Print orientation -> display coords (a shift: the print z axis points
    from the lid top towards the case)."""
    p = Pos(0, 0, L["cover"]["z"]["lid_top"]) * part
    p.label = part.label
    return p


def lid_standoffs(L, board):
    """The lid's posts for one board, display coords, for the viewer and the
    interference check (they are part of the lid)."""
    z = L["cover"]["z"]
    h = L["cover"]["post_h"]
    out = []
    for x, y in S.mounts_for(L, board):
        c = Pos(x, y, z["lid_under"]) * Cylinder(P.LID_POST_D / 2, h, align=(Align.CENTER, Align.CENTER, Align.MIN))
        c.label = "lid_post"
        out.append(c)
    return out


def pillar(x, y, t, h, pilot_d):
    """One pillar for the back plate in print orientation (base at z = t, up):
    cylinder, root fillet, LID_PILLAR_GUSSETS triangular gussets, blind
    pilot from the top. Returns (solid, pilot cutter)."""
    up = (Align.CENTER, Align.CENTER, Align.MIN)
    r, R = P.LID_PILLAR_D / 2, P.LID_PILLAR_ROOT_R
    p = Pos(x, y, t) * Cylinder(r, h, align=up)
    ring = Pos(x, y, t) * Cylinder(r + R, R, align=up)
    ring -= Pos(x, y, t + R) * Torus(r + R, R)
    p += ring
    gl, gh, gt = P.LID_PILLAR_GUSSET_L, P.LID_PILLAR_GUSSET_H, P.LID_PILLAR_GUSSET_T
    tri = make_face(Polyline((r - 0.3, 0, 0), (r + gl, 0, 0), (r - 0.3, 0, gh), close=True))  # XZ plane, y = 0
    g0 = Pos(0, gt / 2, 0) * extrude(tri, amount=gt, dir=(0, -1, 0))
    for k in range(P.LID_PILLAR_GUSSETS):
        p += Pos(x, y, t) * Rot(0, 0, 45 + k * 360 / P.LID_PILLAR_GUSSETS) * g0
    cut = Pos(x, y, t + h - P.LID_PILOT_DEPTH) * Cylinder(pilot_d / 2, P.LID_PILOT_DEPTH + 1, align=up)
    return p, cut


def add_pillars(plate, L, to_back, t):
    """The lid pillars on the back plate (print orientation)."""
    import board_mounts
    Cv = L["cover"]
    cuts = []
    for x, y in Cv["pillars"].values():
        p, cut = pillar(to_back(x), y, t, Cv["pillar_h"], board_mounts.hole_d())
        plate += p
        cuts.append(cut)
    for c in cuts:
        plate -= c
    return plate
