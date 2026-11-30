"""Single-board computer mounting definitions.

Coordinates: (x, y) in mm from the board's lower-left corner, top view,
board lying with its long edge along X.
"""

from dataclasses import dataclass, field
from itertools import combinations
from math import hypot

import params as P


@dataclass(frozen=True)
class Connector:
    """A connector on a board, board coords (top view, mm)."""
    name: str
    kind: str  # "dsi", "touch", "usb_c", "mini_hdmi", "csi", "bl_en", "header40"
    rect: tuple  # (x0, y0, x1, y1) body footprint
    side: str  # "top" or "bottom" (bottom faces the back plate)
    source: str = ""
    height: float | None = None  # height above board (mm); for a receptacle: its housing height
    entry: str | None = None  # side the cable enters from, board coords: "+x" "-x" "+y" "-y"
    ffc_w: float | None = None  # mating FFC width (datasheet); None = use the body's long side


@dataclass(frozen=True)
class Board:
    name: str
    outline: tuple | None  # (w, h), None = not yet known
    holes: list | None = field(default=None)  # [(x, y), ...], None = not yet known
    pcb_hole_d: float | None = None  # the board's own mounting-hole diameter
    connectors: tuple | None = None  # (Connector, ...); None = not yet known
    keepout_d: float | None = None  # component keep-out circle around each mounting hole
    # Board-specific parts, generated here so the case body never changes
    # with the board. Each is a callable(board, layout) -> build123d Part, or
    # None (not made yet).
    adapter_plate: object = None  # hole plate for boards that don't match the bay
    io_panel: object = None  # I/O panel (connector cut-outs) for this board
    standoff_h: float | None = None
    source: str = ""

    def check(self):
        """Raise if this board has unknown dimensions or its holes can't take SCREW."""
        P.require(
            **{f"{self.name}.outline": self.outline, f"{self.name}.holes": self.holes,
               f"{self.name}.pcb_hole_d": self.pcb_hole_d}
        )
        if self.pcb_hole_d <= P.SCREW_D:
            raise ValueError(f"{self.name}: PCB hole {self.pcb_hole_d} mm is too small for {P.SCREW}")


# Raspberry Pi 3B+, 4B and 5 share the same footprint.
# Source [PI5-DRW]: "Raspberry Pi 5" mechanical drawing, Raspberry Pi Ltd,
#   RP-008347-DS-1 (1 page, A4 1:1), downloaded 2026-11-30 from
#   https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-mechanical-drawing.pdf
#   (redirects to pip-assets.raspberrypi.com/.../RP-008347-DS-1-raspberry-pi-5-mechanical-drawing.pdf),
#   sha256 5dd680d6c1f5e7aa9c7b020695e315d04aac862df82ff01d4e9041cd0668d7f2.
#   Kept outside the repo in ~/sbc-display-stand-ref/rpi5/.
# Read from it: board 85 x 56; holes Ø2.7 on a 58 x 49 rectangle, 3.5 in
# from the left and bottom edges.
_PI_EDGE = 3.5
_PI_HOLES = [
    (_PI_EDGE, _PI_EDGE),
    (_PI_EDGE + 58.0, _PI_EDGE),
    (_PI_EDGE, _PI_EDGE + 49.0),
    (_PI_EDGE + 58.0, _PI_EDGE + 49.0),
]
# 40-pin header: centre X = 3.5 + 29 = 32.5 [PI5-DRW]. Its Y is drawn on the
# top hole line but NOT dimensioned -> TODO.
PI5_HEADER40_X = 32.5
PI5_HEADER40_Y = None  # TODO: measure from drawing  (not dimensioned on [PI5-DRW])
# Also on [PI5-DRW]: a Ø3 hole 6 below the top-right mounting hole, i.e.
# (61.5, 46.5) (fan / heatsink); a 4-pin header (PoE) centred 6 above the
# bottom-right hole. Not used by the case.
PI5_EXTRA_HOLE = (61.5, 46.5, 3.0)

