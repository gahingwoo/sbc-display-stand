"""Collect the CORE STL files and the three glass-gap test strips into
out/print/, write out/print/PRINT.md (the print sheet) and zip both into
out/sbc-display-stand-print.zip.

    .venv/bin/python export.py              # first: (re)build the STLs
    .venv/bin/python tools/print_pack.py

Each STL is already in its print orientation and checked by export.py: it
fits the 220 x 220 bed and has no overhang over 45 degrees, so it needs no
supports. Slicer settings below are RECOMMENDATIONS for a 0.4 mm nozzle
and PETG; they are not tested values.
"""

import shutil
import struct
import sys
import zipfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import params as P  # noqa: E402

OUT = ROOT / "out"
PACK = OUT / "print"
ZIP = OUT / "sbc-display-stand-print.zip"

# (order, file stem, qty, part, orientation, layer, walls, infill, note)
PARTS = [
    (1, "strip_test_c015", 1, "玻璃间隙测试条 0.15", "平放，按导出方向", "0.2", 3, "20%",
     "三条一起打；把盖板玻璃短边放进去，选最合适的一条"),
    (1, "strip_test_c025", 1, "玻璃间隙测试条 0.25（当前 GLASS_CLEARANCE）", "平放，按导出方向", "0.2", 3, "20%", ""),
    (1, "strip_test_c035", 1, "玻璃间隙测试条 0.35", "平放，按导出方向", "0.2", 3, "20%", ""),
    (1, "test_selftap_bosses", 1, "自攻螺柱测试条（底孔 2.0 / 2.1 / 2.2 / 2.3）", "底板朝下，螺柱朝上", "0.2", 4, "40% gyroid",
     "和背板螺柱同高同径；边上刻痕 1–4 对应四种底孔。各拧一颗 M2.5 自攻螺丝，选咬得紧又不裂的，写进 SELF_TAP_HOLE"),
    (2, "frame_left", 1, "边框 左半", "背面朝下，玻璃槽朝上", "0.2", 4, "40% gyroid",
     "热熔螺母凸台需要 ≥ 4 圈外墙；建议加 brim（C 形半框易翘）"),
    (2, "frame_right", 1, "边框 右半", "背面朝下，玻璃槽朝上", "0.2", 4, "40% gyroid", "同左半"),
    (3, "back_plate_left", 1, "背板 左半", "内表面朝下", "0.2", 4, "100%", "和右半同样的参数"),
    (3, "back_plate_right", 1, "背板 右半（板区螺柱和加强筋一体）", "内表面朝下，螺柱、加强筋和护边朝上", "0.2", 4,
     "100%", "必须实心：变形校核按实心 PETG 算的。等效做法：4 圈墙（0.45 线宽）+ 顶/底各 6 层（0.2 层高，"
     "2.4 mm 板厚正好全是实心层）；1.6 mm 的筋两侧各 2 圈墙就填满，Ø6 螺柱壁 1.9 mm 4 圈墙填满，"
     "所以 4 圈墙 + 6/6 层和 100% 填充打出来一样。不要用低填充：筋和板的刚度会掉。建议加 brim（单侧有护边和加强筋，易翘）"),
    (5, "stand", 1, "支架", "侧放，轮廓面贴床，M4 孔是泪滴形朝上", "0.2", 5, "50% gyroid", "受力件"),
    (5, "BOARD_COVER", 1, "板区罩壳（盖板，带 4 根立柱）", "盖板顶面朝下，立柱朝上", "0.2", 4, "30% gyroid",
     "立柱立在板子上；M2.5 × 30 自攻螺丝穿过盖板、立柱、板子拧进背板螺柱，同时固定盖板和板子。"
     "文件按孔位分两种：58 × 49（树莓派 5、泰山派 3M、驱动板）和泰山派 1M"),
    (6, "case_foot", 4, "可拆外壳脚", "座面朝下，沉孔朝上", "0.2", 4, "40% gyroid",
     "平放时装上，立着/挂墙时拆下；M2.5 × 6（和边框同一种）从脚端拧进座里的热熔螺母"),
]


def _cover_file():
    """The board cover file for params.BOARD (one per hole set)."""
    import board_cover as BCV
    import boards as B
    import stand as S
    L = S.case_layout()
    return BCV.variant_for(L, B.selected())


PARTS = [tuple([r[0], _cover_file() if r[1] == "BOARD_COVER" else r[1], *r[2:]]) for r in PARTS]


def stl_info(path):
    """Bounding box (mm) and enclosed volume (cm^3) of a binary STL."""
    data = path.read_bytes()
    n = struct.unpack_from("<I", data, 80)[0]
    lo, hi, vol = [1e9] * 3, [-1e9] * 3, 0.0
    for i in range(n):
        v = struct.unpack_from("<12f", data, 84 + 50 * i)[3:]
        a, b, c = v[0:3], v[3:6], v[6:9]
        for p in (a, b, c):
            for k in range(3):
                lo[k] = min(lo[k], p[k])
                hi[k] = max(hi[k], p[k])
        vol += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
                + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6.0
    return [h - l for l, h in zip(lo, hi)], abs(vol) / 1000.0


