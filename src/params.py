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
# Display: touch module JD-10054-V1-6pin (Easy Touch, 2024-07-17) =
#          cover lens + touch sensor fully laminated onto LCM CC10128007-31C
# ---------------------------------------------------------------------------
# Sources:
#   [DWG]  "JD-101054-V6翻盖.dwg", right-hand sheet "JD-10054-V1-6pin"
#          (the newer sheet; the left sheet "JD-10054-V1" has the same outline).
#          Positions read from the drawing geometry, not just dimension text.
#   [SPEC] "Spec CC10128007-31C" V0.0 (2022-09-29), p.4 and p.11 (LCM only).
# Frame: FRONT view, landscape (long edge along X), origin at the cover
# lens's lower-left corner, X right, Y up. The DWG's back view is this
# mirrored left-right.

# Cover lens (the outermost glass; this is the visible outline)
COVER_W = 240.98  # [DWG] 240.98 +/-0.1 COVER LENS O.D
COVER_H = 159.12  # [DWG] 159.12 +/-0.1 COVER LENS O.D
COVER_TOL = 0.1  # [DWG] +/- on COVER_W, COVER_H
COVER_R = 1.6  # [DWG] "4=R1.6" corner radius
COVER_T = 1.1  # [DWG] side view: Cover T=1.1mm
COVER_VA_W = 217.46  # [DWG] 217.46 +/-0.2 COVER LENS V.A (black print border inside)
COVER_VA_H = 135.6  # [DWG] 135.6 +/-0.2; V.A centred, 11.76 to each edge

# Touch sensor glass, laminated behind the cover with SCA
SENSOR_W = 229.56  # [DWG] 229.56 +/-0.15 SENSOR LENS O.D
SENSOR_H = 149.2  # [DWG] 149.2 +/-0.15
SENSOR_TOL = 0.15
SENSOR_X = 6.96  # [DWG] cover left edge -> sensor (front view; back view shows it on the right)
SENSOR_Y = 3.07  # [DWG] cover bottom edge -> sensor (top gap is 6.85)
SCA_T = 0.2  # [DWG] side view
SENSOR_T = 0.55  # [DWG] side view / notes
TP_T = 1.85  # [DWG] TP thickness 1.85 +/-0.1, excluding back adhesive (= 1.1 + 0.2 + 0.55)
TP_TOL = 0.1  # [DWG] +/- on TP_T

# LCM (LCD + backlight), laminated behind the sensor with OCA
OCA_T = 0.175  # [DWG] side view: OCA T=0.175mm
LCM_W = 228.6  # [DWG] block "FDA" 228.6 x 143.0; [SPEC] p.11 *228.60 +/-0.2
LCM_H = 143.0  # [DWG]; [SPEC] p.11 *143.00 +/-0.2
LCM_TOL = 0.2  # [SPEC] +/-
LCM_T = 2.5  # [DWG] LCM 2.5 +/-0.2 ([SPEC] p.11 says 2.6; DWG total 4.525 confirms 2.5)
LCM_X = 8.965  # [DWG] geometry: cover left edge -> LCM (front view); right gap 3.415
LCM_Y = 8.06  # [DWG] geometry: LCM centred vertically, (159.12 - 143) / 2
STACK_T = 4.525  # [DWG] "TP+LCM 全贴合总厚度 T=4.525 +/-0.3" (cover front -> LCM back)
STACK_TOL = 0.3
COMPONENT_T_MAX = 3.5  # [DWG] "元件区厚度 MAX 3.5 +/-0.1" (touch FPC component area)

# LCM active area. [SPEC] p.4/p.11 (LCM in portrait there).
DISPLAY_AA_W = 216.58  # long edge, along X in this frame
DISPLAY_AA_H = 135.36
DISPLAY_AA_CX = LCM_X + 111.52  # [DWG]/[SPEC] (111.52) LCM edge -> AA centre = 120.485,
                                # i.e. AA centred on the cover V.A (120.49)

# Mounting: the module has NO screw holes. [DWG] the cover lens is fixed by
# back adhesive (背胶) around its rear border, outside the sensor.
DISPLAY_HOLES = ()  # [DWG] none: adhesive mount
ADHESIVE_T = None  # TODO: measure from drawing  (back adhesive thickness; TP_T excludes it)

