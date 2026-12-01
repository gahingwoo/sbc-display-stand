"""Interactive 3D preview: out/viewer/index.html + GLB models, from the real model.

    .venv/bin/python tools/build_viewer.py            # everything
    python3 -m http.server -d out/viewer              # then open http://localhost:8000/

What it does
  1. Builds the case with src/stand.py (build_display_case + build_stand) and
     takes every part in WORLD coordinates (build_stand()["to_world"]).
  2. Boards are placed with the project's own transform: board coords ->
     stand.bay_map() (board_origin) -> z = -(PLATE_T + STANDOFF_H) -> to_world.
     The TaishanPi 1M uses boards.TAISHANPI_1M (boards.in_bay) and its own
     standoff set from L["board_holes"]. All of it is asserted below.
  3. Writes one GLB per group with build123d's export_gltf (one named mesh
     per part), then packs it with gltfpack (meshopt compression, optional
     simplification).
  4. Writes index.html from tools/viewer_template.html with a manifest
     (labels, materials, explode vectors, sources, the screen's corners and
     the annotation points, all computed from the layout).
  5. Checks the stand's mesh in the GLB against the build123d solid
     (triangles, bounding box, volume, cross-section).

    --finish white        the frame colour the page opens with (default dark)
    --screenshots         out/viewer/screenshots/*.png, with checks
    --renders             out/viewer/renders/*.png: four 1920 px stills
    --lang en             page language of the screenshots / stills (default zh;
                          the page itself follows ?lang=, localStorage, the browser)

Board models
  raspberry_pi_5
                REAL: Raspberry Pi Ltd's own STEP file (MIT licence, see
                PI5_STEP below). Kept OUTSIDE the repo; never commit it.
  taishanpi_3m, taishanpi_1m
                SIMPLIFIED: the LCEDA Pro projects (.epru) hold no 3D bodies
                (only uuids into the online library), so: board outline and
                holes as in boards.py + one envelope box per PCB COMPONENT
                (position, layer, angle, footprint "component shape" outline).
                Heights: boards.py connector heights, the 3D model's size in
                the device attributes, "H1.1" in the package name, else an
                ASSUMED height per package class (counted in the manifest).
                Placement rule (place_rule): footprint coords relative to the
                footprint's CANVAS origin; top parts rotated by `angle`, bottom
                parts mirrored in y first. It is tested on the copper (every
                pad against the track ends / vias of its net) and drawn to
                out/viewer/screenshots/overlay_<board>.png.
  driver_board  PLACEHOLDER: not designed yet; boards.DRIVER_BOARD outline +
                connector envelopes.
  A board whose reference file is missing falls back to a placeholder.

Needs: build123d (requirements.txt), pygltflib (comes with build123d), and
gltfpack (on PATH, or through `npx -y gltfpack@GLTFPACK_VERSION`).
"""

import argparse
import base64
import collections
import hashlib
import io
import importlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import numpy as np  # noqa: E402
import pygltflib  # noqa: E402
from build123d import (Align, Box, Color, Compound, Cylinder, Location, Pos, RegularPolygon, Rot, Solid,  # noqa: E402
                       export_gltf, extrude)

import boards as B  # noqa: E402
import params as P  # noqa: E402
import stand as S  # noqa: E402
from lceda_board import records  # noqa: E402

OUT = ROOT / "out" / "viewer"
TEMPLATE = Path(__file__).with_name("viewer_template.html")
REF = Path.home() / "sbc-display-stand-ref"  # reference data, outside the repo

# Official Raspberry Pi 5 STEP ("STEP file" on the Pi 5 product information
# page, pip.raspberrypi.com). Downloaded 2026-11-30; MIT licence (LICENSE.txt
# in the zip, Copyright (c) 2026 Raspberry Pi Ltd). NOT in the repo.

PI5_STEP = {
    "url": "https://datasheets.raspberrypi.com/rpi5/RaspberryPi5-step.zip",
    "redirects_to": "https://pip.raspberrypi.com/documents/RP-010083-CA-RaspberryPi5-step.zip",
    "zip": "RaspberryPi5-step.zip",
    "zip_sha256": "6841637b4cfa97637bf34b529bfe896f24d9634b2c40b57a156781f55d88f06f",
    "file": "rpi-5b_no_graphics.step",
    "sha256": "78164070c1cc7ab854382950d2e85926c6e35432f1e5a146b733397a7c6afb44",
    "path": REF / "rpi5" / "step" / "rpi-5b_no_graphics.step",
    "licence": "MIT, Copyright (c) 2026 Raspberry Pi Ltd",
}
LCEDA = {  # vendor PCB projects (see src/boards.py for their provenance)
    "taishanpi_3m": (REF / "taishanpi_3m", B.TAISHANPI_3M),
    "taishanpi_1m": (REF / "taishanpi_1m", B.TAISHANPI_1M_NATIVE),
}

GLTFPACK_VERSION = "1.3.0"
THREE_VERSION = "0.180.0"
PF_VERSION = "6.1.0"  # @patternfly/patternfly (CSS only)
LIN_DEFL, ANG_DEFL = 0.05, 0.3  # tessellation (mm, rad)
PI_TRIS = 140_000  # triangle budget of the Pi 5 model after simplification
FPC_T = 0.15  # ASSUMED: drawn thickness of the panel's FPC tails (visual only)
# The DSI cable as shown (owner's spec of the stock cable): 31P, 0.3 mm pitch, 9.6 wide, 0.15 thick, 150 mm long.
DSI_FFC = dict(pins=31, pitch=0.3, width=9.6, t=0.15, stock_len=150.0)
TOUCH_EXT_T = 0.15  # ASSUMED: drawn thickness of the 6P FFC extension (visual only)
TOUCH_ADAPTER_DRAWN = (12.0, 8.0, 1.6)  # ASSUMED, a mark only: params.TOUCH_ADAPTER_SIZE is still TODO
FRAME_FINISH = "dark"  # the frame colour the page opens with: "dark" or "white" (--finish; a switch on the page)
FINISHES = {  # base colours of the printed case parts per finish (sRGB 0..1); the back plate a little lighter
    "dark": {"petg_frame": (0.105, 0.11, 0.115), "petg_back": (0.19, 0.195, 0.205), "petg": (0.15, 0.155, 0.165),
             "petg_stand": (0.105, 0.11, 0.115)},
    "white": {"petg_frame": (0.86, 0.86, 0.84), "petg_back": (0.90, 0.90, 0.89), "petg": (0.88, 0.88, 0.865),
              "petg_stand": (0.86, 0.86, 0.84)},
}
RENDER_SIZE = (1920, 1280)
RENDER_BACKGROUND = "#f4f5f7"  # plain light backdrop of the stills
MIL = 0.0254

# Material classes: base colour (sRGB 0..1), metalness, roughness, extras.
FPC_BLUE = (0.16, 0.42, 0.78)  # every flex cable (panel FPC tails, DSI FFC, touch FFC): amber read as the brass
CATS = {
    "petg": dict(color=FINISHES[FRAME_FINISH]["petg"], metalness=0.0, roughness=0.9, zh="PETG 打印件", en="PETG print"),
    "petg_frame": dict(color=FINISHES[FRAME_FINISH]["petg_frame"], metalness=0.0, roughness=0.92, zh="PETG 打印件", en="PETG print"),
    "petg_back": dict(color=FINISHES[FRAME_FINISH]["petg_back"], metalness=0.0, roughness=0.9, zh="PETG 打印件", en="PETG print"),
    "petg_stand": dict(color=FINISHES[FRAME_FINISH]["petg_stand"], metalness=0.0, roughness=0.92,
                       zh="PETG 打印件", en="PETG print"),  # same matte PETG as the case
    "ffc": dict(color=FPC_BLUE, metalness=0.0, roughness=0.45, zh="FFC 排线", en="FFC cable"),
    "petg_addon": dict(color=(0.52, 0.50, 0.44), metalness=0.0, roughness=0.85, zh="PETG 可选件", en="PETG add-on"),
    # glass: a soft, blurred sheen only (a sharp clear coat mirrored the studio as a bright band)
    "glass": dict(color=(0.015, 0.015, 0.02), metalness=0.0, roughness=0.45, clearcoat=0.25, zh="玻璃", en="glass"),
    "screen": dict(color=(0.03, 0.05, 0.09), metalness=0.0, roughness=0.45, clearcoat=0.2, zh="显示区", en="active area"),
    "sensor": dict(color=(0.10, 0.12, 0.14), metalness=0.0, roughness=0.5, clearcoat=0.15, zh="触摸 sensor", en="touch sensor"),
    "lcm": dict(color=(0.62, 0.64, 0.66), metalness=0.85, roughness=0.4, zh="LCM 背板", en="LCM back"),
    "fpc": dict(color=FPC_BLUE, metalness=0.0, roughness=0.5,
                zh="FPC", en="FPC"),
    "brass": dict(color=(0.83, 0.66, 0.28), metalness=1.0, roughness=0.24, zh="黄铜", en="brass"),
    "pcb": dict(color=(0.05, 0.33, 0.14), metalness=0.0, roughness=0.55, zh="PCB", en="PCB"),
    "pcb_placeholder": dict(color=(0.16, 0.30, 0.42), metalness=0.0, roughness=0.6, zh="占位 PCB", en="placeholder PCB"),
    "conn_metal": dict(color=(0.75, 0.76, 0.78), metalness=0.95, roughness=0.3, zh="金属外壳连接器", en="metal-shell connector"),
    "conn_black": dict(color=(0.05, 0.05, 0.055), metalness=0.0, roughness=0.5, zh="塑料连接器", en="plastic connector"),
    "conn_fpc": dict(color=(0.82, 0.78, 0.68), metalness=0.0, roughness=0.6, zh="FPC 座", en="FPC connector"),
    "chip": dict(color=(0.04, 0.04, 0.045), metalness=0.0, roughness=0.4, zh="芯片", en="IC"),
    "inductor": dict(color=(0.20, 0.20, 0.21), metalness=0.2, roughness=0.6, zh="电感", en="inductor"),
    "cap": dict(color=(0.62, 0.50, 0.36), metalness=0.0, roughness=0.6, zh="电容", en="capacitor"),
    "res": dict(color=(0.08, 0.08, 0.09), metalness=0.0, roughness=0.6, zh="电阻", en="resistor"),
    "crystal": dict(color=(0.78, 0.76, 0.70), metalness=0.9, roughness=0.35, zh="晶振", en="crystal"),
    "led": dict(color=(0.90, 0.88, 0.70), metalness=0.0, roughness=0.4, zh="LED", en="LED"),
    "splitter": dict(color=(0.86, 0.86, 0.84), metalness=0.0, roughness=0.5, zh="外购件（包络）", en="bought-in part (envelope)"),
}


def bi(zh, en):
    """A page text in both languages: the page picks one ({zh, en})."""
    return {"zh": zh, "en": en}


# Chinese words in vendor component titles (LCEDA projects) -> English, for the English page
TITLE_EN = {"调试排针": " debug header", "排针": " pin header", "测试点": " test point"}


def title_en(title):
    for zh, en in TITLE_EN.items():
        title = title.replace(zh, en)
    return re.sub(r"\s+", " ", title).strip()


# ---------------------------------------------------------------------------
# Optional modules: ONE place that knows where they live. They are moving
# from src/ to addons/<name>/ (each with its own params file); the adapter
# tries the new place first, then src/. A module that fails to import or to
# build is skipped with one line.
# ---------------------------------------------------------------------------
ADDON_MODULES = {  # key: (directory under the repo root, module, its params module)
    "poe_mount": ("addons/poe-mount", "poe_mount", "poe_params"),
}


def load_addons():
    """{key: module} for every optional module that imports."""
    mods = {}
    for key, (folder, name, _) in ADDON_MODULES.items():
        d = ROOT / folder
        if d.is_dir() and str(d) not in sys.path:
            sys.path.insert(0, str(d))
        try:
            mods[key] = importlib.import_module(name)
        except Exception as e:  # noqa: BLE001  (any failure = skip this addon)
            print(f"  addon {key}: skipped, import failed ({type(e).__name__}: {e})")
    return mods


def addon_parts(mods, C):
    """{key: [(id, zh label, cat, part in DISPLAY coords, explode)]}. Mirrors
    the add-on's own export script (addons/poe-mount/export.py)."""
    L = C["layout"]
    out = {}

    def attempt(key, fn):
        if key not in mods:
            return
        try:
            out[key] = fn()
        except Exception as e:  # noqa: BLE001
            print(f"  addon {key}: skipped, build failed ({type(e).__name__}: {e})")

    def poe():
        PM = mods["poe_mount"]
        M = PM.mount_layout(L)
        return [("poe_mount", bi("PoE 分离器托架（可选）", "PoE splitter bracket (optional)"), "petg_addon",
                 PM.build_mount(M), (0, 0, -55)),
                ("poe_splitter", bi("PoE 分离器（外购件包络，尺寸 ASSUMED）",
                                    "PoE splitter (bought-in part, envelope; size ASSUMED)"), "splitter",
                 PM.splitter_dummy(M), (0, 0, -95))]

    attempt("poe_mount", poe)
    return out


# ---------------------------------------------------------------------------
# Transforms
# ---------------------------------------------------------------------------
def loc(R, t):
    """build123d Location from a 3x3 rotation and a translation."""
    from OCP.gp import gp_Trsf
    tr = gp_Trsf()
    tr.SetValues(R[0][0], R[0][1], R[0][2], t[0], R[1][0], R[1][1], R[1][2], t[1],
                 R[2][0], R[2][1], R[2][2], t[2])
    return Location(tr)


def mat(location):
    """4x4 numpy matrix of a build123d Location."""
    tr = location.wrapped.Transformation()
    M = np.eye(4)
    for i in range(3):
        for j in range(4):
            M[i, j] = tr.Value(i + 1, j + 1)
    return M


