"""Sensor pod add-on parameters (addons/sensor-pod).

Add-on parameters. Imports every core parameter (src/params.py) and adds this
add-on's own. Add-on code uses `import pod_params as P`, so P.WALL etc. still work.
Dimensions policy as in the core: cited, derived, or ASSUMED; unknowns None + TODO.
"""

from params import *  # noqa: F401,F403

SENSOR_MCU = "C3"  # brief: ESP32-C3 running ESPHome; "C6" for Thread / Matter
MCU_BOARDS = {  # ASSUMED: SuperMini-size boards, W (x) x H (y) x board thickness incl. parts
    "C3": (22.5, 18.0, 4.0),
    "C6": (25.4, 18.0, 4.0),
}
QWIIC_MODULE = (25.4, 25.4)  # ASSUMED (brief): 1" x 1" Qwiic boards (ambient light, temp/humidity)
QWIIC_HOLE_INSET = 2.54  # ASSUMED: M2.5 hole centres 0.1" in from the module edges
QWIIC_BACK_H = 3.0  # ASSUMED: Qwiic connectors behind the module PCB
MMWAVE_MODULE = (22.0, 16.0, 3.0)  # ASSUMED: UART mmWave module (LD2410C class), W x H x T
LIGHT_PIPE_D = 3.0  # ASSUMED: light pipe hole for the ambient light sensor (module centre)
POD_LID_T = WALL  # back lid of the pod
POD_SLOTS = ("temp_humidity", "ambient_light", "mmwave", "mcu")  # brief order: temp/humidity far from the MCU
_mcu = MCU_BOARDS[SENSOR_MCU]
POD_OUTLINE = (  # derived: W (x) x H (y) x D (z, incl. the lid)
    2 * QWIIC_MODULE[0] + MMWAVE_MODULE[0] + _mcu[0] + 5 * WALL,
    max(QWIIC_MODULE[1], MMWAVE_MODULE[1], _mcu[1]) + 2 * WALL,
    WALL + BOSS_H + PCB_T + QWIIC_BACK_H + POD_LID_T,
)

# Data and power: ONE USB-C cable from the MCU to a USB host port on the board
# (power + USB CDC serial). Alternatives: BLE (cable for power only), WiFi /
# ESPHome (optional, not default). See README.md.
POD_DATA = "usb_cdc"  # "usb_cdc" (default) | "ble" | "wifi"
POD_USB_CABLE_LEN = 300.0  # ASSUMED: common USB-C -> USB-A cable length
POD_USB_CABLE_D = 4.0  # ASSUMED: cable outer diameter
POD_USBC_PLUG = (8.9, 3.3, 15.0)  # ASSUMED: USB-C plug at the pod, W x T x rigid length (overmold)
USB_A_PLUG = (16.0, 8.0, 30.0)  # ASSUMED: USB-A plug at the board, W x T x rigid length (overmold)
USB_BEND = 10.0  # ASSUMED: straight run after a plug before the cable bends (= PLUG_BEND_SPACE)
# USB host ports per board (board coords, mm, port mouth centre on the board
# edge, cable entry direction). Sources:
#   taishanpi_3m: vendor PCB v1.4, U65 "USB-A-TH_UEA1112C-UHS6-4F" (USB3 host)
#     at (2971.368, 370.243) mil and USB3 "USB-A-TH_AF-SS-JB17.6" (USB2 hub)
#     at (2961.368, 1100.243) mil, top side; both open on the x = 85 edge.
#   taishanpi_1m: vendor PCB, USB2 "AF 10.0 HC6.3" (VCC5V0_USB_HOST) at
#     canvas (332.6, 577) mil, top side, opens on the u = 0 long edge; in the
#     bay frame via boards.in_bay().
#   raspberry_pi_5: Pi 5 drawing RP-008347-DS-1: USB stacks on the x = 85
#     edge, centres 29.1 and 47 from the bottom edge.
#   raspberry_pi_4: Pi 4 drawing RP-008343-DS-1: USB-A centres y 9 and 27 on
#     the x = 85 edge.
#   driver_board: no USB host -> the pod needs its own power (BLE / WiFi).
USB_HOST_PORTS = {
    "taishanpi_3m": [((85.0, 370.243 * 0.0254), "+x"), ((85.0, 1100.243 * 0.0254), "+x")],
    "taishanpi_1m": "in_bay",  # computed from the native position in usb_route.py
    "raspberry_pi_5": [((85.0, 29.1), "+x"), ((85.0, 47.0), "+x")],
    "raspberry_pi_4": [((85.0, 9.0), "+x"), ((85.0, 27.0), "+x")],
    "driver_board": [],
}
TSPI1M_USB_HOST_NATIVE = ((332.6 - 5.0) * 0.0254, (577.0 + 5.0) * 0.0254)  # u, v (mm); opens toward u = 0
