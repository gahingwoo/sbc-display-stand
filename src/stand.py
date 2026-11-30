"""Parametric display stand model (build123d).

Two entry points:
  build_test_plate()  - flat plate carrying the enabled boards' hole patterns.
                        Sized from the boards only, so it builds today.
  build_stand()       - the full stand. Raises until the display dimensions
                        in params.py are filled in.

Print orientation of the test plate: flat on the bed, outside face down,
holes vertical. No overhangs.
"""

from math import cos, radians

from build123d import Align, Box, Cylinder, Pos

import boards as B
import params as P

_A = (Align.MIN, Align.MIN, Align.MIN)


_HOLE_D = {
    # hole_size: {HOLE_MODE: params name}
    "M2.5": {"insert": "INSERT_HOLE_D", "through": "M25_CLEAR_D"},
    "M3": {"insert": "M3_INSERT_HOLE_D", "through": "M3_CLEAR_D"},
}


def board_hole_d(board):
    """Plate hole diameter for `board`, from its screw size and HOLE_MODE."""
    if P.HOLE_MODE not in ("insert", "through"):
        raise ValueError(f"params.HOLE_MODE must be 'insert' or 'through', got {P.HOLE_MODE!r}")
    if board.hole_size not in _HOLE_D:
        raise ValueError(f"{board.name}: no hole diameter for screw size {board.hole_size!r}")
    name = _HOLE_D[board.hole_size][P.HOLE_MODE]
    return P.require(**{name: getattr(P, name)})


def test_plate_size(boards=None):
    boards = boards if boards is not None else B.ENABLED_BOARDS
    for b in boards:
        b.check()
    w = max(b.outline[0] for b in boards) + 2 * P.WALL
    h = max(b.outline[1] for b in boards) + 2 * P.WALL
    return w, h


def _cut_holes(part, holes_xy, d, t):
    for x, y in holes_xy:
        # Cylinder is centred on its origin; make it taller than the plate.
        part -= Pos(x, y, t / 2) * Cylinder(d / 2, t * 3)
    return part


def build_test_plate(boards=None):
    """Plate with the hole pattern of every enabled board.

    Returns (part, notes). `notes` lists things the plate does not cover yet.
    """
    boards = boards if boards is not None else B.ENABLED_BOARDS
    if not boards:
        raise ValueError("boards.ENABLED_BOARDS is empty")
    w, h = test_plate_size(boards)
    t = P.PLATE_T
    plate = Box(w, h, t, align=_A)
    for b in boards:
        holes = B.placed_holes([b], w, h)
        plate = _cut_holes(plate, [(x, y) for _, x, y in holes], board_hole_d(b), t)

    notes = []
    if P.HOLE_MODE == "insert":
        notes.append(
            f"HOLE_MODE='insert': insert holes go straight through the "
            f"{t} mm plate. Heat-set inserts need bosses/standoffs at least INSERT_L "
            "tall; not modelled until STANDOFF_H and INSERT_L are set."
        )
    if P.STANDOFF_H is None:
        notes.append("No standoffs: STANDOFF_H is None.")
    plate.label = "back_plate_test"
    return plate, notes


def build_stand():
    """Full stand. Stops with a clear error while dimensions are missing."""
    P.require(
        DISPLAY_W=P.DISPLAY_W,
        DISPLAY_H=P.DISPLAY_H,
        DISPLAY_T=P.DISPLAY_T,
        DISPLAY_HOLES=P.DISPLAY_HOLES,
        DISPLAY_HOLE_D=P.DISPLAY_HOLE_D,
        FPC_EXIT_X_FROM_RIGHT_BACK=P.FPC_EXIT_X_FROM_RIGHT_BACK,
        FPC_EXIT_W=P.FPC_EXIT_W,
        FPC_MIN_BEND_R=P.FPC_MIN_BEND_R,
        STANDOFF_H=P.STANDOFF_H,
        INSERT_L=P.INSERT_L,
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
        DISPLAY_H=P.DISPLAY_H,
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
