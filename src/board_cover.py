"""Board cover (owner decision, option A; DECISIONS.md 78, 86): a printed
lid over the board bay, with posts printed on it that stand on the board.

- Stack: printed boss on the back plate -> board -> post on the lid's
  underside (printed with the lid, LID_POST_D across, on the board's hole
  keep-out) -> one M2.5 x LID_SCREW_L self-tapping screw + washer from the
  top, through lid, post and board into the boss. One screw per hole holds
  both the lid and the board, and a press on the lid goes down the posts
  into the bosses, not into the board. No brass, no loose spacers.
- Post length: board top + BOARD_TOP_H + LID_GAP_MIN.
- The posts follow one hole set, so there is one lid per set:
  board_cover_58x49 (Raspberry Pi 5, TaishanPi 3M, driver board) and
  board_cover_taishanpi_1m.
- Lid: LID_T thick, over the bay + LID_MARGIN (never past the bay's left
  edge: the stand is one WALL further left), with holes for every board's
  standoff set (fit the screws for the board in use), vent slots over the
  board, and a cut-out at a wall keyhole it would cover.
- Open sides: left (stand, DSI FFC in), the port sides (USB / Ethernet down,
  long-edge ports out) and the top. Per-board side panels go
  through the `io_panel` hook in boards.py (not made yet).

Why not posts on the tray: placed by rule around the bay, only 3 posts fit
(the stand takes the left, the cables going down take the bottom-left) and
the bay centre fell outside them.

Front coords like the rest of the case; behind the case z < 0. Printed
flat, lid top on the bed.
"""

from build123d import Align, Cylinder, Pos

import params as P
import stand as S


def lid_standoff_h():
    """Lid post length (the name is kept from the brass lid standoffs)."""
    return P.BOARD_TOP_H + P.LID_GAP_MIN


def z_levels():
    """Display z of the board top, the bay envelope, the lid underside and top."""
    z_board_top = -(P.PLATE_T + P.STANDOFF_H + P.PCB_T)
    z_env = z_board_top - P.BOARD_TOP_H
    z_under = z_board_top - lid_standoff_h()
    return {"board_top": z_board_top, "envelope": z_env, "lid_under": z_under, "lid_top": z_under - P.LID_T}