# LCM FPC (31-pin MIPI): leaves the LCM's right short edge in front view
# (the side with the 3.415 gap) and folds onto the LCM back.
# [DWG] block "FDA" (the LCM) has a box labelled "LCM 座子" (LCM connector
# area) on the LCM back, against the FPC edge: 55.919 along the edge x 26.169
# deep. Back view on the right sheet: x 1923.025..1949.195,
# y -453.023..-397.103; converted to front coords below.
# The DWG does NOT draw the bare 31-pin FPC, so this zone (FPC + connector)
# is an upper bound for the FPC width.
LCM_FPC_ZONE = (211.400, 74.996, 237.570, 130.916)  # [DWG] front coords x0, y0, x1, y1
FPC_EXIT_W = LCM_FPC_ZONE[3] - LCM_FPC_ZONE[1]  # [DWG] 55.919: exit zone width along
                                                # the LCM edge (>= the real FPC width)
FPC_EXIT_Y = (LCM_FPC_ZONE[1] + LCM_FPC_ZONE[3]) / 2  # [DWG] 102.956: zone centre (front Y)
# [SPEC] p.11 portrait back view, reference dims. Cross-check: measured from the
# LCM's other long edge, 52.91 -> front Y = LCM_Y + LCM_H - 52.91 = 98.15,
# inside LCM_FPC_ZONE (75.00..130.92).
FPC_EXIT_X_FROM_RIGHT_BACK = 52.91
FPC_TAIL_L = 11.48
FPC_MIN_BEND_R = 3.0  # ASSUMED: not on the DWG or the spec. Conservative value for a
                      # static bend of a typical 0.1-0.3 mm FPC (~10x thickness).
                      # To be verified at assembly (README "待验证").
FPC_SLOT_MARGIN = 1.0  # brief: slot = FPC width + this on each side
# What crosses the LCM slot: only a 31-pin 0.3 mm FFC. The panel's own FPC
# tail is 11.48 long ([SPEC] p.11), far too short to leave the case, so the
# joint (connector / adapter) sits inside, on the LCM back in the "LCM 座子"
# zone the DWG reserves for it, within the GAP_BEHIND_LCM gap. Only the FFC
# from that joint to the board passes through the back plate.
LCM_FFC_W = 31 * 0.3 + 0.3  # [datasheet C262545] FFC width (N*0.3)+0.3 for N = 31 -> 9.6
LCM_FFC_T = 0.15  # owner: FFC thickness (0.3 mm pitch, 31P)
LCM_FFC_LEN = 150.0  # owner: the FFC supplied with the panel is 150 mm long
LCM_FFC_SAME_SIDE = True  # ASSUMED (owner): contacts on the same side at both ends; TODO: confirm
FFC_INSERT_L = 3.0  # ASSUMED: FFC length inside each connector (insertion + stiffener)
FFC_STANDOFF_CLEARANCE = 1.0  # brief: FFC path to any standoff, minimum. 1.0 is tight:
                              # confirm at assembly (README "待验证").

# Touch FPC (6-pin, 0.5 pitch, H2.0 back-lock connector): leaves the bottom
# long edge, near the right in front view.
TOUCH_FPC_W = 26.00  # [DWG] back view: stiffener end width (0.2 steel + conductive tape)
TOUCH_FPC_RIGHT = 25.17  # [DWG] front view: cover right edge -> FPC right edge
TOUCH_FPC_TAIL = 66.27  # [DWG] front view: cover bottom edge -> FPC end
TOUCH_FPC_STIFF_L = 32.50  # [DWG] back view: stiffener length
# [DWG] layer FPC, outline polyline 38.179 x 71.037, back view x 1932.726..1970.905
# -> front X range of the touch FPC at its widest (the bonded end):
TOUCH_FPC_X = (189.690, 227.869)

# ---------------------------------------------------------------------------
# Printing / structure
# ---------------------------------------------------------------------------
WALL = 2.4  # brief: wall thickness >= 2.4
PLATE_T = WALL  # back plate thickness: the minimum wall, until a stiffer value is chosen
BED_W = 220.0  # brief: each part fits a 220 x 220 bed
BED_D = 220.0
MAX_OVERHANG_DEG = 45.0  # brief: no overhang steeper than 45 deg in print orientation