# Raspberry Pi 5 in v1: through the driver board (HDMI -> DSI), not its own DSI port (DECISIONS 91, 92).
# Shown next to the board buttons when the Pi 5 is picked. No panel figures: the spec is private.
PI5_ALERT = bi("需配驱动板。屏为裸模组，不带背光驱动，背光需外部恒流驱动；树莓派 5 的 DSI 口不提供背光供电和复位，"
               "所以 v1 需配驱动板（HDMI 接入）。",
               "Needs the driver board. The panel is a bare module without a backlight driver: the backlight needs an "
               "external constant-current driver. The Raspberry Pi 5's DSI port provides neither backlight supply nor "
               "reset, so in v1 the Pi needs the driver board (over HDMI).")


def build_commit():
    """HEAD's short hash, "+dirty" with uncommitted changes in tracked files.
    The page puts it on every asset URL (?v=) so a deploy is never served
    from the browser cache; build_downloads checks it matches its stamp."""
    import subprocess
    try:
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], text=True).strip()
        dirty = subprocess.check_output(["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=no"],
                                        text=True).strip()
    except Exception:  # noqa: BLE001
        return "dev"
    return head + ("+dirty" if dirty else "")


def bay_to_display(L):
    """Board (bay) coords, z = 0 the board's bottom face, +z its top side ->
    display coords. X/Y are stand.bay_map(); the board's bottom is STANDOFF_H
    above the back plate's outer face. Asserted against bay_map."""
    o = L["board_origin"]
    R = [[0, -1, 0], [-1, 0, 0], [0, 0, -1]]
    t = (o["x0"] + P.BAY_H, o["y0"] + P.BAY_W, -(P.PLATE_T + P.STANDOFF_H))
    M = loc(R, t)
    A = mat(M)
    assert abs(np.linalg.det(A[:3, :3]) - 1) < 1e-9, "bay_to_display must be a proper rotation"
    for bx, by in ((0, 0), (P.BAY_W, 0), (12.3, 45.6)):
        fx, fy = S.bay_map(o, bx, by)
        q = A @ np.array([bx, by, 0, 1])
        assert abs(q[0] - fx) < 1e-9 and abs(q[1] - fy) < 1e-9, "bay_to_display != stand.bay_map"
        assert abs(q[2] + P.PLATE_T + P.STANDOFF_H) < 1e-9
    return M


def native_1m_to_bay():
    """TaishanPi 1M native board coords -> bay coords, = boards.in_bay():
    (u, v) -> (dx + Lv - v, dy + u). Asserted against boards.TAISHANPI_1M."""
    dx, dy = P.TSPI1M_BAY_OFFSET
    lv = B.TAISHANPI_1M_NATIVE.outline[1]
    M = loc([[0, -1, 0], [1, 0, 0], [0, 0, 1]], (dx + lv, dy, 0))
    A = mat(M)
    for (u, v), (x, y) in zip(B.TAISHANPI_1M_NATIVE.holes, B.TAISHANPI_1M.holes):
        q = A @ np.array([u, v, 0, 1])
        assert abs(q[0] - x) < 1e-9 and abs(q[1] - y) < 1e-9, "native_1m_to_bay != boards.in_bay"
    return M


def check_board_holes(L, board, D):
    """The board's holes, through D (bay -> display), land on the standoffs
    fitted for it (stand.mounts_for)."""
    A = mat(D)
    got = sorted((round(float((A @ np.array([x, y, 0, 1]))[0]), 6), round(float((A @ np.array([x, y, 0, 1]))[1]), 6))
                 for x, y in board.holes)
    want = sorted((round(x, 6), round(y, 6)) for x, y in S.mounts_for(L, board))
    assert np.allclose(got, want, atol=1e-6), f"{board.name}: holes {got} != standoffs {want}"


# ---------------------------------------------------------------------------
# Small geometry helpers (board coords, mm)
# ---------------------------------------------------------------------------
def tint(part, pid, cat):
    part.label = pid
    part.color = Color(*CATS[cat]["color"])
    return part


def pcb_solid(rect, r, holes, hole_d):
    x0, y0, x1, y1 = rect
    s = S._rbox(x0, y0, x1, y1, r, 0, P.PCB_T) if r > 0 else S._box(x0, y0, x1, y1, 0, P.PCB_T)
    for x, y in holes:
        s -= Pos(x, y, P.PCB_T / 2) * Cylinder(hole_d / 2, P.PCB_T * 3)
    return s


def comp_box(cx, cy, w, h, ang, height, side):
    """Envelope box on the board: centre, size, rotation, height above the
    board face of `side` ("top": +z from PCB_T, "bottom": -z from 0)."""
    z = P.PCB_T + height / 2 if side == "top" else -height / 2
    return Pos(cx, cy, z) * Rot(0, 0, ang) * Box(w, h, height)


def merged(solids):
    """Many solids as ONE shape (one mesh / one node in the GLB)."""
    return Compound([s for p in solids for s in p.solids()])


def standoffs(L, positions):
    """The board cover's posts for one hole set (display coords): printed
    with the lid, from its underside down to the board screws' heads (the
    bosses and the lid's pillars are printed on the back plate, in the core
    model). None without a cover."""
    if not L.get("cover"):
        return None, P.STANDOFF_H
    zu = L["cover"]["z"]["lid_under"]
    h = L["cover"]["post_h"]
    out = [Pos(x, y, zu) * Cylinder(P.LID_POST_D / 2, h, align=(Align.CENTER, Align.CENTER, Align.MIN))
           for x, y in positions]
    return merged(out), P.STANDOFF_H


# ---------------------------------------------------------------------------
# Placeholder board: boards.py outline + connector envelopes (bay coords)
# ---------------------------------------------------------------------------
CON_KIND = {  # boards.Connector.kind -> ({zh, en}, cat, ASSUMED height when the connector has none)
    "dsi": (bi("DSI 屏线座 31P", "DSI connector, 31P"), "conn_fpc", 1.0),
    "touch": (bi("触摸座 6P", "touch connector, 6P"), "conn_fpc", 2.0),
    "csi": (bi("CSI 摄像头座", "CSI camera connector"), "conn_fpc", 2.0),
    "exp39": (bi("扩展座 39P", "expansion connector, 39P"), "conn_fpc", 1.0),
    "usb_c": (bi("USB-C", "USB-C"), "conn_metal", 3.2), "mini_hdmi": (bi("mini HDMI", "mini HDMI"), "conn_metal", 3.4),
    "header40": (bi("40 针排针", "40-pin header"), "conn_black", 8.5),
    "bl_en": (bi("BL_EN 焊盘", "BL_EN pad"), "brass", 0.1),
}


