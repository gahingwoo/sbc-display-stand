# sbc-display-stand

A parametric stand and back case for a 10.1" MIPI-DSI touch display
(CC10128007-31C, 800×1280, ILI9881C). Its back plate takes interchangeable
single-board computers. The model is written in Python with
[build123d](https://github.com/gumyr/build123d).

Outputs:

- **STEP** for CNC or injection-mould prototyping
- **STL** for FDM printing, with no support material where possible

> **Status:** early skeleton. The only part built so far is
> `back_plate_test`, a flat plate with the Raspberry Pi hole pattern.
> The full stand stops with an error until the missing dimensions in
> `src/params.py` are filled in. Run `export.py` to see what's missing.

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
  M3 boards use `M3_INSERT_HOLE_D` / `M3_CLEAR_D` (3.4 mm) instead.

| Board | Outline | Holes | Screw | Source |
|---|---|---|---|---|
| Raspberry Pi 3B+/4B/5 | 85 × 56 | 58 × 49, 3.5 from edge | M2.5 | official mechanical drawing |
| TaishanPi 3M (RK3576) | 85 × 57, R3 | 58 × 49, 3.5 from left/bottom edge | M2.5 (PCB drill is 3.2, M3-sized) | LCEDA Pro PCB v1.4 |
| ESP32-P4 | TODO | TODO | | |

## Print orientation

- **back_plate_test:** print it flat, outside face down, with the holes
  vertical. It has no overhangs and needs no supports.
- Orientations for the other parts will be added here as each part is
  modelled.

Parts are joined with screws, not glue.

## License

CERN-OHL-P-2.0. See `LICENSE`.