# ---------------------------------------------------------------------------
# Manufacturing (owner decision): how the case parts are made. Switches the
# material constants, the screw seats and the process-only features:
#   "fdm"    - 3D printed (default): parts split to the bed, lap joint +
#              dowels, teardrops, 45-degree cones, elephant-foot chamfers,
#              heat-set inserts; STL in print orientation + printability checks.
#   "cnc"    - machined (aluminium by default): one-piece frame and back plate,
#              round holes, no chamfers / dowels / lap; tapped M2.5 holes
#              instead of inserts; STEP only; DFM check: inside corners vs the
#              cutter radius.
#   "molded" - injection moulded (PC/ABS by default): one-piece parts, no FDM
#              features, M2.5 inserts (ultrasonic / heat-staked); STEP only;
#              DFM checks: rib and boss walls vs the nominal wall; draft TODO.
# ---------------------------------------------------------------------------
MANUFACTURE = __import__("os").environ.get("SBC_MANUFACTURE", "fdm")  # "fdm" | "cnc" | "molded";
# override per run: SBC_MANUFACTURE=cnc .venv/bin/python export.py
if MANUFACTURE not in ("fdm", "cnc", "molded"):
    raise ValueError(f"MANUFACTURE must be 'fdm', 'cnc' or 'molded', got {MANUFACTURE!r}")
FDM = MANUFACTURE == "fdm"
PROCESS_MATERIAL = {"fdm": "PETG", "cnc": "6061-T6", "molded": "PC/ABS"}  # defaults per process
# Material constants (density g/cm3, E MPa, CTE 1/K, Poisson):
MATERIALS = {
    "PETG": (1.27, 1700.0, 68e-6, 0.38),  # ASSUMED: printed PETG (datasheets ~2000 MPa moulded; printed lower)
    "6061-T6": (2.70, 68900.0, 23.6e-6, 0.33),  # ASSUMED: handbook values for 6061-T6 aluminium
    "PC/ABS": (1.15, 2300.0, 70e-6, 0.37),  # ASSUMED: typical unfilled PC/ABS moulding grade
}
CNC_TOOL_R = 1.0  # ASSUMED: smallest end mill radius (2 mm cutter) for inside corners
MOLD_RIB_MAX = 0.6  # ASSUMED moulding rule: rib thickness <= 0.6 x nominal wall
MOLD_BOSS_WALL_MAX = 0.75  # ASSUMED moulding rule: boss wall <= 0.75 x nominal wall (sink marks)

# ---------------------------------------------------------------------------
# Screws: ONE size for the whole stand (boards, frame <-> back plate, ...)
# ---------------------------------------------------------------------------
SCREW = "M2.5"  # brief: the only screw and heat-set insert size used anywhere
SCREW_D = 2.5  # nominal thread diameter of SCREW
# Screw seats: heat-set inserts (fdm, molded), or tapped holes (cnc).
INSERT_HOLE_D = 2.05 if MANUFACTURE == "cnc" else 3.6  # cnc: M2.5 tap drill (ISO 2306); else brief: insert hole
INSERT_LENGTH = 4.0  # brief: heat-set insert length (cnc: thread depth)
BOSS_H = INSERT_LENGTH + 1.0  # brief: boss height = insert length + 1
# Boss outer diameter: insert hole + one WALL each side (derived): stand.boss_d().
SCREW_CLEAR_D = 2.9  # ISO 273 "medium" clearance hole for M2.5
SCREW_HEAD_D = 5.0  # ISO 7045 M2.5 pan head, dk max: keep-out on the back plate's outer face
SCREW_HEAD_K = 1.75  # ISO 7045 M2.5 pan head height, k max
SCREW_LENGTHS = (3, 4, 5, 6, 8, 10, 12, 16, 20, 25)  # ISO 7045 M2.5 preferred lengths
WASHER_T = 0.5  # ISO 7089 M2.5 washer thickness. Under every M2.5 head (less creep on PETG), now the
                # captive washer of a combination screw (owner: no loose washers); same size assumed
WASHER_D = 6.0  # ISO 7089 M2.5 washer outer diameter (captive washer: CHECK the screw you buy)
SCREW_HEAD_KEEP_D = max(WASHER_D, SCREW_HEAD_D)  # derived: keep-out = larger of washer OD and head dk
FRAME_SCREW_L = 6  # back plate -> frame insert: PLATE_T + engagement; checked in stand.py
BOARD_SCREW_L = 6  # HOLE_MODE "through" only: inside -> F-F standoff (not used by the default build)
if SCREW != "M2.5":
    raise ValueError("SCREW_D / INSERT_HOLE_D / SCREW_CLEAR_D are M2.5 values; update them with SCREW")

