"""Derive the driver-board design constraints from the case and write
docs/driver-board-constraints.md.

The driver board is not designed yet. This sweeps every possible position of
the USB-C and mini HDMI receptacles along the four board edges (both board
sides), runs the same checks the export runs (keep-outs, connector overlap,
FFC paths, plug envelopes flat and standing), and reports where they fit.

    .venv/bin/python tools/driver_constraints.py
"""

import dataclasses
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import boards as B  # noqa: E402
import params as P  # noqa: E402
import stand as S  # noqa: E402

DOC = ROOT / "docs" / "driver-board-constraints.md"
HOUSING = {  # ASSUMED receptacle housings (w along the edge, depth, height), see boards.DRIVER_BOARD
    "usb_c": (8.94, 7.35, 3.26),
    "mini_hdmi": (11.2, 7.5, 3.4),
}
# Board edge -> (entry, which board coordinate runs along it, fixed value).
EDGES = {  # board edge (plug direction in board coords) -> where it points on the case (front view)
    "-y": "long edge y = 0 -> case outer edge (right)",
    "+y": "long edge y = 56 -> towards the stand / VESA (left)",
    "+x": "short edge x = 85 -> down (table)",
    "-x": "short edge x = 0 -> up (top of the case)",
}


def housing_rect(kind, entry, s, bw, bh):
    w, depth, _ = HOUSING[kind]
    if entry == "+y":
        return (s - w / 2, bh - depth, s + w / 2, bh)
    if entry == "-y":
        return (s - w / 2, 0.0, s + w / 2, depth)
    if entry == "+x":
        return (bw - depth, s - w / 2, bw, s + w / 2)
    return (0.0, s - w / 2, depth, s + w / 2)


def board_checks(board, rect, side):
    """Plan checks on the board: inside, off the hole keep-outs (both sides),
    off the FFC connectors on the same side."""
    bw, bh = board.outline
    if rect[0] < -1e-9 or rect[1] < -1e-9 or rect[2] > bw + 1e-9 or rect[3] > bh + 1e-9:
        return "outside the board"
    for hx, hy in board.holes:
        if S._rect_dist(hx, hy, rect) < board.keepout_d / 2 - 1e-9:
            return f"hole keep-out ({hx}, {hy})"
    for con in board.connectors:
        if con.kind in ("dsi", "touch") and con.side == side:
            if S._overlap(rect, con.rect):
                return f"{con.name} connector"
    return None


def intervals(points):
    """[(start, end)] runs of consecutive valid positions (1 mm grid)."""
    out = []
    for p in points:
        if out and abs(p - out[-1][1] - 1.0) < 1e-6:
            out[-1][1] = p
        else:
            out.append([p, p])
    return [tuple(r) for r in out]


def main():
    R = S.build_stand()
    C = R["case"]
    L = C["layout"]
    base = B.DRIVER_BOARD
    ffc = [c for c in base.connectors if c.kind in ("dsi", "touch")]
    bw, bh = base.outline
    S.board_connector_report(L, [base])  # fills L["ffc_paths"] for the FFC obstacles
    results = {}
    for kind in HOUSING:
        for entry in EDGES:
            for side in ("bottom", "top"):
                length = bw if entry in ("+y", "-y") else bh
                good, why = [], {}
                for s in range(0, int(length) + 1):
                    rect = housing_rect(kind, entry, float(s), bw, bh)
                    reason = board_checks(base, rect, side)
                    if reason is None:
                        con = B.Connector("J", kind, rect, side, "sweep", height=HOUSING[kind][2], entry=entry)
                        b2 = dataclasses.replace(base, connectors=tuple(ffc) + (con,))
                        pr, _, _ = S.board_connector_report(dict(L), [b2])  # standoff under connector
                        if pr:
                            reason = "standoff under the receptacle"
                        else:
                            pr, _, _ = S.plug_report(L, [C["frame"], C["back_asm"]], R["stand"], R["to_world"], [b2])
                            if pr:
                                reason = pr[0].split(": blocked by ")[-1].split(",")[0].strip()
                                reason = ("standing: " if "standing" in pr[0] else "flat: ") + \
                                    pr[0].split("blocked by ")[-1]
                    if reason is None:
                        good.append(float(s))
                    else:
                        why[reason] = why.get(reason, 0) + 1
                results[(kind, entry, side)] = (intervals(good), why)
                print(kind, entry, side, intervals(good))
    write_doc(L, R, results)
    print("wrote", DOC)


