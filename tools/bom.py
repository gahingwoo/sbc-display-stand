"""Write docs/BOM.md: the parts list for the first sample, counted from the
model (layout, pod, clip), not typed by hand.

    .venv/bin/python tools/bom.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import params as P  # noqa: E402
import poe_mount as PM  # noqa: E402
import sensor_pod as SP  # noqa: E402
import stand as S  # noqa: E402


def engagement(screw_l, grip):
    return screw_l - P.WASHER_T - grip


def main():
    L = S.case_layout()
    PL = SP.pod_layout()
    PO = PM.mount_layout(L)  # optional PoE splitter cradle (counts independent of POE_MOUNT_ENABLED)
    n_poe = len(PO["screws"])
    n_tie = len(PO["tunnels"])
    n_frame = len(L["frame_screws"])
    # every board has 4 holes; the plate has holes for every board's set, but
    # only the fitted board's standoffs and screws are needed
    n_board = len(P.BAY_HOLES)
    n_vesa = len(L["vesa_holes"])
    n_dowel = len(L["lap"]["pins"])
    n_key = len(L["keyholes"])
    n_qwiic = len(PL["bosses"])
    n_lid = len(PL["lid_screws"])
    pod_l = 6  # M2.5 x 6 for both pod screws (checked below)
    e_qwiic = engagement(pod_l, P.PCB_T)
    e_lid = engagement(pod_l, P.POD_LID_T)
    for e, what in ((e_qwiic, "Qwiic"), (e_lid, "pod lid")):
        if not P.INSERT_LENGTH / 2 <= e <= P.INSERT_LENGTH:
            raise AssertionError(f"{what} screw M2.5x{pod_l}: {e:.1f} mm in the insert")
    mat = P.MATERIAL
    tray = L.get("tray") if P.TRAY_ENABLED else None
    n_tray_scr = len(tray["supports"]) if tray else 0
    n_seats = len(tray["mounts"]) if tray else 0
    n_fit = max(len(v) for v in tray["sets"].values()) if tray else n_board  # standoffs fitted for one board

    printed = [
        ("frame_left / frame_right", "out/frame_left.stl, out/frame_right.stl", 1,
         "back face down, glass recess up; insert holes end in a 45° point"),
        ("back_plate_left / back_plate_right", "out/back_plate_left.stl, out/back_plate_right.stl", 1,
         "inner face down, collars and rib up"),
        ("stand", "out/stand.stl", 1, "on its side, profile flat; M4 holes as teardrops"),
    ] + ([("board_tray", "out/board_tray.stl", 1, "plate-side face down (as exported); all openings through")]
         if tray else []) + [
        ("sensor_pod (tray)", "out/sensor_pod.stl", 1, "front face down"),
        ("sensor_pod_lid", "out/sensor_pod_lid.stl", 1, "flat"),
        ("top_clip_* (optional, pick one: camera_only / sensors_only / both / blank)",
         "out/top_clip_<variant>.stl", 1, "on its side, X up (as exported)"),
        ("sensor_pod_standalone (optional, instead of a clip)", "out/sensor_pod_standalone.stl", 1, "foot down"),
        ("poe_mount (optional PoE splitter cradle; set POE_MOUNT_ENABLED for the back plate holes)",
         "out/poe_mount.stl", 1, "plate side down, as exported"),
        ("Test pieces (print first)", "out/strip_test_c015/c025/c035.stl, out/corner_test_c015/c025/c035.stl",
         "1 each", "flat, as exported"),
    ]
    if tray:
        board_rows = [
            ("M2.5 × %d pan / cheese head" % P.TRAY_SCREW_L, n_tray_scr,
             f"board tray + back plate → frame inserts ({engagement(P.TRAY_SCREW_L, P.TRAY_T + P.PLATE_T):.1f} mm "
             "in the insert)"),
            ("M2.5 × %d" % P.TRAY_BOARD_SCREW_L, n_fit,
             f"board → M-F standoffs ({engagement(P.TRAY_BOARD_SCREW_L, P.PCB_T):.1f} mm in)"),
        ]
        standoff_row = [("M2.5 M-F hex standoff, %g AF × %g mm + %g mm stud (stud ASSUMED)"
                         % (P.STANDOFF_HEX_AF, P.TRAY_STANDOFF_H, P.TRAY_STUD_L), n_fit,
                         f"into the tray inserts; fit the {n_fit} for the board in use; across corners ≤ 6.096")]
    else:
        board_rows = [
            ("M2.5 × %d" % P.BOARD_SCREW_L, n_board,
             f"from inside the case → standoffs ({engagement(P.BOARD_SCREW_L, P.PLATE_T):.1f} mm in)"),
            ("M2.5 × 6 (board side, ASSUMED: board 1.6 + washer)", n_board, "board → standoffs"),
        ]
        standoff_row = [("M2.5 F-F hex standoff, %g AF × %g mm" % (P.STANDOFF_HEX_AF, P.STANDOFF_H), n_board,
                         "across corners ≤ 6.096 (TaishanPi keep-out)")]
    n_board_washers = n_fit if tray else 2 * n_board
    hw = [
        ("M2.5 × %d pan / cheese head (ISO 7045 / 1207)" % P.FRAME_SCREW_L, n_frame - n_tray_scr,
         f"back plate → frame inserts ({engagement(P.FRAME_SCREW_L, P.PLATE_T):.1f} mm in the insert)"),
    ] + board_rows + [
        ("M2.5 × %d" % pod_l, n_qwiic, f"Qwiic modules → pod bosses ({e_qwiic:.1f} mm in the insert)"),
        ("M2.5 × %d" % pod_l, n_lid, f"pod lid → pod ({e_lid:.1f} mm in the insert)"),
        ("M2.5 washer ISO 7089 (Ø%g × %g)" % (P.WASHER_D, P.WASHER_T), n_frame + n_board_washers + n_qwiic + n_lid,
         "under every M2.5 head"),
        ("M4 × %d (ISO 7045)" % P.VESA_SCREW_L, n_vesa, "VESA 75: stand → back plate"),
        ("M4 washer ISO 7089 (Ø%g × %g)" % (P.M4_WASHER_D, P.M4_WASHER_T), 2 * n_vesa, "head side + nut side"),
        ("M4 hex nut ISO 4032 (%g AF × %g)" % (P.M4_NUT_S, P.M4_NUT_M), n_vesa, "inside the stand frame"),
        ("M2.5 heat-set insert, %g long, hole Ø%g" % (P.INSERT_LENGTH, P.INSERT_HOLE_D),
         n_frame + n_seats + n_qwiic + n_lid,
         f"frame {n_frame} + board tray seats {n_seats} + pod Qwiic bosses {n_qwiic} + pod lid {n_lid}"),
    ] + standoff_row + [
        ("Dowel pin ISO 2338, Ø%g × %g (ASSUMED)" % (P.DOWEL_D, P.DOWEL_L), n_dowel, "frame lap joint"),
        ("M2.5 × %d (optional PoE cradle)" % P.POE_SCREW_L, n_poe,
         "from inside the case → cradle inserts (+ %d washers, %d inserts)" % (n_poe, n_poe)),
        ("Cable tie %g mm wide (ASSUMED, optional PoE cradle)" % P.POE_TIE[0], n_tie, "splitter → cradle"),
        ("Silicone bumper pad Ø%g × %g (ASSUMED)" % (P.BUMPER_D, P.BUMPER_H),
         len(L["feet"]["feet"]) if L.get("feet") and P.FEET_STYLE == "bumper" else 0,
         "case feet seats (FEET_STYLE = \"bumper\")"),
        ("Wall screw for keyholes (head ≤ Ø%g, shank ≤ Ø%g)" % (P.KEYHOLE_HEAD_D, P.KEYHOLE_SLOT_W), n_key,
         "only for wall mounting; +1 for the standalone pod"),
    ]
    cables = [
        ("31P 0.3 mm FFC, %g mm wide (contact sides: check at assembly)" % P.LCM_FFC_W, 1,
         "LCM joint → board DSI (FPC2 / J_DSI); path ~66 mm, so a 100 mm stock length (ASSUMED)"),
        ("31P 0.3 mm connector / adapter for the LCM FPC tail", 1,
         "on the LCM back, \"LCM 座子\" zone, must fit the 5 mm gap (TODO: pick part)"),
        ("6P 0.5 mm adapter board (H2.0 back-lock)", 1, "touch FPC tail → extension; TOUCH_ADAPTER_SIZE TODO"),
        ("6P 0.5 mm FFC extension, %g mm (ASSUMED)" % P.TOUCH_EXT_LEN, 1, "adapter → board touch (FPC3 / J_TOUCH), path 84 mm"),
        ("Camera module + CSI FFC: %g mm (brief, ASSUMED)" % P.CAM_FPC_LEN, "optional",
         "TaishanPi 3M (15P/30P per camera); only with top_clip_camera_only / both"),
        ("Camera FFC for TaishanPi 1M: 30P 0.5 mm, %g mm (ASSUMED: next stock length; route needs %s mm; "
         "no camera / FFC spec chosen yet)" % (P.CAM_FPC_LEN_BOARD["taishanpi_1m"], "92.7"), "optional",
         "1M FPC1 → camera in the top clip"),
        ("39P 0.3 mm FFC breakout (TaishanPi 1M FPC5)", "optional", "1M only: wake lead / 5 V for the pod (TODO: pick part)"),
        ("USB-C cable, power only, %g mm (ASSUMED, optional PoE)" % P.POE_USBC_CABLE_LEN, "optional",
         "splitter → board USB-C power input; splitter end: pigtail or right-angle plug (straight plug doesn't fit)"),
        ("3-wire lead 5V / GND / WAKE, %g mm (ASSUMED)" % P.WAKE_LEAD_LEN, "optional",
         "pod → 40-pin header (dev board) or TP_BL_EN (driver board)"),
    ]
    elec = [
        ("Display: JD-10054-V1-6pin (cover glass + touch + LCM)", 1, "see README Display"),
        ("Board: TaishanPi 3M, or the driver board, or Raspberry Pi (+ adapter)", 1, "one of"),
        ("Sensor pod: ESP32-C3 SuperMini (or C6), 2 × Qwiic modules, LD2410C-class mmWave", "optional",
         "docs/sensor-module.md"),
        ("PoE splitter 802.3af → USB-C 5 V, ≤ %g × %g × %g (ASSUMED class), RJ45 jack" % P.POE_SPLITTER,
         "optional", "on the PoE cradle, RJ45 down; driver board: video then over mini HDMI"),
        ("VHB-type compliant tape for the glass", "–", "ADHESIVE_T TODO; see thermal note"),
        ("Threadlocker (medium)", "–", "inside screws on F-F standoffs"),
    ]

    def table(head, rows):
        out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
        return out

    md = ["# BOM: first sample",
          "",
          "Generated by `tools/bom.py` from the model (counts come from the layout, the pod and the",
          "clip, not typed by hand). Regenerate after changing `params.py`.",
          "",
          f"All printed parts: **{mat}**. Every STL is exported in its print orientation; none needs",
          "supports (`export.py` checks overhangs ≤ 45° and the 220 × 220 bed).",
          "",
          "## Printed parts", ""]
    md += table(("Part", "File", "Qty", "Orientation"), printed)
    md += ["", "## Screws, nuts, inserts, standoffs", ""]
    md += table(("Item", "Qty", "Where"), hw)
    md += ["", "## FFC, adapters, leads", ""]
    md += table(("Item", "Qty", "Use"), cables)
    md += ["", "## Electronics and consumables", ""]
    md += table(("Item", "Qty", "Note"), elec)
    md += ["",
           "Values marked ASSUMED or TODO are on the README \"待验证\" list. Check them against",
           "the parts you buy before ordering in quantity.", ""]
    (ROOT / "docs" / "BOM.md").write_text("\n".join(md))
    print("wrote docs/BOM.md")


if __name__ == "__main__":
    main()
