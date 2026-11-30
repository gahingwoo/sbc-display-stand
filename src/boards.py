"""Single-board computer mounting definitions.

Coordinates: (x, y) in mm from the board's lower-left corner, top view,
board lying with its long edge along X.
"""

from dataclasses import dataclass, field
from itertools import combinations
from math import hypot

import params as P


@dataclass(frozen=True)
class Board:
    name: str
    outline: tuple | None  # (w, h), None = not yet known
    holes: list | None = field(default=None)  # [(x, y), ...], None = not yet known
    hole_size: str = "M2.5"
    standoff_h: float | None = None
    source: str = ""

    def check(self):
        """Raise if this board has unknown dimensions."""
        P.require(
            **{f"{self.name}.outline": self.outline, f"{self.name}.holes": self.holes}
        )


# Raspberry Pi 3B+, 4B and 5 share the same footprint.
# Source: official Raspberry Pi mechanical drawings: board 85 x 56,
# holes on a 58 x 49 rectangle, 3.5 in from the board edge, M2.5.
_PI_EDGE = 3.5
_PI_HOLES = [
    (_PI_EDGE, _PI_EDGE),
    (_PI_EDGE + 58.0, _PI_EDGE),
    (_PI_EDGE, _PI_EDGE + 49.0),
    (_PI_EDGE + 58.0, _PI_EDGE + 49.0),
]

RASPBERRY_PI = Board(
    name="raspberry_pi",
    outline=(85.0, 56.0),
    holes=_PI_HOLES,
    standoff_h=P.STANDOFF_H,
    source="Raspberry Pi 3B+/4B/5 official mechanical drawing",
)

# LCSC TaishanPi 3M (立创·泰山派3M, RK3576).
# Source: LCEDA Pro project "ProPrj_立创·泰山派3M-RK3576开发板_v1.4.epro2", PCB doc:
#   board outline (layer 11): rectangle 3346.4567 x 2244.0945 mil = 85.0 x 57.0 mm,
#                             corner radius 118.1102 mil = 3.0 mm
#   M1..M4 footprint "m3 125x300" (tags 螺丝孔, M3): via drill 125.9842 mil = 3.2 mm,
#   centres at 137.7953 / 2421.2598 mil (x) and 137.7953 / 2066.9291 mil (y)
#   = 3.5 / 61.5 mm and 3.5 / 52.5 mm. Same 58 x 49 pattern as the Raspberry Pi,
#   but the board is 1 mm taller (57 vs 56), so the top holes sit 4.5 mm from the edge.
# EasyEDA Pro is y-up, so y = 0 is the bottom edge in top view.
_MIL = 0.0254
TAISHANPI_3M = Board(
    name="taishanpi_3m",
    outline=(3346.4567 * _MIL, 2244.0945 * _MIL),
    holes=[
        (137.7953 * _MIL, 137.7953 * _MIL),
        (2421.2598 * _MIL, 137.7953 * _MIL),
        (137.7953 * _MIL, 2066.9291 * _MIL),
        (2421.2598 * _MIL, 2066.9291 * _MIL),
    ],
    # The PCB has M3 holes (3.2 drill), but we mount it with M2.5 screws so the
    # plate uses one screw size for every board. M2.5 passes through 3.2.
    hole_size="M2.5",
    standoff_h=P.STANDOFF_H,
    source="LCEDA Pro PCB v1.4 (board outline layer + M1..M4)",
)

ESP32_P4 = Board(
    name="esp32_p4",
    outline=None,  # TODO: measure from drawing
    holes=None,  # TODO: measure from drawing
    standoff_h=P.STANDOFF_H,
)

ALL_BOARDS = {b.name: b for b in (RASPBERRY_PI, TAISHANPI_3M, ESP32_P4)}

# Boards whose hole patterns go on the back plate.
ENABLED_BOARDS = [RASPBERRY_PI]


def placement(board, plate_w, plate_h):
    """Lower-left corner of `board` on a plate of the given size."""
    if board.name in P.BOARD_PLACEMENT:
        return P.BOARD_PLACEMENT[board.name]
    w, h = board.outline
    return ((plate_w - w) / 2, (plate_h - h) / 2)


def placed_holes(boards, plate_w, plate_h):
    """[(board name, x, y)] for every hole, in plate coordinates."""
    out = []
    for b in boards:
        b.check()
        ox, oy = placement(b, plate_w, plate_h)
        out += [(b.name, ox + x, oy + y) for x, y in b.holes]
    return out


def clash_report(boards, plate_w, plate_h, min_spacing=P.MIN_HOLE_SPACING):
    """Pairs of holes from different boards closer than `min_spacing`.

    Holes are never moved; this only reports.
    """
    holes = placed_holes(boards, plate_w, plate_h)
    problems = []
    for (na, xa, ya), (nb, xb, yb) in combinations(holes, 2):
        if na == nb:
            continue
        d = hypot(xa - xb, ya - yb)
        if d < min_spacing:
            kind = "CLASH" if d < 1e-6 else "TOO CLOSE"
            problems.append(
                f"{kind}: {na} ({xa:.2f}, {ya:.2f}) vs {nb} ({xb:.2f}, {yb:.2f}) "
                f"-> {d:.2f} mm < {min_spacing} mm"
            )
    return problems