def cover_layout(L, boards=None):
    """Lid outline, holes, vents, keyhole cut-outs."""
    bx0, by0, bx1, by1 = L["bay"]
    m = P.LID_MARGIN
    ox0, oy0, ox1, oy1 = L["outline"]
    lid = (bx0, by0 - m, min(bx1 + m, ox1 - L["outline_r"]), by1 + m)
    holes = sorted({(round(x, 4), round(y, 4)) for _, x, y in L["board_holes"]})
    kr = P.KEYHOLE_HEAD_D / 2 + P.WALL
    keyholes = [(x, y) for x, y in L["keyholes"]
                if S._overlap((x - kr, y - kr, x + kr, y + P.KEYHOLE_SLOT_L + kr), lid)]
    hr = P.SCREW_HEAD_KEEP_D / 2 + P.WALL  # vents a WALL clear of every screw head
    vw, vp = P.VENT_SLOT_W, P.VENT_PITCH
    n = int((bx1 - bx0 - 2 * P.WALL + P.WALL) // vp)
    span = n * vp - P.WALL
    v0 = (bx0 + bx1) / 2 - span / 2
    vents = []
    for i in range(n):  # slots along Y, split around the holes they would cross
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
    return {"lid": lid, "holes": holes, "keyholes": keyholes, "vents": vents, "z": z_levels(),
            "standoff_h": lid_standoff_h()}


def check_cover(L):
    """Screws and clearances. Raises on failure; returns report lines."""
    Cv = L["cover"]
    z = Cv["z"]
    bad = []
    eng = P.LID_SCREW_L - P.WASHER_T - P.LID_T - Cv["standoff_h"] - P.PCB_T  # into the boss
    if P.LID_SCREW_L not in P.SELF_TAP_LENGTHS:
        bad.append(f"LID_SCREW_L {P.LID_SCREW_L} not in SELF_TAP_LENGTHS")
    if not P.SELF_TAP_ENGAGE_MIN <= eng <= P.STANDOFF_H - 1.0:
        bad.append(f"lid screw {eng:.1f} mm into the boss, outside {P.SELF_TAP_ENGAGE_MIN:g}..{P.STANDOFF_H - 1:g}")
    for b in __import__("boards").ENABLED_BOARDS:  # the post stands on the board's hole keep-out
        if b.keepout_d is not None and P.LID_POST_D > b.keepout_d + 1e-9:
            bad.append(f"{b.name}: lid post {P.LID_POST_D:g} > hole keep-out {b.keepout_d:.3f}")
    gap = z["envelope"] - z["lid_under"]
    if gap < P.LID_GAP_MIN - 1e-9:
        bad.append(f"lid only {gap:.2f} mm above the bay envelope (< LID_GAP_MIN {P.LID_GAP_MIN:g})")
    lx0, ly0, lx1, ly1 = Cv["lid"]
    if lx0 < L["stand_rect"][2] + P.WALL - 1e-9:
        bad.append("lid reaches over the stand")
    if bad:
        raise AssertionError("Board cover:\n  " + "\n  ".join(bad))
    return [f"lid {lx1 - lx0:.1f} x {ly1 - ly0:.1f} x {P.LID_T:g} at ({lx0:.1f}, {ly0:.1f}) with 4 posts "
            f"{P.LID_POST_D:g} x {Cv['standoff_h']:g} on the board: M2.5x{P.LID_SCREW_L} self-tapping + washer "
            f"through lid, post and board, {eng:.1f} mm into the boss (replaces the board screw)",
            f"lid underside {gap:.1f} mm above the bay envelope (board top + BOARD_TOP_H {P.BOARD_TOP_H:g}); "
            f"lid top {-z['lid_top'] - P.PLATE_T:.1f} mm past the back plate",
            f"one lid per hole set (" + ", ".join(variants(L)) + f"), {len(Cv['vents'])} vent "
            f"slots" + (f", cut-out at {len(Cv['keyholes'])} keyhole(s)" if Cv["keyholes"] else "")]


def variants(L):
    """{lid file name: hole positions}: one lid per board hole set."""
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
    coords and z_display = lid_top + z. posts=False: the plate alone with
    every set's holes (the 3D viewer adds the fitted board's posts)."""
    import boards as B
    from build123d import Torus
    Cv = L["cover"]
    board = board or B.selected()
    holes = variants(L)[variant_for(L, board)] if posts else Cv["holes"]
    up = (Align.CENTER, Align.CENTER, Align.MIN)
    lx0, ly0, lx1, ly1 = Cv["lid"]
    t, h = P.LID_T, Cv["standoff_h"]
    lid = S._rbox(lx0, ly0, lx1, ly1, 2.0, 0, t)
    rr, R = P.LID_POST_D / 2, P.BOSS_ROOT_R
    for x, y in holes if posts else ():  # posts with a root fillet, like the bosses
        lid += Pos(x, y, t) * Cylinder(rr, h, align=up)
        ring = Pos(x, y, t) * Cylinder(rr + R, R, align=up)
        ring -= Pos(x, y, t + R) * Torus(rr + R, R)
        lid += ring
    for x, y in holes:
        lid -= Pos(x, y, -1) * Cylinder(P.SCREW_CLEAR_D / 2, t + h + 2, align=up)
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
    """The lid's posts (board top -> lid) for one board, display coords, for
    the interference check (they are part of the lid)."""
    z = L["cover"]["z"]
    h = L["cover"]["standoff_h"]
    out = []
    for x, y in S.mounts_for(L, board):
        c = Pos(x, y, z["board_top"]) * Cylinder(P.LID_POST_D / 2, h, align=(Align.CENTER, Align.CENTER, Align.MAX))
        c -= Pos(x, y, z["board_top"] + 1) * Cylinder(P.SCREW_CLEAR_D / 2, h + 2,
                                                       align=(Align.CENTER, Align.CENTER, Align.MAX))
        c.label = "lid_post"
        out.append(c)
    return out
