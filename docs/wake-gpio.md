# WAKE_GPIO candidates

The sensor pod's WAKE line (3.3 V, active high, see
[sensor-module.md](sensor-module.md)) must reach a GPIO that can wake the
board from suspend. On Rockchip SoCs that's a **GPIO0** pin: bank 0 sits in
the PMU (always-on) power domain and stays powered in suspend. Other banks
are switched off. `WAKE_GPIO` in `src/params.py` stays `None` until the
owner picks one.

## TaishanPi 3M (RK3576), 40-pin header U13

Source: the vendor PCB, `ProPrj_立创·泰山派3M-RK3576开发板_v1.4.epro2`. Each
header pin is traced through its series resistor to the named net. The
multiplexing columns come from the vendor table
`泰山派3M-RK3576开发板40Pin_v1.3.xlsx` in the same docs pack.

Every GPIO0 pin on the header:

| Pin | Net (PCB) | GPIO | 3M mux (vendor table) | Raspberry Pi, same pin | Pi alt functions |
|---|---|---|---|---|---|
| **15** | GPIO0_C7 (via R486) | GPIO0_C7 | none | GPIO22 | none commonly used |
| **16** | GPIO0_C6 (via R483) | GPIO0_C6 | none | GPIO23 | none commonly used |
| 12 | PWM1_CH1_M0 (via R500) | GPIO0_B5 | PWM1_CH1_M0 | GPIO18 | PCM_CLK, PWM0, SPI1_CE0 |
| 35 | PWM1_CH5_M0 (via R484) | GPIO0_D2 | PWM1_CH5_M0 | GPIO19 | PCM_FS, PWM1, SPI1_MISO |

No other header pin is on GPIO0. The rest are GPIO2 / GPIO3 / GPIO4, or
I2C7 / I2C8 / SPI1 / UART4 nets.

The Pi functions are the standard 40-pin pinout (BCM2711 / RP1 alternate
functions). Check them against the Pi documentation before you rely on them.

**Recommendation: pin 15 or pin 16.** Both are plain GPIO on both boards, so
the lead works the same if the board is swapped. Pins 12 and 35 work on the
3M, but on a Pi they share PCM audio and SPI1 / PWM, which the user may want.

Other 3M notes from the same PCB:

- Pin 1 is `VCC_3V3_S3` (standby rail) and pin 17 is `VCC_3V3_S0`. The pod
  takes 5 V from pin 2 or 4, so this doesn't matter for the lead.
- **TODO**: confirm the RK3576 GPIO0 bank I/O voltage (PMUIO) is 3.3 V
  before driving WAKE at 3.3 V. If it's 1.8 V, the lead needs a level
  shifter or a divider.

## TaishanPi 1M (RK3566)

The 1M has **no 40-pin header**. Its expansion connector is FPC5, a 39P
0.3 mm FFC, so the lead needs a breakout board (TODO: pick one). Source: the
vendor project `ProPrj_LCSC TaishanPi Dev Board_2026-11-30.epro2`, FPC5 net
names.

| FPC5 pin | Net | Note |
|---|---|---|
| 38 | GPIO0_A5 | GPIO0 = PMU domain, wake capable |
| 39 | GPIO0_C5 | GPIO0 = PMU domain, wake capable |
| 1–4 | VCC5V0_SYS | 5 V for the pod |
| 22, 25, 28, 31, 35, 40, 41 | GND | |

FPC5 also carries UART0 (pins 36 / 37), RGMII, USB3 and headphone signals.
Don't use those for WAKE.

## Device tree

Whichever pin is chosen, declare it as in
[sensor-module.md](sensor-module.md): `gpio-keys` with `wakeup-source`, input
with pull-down, active high. On the 3M, pin 15 would be
`<&gpio0 RK_PC7 GPIO_ACTIVE_HIGH>`.
