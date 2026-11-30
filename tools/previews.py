"""Write preview drawings of the current model to out/:

  preview_case_plan.svg  - back plate, FRONT view x-ray: frame bosses, standoffs,
                           FPC slots, rib, VESA / stand footprint, FFC paths
  preview_side.svg       - section of the full assembly on the table, through the stand

    .venv/bin/python tools/previews.py
"""

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from build123d import ExportSVG, LineType  # noqa: E402

import boards as B  # noqa: E402
import params as P  # noqa: E402
import stand as S  # noqa: E402

OUT = ROOT / "out"


def plan(L):
    pr, wa, ok = S.board_connector_report(L)
    k, m = 3.6, 70
    x0, y0, x1, y1 = L["outline"]
    W, H = x1 - x0, y1 - y0

    def X(x):
        return m + (x - x0) * k

    def Y(y):
        return 70 + m + (y1 - y) * k

    def at(kw):
        return " ".join(f'{q.replace("_", "-")}="{v}"' for q, v in kw.items())

    def R(r, **kw):
        a, b, c, d = r
        return f'<rect x="{X(a):.1f}" y="{Y(d):.1f}" width="{(c - a) * k:.1f}" height="{(d - b) * k:.1f}" {at(kw)}/>'

    def C(x, y, r, **kw):
        return f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="{r * k:.1f}" {at(kw)}/>'

    def hexagon(x, y, af, **kw):
        rc = af / math.sqrt(3)
        pts = " ".join(f"{X(x + rc * math.cos(math.radians(a))):.1f},{Y(y + rc * math.sin(math.radians(a))):.1f}"
                       for a in range(0, 360, 60))
        return f'<polygon points="{pts}" {at(kw)}/>'

    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W * k + 2 * m + 20:.0f}" height="{H * k + 2 * m + 170:.0f}" '
         'font-family="Helvetica,Arial,sans-serif" font-size="13"><rect width="100%" height="100%" fill="white"/>',
         f'<text x="{m}" y="32" font-size="18" font-weight="bold">Back plate, FRONT view (x-ray)</text>',
         f'<text x="{m}" y="54" fill="#555">Grey = frame insert bosses. Gold hex = M2.5 standoffs. Blue = FPC slots + '
         'collars. Purple = stand footprint + VESA holes. Green band = FFC path. Red/orange dashed = frame/back split.</text>',
         R((x0, y0, x1, y1), fill="#eef1f5", stroke="#222", stroke_width=1.5, rx=L["outline_r"] * k),
         R(L["pocket_lcm"], fill="none", stroke="#999", stroke_dasharray="6,3")]
    for c in L["collars"].values():
        o.append(R(c, fill="#bcd3ee", stroke="#4a7fb5", rx=(L["collar_w"] + P.FPC_MIN_BEND_R) * k))
    for s in L["slots"].values():
        o.append(R(s, fill="white", stroke="#1f4e8c", stroke_width=1.5, rx=P.FPC_MIN_BEND_R * k))
    for r in L["ribs"]:
        o.append(R(r, fill="#2e7d32"))
    if L["stand_rect"]:
        o.append(R(L["stand_rect"], fill="#d7c4ec", stroke="#6a3d9a", opacity="0.8"))
        for x, y in L["vesa_holes"]:
            o.append(C(x, y, P.SCREW_CLEAR_D / 2, fill="white", stroke="#6a3d9a"))
    for sx, col in ((L["split_frame"], "#d00"), (L["split_back"], "#e67e22")):
        o.append(f'<line x1="{X(sx):.1f}" y1="{Y(y1) - 10:.1f}" x2="{X(sx):.1f}" y2="{Y(y0) + 10:.1f}" '
                 f'stroke="{col}" stroke-width="1.5" stroke-dasharray="10,5"/>')
    for b in B.ENABLED_BOARDS:
        bo = S._front_rect(b, (0, 0) + b.outline, B.ENABLED_BOARDS, L["board_origin"])
        o.append(R(bo, fill="none", stroke="#1f77b4", stroke_dasharray="3,3", stroke_width=1.3))
    for x, y in L["frame_screws"]:
        o.append(C(x, y, L["frame_boss_d"] / 2, fill="#ccc", stroke="#666")
                 + C(x, y, P.INSERT_HOLE_D / 2, fill="white", stroke="#666"))
    for name, cn, pts, hw, clear in L.get("ffc_paths", []):
        col = "#2e7d32" if clear else "#c00"
        poly = " ".join(f"{X(px):.1f},{Y(py):.1f}" for px, py in pts)
        o.append(f'<polyline points="{poly}" fill="none" stroke="{col}" stroke-width="{2 * hw * k:.1f}" '
                 f'stroke-opacity="0.2" stroke-linejoin="round"/>'
                 f'<polyline points="{poly}" fill="none" stroke="{col}" stroke-width="2.5" stroke-dasharray="8,4"/>')
    for b in B.ENABLED_BOARDS:
        for con in (b.connectors or ()):
            r = S._front_rect(b, con.rect, B.ENABLED_BOARDS, L["board_origin"])
            o.append(R(r, fill="#f6dd9a", stroke="#b8860b", stroke_width=2))
            o.append(f'<text x="{X(r[0]):.0f}" y="{Y(r[3]) - 6:.0f}" font-weight="bold">{con.name} {con.kind}</text>')
    for b, x, y in L["board_holes"]:
        o.append(hexagon(x, y, P.STANDOFF_HEX_AF, fill="#e3c26b", stroke="#8a6500")
                 + C(x, y, P.SCREW_CLEAR_D / 2, fill="white", stroke="#8a6500"))
    yy = Y(y0) + 40
    lines = ([("#c00", "FAILED  " + p) for p in pr] + [("#2e7d32", "OK      " + p) for p in ok]
             + [("#b8860b", "WARNING " + p) for p in wa])
    for i, (col, t) in enumerate(lines):
        o.append(f'<text x="{m}" y="{yy + i * 20:.0f}" fill="{col}" font-size="12">{t}</text>')
    o.append("</svg>")
    (OUT / "preview_case_plan.svg").write_text("\n".join(o))


