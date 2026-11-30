"""Write preview drawings of the current model to out/:

  preview_case_plan.svg       - back plate, FRONT view x-ray, all supported boards, optional PoE cradle
  preview_mode_devboard.svg   - mode 1, dev board (TaishanPi 3M): FFCs, camera FFC, wake lead
  preview_mode_driver.svg     - mode 2, portable monitor (driver board): FFCs, plugs, wake -> BL_EN
  preview_side.svg            - section of the full assembly on the table, through the stand
  preview_clip_<variant>.svg  - top module clip variants (front view + side view)

    .venv/bin/python tools/previews.py
"""

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from build123d import Box, Edge, ExportSVG, LineType, Pos  # noqa: E402

import boards as B  # noqa: E402
import params as P  # noqa: E402
import poe_mount as PM  # noqa: E402
import sensor_pod as SP  # noqa: E402
import stand as S  # noqa: E402
import top_clip as TC  # noqa: E402

OUT = ROOT / "out"
COL = {"taishanpi_3m": "#1f77b4", "raspberry_pi": "#c0392b", "driver_board": "#8e44ad"}


def plan(L, T, boards, name, title, camera=True, plugs=True, poe=False):
    Lp = dict(L)
    Lp.pop("ffc_paths", None)
    pr, wa, ok = S.board_connector_report(Lp, boards)
    k, m = 3.4, 60
    x0, y0, x1, y1 = L["outline"]
    top = 40.0  # room above the case for the top clip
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

    wp, ww, wo = SP.wake_routes(L, T, boards)
    pp, pw, po = [], [], []
    if poe:  # optional PoE splitter cradle (drawn whether or not POE_MOUNT_ENABLED is set)
        M = PM.mount_layout(L)
        pp, pw, po = PM.usbc_routes(Lp, M, boards)
    lines = ([("#c00", "FAILED  " + p) for p in pr] + [("#2e7d32", "OK      " + p) for p in ok]
             + [("#b8860b", "WARNING " + p) for p in wa]
             + [("#c00", "FAILED  wake " + p) for p in wp] + [("#e67e22", "OK      wake " + p) for p in wo]
             + [("#b8860b", "WARNING " + p) for p in ww
                if "WAKE_GPIO" not in p or any(c.kind == "header40" for b in boards for c in (b.connectors or ()))]
             + [("#c00", "FAILED  PoE USB-C " + p) for p in pp] + [("#00838f", "OK      PoE USB-C " + p) for p in po]
             + [("#b8860b", "WARNING PoE " + p) for p in pw])
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{max(W * k + 2 * m + 200, 1700):.0f}" height="{H * k + 110 + 18 * len(lines):.0f}" '
         'font-family="Helvetica,Arial,sans-serif" font-size="13"><rect width="100%" height="100%" fill="white"/>',
         f'<text x="{m}" y="28" font-size="18" font-weight="bold">{title}</text>',
         f'<text x="{m}" y="50" fill="#555" font-size="11">FRONT view x-ray. Grey = frame bosses, gold hex = M2.5 '
         'standoffs, blue = FFC slots + collars, purple = stand / VESA 75 (M4), green = FFC paths, '
         'orange = wake lead, tan = board tray (dashed: its openings), dark discs = feet, dashed boxes above = top clip spans'
         + (', teal = optional PoE splitter cradle + USB-C cable, dashed teal = RJ45 plug space' if poe else '')
         + '.</text>',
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
    for _, x, y in L["board_holes"]:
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
    yc = y1 + P.CLIP_GAP
    for v, col, h in (("camera_only", "#555", 28), ("sensors_only", "#999", 22)):
        a, b_ = T["spans"][v]
        o.append(R((a, yc, b_, yc + h), fill="none", stroke=col, stroke_dasharray="6,3"))
        o.append(f'<text x="{X(a) + 3:.0f}" y="{Y(yc + h) - 4:.0f}" font-size="11" fill="{col}">top_clip_{v}</text>')
    if camera:
        for bname, best in T["boards"].items():
            if bname in [b.name for b in boards] and best:
                con, pc, pa, hw, hop = best[0]
                o.append(poly([pc, pa, (T["cam_x"], y1)], stroke="#c27c0e", stroke_width=2.5, stroke_dasharray="3,3"))
                o.append(f'<text x="{X(T["cam_x"]) + 4:.0f}" y="{Y(y1) + 14:.0f}" font-size="11" '
                         f'fill="#c27c0e">camera FFC ({P.CAM_FPC_LEN:g} mm)</text>')
    # wake lead, sensors_only pod: along the top edge, then down to the target
    a, b_ = T["spans"]["sensors_only"]
    pod_x0 = b_ - P.WALL - P.POD_OUTLINE[0]
    ex = pod_x0 + SP.pod_layout()["slots"]["mcu"][1] - 3.5
    for b in boards:
        for c in (b.connectors or ()):
            if c.kind in ("header40", "bl_en"):
                tx, ty = S.bay_map(L["board_origin"], (c.rect[0] + c.rect[2]) / 2, (c.rect[1] + c.rect[3]) / 2)
                o.append(poly([(ex, y1 + 2), (ex, y1 - 2), (tx, y1 - 2), (tx, ty)], stroke="#e67e22", stroke_width=2))
    if poe:
        o.append(R(M["footprint"], fill="#b2ebf2", stroke="#00838f", stroke_width=1.3))
        o.append(R(M["body"], fill="none", stroke="#006064", stroke_dasharray="4,2"))
        for r_ in (M["rj45"], M["exit"]):
            o.append(R((r_[0], r_[1], r_[3], r_[4]), fill="none", stroke="#00838f", stroke_dasharray="5,3"))
        for x, y in M["screws"]:
            o.append(Cc(x, y, P.INSERT_HOLE_D / 2, fill="white", stroke="#006064"))
        for yt in M["tunnels"]:
            o.append(R((M["footprint"][0], yt - M["tie_slot"][0] / 2, M["footprint"][2], yt + M["tie_slot"][0] / 2),
                       fill="#006064", opacity="0.25"))
        b_ = M["footprint"]
        o.append(f'<text x="{X(b_[0]) + 3:.0f}" y="{Y(b_[3]) - 4:.0f}" font-size="11" fill="#00838f">PoE splitter '
                 '(RJ45 down)</text>')
        for bn, cn, pts, length, clear in M.get("routes", []):
            o.append(poly(pts, stroke="#00838f" if clear else "#c00", stroke_width=f"{P.POE_USBC_CABLE_D * k:.1f}",
                          stroke_opacity="0.5", stroke_linejoin="round"))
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