RASPBERRY_PI = Board(
    name="raspberry_pi",
    outline=(85.0, 56.0),
    holes=_PI_HOLES,
    pcb_hole_d=2.7,  # [PI5-DRW] Ø2.7 -> M2.5 only
    keepout_d=None,  # TODO: measure from drawing  (the pad ring is drawn, not dimensioned on [PI5-DRW])
    connectors=None,  # TODO: measure from drawing  ([PI5-DRW] draws the two 22-pin MIPI
                      # CAM/DISP connectors next to the RJ45 but does not dimension them;
                      # the header Y is not dimensioned either, see above)
    standoff_h=P.STANDOFF_H,
    source="Raspberry Pi 5 mechanical drawing RP-008347-DS-1 [PI5-DRW]",
)

# LCSC TaishanPi 1M (立创·泰山派1M, RK3566). NOT YET READ: the PCB project
# (oshwhub.com/li-chuang-kai-fa-ban/li-chuang-tai-shan-pai-kai-fa-ban, GPL 3.0)
# only opens in the online editor after login, and the download centre is a
# Baidu Netdisk share (login). Every value stays None until the .epro2 is in
# ~/sbc-display-stand-ref/ and read with tools/lceda_board.py. Not enabled.
TAISHANPI_1M = Board(
    name="taishanpi_1m",
    outline=None,  # TODO: measure from drawing  (.epro2 not downloaded: login required)
    holes=None,  # TODO: measure from drawing
    pcb_hole_d=None,  # TODO: measure from drawing
    connectors=None,  # TODO: measure from drawing  (MIPI DSI, touch, CSI)
    keepout_d=None,  # TODO: measure from drawing
    standoff_h=P.STANDOFF_H,
    source="TODO: LCEDA project not downloaded (login required)",
)