# Board mounts (owner feedback, DECISIONS.md 86): one-piece printed bosses on
# the back plate, M2.5 self-tapping screws straight into them. No brass
# standoffs, no board tray, no inserts at the board (fewer printed parts, no
# standoff sorting). Bosses and their ribs: board_mounts.py.
HOLE_MODE = "selftap"  # "selftap": printed boss + self-tap pilot; "through" / "insert": older variants
MIN_HOLE_SPACING = 6.0  # brief: report holes from different boards closer than this

# Board placement on the back plate: {board name: (x, y)} offset of the
# board's lower-left corner from the plate's lower-left corner.
BOARD_PLACEMENT = {}
# Boards not in BOARD_PLACEMENT:
#   "lower_left" - all share one lower-left corner (group centred on the plate),
#                  so Pi and TaishanPi 3M (same 58 x 49 pattern) share holes
#   "center"     - each board centred on its own
BOARD_ALIGN = "lower_left"

# TaishanPi 1M (45 x 70, own hole pattern) in the bay frame (85 x 56, board
# coords of the bay), turned 90 degrees, see boards.in_bay(). Chosen so its
# standoffs keep 2 mount radii + WALL from the Pi-pattern standoffs (asserted
# in boards.check_offset_1m) and FFC_STANDOFF_CLEARANCE from the panel's
# touch FPC run (asserted in stand.touch_run); dx <= 5.8 for the touch run,
# dy 3.5..7.5 for the Pi pattern at that dx. Middle of the window.
TSPI1M_BAY_OFFSET = (5.5, 5.5)

# The board this build is for: BOM cables and adapters, previews and the 3D
# viewer's default. Every board in boards.ENABLED_BOARDS is still checked.
BOARD = "taishanpi_3m"  # "taishanpi_3m" | "taishanpi_1m" | "raspberry_pi_5" | "driver_board"

# Brass hex standoff (HOLE_MODE "through" only, not used by the default build).
STANDOFF_HEX_AF = 5.0  # across flats of a common M2.5 brass standoff; CHECK the part you buy.
STANDOFF_COMMON_H = (5.0, 6.0, 8.0, 10.0, 12.0, 15.0, 20.0)  # common M2.5 standoff lengths
# Board height = board bottom above the back plate's outer face (the printed
# boss height; the name is kept from the brass standoffs).
# Derivation (stand.standoff_h_min(), asserted): the FFC leaves an FPC slot
# vertically at the collar top (2 R - PLATE_T = 3.6 above the outer face),
# bends 90 deg with FPC_MIN_BEND_R (3.0), and runs flat into a bottom-side
# connector whose far face is "height above board" below the board:
#   TaishanPi FPC2 (DSI, H 1.0): 3.6 + 3.0 + 1.0 = 7.6
#   TaishanPi FPC3 (touch, H 2.0): 3.6 + 3.0 + 2.0 = 8.6   <- governs
# Kept at 10 (the brass standoff length it was): the board does not move.
STANDOFF_H = 10.0

# ---------------------------------------------------------------------------
# Display case: frame (holds the glass) + back plate (holds the boards)
# ---------------------------------------------------------------------------
GLASS_CLEARANCE = 0.25  # brief: per side, cover glass -> recess wall (short edges: Y)
# Long edges (X) get more: the PETG frame shrinks faster than the glass when
# cold. Derived in stand.py: max(GLASS_CLEARANCE, thermal shrink per side +
# COVER_TOL / 2) at T_MIN.
FIT_CLEARANCE = None  # TODO: measure from drawing  (per side, sensor/LCM pocket; from a
                      # test print. None = pocket at the drawing's max-material size)
# Gap behind the LCM: holds the frame's insert bosses and the FPC folds.
GAP_BEHIND_LCM = BOSS_H  # derived: the frame bosses are BOSS_H tall
# Worst-case clearance between a frame boss and the LCM / sensor glass
# (lateral, outside their back projection, or vertical). Asserted in stand.py.
LCM_BOSS_CLEARANCE = 1.0  # brief
# Back plate stiffening rib, added along a short edge where no frame boss
# fits outside the LCM projection. Sizes reuse existing values (derived).
RIB_W = WALL
RIB_H = BOSS_H
# Long edges: add frame bosses until neighbouring screws are at most this far apart.
LONG_EDGE_MAX_SPAN = 80.0  # brief

