# sbc-display-stand

A parametric stand and back case for a 10.1" MIPI-DSI touch display
(CC10128007-31C, 800×1280, ILI9881C). Its back plate takes interchangeable
single-board computers. The model is written in Python with
[build123d](https://github.com/gumyr/build123d).

Outputs:

- **STEP** for CNC or injection-mould prototyping
- **STL** for FDM printing, with no support material where possible

> **Status:** the display case (frame + back plate) and the stand are
> modelled. `export.py` currently exits 1 on one known problem: the FFC
> into TaishanPi FPC2 passes 1.23 mm from a standoff, and 2.0 is required
> (see "To verify").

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
| assembly | Frame + back plate + nominal glass stack, for checking | `display_case_assembly.step` |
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
- **Touch slot**: 40.18 × 8.0 mm, behind the LCM's bottom edge.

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
vertical and the insert holes are teardrops. The rear foot is placed so the
payload's centre of mass sits midway between the front table contact and
the foot. The tip-over check builds the whole assembly at `TILT_DEG`, finds
the table contacts and asserts that the centre of mass is inside their
convex hull, both with and without the stand's own mass.

Masses (`params.py`, all ASSUMED):

- display: drawing volumes × 2.5 g/cm³ glass for the whole stack, × 1.3.
  The spec and the DWG give no weight.
- board: 62 g (Raspberry Pi 5, third-party figure) × 1.3.
- printed parts: solid PLA, 1.24 g/cm³.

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

The boards sit on purchased **M2.5 brass hex standoffs**, female-female,
`STANDOFF_HEX_AF` 5.0 mm, `STANDOFF_H` 10 mm. There are no printed board
bosses. The back plate has 2.9 mm clearance holes, and a screw goes in from
the inside, so its head sits in the gap behind the LCM, 3.25 mm clear of it
in the worst case. A heat-set insert would need a printed boss: the 4 mm
insert is longer than the 2.4 mm plate. `check_standoffs()` asserts:

- the standoff's across-corners width (5.774) fits the PCB keep-out around
  the mounting hole. TaishanPi 3M: Ø6.096, from the footprint's REGION.
- `STANDOFF_H` is at least the FFC-bend minimum and is a common length.
  The FFC leaves the slot at the collar top (3.6 above the outer face),
  bends with R 3.0, and enters a bottom-side connector, so the minimum is
  3.6 + 3.0 + connector height. TaishanPi FPC3 (H 2.0) needs 8.6, so 10 mm.

- Enable boards in `boards.ENABLED_BOARDS`.
- Position a board with `params.BOARD_PLACEMENT`. Boards you don't place
  follow `BOARD_ALIGN`. The default, `"lower_left"`, gives every board the
  same lower-left corner, so the Raspberry Pi and TaishanPi 3M share one set
  of 4 holes. `"center"` centres each board on its own.
- Holes from different boards that coincide and take the same screw size are
  reported as `SHARED` and cut once.
- Holes from different boards that sit closer than `MIN_HOLE_SPACING` (6 mm)
  are reported. Holes are never moved.
- `HOLE_MODE = "insert"` gives 3.6 mm holes for M2.5 heat-set inserts.
  `"through"` gives 2.9 mm M2.5 clearance holes (ISO 273 medium).
  The whole stand uses one screw size, `params.SCREW = "M2.5"`, for board
  mounts and for the frame-to-back-plate screws alike.

| Board | Outline | Holes | Screw | Source |
|---|---|---|---|---|
| Raspberry Pi 3B+/4B/5 | 85 × 56 | 58 × 49, 3.5 from edge, Ø2.75 | M2.5 | official mechanical drawing |
| TaishanPi 3M (RK3576) | 85 × 57, R3 | 58 × 49, 3.5 from left/bottom edge | M2.5 (PCB drill 3.2 mm) | LCEDA Pro PCB v1.4 |
| ESP32-P4 | TODO | TODO | | |

## 待验证 / To verify

Assumed or upper-bound values, to be checked on real parts:

- `FPC_MIN_BEND_R = 3.0` mm is **ASSUMED**. It's not on the DWG or in the
  spec: it's a conservative static bend for a typical 0.1–0.3 mm FPC
  (about 10× its thickness). Check it at assembly.
- The LCM slot now only passes the 9.6 mm FFC. The connector / adapter that
  joins it to the panel's 11.48 mm FPC tail must fit inside the 5 mm gap,
  in the "LCM 座子" zone.
- `GLASS_CLEARANCE`: print `strip_test_c015/c025/c035` and test-fit the glass.
- `FIT_CLEARANCE`: still None. The pocket is the drawing's max-material
  size; test with `corner_test_*`.
- `ADHESIVE_T`: unknown. The glass stands proud by the adhesive thickness.
- Raspberry Pi DSI / touch connector positions: unknown (TODO in `boards.py`).
  The panel is 31-pin, so a Pi needs an adapter board. Its path check is a
  WARNING and never fails the export.
- Raspberry Pi mounting-hole keep-out: unknown, so the standoff fit isn't
  checked (WARNING).
- Connector entry sides are no longer assumed. They come from the JS (钜硕)
  datasheets for C262545 and C262262: the FFC goes in on the
  fitting-nail side. The bottom-side mirror rule was checked against the PCB
  tracks.
- `STANDOFF_HEX_AF = 5.0`: check the standoffs you buy. Across corners
  must stay ≤ 6.096 for the TaishanPi 3M.
- **FAILS:** the FFC into TaishanPi FPC2 passes **1.23 mm** from the board's
  own standoff, and 2.0 is required. This is the last stretch, from the
  board edge into the connector. It's fixed by the TaishanPi layout
  (connector 3.35 mm from the hole centre), so moving the board can't fix
  it. Moving the boards did make the stretch from the slot to the board edge
  clear by ≥ 2 mm, and shortened the path from 82 to 46 mm.
- Masses are ASSUMED (see Stand). Weigh the display and the board.
- The case's lowest point is the touch-slot collar on the back plate, not
  the frame edge. The case stands on that collar (X 191.7–225.9) plus the
  stand's base.
- VESA pattern takes M2.5, not the standard M4 (one screw size rule).

## Print orientation

Every STL is written in its print orientation. None needs supports, and
`export.py` rejects any face that overhangs more than 45°.

- **back_plate_test:** flat, bosses up.
- **frame_left / frame_right:** back face down, glass recess up. The insert
  holes end in a 45° drill point instead of a flat ceiling.
- **back_plate_left / back_plate_right:** inner face down, slot collars and
  rib up.
- **stand:** on its side, profile flat, insert holes as teardrops pointing up.

Assembly:

1. Press the M2.5 heat-set inserts (`INSERT_LENGTH` 4 mm) into the frame
   bosses (from the back) and into the stand.
2. Screw the standoffs and the stand to the back plate from the inside.
3. Stick the glass into the frame recess, from the front.
4. From behind (the frame has an open back), plug the FFCs into the
   connector / adapter on the LCM back and the touch FPC, and route them
   through the slots.
5. Screw the back plate halves to the frame halves.

Parts are joined with screws, not glue.

## License

CERN-OHL-P-2.0. See `LICENSE`.
