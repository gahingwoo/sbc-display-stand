"""PoE splitter mount add-on: the cradle, the back plate half with its four
screw holes, and every check (plan, table, stand, tip with the splitter
mass, USB-C cable route).

    .venv/bin/python addons/poe-mount/export.py

The core back plate has no PoE holes. This script exports its own variant of
the back plate half that carries the cradle (back_plate_<half>_poe), built by
the core with four extra holes, so the core stays unchanged.
Writes out/addons/poe-mount/ and addons/poe-mount/BOM.md.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import addon_common as A  # noqa: E402

import poe_mount as PM  # noqa: E402
import poe_params as P  # noqa: E402
import stand as S  # noqa: E402

E = A.E


def main():
    A.out_dir("poe-mount")
    print("[PoE splitter mount add-on]")
    C0 = S.build_display_case()
    M = PM.mount_layout(C0["layout"])
    holes = [(x, y, P.SCREW_CLEAR_D) for x, y in M["screws"]]
    C = S.build_display_case(extra_holes=holes)
    L = C["layout"]
    S.board_connector_report(L)  # FFC bands for the route check
    sw, sl, sh = P.POE_SPLITTER
    x0, y0, x1, y1 = M["footprint"]
    print(f"  splitter {sw:g} x {sl:g} x {sh:g} (ASSUMED, 802.3af PoE -> USB-C dongle class), RJ45 down; "
          f"cradle {x1 - x0:.1f} x {y1 - y0:.1f} at ({x0:.2f}, {y0:.2f}), floor {M['floor']:.1f}, "
          f"2 cable ties ({P.POE_TIE[0]:g} mm, ASSUMED), {len(M['screws'])} x M2.5x{P.POE_SCREW_L} from inside "
          "into inserts at " + ", ".join(f"({x:.1f}, {y:.1f})" for x, y in M["screws"]))
    for line in M["plan_checks"]:
        print("  ", line)
    R = S.build_stand(C, extra_masses=PM.mass_items)  # tip check with the splitter + cradle masses
    r = R["report"]
    for name, m, com, margin, ahead, behind in r["cases"]:
        print(f"  tip, {name}: {m:.0f} g, CoM ({com[0]:.1f}, {com[1]:.1f}, {com[2]:.1f}), {margin:.1f} mm inside "
              "the support area")
    print("  side-to-side: " + ", ".join(f"{n} {v:.1f} mm" for n, v in r["lateral"])
          + f" (min {P.LATERAL_MARGIN:g}, asserted)")
    wp, wo = PM.world_checks(M, R, C)
    for line in wo:
        print("  OK     ", line)
    for line in wp:
        print("  FAILED ", line)
    print(f"  (a straight USB-C plug instead of the short exit would put the RJ45 plug space at "
          f"{M['table_straight_plug']:.2f} mm: below the table, so it is not supported)")
    rp, rw, ro = PM.usbc_routes(L, M)
    print(f"  USB-C cable (d {P.POE_USBC_CABLE_D:g}, {P.POE_USBC_CABLE_LEN:g} mm, ASSUMED):")
    for line in ro:
        print("  OK     ", line)
    for line in rp:
        print("  FAILED ", line)
    for line in rw:
        print("  WARNING", line)
    print("  WARNING driver board: the splitter takes J_USBC (power only), so video comes in over mini HDMI")
    print("  WARNING with the splitter on the back the case no longer hangs flat on the keyholes")
    part = PM.build_mount(M)
    pp = PM.mount_to_print(part)
    E.write_step(pp, part.label)
    E.write_stl(pp, part.label)
    # the back plate half that carries the cradle, with the four holes
    half = "left" if x1 <= L["split_back"] else "right"
    split = {p.label: p for p in C["split"]}
    hp = split[f"back_plate_{half}"]
    hp.label = f"back_plate_{half}_poe"
    E.write_step(hp, hp.label)
    E.write_stl(hp, hp.label)
    n = len(M["screws"])
    A.write_bom("poe-mount", "PoE splitter mount", [
        ("Printed: poe_mount.stl (PETG)", 1, "plate side down, as exported"),
        (f"Printed: back_plate_{half}_poe.stl (PETG), replaces the core back_plate_{half}", 1,
         "same part + 4 holes for the cradle"),
        ("PoE splitter 802.3af → USB-C 5 V, ≤ %g × %g × %g (ASSUMED class), RJ45 jack" % P.POE_SPLITTER, 1,
         "measure the one you buy"),
        ("M2.5 × %d + washer" % P.POE_SCREW_L, n, "from inside the case into the cradle's inserts"),
        ("M2.5 heat-set insert, %g long" % P.INSERT_LENGTH, n, "cradle floor"),
        ("Cable tie %g mm wide (ASSUMED)" % P.POE_TIE[0], 2, "splitter → cradle"),
        ("USB-C cable, power only, %g mm (ASSUMED)" % P.POE_USBC_CABLE_LEN, 1,
         "splitter → board power input; splitter end: pigtail or right-angle plug"),
    ])
    A.finish(wp + rp)


if __name__ == "__main__":
    main()