def placeholder_board(board, prefix, name, note):
    """name, note: {zh, en}."""
    rect = board.body or (0, 0, *board.outline)
    parts = [(f"{prefix}_pcb", bi(f"{name['zh']} PCB（{note['zh']}，外形/孔位来自 boards.py）",
                                  f"{name['en']} PCB ({note['en']}; outline and holes from boards.py)"),
              "pcb_placeholder", pcb_solid(rect, 0, board.holes, board.pcb_hole_d))]
    for c in board.connectors or ():
        kind, cat, h0 = CON_KIND.get(c.kind, (bi(c.kind, c.kind), "conn_black", 1.0))
        x0, y0, x1, y1 = c.rect
        h = c.height if c.height is not None else h0
        box = comp_box((x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0, 0, h, c.side)
        parts.append((f"{prefix}_{c.name}", bi(f"{c.name} · {kind['zh']}（{note['zh']}）",
                                               f"{c.name} · {kind['en']} ({note['en']})"), cat, box))
    return parts


# ---------------------------------------------------------------------------
# TaishanPi: envelope model from the LCEDA Pro PCB (native board coords)
# ---------------------------------------------------------------------------
def _path_points(path):
    """Points of an LCEDA POLY path: [x, y, "L", x, y, ..., "ARC", angle, x, y],
    ["R", x, y_top, w, h, rot, r], ["CIRCLE", cx, cy, r]."""
    if path and isinstance(path[0], list):
        return [q for p in path for q in _path_points(p)]
    if path and path[0] == "R":
        _, x, y, w, h = path[:5]
        return [(x, y - h), (x + w, y)]
    if path and path[0] == "CIRCLE":
        _, cx, cy, r = path[:4]
        return [(cx - r, cy - r), (cx + r, cy + r)]
    nums, skip = [], False
    for v in path:
        if isinstance(v, str):
            skip = v in ("ARC", "CARC")  # next number is the arc angle
        elif skip:
            skip = False
        else:
            nums.append(v)
    return list(zip(nums[0::2], nums[1::2]))


def _epru_text(folder):
    for f in sorted(folder.glob("*.epru")):
        return f, f.read_text(encoding="utf-8")
    for f in sorted(folder.glob("*.epro2")):
        z = zipfile.ZipFile(f)
        e = next(i for i in z.infolist() if i.filename.endswith(".epru"))
        return f, z.read(e).decode("utf-8")
    return None, None


# ASSUMED heights (mm) by package class, used only when neither boards.py,
# the device's 3D model size nor the package name gives one. First match wins.
ASSUMED_H = [
    (r"RJ45", 13.5), (r"USB-A", 7.0), (r"HDMI", 6.0), (r"USB-C|TYPE-C", 3.2), (r"AUDIO", 5.0),
    (r"^TF-|CARD", 1.9), (r"PCI-", 5.2), (r"HDR|排针", 8.5), (r"FPC|AFC", 2.0), (r"CONN", 4.0), (r"MIC", 2.0),
    (r"IPEX", 1.3), (r"SW-|^SW", 2.5), (r"CRYSTAL|OSC", 0.8), (r"IND", 2.0), (r"SOT|SOP|TSOT", 1.1),
    (r"QFN|DFN|MLP", 0.8), (r"BGA|CSP|LPDDR|RK3|rk8|FBGA", 1.2), (r"LQFP", 1.4), (r"LED", 0.6),
    (r"0201", 0.3), (r"0402", 0.5), (r"0603", 0.8), (r"0805", 1.25), (r"1206|1812", 1.6),
]


def _classify(des, title):
    t = (title or "").upper()
    if re.search(r"RJ45|USB|HDMI|^TF-|CARD|AUDIO|IPEX|SW-|^SW", t) or des.startswith("SW"):
        return "conn_metal"
    if re.search(r"FPC|AFC", t):
        return "conn_fpc"
    if re.search(r"HDR|CONN|PCI-|排针|MIC", t) or re.match(r"(CN|H)\d", des):
        return "conn_black"
    if re.search(r"CRYSTAL|OSC", t) or re.match(r"X\d", des):
        return "crystal"
    if "IND" in t or re.match(r"L\d", des):
        return "inductor"
    if "LED" in t:
        return "led"
    if re.match(r"C[X]?\d", des):
        return "cap"
    if re.match(r"(R|FB|F)\d", des):
        return "res"
    return "chip"


LAYER_NAME = {48: "component shape layer", 13: "document layer", 3: "top silkscreen", "pads": "pad extents"}
PAD_TOL = 8.0  # mil: a pad "lands" on its net when a track end / via is this close to its centre
ALT_RULES = {  # other conceivable rules, to show the check can tell them apart: (mirror, angle sign)
    "angle sign flipped": ("same", -1), "mirror in x instead": ("mirror_x", 1),
    "top mirrored / bottom not": ("swap", 1),
}


def place_rule(a, b, side, ang):
    """Footprint point (a, b) -> offset from the component's x/y (same unit).
    LCEDA Pro PCB, y up: top-layer parts are rotated by `angle`
    (counter-clockwise, degrees); bottom-layer parts are mirrored in y
    (b -> -b) first, then rotated the same way. `side` may also name one of
    the alternative rules of ALT_RULES (used only by the check)."""
    if side == "bottom":
        b = -b
    elif side == "mirror_x":
        a = -a
    th = math.radians(ang)
    return a * math.cos(th) - b * math.sin(th), a * math.sin(th) + b * math.cos(th)


def lceda_board(name, label, prefix):
    """[(id, {zh, en}, cat, part)] in NATIVE board coords + a stats dict, or None
    when the project file is not there."""
    folder, board = LCEDA[name]
    f, text = _epru_text(folder) if folder.is_dir() else (None, None)
    if text is None:
        return None
    recs = list(records(text))
    comps, attrs, dev, titles = {}, collections.defaultdict(dict), {}, {}
    shapes = collections.defaultdict(lambda: collections.defaultdict(list))
    pads = collections.defaultdict(dict)  # footprint -> {pad id: (x, y)}
    pad_ext = collections.defaultdict(list)  # footprint -> corner points of its pads (fallback body)
    padnet, netpts, strings, blobs = {}, collections.defaultdict(list), [], []
    fp_origin = {}  # footprint -> its CANVAS origin: footprint coords are relative to THIS point
    outline = None
    for doc, m, p in recs:
        if not doc or not p:
            continue
        dt = doc.get("docType")
        if dt == "PCB":
            if m["type"] == "COMPONENT":
                comps[m["id"]] = p
            elif m["type"] == "ATTR" and p.get("parentId"):
                attrs[p["parentId"]][p.get("key")] = p.get("value")
            elif m["type"] == "POLY" and p.get("polyType") == "BOARD_OUTLINE":
                outline = p["path"]
            elif m["type"] == "PAD_NET":  # id = ["PAD_NET", component, pad number, footprint pad id]
                _, cid_, _, pid_ = json.loads(m["id"])
                padnet[(cid_, pid_)] = p.get("padNet")
            elif m["type"] in ("LINE", "ARC") and p.get("netName"):
                netpts[p["netName"]] += [(p["startX"], p["startY"]), (p["endX"], p["endY"])]
            elif m["type"] == "VIA" and p.get("netName"):
                netpts[p["netName"]].append((p["centerX"], p["centerY"]))
            elif m["type"] == "STRING" and p.get("layerId") in (3, 4):
                strings.append((p["x"], p["y"], p.get("text") or "", p["layerId"]))
        elif dt == "BLOB" and m["type"] == "BLOB":
            blobs.append(p.get("content") or "")
        elif dt == "DEVICE" and m["type"] == "META":
            dev[doc["uuid"]] = p.get("attributes") or {}
        elif dt == "FOOTPRINT":
            if m["type"] == "META":
                titles[doc["uuid"]] = p.get("title")
            elif m["type"] == "CANVAS":
                fp_origin[doc["uuid"]] = (p.get("originX") or 0.0, p.get("originY") or 0.0)
            elif m["type"] == "POLY":
                shapes[doc["uuid"]][p.get("layerId")] += _path_points(p.get("path") or [])
            elif m["type"] == "PAD":
                pads[doc["uuid"]][m["id"]] = (p["centerX"], p["centerY"])
                dp = p.get("defaultPad") or {}
                pw_, ph_ = dp.get("width") or 0.0, dp.get("height") or 0.0
                if round((p.get("padAngle") or 0) + (p.get("relativeAngle") or 0)) % 180 == 90:
                    pw_, ph_ = ph_, pw_
                pad_ext[doc["uuid"]] += [(p["centerX"] - pw_ / 2, p["centerY"] - ph_ / 2),
                                         (p["centerX"] + pw_ / 2, p["centerY"] + ph_ / 2)]
    # A footprint's primitives are stored in its canvas coordinates and its origin
    # (CANVAS originX/originY) is NOT always (0, 0): LPDDR5-315ball has it at
    # (-220.47, -275.59) mil, C0402/C0603 variants at (16.73, 0) / (27.56, 0), the 1M's
    # RK3566 at (8.62, 55.87). COMPONENT x/y places that origin, so shift everything to it.
    for fp_, (ox_, oy_) in fp_origin.items():
        if ox_ or oy_:
            pads[fp_] = {k: (x - ox_, y - oy_) for k, (x, y) in pads.get(fp_, {}).items()}
            pad_ext[fp_] = [(x - ox_, y - oy_) for x, y in pad_ext.get(fp_, [])]
            for lay in shapes.get(fp_, {}):
                shapes[fp_][lay] = [(x - ox_, y - oy_) for x, y in shapes[fp_][lay]]
    stats_origin = sum(1 for cid_ in comps if any(fp_origin.get(attrs[cid_].get("Footprint"), (0, 0))))
    # board frame: the outline's lower-left corner (EasyEDA Pro is y-up)
    pts = _path_points(outline)
    ox, oy = min(x for x, _ in pts), min(y for _, y in pts)
    w, h = (max(x for x, _ in pts) - ox) * MIL, (max(y for _, y in pts) - oy) * MIL
    assert abs(w - board.outline[0]) < 0.01 and abs(h - board.outline[1]) < 0.01, \
        f"{name}: outline {w:.3f} x {h:.3f} != boards.py {board.outline}"
    if outline[0] == "R":
        r = outline[6] * MIL
    else:
        r = (min(x for x, y in pts if abs(y - oy) < 1e-6) - ox) * MIL

    def native(x, y):
        return ((x - ox) * MIL, (y - oy) * MIL)

    # 3D model sizes in the device attributes: "sx,sy,sz,rx,ry,rz,ox,oy,oz" (mil).
    # A transform shared by many different footprints is a library default, not data.
    def model_of(cid):
        a = attrs[cid]
        for src in (comps[cid].get("attrs") or {}, dev.get(a.get("Device"), {})):
            tr = src.get("3D Model Transform")
            if tr:
                return tr, src.get("3D Model Title") or ""
        return None, ""
    users = collections.defaultdict(set)
    for cid in comps:
        tr, _ = model_of(cid)
        if tr:
            users[tr].add(attrs[cid].get("Footprint"))
    con_h = {c.name: (c.height, c.kind) for c in (board.connectors or ()) if c.height is not None}

    hole_des = set()
    rows, stats, alt_ok = [], collections.Counter(), collections.Counter()
    for cid, c in comps.items():
        a = attrs[cid]
        des = str(a.get("Designator") or "")
        fp = a.get("Footprint") or dev.get(a.get("Device"), {}).get("Footprint")
        title = titles.get(fp) or ""
        cx, cy = native(c["x"], c["y"])
        if any(abs(cx - hx) < 0.01 and abs(cy - hy) < 0.01 for hx, hy in board.holes):
            hole_des.add(des)
            continue
        if re.match(r"(TP|CS)\d", des) or "测试点" in title:
            continue
        sh = shapes.get(fp, {})
        # body: the footprint's component-shape layer, else its document / silk layer,
        # else the extent of its pads (415 passives of the 3M have no shape layer at
        # all). A source whose extent is a line (arc-only outlines) is passed over.
        fpts = None
        for key, src in ((48, sh.get(48)), (13, sh.get(13)), (3, sh.get(3)), ("pads", pad_ext.get(fp))):
            if src and max(q[0] for q in src) - min(q[0] for q in src) > 2 \
                    and max(q[1] for q in src) - min(q[1] for q in src) > 2:
                fpts = src
                stats[f"body from: {LAYER_NAME[key]}"] += 1
                break
        if not fpts:
            stats["no footprint outline (skipped)"] += 1
            continue
        fx0, fx1 = min(q[0] for q in fpts), max(q[0] for q in fpts)
        fy0, fy1 = min(q[1] for q in fpts), max(q[1] for q in fpts)
        bw, bh = (fx1 - fx0) * MIL, (fy1 - fy0) * MIL
        side = "top" if c["layerId"] == 1 else "bottom"
        ang = float(c.get("angle") or 0)
        # COMPONENT x/y is the footprint ORIGIN; the body is where the footprint draws it
        ax, ay = place_rule((fx0 + fx1) / 2, (fy0 + fy1) / 2, side, ang)
        px, py = cx + ax * MIL, cy + ay * MIL
        # the same rule, tested on the copper: each pad against the nearest track end / via of its net
        used, alt, pad_pts = [], collections.defaultdict(list), []
        for pid, (fx, fy) in pads.get(fp, {}).items():
            net = padnet.get((cid, pid))
            near = netpts.get(net) if net and net != "GND" else None
            a, b = place_rule(fx, fy, side, ang)
            if near:
                used.append(min(math.hypot(c["x"] + a - q[0], c["y"] + b - q[1]) for q in near))
                for key, (mir, sgn) in ALT_RULES.items():
                    eff = side if mir == "same" else mir if mir == "mirror_x" else \
                        ("bottom" if side == "top" else "top")
                    a2, b2 = place_rule(fx, fy, eff, sgn * ang)
                    alt[key].append(min(math.hypot(c["x"] + a2 - q[0], c["y"] + b2 - q[1]) for q in near))
            pad_pts.append((*native(c["x"] + a, c["y"] + b), used[-1] if near else None))
        err = float(np.median(used)) if used else None
        best_alt = min((float(np.median(v)) for v in alt.values()), default=None)
        if err is not None:
            if err < PAD_TOL:
                stats[f"placement check, {side}: pads on their net's track ends"] += 1
            elif best_alt is not None and best_alt < PAD_TOL:
                stats[f"placement check, {side}: ANOTHER rule fits better"] += 1
            else:
                stats[f"placement check, {side}: undecidable (pads on pours / via-in-pad)"] += 1
            for key, v in alt.items():
                if float(np.median(v)) < PAD_TOL:
                    alt_ok[(side, key)] += 1
        else:
            stats[f"placement check, {side}: no routed signal pad"] += 1
        tr, mtitle = model_of(cid)
        height, how = None, None
        if des in con_h:
            height, how = con_h[des][0], "boards.py"
        if height is None and tr and len(users[tr]) <= 3:
            sz = float(tr.split(",")[2])
            if sz > 0:
                height, how = sz * MIL, "3D model size"
        if height is None:
            mm = re.search(r"[-_]H(\d+(?:\.\d+)?)", mtitle if tr and len(users[tr]) <= 3 else "") or \
                re.search(r"[-_]H(\d+(?:\.\d+)?)", title)
            if mm:
                height, how = float(mm.group(1)), "package name"
        if height is None:
            key = f"{title} {des}"
            height = next((v for pat, v in ASSUMED_H if re.search(pat, key, re.I)), 1.0)
            how = "ASSUMED"
        stats[f"height: {how}"] += 1
        rows.append(dict(des=des, title=title, cat=_classify(des, title), side=side, area=bw * bh, how=how,
                         height=height, box=comp_box(px, py, bw, bh, ang, height, side),
                         rect=(px, py, bw, bh, ang), pads=pad_pts, err=err, best_alt=best_alt))
    assert len(hole_des) == len(board.holes), f"{name}: mounting-hole footprints {hole_des} != {len(board.holes)} holes"

    # cross-check against the connector rectangles in boards.py
    for con in board.connectors or ():
        row = next((q for q in rows if q["des"] == con.name), None)
        if row is None:
            continue
        px, py, bw, bh, ang = row["rect"]
        if round(ang) % 180:
            bw, bh = bh, bw
        got = (px - bw / 2, py - bh / 2, px + bw / 2, py + bh / 2)
        # boards.py rects are the footprint's drawn outline (silk + document +
        # shape layers) or its pad field; the body envelope must lie on it
        e = con.rect
        ov = max(0.0, min(got[2], e[2]) - max(got[0], e[0])) * max(0.0, min(got[3], e[3]) - max(got[1], e[1]))
        frac = ov / ((got[2] - got[0]) * (got[3] - got[1]))
        assert frac > 0.8, f"{name} {con.name}: envelope {got} only {frac:.0%} on boards.py {e}"
        stats["connector envelopes on their boards.py rect"] += 1

    parts = [(f"{prefix}_pcb", bi(f"{label['zh']} PCB（外形 {w:.1f} × {h:.1f}，R{r:.2f}，孔位来自厂商 PCB 工程）",
                                  f"{label['en']} PCB (outline {w:.1f} × {h:.1f}, R{r:.2f}; holes from the vendor's "
                                  "PCB project)"), "pcb",
              pcb_solid((0, 0, w, h), r, board.holes, board.pcb_hole_d))]
    small = collections.defaultdict(list)
    kinds = {c.name: CON_KIND[c.kind][0] for c in (board.connectors or ()) if c.kind in CON_KIND}
    for q in sorted(rows, key=lambda q: -q["area"]):
        big = q["cat"].startswith("conn") or q["area"] >= 9.0
        if not big:
            small[q["cat"]].append(q["box"])
            continue
        note = bi("高度 ASSUMED", "height ASSUMED") if q["how"] == "ASSUMED" else \
            bi(f"高度来自 {q['how']}", f"height from {q['how']}")
        k = kinds.get(q["des"])
        side = bi("顶面", "top") if q["side"] == "top" else bi("底面", "bottom")
        parts.append((f"{prefix}_{re.sub(r'[^A-Za-z0-9]', '_', q['des'])}",
                      bi(f"{q['des']}{' · ' + k['zh'] if k else ''} · {q['title']}"
                         f"（包络盒，{side['zh']}，高 {q['height']:.2f} mm，{note['zh']}）",
                         f"{q['des']}{' · ' + k['en'] if k else ''} · {title_en(q['title'])}"
                         f" (envelope, {side['en']} side, {q['height']:.2f} mm high, {note['en']})"),
                      q["cat"], q["box"]))
    for cat, boxes in small.items():
        parts.append((f"{prefix}_small_{cat}", bi(f"{label['zh']} 小元件：{CATS[cat]['zh']} × {len(boxes)}（包络盒）",
                                                  f"{label['en']} small parts: {CATS[cat]['en']} × {len(boxes)} "
                                                  "(envelopes)"), cat,
                      merged(boxes)))
    stats["components"] = len(rows)
    stats["components whose footprint origin is not (0, 0)"] = stats_origin
    stats["file"] = f.name
    for (side, key), n in sorted(alt_ok.items()):
        stats[f"placement check, {side}: would also pass with [{key}]"] = n
    stats["placement suspects"] = sorted(q["des"] for q in rows if q["err"] is not None and q["err"] >= PAD_TOL
                                         and q["best_alt"] is not None and q["best_alt"] < PAD_TOL)
    geo = dict(w=w, h=h, r=r, holes=board.holes, hole_d=board.pcb_hole_d, rows=rows, blobs=blobs,
               strings=[(*native(x, y), t, lay) for x, y, t, lay in strings])
    return parts, dict(stats), geo


def board_overlay(name, zh, geo, stats, path):
    """Top view and bottom view (as seen from below) of the placed footprint
    bodies over the PCB outline and holes, in NATIVE board coords, with every
    pad coloured by the copper check, and the PCB's own silkscreen texts as
    an independent reference. The TaishanPi 1M project embeds the vendor's
    labelled photo of both sides: it is pasted next to the plots."""
    from PIL import Image, ImageDraw, ImageFont
    k = 22.0  # px per mm
    m = 40
    W, H = geo["w"], geo["h"]
    pw, ph = int(W * k) + 2 * m, int(H * k) + 2 * m + 60
    try:
        font, small = ImageFont.load_default(size=15), ImageFont.load_default(size=11)
    except TypeError:  # old Pillow
        font = small = ImageFont.load_default()

    def panel(view):
        img = Image.new("RGB", (pw, ph), "white")
        d = ImageDraw.Draw(img, "RGBA")

        def px(x, y):
            x = W - x if view == "bottom" else x  # seen from below: mirrored left-right
            return (m + x * k, 60 + m + (H - y) * k)
        tl, br = (px(0, H), px(W, 0)) if view == "top" else (px(W, H), px(0, 0))
        d.rounded_rectangle([*tl, *br], radius=geo["r"] * k, outline=(20, 90, 40), width=3, fill=(226, 240, 228))
        for hx, hy in geo["holes"]:
            cx, cy = px(hx, hy)
            rr = geo["hole_d"] / 2 * k
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=(20, 90, 40), width=3, fill="white")
        for q in sorted(geo["rows"], key=lambda q: -q["area"]):
            x, y, bw, bh, ang = q["rect"]
            ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            poly = [px(x + a * ca - b * sa, y + a * sa + b * ca)
                    for a, b in ((-bw / 2, -bh / 2), (bw / 2, -bh / 2), (bw / 2, bh / 2), (-bw / 2, bh / 2))]
            here = q["side"] == view
            d.polygon(poly, fill=(40, 90, 200, 70) if here else None,
                      outline=(30, 60, 160, 255) if here else (200, 60, 40, 110))
            if here:
                for ux, uy, e in q["pads"]:
                    c = (150, 150, 150) if e is None else (0, 150, 60) if e < PAD_TOL else (220, 30, 30)
                    cx, cy = px(ux, uy)
                    d.ellipse([cx - 1.6, cy - 1.6, cx + 1.6, cy + 1.6], fill=c)
        for q in geo["rows"]:
            if q["side"] == view and (q["cat"].startswith("conn") or q["area"] >= 9.0):
                cx, cy = px(q["rect"][0], q["rect"][1])
                d.text((cx, cy), q["des"], fill=(0, 0, 0), font=font, anchor="mm", stroke_width=2,
                       stroke_fill=(255, 255, 255))
        for x, y, t, lay in geo["strings"]:  # silkscreen texts of the PCB document (layer 3 top, 4 bottom)
            if (lay == 3) == (view == "top") and t.strip():
                d.text(px(x, y), t[:14], fill=(150, 90, 0), font=small)
        n_ok = stats.get(f"placement check, {view}: pads on their net's track ends", 0)
        n_alt = stats.get(f"placement check, {view}: ANOTHER rule fits better", 0)
        n_und = stats.get(f"placement check, {view}: undecidable (pads on pours / via-in-pad)", 0)
        d.text((m, 8), f"{name}  {view} side" + (" (seen from below)" if view == "bottom" else " (top view)"),
               fill="black", font=font)
        d.text((m, 28), f"copper check: {n_ok} parts on their nets' track ends, {n_alt} fit another rule better, "
                        f"{n_und} undecidable", fill="black", font=small)
        d.text((m, 44), "blue = part on this side, red outline = other side; pads: green on its net, red off, "
                        "grey not routed by tracks; brown = PCB silkscreen text", fill="black", font=small)
        return img

    panels = [panel("top"), panel("bottom")]
    # vendor photo of both sides (TaishanPi 1M: the 1616 x 2160 "resource labels" image)
    for content in geo["blobs"]:
        if not content.startswith("data:image/png"):
            continue
        try:
            im = Image.open(io.BytesIO(base64.b64decode(content.split(",", 1)[1])))
        except Exception:  # noqa: BLE001
            continue
        if im.size == (1616, 2160):
            for box in ((572, 286, 808, 648), (810, 286, 1046, 648)):  # top side, bottom side
                c = im.convert("RGB").crop(box)
                c = c.resize((int(c.width * (ph - 60) / c.height), ph - 60))
                f = Image.new("RGB", (c.width + 20, ph), "white")
                f.paste(c, (10, 60))
                ImageDraw.Draw(f).text((10, 8), "vendor photo (embedded in the project)", fill="black", font=small)
                panels.insert(1 if len(panels) == 2 else 3, f)
    sheet = Image.new("RGB", (sum(i.width for i in panels), ph), "white")
    x = 0
    for i in panels:
        sheet.paste(i, (x, 0))
        x += i.width
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path)


