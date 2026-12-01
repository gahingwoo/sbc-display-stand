"""Write preview drawings of the current model to out/:

  preview_case_plan.svg       - back plate, FRONT view x-ray, all supported boards (core only)
  preview_mode_<board>.svg    - one board at a time: its standoffs, FFCs, plugs
  preview_side.svg            - section of the full assembly on the table, through the stand

Core only; add-on previews come from addons/<name>/export.py.

    .venv/bin/python tools/previews.py
"""

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from build123d import Box, Edge, ExportSVG, Pos  # noqa: E402

import boards as B  # noqa: E402
import params as P  # noqa: E402
import stand as S  # noqa: E402

OUT = ROOT / "out"
COL = {"taishanpi_3m": "#1f77b4", "taishanpi_1m": "#16a085", "raspberry_pi_5": "#c0392b", "driver_board": "#8e44ad"}


def plan(L, boards, name, title, plugs=True):
    Lp = dict(L)
    Lp.pop("ffc_paths", None)
    pr, wa, ok = S.board_connector_report(Lp, boards)
    k, m = 3.4, 60
    x0, y0, x1, y1 = L["outline"]
    top = 10.0
    W, H = x1 - x0, y1 - y0 + top

    def X(x):
        return m + (x - x0) * k

    def Y(y):
        return 70 + (y1 + top - y) * k

    def at(kw):
        return " ".join(f'{q.replace("_", "-")}="{v}"' for q, v in kw.items())

    def R(r, **kw):
        a, b, c, d = r
        return f'<rect x="{X(a):.1f}" y="{Y(d):.1f}" width="{(c - a) * k:.1f}" height="{(d - b) * k:.1f}" {at(kw)}/>'

    def Cc(x, y, r, **kw):
        return f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="{r * k:.1f}" {at(kw)}/>'

    def poly(pts, **kw):
        return f'<polyline points="{" ".join(f"{X(a):.1f},{Y(b):.1f}" for a, b in pts)}" fill="none" {at(kw)}/>'

    def hexagon(x, y, af, **kw):
        rc = af / math.sqrt(3)
        pts = " ".join(f"{X(x + rc * math.cos(math.radians(a))):.1f},{Y(y + rc * math.sin(math.radians(a))):.1f}"
                       for a in range(0, 360, 60))
        return f'<polygon points="{pts}" {at(kw)}/>'

    lines = ([("#c00", "FAILED  " + p) for p in pr] + [("#2e7d32", "OK      " + p) for p in ok]
             + [("#b8860b", "WARNING " + p) for p in wa])
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{max(W * k + 2 * m + 200, 1700):.0f}" height="{H * k + 110 + 18 * len(lines):.0f}" '
         'font-family="Helvetica,Arial,sans-serif" font-size="13"><rect width="100%" height="100%" fill="white"/>',
         f'<text x="{m}" y="28" font-size="18" font-weight="bold">{title}</text>',
         f'<text x="{m}" y="50" fill="#555" font-size="11">FRONT view x-ray. Grey = frame bosses, gold = printed board '
         'bosses, brown = board ribs (light: notched), blue = FFC slots + collars, purple = stand / VESA 75 (M4), '
         'green = FFC paths, dark discs = feet.</text>',
         R((x0, y0, x1, y1), fill="#eef1f5", stroke="#222", stroke_width=1.5, rx=L["outline_r"] * k),
         R(L["pocket_lcm"], fill="none", stroke="#999", stroke_dasharray="6,3")]
    if L.get("tray"):  # board tray (on the back plate's outer face), openings drawn on top
        tr = L["tray"]
        o.append(R(tr["box"], fill="#f3e2c7", stroke="#b07020", stroke_width=1.5, rx=tr["corner_r"] * k))
        for sx, sy in tr["supports"]:
            o.append(Cc(sx, sy, tr["pad_r"], fill="#f3e2c7", stroke="#b07020"))
        for _, op in tr["openings"]:
            o.append(R(op, fill="#eef1f5", stroke="#b07020", stroke_dasharray="2,2"))
        o.append(f'<text x="{X(tr["box"][2]) - 70:.0f}" y="{Y(tr["box"][3]) + 14:.0f}" font-size="11" '
                 f'fill="#b07020">board tray</text>')
    for c in L["collars"].values():
        o.append(R(c, fill="#bcd3ee", stroke="#4a7fb5"))
    for f in (L.get("feet") or {}).get("feet", []):  # case feet (for lying flat)
        o.append(Cc(f["x"], f["y"], L["feet"]["r"], fill="#555", opacity="0.35", stroke="#222"))
    for s in L["slots"].values():
        o.append(R(s, fill="white", stroke="#1f4e8c", stroke_width=1.5))
    for r in L["ribs"]:
        o.append(R(r, fill="#2e7d32"))
    o.append(R(L["stand_rect"], fill="#d7c4ec", stroke="#6a3d9a", opacity="0.8"))
    for x, y in L["vesa_holes"]:
        o.append(Cc(x, y, P.M4_CLEAR_D / 2, fill="white", stroke="#6a3d9a"))
    for v in L["vents"]:
        o.append(R(v, fill="white", stroke="#999"))
    for x, y in L["keyholes"]:
        o.append(Cc(x, y, P.KEYHOLE_HEAD_D / 2, fill="white", stroke="#555"))
    o.append(R(L["bay"], fill="none", stroke="#333", stroke_dasharray="3,3", stroke_width=1.3))
    for b in boards:
        bo = S._front_rect(b, (0, 0) + b.outline, boards, L["board_origin"])
        o.append(R(bo, fill="none", stroke=COL.get(b.name, "#333"), stroke_dasharray="5,3", stroke_width=1.5))
    for x, y in L["frame_screws"]:
        o.append(Cc(x, y, L["frame_boss_d"] / 2, fill="#ccc", stroke="#666")
                 + Cc(x, y, P.INSERT_HOLE_D / 2, fill="white", stroke="#666"))
    for r, h in zip(L.get("mounts", {}).get("ribs", []), L.get("mounts", {}).get("rib_h", [])):
        o.append(R(r, fill="#8d6e63" if h >= P.BOARD_RIB_H - 1e-9 else "#d7ccc8", stroke="none"))
    for _, x, y in L["board_holes"]:
        if P.HOLE_MODE == "selftap":
            o.append(Cc(x, y, P.BOSS_PRINT_D / 2, fill="#e3c26b", stroke="#8a6500"))
        else:
            o.append(hexagon(x, y, P.STANDOFF_HEX_AF, fill="#e3c26b", stroke="#8a6500"))
    t = L["touch_run"]
    if t.get("band"):
        o.append(R(t["band"], fill="#2e7d32", opacity="0.12", stroke="#2e7d32"))
    for bn, cn, pts, hw, clear in Lp.get("ffc_paths", []):
        col = "#2e7d32" if clear else "#c00"
        o.append(poly(pts, stroke=col, stroke_width=f"{2 * hw * k:.1f}", stroke_opacity="0.2", stroke_linejoin="round"))
        o.append(poly(pts, stroke=col, stroke_width=2.5, stroke_dasharray="8,4"))
    for b in boards:
        for con in (b.connectors or ()):
            r = S._front_rect(b, con.rect, boards, L["board_origin"])
            o.append(R(r, fill="#f6dd9a", stroke=COL.get(b.name, "#b8860b"), stroke_width=1.5))
            o.append(f'<text x="{X(r[0]):.0f}" y="{Y(r[3]) - 4:.0f}" font-size="10">{con.name}</text>')
            if plugs and con.kind in P.PLUGS:
                e = S.plug_envelope(L, b, con, boards)
                o.append(R((e[0], e[1], e[3], e[4]), fill="#8e44ad", opacity="0.15", stroke="#8e44ad"))
    yy = Y(y0) + 30
    for i, (col, txt) in enumerate(lines):
        o.append(f'<text x="{m}" y="{yy + i * 18:.0f}" fill="{col}" font-size="11">{txt}</text>')
    o.append("</svg>")
    (OUT / name).write_text("\n".join(o))


