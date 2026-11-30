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
# Source: "Spec CC10128007-31C" V0.0 (2022-09-29), p.4 and p.11
# "Mechanical dimension". Values marked * on the drawing are key dimensions.
# Not yet checked against the physical panel or the JD-101054-V6 case .dwg.
DISPLAY_W = 143.00  # spec p.11: *143.00 +/-0.2 outline
DISPLAY_H = 228.60  # spec p.11: *228.60 +/-0.2 outline
DISPLAY_T = 2.6  # spec p.11: *2.6 +/-0.2. CAUTION: spec p.4 says the backlight is
                 # NOT included in this OLB module, p.11 shows a 28-LED backlight.
                 # Measure the real panel + backlight stack before designing the pocket.
DISPLAY_AA_W = 135.36  # spec p.4/p.11: active area
DISPLAY_AA_H = 216.58  # spec p.4/p.11: active area
DISPLAY_AA_LEFT = 3.82  # spec p.11 front view: (3.82 +/-0.4) outline edge -> AA, reference
DISPLAY_AA_TOP = 3.23  # spec p.11 front view: (3.23 +/-0.4) top edge -> AA, reference

# Display's own mounting holes, list of (x, y) from the panel's lower-left
# corner, viewed from the back. The spec drawing shows none.
DISPLAY_HOLES = None  # TODO: measure from drawing
DISPLAY_HOLE_D = None  # TODO: measure from drawing

# FPC exits the short (bottom) edge. Both are reference dims (in brackets)
# on spec p.11, back view; confirm which FPC feature 52.91 is measured to.
FPC_EXIT_X_FROM_RIGHT_BACK = 52.91  # spec p.11 back view: right outline edge -> FPC connector
FPC_TAIL_L = 11.48  # spec p.11 back view: bottom outline edge -> end of FPC tail
FPC_EXIT_W = None  # TODO: measure from drawing  (31-pin FH26-compatible FPC width)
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
INSERT_LENGTH = 4.0  # brief: M2.5 heat-set insert length
BOSS_H = INSERT_LENGTH + 1.0  # brief: boss height above the plate = insert length + 1
# Boss outer diameter: insert hole + one WALL each side (derived, not chosen).
# Computed per hole size in stand.boss_d().
M25_CLEAR_D = 2.9  # ISO 273 "medium" clearance hole for M2.5
# For boards mounted with M3 screws. Not used by default: TaishanPi 3M has
# 3.2 mm (M3) PCB holes but is mounted with M2.5 (see boards.py).
M3_INSERT_HOLE_D = None  # TODO: measure from drawing  (from the M3 insert's datasheet)
M3_CLEAR_D = 3.4  # ISO 273 "medium" clearance hole for M3
MIN_HOLE_SPACING = 6.0  # brief: report holes from different boards closer than this

# Board placement on the back plate: {board name: (x, y)} offset of the
# board's lower-left corner from the plate's lower-left corner.
BOARD_PLACEMENT = {}
# Boards not in BOARD_PLACEMENT:
#   "lower_left" - all share one lower-left corner (group centred on the plate),
#                  so Pi and TaishanPi 3M (same 58 x 49 pattern) share holes
#   "center"     - each board centred on its own
BOARD_ALIGN = "lower_left"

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
