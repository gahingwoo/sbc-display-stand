"""Top clip add-on parameters (addons/top-clip).

Add-on parameters. Imports every core parameter (src/params.py) and adds this
add-on's own. Add-on code uses `import clip_params as P`, so P.WALL etc. still work.
Dimensions policy as in the core: cited, derived, or ASSUMED; unknowns None + TODO.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "sensor-pod"))
from pod_params import *  # noqa: F401,F403,E402  (core + the pod outline, for the pod bay)

# Top module clip: clips onto the top edge of the case, outside the glass
# (the cover glass border is opaque ink, so a camera can't look through it). PETG.
TOP_CLIP_ENABLED = False  # brief: optional, off by default (parts still exported)
TOP_CLIP_VARIANTS = ("camera_only", "sensors_only", "both", "blank")  # brief
TOP_CLIP_VARIANT = "both"  # which one goes into the full assembly when enabled
PETG_ALLOW_STRAIN = 0.04  # brief: allowable strain for the snap arm
CLIP_GAP = TOP_EDGE_GAP  # core: fit gap clip <-> case per side
CLIP_HOOK = TOP_RAIL_H  # core: snap undercut = rail height on the back plate
CLIP_ARM_T = WALL  # snap arm thickness (bending direction)
CLIP_ARM_W = 10.0  # ASSUMED: snap arm width along X
CLIP_ARM_L = 12.0  # ASSUMED: free length of the snap arm (strain asserted)
CLIP_FRONT_LIP = 2 * WALL  # front lip reach down over the glass border (must stay on the ink)
CLIP_SLOT = 1.0  # ASSUMED: printable gap between the snap arm and the clip body
RAIL_W = TOP_RAIL_W  # core: catch rail on the back plate's outer face, along the top edge
# Camera module (ASSUMED outline, e.g. a 25 x 24 mm camera board)
CAM_MODULE = (25.0, 24.0, 9.0)  # ASSUMED: W (x) x H (y) x D (z incl. lens)
CAM_LENS_D = 8.0  # ASSUMED: lens window diameter in the clip's front wall
CAM_FPC_LEN = 80.0  # brief: camera FPC length, board CSI connector -> camera module
# TaishanPi 1M: its CSI connector (FPC1, 30P 0.5) sits mid-board, so 80 mm
# can't reach the top edge; shortest that reaches: see export ("camera FFC
# needed"). ASSUMED: 100 mm, the next common stock length above it.
CAM_FPC_LEN_BOARD = {"taishanpi_1m": 100.0}
CAM_FPC_EXIT = 3.0  # ASSUMED: module FPC exit above the clip floor


# The snap arm must fit the band the core keeps free below the top edge.
if RAIL_W + CLIP_GAP + CLIP_ARM_T + CLIP_HOOK > TOP_EDGE_KEEP + 1e-9:
    raise AssertionError("top clip snap arm does not fit the core's TOP_EDGE_KEEP band")