def side(R):
    """Side section of the full assembly through the middle of the stand
    (cut plane X = const), with the table line, as seen from +X."""
    L = R["case"]["layout"]
    xs = (L["stand_rect"][0] + L["stand_rect"][2]) / 2
    cut = Pos(xs, 0, 0) * Box(0.01, 2000, 2000)
    bb = R["assembly"].bounding_box()
    table = Edge.make_line((xs, bb.min.Y - 20, 0), (xs, bb.max.Y + 20, 0))
    e = ExportSVG(scale=2.0, margin=20, line_weight=0.3)
    e.add_layer("case", line_weight=0.35)
    e.add_layer("stand", line_color=(0.42, 0.24, 0.6), line_weight=0.5)
    e.add_layer("table", line_color=(0.47, 0.47, 0.47), line_weight=0.5)
    for p in R["assembly"].children:
        sct = p & cut
        if sct.volume <= 0:
            continue
        vis, _ = sct.project_to_viewport((xs + 1000, 0, 0), (0, 0, 1), look_at=(xs, 0, 0))
        e.add_shape(vis, layer="stand" if p.label == "stand" else "case")
    tv, _ = table.project_to_viewport((xs + 1000, 0, 0), (0, 0, 1), look_at=(xs, 0, 0))
    e.add_shape(tv, layer="table")
    e.write(OUT / "preview_side.svg")


if __name__ == "__main__":
    R = S.build_stand()
    L = R["case"]["layout"]
    plan(L, B.ENABLED_BOARDS, "preview_case_plan.svg", "Display case (core): all supported boards")
    for b, title in ((B.TAISHANPI_3M, "TaishanPi 3M"), (B.TAISHANPI_1M, "TaishanPi 1M"),
                     (B.RASPBERRY_PI_5, "Raspberry Pi 5 (DSI adapter TODO)"), (B.DRIVER_BOARD, "Driver board (placeholder)")):
        plan(L, [b], f"preview_mode_{b.name}.svg", f"Board: {title}")
    side(R)
    print("wrote previews to", OUT)
