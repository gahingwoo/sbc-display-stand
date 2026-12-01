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
90°, at `TSPI1M_BAY_OFFSET` (5.5, 5.5), on its own four bosses printed on the
back plate (the same height, spokes to the rib ring). The plate has bosses for
both sets; its board cover is `board_cover_taishanpi_1m` (posts on the 1M's
holes).

## Checks (export.py, same as the 3M)

| Check | Result |
|---|---|
| Bosses vs the Pi pattern | ≥ 2 boss radii + WALL (asserted) |
| Bosses vs the panel's touch FPC run | ≥ 1.0 (asserted) |
| Keep-out | pad Ø6.5 ≥ boss and lid post Ø6: OK |
| DSI FFC | 56.5 mm, nearest boss 3.48 mm: clear |
| Touch FFC (6P extension) | 63.0 mm, nearest boss 5.33 mm: clear |
| Back plate deflection, 20 N on the 1M's bosses | 1.66 mm (allowed 1.75; governs) |

## Display connector: pin-for-pin check

The 1M's FPC2 (31P) was checked pin by pin against the panel's 31P pinout
(panel spec, supplied privately; the table is kept outside the repo). The
pin order is the same as the TaishanPi 3M FPC2. The touch FPC3 order is
also the same as the 3M: TP_RST, VCC_3V3, GND, TP_INT, SDA, SCL.

**Result: pin-for-pin compatible.**

## Supply and RESET level (3M vs 1M)

**Boards** (vendor PCBs, net names and the supply of the RESET ball's I/O
domain):

| | TaishanPi 3M | TaishanPi 1M |
|---|---|---|
| Panel supply pins on FPC2 | `VCC_3V3_S3` | `VCC_3V3` |
| RESET from | RK3576 ball A19 = GPIO2_B4 | RK3566 ball AP4 = GPIO3_C1 |
| RESET I/O domain supply | `VCCIO4_VCC` (ball 2A7) = `VCC_3V3_S0` | `VCCIO5` (balls 1N5 / 1N6) = `VCC_3V3` via 0 Ω R30 |
| RESET level | 3.3 V | 3.3 V |

The I/O domain is read from the vendor schematic symbol: the RESET ball is
in the same symbol part as that VCCIO supply pin. Voltages are as the net
names say; no regulator feedback was traced. The GPIO → VCCIO mapping is
confirmed (see below).

**Conclusion.** Both boards drive the panel the same way, supply and RESET at
3.3 V, which the panel spec allows. So one panel, no level shifter, and both
boards are supported. (On the 3M the supply is on the standby rail S3 and
RESET on S0. In suspend RESET goes low while the supply stays up, which
holds the panel in reset; that's harmless.)

## Backlight current (checked)

Both TaishanPi boards drive the panel's LED string with the same circuit: an
SY7201ABC boost converter, with the current set by R95 ‖ R96 on the
LED− (FB) net. Sources: the vendor PCBs, the SY7201 Preliminary
Specification Rev 0.4 (LCSC C82173), and Uniroyal JL-01-002 (part-number
rules).

| | 1M | 3M |
|---|---|---|
| Driver | U10 SY7201ABC | U20 SY7201ABC |
| R95, R96 | 0603WAF360KT5E = 3.60 Ω ±1% | 0201WMF360KTEE = 3.60 Ω ±1% |
| R95 ‖ R96 | 1.80 Ω | 1.80 Ω |
| I_LED = V_FB / R (V_FB 0.200 V typ., 0.196–0.204) | **111 mA** (108–115) | **111 mA** (108–115) |

That is below the panel's rated LED current (panel spec, supplied privately),
so the backlight is safe but dimmer than rated. Raising it means changing
R95 ‖ R96 on the board, not part of this case; the numbers are kept outside
the repo.

On the 3M the boost converter's EN pin is the net LCD_PWR_EN, which is
the backlight PWM (GPIO3_C5, PWM2_CH2_M3 in the official device tree).

The RESET domains are now confirmed:
- 1M: GPIO3_C1 is in VCCIO5. Source: RK3566 datasheet Rev 1.4, table 2-3,
  p.35.
- 3M: GPIO2_B4 is in VCCIO4. Source: Rockchip RK3576_PinOut_V1.0, sheet
  "05.PinOut List", from the TaishanPi 3M SDK docs. The official device
  tree uses `reset-gpios = <&gpio2 RK_PB4 ...>`.

Datasheets and their URLs are kept outside the repo
(`~/sbc-display-stand-ref/datasheets/SOURCES.txt`).