def main():
    if not P.FDM:
        sys.exit(f"print pack is for MANUFACTURE = fdm (now {P.MANUFACTURE}): machined / moulded parts are the "
                 f"STEP files in out/{P.MANUFACTURE}/")
    missing = [s for _, s, *_ in PARTS if not (OUT / f"{s}.stl").exists()]
    if missing:
        sys.exit("missing STL (run export.py first): " + ", ".join(missing))
    if PACK.exists():  # never delete: move an older pack aside
        old = OUT / "old" / f"print_{date.today():%Y%m%d}"
        i = 1
        while old.exists():
            old = OUT / "old" / f"print_{date.today():%Y%m%d}_{i}"
            i += 1
        old.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(PACK), str(old))
    PACK.mkdir(parents=True)
    rows = []
    total = 0.0
    for order, stem, qty, name, orient, layer, walls, infill, note in PARTS:
        src = OUT / f"{stem}.stl"
        shutil.copy2(src, PACK / src.name)
        size, vol = stl_info(src)
        grams = vol * P.PRINT_DENSITY * qty
        total += grams
        rows.append((order, src.name, qty, name, orient, layer, walls, infill, size, grams, note))

    md = [
        "# 打印清单（核心零件）",
        "",
        f"生成：`tools/print_pack.py`，{date.today():%Y-%m-%d}。STL 来自 `export.py`，已是打印朝向，"
        f"每个都检查过：能放进 {P.BED_W:.0f} × {P.BED_D:.0f} 热床，没有超过 {P.MAX_OVERHANG_DEG:.0f}° 的悬垂。",
        "",
        f"- 材料：全部 **{P.MATERIAL}**。",
        "- 支撑：**全部不需要**。",
        "- 喷嘴：按 0.4 mm 给的建议。",
        "- 层高、外墙圈数、填充率都是**建议值**，没有实测验证。",
        "- 温度、速度、冷却：按耗材厂家的 PETG 参数。",
        "",
        "## 先后顺序",
        "",
        "1. **先打 3 条玻璃间隙测试条**（strip_test_c015 / c025 / c035）。",
        "   - 把盖板玻璃短边放进每条的槽里，选能放进去又不晃的那条。",
        f"   - 当前模型用的是 `GLASS_CLEARANCE` = {P.GLASS_CLEARANCE:g} mm。",
        "   - 如果选中的不是 0.25：改 `src/params.py` 里的 `GLASS_CLEARANCE`，重新跑 `export.py` 和"
        " `tools/print_pack.py`，**然后再打边框**。",
        "2. 边框左右两半。",
        "3. 背板左右两半。",
        "4. 板托。",
        "5. 支架、板区罩壳。",
        "6. 可拆外壳脚（4 个）。",
        "",
        "## 零件",
        "",
        "| 顺序 | 文件 | 数量 | 零件 | 打印朝向 | 层高 (mm) | 外墙圈数 | 填充 | 支撑 | 外形 (mm) | 约重 (g, 实心上限) | 备注 |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for order, fn, qty, name, orient, layer, walls, infill, size, grams, note in rows:
        md.append(f"| {order} | `{fn}` | {qty} | {name} | {orient} | {layer} | {walls} | {infill} | 不需要 | "
                  f"{size[0]:.0f} × {size[1]:.0f} × {size[2]:.0f} | {grams:.0f} | {note} |")
    md += [
        "",
        f"耗材合计约 {total:.0f} g。这是按实心体积 × {P.PRINT_DENSITY:g} g/cm³ 算的上限，"
        "实际按上面的填充率会少一些。",
        "",
        "## 打印后",
        "",
        f"- 热熔螺母 M2.5 × {P.INSERT_LENGTH:g}：压进边框凸台（从背面）、板托的铜柱座和 4 个脚座。"
        "不要压太深，边框里螺母孔尖端离玻璃台阶只有 1.9 mm。",
        "- 五金、FFC、电子件见 `docs/BOM.md`（核心 BOM）。",
        "- 可选的 PoE 位不在这个包里，见 `addons/poe-mount/`。",
        "",
    ]
    (PACK / "PRINT.md").write_text("\n".join(md), encoding="utf-8")

    if ZIP.exists():
        ZIP.rename(OUT / "old" / f"{ZIP.stem}_{date.today():%Y%m%d}_{int(ZIP.stat().st_mtime)}.zip")
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(PACK.iterdir()):
            z.write(f, f"print/{f.name}")
    print(f"wrote {PACK.relative_to(ROOT)}/ ({len(rows)} STL + PRINT.md) and {ZIP.relative_to(ROOT)} "
          f"({ZIP.stat().st_size / 1e6:.1f} MB); ~{total:.0f} g PETG (solid upper bound)")


if __name__ == "__main__":
    main()