def clip_views(L, T):
    """Each top clip variant: isometric view (from front / above / right)
    and, to its right, the view along X (from +X). Hidden lines dotted."""
    for v in P.TOP_CLIP_VARIANTS:
        part = TC.build_clip(L, T, v)
        bb = part.bounding_box()
        c = bb.center()
        e = ExportSVG(scale=4.0, margin=10, line_weight=0.3)
        e.add_layer("vis", line_weight=0.4)
        e.add_layer("hid", line_type=LineType.ISO_DOT, line_weight=0.15)
        fv, fh = part.project_to_viewport((c.X + 600, c.Y + 600, c.Z + 800), (0, 1, 0), look_at=(c.X, c.Y, c.Z))
        sv, sh = part.project_to_viewport((c.X + 1000, c.Y, c.Z), (0, 1, 0), look_at=(c.X, c.Y, c.Z))
        dx = bb.size.X * 0.6 + bb.size.Z + 20
        e.add_shape(fv, layer="vis")
        e.add_shape(fh, layer="hid")
        e.add_shape([Pos(dx, 0, 0) * s for s in sv], layer="vis")
        e.add_shape([Pos(dx, 0, 0) * s for s in sh], layer="hid")
        e.write(OUT / f"preview_clip_{v}.svg")


if __name__ == "__main__":
    R = S.build_stand()
    L = R["case"]["layout"]
    T = TC.clip_layout(L)
    plan(L, T, B.ENABLED_BOARDS, "preview_case_plan.svg", "Display case: all supported boards", poe=True)
    plan(L, T, [B.TAISHANPI_3M], "preview_mode_devboard.svg", "Mode 1: development board (TaishanPi 3M)",
         plugs=False)
    plan(L, T, [B.DRIVER_BOARD], "preview_mode_driver.svg", "Mode 2: portable monitor (driver board)",
         camera=False)
    clip_views(L, T)
    side(R)
    print("wrote previews to", OUT)