# Corner test block: the frame's lower-left corner (glass recess corner +
# one insert boss), one per clearance. Each version sets BOTH FIT_CLEARANCE
# (sensor/LCM pocket) and GLASS_CLEARANCE (glass recess) to the value.
CORNER_TEST_SIZE = 30.0  # brief: 30 x 30 mm
CORNER_TEST_CLEARANCES = (0.15, 0.25, 0.35)  # brief
# Thin strip across the glass's SHORT edge (two opposite recess walls), to
# measure the real per-side glass clearance: only the recess layer + a base.
STRIP_TEST_W = 30.0  # approved strip width (same as the corner block)
STRIP_TEST_BASE_T = 1.0  # brief: 1 mm base under the recess layer
STRIP_TEST_CLEARANCES = CORNER_TEST_CLEARANCES  # brief: 0.15 / 0.25 / 0.35
# Frame split: at the centre of the cover (approved: staggered halves).
# Back plate split: just past the board group, so all boards are on one half.
# Both are computed in stand.py and checked against holes/bosses/vents.

# ---------------------------------------------------------------------------
# VESA (optional)
# ---------------------------------------------------------------------------
VESA_ENABLED = True  # brief: the stand attaches through the back plate's VESA 75 holes
VESA_PITCH = 75.0  # brief: VESA MIS-D 75 x 75
# The VESA pattern and the stand use M4: the ONE exception to SCREW = M2.5.
# M4 pan screw from inside the case (head in the gap behind the LCM), through
# the back plate and the stand bracket, M4 nut on the stand side.
M4_CLEAR_D = 4.5  # ISO 273 "medium" clearance hole for M4
M4_HEAD_D = 8.0  # ISO 7045 M4 pan head dk max
M4_HEAD_K = 3.1  # ISO 7045 M4 pan head k max
M4_NUT_S = 7.0  # ISO 4032 M4 nut, across flats
M4_NUT_M = 3.2  # ISO 4032 M4 nut height
M4_LENGTHS = (5, 6, 8, 10, 12, 16, 20, 25, 30)  # ISO 7045 M4 preferred lengths
M4_WASHER_T = 0.8  # ISO 7089 M4 washer thickness
M4_WASHER_D = 9.0  # ISO 7089 M4 washer outer diameter
M4_HEAD_KEEP_D = max(M4_WASHER_D, M4_HEAD_D)  # derived: keep-out = larger of washer OD and head dk
VESA_SCREW_L = 16  # M4: washer + PLATE_T + STAND_T + washer + nut + protrusion; checked in stand.py

# ---------------------------------------------------------------------------
# Stand
# ---------------------------------------------------------------------------
TILT_DEG = 70.0  # brief: viewing angle from horizontal
TABLE_CLEARANCE = 2.0  # brief: every case feature except the stand base >= this above the table
# The stand is a separate part: a side profile (bracket on the back plate,
# leg, base on the table, front brace) extruded along X, printed on its side.
STAND_T = BOSS_H  # member thickness: the bracket holds INSERT_LENGTH + 1 deep inserts
# Foot position: derived in stand.py so the payload's centre of mass sits
# midway between the front table contact and the rear foot.

# Masses for the tip-over check (grams). The display spec and the DWG give NO
# weight, so the display is estimated from the drawing volumes x density.
MASS_SAFETY = 1.3  # brief: safety factor on the payload masses
GLASS_DENSITY = 2.5  # ASSUMED g/cm3, soda-lime glass; applied to the WHOLE stack
                     # (cover + sensor + LCM incl. backlight) -> errs heavy
MATERIAL = PROCESS_MATERIAL[MANUFACTURE]  # brief (fdm): PETG (Tg ~80 C; PLA softens at ~55-60 C)
# The PRINT_* names are kept: they are the case material's constants (MATERIALS).
PRINT_DENSITY, PRINT_E, PRINT_CTE, PRINT_NU = MATERIALS[MATERIAL]
GLASS_CTE = 9e-6  # ASSUMED 1/K, soda-lime glass
T_ASSEMBLY = 23.0  # ASSUMED deg C, assembly temperature
T_MIN, T_MAX = -10.0, 50.0  # ASSUMED deg C, storage / use range
# Load on the board (e.g. plugging in a cable), for the back plate deflection check.
BOARD_PRESS_N = 20.0  # ASSUMED N, applied through the board's 4 standoffs
MASS_DISPLAY = ((COVER_W * COVER_H * COVER_T + SENSOR_W * SENSOR_H * SENSOR_T
                 + LCM_W * LCM_H * LCM_T) / 1000 * GLASS_DENSITY
                * MASS_SAFETY)  # ASSUMED: drawing volumes x GLASS_DENSITY x MASS_SAFETY