# LCSC TaishanPi 3M (立创·泰山派3M, RK3576).
# Source: vendor PCB design file, LCEDA Pro project
# "ProPrj_立创·泰山派3M-RK3576开发板_v1.4.epro2" (LCKFB TaishanPi 3 docs pack, also
# at oshwhub.com/li-chuang-kai-fa-ban/project_gzzvrwqn). NOT caliper-measured.
# Re-derive with: python3 tools/lceda_board.py <that .epro2>
# PCB doc:
#   board outline (layer 11): rectangle 3346.4567 x 2244.0945 mil = 85.0 x 57.0 mm,
#                             corner radius 118.1102 mil = 3.0 mm
#   M1..M4 (footprint named "m3 125x300" in the file): via drill 125.9842 mil = 3.2 mm,
#   centres at 137.7953 / 2421.2598 mil (x) and 137.7953 / 2066.9291 mil (y)
#   = 3.5 / 61.5 mm and 3.5 / 52.5 mm. Same 58 x 49 pattern as the Raspberry Pi,
#   but the board is 1 mm taller (57 vs 56), so the top holes sit 4.5 mm from the edge.
# EasyEDA Pro is y-up, so y = 0 is the bottom edge in top view.
_MIL = 0.0254
TAISHANPI_3M = Board(
    name="taishanpi_3m",
    outline=(3346.4567 * _MIL, 2244.0945 * _MIL),
    holes=[
        (137.7953 * _MIL, 137.7953 * _MIL),
        (2421.2598 * _MIL, 137.7953 * _MIL),
        (137.7953 * _MIL, 2066.9291 * _MIL),
        (2421.2598 * _MIL, 2066.9291 * _MIL),
    ],
    pcb_hole_d=125.9842 * _MIL,  # 3.2 mm drill; mounted with SCREW (M2.5) like every board
    # Mounting-hole footprint has a REGION circle r = 120 mil, prohibiting
    # COMPONENT/TRACK/COPPER -> keep-out diameter 6.096 mm.
    keepout_d=2 * 120 * _MIL,
    # Same PCB file (python3 tools/lceda_board.py <.epro2> FPC2 FPC3):
    #   FPC2 "FPC-SMD_P0.30-31P_FGS-XJ-H1.0", bottom layer, angle 0, centre
    #     (486.38, 2100.24) mil = (12.354, 53.346) mm; shape outline x +/-216.6,
    #     y -76.9..62.9 mil. Pins: MIPI_DPHY_DSI_TX_D0..D3/CLK, LED+/-, RESET,
    #     VCC_3V3 = pin-for-pin the display's 31-pin FPC ([SPEC] p.6-7).
    #   FPC3 "FPC-SMD_AFC01-S06FCC-00" (6P), bottom layer, angle 90, centre
    #     (4.541, 28.379) mm; shape x +/-145.7, y -173.6..59.1 mil.
    # Bottom-side placement in this file = footprint mirrored in Y (y -> -y),
    # then rotated by the angle. Verified: with that rule every signal pad of
    # FPC2 (18) and FPC3 (4) lands on its net's track end (median error 0.0
    # mil; mirror-in-X or no mirror: 60-150 mil).
    # Entry side from the vendor datasheets (JS 钜硕 customer drawings): the
    # FFC goes in on the side of the fitting nails / latch, opposite the
    # terminal tails. Fitting nails on the board: FPC2 y = 54.45 (> centre,
    # -> +y, towards the board edge); FPC3 x = 3.20 (< centre, -> -x, edge).
    connectors=(
        # AFE03-S31FMA-1H (LCSC C262545, "0.3 Pitch H=1.0 FPC Easy-on R/A
        # Type2"): height above board 1 mm, FFC 0.2 mm, lower contact.
        Connector("FPC2", "dsi", (12.354 - 5.502, 53.346 - 1.598, 12.354 + 5.502, 53.346 + 1.953),
                  "bottom", "LCEDA PCB v1.4 FPC2 + datasheet C262545", height=1.0, entry="+y",
                  ffc_w=31 * 0.3 + 0.3),  # datasheet FFC width (N*0.3)+0.3 = 9.6
        # AFC01-S06FCC-00 (LCSC C262262, "0.5 Pitch H=2.0 FPC Easy-on R/A
        # Type1"): height above board 2 mm, FFC 0.3 mm.
        Connector("FPC3", "touch", (4.541 - 4.409, 28.379 - 3.701, 4.541 + 1.501, 28.379 + 3.701),
                  "bottom", "LCEDA PCB v1.4 FPC3 + datasheet C262262", height=2.0, entry="-x",
                  ffc_w=(6 + 1) * 0.5),  # datasheet FFC width (N+1)*0.5 = 3.5
        # CSI cameras: FPC4 (MIPI_DPHY_CSI1) and FPC5 (CSI2/CSI3), XUNPU
        # FPC-05F-30PH20 (LCSC C2856808), 30P 0.5 mm, H 2 mm, bottom layer,
        # angle 0 (tools/lceda_board.py <.epro2> FPC4 FPC5). Shape outline
        # x +/-381.9, y -161.9..65.0 mil, mirrored in Y on the bottom side.
        # Fitting nails at y 53.9 (> centre), signal pads at 51.3: by the
        # same nail-side rule as FPC2 the FFC enters from +y. The XUNPU
        # datasheet is not checked: entry ASSUMED. FFC width (N+1)*0.5 = 15.5
        # (standard for 0.5 mm FFC, ASSUMED).
        Connector("FPC4", "csi", (48.441 - 9.700, 52.579 - 1.651, 48.441 + 9.700, 52.579 + 4.112),
                  "bottom", "LCEDA PCB v1.4 FPC4", height=2.0, entry="+y", ffc_w=(30 + 1) * 0.5),
        Connector("FPC5", "csi", (28.229 - 9.700, 52.622 - 1.651, 28.229 + 9.700, 52.622 + 4.112),
                  "bottom", "LCEDA PCB v1.4 FPC5", height=2.0, entry="+y", ffc_w=(30 + 1) * 0.5),
        # 40-pin header U13 "HDR-SMD_40P-P2.54-V-M-R2-C20-S7.4", top layer,
        # centre (32.489, 52.500), pads x +/-950, y +/-110.2 mil; pin 1 at
        # (8.36, 49.70): VCC_3V3, pin 2/4 VCC5V0_SYS, pin 6 GND (Pi layout).
        Connector("U13", "header40", (32.489 - 24.130, 52.5 - 2.800, 32.489 + 24.130, 52.5 + 2.800),
                  "top", "LCEDA PCB v1.4 U13"),
    ),
    standoff_h=P.STANDOFF_H,
    source="LCEDA Pro PCB v1.4 (board outline layer + M1..M4)",
)

