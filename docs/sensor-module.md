# Sensor module (sensor pod)

A small, modular sensor box. It clips into the case's top module clip
(`top_clip_sensors_only` or `top_clip_both`) or sits in its own base
(`sensor_pod_standalone`, desk or wall). The same pod body is used for both.

Printed parts, all PETG:

| Part | File | Print |
|---|---|---|
| Pod tray | `sensor_pod.stl` | front face down |
| Pod lid | `sensor_pod_lid.stl` | flat |
| Standalone base | `sensor_pod_standalone.stl` | foot down |

The pod (107.3 × 30.2 × 14.4 mm including the lid) slides into either bay.
`export.py` checks that it fits both clip variants and the base.

## Hardware

| Slot (left → right) | Module | Mounting | Rule |
|---|---|---|---|
| temp_humidity | Qwiic 25.4 × 25.4 (ASSUMED) | 4 × M2.5 heat-set bosses | vent slots in the front wall and the lid; at the far end from the MCU (54.6 mm away), away from its heat |
| ambient_light | Qwiic 25.4 × 25.4 (ASSUMED) | 4 × M2.5 heat-set bosses | Ø3 light-pipe hole in the front wall over the module centre (sensor position ASSUMED) |
| mmwave | UART mmWave, LD2410C class, 22 × 16 × 3 (ASSUMED) | held against the front wall by two posts on the lid | **no screws, inserts or bosses in front of it** (asserted); the front wall is plain PETG |
| mcu | ESP32-C3 SuperMini class (`SENSOR_MCU = "C3"`), or ESP32-C6 (`"C6"`, Thread / Matter) | held by lid posts | USB-C notch in the end wall for flashing |

- The modules are connected by Qwiic (I2C) cables, plus UART for the
  mmWave.
- An empty slot changes nothing structurally: walls, bosses and posts are
  always printed, so you can fit any subset.
- The lid is held by 4 × M2.5 screws in the corners, into heat-set inserts.
  None of them is in front of the mmWave.

## Data path

ESPHome runs on the MCU and reports to Home Assistant over **WiFi** (ESPHome
native API) or **BLE**. **No USB data**: USB-C on the MCU is only for
flashing, or for power when the pod stands alone. In the case the pod is
powered from the 3-wire lead.

## Hardware wake

A 3-wire lead (**5V, GND, WAKE**, `WAKE_LEAD_LEN` 250 mm, ASSUMED) runs from
the pod to the board. It goes along the top edge, then straight down the
back plate, and `export.py` checks the route in both modes:

| Mode | Target | Route length |
|---|---|---|
| Dev board (TaishanPi 3M) | 40-pin header U13: 5V = pin 2 or 4, GND = pin 6, WAKE = **`WAKE_GPIO` (TODO, owner decides)** | 89 mm (sensors_only), 140 mm (both) |
| Driver board (portable monitor) | `TP_BL_EN` pad: backlight enable, 3.3 V logic | 129 mm, 180 mm |
| Raspberry Pi | 40-pin header: position TODO in `boards.py` | not checked (warning) |

WAKE is driven **active high, 3.3 V** by an MCU GPIO (e.g. on presence from
the mmWave, or on light / touch rules in ESPHome).

### Dev board: device tree

Declare WAKE as a wake-capable key. Replace the placeholder once
`WAKE_GPIO` is chosen:

```dts
/ {
    sensor-wake {
        compatible = "gpio-keys";
        pinctrl-names = "default";
        pinctrl-0 = <&sensor_wake_pin>;   /* pinmux for WAKE_GPIO, input, pull-down */

        wake {
            label = "Sensor pod wake";
            gpios = <&gpioN M GPIO_ACTIVE_HIGH>;   /* WAKE_GPIO: TODO */
            linux,code = <KEY_WAKEUP>;
            wakeup-source;
        };
    };
};
```

The kernel then resumes on a rising WAKE edge. The same key event can also
turn the display back on from user space.

### Driver board: BL_EN

WAKE goes straight to the driver board's BL_EN input. The backlight comes on
when the pod sees presence, with no host involved. The driver board pulls
BL_EN up so the backlight stays on when the pod isn't connected
(docs/driver-board-constraints.md).

### ESPHome sketch (outline)

```yaml
esphome:
  name: display-sensor-pod
esp32:
  board: esp32-c3-devkitm-1        # or an ESP32-C6 board for SENSOR_MCU = "C6"
wifi: !include wifi.yaml
api:                               # Home Assistant native API (data path)
i2c:                               # Qwiic: ambient light + temp/humidity
uart:                              # mmWave
binary_sensor:
  - platform: ld2410               # presence
    has_target:
      id: presence
      on_press:
        - output.turn_on: wake_out
      on_release:
        - output.turn_off: wake_out
output:
  - platform: gpio
    id: wake_out
    pin: GPIOx                     # WAKE line of the 3-wire lead
```

## Using it on its own

Drop the pod into `sensor_pod_standalone`:

- **On a desk**: on its foot plate.
- **On a wall**: on one screw through the keyhole in the back wall (head
  8 mm, shank 4.5 mm, ASSUMED). The keyhole prints as teardrops, with no
  supports.

Power it over the MCU's USB-C. It reports to Home Assistant exactly as it
does in the case. The WAKE lead isn't used.

## To verify

- Module outlines, hole positions, the mmWave and MCU board sizes, and the
  light-sensor position are ASSUMED. Check them against the modules you buy.
- mmWave through PETG: the front wall is WALL thick (2.4 mm). Check the
  detection range through it.
- Temperature reading inside the pod: check against a reference, since the
  MCU and the display warm the air.
- `WAKE_GPIO` is still to be chosen.