MASS_BOARD = 62.0 * MASS_SAFETY  # ASSUMED: Raspberry Pi 5, 62 g (HiFiBerry listing; Raspberry Pi
                                 # publishes no official weight, other listings say 45 g) x 1.3.
                                 # TaishanPi 3M: no weight published, same value assumed.
# Printed parts (frame, back plate, stand): CAD volume x PRINT_DENSITY, computed in stand.py.

# ---------------------------------------------------------------------------
# Board bay: the FIXED board interface on the back plate. The case body does
# not change with the board: boards that match the bay mount directly, others
# need their own adapter plate (boards.py hooks). Front coords.
# ---------------------------------------------------------------------------
BAY_W, BAY_H = 85.0, 57.0  # largest supported outline (Pi 85 x 56, TaishanPi 3M 85 x 57)
BAY_HOLES = ((3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5))  # 58 x 49 (Pi / TaishanPi 3M),
                                                                  # bay coords seen from behind
# Bay position: derived in stand.case_layout (portrait, next to the centred
# VESA / stand on BOARD_SIDE, vertically centred).
BOARD_SIDE = "right"  # brief: "right" (front view) or "left"
BOARD_TOP_H = 17.0  # ASSUMED: tallest part above a board's top side (Pi USB/Ethernet stack)
LATERAL_MARGIN = 15.0  # brief: CoM to the stand base's side ends, minimum

# ---------------------------------------------------------------------------
# Vents behind the board bay (inside the standoff ring)
# ---------------------------------------------------------------------------
VENT_SLOT_W = 3.0  # ASSUMED: slot width
VENT_PITCH = VENT_SLOT_W + WALL  # derived: one WALL between slots
VENT_SLOT_L = None  # derived in stand.py: bay height minus the standoff ring

# ---------------------------------------------------------------------------
# Wall mounting: two keyhole slots in the back plate (head goes through into
# the gap behind the LCM, then the case drops onto the shank)
# ---------------------------------------------------------------------------
KEYHOLE_HEAD_D = 8.0  # ASSUMED: hole for the wall screw head (head <= ~7.5 mm)
KEYHOLE_HEAD_K = 3.5  # ASSUMED: wall screw head height (checked against the LCM gap)
KEYHOLE_SLOT_W = 4.5  # ASSUMED: slot for the shank (<= ~4 mm screw)
KEYHOLE_SLOT_L = 8.0  # ASSUMED: travel from the head hole centre to the slot end
KEYHOLE_SPACING = 150.0  # ASSUMED: centre distance, symmetric about the cover centre

# ---------------------------------------------------------------------------
# Frame split joint: 45-degree stepped lap + 2 dowel pins
# ---------------------------------------------------------------------------
DOWEL_D = 2.0  # ASSUMED: ISO 2338 2m6 x 4 parallel pin
DOWEL_L = 4.0  # ASSUMED
DOWEL_HOLE_D = 2.1  # ASSUMED: printed hole for the pin (tune on a test print)

# FDM elephant foot: 45-degree chamfer on the bed-side edge of round holes
EF_CHAMFER = 0.4  # ASSUMED

# ---------------------------------------------------------------------------
# Touch FPC: plugs into a 6P 0.5 mm adapter on the back plate (DWG: 6P,
# 0.5 pitch, back-lock H2.0, top/bottom contact), then a 6P FFC extension to
# the board. The adapter sits where the touch FPC tail ends.
# ---------------------------------------------------------------------------
TOUCH_ADAPTER_SIZE = None  # TODO: measure from drawing  (the adapter board you buy; keep-out only)
TOUCH_EXT_LEN = 100.0  # ASSUMED: 6P 0.5 mm FFC extension, adapter -> board (common stock length)

# ---------------------------------------------------------------------------
# Cable plugs on a board (checked for the driver board): overmold envelope
# (width, thickness, length out of the receptacle), plus a straight space
# before the cable may bend.
# ---------------------------------------------------------------------------
PLUG_BEND_SPACE = 10.0  # brief: free length after the plug for the cable bend
PLUGS = {
    "usb_c": (12.4, 6.5, 22.0),  # ASSUMED: typical USB-C cable plug overmold
    "mini_hdmi": (13.0, 6.8, 25.0),  # ASSUMED: typical mini HDMI (type C) plug overmold
}
PCB_T = 1.6  # ASSUMED: board thickness (for plug heights on the board's top side)

# ---------------------------------------------------------------------------
# Optional HDMI/USB-C -> DSI driver board
# ---------------------------------------------------------------------------
DRIVER_BOARD_OUTLINE = None  # (w, h) or None = no driver board mount
DRIVER_BOARD_HOLES = None  # [(x, y), ...] or None


