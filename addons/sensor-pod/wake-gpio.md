# Advanced: GPIO wake (optional, not modelled)

The default pod uses one USB-C cable (power + USB CDC serial, see
[README.md](README.md)). The notes below are only for an extra wire that
wakes the board from suspend.

The sensor pod's WAKE line (3.3 V, active high, see
[README.md](README.md)) must reach a GPIO that can wake the
board from suspend. On Rockchip SoCs that's a **GPIO0** pin: bank 0 sits in
the PMU (always-on) power domain and stays powered in suspend. Other banks
are switched off. **Decision (owner): physical pin 15 of the 40-pin header**
(no parameter in the model; the wire isn't modelled or checked).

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

**Chosen: pin 15** (pin 16 is the spare). Both are plain GPIO on both boards, so
the lead works the same if the board is swapped. Pins 12 and 35 work on the
3M, but on a Pi they share PCM audio and SPI1 / PWM, which the user may want.

Other 3M notes from the same PCB:

- Pin 1 is `VCC_3V3_S3` (standby rail) and pin 17 is `VCC_3V3_S0`. The pod
  takes 5 V from pin 2 or 4, so this doesn't matter for the lead.
- Pin 15 = GPIO0_C7, checked on the PCB:
  - **Domain.** The vendor's RK3576 symbol has divider lines and domain
    notes. GPIO0_C7 sits in the **PMUIO1** block (GPIO0_B4…D5), together
    with the supply pin `PMUIO1_VCC` (ball 1U20, net **VCC_3V3_S3**). The
    note says "Operating Voltage = 1.8V/3.3V", so on the 3M it runs at
    3.3 V. The S3 rail stays on in suspend.
  - **Not 1.8 V.** GPIO0_A0…B3 are in PMUIO0 (`PMUIO0_VCC1V8`, VCC_1V8_S3).
    Those pins would need a level shifter. None of them is on the header.
  - **Not used elsewhere on the board.** The net `GPIO0_C7` reaches only
    R486 (22 Ω series, to header pin 15) and the SoC.
  - **Mux.** The symbol lists I2C3_SDA_M1, SPI0_CLK_M0 and SAI0_LRCK_M1 for
    this ball. **TODO:** confirm that the vendor device tree doesn't enable
    one of them on this pin (software, not visible in the PCB).

## TaishanPi 1M (RK3566)

The 1M has **no 40-pin header**, so there's no "pin 15". The same lead
needs a different connection. Its expansion connector is FPC5, a 39P
0.3 mm FFC, so the lead needs a breakout board (TODO: pick one). Source: the
vendor project `ProPrj_LCSC TaishanPi Dev Board_2026-11-30.epro2`, FPC5 net
names.

| FPC5 pin | Net | Note |
|---|---|---|
| 38 | GPIO0_A5 | PMUIO1 block of the RK3566 symbol, supply VCC3V3_PMU (3.3 V); net reaches only FPC5 and the SoC |
| 39 | GPIO0_C5 | PMUIO2 block, supply VCC3V3_PMU (3.3 V); net reaches only FPC5 and the SoC |
| 1–4 | VCC5V0_SYS | 5 V for the pod |
| 22, 25, 28, 31, 35, 40, 41 | GND | |

FPC5 also carries UART0 (pins 36 / 37), RGMII, USB3 and headphone signals.
Don't use those for WAKE. **TODO (owner):** choose between GPIO0_A5 and
GPIO0_C5. Both are 3.3 V and stay powered in suspend.

## Device tree

Whichever pin is chosen, declare it as in
[README.md](README.md): `gpio-keys` with `wakeup-source`, input
with pull-down, active high. On the 3M, pin 15 would be
`<&gpio0 RK_PC7 GPIO_ACTIVE_HIGH>`.
