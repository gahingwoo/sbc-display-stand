# sbc-display-stand

An open-source, parametric case and stand for a 10.1" MIPI-DSI touch display,
with one board on the back. It is written in Python with
[build123d](https://github.com/gumyr/build123d). It can be 3D printed
(PETG, no supports), machined or injection moulded (see Manufacturing).

Supported boards, one fitted at a time:

| Board | Source | Status |
|---|---|---|
| TaishanPi 3M (RK3576) | vendor PCB v1.4 | DSI and touch FFC routes checked |
| TaishanPi 1M (RK3566) | vendor PCB | on its own four bosses in the same bay; DSI and touch checked ([notes](docs/taishanpi-1m.md)) |
| Raspberry Pi 5 | official drawing RP-008347-DS-1 + official STEP | DSI through a 31P → 22P adapter and touch through a header breakout (both TODO); route reported, not final |
| Display driver board | constraint proposal, not designed | placeholder ([constraints](docs/driver-board-constraints.md)) |

**3D preview:** <https://blog.gahingwoo.com/sbc-display-stand/>. It is built
by `tools/build_viewer.py` and served from the `gh-pages` branch. With
`--renders` it also writes four 1920 px stills to `out/viewer/renders/`.

Every dimension is in `src/params.py`, and every design decision is in
[DECISIONS.md](DECISIONS.md).

## Quick start

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python export.py            # build and check the core parts -> out/
.venv/bin/python tools/print_pack.py  # STLs + PRINT.md -> out/print/ and a zip
```

`export.py` exits 1 if any check fails. `--strict` also fails on blocked
(TODO) parts. Every part is checked:

- the solid is valid;
- the STEP file re-imports with the same volume;
- the STL fits a 220 × 220 bed;
- no face overhangs more than 45°.

Other tools:

- `tools/bom.py` writes the core BOM, [docs/BOM.md](docs/BOM.md).
- `tools/previews.py` writes `out/preview_*.svg`: the plan view, one view per
  board, and a side section.
- `tools/lceda_board.py` re-reads board data from a vendor `.epro2` file.

## Manufacturing

`MANUFACTURE` in `src/params.py` switches the process; override it per run
with `SBC_MANUFACTURE=cnc .venv/bin/python export.py`.

| | `fdm` (default) | `cnc` | `molded` |
|---|---|---|---|
| Material (ASSUMED default) | PETG | 6061-T6 aluminium | PC/ABS |
| Frame and back plate | split to fit a 220 mm bed, lap joint + 2 dowels | one piece | one piece |
| M2.5 seats | heat-set inserts | tapped holes (tap drill 2.05) | inserts (ultrasonic / heat staking) |
| Process features | teardrops, 45° cones, elephant-foot chamfers | round holes | round holes |
| Output | STEP + STL (print orientation) in `out/` | STEP in `out/cnc/` | STEP in `out/molded/` |
| Process checks | bed fit, overhang ≤ 45° | inside corners vs `CNC_TOOL_R` (pockets get dog-bone reliefs, other inside corners are rounded; 2 frame corners stay sharp) | rib and boss walls; draft TODO |

The material sets the mass, stiffness and expansion, so the tip-over,
back plate deflection and glass-gap checks run with it. The BOM goes to
`docs/BOM.md` (fdm) or `docs/BOM-<process>.md`.

## Display

The display is a 10.1" MIPI-DSI touch module: cover glass and touch sensor
laminated onto the LCM. Dimensions come from the vendor's drawing and the
LCM spec (supplied privately, not in the repo). The panel is a bare module
without a backlight driver: the backlight needs an external constant-current
driver. The module has no screw holes: tape on the glass's rear border holds
it on the frame's ledge.

## Core parts

| Part | What it does | Files |
|---|---|---|
| frame | Holds the glass in a recess. Open back, with M2.5 insert bosses in the 5 mm gap behind the LCM. | `frame.step`; `frame_left/right.stl` |
| back plate | Screws to the frame from behind. Has two FPC slots, vents, two wall keyholes, four foot seats, and the board bosses, their ribs and the cover's three pillars printed on. Print it solid (`PRINT.md`). | `back_plate.step`; `back_plate_left/right.stl` |
| stand | Four-bar side profile on the back plate's VESA 75 pattern (M4 + nuts). Tilts the screen to `TILT_DEG` 70°. | `stand.step/.stl` |
| board cover | Lid over the board on three pillars of the back plate (M2.5 × 8 self-tapping); its four short posts rest on the board screws. Vent slots; the left and port sides stay open. One file per hole set. | `board_cover_58x49`, `board_cover_taishanpi_1m` `.step/.stl` |
| case_foot | Removable foot, ×4, screwed to a seat on the back plate. | `case_foot.step/.stl` |
| assemblies | Case + glass stack; and the whole thing standing on the table. | `display_case_assembly.step`, `full_assembly.step` |
| test pieces | `strip_test_c015/025/035` measure the glass gap; `corner_test_*` the corner fit; `test_selftap_bosses` picks the self-tap pilot (2.0 / 2.1 / 2.2 / 2.3); `back_plate_test` the hole pattern. | `.step` + `.stl` |

STEP files are unsplit. STL files are split to fit the bed. The frame and
back plate split at different X, so each half screws across the other's
joint. The frame halves also meet in a 45° stepped lap with two Ø2 × 4 dowels.
No glue.

## How it fits together

**Frame bosses.** Insert bosses sit outside the LCM's worst-case
projection, at least 1.0 mm clear. That assumes no adhesive, the thickest
stack, and the glass anywhere in its pocket. Long edges get bosses at most
80 mm apart. The right short edge (LCM FPC side) has no room for a boss, so
the back plate gets a rib there instead.

**FPC slots.** Each slot is the FFC width plus 1 mm per side, rounded with
`FPC_MIN_BEND_R` 3.0 (ASSUMED), and shaped so it prints without an overhang.

- **LCM slot.** It passes only the 9.6 mm 31P FFC. The panel's own FPC tail
  is 11.48 mm long, so its connector or adapter sits inside, on the LCM back.
- **Touch slot.** The touch FPC (66.27 mm) comes through it and lies flat on
  the back plate up to a 6P adapter. From there a 6P FFC extension goes to
  the board.

For every board, `board_connector_report()` checks:

- no boss under a bottom-side connector;
- each FFC path stays ≥ `FFC_STANDOFF_CLEARANCE` (1.0 mm) from bosses,
  screw heads, ribs and collars.

**Board bay and bosses.** The bay is fixed: 57 × 85 in portrait, on the
58 × 49 Pi pattern, one WALL to the right of the stand. USB and Ethernet face
down; long-edge ports face the outer edge. Boards in another format
(TaishanPi 1M) get their own bosses in the same bay (`boards.in_bay()`).

No tray and no brass standoffs: the bosses (Ø6, 10 mm tall, R0.8 root
fillet) are printed with the back plate, and the board takes M2.5
self-tapping screws in a blind 2.2 mm pilot (`SELF_TAP_HOLE`, pick it with
the test print). The plate's inner face stays closed. A stripped pilot is
repaired with a heat-set insert (the boss leaves 1.2 mm around a Ø3.6 hole).
Ribs 1.6 × 8 mm join the bosses in a ring and run on to the stand, the edge
rib and the plate edges, plus one full-height rib beside the LCM slot. They
are notched 1 mm under every FFC path, bottom-side part and plug, and cut
where the touch extension starts low (`board_mounts.py`). Under 20 N on one
board's bosses the plate deflects **1.66 mm** with solid PETG (the same model
without ribs: 5.5 mm). Printed solid (100 % infill, or 4 walls + 6 top /
6 bottom layers, `PRINT.md`) it is estimated at 1.95 mm (E × 0.85, ASSUMED).
Hard limit 4.0 mm (plate inner face to the LCM worst case − 1, asserted with
the owner's low bound E × 0.6: 2.76); 1.75 is a soft target (DECISIONS 89).
Check it by hand on the real part.

**Stand.** It is printed on its side, with teardrop M4 holes and the nuts on
the stand side.

- Only the stand touches the table; every case feature is ≥ 2 mm above it.
- Tip-over is asserted: the centre of mass must be inside the table contacts,
  with and without the stand's own mass, and ≥ 15 mm from the base's side
  ends.
- The stand keeps clear of the board, its cables and the outer-edge plugs.

**Case feet (removable).** Four screw-on feet let the case lie flat on its
back with the board plugged in. They reach 37.4 mm: the board cover's lid plus 3 mm. Asserted: no board, plug or plug
bend space comes within 3 mm of the table. The case keeps only the seats, M2.5
inserts in a 5 mm boss on the back plate (ribs stop at the seat and pass
under the foot at seat height). Each foot is a
separate 32.4 mm post (`case_foot`, ×4) held by an M2.5 × 6 from its free
end. Fit them to lie the case flat; take them off to stand it or hang it on
the wall. `FEET_STYLE` "bumper" adds a seat for a silicone pad over the
screw head.

**Board cover.** The board is screwed to its bosses on its own (M2.5 × 8
self-tapping), so it does not matter whether the cover is fitted. The 4.8 mm
lid sits 1 mm over `BOARD_TOP_H` and is screwed with three M2.5 × 8
self-tapping screws to three pillars printed with the back plate (Ø8 × 32,
R1 root, four gussets, blind pilot; placed by rule at the bay's top-left,
top-right and bottom-right, clear of the stand, the cables going down, the
plugs, the FFCs and the feet). The pillar tops sit in 2.4 mm pockets under
the lid, so 5.1 mm of thread is in the pillar. Four short posts under the
lid rest on the board screws' heads: a press on the lid goes into the
bosses. Two lid files (58 × 49 and TaishanPi 1M posts). The left side
(stand, DSI FFC) and the port sides stay open; per-board side panels are a
later `io_panel`.

**Wall mounting.** Two keyholes, 150 mm apart (ASSUMED sizes). The screw
head passes into the gap behind the LCM, and its clearance is asserted.
Take the feet off first; the 10 mm board bosses and the ribs then set the wall gap.

**Screws.** M2.5 everywhere except VESA, which is M4. Every M2.5 is a
combination screw with a captive washer (no loose washers). Machine screws go
into heat-set inserts, self-tapping screws into printed bosses.

| Screw | Where | Check |
|---|---|---|
| M2.5 × 6 machine | back plate → frame insert (13), foot → seat insert (4) | 3.1 / 2.5 mm in a 4 mm insert |
| M2.5 × 8 self-tapping | board → boss (4), lid → pillar (3) | 5.9 / 5.1 mm in, asserted ≥ 2 d |
| M4 × 16 + nut | stand → back plate (VESA 75) | grip + nut, asserted |

**Driver board.** The same case can become a portable monitor:

- USB-C carries video (DP Alt Mode), touch (USB HID) and power; mini HDMI
  is a second video input;
- the DSI and touch connectors sit where the TaishanPi's do;
- the plugs are checked standing and lying flat.

## Assembly

1. Press the M2.5 heat-set inserts into the frame bosses (from the back)
   and the four foot seats.
2. Stick the glass into the frame recess, from the front.
3. From behind, plug the FFCs into the LCM-side adapter and the touch FPC,
   and pass them through the slots.
4. Screw the back plate halves to the frame (M2.5 × 6). Lay the touch FPC
   on the plate, plug in the FFCs, screw the board to its four bosses
   (M2.5 × 8 self-tapping), then put the lid on the three pillars and screw
   it down (M2.5 × 8 self-tapping). Turn them in gently: the thread is cut
   in the plastic.
5. Bolt the stand to the VESA holes (M4 × 16, washers, nuts). To lie the
   case flat instead, take the stand off and screw on the four feet.

## Dimensions policy

Nothing is guessed. Every value is one of:

- from the brief;
- cited from a drawing, datasheet or standard;
- derived from other values;
- marked `ASSUMED` with a reason;
- `None` with `# TODO`. Code that needs it calls `params.require()`, which
  stops with the missing names.

## Files

| Path | Contents |
|---|---|
| `src/params.py` | every dimension |
| `src/boards.py` | board definitions, with sources |
| `src/stand.py` | case, stand and their checks |
| `src/board_mounts.py`, `src/board_cover.py`, `src/case_feet.py` | board bosses + ribs, cover, feet |
| `export.py` | builds and checks the core, writes `out/` |
| `tools/` | BOM, previews, print pack, driver constraints, `.epro2` reader |
| `addons/` | optional add-ons, see below |

## To verify

Check these on real parts before printing more than one sample.

**Fit and print**

- `GLASS_CLEARANCE` (0.25): print the three strips first, see `PRINT.md`.
  The long-edge gap (0.285) comes from PETG / glass expansion at −10 °C.
- `FIT_CLEARANCE` and `ADHESIVE_T` are unknown. Use a compliant (VHB-type)
  tape.
- Warping of the right back plate half and the C-shaped frame halves: use a
  brim.
- Inserts pressed too deep can bulge the glass ledge (hole tips are 1.9 mm
  below it).

**FFC and connectors**

- `FPC_MIN_BEND_R` 3.0 is ASSUMED.
- TaishanPi FPC2: its FFC passes 1.11 mm from the board's own boss.
  Confirm at assembly.
- The 31P connector or adapter on the LCM back, and the 6P touch adapter,
  are not chosen yet. The touch adapter must be ≤ 4 mm tall (5 mm under the
  board).
- Panel supply and reset levels: both TaishanPi boards supply them at 3.3 V,
  checked against the panel spec (I/O domains confirmed in the SoC pin-out
  tables).
- Backlight: both TaishanPi boards set their LED current below the panel's
  rated current: safe but dimmer than rated; see docs/taishanpi-1m.md.

**Mechanics**

- `PRINT_E`, the masses and the CTEs are ASSUMED. Press 20 N on a mounted
  board and measure the deflection.
- `SELF_TAP_HOLE` 2.2: print `test_selftap_bosses` and pick the pilot.
  The test print also has one cover pillar: screw in and bend it by hand.
  PETG threads wear after about ten screw-ins; then use a heat-set insert.
- The ribs leave 2 mm under the board (1 mm under any part ≤ 2 mm,
  `BOARD_BOTTOM_PARTS_H` ASSUMED); taller bottom-side parts (3M CN1 5.2,
  TF slots 1.9, 1M H1 8.5, heights ASSUMED) get notches.
- `BOARD_TOP_H` 17 sets the foot height. The TaishanPi 3M's stacked USB is
  19.56 mm tall per its 3D model: check.
- Keyholes, dowels, vents, plug overmolds and bumper pads are ASSUMED.
- Heat: the closed gap behind the LCM vents only through the board bay.

**Boards**

- Raspberry Pi 5: in v1 it drives the panel over HDMI through the driver
  board. Native DSI needs an adapter (the panel's 31P tail carries the
  backlight and reset, the Pi's 22P port has neither): a later add-on, no
  mount on the v1 back plate (DECISIONS 91, 92). The hole keep-out isn't
  dimensioned (TODO).
- Driver board: every connector position is a proposal.

## Optional parts

- [PoE mount](addons/poe-mount/README.md): a cradle for a PoE → USB-C
  splitter, with its own back plate half. It has its own script, checks and
  BOM.
- Camera: use a standard USB webcam with a monitor clip. The case has no
  camera mount.

## License

CERN-OHL-P-2.0. See `LICENSE`.