def require(**values):
    """Raise a clear error if any of the named parameters is still None.

    Usage: require(STANDOFF_H=STANDOFF_H, FOOT_W=FOOT_W)
    """
    missing = [name for name, v in values.items() if v is None]
    if missing:
        raise ValueError(
            "Missing dimensions in src/params.py (still None, see TODO): "
            + ", ".join(missing)
        )
    return tuple(values.values()) if len(values) > 1 else next(iter(values.values()))


def check_display_stack():
    """Cross-check the drawing values against each other. Returns problems."""
    tol = 1e-6
    checks = [
        ("TP_T = COVER_T + SCA_T + SENSOR_T", TP_T, COVER_T + SCA_T + SENSOR_T),
        ("STACK_T = TP_T + OCA_T + LCM_T", STACK_T, TP_T + OCA_T + LCM_T),
        ("LCM centred vertically", LCM_Y, (COVER_H - LCM_H) / 2),
        ("AA centred on cover V.A", DISPLAY_AA_CX, COVER_W / 2),
    ]
    out = []
    for name, a, b in checks:
        if abs(a - b) > max(tol, 0.01):
            out.append(f"{name}: {a:.3f} != {b:.3f}")
    return out


# ---------------------------------------------------------------------------
# Printed board bosses (HOLE_MODE "selftap", owner feedback): board_mounts.py.
# The board stays STANDOFF_H above the back plate's outer face, as with the
# earlier brass standoffs and board tray.
# ---------------------------------------------------------------------------
SELF_TAP_HOLE = 2.2  # brief (owner): M2.5 self-tap pilot in the printed boss; set it from the test row
SELF_TAP_TEST_HOLES = (2.0, 2.1, 2.2, 2.3)  # brief (owner): pilot sizes on the self-tap test print
BOSS_PRINT_D = 6.0  # brief (owner): boss outer diameter, "about 6"; must fit each board's hole keep-out
BOSS_ROOT_R = 0.8  # brief (owner): root fillet R0.5..1 against cracking at the plate
SELF_TAP_ENGAGE_MIN = 2 * SCREW_D  # ASSUMED rule of thumb: thread engagement >= 2 d in PETG
SELF_TAP_LENGTHS = (6, 8, 10, 12, 14, 16, 20, 25, 30)  # ASSUMED common lengths of M2.5 self-tapping
                                                       # screws for plastics (pan head); CHECK the supplier
INSERT_REPAIR_HOLE_D = 3.6  # brief: M2.5 heat-set insert hole (fdm INSERT_HOLE_D): the repair if a pilot strips
INSERT_REPAIR_WALL_MIN = 1.0  # ASSUMED: least boss wall around a repair insert
BOARD_SCREW_ST_L = 8  # M2.5 self-tap + washer through the board into the boss (no board cover); checked
BOARD_RIB_T = 1.6  # brief (owner): rib thickness 1.6 (0.6..0.8 x WALL), FDM and moulding
BOARD_RIB_H = 8.0  # brief (owner): rib height 6..8; the deflection needs 8 (6: 2.0, 7: 1.82, 8: 1.65 mm
                  # with the FFC notches, limit 1.75). Leaves 2 mm under the board over a rib (asserted
                  # against the known bottom-side connectors)
BOARD_RIB_OUTER = True  # one more full-height rib between the LCM slot collar and the frame screws
                        # (board_mounts.rib_layout); without it the plate deflects 2.0 mm at 7 mm ribs
BOARD_BOTTOM_PARTS_H = 2.0  # ASSUMED: small parts on a board's bottom side (TaishanPi inductors, chips:
                            # envelopes up to 2.0); ribs under a board stay LCM_BOSS_CLEARANCE below them
BOARD_RIB_NOTCH_MIN = 2.0  # ASSUMED: a rib notched lower than this under an FFC is cut instead
PRINT_E_FDM_FACTOR = 0.85  # ASSUMED: estimate for the back plate printed flat at 100 % infill (bending
                           # stress lies in the layer plane, where solid FDM keeps most of the
                           # stiffness; PRINT_E is already ~15 % under moulded PETG). Reported.
PRINT_E_FDM_MIN = 0.6  # owner's conservative bound (0.6..0.7): the hard deflection check uses it
BOARD_RIB_GAP = 1.0  # ASSUMED: gap where a rib is cut for an FFC band or a vent (each side)
PLATE_GRID = 2.5  # deflection model grid (mm), the same grid as the earlier tray model