def pi_board():
    """The Raspberry Pi 5 board definition."""
    return getattr(B, "RASPBERRY_PI_5", None) or B.RASPBERRY_PI


# ---------------------------------------------------------------------------
# Raspberry Pi 5: the official STEP -> GLB (colours kept), placed by a root matrix
# ---------------------------------------------------------------------------
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pi5_step_to_glb(raw_glb, board):
    """Writes the STEP as a raw GLB (OCCT writer: metres, Z up, STEP frame)
    and returns the STEP -> board-coords Location. Raises if the file is
    missing, changed, or not in the frame boards.RASPBERRY_PI expects."""
    from OCP.Bnd import Bnd_Box
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepBndLib import BRepBndLib
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.collections import IndexedDataMap_TCollection_AsciiString_TCollection_AsciiString, Sequence_TDF_Label
    from OCP.GeomAbs import GeomAbs_Cylinder
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.Message import Message_ProgressRange
    from OCP.RWGltf import RWGltf_CafWriter
    from OCP.STEPCAFControl import STEPCAFControl_Reader
    from OCP.TCollection import TCollection_AsciiString, TCollection_ExtendedString
    from OCP.TDocStd import TDocStd_Document
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    from OCP.XCAFApp import XCAFApp_Application
    from OCP.XCAFDoc import XCAFDoc_DocumentTool

    path = PI5_STEP["path"]
    if not path.is_file():
        raise FileNotFoundError(f"{path} (download {PI5_STEP['url']} and unzip it there)")
    got = sha256(path)
    if got != PI5_STEP["sha256"]:
        raise ValueError(f"{path.name}: sha256 {got} != recorded {PI5_STEP['sha256']}")
    doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
    XCAFApp_Application.GetApplication_s().NewDocument(TCollection_ExtendedString("MDTV-XCAF"), doc)
    reader = STEPCAFControl_Reader()
    reader.SetColorMode(True)
    reader.SetNameMode(True)
    if reader.ReadFile(str(path)) != IFSelect_RetDone or not reader.Transfer(doc):
        raise RuntimeError(f"cannot read {path}")
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    labels = Sequence_TDF_Label()
    st.GetFreeShapes(labels)
    shape = st.GetShape_s(labels.Value(1))

    # the PCB = the solid with the board's outline; its lower-left-bottom corner is the origin
    bw, bh = board.outline
    pcb, lo, hi = None, None, None
    zmin, zmax = 1e9, -1e9
    ex = TopExp_Explorer(shape, TopAbs_SOLID)
    while ex.More():
        box = Bnd_Box()
        BRepBndLib.Add_s(ex.Current(), box)
        c0, c1 = box.CornerMin(), box.CornerMax()
        x0, y0, z0, x1, y1, z1 = c0.X(), c0.Y(), c0.Z(), c1.X(), c1.Y(), c1.Z()
        zmin, zmax = min(zmin, z0), max(zmax, z1)
        if abs(x1 - x0 - bw) < 0.2 and abs(y1 - y0 - bh) < 0.2 and z1 - z0 < 2.5:
            pcb, lo, hi = ex.Current(), (x0, y0, z0), (x1, y1, z1)
        ex.Next()
    assert pcb is not None, "Pi 5 STEP: no 85 x 56 PCB solid found"
    vs = [(v.X, v.Y, v.Z) for v in Solid(pcb).vertices()]  # exact (Bnd_Box adds the tolerance)
    lo, hi = tuple(min(v[i] for v in vs) for i in range(3)), tuple(max(v[i] for v in vs) for i in range(3))
    origin = tuple(round(v, 4) for v in lo)
    holes = []
    for face in Solid(pcb).faces():
        sf = BRepAdaptor_Surface(face.wrapped)
        if sf.GetType() == GeomAbs_Cylinder and abs(sf.Cylinder().Radius() - board.pcb_hole_d / 2) < 0.06:
            p = sf.Cylinder().Location()
            holes.append((round(p.X() - origin[0], 2), round(p.Y() - origin[1], 2)))
    for hx, hy in board.holes:
        assert any(abs(hx - x) < 0.06 and abs(hy - y) < 0.06 for x, y in holes), \
            f"Pi 5 STEP: no Ø{board.pcb_hole_d} hole at ({hx}, {hy}); found {sorted(set(holes))}"
    assert zmax - hi[2] > lo[2] - zmin, "Pi 5 STEP: the tall parts are not on +z (top side)"
    info = {"pcb_t": round(hi[2] - lo[2], 3), "top_h": round(zmax - hi[2], 2),
            "bottom_h": round(lo[2] - zmin, 2), "origin": origin}

    BRepMesh_IncrementalMesh(shape, LIN_DEFL, False, 0.5, True)
    writer = RWGltf_CafWriter(TCollection_AsciiString(str(raw_glb)), True)
    writer.SetParallel(True)
    if not writer.Perform(doc, IndexedDataMap_TCollection_AsciiString_TCollection_AsciiString(),
                          Message_ProgressRange()):
        raise RuntimeError("glTF writer failed on the Pi 5 STEP")
    return Pos(-origin[0], -origin[1], -origin[2]), info


# ---------------------------------------------------------------------------
# GLB plumbing
# ---------------------------------------------------------------------------
YUP = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]], float)  # Z-up -> glTF Y-up


def gl_vec(v_world_mm):
    """World direction/offset (mm, Z up) -> glTF (m, Y up)."""
    x, y, z = v_world_mm
    return [round(x / 1000, 6), round(z / 1000, 6), round(-y / 1000, 6)]


def wrap_root(glb, M_mm):
    """Put the whole GLB (metres, Z up) under one root node: M_mm (a rigid
    transform in mm, Z up), then Z-up -> Y-up."""
    M = M_mm.copy()
    M[:3, 3] /= 1000.0
    M = YUP @ M
    g = pygltflib.GLTF2().load(str(glb))
    scene = g.scenes[g.scene or 0]
    g.nodes.append(pygltflib.Node(name="placed", children=list(scene.nodes), matrix=[float(v) for v in M.T.flatten()]))
    scene.nodes = [len(g.nodes) - 1]
    g.save(str(glb))


