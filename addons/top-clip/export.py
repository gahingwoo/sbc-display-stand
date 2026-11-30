"""Top module clip add-on: build, check and export all four variants.

    .venv/bin/python addons/top-clip/export.py

Writes out/addons/top-clip/top_clip_<variant>.step/.stl and
preview_clip_<variant>.svg, and addons/top-clip/BOM.md. Checks: snap strain,
the arm fits the core's TOP_EDGE_KEEP band (clip_params), camera FFC reach
per board, no interference with the case (frame, back plate, board tray,
glass stack).
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import addon_common as A  # noqa: E402

from build123d import ExportSVG, LineType, Pos  # noqa: E402

import clip_params as P  # noqa: E402
import stand as S  # noqa: E402
import top_clip as TC  # noqa: E402

E = A.E


def clip_views(L, T, out):
    """Each variant: isometric view and the view along X, hidden lines dotted."""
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
        e.write(out / f"preview_clip_{v}.svg")


def main():
    out = A.out_dir("top-clip")
    print("[top module clip add-on]")
    C = S.build_display_case()
    L = C["layout"]
    S.board_connector_report(L)
    T = TC.clip_layout(L)
    eps, calc = T["strain"]
    print(f"  snap arm: cantilever, t {P.CLIP_ARM_T:g}, undercut {P.CLIP_HOOK:g} (= core TOP_RAIL_H), "
          f"free length {P.CLIP_ARM_L:g}: {calc}")
    print(f"  arm fits the core's top-edge band TOP_EDGE_KEEP {P.TOP_EDGE_KEEP:.2f} mm (asserted in clip_params)")
    if T["cam_range"]:
        lo, hi = T["cam_range"]
        for bname, b in T["boards"].items():
            path = b[0]
            print(f"  camera FFC ({TC.cam_fpc_len(bname):g} mm) from {bname} {path[0].name}: camera X allowed "
                  f"{lo:.1f}..{hi:.1f}, chosen {T['cam_x']:.1f} "
                  f"({TC.camera_length(path, T['cam_x'], L['outline'][3]):.1f} mm)")
    for w in T["warnings"]:
        print("  WARNING", w)
    print("  driver board mode has no CSI: use sensors_only or blank")
    print(f"  front lip stays {T['lip_on_ink']:.1f} mm above the visible area (on the ink border)")
    case = [C["frame"], C["back_asm"]] + C["dummy"] + ([C["tray"]] if C["tray"] is not None else [])
    for v in P.TOP_CLIP_VARIANTS:
        part = TC.build_clip(L, T, v)
        hits = S.interference([part], case)
        x0, x1 = T["spans"][v]
        print(f"  {v}: X {x0:.1f}..{x1:.1f}, snap arm segments "
              + ", ".join(f"{a:.1f}..{b:.1f}" for a, b in T["segments"][v])
              + "; interference: " + ("none" if not hits else "; ".join(f"{a} x {b} {vv:.2f}" for a, b, vv in hits)))
        if hits:
            raise RuntimeError(f"top clip {v} interferes with the case")
        E.write_step(part, part.label)
        E.write_stl(TC.clip_to_print(part), part.label)
    clip_views(L, T, out)
    A.write_bom("top-clip", "top module clip", [
        ("Printed: top_clip_<variant>.stl (PETG), one of camera_only / sensors_only / both / blank", 1,
         "on its side, X up (as exported); no supports"),
        ("Camera module %g × %g × %g (ASSUMED outline)" % P.CAM_MODULE, "camera variants", "lens window Ø%g" % P.CAM_LENS_D),
        ("Camera FFC, %g mm (brief value, ASSUMED part)" % P.CAM_FPC_LEN, "camera variants", "TaishanPi 3M CSI"),
        ("Camera FFC for TaishanPi 1M: 30P 0.5 mm, %g mm (ASSUMED: next stock length; the route needs 92.7 mm; "
         "no camera / FFC spec chosen)" % P.CAM_FPC_LEN_BOARD["taishanpi_1m"], "camera variants, 1M", "1M FPC1"),
    ], ["Nothing to screw: the clip snaps onto the core's top-edge rail."])
    A.finish([])


if __name__ == "__main__":
    main()
