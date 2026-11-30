"""Board cover (owner decision, option A; DECISIONS.md 78): a printed lid
over the board bay, standing on the board's own standoffs, the way most
single-board-computer cases do it.

- Stack: tray insert -> M-F standoff (TRAY_STANDOFF_H) -> board -> a second
  M-F standoff (lid standoff) whose stud goes through the board's hole and
  replaces the board screw -> lid -> M2.5 x LID_SCREW_L + washer from the top.
  The board is clamped between the two standoffs, and a press on the lid
  goes down the standoffs into the tray and the frame, not into the board.
- Lid standoff length: the smallest common length that keeps LID_GAP_MIN
  above the bay envelope (board top + BOARD_TOP_H).
- Lid: LID_T thick, over the bay + LID_MARGIN (never past the bay's left
  edge: the stand is one WALL further left), with holes for every board's
  standoff set (fit the screws for the board in use), vent slots over the
  board, and a cut-out at a wall keyhole it would cover.
- Open sides: left (stand, DSI FFC in), the port sides (USB / Ethernet down,
  long-edge ports out) and the top (camera FFC). Per-board side panels go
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
    need = P.BOARD_TOP_H + P.LID_GAP_MIN
    ok = [h for h in P.STANDOFF_COMMON_H if h >= need - 1e-9]
    if not ok:
        raise AssertionError(f"board cover: no common standoff length >= {need:.1f}")
    return min(ok)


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
    eng = P.LID_SCREW_L - P.WASHER_T - P.LID_T
    if P.LID_SCREW_L not in P.SCREW_LENGTHS:
        bad.append(f"LID_SCREW_L {P.LID_SCREW_L} not a standard length")
    if not P.INSERT_LENGTH / 2 <= eng <= Cv["standoff_h"] / 2:
        bad.append(f"lid screw {eng:.1f} mm into the standoff, outside {P.INSERT_LENGTH / 2}..{Cv['standoff_h'] / 2}")
    gap = z["envelope"] - z["lid_under"]
    if gap < P.LID_GAP_MIN - 1e-9:
        bad.append(f"lid only {gap:.2f} mm above the bay envelope (< LID_GAP_MIN {P.LID_GAP_MIN:g})")
    if P.TRAY_STUD_L < P.PCB_T + P.INSERT_LENGTH / 2:  # the lid standoff's stud must reach into the lower one
        bad.append(f"lid standoff stud {P.TRAY_STUD_L:g} too short for the board + engagement")
    lx0, ly0, lx1, ly1 = Cv["lid"]
    if lx0 < L["stand_rect"][2] + P.WALL - 1e-9:
        bad.append("lid reaches over the stand")
    if bad:
        raise AssertionError("Board cover:\n  " + "\n  ".join(bad))
    return [f"lid {lx1 - lx0:.1f} x {ly1 - ly0:.1f} x {P.LID_T:g} at ({lx0:.1f}, {ly0:.1f}) on the board's standoffs: "
            f"a second M-F standoff {Cv['standoff_h']:g} mm on top of the board (its stud replaces the board "
            f"screw), M2.5x{P.LID_SCREW_L} + washer from the top, {eng:.1f} mm in",
            f"lid underside {gap:.1f} mm above the bay envelope (board top + BOARD_TOP_H {P.BOARD_TOP_H:g}); "
            f"lid top {-z['lid_top'] - P.PLATE_T:.1f} mm past the back plate",
            f"{len(Cv['holes'])} screw holes (every board's set: fit the 4 for your board), {len(Cv['vents'])} vent "
            f"slots" + (f", cut-out at {len(Cv['keyholes'])} keyhole(s)" if Cv["keyholes"] else "")]


def build_cover(L):
    """The lid in PRINT orientation: lid top on the bed (z = 0); x / y are
    display coords and z_display = lid_top + z."""
    Cv = L["cover"]
    up = (Align.CENTER, Align.CENTER, Align.MIN)
    lx0, ly0, lx1, ly1 = Cv["lid"]
    t = P.LID_T
    lid = S._rbox(lx0, ly0, lx1, ly1, 2.0, 0, t)
    for x, y in Cv["holes"]:
        lid -= Pos(x, y, -1) * Cylinder(P.SCREW_CLEAR_D / 2, t + 2, align=up)
        lid -= S._ef_chamfer(x, y, P.SCREW_CLEAR_D / 2, 0)
    for x, y in Cv["keyholes"]:
        kr = P.KEYHOLE_HEAD_D / 2 + P.WALL
        lid -= S._rbox(x - kr, y - kr, x + kr, y + P.KEYHOLE_SLOT_L + kr, kr - 0.01, -1, t + 1)
    for a, b, c, d in Cv["vents"]:
        lid -= S._rbox(a, b, c, d, P.VENT_SLOT_W / 2 - 0.01, -1, t + 1)
    lid.label = "board_cover"
    return lid


def cover_to_assembly(part, L):
    """Print orientation -> display coords (a shift: the print z axis points
    from the lid top towards the case)."""
    p = Pos(0, 0, L["cover"]["z"]["lid_top"]) * part
    p.label = part.label
    return p


def lid_standoffs(L, board):
    """The lid standoffs (board top -> lid) for one board, display coords,
    as cylinders for the assembly and the interference check."""
    z = L["cover"]["z"]
    h = L["cover"]["standoff_h"]
    r = S.standoff_corner_d() / 2
    out = []
    for x, y in S.mounts_for(L, board):
        c = Pos(x, y, z["board_top"]) * Cylinder(r, h, align=(Align.CENTER, Align.CENTER, Align.MAX))
        c.label = "lid_standoff"
        out.append(c)
    return out