def glb_stats(glb):
    g = pygltflib.GLTF2().load(str(glb))
    tris = sum(g.accessors[p.indices].count // 3 for m in g.meshes for p in m.primitives if p.indices is not None)
    return tris, sorted(n.name for n in g.nodes if n.name)


def gltfpack_cmd():
    exe = shutil.which("gltfpack")
    if exe:
        return [exe]
    if shutil.which("npx"):
        return ["npx", "-y", f"gltfpack@{GLTFPACK_VERSION}"]
    raise RuntimeError("gltfpack not found: install it (https://github.com/zeux/meshoptimizer) or Node.js for npx")


def pack(raw, out, keep_names=True, tri_budget=None):
    """gltfpack: meshopt compression; named nodes kept; simplify to a budget."""
    tris, _ = glb_stats(raw)
    cmd = gltfpack_cmd() + ["-i", str(raw), "-o", str(out), "-cc"]
    cmd.append("-kn" if keep_names else "-mm")  # named nodes kept, or instances merged per material
    if tri_budget and tris > tri_budget:
        cmd += ["-si", f"{tri_budget / tris:.3f}", "-sa"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not out.is_file():
        raise RuntimeError(f"gltfpack failed: {' '.join(cmd)}\n{r.stdout}\n{r.stderr}")
    tris2, _ = glb_stats(out)
    return tris, tris2


def write_group(name, parts, tmp, manifest, to_world=None, tri_budget=None, raw_check=None):
    """parts: [(id, {zh, en}, cat, shape)] -> out/viewer/<name>.glb, one named mesh each."""
    kids = []
    for pid, label, cat, shape in parts:
        shape = to_world(shape) if to_world else shape
        kids.append(tint(shape, pid, cat))
        manifest["nodes"][pid] = {"label": label, "cat": cat}
    raw = tmp / f"{name}.raw.glb"
    if not export_gltf(Compound(label=name, children=kids), str(raw), binary=True,
                       linear_deflection=LIN_DEFL, angular_deflection=ANG_DEFL):
        raise RuntimeError(f"{name}: export_gltf failed")
    _, names = glb_stats(raw)
    missing = [pid for pid, *_ in parts if pid not in names]
    assert not missing, f"{name}: parts without a named node in the GLB: {missing}"
    if raw_check:
        raw_check(raw)
    out = OUT / f"{name}.glb"
    t0, t1 = pack(raw, out, keep_names=True, tri_budget=tri_budget)
    manifest["files"][name] = {"file": out.name, "bytes": out.stat().st_size, "triangles": t1,
                               "triangles_raw": t0, "parts": len(parts)}
    print(f"  {out.relative_to(ROOT)}: {len(parts)} parts, {t0} -> {t1} triangles, {out.stat().st_size / 1024:.0f} KiB")


# ---------------------------------------------------------------------------
# Display extras (display coords), from params.py / the layout only
# ---------------------------------------------------------------------------
def display_extras(L):
    out = []
    z_front = L["z_ledge"] + (P.ADHESIVE_T or 0.0) + P.COVER_T
    aa = S._box(P.DISPLAY_AA_CX - P.DISPLAY_AA_W / 2, P.COVER_H / 2 - P.DISPLAY_AA_H / 2,
                P.DISPLAY_AA_CX + P.DISPLAY_AA_W / 2, P.COVER_H / 2 + P.DISPLAY_AA_H / 2, z_front, z_front + 0.05)
    out.append(("display_active_area", bi(f"显示区 AA {P.DISPLAY_AA_W} × {P.DISPLAY_AA_H}（[SPEC]，画在盖板正面）",
                                          f"Active area {P.DISPLAY_AA_W} × {P.DISPLAY_AA_H} ([SPEC], drawn on the "
                                          "front of the cover glass)"),
                "screen", aa, (0, 0, 75)))
    z_lcm_back = L["z_ledge"] - P.SCA_T - P.SENSOR_T - P.OCA_T - P.LCM_T
    a, b, c, d = P.LCM_FPC_ZONE
    out.append(("lcm_fpc_zone", bi(f"LCM FPC / 座子区（[DWG]「LCM 座子」{c - a:.1f} × {d - b:.1f}，厚度为示意）",
                                   f"LCM FPC / connector zone ([DWG] \"LCM connector\" {c - a:.1f} × {d - b:.1f}; "
                                   "thickness is illustrative)"), "fpc",
                S._box(a, b, c, d, z_lcm_back - 0.5, z_lcm_back), (0, 0, 25)))
    # touch FPC as routed by stand.touch_run: sensor edge -> slot -> flat run on the back
    tr = L["touch_run"]
    x0, sy, x1, y_end = tr["band"]
    z_s = L["z_ledge"] - P.SCA_T - P.SENSOR_T
    z_out = z_s - tr["drop"]
    t = FPC_T
    tail = S._box(x0, min(P.SENSOR_Y, sy), x1, max(P.SENSOR_Y, sy) + t, z_s - t, z_s)
    tail += S._box(x0, sy, x1, sy + t, z_out - t, z_s)
    tail += S._box(x0, sy, x1, y_end, z_out - t, z_out)
    out.append(("touch_fpc", bi(f"触摸 FPC 尾巴（[DWG] 宽 {P.TOUCH_FPC_W:g}、长 {P.TOUCH_FPC_TAIL:g}；走线按 stand.touch_run，"
                                "折弯画成直角）",
                                f"Touch FPC tail ([DWG] {P.TOUCH_FPC_W:g} wide, {P.TOUCH_FPC_TAIL:g} long; routed as "
                                "stand.touch_run, bends drawn square)"), "fpc", tail, (0, 0, -18)))
    return out


# ---------------------------------------------------------------------------
# Cables of the fitted board (display coords): the DSI FFC and the touch
# extension leave the case by two different slots and are drawn separately.
# ---------------------------------------------------------------------------
def ribbon(points, w, t):
    """A flat cable along a 3D polyline whose segments are horizontal (in the
    display's XY plane) or vertical (along Z). One box per segment, bends as
    square corners. Returns (solid, drawn length)."""
    def flat(a, b):
        return math.hypot(b[0] - a[0], b[1] - a[1])
    segs = [(a, b) for a, b in zip(points, points[1:]) if flat(a, b) > 1e-6 or abs(b[2] - a[2]) > 1e-6]
    angs = [math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) if flat(a, b) > 1e-6 else None for a, b in segs]
    for i, v in enumerate(angs):  # a vertical leg lies across the run it meets
        if v is None:
            near = [x for x in angs[i + 1:] + angs[:i][::-1] if x is not None]
            angs[i] = near[0] if near else 0.0
    out, length = None, 0.0
    for (a, b), ang in zip(segs, angs):
        mid = Pos((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2)
        h, dz = flat(a, b), abs(b[2] - a[2])
        length += h + dz
        box = Box(h + t, w, t) if h > 1e-6 else Box(t, w, dz + t)
        piece = mid * Rot(0, 0, ang) * box
        out = piece if out is None else out + piece
    return out, length


def board_cables(L, board):
    """[(id, zh, cat, solid in display coords)] for `board`: its DSI FFC and
    its 6P touch extension, along the paths stand.board_connector_report()
    checked (L["ffc_paths"]: slot or adapter -> past the board edge ->
    connector), in 3D:
      DSI    out of the LCM slot from the LCM's back, flat at the slot collar's
             top + FPC_MIN_BEND_R above the back plate, then to the connector's
             level and into it.
      touch  from the 6P adapter at the end of the panel's touch tail (which
             lies on the back plate, stand.touch_run), flat on the plate, then
             to the connector's level and into it."""
    if "ffc_paths" not in L:
        S.board_connector_report(L)
    z_board = -(P.PLATE_T + P.STANDOFF_H)  # the board's bottom face
    z_lcm_back = L["z_ledge"] - P.SCA_T - P.SENSOR_T - P.OCA_T - P.LCM_T
    z_dsi = -(L["slot_t"] + P.FPC_MIN_BEND_R)  # collar top + bend radius
    z_touch = L["z_ledge"] - P.SCA_T - P.SENSOR_T - L["touch_run"]["drop"] - FPC_T  # on the touch tail's end
    cons = {c.name: c for c in (board.connectors or ())}
    out = []
    for bname, cname, (p0, pa, pc), hw, _clear in L.get("ffc_paths", []):
        con = cons.get(cname)
        if bname != board.name or con is None:
            continue
        ch = con.height if con.height is not None else 1.0  # ASSUMED where boards.py has no connector height
        z_con = z_board + ch / 2 if con.side == "bottom" else z_board - P.PCB_T - ch / 2
        if con.kind == "dsi":
            pts = [(*p0, z_lcm_back), (*p0, z_dsi), (*pa, z_dsi), (*pa, z_con), (*pc, z_con)]
            solid, n = ribbon(pts, 2 * hw, DSI_FFC["t"])
            label = bi(f"DSI FFC：{DSI_FFC['pins']}P，{DSI_FFC['pitch']:g} mm 间距，宽 {2 * hw:g}，厚 {DSI_FFC['t']:g}。"
                       f"从 LCM 槽穿出接到 {cname}，画出的走线长 {n:.0f} mm（原装线 {DSI_FFC['stock_len']:g} mm，余量没有画）",
                       f"DSI FFC: {DSI_FFC['pins']}P, {DSI_FFC['pitch']:g} mm pitch, {2 * hw:g} wide, "
                       f"{DSI_FFC['t']:g} thick. Out of the LCM slot to {cname}; drawn run {n:.0f} mm "
                       f"(stock cable {DSI_FFC['stock_len']:g} mm, slack not drawn)")
            out.append((f"dsi_ffc_{bname}", label, "ffc", solid))
        elif con.kind == "touch":
            pts = [(*p0, z_touch), (*pa, z_touch), (*pa, z_con), (*pc, z_con)]
            solid, n = ribbon(pts, 2 * hw, TOUCH_EXT_T)
            label = bi(f"触摸 6P FFC 延长线：宽 {2 * hw:g}。从背板上的 6P 转接板接到 {cname}，画出的走线长 {n:.0f} mm"
                       f"（`TOUCH_EXT_LEN` {P.TOUCH_EXT_LEN:g} mm，ASSUMED）",
                       f"Touch 6P FFC extension: {2 * hw:g} wide. From the 6P adapter on the back plate to {cname}; "
                       f"drawn run {n:.0f} mm (`TOUCH_EXT_LEN` {P.TOUCH_EXT_LEN:g} mm, ASSUMED)")
            out.append((f"touch_ext_{bname}", label, "ffc", solid))
    return out


def touch_adapter(L):
    """The 6P adapter at the end of the touch tail: a mark only (its size is TODO in params)."""
    x, y = L["touch_run"]["adapter"]
    w, h, t = TOUCH_ADAPTER_DRAWN
    z = L["z_ledge"] - P.SCA_T - P.SENSOR_T - L["touch_run"]["drop"] - FPC_T
    return ("touch_adapter", bi("触摸 6P 转接板（外购件，尺寸 TODO，这里只是示意）",
                                "Touch 6P adapter board (bought-in; size TODO, shown as a marker only)"),
            "pcb_placeholder",
            S._box(x - w / 2, y - h / 2, x + w / 2, y + h / 2, z - t, z), (0, 0, -18))


# ---------------------------------------------------------------------------
# Annotation points and the lit screen: places from the layout, never by eye
# ---------------------------------------------------------------------------
def hotspots(L, to_gl, back):
    """Four points on the back of the case (display coords -> glTF)."""
    vx = sum(x for x, _ in L["vesa_holes"]) / len(L["vesa_holes"])
    vy = sum(y for _, y in L["vesa_holes"]) / len(L["vesa_holes"])
    centred = abs(vx - P.COVER_W / 2) < 0.5 and abs(vy - P.COVER_H / 2) < 0.5
    bx0, by0, bx1, by1 = L["bay"]
    tray = L.get("tray")
    tx0, ty0, tx1, ty1 = tray["box"] if tray else L["bay"]
    z_plate = -P.PLATE_T
    z_board_top = -(P.PLATE_T + P.STANDOFF_H + P.PCB_T)
    kx, ky = max(L["keyholes"], key=lambda k: abs(k[0] - (bx0 + bx1) / 2))  # the keyhole away from the board
    families = list(dict.fromkeys(
        ("泰山派", "TaishanPi") if b.name.startswith("taishanpi") else ("树莓派", "Raspberry Pi")
        if b.name.startswith("raspberry") else ("驱动板", "driver board")
        for b in B.ENABLED_BOARDS))
    boards = "、".join(z for z, _ in families)
    boards_or = ", ".join(e for _, e in families[:-1]) + (" or " if len(families) > 1 else "") + families[-1][1]
    pts = [
        ("vesa", bi(f"VESA {P.VESA_PITCH:g}" + (" 居中" if centred else ""),
                    f"VESA {P.VESA_PITCH:g}" + (", centred" if centred else "")),
         bi(f"支架用 M4 螺丝和螺母装在背板的 VESA {P.VESA_PITCH:g} 孔位上，把屏幕撑成 {P.TILT_DEG:g}°。"
            + ("孔位在外壳正中。" if centred else ""),
            f"The stand bolts to the back plate's VESA {P.VESA_PITCH:g} holes with M4 screws and nuts and holds "
            f"the screen at {P.TILT_DEG:g}°." + (" The hole pattern is centred on the case." if centred else "")),
         (vx, vy, z_plate - P.STAND_T)),
        ("tray", bi(f"板区：{boards.replace('、', '/')}通用", "Board bay for " + " / ".join(e for _, e in families)),
         bi(f"背板上一个固定的板区，{boards}都装在这里，一次装一块。板子直接拧在背板一体打印的螺柱上"
            f"（自攻螺丝，没有铜柱），离背板 {P.STANDOFF_H:g} mm，螺柱之间有加强筋。",
            f"One fixed board bay on the back plate takes a {boards_or}, one at a time. The board screws straight "
            f"onto bosses printed with the back plate (self-tapping screws, no standoffs), {P.STANDOFF_H:g} mm off "
            "the plate, with ribs between the bosses."),
         # on the plate, beside the board bay (the board itself would hide a point at the bay's middle)
         ((bx1 + tx1) / 2 if tx1 - bx1 > bx0 - tx0 else (tx0 + bx0) / 2, (by0 + by1) / 2,
          z_plate)),
        ("usb", bi("USB 朝下走线", "USB cables exit downward"),
         bi("板子的 USB 和网口朝下，线从板区的下边缘直接往下走。",
            "The board's USB and Ethernet ports face down, so cables drop straight off the bottom edge of the bay."),
         ((bx0 + bx1) / 2, by0, z_board_top)),
        ("wall", bi("可挂墙", "Wall mount"),
         bi(f"背板上有两个钥匙孔，间距 {P.KEYHOLE_SPACING:g} mm，可以直接挂在墙上的螺丝上。挂之前取下外壳脚。",
            f"Two keyhole slots in the back plate, {P.KEYHOLE_SPACING:g} mm apart, hang the case on wall screws. "
            "Remove the case feet first."),
         (kx, ky, z_plate)),
    ]
    return [{"id": i, "label": label, "text": text, "pos": to_gl(p), "normal": back} for i, label, text, p in pts]


def screen_quad(L, to_gl):
    """Corners (bl, br, tr, tl) of the display's active area, just in front of the cover glass."""
    z = L["z_ledge"] + (P.ADHESIVE_T or 0.0) + P.COVER_T + 0.08
    x0, x1 = P.DISPLAY_AA_CX - P.DISPLAY_AA_W / 2, P.DISPLAY_AA_CX + P.DISPLAY_AA_W / 2
    y0, y1 = P.COVER_H / 2 - P.DISPLAY_AA_H / 2, P.COVER_H / 2 + P.DISPLAY_AA_H / 2
    return {"node": "display_active_area", "width": P.DISPLAY_AA_W, "height": P.DISPLAY_AA_H,
            "corners": [to_gl(p) for p in ((x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z))]}


# ---------------------------------------------------------------------------
# The stand in the GLB against the build123d solid
# ---------------------------------------------------------------------------
def glb_node_triangles(glb, name):
    """World-space triangles (n, 3, 3), in world mm Z-up, of the node `name` in an uncompressed GLB."""
    g = pygltflib.GLTF2().load(str(glb))
    blob = g.binary_blob()
    ctype = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}

    def acc(i):
        a = g.accessors[i]
        bv = g.bufferViews[a.bufferView]
        n = {"SCALAR": 1, "VEC3": 3}[a.type]
        assert not bv.byteStride or bv.byteStride == n * np.dtype(ctype[a.componentType]).itemsize
        return np.frombuffer(blob, ctype[a.componentType], a.count * n,
                             (bv.byteOffset or 0) + (a.byteOffset or 0)).reshape(a.count, n)

    def local(node):
        if node.matrix:
            return np.array(node.matrix, float).reshape(4, 4).T
        m = np.eye(4)
        if node.rotation:
            x, y, z, w = node.rotation
            m[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
        if node.scale:
            m[:3, :3] = m[:3, :3] * np.array(node.scale, float)
        if node.translation:
            m[:3, 3] = node.translation
        return m

    tris = []

    def walk(i, parent, inside):
        node = g.nodes[i]
        m = parent @ local(node)
        inside = inside or node.name == name
        if inside and node.mesh is not None:
            for prim in g.meshes[node.mesh].primitives:
                v = acc(prim.attributes.POSITION).astype(float)
                v = (m @ np.c_[v, np.ones(len(v))].T).T[:, :3] * 1000.0  # metres -> mm
                v = np.c_[v[:, 0], -v[:, 2], v[:, 1]]  # glTF Y-up -> world Z-up
                idx = acc(prim.indices).reshape(-1, 3) if prim.indices is not None else np.arange(len(v)).reshape(-1, 3)
                tris.append(v[idx])
        for c in node.children or []:
            walk(c, m, inside)
    for root in g.scenes[g.scene or 0].nodes:
        walk(root, np.eye(4), False)
    return np.concatenate(tris)


def check_stand_mesh(raw_glb, stand, L):
    """The stand as exported (triangles of the node "stand" in the GLB)
    against the solid from stand.build_stand(): bounding box, volume, and the
    cross-section at the middle of its width (the four-bar side profile).
    Raises if they differ; returns the numbers for the manifest."""
    t = glb_node_triangles(raw_glb, "stand")
    a, b, c = t[:, 0], t[:, 1], t[:, 2]
    vol = abs(np.einsum("ij,ij->i", a, np.cross(b, c)).sum()) / 6.0
    lo, hi = t.reshape(-1, 3).min(0), t.reshape(-1, 3).max(0)
    bb = stand.bounding_box()
    want_lo, want_hi = np.array([bb.min.X, bb.min.Y, bb.min.Z]), np.array([bb.max.X, bb.max.Y, bb.max.Z])
    # section at X = xm: every triangle the plane cuts gives one segment, turned so the material is on its left
    sx0, _, sx1, _ = L["stand_rect"]
    xm = (sx0 + sx1) / 2
    n = np.cross(b - a, c - a)
    area2, pts = 0.0, []
    for tri, nn in zip(t, n):
        d = tri[:, 0] - xm
        if d.min() >= 0 or d.max() <= 0:
            continue
        cut = []
        for i in range(3):
            p, q, dp, dq = tri[i], tri[(i + 1) % 3], d[i], d[(i + 1) % 3]
            if (dp < 0) != (dq < 0):
                cut.append(p + (q - p) * dp / (dp - dq))
        if len(cut) != 2:
            continue
        p, q = cut[0][1:], cut[1][1:]
        if (q[0] - p[0]) * nn[2] - (q[1] - p[1]) * nn[1] < 0:  # direction = normal turned a quarter in the plane
            p, q = q, p
        area2 += p[0] * q[1] - p[1] * q[0]
        pts += [tuple(p), tuple(q)]
    section = abs(area2) / 2
    slab = 0.2
    want_section = (stand & S._box(xm - slab / 2, bb.min.Y - 1, xm + slab / 2, bb.max.Y + 1, bb.min.Z - 1,
                                   bb.max.Z + 1)).volume / slab
    # convex hull of the section = the profile's outline; what is not material is the opening between the bars
    pts = sorted(set((round(y, 3), round(z, 3)) for y, z in pts))

    def half(seq):
        h = []
        for p in seq:
            while len(h) >= 2 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0:
                h.pop()
            h.append(p)
        return h[:-1]
    hull = half(pts) + half(pts[::-1])
    outline = abs(sum(p[0] * q[1] - p[1] * q[0] for p, q in zip(hull, hull[1:] + hull[:1]))) / 2
    res = {"triangles": int(len(t)), "volume_glb": round(float(vol), 1), "volume_solid": round(stand.volume, 1),
           "bbox_glb": [round(float(v), 2) for v in hi - lo], "bbox_solid": [round(float(v), 2) for v in want_hi - want_lo],
           "section_glb": round(float(section), 1), "section_solid": round(want_section, 1),
           "section_outline": round(float(outline), 1), "open_share": round(1 - section / outline, 3),
           "width": round(sx1 - sx0, 1)}
    print(f"  stand in the GLB: {res['triangles']} triangles; bbox {res['bbox_glb']} (solid {res['bbox_solid']}); "
          f"volume {res['volume_glb']} mm^3 (solid {res['volume_solid']})")
    print(f"    section at mid width: {res['section_glb']} mm^2 of material (solid {res['section_solid']}) in an outline of "
          f"{res['section_outline']} mm^2: {res['open_share'] * 100:.0f} % of the side profile is open; "
          f"the profile is extruded {res['width']} mm along X, so from straight behind only the rear bar's face shows")
    assert np.allclose(lo, want_lo, atol=0.2) and np.allclose(hi, want_hi, atol=0.2), "stand: GLB bounding box != solid"
    assert abs(vol - stand.volume) < 0.01 * stand.volume, "stand: GLB volume != solid"
    assert abs(section - want_section) < 0.02 * want_section, "stand: GLB cross-section != solid"
    assert res["open_share"] > 0.3, "stand: the side profile is not an open frame"
    return res


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--screenshots", action="store_true",
                    help="also render out/viewer/screenshots/*.png (needs `pip install playwright` and Google Chrome)")
    ap.add_argument("--screenshots-only", action="store_true", help="only the screenshots, from the existing page")
    ap.add_argument("--renders", action="store_true",
                    help=f"also write out/viewer/renders/*.png: four {RENDER_SIZE[0]} px stills on a plain background")
    ap.add_argument("--renders-only", action="store_true", help="only the stills, from the existing page")
    ap.add_argument("--page-only", action="store_true",
                    help="only index.html, from the template and the manifest.json of the last full build")
    ap.add_argument("--finish", choices=sorted(FINISHES), default=FRAME_FINISH,
                    help="frame colour the page opens with (the page has a switch for it)")
    ap.add_argument("--lang", choices=("zh", "en"), default="zh",
                    help="page language of --screenshots / --renders (the dashboard on the screen); default zh")
    args = ap.parse_args()
    t_start = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.page_only:
        write_page(json.loads((OUT / "manifest.json").read_text(encoding="utf-8")))
    elif not (args.screenshots_only or args.renders_only):
        for cat, colour in FINISHES[args.finish].items():
            CATS[cat]["color"] = colour
        with tempfile.TemporaryDirectory(prefix="sbc-viewer-") as d:  # uncompressed GLBs
            build(Path(d), t_start, args.finish)
    if args.screenshots or args.screenshots_only:
        screenshots(args.lang)
    if args.renders or args.renders_only:
        renders(args.finish, args.lang)


VIEWPORTS = {"desktop": (1440, 900), "phone": (375, 812)}
SHOTS = [  # (name, state for window.viewer.set); each is taken per theme and per viewport
    ("hero", dict(view="hero", board="taishanpi_3m", addons=[], explode=0, finish="dark")),
    ("hero_white", dict(view="hero", board="taishanpi_3m", addons=[], explode=0, finish="white")),
    ("back", dict(view="back", board="taishanpi_3m", addons=[], explode=0, finish="dark")),
    ("back_pi5", dict(view="back", board="raspberry_pi_5", addons=[], explode=0)),
    ("exploded", dict(view="rear", board="taishanpi_3m", addons=[], explode=1)),
    ("back_1m", dict(view="back", board="taishanpi_1m", addons=[], explode=0)),
    ("addons", dict(view="rear", board="driver_board", addons=["poe_mount"], explode=0)),
]
RENDERS = [  # (file, state): the stills of --renders
    ("viewer_1_three_quarter_screen_on", dict(view="hero", board="taishanpi_3m", addons=[], explode=0)),
    ("viewer_2_front", dict(view="front", board="taishanpi_3m", addons=[], explode=0)),
    ("viewer_3_back_taishanpi_3m", dict(view="back", board="taishanpi_3m", addons=[], explode=0, spots=True)),
    ("viewer_4_exploded", dict(view="rear", board="taishanpi_3m", addons=[], explode=1)),
]
RENDER_SCALE = 2  # deviceScaleFactor of the stills: RENDER_SIZE x 2 pixels
CHROME_ARGS = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]


