"""Every dimension of the stand, in one place.

All lengths are millimetres, angles are degrees, masses are grams.

Rule: no value here is guessed. A value is either
  * given by the project brief,
  * taken from a named published standard/drawing (cited in the comment), or
  * None with a `# TODO: measure from drawing` comment.

Code that needs a None value must call `require()` so the build stops with a
clear message instead of silently using a made-up number.
"""

# ---------------------------------------------------------------------------
# Display: CC10128007-31C, 10.1" MIPI-DSI, 800x1280, ILI9881C
# ---------------------------------------------------------------------------
# Candidate values from "Spec CC10128007-31C" V0.0 (2022-09-29), p.11
# "Mechanical dimension". Kept as None until confirmed against the physical
# panel and the JD-101054-V6 case drawing (.dwg). Spec values in comments.
DISPLAY_W = None  # TODO: measure from drawing  (spec p.11: *143.00 +/-0.2 outline)
DISPLAY_H = None  # TODO: measure from drawing  (spec p.11: *228.60 +/-0.2 outline)
DISPLAY_T = None  # TODO: measure from drawing  (spec p.11: *2.6 +/-0.2; spec p.4 says
                  #       backlight NOT included in the OLB module -> check real stack-up)
DISPLAY_AA_W = None  # TODO: measure from drawing  (spec p.4/p.11: 135.36 active area)
DISPLAY_AA_H = None  # TODO: measure from drawing  (spec p.4/p.11: 216.58 active area)

# Display's own mounting holes, list of (x, y) from the panel's lower-left
# corner, viewed from the back. The spec drawing shows none.
DISPLAY_HOLES = None  # TODO: measure from drawing
DISPLAY_HOLE_D = None  # TODO: measure from drawing

# FPC exit, on the short (bottom) edge. Spec p.11, back view: connector
# reference dims (52.91) from the right edge, (11.48) below the glass.
FPC_EXIT_X = None  # TODO: measure from drawing  (spec p.11: (52.91), reference dim)
FPC_EXIT_W = None  # TODO: measure from drawing  (31-pin FH26-compatible FPC width)
FPC_TAIL_L = None  # TODO: measure from drawing  (spec p.11: (11.48), reference dim)
FPC_MIN_BEND_R = None  # TODO: measure from drawing  (FPC datasheet; minimum bend radius)

# ---------------------------------------------------------------------------
# Printing / structure
# ---------------------------------------------------------------------------
WALL = 2.4  # brief: wall thickness >= 2.4
PLATE_T = WALL  # back plate thickness: the minimum wall, until a stiffer value is chosen
BED_W = 220.0  # brief: each part fits a 220 x 220 bed
BED_D = 220.0
MAX_OVERHANG_DEG = 45.0  # brief: no overhang steeper than 45 deg in print orientation

# ---------------------------------------------------------------------------
# Board mounting holes
# ---------------------------------------------------------------------------
HOLE_MODE = "insert"  # "insert" (M2.5 heat-set) or "through" (plain clearance hole)
INSERT_HOLE_D = 3.6  # brief: M2.5 heat-set insert hole
INSERT_L = None  # TODO: measure from drawing  (length of the insert you buy; sets boss height)
M25_CLEAR_D = 2.9  # ISO 273 "medium" clearance hole for M2.5
MIN_HOLE_SPACING = 6.0  # brief: report holes from different boards closer than this

# Board placement on the back plate: {board name: (x, y)} offset of the
# board's lower-left corner from the plate's lower-left corner.
# A board not listed here is centred on the plate.
BOARD_PLACEMENT = {}

# Standoff height under the boards (clearance for underside parts + FPC).
STANDOFF_H = None  # TODO: measure from drawing

# ---------------------------------------------------------------------------
# VESA (optional)
# ---------------------------------------------------------------------------
VESA_ENABLED = False
VESA_PITCH = 75.0  # brief: VESA MIS-D 75 x 75
M4_CLEAR_D = 4.5  # ISO 273 "medium" clearance hole for M4

# ---------------------------------------------------------------------------
# Stand
# ---------------------------------------------------------------------------
TILT_DEG = 70.0  # brief: viewing angle from horizontal
FOOT_DEPTH = None  # TODO: measure from drawing  (set after the tip-over check)
FOOT_W = None  # TODO: measure from drawing

# Rough masses for the tip-over check (grams). Weigh the real parts.
MASS_DISPLAY = None  # TODO: measure from drawing  (weigh panel + backlight)
MASS_BOARD = None  # TODO: measure from drawing  (weigh Pi 5 + cooler)
MASS_STAND = None  # TODO: measure from drawing  (slicer estimate, or weigh print)

# ---------------------------------------------------------------------------
# Vents behind the board area
# ---------------------------------------------------------------------------
VENT_SLOT_W = None  # TODO: measure from drawing
VENT_SLOT_L = None  # TODO: measure from drawing
VENT_PITCH = None  # TODO: measure from drawing

# ---------------------------------------------------------------------------
# Optional HDMI/USB-C -> DSI driver board
# ---------------------------------------------------------------------------
DRIVER_BOARD_OUTLINE = None  # (w, h) or None = no driver board mount
DRIVER_BOARD_HOLES = None  # [(x, y), ...] or None


def require(**values):
    """Raise a clear error if any of the named parameters is still None.

    Usage: require(DISPLAY_W=DISPLAY_W, DISPLAY_H=DISPLAY_H)
    """
    missing = [name for name, v in values.items() if v is None]
    if missing:
        raise ValueError(
            "Missing dimensions in src/params.py (still None, see TODO): "
            + ", ".join(missing)
        )
    return tuple(values.values()) if len(values) > 1 else next(iter(values.values()))
