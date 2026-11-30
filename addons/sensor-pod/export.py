"""Sensor pod add-on: pod tray, lid and standalone base; fit checks in the
top clip's pod bays and in the base; the USB cable route to the board.

    .venv/bin/python addons/sensor-pod/export.py

Writes out/addons/sensor-pod/*.step/.stl and addons/sensor-pod/BOM.md.
One cable: USB-C from the MCU to a USB host port on the board (power + USB
CDC serial, default). BLE / WiFi alternatives: README.md.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import addon_common as A  # noqa: E402

from build123d import Pos  # noqa: E402

import pod_params as P  # noqa: E402
import sensor_pod as SP  # noqa: E402
import stand as S  # noqa: E402
import top_clip as TC  # noqa: E402
import usb_route as U  # noqa: E402

E = A.E


def main():
    A.out_dir("sensor-pod")
    print(f"[sensor pod add-on (ESP32-{P.SENSOR_MCU}); data: {P.POD_DATA} (default usb_cdc: one USB-C cable)]")
    PL = SP.pod_layout()
    W, H, D = P.POD_OUTLINE
    print(f"  pod {W:.1f} x {H:.1f} x {D:.1f} (incl. lid); slots: "
          + ", ".join(f"{k} x {a:.1f}..{b:.1f}" for k, (a, b) in PL["slots"].items()))
    print(f"  temp/humidity {PL['temp_mcu_dist']:.1f} mm from the MCU; no metal in front of the mmWave (asserted); "
          f"light pipe d{P.LIGHT_PIPE_D:g}; {len(PL['vents'])} vent slot(s) front + lid")
    pod, lid, base = SP.build_pod(PL), SP.build_lid(PL), SP.build_standalone(PL)
    C = S.build_display_case()
    L = C["layout"]
    S.board_connector_report(L)
    T = TC.clip_layout(L)
    clips = {}
    zl = TC._z_levels(L)
    for v in ("sensors_only", "both"):  # pod placed in the clip bay
        clip = clips[v] = TC.build_clip(L, T, v)
        x0, x1 = T["spans"][v]
        px = x1 - P.WALL - W if v == "sensors_only" else x0 + P.WALL
        yf1 = L["outline"][3] + P.TOP_EDGE_GAP + P.WALL
        place = Pos(px, yf1, zl["bay_back"] + P.POD_LID_T)
        hits = S.interference([place * pod, place * lid], [clip, C["frame"], C["back_asm"]]
                              + ([C["tray"]] if C["tray"] is not None else []))
        print(f"  in top_clip_{v}: " + ("fits, no interference" if not hits else
              "; ".join(f"{a} x {b} {vv:.2f}" for a, b, vv in hits)))
        if hits:
            raise RuntimeError(f"sensor pod does not fit top_clip_{v}")
    place = Pos(P.TOP_EDGE_GAP, P.WALL, P.TOP_EDGE_GAP + P.POD_LID_T)
    hits = S.interference([place * pod, place * lid], [base])
    print("  in sensor_pod_standalone: " + ("fits, no interference" if not hits else str(hits)))
    if hits:
        raise RuntimeError("sensor pod does not fit the standalone base")
    E.write_step(pod, pod.label)
    E.write_stl(SP.pod_to_print(pod, PL), pod.label)
    E.write_step(lid, lid.label)
    E.write_stl(SP.lid_to_print(lid), lid.label)
    E.write_step(base, base.label)
    E.write_stl(SP.standalone_to_print(base), base.label)

    print(f"  USB cable (USB-C at the pod -> USB-A host port; {P.POD_USB_CABLE_LEN:g} mm, d {P.POD_USB_CABLE_D:g}, "
          "ASSUMED):")
    problems, warnings, ok = U.routes(L, T, PL, clips)
    for line in ok:
        print("  OK     ", line)
    for line in problems:
        print("  FAILED ", line)
    for line in sorted(set(warnings)):
        print("  WARNING", line)
    print("  " + U.standalone_note())

    mcu = P.MCU_BOARDS[P.SENSOR_MCU]
    A.write_bom("sensor-pod", "sensor pod", [
        ("Printed: sensor_pod.stl (tray, PETG)", 1, "front face down"),
        ("Printed: sensor_pod_lid.stl (PETG)", 1, "flat"),
        ("Printed: sensor_pod_standalone.stl (PETG, optional, instead of a top clip)", 1, "foot down"),
        ("ESP32-%s SuperMini-class board %g × %g (ASSUMED)" % (P.SENSOR_MCU, mcu[0], mcu[1]), 1,
         "USB CDC serial firmware by default; BLE / WiFi alternatives"),
        ("Qwiic module 25.4 × 25.4: ambient light (ASSUMED)", 1, "4 × M2.5 bosses"),
        ("Qwiic module 25.4 × 25.4: temperature / humidity (ASSUMED)", 1, "4 × M2.5 bosses"),
        ("UART mmWave presence module, LD2410C class, %g × %g × %g (ASSUMED)" % P.MMWAVE_MODULE, 1, "no metal in front"),
        ("Qwiic cables + UART leads", "as needed", "inside the pod"),
        ("M2.5 × 6 + washer", len(PL["bosses"]) + len(PL["lid_screws"]),
         f"{len(PL['bosses'])} Qwiic modules + {len(PL['lid_screws'])} lid"),
        ("M2.5 heat-set insert, %g long" % P.INSERT_LENGTH, len(PL["bosses"]) + len(PL["lid_screws"]), "pod bosses + lid"),
        ("USB-C → USB-A cable, %g mm (ASSUMED), Ø ≤ %g" % (P.POD_USB_CABLE_LEN, P.POD_USB_CABLE_D), 1,
         "the ONE cable: power + USB CDC serial to the board's USB host port"),
    ], ["Driver-board mode has no USB host: power the pod from any 5 V USB supply and use BLE / WiFi."])
    A.finish(problems)


if __name__ == "__main__":
    main()