def _serve():
    import functools
    import http.server
    import threading

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(OUT)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/index.html"


def renders(finish=FRAME_FINISH, lang="zh"):
    """Four stills of the model alone on a plain light background, RENDER_SIZE
    pixels, drawn by the page itself (window.viewer.snapshot) in headless
    Google Chrome -> out/viewer/renders/."""
    from playwright.sync_api import sync_playwright
    srv, url = _serve()
    out = ROOT / "out" / "renders"   # next to the Blender stills (tools/render.py)
    out.mkdir(parents=True, exist_ok=True)
    w, h = RENDER_SIZE
    print("[renders]")
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True, args=CHROME_ARGS)
            page = browser.new_context(viewport={"width": 1280, "height": 900}, color_scheme="light",
                                       device_scale_factor=RENDER_SCALE).new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{url}?lang={lang}")
            page.wait_for_function("window.viewer && window.viewer.ready", timeout=120_000)
            for name, st in RENDERS:
                data = page.evaluate("s => window.viewer.snapshot(s)",
                                     dict(st, finish=finish, w=w, h=h, scale=RENDER_SCALE,
                                          background=RENDER_BACKGROUND))
                path = out / f"{name}_{finish}{'' if lang == 'zh' else '_' + lang}.png"
                path.write_bytes(base64.b64decode(data.split(",", 1)[1]))
                print(f"  {path.relative_to(ROOT)}: {w * RENDER_SCALE} x {h * RENDER_SCALE}, "
                      f"{path.stat().st_size / 1024:.0f} KiB")
            browser.close()
            if errors:
                raise SystemExit(f"renders: page errors {errors}")
    finally:
        srv.shutdown()


