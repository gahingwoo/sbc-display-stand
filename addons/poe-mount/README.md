# PoE mount (add-on)

A printed cradle, left of the stand, for a small 802.3af PoE → USB-C
splitter (outline ASSUMED), RJ45 facing down. Two cable ties hold the
splitter, and the cradle is screwed on from inside (4 × M2.5 × 8 into
inserts).

The core back plate has no holes for it: this add-on exports its own
`back_plate_left_poe` (the core half plus the 4 holes) and runs the tip
check with the splitter's mass. See DECISIONS.md 56–62 and 72.

| File | What |
|---|---|
| `poe_params.py` | splitter, cradle and cable parameters (core + its own) |
| `poe_mount.py` | layout, plan checks, cradle geometry, USB-C route |
| `export.py` | builds and checks; exports `poe_mount` and `back_plate_left_poe`; writes `BOM.md` |

    .venv/bin/python addons/poe-mount/export.py

Output goes to `out/addons/poe-mount/`.

## To verify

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
- **Power input position**: only the driver board's is known, so the
  USB-C route to the other boards isn't checked (warning).
- With the splitter on the back the case can't hang flat on the keyholes.