def write_doc(L, R, results):
    dsi = [c for c in B.DRIVER_BOARD.connectors if c.kind == "dsi"][0]
    touch = [c for c in B.DRIVER_BOARD.connectors if c.kind == "touch"][0]
    usb = [c for c in B.DRIVER_BOARD.connectors if c.kind == "usb_c"][0]
    hdmi = [c for c in B.DRIVER_BOARD.connectors if c.kind == "mini_hdmi"][0]
    bl = [c for c in B.DRIVER_BOARD.connectors if c.kind == "bl_en"][0]
    cx = lambda c: ((c.rect[0] + c.rect[2]) / 2, (c.rect[1] + c.rect[3]) / 2)
    tp = [p for bn, cn, p, hw, ok in L.get("ffc_paths", []) if cn == touch.name]
    tlen = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(tp[0], tp[0][1:])) if tp else float("nan")
    gap = L.get("ffc_gaps", {}).get(f"driver_board {dsi.name}", (float("nan"),))[0]
    lines = []
    w = lines.append
    w("# Driver board design constraints")
    w("")
    w("> Generated by `tools/driver_constraints.py` from the case model. Do not edit by hand.")
    w("> The driver board (USB-C / mini HDMI in -> MIPI DSI + touch out) is **not designed yet**.")
    w("> These are the constraints the case puts on it, as proposals for the board designer.")
    w("> Values marked ASSUMED are typical parts and plugs; re-run the tool with the real parts.")
    w("")
    w("## What the board does")
    w("")
    w("Portable-monitor mode of the case. The board replaces the development board on the same")
    w("four printed bosses, and:")
    w("")
    w("- **USB-C, one cable**: video over DisplayPort Alt Mode, touch over USB 2.0, and power (USB PD")
    w("  or 5 V).")
    w("- **mini HDMI** as a second video input (power then over USB-C).")
    w("- Converts the video to **MIPI DSI** for the panel (resolution, lanes and init code from the")
    w("  panel vendor, held privately). Lontium-type bridges do this; check each datasheet for DSI-out at this")
    w("  resolution:")
    w("  - LT7911D: Type-C / DP to MIPI;")
    w("  - LT6911C / LT6911UXC: HDMI to MIPI.")
    w("- **Touch over USB HID**, so no driver is needed on the host. The panel's touch FPC (6P, I2C")
    w("  touch controller) goes to a small MCU or a USB-HID touch bridge on the board.")
    w("- **BL_EN input** (pad `TP_BL_EN`): backlight enable, 3.3 V logic, active high, with a pull-up")
    w("  so the backlight is on when nothing drives it. Optional: an external switch can pull it")
    w("  low; nothing in the case connects to it.")
    w("- Backlight supply: the panel is a bare module without a backlight driver. It needs an external")
    w("  constant-current (boost) LED driver, dimmable, enabled by BL_EN.")
    w("")
    w("## Fixed by the case")
    w("")
    w("- Raspberry Pi format: outline **85 × 56 mm**, four M2.5 holes on **58 × 49** at (3.5, 3.5),")
    w("  (61.5, 3.5), (3.5, 52.5), (61.5, 52.5). These are the same bosses as the dev boards.")
    w(f"- Printed bosses Ø{P.BOSS_PRINT_D:g} mm, {P.STANDOFF_H:g} mm tall, M2.5 self-tapping screws; the board")
    w(f"  cover's posts (Ø{P.LID_POST_D:g}) stand on the top side. Keep **Ø6.1 mm** around every hole free on")
    w("  both sides.")
    w("- Mounted in **portrait**, component (top) side facing away from the display:")
    w("  - board X = 85 short edge **down** (towards the table);")
    w("  - board Y = 0 long edge towards the case's **outer edge** (right, front view);")
    w("  - board Y = 56 long edge towards the stand.")
    w(f"- Bottom side: {P.STANDOFF_H:g} mm to the back plate. Bottom-side FFC connectors ≤ "
      f"{P.STANDOFF_H - (L['slot_t'] - P.PLATE_T) - P.FPC_MIN_BEND_R:.1f} mm tall (FFC bend room).")
    w(f"- Ribs {P.BOARD_RIB_H:g} mm tall run under the board on the hole lines (58 × 49 ring): bottom-side parts")
    w(f"  ≤ {P.BOARD_BOTTOM_PARTS_H:g} mm anywhere; taller ones only where the ribs are notched (ask).")
    w("")
    w("## Display connectors: same place as on the TaishanPi 3M (constraint)")
    w("")
    w(f"- **DSI**: 31-pin, 0.3 mm pitch, lower contact, ≤ 1.0 mm tall (e.g. AFE03-S31FMA-1H). It goes on")
    w(f"  the **bottom side**, centred at **({cx(dsi)[0]:.2f}, {cx(dsi)[1]:.2f})** like TaishanPi FPC2,")
    w(f"  with the FFC entering from **+Y** (from the stand side). The pin-out is the TaishanPi 3M FPC2's")
    w(f"  (= the panel's). The 9.6 mm FFC from the LCM slot clears the nearest boss by {gap:.2f} mm, which")
    w(f"  is tight: confirm at assembly.")
    w(f"- **Touch**: 6-pin, 0.5 mm pitch, ≤ 2.0 mm tall (e.g. AFC01-S06FCC-00). It goes on the **bottom")
    w(f"  side**, centred at **({cx(touch)[0]:.2f}, {cx(touch)[1]:.2f})** like TaishanPi FPC3, with the")
    w(f"  FFC entering from **−X** (from above, front view). The 6P FFC extension from the touch")
    w(f"  adapter is about {tlen:.0f} mm in plan (≤ TOUCH_EXT_LEN {P.TOUCH_EXT_LEN:g}).")
    w(f"- **BL_EN** pad: ASSUMED at ({cx(bl)[0]:g}, {cx(bl)[1]:g}), bottom side. Any position that a 3-wire")
    w("  lead from the top of the case can reach works.")
    w("")
    w("## USB-C and mini HDMI: where the receptacles may go")
    w("")
    w("Each receptacle position was checked like this:")
    w("")
    w("- on the board, off the hole keep-outs and off the FFC connectors on the same side;")
    w(f"- the plug overmold (ASSUMED: USB-C {' × '.join(f'{v:g}' for v in P.PLUGS['usb_c'])} mm, mini HDMI")
    w(f"  {' × '.join(f'{v:g}' for v in P.PLUGS['mini_hdmi'])} mm), plus {P.PLUG_BEND_SPACE:g} mm of straight")
    w(f"  cable, kept {P.TABLE_CLEARANCE:g} mm clear of:")
    w("  - lying **flat** (stand removed): the VESA seat, ribs, case and FFCs;")
    w("  - **standing** on the stand: the stand and the table.")
    w("")
    w("Allowed receptacle centre positions (mm along the edge, board coords, 1 mm grid):")
    w("")
    w("| Connector | Edge → direction on the case | Board side | Allowed centres | Main reasons elsewhere |")
    w("|---|---|---|---|---|")
    for (kind, entry, side), (iv, why) in results.items():
        allowed = ", ".join(f"{a:g}–{b:g}" if b > a else f"{a:g}" for a, b in iv) or "**none**"
        top = sorted(why.items(), key=lambda kv: -kv[1])[:2]
        w(f"| {kind} | {entry}: {EDGES[entry]} | {side} | {allowed} | " + "; ".join(f"{k} ({n})" for k, n in top) + " |")
    w("")
    w("## Recommendation")
    w("")
    def fmt(key):
        iv = results[key][0]
        return " or ".join(f"x {a:g}–{b:g}" for a, b in iv) or "nowhere"
    sep = (P.PLUGS["usb_c"][0] + P.PLUGS["mini_hdmi"][0]) / 2 + 2 * P.TABLE_CLEARANCE
    w(f"- Put **USB-C and mini HDMI on the Y = 0 long edge, top side**, facing the case's outer edge.")
    w(f"  Allowed centres: USB-C {fmt(('usb_c', '-y', 'top'))}, mini HDMI {fmt(('mini_hdmi', '-y', 'top'))}.")
    w(f"  Keep the two centres ≥ {sep:.1f} mm apart. Current proposal: USB-C x {cx(usb)[0]:g},")
    w(f"  mini HDMI x {cx(hdmi)[0]:g}.")
    w("- **Bottom side on that edge**: the plugs would pass only ~0.1 mm over the back plate's edge")
    w("  rib. That is why the top side is proposed.")
    w("- Other edges:")
    w("  - the +Y edge faces the stand;")
    w("  - the −X edge (up) gets in the way of the touch FFC and the top module;")
    w("  - the +X edge (down) is for the cables of the dev boards. On the driver board, a port there")
    w("    works only where the table above allows it.")
    w("- **Lying flat**: top-side plugs reach about 5 mm below the board's top side, so the case")
    w("  needs feet (or a stand) to lie flat on its back with cables plugged in. Bottom-side")
    w("  receptacles would avoid this, but hit the rib (see above).")
    w("")
    w("## Not checked yet")
    w("")
    w("- Real connector parts, plug sizes and the bridge chip (all ASSUMED or to be chosen).")
    w("- Heat of the bridge and backlight driver: the vents sit inside the boss rectangle.")
    w("- Cable strain relief.")
    DOC.parent.mkdir(exist_ok=True)
    DOC.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