def side(R):
    """Side section of the full assembly through the middle of the stand
    (cut plane X = const), with the table line, as seen from +X."""
    from build123d import Box, Edge, Pos

    L = R["case"]["layout"]
    xs = (L["stand_rect"][0] + L["stand_rect"][2]) / 2
    cut = Pos(xs, 0, 0) * Box(0.01, 2000, 2000)
    parts = [c for c in R["assembly"].children]
    secs = [p & cut for p in parts]
    bb = R["assembly"].bounding_box()
    table = Edge.make_line((xs, bb.min.Y - 20, 0), (xs, bb.max.Y + 20, 0))
    e = ExportSVG(scale=2.0, margin=20, line_weight=0.3)
    e.add_layer("case", line_weight=0.35)
    e.add_layer("stand", line_color=(106, 61, 154), line_weight=0.5)
    e.add_layer("table", line_color=(120, 120, 120), line_weight=0.5)
    for p, sct in zip(parts, secs):
        if sct.volume <= 0:
            continue
        vis, _ = sct.project_to_viewport((xs + 1000, 0, 0), (0, 0, 1), look_at=(xs, 0, 0))
        e.add_shape(vis, layer="stand" if p.label == "stand" else "case")
    tv, _ = table.project_to_viewport((xs + 1000, 0, 0), (0, 0, 1), look_at=(xs, 0, 0))
    e.add_shape(tv, layer="table")
    e.write(OUT / "preview_side.svg")


if __name__ == "__main__":
    L = S.case_layout()
    S.board_connector_report(L)
    plan(L)
    side(S.build_stand())
    print("wrote", OUT / "preview_case_plan.svg", "and", OUT / "preview_side.svg")