def screenshots(lang="zh"):
    """Headless Google Chrome (through playwright) on a local http.server:
    light and dark, desktop and phone width. Also checks, per theme and
    width: no console errors, no horizontal overflow, the theme class, the
    PatternFly's fonts, the idle turn and what stops it, the wheel (page
    scroll unless Ctrl is held or the model was clicked), an annotation point,
    a switch in an expandable card (clicked on its label) and the hover tooltip."""
    from playwright.sync_api import sync_playwright
    srv, url = _serve()
    shots = OUT / "screenshots"
    shots.mkdir(exist_ok=True)
    print("[screenshots]")
    problems = []
    dist = "window.viewer.camera.position.distanceTo(window.viewer.controls.target)"
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True, args=CHROME_ARGS)
            for theme in ("light", "dark"):
                for vp, (w, h) in VIEWPORTS.items():
                    tag = f"{vp}-{theme}"
                    ctx = browser.new_context(viewport={"width": w, "height": h}, color_scheme=theme,
                                              device_scale_factor=2 if w < 600 else 1, has_touch=w < 600)
                    # the page takes its theme from localStorage.theme, then from the system setting
                    ctx.add_init_script(f"try {{ localStorage.setItem('theme', '{theme}') }} catch (e) {{}}")
                    page = ctx.new_page()
                    errors = []
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                    page.goto(f"{url}?lang={lang}")
                    page.wait_for_function("window.viewer && window.viewer.ready", timeout=120_000)
                    # the opening state: the default view, turning slowly
                    az = "Math.atan2(window.viewer.camera.position.x - window.viewer.controls.target.x, " \
                         "window.viewer.camera.position.z - window.viewer.controls.target.z)"
                    a0 = page.evaluate(az)
                    try:  # software GL can take seconds over its first frames
                        page.wait_for_function(f"Math.abs({az} - {a0}) > 1e-4", timeout=10_000)
                        turning = True
                    except Exception:  # noqa: BLE001
                        turning = False
                    page.screenshot(path=str(shots / f"{tag}-00_page_top.png"))
                    box = page.locator("#stage").bounding_box()
                    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] * 0.55
                    wheel_page = wheel_ctrl = wheel_click = None
                    if vp == "desktop":
                        # wheel over the model: the page scrolls, the camera stays; with Ctrl, or after a click, it zooms
                        page.set_viewport_size({"width": w, "height": 500})
                        box2 = page.locator("#stage").bounding_box()
                        page.mouse.move(box2["x"] + box2["width"] / 2, box2["y"] + 200)
                        d0 = page.evaluate(dist)
                        page.mouse.wheel(0, 240)
                        page.wait_for_timeout(300)
                        wheel_page = (page.evaluate("document.getElementById('main-content').scrollTop") > 0
                                      and abs(page.evaluate(dist) - d0) < 1e-9)
                        page.evaluate("document.getElementById('main-content').scrollTop = 0")
                        page.set_viewport_size({"width": w, "height": h})
                        page.mouse.move(cx, cy)
                        page.keyboard.down("Control")
                        page.mouse.wheel(0, 240)
                        page.keyboard.up("Control")
                        page.wait_for_timeout(300)
                        wheel_ctrl = abs(page.evaluate(dist) - d0) > 1e-6
                        d1 = page.evaluate(dist)
                        page.mouse.click(cx, cy)
                        page.mouse.wheel(0, -240)
                        page.wait_for_timeout(300)
                        wheel_click = page.evaluate("window.viewer.zoomOn") and abs(page.evaluate(dist) - d1) > 1e-6
                        page.screenshot(path=str(shots / f"{tag}-00b_zoom_hint.png"))
                        page.mouse.move(2, 2)
                    else:
                        page.touchscreen.tap(cx, cy)
                    page.wait_for_timeout(200)
                    stopped = not page.evaluate("window.viewer.controls.autoRotate")
                    for i, (name, st) in enumerate(SHOTS, 1):
                        page.evaluate("s => window.viewer.set(s)", st)
                        page.evaluate("document.getElementById('hero').scrollIntoView({block: 'start'})")
                        page.wait_for_timeout(700)
                        page.screenshot(path=str(shots / f"{tag}-{i:02d}_{name}.png"))
                    n = len(SHOTS)
                    # an annotation point: seen from behind, click one, read its note
                    page.evaluate("s => window.viewer.set(s)", dict(view="back", board="taishanpi_3m", addons=[],
                                                                   explode=0, finish="dark"))
                    page.wait_for_timeout(300)
                    seen = page.evaluate("window.viewer.spots.filter(s => s.shown).length")
                    note = ""
                    if seen:
                        page.locator(".hotspot:not(.away)").first.click()
                        page.wait_for_timeout(200)
                        note = page.evaluate("document.getElementById('note').hidden ? '' : "
                                             "document.getElementById('note-title').textContent")
                        page.screenshot(path=str(shots / f"{tag}-{n + 1:02d}_hotspot.png"))
                    front_seen = page.evaluate("""async () => { await window.viewer.set({view: 'front'});
                        return window.viewer.spots.filter(s => s.shown).length; }""")
                    # the folded sections: open both, click a switch on its label
                    page.evaluate("s => window.viewer.set(s)", dict(view="rear"))
                    page.click("#fold-addons-toggle")
                    page.click("#fold-sources-toggle")
                    page.click("#fold-board-toggle")
                    page.evaluate("document.getElementById('fold-addons').scrollIntoView({block: 'start'})")
                    listed = page.evaluate("document.getElementById('downloads').hidden ? -1 : "
                                           "document.querySelectorAll('#download-list a[download]').length")
                    have = (OUT / "downloads" / "downloads.json").is_file()
                    if have != (listed > 0):
                        problems.append(f"{tag}: downloads.json {'present' if have else 'absent'} but the card lists {listed}")
                    if have:
                        page.evaluate("document.getElementById('downloads').scrollIntoView({block: 'end'})")
                        page.wait_for_timeout(200)
                        page.screenshot(path=str(shots / f"{tag}-{n + 4:02d}_downloads.png"))
                        page.evaluate("document.getElementById('fold-addons').scrollIntoView({block: 'start'})")
                    page.wait_for_timeout(300)
                    page.screenshot(path=str(shots / f"{tag}-{n + 2:02d}_details.png"))
                    page.click("label[for=addon-poe_mount]")  # a switch is clicked on its label
                    page.wait_for_timeout(400)
                    if not page.evaluate("window.viewer.state.addons.has('poe_mount')"):
                        problems.append(f"{tag}: clicking the PoE switch label did nothing")
                    page.click("label[for=addon-poe_mount]")
                    facts = page.evaluate("""() => {
                        const m = document.getElementById('main-content'), de = document.documentElement;
                        return {dark: de.classList.contains('pf-v6-theme-dark'),
                                overflow: Math.max(de.scrollWidth - de.clientWidth, m.scrollWidth - m.clientWidth),
                                fonts: [...new Set([...document.fonts].filter(f => f.status === 'loaded')
                                                   .map(f => f.family.replace(/"/g, '')))].sort(),
                                title: getComputedStyle(document.querySelector('.pf-v6-c-title')).fontFamily,
                                card: getComputedStyle(document.querySelector('.pf-v6-c-card')).backgroundColor}; }""")
                    if not {"RedHatDisplay", "RedHatText"} <= {f.replace(" ", "") for f in facts["fonts"]}:
                        problems.append(f"{tag}: PatternFly's Red Hat fonts did not load (loaded: {facts['fonts']})")
                    if facts["dark"] != (theme == "dark"):
                        problems.append(f"{tag}: theme class wrong")
                    if facts["overflow"] > 0:
                        problems.append(f"{tag}: horizontal overflow {facts['overflow']} px")
                    if not turning:
                        problems.append(f"{tag}: the model does not turn while idle")
                    if not stopped:
                        problems.append(f"{tag}: the idle turn did not stop on a click / tap")
                    if vp == "desktop" and not (wheel_page and wheel_ctrl and wheel_click):
                        problems.append(f"{tag}: wheel (page scroll {wheel_page}, Ctrl zoom {wheel_ctrl}, "
                                        f"zoom after a click {wheel_click})")
                    if not seen or not note:
                        problems.append(f"{tag}: annotation points from behind: {seen} shown, note '{note}'")
                    tips = set()
                    if vp == "desktop":  # hover needs a mouse
                        page.evaluate("document.getElementById('hero').scrollIntoView({block: 'start'})")
                        box = page.locator("#stage").bounding_box()
                        for fx in (0.3, 0.4, 0.5, 0.6, 0.7):
                            for fy in (0.3, 0.45, 0.6, 0.75):
                                page.mouse.move(box["x"] + box["width"] * fx, box["y"] + box["height"] * fy)
                                page.wait_for_timeout(60)
                                t = page.evaluate("document.getElementById('tip').hidden ? '' : "
                                                  "document.getElementById('tip-text').textContent")
                                if t:
                                    tips.add(t)
                                    if len(tips) == 3:
                                        page.screenshot(path=str(shots / f"{tag}-{n + 3:02d}_tooltip.png"))
                        if not tips:
                            problems.append(f"{tag}: no hover tooltip")
                    if errors:
                        problems.append(f"{tag}: console errors {errors}")
                    print(f"  {tag}: fonts {facts['fonts']}, overflow {facts['overflow']} px, idle turn {turning}, stops {stopped}, wheel "
                          f"{(wheel_page, wheel_ctrl, wheel_click)}, annotation points {seen} from behind / "
                          f"{front_seen} from the front, note '{note}', {len(tips)} tooltips")
                    ctx.close()
            browser.close()
    finally:
        srv.shutdown()
    for line in problems:
        print("  PROBLEM", line)
    if problems:
        raise SystemExit("screenshot checks failed")


def write_page(manifest):
    """out/viewer/index.html from the template and a manifest."""
    html = TEMPLATE.read_text(encoding="utf-8")
    html = html.replace("__THREE_VERSION__", THREE_VERSION).replace("__PF_VERSION__", PF_VERSION)
    html = html.replace("__MANIFEST__", json.dumps(manifest, ensure_ascii=False, separators=(",", ":"))
                        .replace("</", "<\\/"))
    (OUT / "index.html").write_text(html, encoding="utf-8")


