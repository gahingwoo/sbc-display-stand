"""Write docs/BOM.md: the CORE parts list for the first sample, counted from
the model (layout), not typed by hand. Add-ons have their own BOM in
addons/<name>/BOM.md (written by addons/<name>/export.py).

    .venv/bin/python tools/bom.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import boards as B  # noqa: E402
import params as P  # noqa: E402
import stand as S  # noqa: E402


def engagement(screw_l, grip):
    return screw_l - P.WASHER_T - grip


def main():
    L = S.case_layout()
    S.board_connector_report(L)  # FFC paths, for the DSI FFC length
    ffc = S.dsi_ffc_length(L)
    n_frame = len(L["frame_screws"])
    # every board has 4 holes; the plate has holes for every board's set, but
    # only the fitted board's standoffs and screws are needed
    n_board = len(P.BAY_HOLES)
    n_vesa = len(L["vesa_holes"])
    n_dowel = len(L["lap"]["pins"])
    n_key = len(L["keyholes"])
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
    ] + ([("board_cover (lid over the board)", "out/board_cover.stl", 1, "lid top down, flat")]
         if L.get("cover") else []) + ([("case_foot (removable feet, for lying flat)", "out/case_foot.stl", len(L["feet"]["feet"]),
           "seat face down (as exported)")] if L.get("feet") else []) + [
        ("Test pieces (print first)", "out/strip_test_c015/c025/c035.stl, out/corner_test_c015/c025/c035.stl",
         "1 each", "flat, as exported"),
    ]
    if not P.FDM:  # machined / moulded: one-piece parts, STEP files, no test prints
        d = f"out/{P.MANUFACTURE}"
        printed = [("frame (one piece)", f"{d}/frame.step", 1, P.MANUFACTURE),
                   ("back_plate (one piece)", f"{d}/back_plate.step", 1, P.MANUFACTURE),
                   ("stand", f"{d}/stand.step", 1, P.MANUFACTURE)]
        printed += [("board_tray", f"{d}/board_tray.step", 1, P.MANUFACTURE)] if tray else []
        printed += [("board_cover", f"{d}/board_cover.step", 1, P.MANUFACTURE)] if L.get("cover") else []
        printed += [("case_foot", f"{d}/case_foot.step", len(L["feet"]["feet"]), P.MANUFACTURE)] \
            if L.get("feet") else []
    if tray:
        board_rows = [
            ("M2.5 × %d pan / cheese head" % P.TRAY_SCREW_L, n_tray_scr,
             f"board tray + back plate → frame inserts ({engagement(P.TRAY_SCREW_L, P.TRAY_T + P.PLATE_T):.1f} mm "
             "in the insert)"),
            ("M2.5 × %d" % P.TRAY_BOARD_SCREW_L, 0 if L.get("cover") else n_fit,
             f"board → M-F standoffs ({engagement(P.TRAY_BOARD_SCREW_L, P.PCB_T):.1f} mm in); "
             "not needed with the board cover (the lid standoffs' studs hold the board)"),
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
    n_feet = len(L["feet"]["feet"]) if L.get("feet") else 0
    cov = L.get("cover")
    n_lid = n_fit if cov else 0
    if cov:
        n_board_washers = 0  # the board is clamped by the lid standoffs' studs, no board screws
    hw = [
        ("M2.5 × %d pan / cheese head (ISO 7045 / 1207)" % P.FRAME_SCREW_L, n_frame - n_tray_scr,
         f"back plate → frame inserts ({engagement(P.FRAME_SCREW_L, P.PLATE_T):.1f} mm in the insert)"),
    ] + board_rows + [
        ("M2.5 × %d" % P.FOOT_SCREW_L, n_feet, "removable feet → seat inserts (from the foot's free end)"),
        ("M2.5 × %d" % P.LID_SCREW_L, n_lid, "board cover lid → lid standoffs"),
        ("M2.5 M-F hex standoff, %g AF × %g mm + %g mm stud (stud ASSUMED)"
         % (P.STANDOFF_HEX_AF, cov["standoff_h"] if cov else 0, P.TRAY_STUD_L), n_lid,
         "lid standoffs, on top of the board: the stud goes through the board's hole into the lower standoff"),
        ("M2.5 washer ISO 7089 (Ø%g × %g)" % (P.WASHER_D, P.WASHER_T), n_frame + n_board_washers + n_feet + n_lid,
         "under every M2.5 head"),
        ("M4 × %d (ISO 7045)" % P.VESA_SCREW_L, n_vesa, "VESA 75: stand → back plate"),
        ("M4 washer ISO 7089 (Ø%g × %g)" % (P.M4_WASHER_D, P.M4_WASHER_T), 2 * n_vesa, "head side + nut side"),
        ("M4 hex nut ISO 4032 (%g AF × %g)" % (P.M4_NUT_S, P.M4_NUT_M), n_vesa, "inside the stand frame"),
        (("M2.5 tapped hole (tap drill Ø%g, %g deep), no insert" if P.MANUFACTURE == "cnc" else
          "M2.5 heat-set insert, %g long, hole Ø%g" if P.FDM else
          "M2.5 insert for ultrasonic / heat staking, %g long, hole Ø%g")
         % ((P.INSERT_HOLE_D, P.INSERT_LENGTH) if P.MANUFACTURE == "cnc" else (P.INSERT_LENGTH, P.INSERT_HOLE_D)),
         n_frame + n_seats + n_feet,
         f"frame {n_frame} + board tray seats {n_seats} + foot seats {n_feet}"),
    ] + standoff_row + [
        ("Dowel pin ISO 2338, Ø%g × %g (ASSUMED)" % (P.DOWEL_D, P.DOWEL_L), n_dowel if P.FDM else 0,
         "frame lap joint (printed split frame only)"),
        ("Silicone bumper pad Ø%g × %g (ASSUMED)" % (P.BUMPER_D, P.BUMPER_H),
         len(L["feet"]["feet"]) if L.get("feet") and P.FEET_STYLE == "bumper" else 0,
         "case feet seats (FEET_STYLE = \"bumper\")"),
        ("Wall screw for keyholes (head ≤ Ø%g, shank ≤ Ø%g)" % (P.KEYHOLE_HEAD_D, P.KEYHOLE_SLOT_W), n_key,
         "only for wall mounting"),
    ]
    # cables and adapters for the selected board (params.BOARD)
    sel = B.selected()
    lo, hi, _ = ffc.get(sel.name, (0, 0, 0))
    dsi = next((c for c in sel.connectors or () if c.kind == "dsi"), None)
    touch = next((c for c in sel.connectors or () if c.kind == "touch"), None)
    cables = []
    if dsi is not None and abs(dsi.ffc_w - P.LCM_FFC_W) < 1e-6:
        cables.append(("31P 0.3 mm connector / adapter for the LCM FPC tail", 1,
                       "on the LCM back, \"LCM 座子\" zone, must fit the 5 mm gap (TODO: pick part)"))
        cables.append(("31P 0.3 mm FFC, %g × %g, %g mm (supplied with the panel), %s-side contacts (ASSUMED, confirm)"
                       % (P.LCM_FFC_W, P.LCM_FFC_T, P.LCM_FFC_LEN, "same" if P.LCM_FFC_SAME_SIDE else "opposite"), 1,
                       f"LCM joint → {sel.name} {dsi.name}; path {lo:.0f}–{hi:.0f} mm, spare kept on purpose"))
    elif dsi is not None:
        pins = round(dsi.ffc_w / 0.5 - 1)
        cables += [("31P → %dP DSI adapter board (TODO: pick part)" % pins, 1,
                    "replaces the LCM-side joint, on the LCM back, 5 mm gap"),
                   ("%dP 0.5 mm FFC, %g wide, ≥ %.0f mm (route not final)" % (pins, dsi.ffc_w, hi), 1,
                    f"adapter → {sel.name} {dsi.name}")]
    else:
        cables.append(("DSI connection for %s: TODO" % sel.name, "–", "connector position unknown"))
    cables += [("6P 0.5 mm adapter board (H2.0 back-lock)", 1, "touch FPC tail → extension; TOUCH_ADAPTER_SIZE TODO"),
               ("6P 0.5 mm FFC extension, %g mm (ASSUMED)" % P.TOUCH_EXT_LEN, 1, f"adapter → {sel.name} touch")]
    if touch is not None and "breakout" in touch.source:
        cables.append(("6P 0.5 mm FFC → 2.54 mm header breakout (TODO: pick part)", 1,
                       f"{sel.name} {touch.name}: 3V3, SDA, SCL, GND, INT, RST"))
    elec = [
        ("Display: JD-10054-V1-6pin (cover glass + touch + LCM)", 1, "see README Display"),
        (f"Board: {B.selected().name} (params.BOARD; also supported: "
         + ", ".join(b.name for b in B.ENABLED_BOARDS if b is not B.selected()) + ")", 1, "one at a time"),
        ("VHB-type compliant tape for the glass", "–", "ADHESIVE_T TODO; see thermal note"),
        ("Threadlocker (medium)", "–", "M-F standoff studs in the tray inserts"),
    ]

    def table(head, rows):
        out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
        return out

    md = [f"# BOM: first sample (core), for {B.selected().name}, {P.MANUFACTURE} ({mat})",
          "",
          "Generated by `tools/bom.py` from the model (counts come from the layout, not typed by",
          "hand). Regenerate after changing `params.py`. Core parts only: the optional add-ons",
          "(PoE mount) have their own BOM in `addons/<name>/BOM.md`.",
          "",
    ] + ([f"All printed parts: **{mat}**. Every STL is exported in its print orientation; none needs",
           "supports (`export.py` checks overhangs ≤ 45° and the 220 × 220 bed).", "", "## Printed parts", ""]
          if P.FDM else
          [f"Process **{P.MANUFACTURE}**, material **{mat}** (ASSUMED default, `params.MATERIALS`). One-piece "
           "parts as STEP; see the DFM lines in the export log.", "", "## Parts", ""])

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
    (ROOT / "docs" / ("BOM.md" if P.FDM else f"BOM-{P.MANUFACTURE}.md")).write_text("\n".join(md))
    print("wrote docs/" + ("BOM.md" if P.FDM else f"BOM-{P.MANUFACTURE}.md"))


if __name__ == "__main__":
    main()
