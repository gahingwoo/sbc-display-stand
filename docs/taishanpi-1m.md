# TaishanPi 1M (RK3566)

## Source

- Vendor LCEDA Pro project "LCSC TaishanPi Dev Board": project page
  <https://oshwlab.com/lckfb-team/taishanpi>, GPL 3.0, project updated
  2024-10-09.
- The owner exported it from the EasyEDA Pro editor on 2026-11-30 as
  `ProPrj_LCSC TaishanPi Dev Board_2026-11-30.epro2` (editor V4.1.117).
  - sha256: `39f8db00c007215f441d30ac5f569ce7e6ba50fc864ddd2578b9753fe10b888b`
  - Kept outside the repo in `~/sbc-display-stand-ref/taishanpi_1m/`, not
    committed.
- The oshwhub.com (CN) editor and the Baidu Netdisk download centre both
  need a login.
- To re-derive the values:
  `python3 tools/lceda_board.py <.epro2> K1 K2 K3 K4 FPC1 FPC2 FPC3 FPC5`
  - Bottom-layer parts: mirror Y, then rotate, as for the 3M.

## Geometry (in `src/boards.py`)

| Item | Value |
|---|---|
| Outline | 45.000 × 69.992 mm, R 3.81 |
| Holes K1–K4 | plated Ø3.175, pad Ø6.5, pattern 35.857 × 60.848, 4.572 / 4.699 from the edges |
| DSI FPC2 | 31P 0.3 H1.0, bottom |
| Touch FPC3 | 6P 0.5, bottom |
| CSI FPC1 | 30P 0.5 H2.0, bottom |
| Expansion FPC5 | 39P 0.3, bottom |
| Long edge with FPC2 / FPC3 / FPC1 / FPC5 | u = 45; cables enter from it |
| Opposite edge (u = 0) | USB-C, HDMI, other top-side connectors |

The 1M doesn't use the Pi 58 × 49 pattern. It sits in the same bay, turned
90°, at `TSPI1M_BAY_OFFSET` (5.5, 5.5), on its own four standoffs (M2.5 hex,
the same length). The plate has holes for both sets; fit only the set for
your board.

## Checks (export.py, same as the 3M)

| Check | Result |
|---|---|
| Standoffs vs the Pi pattern | ≥ 2 mount radii + WALL (asserted) |
| Standoffs vs the panel's touch FPC run | ≥ 1.0 (asserted) |
| Keep-out | pad Ø6.5 ≥ standoff 5.774 across corners: OK |
| DSI FFC | 56.5 mm, nearest standoff 3.59 mm: clear |
| Touch FFC (6P extension) | 63.0 mm, nearest standoff 5.44 mm: clear |
| Camera FFC | needs 92.7 mm, so 100 mm (`CAM_FPC_LEN_BOARD`, ASSUMED). The 80 mm used for the 3M doesn't reach. Shared camera X range unchanged: 145.3–159.8. |
| Wake lead | to FPC5 through a 39P breakout: 122 mm (sensors_only), 172 mm (both) ≤ 250 |

## Display connector: pin-for-pin check

Panel: CC10128007-31C spec V0.0, p.6–7, "4. Interface connection", FH26 or
compatible. Board: 1M FPC2 net names.

| Pin | Panel | 1M FPC2 net | Match |
|---|---|---|---|
| 1–3 | LED+ | MIPI_DSI_VCC_LED+ | yes |
| 4 | NC | (no net) | yes |
| 5–8 | LED− | MIPI_DSI_VCC_LED− | yes |
| 9, 10 | GND | GND | yes |
| 11 / 12 | MIPI_2P / 2N | MIPI_DSI_2P / 2N | yes |
| 13 | GND | GND | yes |
| 14 / 15 | MIPI_1P / 1N | MIPI_DSI_1P / 1N | yes |
| 16 | GND | GND | yes |
| 17 / 18 | CLKP / CLKN | MIPI_DSI_CLKP / CLKN | yes |
| 19 | GND | GND | yes |
| 20 / 21 | MIPI_0P / 0N | MIPI_DSI_0P / 0N | yes |
| 22 | GND | GND | yes |
| 23 / 24 | MIPI_3P / 3N | MIPI_DSI_3P / 3N | yes |
| 25 | GND | GND | yes |
| 26 | NC | (no net) | yes |
| 27 | RESET | MIPI_DSI_RESET (RK3566 ball AP4) | yes, see the level below |
| 28 | NC | (no net) | yes |
| 29 | VDDIO (1.8 V or 3.3 V version) | VCC_3V3 | **only the 3.3 V version** |
| 30, 31 | VDD 3.3 V | VCC_3V3 | yes |

The pin order is the same as the TaishanPi 3M FPC2. The touch FPC3 order is
also the same as the 3M: TP_RST, VCC_3V3, GND, TP_INT, SDA, SCL.

**Result: pin-for-pin compatible**, with these conditions. They are not
checked against parts in hand:

1. **VDDIO / RESET level.** The spec has two versions:
   - NOTE 1: VDDIO and RESET at 1.8 V.
   - NOTE 2: both at 3.3 V.

   The 1M supplies 3.3 V on pin 29. Use the NOTE 2 (3.3 V) panel, or
   confirm with the panel vendor. **TODO:** check the voltage of the
   RK3566 I/O domain that drives MIPI_DSI_RESET (ball AP4).
2. **Backlight.** The panel needs 140 mA at 12 V, constant current. The 1M
   drives LED+ / LED− from an SY7201ABC boost converter, with the current
   set by R95 ‖ R96. **TODO:** work out that current from the SY7201
   datasheet (feedback voltage) and the R95 / R96 values. It's the same
   circuit question for the 3M.