# ---------------------------------------------------------------------------
# Case feet (owner decision): 4 feet on the back so the case can lie flat on
# its back with the board and its cables plugged in. case_feet.py.
# ---------------------------------------------------------------------------
FEET_ENABLED = True  # owner decision: removable screw-on feet (seats on the case, feet separate)
FEET_STYLE = "printed"  # "printed" (foot end printed) or "bumper" (shallow seat for a silicone pad)
FOOT_MARGIN = 3.0  # brief (owner): the table stays this far below the lowest board / plug / bend space
BUMPER_D = 10.0  # ASSUMED: round self-adhesive silicone bumper pad, diameter
BUMPER_H = 3.0  # ASSUMED: bumper pad height (uncompressed)
BUMPER_SEAT_DEPTH = 1.0  # ASSUMED: depth of the shallow seat the pad sits in
FOOT_SEAT_GAP = 0.25  # ASSUMED: radial gap pad <-> seat
FOOT_D = BUMPER_D + 2 * (FOOT_SEAT_GAP + WALL)  # derived: seat + one WALL; printed feet use the same post
FOOT_GAP = 0.5  # ASSUMED: clearance of a foot to other back plate features (printed fit gap)
# Removable feet (owner decision): the case only carries a seat per foot (an
# M2.5 heat-set insert: in a BOSS_H boss on the back plate, or straight in
# the board tray, which is BOSS_H thick too). Each foot is a separate printed
# post, fixed by one M2.5 screw from its free end, head sunk in a counterbore.
FOOT_SEAT_H = BOSS_H  # derived: back plate seat boss height = the tray thickness (one foot length)
FOOT_FLOOR = WALL + 0.6  # derived: clamped floor under the screw head, thin enough that the frame's
                         # M2.5 x 6 reaches 2.5 mm into the seat insert (one machine screw length)
FOOT_CB_D = SCREW_HEAD_KEEP_D + 2 * 0.25  # ASSUMED 0.25 per side: counterbore for the head + washer
FOOT_SCREW_L = FRAME_SCREW_L  # owner: one machine screw length; M2.5 through the floor into the seat insert
                              # (checked in case_feet.py)

# ---------------------------------------------------------------------------
# Board cover (owner decisions, option B, DECISIONS 90): a printed lid over
# the board bay on 3 pillars printed with the back plate, short self-tapping
# screws; the board is screwed to its bosses on its own (BOARD_SCREW_ST_L),
# the lid's posts stand on those screws' heads. One lid per hole set. Left side (stand, DSI FFC) and the port
# sides stay open; per-board side panels are the io_panel hook in boards.py
# (not made yet). board_cover.py.
# ---------------------------------------------------------------------------
BOARD_COVER_ENABLED = True  # owner decision
LID_GAP_MIN = 1.0  # ASSUMED: lid underside at least this far above the bay envelope (board top + BOARD_TOP_H)
LID_T = 2 * WALL  # derived: lid thickness (stiff enough between 4 posts with vent slots in it)
LID_MARGIN = 1.0  # ASSUMED: lid reach past the bay edges (not on the stand side)
LID_POST_D = BOSS_PRINT_D  # derived: post on the lid, on the board screw's head, same keep-out as the boss
LID_SCREW_L = BOARD_SCREW_ST_L  # owner: one self-tapping length; lid -> pillar, checked in board_cover.py
LID_UNDER_HEAD = WALL  # derived: lid left under the screw head in the counterbore (>= 2 d in the pillar)
LID_POCKET_GAP = 0.3  # ASSUMED: radial gap of the pillar top in its pocket under the lid
LID_PILLAR_D = 8.0  # ASSUMED: pillar diameter (pilot + >= WALL; stiffer than a 6 mm boss at ~30 mm long)
LID_PILLAR_ROOT_R = 1.0  # brief (owner): R1 root fillet
LID_PILLAR_GUSSETS = 4  # brief (owner): triangular gussets at the root
LID_PILLAR_GUSSET_L = 4.0  # ASSUMED: gusset reach from the pillar surface
LID_PILLAR_GUSSET_H = 8.0  # ASSUMED: gusset height up the pillar
LID_PILLAR_GUSSET_T = BOARD_RIB_T  # derived: same thickness as the board ribs
LID_PILLAR_GAP = 0.5  # ASSUMED: pillar footprint to other features
LID_PILOT_DEPTH = 8.0  # ASSUMED: blind self-tap pilot from the pillar top (screw reaches 5.1)