def build(tmp, t_start, finish=FRAME_FINISH):
    print("[case + stand]")
    C = S.build_display_case()
    R = S.build_stand(C)
    L, W = C["layout"], R["to_world"]
    Mw = mat(W(Solid.make_box(1, 1, 1)).location)  # display -> world (tilt + lift)
    Rw = Mw[:3, :3]

    def explode(d):  # display-coords offset (mm) -> glTF offset (m)
        return gl_vec(Rw @ np.array(d, float))

    manifest = {"nodes": {}, "files": {}, "explode": {}, "boards": [], "addons": [], "cats": CATS,
                "finishes": FINISHES, "finish": finish, "checks": {}}

    def to_gl(p):  # display-coords point (mm) -> glTF point (m)
        return gl_vec((Mw @ np.array([*p, 1.0]))[:3])

    # --- core ---------------------------------------------------------------
    frame_l, frame_r, back_l, back_r = C["split"]
    dummy = {"cover_glass": (bi(f"盖板玻璃 {P.COVER_W} × {P.COVER_H} × {P.COVER_T}（[DWG]）",
                                f"Cover glass {P.COVER_W} × {P.COVER_H} × {P.COVER_T} ([DWG])"), "glass", (0, 0, 75)),
             "touch_sensor": (bi(f"触摸 sensor {P.SENSOR_W} × {P.SENSOR_H} × {P.SENSOR_T}（[DWG]）",
                                 f"Touch sensor {P.SENSOR_W} × {P.SENSOR_H} × {P.SENSOR_T} ([DWG])"), "sensor",
                              (0, 0, 50)),
             "lcm": (bi(f"LCM {P.LCM_W} × {P.LCM_H} × {P.LCM_T}（[DWG]/[SPEC]）",
                        f"LCM {P.LCM_W} × {P.LCM_H} × {P.LCM_T} ([DWG]/[SPEC])"), "lcm", (0, 0, 25))}
    core = [("frame_left", bi("边框 左半（PETG）", "Frame, left half (PETG)"), "petg_frame", frame_l, (-30, 0, 0)),
            ("frame_right", bi("边框 右半（PETG）", "Frame, right half (PETG)"), "petg_frame", frame_r, (30, 0, 0)),
            (back_l.label, bi("背板 左半（PETG）", "Back plate, left half (PETG)"), "petg_back",
             S.back_plate_to_assembly(back_l), (-30, 0, -40)),
            (back_r.label, bi(f"背板 右半（PETG，板区螺柱 {P.BOSS_PRINT_D:g} × {P.STANDOFF_H:g}、加强筋和 3 根罩壳立柱"
                              f" Ø{P.LID_PILLAR_D:g} 一体打印，自攻底孔 {P.SELF_TAP_HOLE:g}）",
                              f"Back plate, right half (PETG; board bosses {P.BOSS_PRINT_D:g} × {P.STANDOFF_H:g}, ribs "
                              f"and three Ø{P.LID_PILLAR_D:g} cover pillars printed on, self-tap pilot "
                              f"{P.SELF_TAP_HOLE:g})"), "petg_back",
             S.back_plate_to_assembly(back_r), (30, 0, -40))]
    if C.get("cover") is not None:
        import board_cover as BCV
        lid = BCV.cover_to_assembly(BCV.build_cover(L, posts=False), L)
        core.append(("board_cover", bi(f"板区罩壳（盖板，用 3 颗 M2.5×{P.LID_SCREW_L} 自攻螺丝拧在背板一体打印的 3 根立柱上；"
                                       "盖板下的短柱压在板子螺丝头上）",
                                       f"Board cover (lid, three M2.5×{P.LID_SCREW_L} self-tapping screws into three "
                                       "pillars printed with the back plate; its short posts rest on the board "
                                       "screws' heads)"), "petg", lid,
                     (0, 0, -230)))
    for d in C["dummy"]:
        label, cat, ex = dummy[d.label]
        core.append((d.label, label, cat, d, ex))
    core += display_extras(L)
    core.append(touch_adapter(L))
    for pid, _, _, _, ex in core:
        manifest["explode"][pid] = explode(ex)
    parts = [(pid, label, cat, W(shape)) for pid, label, cat, shape, _ in core]
    parts.append(("stand", bi("支架（PETG，VESA 75 / M4）", "Stand (PETG, VESA 75 / M4)"), "petg_stand", R["stand"]))
    manifest["explode"]["stand"] = explode((0, 0, -190))
    write_group("core", parts, tmp, manifest,
                raw_check=lambda raw: manifest["checks"].update(stand=check_stand_mesh(raw, R["stand"], L)))

    # --- standoffs: one set per hole pattern --------------------------------
    D = bay_to_display(L)
    sets = {"bay": [(x, y) for b, x, y in L["board_holes"] if b.name == "bay"]}
    for b in B.ENABLED_BOARDS:
        own = [(x, y) for bb, x, y in L["board_holes"] if bb.name == b.name]
        if own:
            sets[b.name] = own
    parts, so_h = [], None
    for key, pos in sets.items():
        shape, so_h = standoffs(L, pos)
        if shape is None:
            continue
        label = bi(f"罩壳立柱 × {len(pos)}（和盖板一体打印，{'58 × 49 孔位' if key == 'bay' else key + ' 孔位'}）",
                   f"Cover posts × {len(pos)} (printed with the lid, "
                   f"{'58 × 49 hole pattern' if key == 'bay' else key + ' hole pattern'})")
        parts.append((f"standoffs_{key}", label, "petg", W(shape)))
        manifest["explode"][f"standoffs_{key}"] = explode((0, 0, -230))  # with the lid: printed on it
    write_group("standoffs", parts, tmp, manifest)

    # --- boards -------------------------------------------------------------
    print("[boards]")
    board_ex = explode((0, 0, -135))

    def add_board(board, label, kind, source, file_key, note=None, bid=None):
        """label, source, note: {zh, en}; kind: "真实" / "简化" / "占位" (real / simplified / placeholder)."""
        check_board_holes(L, board, D)
        manifest["boards"].append({
            "id": bid or board.name, "label": label, "kind": kind, "source": source, "file": file_key,
            "note": note or bi("", ""), "alert": PI5_ALERT if board.name == "raspberry_pi_5" else None,
            "standoffs": f"standoffs_{board.name}" if board.name in sets else "standoffs_bay",
            "explode": board_ex})

    def placeholder(board, prefix, label, why, bid=None):
        ps = placeholder_board(board, prefix, label, bi("占位", "placeholder"))
        key = f"board_{bid or board.name}"
        write_group(key, [(a, b_, c, D * s) for a, b_, c, s in ps], tmp, manifest, to_world=W)
        add_board(board, label, "占位", why, key, bid=bid)

    for name, label, prefix in (("taishanpi_3m", bi("泰山派 3M (RK3576)", "TaishanPi 3M (RK3576)"), "t3m"),
                                ("taishanpi_1m", bi("泰山派 1M (RK3566)", "TaishanPi 1M (RK3566)"), "t1m")):
        board = B.ALL_BOARDS[name]
        try:
            got = lceda_board(name, label, prefix)
        except Exception as e:  # noqa: BLE001
            print(f"  {name}: LCEDA project unusable ({type(e).__name__}: {e})")
            got = None
        if got is None:
            placeholder(board, prefix, label, bi(f"未找到 {LCEDA[name][0]} 下的 LCEDA 工程：只画 boards.py 的外形和接口",
                                                 f"No LCEDA project found under {LCEDA[name][0]}: only the outline "
                                                 "and connectors from boards.py are drawn"))
            continue
        ps, stats, geo = got
        board_overlay(name, label["zh"], geo, stats, OUT / "screenshots" / f"overlay_{name}.png")
        manifest.setdefault("placement", {})[name] = {k: v for k, v in stats.items() if k.startswith("placement")}
        place = D * native_1m_to_bay() if name == "taishanpi_1m" else D
        write_group(f"board_{name}", [(a, b_, c, place * s) for a, b_, c, s in ps], tmp, manifest, to_world=W)
        n_ass = stats.get("height: ASSUMED", 0)
        src = bi(f"厂商 LCEDA Pro PCB 工程（{stats['file']}，仓库外）：板外形、孔位、{stats['components']} 个元件的位置/层/"
                 f"角度/封装外形 → 包络盒。工程内不含 3D 实体（只有在线库 uuid）。高度：{stats['components'] - n_ass} 个有依据"
                 f"（boards.py 数据手册 / 3D 模型尺寸 / 封装名），{n_ass} 个按封装类别 ASSUMED。"
                 "摆放规则（顶层只旋转，底层先 Y 镜像再旋转）已用铜皮核对：见 screenshots/overlay_" + name + ".png。",
                 f"The vendor's LCEDA Pro PCB project ({stats['file']}, kept outside the repo): board outline, holes, "
                 f"and the position, layer, angle and footprint outline of {stats['components']} components, turned "
                 "into envelope boxes. The project holds no 3D bodies (only online-library UUIDs). Heights: "
                 f"{stats['components'] - n_ass} from a source (boards.py datasheets, 3D model size, package name), "
                 f"{n_ass} ASSUMED per package class. The placement rule (top side: rotate only; bottom side: mirror "
                 "in Y, then rotate) is checked against the copper: see screenshots/overlay_" + name + ".png.")
        add_board(board, label, "简化", src, f"board_{name}")
        print(f"    {name}: {stats}")

    pi = pi_board()
    try:
        raw = tmp / "board_raspberry_pi_5.raw.glb"
        A, info = pi5_step_to_glb(raw, pi)
        wrap_root(raw, Mw @ mat(D) @ mat(A))
        out = OUT / "board_raspberry_pi_5.glb"
        t0, t1 = pack(raw, out, keep_names=False, tri_budget=PI_TRIS)
        manifest["files"]["board_raspberry_pi_5"] = {"file": out.name, "bytes": out.stat().st_size, "triangles": t1,
                                                     "triangles_raw": t0, "parts": 1}
        print(f"  {out.relative_to(ROOT)}: official STEP {info}, {t0} -> {t1} triangles, "
              f"{out.stat().st_size / 1024:.0f} KiB")
        add_board(pi, bi("树莓派 5", "Raspberry Pi 5"), "真实",
                  bi(f"Raspberry Pi Ltd 官方 STEP：{PI5_STEP['file']}（{PI5_STEP['url']}，sha256 {PI5_STEP['sha256'][:16]}…，"
                     f"{PI5_STEP['licence']}）。网格由 {t0} 简化到 {t1} 个三角形；颜色来自 STEP。",
                     f"Raspberry Pi Ltd's official STEP: {PI5_STEP['file']} ({PI5_STEP['url']}, sha256 "
                     f"{PI5_STEP['sha256'][:16]}…, {PI5_STEP['licence']}). Mesh simplified from {t0} to {t1} triangles; "
                     "colours from the STEP."),
                  "board_raspberry_pi_5",
                  note=bi("官方模型仅供外观和装配参考，不保证精度（MIT 许可，见同目录 LICENSE-raspberry-pi-5-step.txt）",
                          "The official model is for appearance and fit reference only; accuracy is not guaranteed "
                          "(MIT licence, see LICENSE-raspberry-pi-5-step.txt in the same folder)"),
                  bid="raspberry_pi_5")
        manifest["pi5_step"] = {k: str(v) for k, v in PI5_STEP.items() if k != "path"}
    except Exception as e:  # noqa: BLE001
        print(f"  raspberry_pi_5: official STEP unusable ({type(e).__name__}: {e})")
        placeholder(pi, "rpi5", bi("树莓派 5", "Raspberry Pi 5"),
                    bi(f"官方 STEP 不可用（{e}）：只画 boards.py 的外形",
                       f"Official STEP unavailable ({e}): only the outline from boards.py is drawn"),
                    bid="raspberry_pi_5")
        pass

    placeholder(B.DRIVER_BOARD, "drv", bi("驱动板（未设计）", "Driver board (not designed yet)"),
                bi("驱动板还没设计：boards.DRIVER_BOARD 的外形、孔位和接口约束位置（docs/driver-board-constraints.md），"
                   "接口尺寸均为 ASSUMED",
                   "The driver board is not designed yet: outline, holes and connector keep-out positions from "
                   "boards.DRIVER_BOARD (docs/driver-board-constraints.md); all connector sizes are ASSUMED"))

    # --- cables: the DSI FFC and the touch extension of every board, in one file; the page shows the
    #     fitted board's pair and moves it with the board ----------------------------------------------
    manifest["cables"], cable_parts = {}, []
    for b in B.ENABLED_BOARDS:
        got = board_cables(L, b)
        if got:
            manifest["cables"][b.name] = [pid for pid, *_ in got]
            cable_parts += got
            for pid, *_ in got:
                manifest["explode"][pid] = board_ex
    if cable_parts:
        write_group("cables", cable_parts, tmp, manifest, to_world=W)

    # --- removable case feet (core part, fitted only to lie the case flat) ---
    if C.get("feet"):
        fp = [(f.label, bi(f"外壳脚 {i + 1}（可拆，PETG；平放时装上）",
                           f"Case foot {i + 1} (removable, PETG; fitted to lie the case flat)"), "petg", f, (0, 0, -60))
              for i, f in enumerate(C["feet"])]
        for pid, _, _, _, ex in fp:
            manifest["explode"][pid] = explode(ex)
        write_group("case_feet", [(a, b_, c, s_) for a, b_, c, s_, _ in fp], tmp, manifest, to_world=W)
        manifest["addons"].append({"id": "case_feet", "label": bi("外壳脚（可拆，平放用）",
                                                                  "Case feet (removable, for lying flat)"),
                                   "file": "case_feet",
                                   "needs": None})

    # --- optional modules ---------------------------------------------------
    print("[optional modules]")
    addon_label = {"poe_mount": bi("PoE 位", "PoE splitter mount")}
    built = addon_parts(load_addons(), C)
    for key in ADDON_MODULES:
        if key not in built:
            continue
        ps = built[key]
        for pid, _, _, _, ex in ps:
            manifest["explode"][pid] = explode(ex)
        write_group(f"addon_{key}", [(a, b_, c, s) for a, b_, c, s, _ in ps], tmp, manifest, to_world=W)
        manifest["addons"].append({"id": key, "label": addon_label[key], "file": f"addon_{key}", "needs": None})

    # --- page ---------------------------------------------------------------
    bb = R["assembly"].bounding_box()
    lo, hi = gl_vec((bb.min.X, bb.min.Y, bb.min.Z)), gl_vec((bb.max.X, bb.max.Y, bb.max.Z))
    manifest["scene"] = {
        "min": [min(a, b) for a, b in zip(lo, hi)], "max": [max(a, b) for a, b in zip(lo, hi)],
        "front": gl_vec(Rw @ np.array([0, 0, 1000.0])),  # unit vector out of the glass
        "up": gl_vec(Rw @ np.array([0, 1000.0, 0])),  # the display's own +Y
        "tilt_deg": P.TILT_DEG}
    manifest["board"] = B.selected().name if hasattr(B, "selected") else manifest["boards"][0]["id"]  # params.BOARD
    manifest["screen"] = screen_quad(L, to_gl)
    manifest["hotspots"] = hotspots(L, to_gl, gl_vec(Rw @ np.array([0, 0, -1000.0])))
    st = manifest["checks"]["stand"]
    no_cables = [b for b in manifest["boards"] if b["id"] not in manifest["cables"]]
    manifest["notes"] = [  # engineering notes, shown folded at the foot of the page: [{zh, en} term, {zh, en} text]
        [bi("外壳、支架", "Case, stand"),
         bi("build123d 装配体直接导出（src/stand.py 的 build_display_case 和 build_stand），每个零件一个网格。",
            "Exported straight from the build123d assembly (build_display_case and build_stand in src/stand.py), "
            "one mesh per part.")],
        [bi("屏幕", "Display"),
         bi("按 params.py 里 DWG 和规格书的尺寸建模：盖板玻璃、触摸 sensor、LCM、FPC 区和触摸 FPC 尾巴。"
            "屏幕上的画面是页面自己画的通用看板示意，不是任何产品的界面。",
            "Modelled to the drawing (DWG) and datasheet dimensions in params.py: cover glass, touch sensor, LCM, "
            "FPC zone and touch FPC tail. The picture on the screen is a generic dashboard drawn by this page, "
            "not any product's UI.")],
        [bi("排线", "Cables"),
         bi(f"DSI FFC（{DSI_FFC['pins']}P，{DSI_FFC['pitch']:g} mm 间距，宽 {DSI_FFC['width']:g}，厚 {DSI_FFC['t']:g}，"
            f"原装线长 {DSI_FFC['stock_len']:g} mm）从背板的 LCM 槽穿出；触摸 FPC 从底部的触摸槽出来，平铺在背板上到 6P 转接板，"
            "再用 6P 延长线接到板子。两条线都按 stand.board_connector_report 检查过的走线画，折弯画成直角，只画当前这块板的。"
            + "".join(f"{b['label']['zh']}没有可画的走线（boards.py 里没有它的 DSI / 触摸座位置）。" for b in no_cables),
            f"The DSI FFC ({DSI_FFC['pins']}P, {DSI_FFC['pitch']:g} mm pitch, {DSI_FFC['width']:g} wide, "
            f"{DSI_FFC['t']:g} thick, stock length {DSI_FFC['stock_len']:g} mm) leaves through the LCM slot in the "
            "back plate. The touch FPC comes out of the touch slot at the bottom, lies flat on the back plate to the "
            "6P adapter, and a 6P extension runs on to the board. Both follow the routes checked by "
            "stand.board_connector_report, with square bends, and only the fitted board's pair is shown."
            + "".join(f" {b['label']['en']}: no route drawn (boards.py has no DSI / touch connector position "
                      "for it)." for b in no_cables))],
        [bi("支架网格核对", "Stand mesh check"),
         bi(f"GLB 里的支架和 build123d 实体一致：{st['triangles']} 个三角形，体积 {st['volume_glb']:g} mm³"
            f"（实体 {st['volume_solid']:g}），包围盒 {' × '.join(f'{v:g}' for v in st['bbox_glb'])} mm，"
            f"宽度中点的截面 {st['section_glb']:g} mm²（实体 {st['section_solid']:g}）。它是四杆侧面轮廓沿 X 拉伸 "
            f"{st['width']:g} mm 的零件，侧面轮廓有 {st['open_share'] * 100:.0f}% 是空的；从正后方只能看到后杆的整面，所以像一块板。",
            f"The stand in the GLB matches the build123d solid: {st['triangles']} triangles, volume "
            f"{st['volume_glb']:g} mm³ (solid {st['volume_solid']:g}), bounding box "
            f"{' × '.join(f'{v:g}' for v in st['bbox_glb'])} mm, cross-section at mid-width {st['section_glb']:g} mm² "
            f"(solid {st['section_solid']:g}). It is a four-bar side profile extruded {st['width']:g} mm along X, "
            f"and {st['open_share'] * 100:.0f}% of that profile is open; seen straight from behind only the full "
            "face of the rear bar shows, which is why it looks like a plate.")],
        [bi("颜色", "Colours"),
         bi("边框、背板、罩壳和支架的颜色只是展示用的配色，不代表某种具体的耗材。",
            "The colours of the frame, back plate, cover and stand are for display only and do not stand for any "
            "particular filament.")],
    ]
    manifest["build"] = {"three": THREE_VERSION, "gltfpack": GLTFPACK_VERSION, "patternfly": PF_VERSION,
                         "date": time.strftime("%Y-%m-%d"), "standoff_h": so_h,
                         "tray": False, "commit": build_commit()}
    write_page(manifest)
    lic = REF / "rpi5" / "step" / "LICENSE.txt"  # the Pi 5 STEP's MIT licence ships next to its model
    if lic.exists():
        shutil.copy2(lic, OUT / "LICENSE-raspberry-pi-5-step.txt")
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "README.md").write_text(README_SNIPPET, encoding="utf-8")

    total = 0
    print("[out/viewer]")
    for f in sorted(OUT.iterdir()):
        if f.is_file() and f.suffix in (".html", ".glb"):
            total += f.stat().st_size
            print(f"  {f.name:32s} {f.stat().st_size / 1024:8.1f} KiB")
    print(f"  page + models: {total / 1024 / 1024:.2f} MiB (limit 10), built in {time.time() - t_start:.0f} s")
    if total > 10 * 1024 * 1024:
        raise SystemExit("page + models exceed 10 MiB")


README_SNIPPET = """# 3D 预览 (out/viewer)

由 `tools/build_viewer.py` 生成，模型直接来自 build123d 装配体。

```
.venv/bin/python tools/build_viewer.py      # 重新生成 index.html + *.glb
python3 -m http.server -d out/viewer        # 然后打开 http://localhost:8000/
```

直接双击 `index.html`（file://）时浏览器会拦截模型的 fetch，所以要用上面的本地服务器。
three.js 和 PatternFly 6 的 CSS 从 cdn.jsdelivr.net 加载（版本写死），打开时需要联网。
加 `--screenshots` 会用无头 Chrome 截图到 `out/viewer/screenshots/`（浅色/深色 × 桌面/手机宽度）。
加 `--renders` 导出 4 张 1920 宽的静态图到 `out/viewer/renders/`（正面亮屏、斜视、背面、爆炸图，浅色纯色背景）。

树莓派 5 的模型来自 Raspberry Pi Ltd 官方 STEP（MIT 许可，见 manifest.json 里的 pi5_step）；
泰山派 3M / 1M 是按厂商 PCB 工程生成的简化包络模型
（摆放核对图见 `screenshots/overlay_*.png`）；驱动板是占位模型。

页面有中文 / English 切换（masthead 右侧）；`?lang=en` 或 `?lang=zh` 直接指定语言。
"""

if __name__ == "__main__":
    main()
