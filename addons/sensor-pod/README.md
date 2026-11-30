# Sensor pod (add-on)

A small, modular sensor box. It sits in the top clip
(`top_clip_sensors_only` or `top_clip_both`, see [../top-clip](../top-clip/README.md))
or in its own base (`sensor_pod_standalone`, desk or wall). Both use the same
pod body.

It is an add-on: the case has no sensor wiring and no space reserved for
it. Everything lives in this folder:

| File | What |
|---|---|
| `pod_params.py` | the pod's parameters (core parameters + its own) |
| `sensor_pod.py` | geometry: pod tray, lid, standalone base |
| `usb_route.py` | USB cable route from the clip to the board's USB host port |
| `export.py` | builds, checks and exports; writes `BOM.md` |
| `wake-gpio.md` | advanced: GPIO wake on the 40-pin header |

    .venv/bin/python addons/sensor-pod/export.py

Output goes to `out/addons/sensor-pod/`. The script exits 1 if a check fails.
It needs the top clip add-on next to it for the fit check.

## Printed parts (PETG)

| Part | File | Print |
|---|---|---|
| Pod tray | `sensor_pod.stl` | front face down |
| Pod lid | `sensor_pod_lid.stl` | flat |
| Standalone base | `sensor_pod_standalone.stl` | foot down |

The pod is 107.3 × 30.2 × 14.4 mm including the lid. `export.py` checks
that it fits both clip variants and the base.

## Hardware

| Slot (left → right) | Module | Mounting | Rule |
|---|---|---|---|
| temp_humidity | Qwiic 25.4 × 25.4 (ASSUMED) | 4 × M2.5 heat-set bosses | Vent slots in the front wall and the lid. At the far end, 54.6 mm from the MCU, away from its heat. |
| ambient_light | Qwiic 25.4 × 25.4 (ASSUMED) | 4 × M2.5 heat-set bosses | Ø3 light-pipe hole in the front wall |
| mmwave | UART mmWave, LD2410C class, 22 × 16 × 3 (ASSUMED) | held against the front wall by posts on the lid | **No metal in front of it** (asserted) |
| mcu | ESP32-C3 SuperMini class (`SENSOR_MCU = "C3"`) or ESP32-C6 | held by posts on the lid | USB-C notch in the end wall: **the one cable** |

There is no speaker on purpose: every board does audio differently.

## One cable

The pod uses **one USB-C cable**: power and data. It runs from the MCU to a
USB host port on the board. That is the default (`POD_DATA = "usb_cdc"`).
The pod needs a power cable anyway, so a USB cable is the fewest wires.

`export.py` checks the cable route for the pod in the clip:

1. Straight out of the pod's end wall for the plug (15 mm rigid + 10 mm
   bend, ASSUMED).
2. Along the top edge.
3. Down a lane just outside the board bay's outer edge.
4. Into the USB-A plug's space at the board's host port.

The checks:

- length ≤ `POD_USB_CABLE_LEN`;
- the cable doesn't cross the stand footprint;
- the USB-A plug space is clear of the stand;
- the pod's USB-C plug doesn't hit the clip.

USB host ports, read from the sources:

| Board | Port | Source |
|---|---|---|
| TaishanPi 3M | U65 (USB 3) or USB3 (USB 2 hub), both USB-A on the x = 85 edge | vendor PCB v1.4 |
| TaishanPi 1M | USB2, USB-A, `VCC5V0_USB_HOST` | vendor PCB |
| Raspberry Pi 5 | USB-A stacks at 29.1 / 47 on the x = 85 edge | Pi 5 drawing RP-008347-DS-1 |
| Driver board | none | The pod needs its own 5 V supply. Use BLE or WiFi for data. |

With the standalone base, the cable length depends on where the base
stands. Only the plug exit is checked.

## Data: three ways

### 1. USB CDC serial (default)

The ESP32-C3/C6 has native USB. Firmware on the MCU sends one line of JSON
per change over the USB CDC port, for example:

    {"presence":1,"lux":182,"t":23.4,"rh":41}

**TODO**: write the firmware. It's a small Arduino / ESP-IDF sketch: read
I2C and UART, print JSON lines.

On the board the pod shows up as `/dev/ttyACM0` (Linux CDC-ACM). Add a
udev rule to give it a stable name, e.g. `/dev/sensor-pod`. A small daemon
reads the lines and acts on presence:

```python
# sensor-podd: presence -> backlight on / off (outline)
import json, glob, serial            # pyserial
BL = glob.glob("/sys/class/backlight/*/bl_power")[0]  # 0 = on, 4 = off
with serial.Serial("/dev/sensor-pod", 115200) as s:
    for line in s:
        msg = json.loads(line)
        if "presence" in msg:
            open(BL, "w").write("0" if msg["presence"] else "4")
```

Run it as a systemd service. Add an off-delay, e.g. 60 s without presence
before the backlight goes off. If the compositor manages the screen, use
its DPMS instead of `bl_power`: `wlr-randr`, `xset dpms force off/on`, or
`ddcutil`.

### 2. BLE

The same cable carries **power only**. The MCU advertises a GATT service
with presence, lux, temperature and humidity notifications. Either:

- the board reads it with BlueZ, e.g. Python `bleak`, subscribing to the
  presence characteristic and running the same backlight logic as above; or
- Home Assistant reads it directly or through a Bluetooth proxy.

This works with the driver board too: any 5 V USB supply, no host needed.

### 3. WiFi / ESPHome (optional, not the default)

Flash ESPHome and report to Home Assistant over WiFi using the native API.
The cable powers the pod only. HA automations can then turn the screen on
or off on the host.

```yaml
esphome:
  name: display-sensor-pod
esp32:
  board: esp32-c3-devkitm-1   # or an ESP32-C6 board
wifi: !include wifi.yaml
api:
i2c:                          # Qwiic: ambient light + temperature / humidity
uart:                         # mmWave
binary_sensor:
  - platform: ld2410
    has_target:
      name: presence
```

## Advanced: GPIO wake

To wake the board from **suspend**, the serial or BLE daemon isn't enough:
it doesn't run while the board is asleep. Run an extra wire from an MCU
GPIO to a wake-capable board GPIO. On the TaishanPi 3M that is 40-pin
**physical pin 15** (GPIO0_C7, PMU domain, 3.3 V). See
[wake-gpio.md](wake-gpio.md). This is optional and is not modelled or
checked here.

## To verify

- Module outlines and holes, the MCU and mmWave board sizes, and the
  light-sensor position are ASSUMED. Check them against the modules you buy.
- mmWave through PETG: the front wall is 2.4 mm. Check the detection range.
- Temperature inside the pod: check against a reference. The MCU and the
  display warm the air.
- Cable: USB-C → USB-A, 300 mm (ASSUMED). Plug sizes are ASSUMED (USB-C
  15 mm rigid, USB-A 30 mm rigid).
- **`top_clip_both`**: the pod's USB-C end faces the camera pocket, so a
  straight plug hits the clip, and the route to the 3M or the Pi is
  330–350 mm. Both fail the check. Decision needed: use a right-angle
  USB-C plug and a longer cable, or change the clip.
- Firmware: TODO (USB CDC JSON lines, BLE GATT service).
