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
    import board_cover as BCV
    cov = L.get("cover")
    lid_file = BCV.variant_for(L, B.selected()) if cov else None
    n_feet = len(L["feet"]["feet"]) if L.get("feet") else 0

    printed = [
        ("frame_left / frame_right", "out/frame_left.stl, out/frame_right.stl", 1,
         "back face down, glass recess up; insert holes end in a 45° point"),
        ("back_plate_left / back_plate_right (board bosses and ribs printed on)",
         "out/back_plate_left.stl, out/back_plate_right.stl", 1, "inner face down, collars, ribs and bosses up"),
        ("stand", "out/stand.stl", 1, "on its side, profile flat; M4 holes as teardrops"),
    ] + ([(f"board cover (lid; 3 screws into the back plate's pillars) for {B.selected().name}",
           f"out/{lid_file}.stl", 1, "lid top down, posts and pillar pockets up (the other hole set: " + ", ".join(
               f"out/{n}.stl" for n in BCV.variants(L) if n != lid_file) + ")")]
         if cov else []) + ([("case_foot (removable feet, for lying flat)", "out/case_foot.stl", n_feet,
                              "seat face down (as exported)")] if n_feet else []) + [
        ("Test pieces (print first)", "out/strip_test_c015/c025/c035.stl, out/corner_test_c015/c025/c035.stl, "
         "out/test_selftap_bosses.stl", "1 each", "flat, as exported"),
    ]
    if not P.FDM:  # machined / moulded: one-piece parts, STEP files, no test prints
        d = f"out/{P.MANUFACTURE}"
        printed = [("frame (one piece)", f"{d}/frame.step", 1, P.MANUFACTURE),
                   ("back_plate (one piece, board bosses and ribs on it)", f"{d}/back_plate.step", 1, P.MANUFACTURE),
                   ("stand", f"{d}/stand.step", 1, P.MANUFACTURE)]
        printed += [(f"board cover (lid) for {B.selected().name}", f"{d}/{lid_file}.step", 1,
                     P.MANUFACTURE)] if cov else []
        printed += [("case_foot", f"{d}/case_foot.step", n_feet, P.MANUFACTURE)] if n_feet else []
    cnc = P.MANUFACTURE == "cnc"
    st = "M2.5 × %d, " + ("machine screw (ISO 7045), into the tapped boss" if cnc else
                          "self-tapping screw for plastics, pan head with captive washer Ø%g" % P.WASHER_D)
    board_rows = [(st % P.BOARD_SCREW_ST_L, n_board + (len(cov["pillars"]) if cov else 0),
                   f"board → printed boss ({P.BOARD_SCREW_ST_L - P.WASHER_T - P.PCB_T:.1f} mm in), {n_board}"
                   + (f"; board cover lid → its {len(cov['pillars'])} pillars on the back plate "
                      f"({P.LID_SCREW_L - P.WASHER_T - P.LID_UNDER_HEAD:.1f} mm in)" if cov else ""))]
    if cov and P.LID_SCREW_L != P.BOARD_SCREW_ST_L:
        raise SystemExit("bom: LID_SCREW_L != BOARD_SCREW_ST_L, list them apart")
    hw = [
        ("M2.5 × %d, machine screw, pan head with captive plain washer Ø%g × %g (combination screw, "
         "ISO 10644 / GB/T 9074.4 type)" % (P.FRAME_SCREW_L, P.WASHER_D, P.WASHER_T),
         n_frame + (n_feet if P.FOOT_SCREW_L == P.FRAME_SCREW_L else 0),
         f"back plate → frame inserts ({engagement(P.FRAME_SCREW_L, P.PLATE_T):.1f} mm in the insert)"
         + (f"; feet → seat inserts ({engagement(P.FOOT_SCREW_L, P.FOOT_FLOOR):.1f} mm in)"
            if P.FOOT_SCREW_L == P.FRAME_SCREW_L and n_feet else "")),
    ] + board_rows + ([] if P.FOOT_SCREW_L == P.FRAME_SCREW_L else [
        ("M2.5 × %d, combination screw (captive washer)" % P.FOOT_SCREW_L, n_feet,
         "removable feet → seat inserts (from the foot's free end)")]) + [
        ("M4 × %d (ISO 7045)" % P.VESA_SCREW_L, n_vesa,
         "VESA 75: the printed stand → back plate (with your own VESA arm: use the arm's M4 screws, "
         f"grip = arm + plate {P.PLATE_T:g}, the plate's M4 holes are through)"),
        ("M4 washer ISO 7089 (Ø%g × %g)" % (P.M4_WASHER_D, P.M4_WASHER_T), 2 * n_vesa, "head side + nut side"),
        ("M4 hex nut ISO 4032 (%g AF × %g)" % (P.M4_NUT_S, P.M4_NUT_M), n_vesa, "inside the stand frame"),
        (("M2.5 tapped hole (tap drill Ø%g, %g deep), no insert" if cnc else
          "M2.5 heat-set insert, %g long, hole Ø%g" if P.FDM else
          "M2.5 insert for ultrasonic / heat staking, %g long, hole Ø%g")
         % ((P.INSERT_HOLE_D, P.INSERT_LENGTH) if cnc else (P.INSERT_LENGTH, P.INSERT_HOLE_D)),
         n_frame + n_feet, f"frame {n_frame} + foot seats {n_feet} (the board bosses take no insert)"),
        ("Repair only: M2.5 heat-set insert, hole Ø%g" % P.INSERT_REPAIR_HOLE_D, 0,
         f"if a board boss's {P.SELF_TAP_HOLE:g} pilot strips (about ten screw-ins in PETG): drill to "
         f"Ø{P.INSERT_REPAIR_HOLE_D:g}, heat-set an insert, then a machine screw of the same length"
         + (" (cnc: not needed)" if cnc else "")),
        ("Dowel pin ISO 2338, Ø%g × %g (ASSUMED)" % (P.DOWEL_D, P.DOWEL_L), n_dowel if P.FDM else 0,
         "frame lap joint (printed split frame only)"),
        ("Silicone bumper pad Ø%g × %g (ASSUMED)" % (P.BUMPER_D, P.BUMPER_H),
         n_feet if P.FEET_STYLE == "bumper" else 0, "case feet seats (FEET_STYLE = \"bumper\")"),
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
        ("Display: 10.1\" MIPI-DSI touch module (cover glass + touch + LCM)", 1, "see README Display"),
        (f"Board: {B.selected().name} (params.BOARD; also supported: "
         + ", ".join(b.name for b in B.ENABLED_BOARDS if b is not B.selected()) + ")", 1, "one at a time"),
        ("VHB-type compliant tape for the glass", "–", "ADHESIVE_T TODO; see thermal note"),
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
    md += ["", "## Screws, nuts, inserts", "",
           "No brass standoffs and no board tray: the board sits on bosses printed on the back plate and",
           f"takes M2.5 self-tapping screws (pilot `SELF_TAP_HOLE` = {P.SELF_TAP_HOLE:g}, pick it with",
           "`test_selftap_bosses.stl`). Machine screws go into the frame and foot-seat inserts.", ""]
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