ESP32_P4 = Board(
    name="esp32_p4",
    outline=None,  # TODO: measure from drawing
    holes=None,  # TODO: measure from drawing
    standoff_h=P.STANDOFF_H,
)

# Portable display driver board (USB-C DP-Alt / mini HDMI in -> MIPI DSI out).
# NOT DESIGNED YET: everything below except the outline and holes is an
# ASSUMED placement = a constraint proposal for whoever designs the board
# (docs/driver-board-constraints.md, generated by tools/driver_constraints.py).
# It is mounted and checked exactly like the dev boards.
#  - outline 85 x 56 and the 58 x 49 holes: brief (Raspberry Pi format)
#  - DSI 31P 0.3 and touch 6P 0.5: CONSTRAINT = same board coordinates, side
#    and entry as TaishanPi 3M FPC2 / FPC3, so the same FFCs and routing work.
#  - USB-C and mini HDMI on the Y = 0 long edge, which faces the case's
#    outer edge (front view right). Top side (away from the back plate): on
#    the bottom side the plugs would pass 0.1 mm over the back plate's edge
#    rib. Housings ASSUMED: USB-C 8.94 x 7.35 x 3.26, mini HDMI 11.2 x 7.5 x 3.4.
#  - BL_EN: backlight-enable input pad (3.3 V logic), for the sensor pod's
#    wake line; position ASSUMED.
_TSPI_FPC2 = (12.354 - 5.502, 53.346 - 1.598, 12.354 + 5.502, 53.346 + 1.953)
_TSPI_FPC3 = (4.541 - 4.409, 28.379 - 3.701, 4.541 + 1.501, 28.379 + 3.701)
DRIVER_BOARD = Board(
    name="driver_board",
    outline=(85.0, 56.0),
    holes=list(_PI_HOLES),
    pcb_hole_d=3.2,  # ASSUMED: M2.5 clearance
    keepout_d=6.1,  # ASSUMED: same keep-out as the TaishanPi 3M (fits the 5.774 standoff)
    connectors=(
        Connector("J_DSI", "dsi", _TSPI_FPC2, "bottom", "constraint: = TaishanPi FPC2", height=1.0, entry="+y",
                  ffc_w=31 * 0.3 + 0.3),
        Connector("J_TOUCH", "touch", _TSPI_FPC3, "bottom", "constraint: = TaishanPi FPC3", height=2.0,
                  entry="-x", ffc_w=(6 + 1) * 0.5),
        Connector("J_USBC", "usb_c", (30.0 - 4.47, 0.0, 30.0 + 4.47, 7.35), "top", "ASSUMED (constraint proposal)",
                  height=3.26, entry="-y"),
        Connector("J_HDMI", "mini_hdmi", (48.0 - 5.6, 0.0, 48.0 + 5.6, 7.5), "top", "ASSUMED (constraint proposal)",
                  height=3.4, entry="-y"),
        Connector("TP_BL_EN", "bl_en", (40.0 - 1.0, 20.0 - 1.0, 40.0 + 1.0, 20.0 + 1.0), "bottom",
                  "ASSUMED (constraint proposal): backlight enable input, 3.3 V logic"),
    ),
    standoff_h=P.STANDOFF_H,
    source="ASSUMED: driver board not designed yet; constraints for the board designer",
)

ALL_BOARDS = {b.name: b for b in (RASPBERRY_PI, TAISHANPI_3M, TAISHANPI_1M, ESP32_P4, DRIVER_BOARD)}

# Boards whose hole patterns go on the back plate.
# Boards the case must support (one is installed at a time: dev board OR driver board).
ENABLED_BOARDS = [RASPBERRY_PI, TAISHANPI_3M, DRIVER_BOARD]  # one is fitted at a time


