# sbc-display-stand

An open-source, parametric case and stand for a 10.1" MIPI-DSI touch
display.

Supported boards (one fitted at a time, on the back):

- TaishanPi 3M (RK3576)
- TaishanPi 1M (RK3566), on its own standoff positions in the same bay
- Raspberry Pi (Pi 5 footprint; DSI / CSI positions still TODO)
- Display driver board (USB-C / mini HDMI in, MIPI-DSI out; not designed yet,
  only its constraints)

Optional modules (off by default):

- Top clip: camera, sensor pod, both, or blank
- Sensor pod (also stands alone)
- PoE splitter mount

The display is a 10.1" MIPI-DSI touch module (CC10128007-31C, 800×1280,
ILI9881C). The model is written in Python with
[build123d](https://github.com/gumyr/build123d). Every dimension lives in
`src/params.py`, and design decisions are recorded in
[DECISIONS.md](DECISIONS.md).

Outputs:

- **STEP** for CNC or injection-mould prototyping
- **STL** for FDM printing, with no support material

Print material: **PETG**. The back is open; a back cover is optional
(later).

## Display

10.1" touch module **JD-10054-V1-6pin**: the cover glass and touch sensor are
fully laminated onto the CC10128007-31C LCM (800×1280, ILI9881C). Every
dimension comes from the vendor drawing `JD-101054-V6翻盖.dwg` (read with
LibreDWG) and the LCM spec. The module has **no screw holes**. Back adhesive
on the cover glass's rear border holds it on the frame ledge.

## Parts

| Part | What it does | Output |
|---|---|---|
| frame | Holds the glass in a recess (WALL lip around it). Open back, M2.5 insert bosses in the 5 mm gap behind the LCM | `frame.step` (unsplit); `frame_left.stl`, `frame_right.stl` |
| back plate | Screws to the frame from behind; SBCs mount on M2.5 brass standoffs on the outside | `back_plate.step` (unsplit); `back_plate_left.stl`, `back_plate_right.stl` |
| board tray | Carries the board standoffs (M2.5 inserts); lies on the back plate's outer face and is screwed through it to 4 frame bosses, so a press on the board goes into the frame | `board_tray.step`, `board_tray.stl` (plate side down) |
| assembly | Frame + back plate + board tray + nominal glass stack, for checking | `display_case_assembly.step` |
| stand | Separate part on the back plate's VESA 75 pattern: bracket, leg, base, brace (side profile extruded) | `stand.step` (world position), `stand.stl` (on its side) |
| full assembly | Case + glass + stand, standing on the table at `TILT_DEG` | `full_assembly.step` |
| back_plate_test | Small plate to test the board hole pattern | `.step` + `.stl` |
| corner_test_c015 / c025 / c035 | 30 × 30 frame corner (glass recess + one insert boss), with FIT_CLEARANCE = GLASS_CLEARANCE = 0.15 / 0.25 / 0.35 | `.step` + `.stl` |
| strip_test_c015 / c025 / c035 | Thin strip across the glass short edge: recess layer (1.1) on a 1 mm base, GLASS_CLEARANCE 0.15 / 0.25 / 0.35. Measures the real per-side gap. | `.step` + `.stl` |

STEP files are always unsplit, for CNC or moulding. STL files are split to
fit the bed. The frame and back plate split at different X positions
(staggered), so each back plate half screws across the frame's joint and the
reverse. No glue and no extra joining parts. `case_layout()` asserts that no
split line crosses a board hole, a boss or a vent.

The frame's insert bosses sit outside the LCM's worst-case back projection.
`check_frame_bosses()` asserts they clear both the LCM and the sensor glass
by at least `LCM_BOSS_CLEARANCE` (1.0 mm), assuming no adhesive, the thickest
stack, and the glass anywhere in its pocket.

Short edges: each short edge tries one mid boss outside the LCM projection.
The left edge gets one. On the right (LCM FPC side) the LCM sits 3.415 mm
from the glass edge, so no boss fits there, and the back plate gets a
`RIB_W` × `RIB_H` rib along that edge instead. `export.py` prints the
longest unsupported span on every back plate edge.

Long edges get extra frame bosses until neighbouring screws are at most
`LONG_EDGE_MAX_SPAN` (80 mm) apart. Bosses stay clear of the FPC slots and
their collars.

### FPC slots

The back plate has two through-slots. Each is the FFC width plus
`FPC_SLOT_MARGIN` (1 mm) on each side, and 2 R + 2 margins long.

- **LCM slot**: 11.6 × 8.0 mm, at the edge of the `LCM_FPC_ZONE` facing the
  boards. Only the 9.6 mm, 31-pin FFC crosses it. The panel's own FPC tail
  is 11.48 mm long, too short to leave the case, so the joint
  (connector / adapter) sits inside on the LCM back, in the "LCM 座子" zone
  the DWG reserves for it. Plug the FFC in before closing the back plate.
- **Touch slot**: 40.18 × 8.0 mm, behind the LCM's bottom edge. The touch
  FPC itself is the preferred route to a **6P 0.5 mm adapter** on the back
  plate, followed by a **6P FFC extension** to the board, so the board
  layout doesn't have to move for it. `touch_run()` asserts the length
  budget. The tail is `TOUCH_FPC_TAIL` 66.27 mm, made up of 3.9 offset +
  14.0 drop + 48.4 flat run, which puts the adapter at (202.8, 55.4). The
  run must also be clear of standoffs, screw heads, ribs, the LCM collar
  and the stand.

 Plan corners and both mouth edges are rounded with
`FPC_MIN_BEND_R`. A collar thickens the plate to 2 R around each slot so the
rounds fit. The bed-side mouth is an R round down to 45°, then a 45° line,
so there's no overhang. `check_fpc_slots()` asserts that no rib overlaps
the FPC zone or a slot, that no screw head or frame boss sits in a slot's
way, and that every slot stays on the plate.

The board group is placed by rule, not by hand. In X it sits as far
towards the LCM slot as the split stagger allows: the back plate split is
2 boss diameters left of the frame split, and the boards start one WALL
past it. In Y the DSI FFC runs straight out of the LCM slot.

`board_connector_report()` checks every board's display connectors:

- no standoff may sit under a bottom-side connector;
- the FFC path (slot → `FFC_STANDOFF_CLEARANCE` past the board edge →
  connector) must stay at least `FFC_STANDOFF_CLEARANCE` (2 mm) from every
  standoff;
- the path must also be clear of frame screw heads, ribs and the other
  collar.

`export.py` writes all files first, then exits 1 if this check fails.

### Frame split joint

The frame halves meet in a **45° stepped lap** (±2 mm) with **2 dowel pins**
(ISO 2338 2 × 4, ASSUMED), one in each long wall. The bottom wall is too
thin for a pin with WALL around it. It gets a pad in the gap layer behind
the LCM, outside the LCM's projection, like the frame bosses. The 45° ramp
prints without supports.

### Top module clip (optional)

A separate PETG part clips onto the case's top edge, outside the glass:
the cover glass covers the whole front and its border is opaque, so a
camera can't sit behind it. There are four variants, exported as
`top_clip_camera_only`, `_sensors_only`, `_both` and `_blank`.
`TOP_CLIP_ENABLED` (off by default) only puts one into the full assembly.

- A cantilever snap arm catches under a rail along the back plate's top
  edge. Its strain is computed and asserted: 2.5 % < 4 %.
- The arm segments skip the frame screw heads and the camera FFC.
- The camera FFC (`CAM_FPC_LEN` 80 mm) from TaishanPi FPC5 sets where the
  camera may sit: X 145.3–159.8 (asserted).
- Raspberry Pi CSI: TODO. **Driver board mode has no CSI: use
  `sensors_only` or `blank`.**
- The module outlines (`CAM_MODULE`, `POD_OUTLINE`) are ASSUMED.

### Sensor pod (optional)

A modular sensor box (`sensor_pod` + `sensor_pod_lid`): ESP32-C3 (or C6)
running ESPHome, two Qwiic slots (ambient light, temperature / humidity) and
a UART mmWave slot. Data goes over WiFi / BLE to Home Assistant, not USB. A
3-wire lead (5V, GND, WAKE) wakes the dev board through a 40-pin GPIO
(`WAKE_GPIO`: TODO), or turns on the driver board's backlight through
BL_EN. The pod fits the top clip or `sensor_pod_standalone` (desk or wall).
See [docs/sensor-module.md](docs/sensor-module.md).

There is no speaker on purpose: every board does audio differently.

### PoE splitter mount (optional)

`poe_mount`: a printed cradle left of the stand for a small 802.3af PoE →
USB-C splitter (outline ASSUMED), RJ45 facing down, held by 2 cable ties and
screwed on from inside (4 × M2.5 × 8 into inserts). `POE_MOUNT_ENABLED` (off
by default) only adds the 4 holes to the back plate and the masses to the
tip check; the part is always exported and checked. See DECISIONS.md 56–62.

### Wall mounting

Two keyholes in the back plate (`KEYHOLE_*`, ASSUMED sizes, 150 mm apart).
The screw head passes into the gap behind the LCM, and an assert checks it
clears the LCM.

### Case feet

Four feet on the back (`src/case_feet.py`, `FEET_ENABLED`) let the case lie
flat on its back with the board and cables plugged in (stand removed). The
foot end is `FOOT_MARGIN` 3 mm past the lowest thing behind the case, which
is the bay envelope (board top + `BOARD_TOP_H`): 31.6 mm from the back
plate. `FEET_STYLE` "printed" (default) or "bumper" (a shallow seat for a
silicone pad, ASSUMED Ø10 × 3). One foot per quarter, placed by rule clear
of everything on the back; the right two grow from the board tray, the left
two from the back plate. Asserted: lying flat, no board, plug or plug bend
space is within 3 mm of the table, and the centres are inside the feet;
standing on the stand, no foot is the lowest point.

### Stand

The stand is a separate printed part, screwed to the back plate's 75 × 75
pattern with M2.5 screws from inside into heat-set inserts. The VESA
standard uses M4; this project keeps one screw size, so a standard VESA arm
won't fit as is. Its side profile is a closed four-bar frame, `STAND_T`
thick:

- the bracket on the back plate;
- the leg;
- the base on the table;
- the front brace.

The profile is extruded along X and printed on its side, so every wall is
vertical. The M4 holes are teardrops, with an M4 nut on the stand side. The
base bar is lengthened along X to span the centre of mass, up to 220 mm
(the print height). Only the stand touches the table: every case feature is
≥ `TABLE_CLEARANCE` (2 mm) above it, and an assert checks this. The rear foot is placed so the
payload's centre of mass sits midway between the front table contact and
the foot. The tip-over check builds the whole assembly at `TILT_DEG`, finds
the table contacts and asserts that the centre of mass is inside their
convex hull, both with and without the stand's own mass.

Masses (`params.py`, all ASSUMED):

- display: drawing volumes × 2.5 g/cm³ glass for the whole stack, × 1.3.
  The spec and the DWG give no weight.
- board: 62 g (Raspberry Pi 5, third-party figure) × 1.3.
- printed parts: solid PETG, 1.27 g/cm³.

Material constants for the thermal and deflection checks are ASSUMED:
PETG CTE 68e-6/K, E 1700 MPa (printed), glass CTE 9e-6/K, range −10 to
50 °C.

## Layout

| Path | Contents |
|---|---|
| `src/params.py` | Every dimension, in one place. Unknown values are `None` with `# TODO`. |
| `src/boards.py` | `Board` definitions, `ENABLED_BOARDS`, and the hole-clash check |
| `src/stand.py` | The model and the printability checks |
| `export.py` | Writes STEP and STL to `out/` and validates them |

## Usage

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python export.py            # build what's buildable and list what's blocked
.venv/bin/python export.py --strict   # exit with an error if anything is blocked
```

Each exported part is checked as follows:

- the solid is valid
- the STEP file re-imports with the same volume
- the STL has triangles and the right file size
- the part fits a 220 × 220 mm bed
- no face overhangs more than 45°

## Dimensions policy

No dimension is guessed. Each value in `params.py` comes from one of these:

- the project brief
- a cited standard or drawing (Raspberry Pi mechanical drawing, ISO 273
  clearance holes, VESA MIS-D)
- or it's left as `None` with a `TODO`

Any code that needs a `None` value calls `params.require()`, which stops
with an error that names the missing parameters.

## Board mounting

The boards sit on purchased **M2.5 brass hex standoffs**, `STANDOFF_HEX_AF`
5.0 mm, on the **board tray** (`src/board_tray.py`, `TRAY_ENABLED`):

- The tray is a flat PETG plate, `TRAY_T` = `BOSS_H` = 5 mm, lying on the
  back plate's outer face over the bay. Its four corners are the frame
  screws next to the bay, (180.2, 2.8), (235.7, 2.8), (182.3, 156.4),
  (235.7, 156.4); M2.5 × `TRAY_SCREW_L` 10 go through tray + back plate into
  the frame inserts (2.1 mm in the 4 mm insert, asserted 2–4). The board
  load goes into the frame bosses, not into the split back plate.
- Every standoff position in `L["board_holes"]` (any board, any hole
  pattern) gets a heat-set insert in the tray. **Male-female** standoffs,
  `TRAY_STANDOFF_H` = 10 − 5 = 5 mm, screw into them, so the board bottom
  stays at `STANDOFF_H` 10 mm above the back plate: FFC lengths, plug
  envelopes and the stand checks are unchanged. The stud (`TRAY_STUD_L` 6,
  ASSUMED) ends in the back plate's 2.9 mm board hole, 1.4 mm short of the
  plate's inner face. **No board screw head or tip is in the cavity behind
  the LCM any more.**
- Openings (through, `TRAY_GAP` 0.5 ASSUMED around): both FPC slot collars,
  the vents (same slots as the plate), the right keyhole's head travel.
  The FFCs run over the tray (their flat run is ≥ collar top + R = 6.6 mm
  above the plate, 1.6 mm above the tray, asserted ≥ 1.0). The touch FPC
  and its 6P adapter lie on the tray top.
- The outline stops at the bay's left edge (the stand is one WALL further
  left), `TRAY_GAP` before the right edge rib, and `CLIP_GAP` below the top
  clip's snap arm; the top screw pads sit in the arm gaps, below the rail.
- Deflection (asserted): `BOARD_PRESS_N` 20 N on the 4 standoffs of one
  board (every board set is tried, the worst governs), grillage model of
  the tray with its openings, pinned at the 4 screws, back plate ignored:
  **1.39 mm ≤ 1.75 mm** allowed (0.44 mm if clamped under the washers). No
  ribs needed. For comparison the back plate alone gave 8.34 mm.

`check_standoffs()` asserts:

- the standoff's across-corners width (5.774) fits the PCB keep-out around
  the mounting hole. TaishanPi 3M: Ø6.096, from the footprint's REGION.
- `STANDOFF_H` is at least the FFC-bend minimum and is a common length.
  The FFC leaves the slot at the collar top (3.6 above the outer face),
  bends with R 3.0, and enters a bottom-side connector, so the minimum is
  3.6 + 3.0 + connector height. TaishanPi FPC3 (H 2.0) needs 8.6, so 10 mm.

### Board bay: the case body does not change with the board

The back plate has one fixed **board bay**, 57 × 85 mm with the 58 × 49 hole
pattern, in **portrait**, one WALL to the right of the centred stand / VESA
75 (`BOARD_SIDE = "right"`).

- The board's USB / Ethernet short edge faces **down**.
- Its long-edge ports face the **outer edge**.
- Vent slots sit inside the standoff rectangle (`VENT_SLOT_W` 3 mm,
  ASSUMED). Slots that would cross a slot collar are left out.
- The stand must stay clear of the board (incl. `BOARD_TOP_H` 17 mm,
  ASSUMED), the cables going down and the outer-edge plug space. This is
  asserted standing on the stand.
- The board's centre of mass must sit ≥ `LATERAL_MARGIN` (15 mm) inside
  the stand base's side ends. Currently 34–35 mm.

- Board-specific parts are made in `boards.py` per board, through the
  `adapter_plate` and `io_panel` hooks and `boards.board_parts()`. A board
  that doesn't fit the bay gets an adapter plate there; the body stays the
  same. The hooks are reserved, not filled in yet.
- Enable boards in `boards.ENABLED_BOARDS`. Their FFC paths are checked
  against the bay; they don't move it.

Screws: **M2.5** everywhere (`params.SCREW`), with one exception: the VESA
75 pattern and the stand use **M4**. Screw lengths are parameters and are
checked:

- frame: M2.5 × 6, tip stays inside the 4 mm insert, out of the cavity;
- board: M2.5 × 6 from inside, 3.6 mm into the 10 mm standoff;
- VESA: M4 × 12 through plate + stand + nut, 1.4 mm past the nut.

| Board | Outline | Holes | Screw | Source |
|---|---|---|---|---|
| Raspberry Pi 3B+/4B/5 | 85 × 56 | 58 × 49, 3.5 from edge, Ø2.75 | M2.5 | official mechanical drawing |
| TaishanPi 3M (RK3576) | 85 × 57, R3 | 58 × 49, 3.5 from left/bottom edge | M2.5 (PCB drill 3.2 mm) | LCEDA Pro PCB v1.4 |
| ESP32-P4 | TODO | TODO | | |
| driver_board | 85 × 56 | 58 × 49 | M2.5 | **ASSUMED**: not designed yet; constraint proposal |

The same case takes a development board **or** a portable display driver
board, which turns it into a portable monitor:

- USB-C carries video (DP Alt Mode), touch (USB HID, no driver) and power;
  mini HDMI is a second video input;
- a Lontium-type bridge converts the video to MIPI DSI;
- a BL_EN input enables the backlight.

`driver_board` in `boards.py` is a proposal: not designed yet, all positions
ASSUMED. Its DSI and touch connectors sit exactly where the TaishanPi's FPC2
and FPC3 are, so the same FFCs fit; that is a constraint. Its USB-C and
mini HDMI face the case's outer edge. It runs every check the dev boards
run, plus `plug_report()`: each plug with 10 mm of straight cable must
clear the stand, the VESA seat and the ribs, standing and lying flat.
`tools/driver_constraints.py` sweeps every receptacle position and writes
the design rules to
[docs/driver-board-constraints.md](docs/driver-board-constraints.md).

## 待验证 / To verify

### Assumed values: check on real parts

- `FPC_MIN_BEND_R = 3.0` mm is ASSUMED. It's not on the DWG or in the spec:
  it's a conservative static bend, about 10× the FFC thickness (0.2–0.3 mm
  per the datasheets).
- `FFC_STANDOFF_CLEARANCE = 1.0` mm. The FFC into TaishanPi FPC2 passes
  **1.23 mm** from the board's own standoff. That's fixed by the TaishanPi
  layout (connector 3.35 mm from the hole centre). **Confirm at assembly.**
- The LCM slot only passes the 9.6 mm FFC. The connector / adapter that
  joins it to the panel's 11.48 mm FPC tail must fit inside the 5 mm gap, in
  the "LCM 座子" zone.
- The touch FPC goes to a 6P 0.5 mm adapter (`TOUCH_ADAPTER_SIZE` TODO, only
  a keep-out for now), then a 6P FFC extension to the board.
- `GLASS_CLEARANCE`: print `strip_test_c015/c025/c035` and test-fit the
  glass.
- `FIT_CLEARANCE`: still None. The pocket is the drawing's max-material
  size; test with `corner_test_*`.
- `ADHESIVE_T`: unknown. The glass stands proud by the adhesive thickness.
- Dowels (ISO 2338 2 × 4, hole 2.1), keyholes, vent width: ASSUMED.
- Masses: ASSUMED. Weigh the display and the board.
- `STANDOFF_HEX_AF = 5.0`: check the standoffs you buy. Across corners
  must stay ≤ 6.096 for the TaishanPi 3M.
- Raspberry Pi: DSI / touch connector positions and the mounting-hole
  keep-out are unknown (TODO in `boards.py`). These are WARNINGs and never
  fail the export. The panel is 31-pin, so a Pi needs an adapter board.

### Added in phases 2–5 (ASSUMED / TODO, check on real parts)

- **Board bay**: `BOARD_TOP_H` 17 mm (tallest part on the board top) is
  ASSUMED. Check it against the board and the plugs.
- **Driver board** (not built yet): J_USBC / J_HDMI / TP_BL_EN positions and
  the plug overmolds (`PLUGS`) are ASSUMED. Lying flat, the plugs reach about
  5 mm below the board top; the case feet (see "Case feet" below) keep them
  15 mm off the table (asserted). See docs/driver-board-constraints.md.
- **Top clip**: snap strain 2.5 % (≤ 4 % allowed) is computed from PETG
  data; print one clip and check the snap by hand. `CAM_MODULE` and
  `CAM_FPC_LEN` 80 mm are ASSUMED; the allowed camera X range is
  145.3–159.8.
- **Raspberry Pi CSI**: position TODO, camera reach not checked (warning).
- **Sensor pod**: module sizes and holes, the light-sensor position and
  the mmWave range through 2.4 mm PETG are ASSUMED (docs/sensor-module.md).
- **`WAKE_GPIO`**: decided, physical pin 15 (see below and docs/wake-gpio.md).
- **`WAKE_LEAD_LEN`** 250 mm and the 10 mm pod → plate drop are ASSUMED.
- **BOM** (docs/BOM.md): the 31P / 6P adapters are not chosen yet, and the
  board-side M2.5 screw length assumes a 1.6 mm board.

### TaishanPi 1M and Raspberry Pi 5 (this round)

- **TaishanPi 1M** (docs/taishanpi-1m.md): the DSI pinout matches the
  panel pin for pin.
- **Panel VDDIO**: the spec allows 1.7–3.6 V (one part number). Both the
  3M and the 1M supply VDDIO at 3.3 V and drive RESET at 3.3 V, so one
  panel works for both. TODO: confirm the I/O-domain mapping in the SoC
  datasheets.
- **1M backlight**: the current (SY7201ABC, R95 ‖ R96) is still to be
  checked against 140 mA.
- **1M camera FFC**: it must be ≥ 92.7 mm. 100 mm is **ASSUMED**; no camera
  or FFC spec has been chosen.
- **1M wake lead**: needs a 39P FPC5 breakout (TODO), and the owner picks
  GPIO0_A5 or GPIO0_C5.
- **Raspberry Pi**: outline, holes (Ø2.7) and the header X (32.5) come from
  the Pi 5 drawing RP-008347-DS-1. The header Y, the MIPI connectors and the
  hole keep-out are not dimensioned there, so they stay TODO.
- **`WAKE_GPIO`**: physical pin 15 (3M GPIO0_C7, PMUIO1, 3.3 V; Pi GPIO22). TODO: check that the 3M device tree doesn't mux it to I2C3 / SPI0 / SAI0.

### PoE splitter mount (ASSUMED / TODO, check on real parts)

- **Splitter outline** `POE_SPLITTER` 30 × 86 × 25 (upper envelope of
  listings, not measured), mass 80 g, RJ45 jack and USB-C exit centred on
  the end faces: ASSUMED. Measure the splitter you buy.
- **RJ45 plug** 14 × 12 × 25 rigid: ASSUMED. The plug space ends **3.18 mm**
  above the table (min 2): thin margin, check with your cable.
- **USB-C exit** 10 mm (pigtail strain relief or right-angle plug head):
  ASSUMED. A straight USB-C plug does not fit (RJ45 space would be 8 mm
  below the table).
- **USB-C cable** Ø4, 500 mm: ASSUMED. Route to the driver board J_USBC is
  327 mm; most integral pigtails are shorter (then an extension).
- **Cable ties** 3.6 × 1.2, tunnel clearance 0.2, end lips 3 mm,
  fit 0.5 mm: ASSUMED.
- **Power input position**: TaishanPi 3M and Raspberry Pi are TODO in
  `boards.py`, so their route is not checked (warning).
- With the splitter on the back the case can't hang flat on the keyholes.

### Board tray (ASSUMED / open, check on real parts)

- `TRAY_STUD_L` 6 mm (M-F standoff stud, "5 + 6") is ASSUMED. Asserted:
  ≥ the 4 mm insert and ≤ tray + plate (7.4), so a longer stud would poke
  into the cavity. Check the standoffs you buy.
- The board-side screw (M2.5 × 6, 3.9 mm into the 5 mm M-F standoff)
  assumes the standoff's female thread is the full body length.
- `TRAY_GAP` 0.5 mm per side (tray to collars, rib, rail, keyhole) is
  ASSUMED; check on the print.
- The 4 tray screws (M2.5 × 10) engage only **2.1 mm** of the 4 mm frame
  insert (asserted ≥ 2). M2.5 × 12 would give 4.1, 0.1 mm past the insert.
- The deflection model (grillage, pinned supports, back plate ignored,
  E = `PRINT_E` ASSUMED) checked against the plate formula errs about 20 %
  high. Press-test a mounted board.
- Under the board there is now 5 mm (tray top to board bottom), not 10:
  known bottom-side connectors are ≤ 2 mm (3 mm left, asserted ≥ 1), other
  bottom-side parts of a board are not modelled. The touch adapter
  (`TOUCH_ADAPTER_SIZE` TODO) lies on the tray under the board and must be
  ≤ 4 mm tall incl. its connector.
- The touch FPC now lies on the tray top: it climbs 1.4 mm from the collar
  top (3.6) to the tray (5.0). Run 47.0 mm (≥ 40.9 asserted); the adapter
  moves to y 54.0. Check that the FPC lies flat at assembly.
- Wall mounting: the wall screw shank now passes the tray (5) + plate (2.4)
  at the right keyhole (the tray has an opening for the head travel).

### Case feet (ASSUMED / open)

- The feet reach **31.6 mm** past the back plate: the bay envelope
  (`BOARD_TOP_H` 17, ASSUMED) + 3. If your board is lower, a smaller
  `BOARD_TOP_H` gives shorter feet; the plugs alone would need 19.7.
- `FEET_STYLE = "bumper"`: pad Ø`BUMPER_D` 10 × `BUMPER_H` 3, seat
  `BUMPER_SEAT_DEPTH` 1, `FOOT_SEAT_GAP` 0.25 are ASSUMED; pad compression
  is not counted (it uses up part of the 3 mm margin).
- Flat posture asserted: no plug, plug bend space, board or board envelope
  closer than 3 mm to the table; the display and board centres inside the
  feet. Not checked: cables bending down to the table after their 10 mm
  straight bend space.
- Wall mounting: the feet now hold the case 31.6 mm off the wall, so the
  wall screws must stand out that far for the keyholes.
- The bottom-left foot ends only about 0.1 mm above the case's lowest point
  when standing (asserted not lower).

### From the design review

Fixed and checked by `export.py`:

- **Washers** (ISO 7089) under every head: less creep on PETG. Head
  heights, keep-outs and screw lengths include them; the VESA screw is now
  M4 × 16.
- **Thermal**: the long-edge glass gap is derived from the PETG / glass
  expansion at `T_MIN` (0.285 mm per side; short edges 0.25, checked).
  At `T_MAX` the adhesive shears about 0.19 mm per side, so use a
  compliant (VHB-type) tape. CTEs and the temperature range are ASSUMED.
- **FPC bend reliefs** in the frame: below the sensor edge for the touch
  FPC, and past the LCM's right edge for the LCM FPC, each
  `FPC_MIN_BEND_R` deep. They remove the glass ledge over 40 mm and 56 mm.
  The ledge left elsewhere is 2.74 (bottom) / 3.03 (right) / 6.5 mm; the
  tape has to fit.
- **Elephant foot**: 0.4 mm 45° chamfer on the bed-side edge of round holes
  (`EF_CHAMFER`, ASSUMED).
- **Overhang check** samples curved faces on a 5 × 5 grid instead of one
  point.
- **Touch FPC component area** (`COMPONENT_T_MAX` 3.5 mm) is checked
  against the board above it.

**Open, on the to-verify list (not changed in this round, export only warns):**

- **Pressing on the board** (was: bends the back plate 8.3 mm into the
  LCM, 1.75 allowed): **fixed by the board tray**, now asserted. The tray
  deflects 1.39 mm under 20 N (grillage model, pinned at the 4 frame
  screws; 0.44 mm clamped). The open item "pressing pushes the inside
  board-screw heads towards the LCM" no longer applies: the standoffs screw
  into inserts in the tray, there are no board screw heads inside the case,
  and the stud tip stays 1.4 mm inside the back plate. When the tray bends
  it pushes the back plate, whose inner face is 5.0 mm from the LCM worst
  case (4.0 mm usable); the assert still uses the old 1.75 mm.
  **Check:** press 20 N on a mounted board and measure.
- **Thermal**: the long-edge glass gap was already derived from the
  expansion in an earlier round (0.285 mm per side). Verify on a real part,
  especially at low temperature.
- **Warping** of the right back plate half (collars and rib on one side).

Not checked, follow these when building:

- **Printing**: the right back plate half (collars + rib on one side) and
  the open C-shaped frame halves may warp. Print PETG with a brim and a
  warm enclosure if you have one. Pressing an insert too deep can bulge the
  glass ledge: the insert hole tips are 1.9 mm below it.
- **Standoffs**: female-female standoffs can turn when you unscrew a board.
  Use medium threadlocker on the inside screws, or male-female standoffs.
- **Heat**: the backlight warms the closed gap behind the LCM. Its only
  vents are in the board bay. PETG (Tg ≈ 80 °C) has more margin than PLA.
- **Joint stiffness**: across the frame split, bending is still mostly
  carried by the bonded glass. The lap and dowels align the halves but add
  little stiffness.

### Optional

- **Back cover**: the back stays open (like ThePiHut / Waveshare stands).
  A cover over the board bay is optional and not modelled yet.

## Previews and BOM

- `tools/previews.py` writes `out/preview_case_plan.svg` (all boards),
  `out/preview_mode_devboard.svg`, `out/preview_mode_driver.svg`,
  `out/preview_side.svg` (section through the stand) and
  `out/preview_clip_<variant>.svg`.
- `tools/bom.py` writes [docs/BOM.md](docs/BOM.md), with counts taken from
  the model.

## Print orientation

Every STL is written in its print orientation. None needs supports, and
`export.py` rejects any face that overhangs more than 45°.

- **back_plate_test:** flat, bosses up.
- **frame_left / frame_right:** back face down, glass recess up. The insert
  holes end in a 45° drill point instead of a flat ceiling.
- **back_plate_left / back_plate_right:** inner face down, slot collars and
  rib up.
- **stand:** on its side, profile flat, M4 holes as teardrops pointing up;
  the foot bar grows up to 220 mm tall.
- **board_tray:** plate-side face down; every opening goes through.

Assembly:

1. Press the M2.5 heat-set inserts (`INSERT_LENGTH` 4 mm) into the frame
   bosses (from the back), into the stand and into the board tray seats
   (from the tray's board side).
2. Screw the stand to the back plate from the inside; screw the M-F
   standoffs for your board into the tray.
3. Stick the glass into the frame recess, from the front.
4. From behind (the frame has an open back), plug the FFCs into the
   connector / adapter on the LCM back and the touch FPC, and route them
   through the slots.
5. Screw the back plate halves to the frame halves; put the board tray on
   the back plate and fix it with its 4 M2.5 × 10 screws (they replace 4 of
   the M2.5 × 6 frame screws). Lay the touch FPC on the tray.

Parts are joined with screws, not glue.

## License

CERN-OHL-P-2.0. See `LICENSE`.
