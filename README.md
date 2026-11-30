# sbc-display-stand

A parametric stand and back case for a 10.1" MIPI-DSI touch display
(CC10128007-31C, 800×1280, ILI9881C). Its back plate takes interchangeable
single-board computers. The model is written in Python with
[build123d](https://github.com/gumyr/build123d).

Outputs:

- **STEP** for CNC or injection-mould prototyping
- **STL** for FDM printing, with no support material where possible

> **Status:** the display case (frame + back plate) is modelled. The stand
> stops with an error until its dimensions in `src/params.py` are filled
> in. Run `export.py` to see what's missing.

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
| back plate | Screws to the frame from behind; board bosses on the outside | `back_plate.step` (unsplit); `back_plate_left.stl`, `back_plate_right.stl` |
| assembly | Frame + back plate + nominal glass stack, for checking | `display_case_assembly.step` |
| back_plate_test | Small plate to test-print the board bosses and inserts | `.step` + `.stl` |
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

## Print orientation

Every STL is written in its print orientation. None needs supports, and
`export.py` rejects any face that overhangs more than 45°.

- **back_plate_test:** flat, bosses up.
- **frame_left / frame_right:** back face down, glass recess up. The insert
  holes end in a 45° drill point instead of a flat ceiling.
- **back_plate_left / back_plate_right:** inner face down, board bosses up.

Assembly: press the M2.5 heat-set inserts (INSERT_LENGTH 4 mm) into the
frame bosses from the back and into the board bosses. Screw the back plate
halves to the frame halves, then stick the glass into the recess.

Parts are joined with screws, not glue.

## License

CERN-OHL-P-2.0. See `LICENSE`.