def fits_bay(board):
    """True if `board` mounts straight onto the back plate's board bay:
    outline within BAY_W x BAY_H and the same holes as BAY_HOLES."""
    if board.outline is None or board.holes is None:
        return False
    w, h = board.outline
    same = sorted((round(x, 3), round(y, 3)) for x, y in board.holes) == \
        sorted((round(x, 3), round(y, 3)) for x, y in P.BAY_HOLES)
    return w <= P.BAY_W + 1e-3 and h <= P.BAY_H + 1e-3 and same


def board_parts(board, layout):
    """Board-specific printed parts: {name: Part}. Empty until the hooks
    (adapter_plate, io_panel) are filled in for that board."""
    out = {}
    for name in ("adapter_plate", "io_panel"):
        fn = getattr(board, name)
        if fn is not None:
            part = fn(board, layout)
            part.label = f"{board.name}_{name}"
            out[part.label] = part
    return out


def placement(board, plate_w, plate_h):
    """Lower-left corner of `board` on a plate of the given size."""
    if board.name in P.BOARD_PLACEMENT:
        return P.BOARD_PLACEMENT[board.name]
    w, h = board.outline
    return ((plate_w - w) / 2, (plate_h - h) / 2)


def group_placement(board, boards, plate_w, plate_h, origin=None):
    """Lower-left corner of `board` when placed together with `boards`.

    BOARD_ALIGN = "lower_left": all boards not in BOARD_PLACEMENT share one
    lower-left corner; the group's bounding box (largest w x largest h) is
    centred on the plate. Boards with the same hole pattern then share holes.
    BOARD_ALIGN = "center": each board is centred on its own.
    origin: explicit shared lower-left corner for the "lower_left" group
    (the display case computes it from the FFC routing); None = centred.
    """
    if board.name in P.BOARD_PLACEMENT or P.BOARD_ALIGN == "center":
        return placement(board, plate_w, plate_h)
    if P.BOARD_ALIGN != "lower_left":
        raise ValueError(f"params.BOARD_ALIGN must be 'lower_left' or 'center', got {P.BOARD_ALIGN!r}")
    if origin is not None:
        return origin
    free = [b for b in boards if b.name not in P.BOARD_PLACEMENT]
    gw = max(b.outline[0] for b in free)
    gh = max(b.outline[1] for b in free)
    return ((plate_w - gw) / 2, (plate_h - gh) / 2)


def placed_holes(boards, plate_w, plate_h, origin=None):
    """[(board, x, y)] for every hole, in plate coordinates."""
    for b in boards:
        b.check()
    out = []
    for b in boards:
        ox, oy = group_placement(b, boards, plate_w, plate_h, origin)
        out += [(b, ox + x, oy + y) for x, y in b.holes]
    return out


SHARED_TOL = 0.01  # holes closer than this are one shared hole (all boards use SCREW)


def clash_report(boards, plate_w, plate_h, min_spacing=P.MIN_HOLE_SPACING):
    """Check holes from different boards. Holes are never moved.

    Returns (problems, shared):
      shared   - holes that coincide (< SHARED_TOL);
                 cut once and used by both boards.
      problems - any other pair closer than `min_spacing`.
    """
    holes = placed_holes(boards, plate_w, plate_h)
    problems, shared = [], []
    for (ba, xa, ya), (bb, xb, yb) in combinations(holes, 2):
        if ba.name == bb.name:
            continue
        d = hypot(xa - xb, ya - yb)
        pair = f"{ba.name} ({xa:.2f}, {ya:.2f}) vs {bb.name} ({xb:.2f}, {yb:.2f})"
        if d < SHARED_TOL:
            shared.append(f"SHARED: {pair}, {P.SCREW}")
        elif d < min_spacing:
            kind = "CLASH" if d < SHARED_TOL else "TOO CLOSE"
            problems.append(f"{kind}: {pair} -> {d:.2f} mm < {min_spacing} mm")
    return problems, shared


def unique_holes(boards, plate_w, plate_h, origin=None):
    """[(board, x, y)] with shared holes listed once."""
    out = []
    for b, x, y in placed_holes(boards, plate_w, plate_h, origin):
        if not any(
            hypot(x - ox, y - oy) < SHARED_TOL
            for ob, ox, oy in out
        ):
            out.append((b, x, y))
    return out
