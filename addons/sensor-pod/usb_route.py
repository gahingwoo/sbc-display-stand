"""USB cable route of the sensor pod: one USB-C cable (power + USB CDC serial)
from the pod's MCU to a USB host port on the fitted board.

Checked only when the add-on is exported (addons/sensor-pod/export.py).

Route (front view, the cable lies on the back of the case):
  pod USB-C mouth -> straight out of the pod's +X end wall for the plug
  (POD_USBC_PLUG rigid length + USB_BEND) -> along the top edge to a lane just
  outside the board bay's outer edge -> down the lane to the port's level ->
  across to the end of the USB-A plug's bend space -> into the plug.
Checks: length <= POD_USB_CABLE_LEN, the lane does not cross the stand
footprint, the pod's plug envelope does not hit the clip, and the port's
plug envelope (USB_A_PLUG + USB_BEND) stays clear of the stand footprint.
"""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _d in (os.path.join(_HERE, "..", "..", "src"), _HERE, os.path.join(_HERE, "..", "top-clip")):
    _d = os.path.abspath(_d)
    if _d not in sys.path:
        sys.path.insert(0, _d)

import boards as B  # noqa: E402
import pod_params as P  # noqa: E402
import stand as S  # noqa: E402


def host_ports(board):
    """[(board-coords (x, y), entry)] of the board's USB host ports."""
    v = P.USB_HOST_PORTS.get(board.name)
    if v == "in_bay":  # TaishanPi 1M: native (u, v) -> bay frame, entry -u -> -y
        u, vv = P.TSPI1M_USB_HOST_NATIVE
        dx, dy = P.TSPI1M_BAY_OFFSET
        lu, lv = B.TAISHANPI_1M_NATIVE.outline
        return [((dx + lv - vv, dy + 0.0), "-y")]  # mouth on the u = 0 edge
    return v or []


def _seg_hits_rect(p0, p1, r, grow):
    """Axis-aligned segment p0 -> p1 inside rect r grown by `grow`?"""
    x0, y0, x1, y1 = S._grow(r, grow)
    ax0, ax1 = sorted((p0[0], p1[0]))
    ay0, ay1 = sorted((p0[1], p1[1]))
    return ax1 > x0 and ax0 < x1 and ay1 > y0 and ay0 < y1


def pod_mouth(L, T, where, PL):
    """Front-view (x, y) of the pod's USB-C mouth (its +X end wall) and the
    plug end, for the pod in a clip variant or None (standalone)."""
    W, H = PL["W"], PL["H"]
    x0, x1 = T["spans"][where]
    px = x1 - P.WALL - W if where == "sensors_only" else x0 + P.WALL
    y = L["outline"][3] + P.TOP_EDGE_GAP + P.WALL + H / 2
    mouth = (px + W, y)
    end = (mouth[0] + P.POD_USBC_PLUG[2] + P.USB_BEND, y)
    return mouth, end


def routes(L, T, PL, clip_parts, boards=None):
    """Check the cable for every board and both pod-carrying clip variants.
    clip_parts: {variant: built clip Part} for the plug-envelope check.
    Returns (problems, warnings, ok)."""
    boards = boards if boards is not None else B.ENABLED_BOARDS
    problems, warnings, ok = [], [], []
    sr = L["stand_rect"]
    rd = P.POD_USB_CABLE_D / 2 + P.WALL
    lane_x = L["bay"][2] + P.WALL + P.POD_USB_CABLE_D / 2  # just outside the bay's outer edge
    if L["bay"][2] < sr[0]:
        lane_x = L["bay"][0] - P.WALL - P.POD_USB_CABLE_D / 2
    for where in ("sensors_only", "both"):
        mouth, end = pod_mouth(L, T, where, PL)
        # plug envelope at the pod: must not hit the clip body
        import top_clip as TC  # noqa: E402
        zl = TC._z_levels(L)
        zc = zl["bay_back"] + P.POD_LID_T + 3.5 / 2
        w, t, ln = P.POD_USBC_PLUG
        env = S._box(mouth[0], mouth[1] - w / 2, mouth[0] + ln, mouth[1] + w / 2, zc - t / 2, zc + t / 2)
        hits = S.interference([env], [clip_parts[where]])
        if hits:
            problems.append(f"top_clip_{where}: the pod's USB-C plug ({ln:g} mm) hits the clip ({hits[0][2]:.1f} mm^3); "
                            "use a right-angle USB-C plug or the other variant")
        for b in boards:
            ports = host_ports(b)
            if not ports:
                warnings.append(f"{where} -> {b.name}: no USB host port; the pod needs its own 5 V supply "
                                "(data over BLE or WiFi)")
                continue
            best = None
            for (bx, by), entry in ports:
                px, py = S.bay_map(L["board_origin"], bx, by)
                dx, dy = S.bay_dir(S._ENTRY[entry])
                reach = P.USB_A_PLUG[2] + P.USB_BEND
                pe = (px + dx * reach, py + dy * reach)  # end of the plug + bend space
                pts = [mouth, end, (end[0], L["outline"][3]), (lane_x, L["outline"][3]), (lane_x, pe[1]), pe]
                length = sum(abs(a[0] - b_[0]) + abs(a[1] - b_[1]) for a, b_ in zip(pts, pts[1:])) + reach
                issues = []
                for a, b_ in zip(pts[2:], pts[3:]):
                    if _seg_hits_rect(a, b_, sr, rd):
                        issues.append("runs over the stand footprint")
                plug_r = (min(px, pe[0]) - P.USB_A_PLUG[0] / 2 * abs(dy), min(py, pe[1]) - P.USB_A_PLUG[0] / 2 * abs(dx),
                          max(px, pe[0]) + P.USB_A_PLUG[0] / 2 * abs(dy), max(py, pe[1]) + P.USB_A_PLUG[0] / 2 * abs(dx))
                if S._overlap(plug_r, S._grow(sr, P.WALL)):
                    issues.append("USB-A plug space hits the stand")
                if length > P.POD_USB_CABLE_LEN:
                    issues.append(f"{length:.0f} mm > POD_USB_CABLE_LEN {P.POD_USB_CABLE_LEN:g}")
                cand = (len(issues), length, (px, py), issues)
                if best is None or cand[:2] < best[:2]:
                    best = cand
            n, length, port, issues = best
            tag = f"{where} -> {b.name} USB host port at ({port[0]:.1f}, {port[1]:.1f})"
            if issues:
                problems.append(f"{tag}: " + "; ".join(issues))
            else:
                ok.append(f"{tag}: {length:.0f} mm (along the top edge, down the lane at X {lane_x:.1f})")
    return problems, warnings, ok


def standalone_note():
    """The standalone base: the cable length depends on where the base
    stands; only the USB-C plug exit is checked (open end of the cradle)."""
    return (f"standalone: USB-C plug {P.POD_USBC_PLUG[2]:g} mm + bend {P.USB_BEND:g} mm leaves through the base's "
            "open end; cable length up to the user (POD_USB_CABLE_LEN is for the clip)")
