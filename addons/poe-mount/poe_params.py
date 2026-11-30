"""PoE splitter mount add-on parameters (addons/poe-mount).

Add-on parameters. Imports every core parameter (src/params.py) and adds this
add-on's own. Add-on code uses `import poe_params as P`, so P.WALL etc. still work.
Dimensions policy as in the core: cited, derived, or ASSUMED; unknowns None + TODO.
"""

from params import *  # noqa: F401,F403

POE_MOUNT_ENABLED = False  # brief: optional, off by default (the part is still exported)
# Splitter body envelope W (x) x L (y, RJ45 end -> USB-C end) x H (z, off the plate).
# ASSUMED: compact 802.3af PoE -> USB-C 5 V splitter dongles (plastic body,
# RJ45 jack on one end, USB-C out on the other). Upper envelope of the
# listings found: Adafruit 4552 ~82 x 28.5 x 23.2, a generic 48 V -> 5 V USB-C
# unit 80 x 27 x 22, Waveshare POE-SPLITTER-TYPE-C 86 x 30 x 25. Not measured:
# measure the part you buy.
POE_SPLITTER = (30.0, 86.0, 25.0)  # ASSUMED (see above)
POE_SPLITTER_MASS = 80.0 * MASS_SAFETY  # ASSUMED: no weight published; 80 g errs heavy for a
                                        # plastic dongle, x MASS_SAFETY
POE_FIT_CLEARANCE = 0.5  # ASSUMED: per side, splitter -> cradle walls (loose: the ties clamp it)
# RJ45 plug in the splitter's bottom end (jack centred on the end face, ASSUMED):
POE_RJ45_PLUG = (14.0, 12.0, 25.0)  # ASSUMED: W (x) x T (z) x rigid length (8P8C plug ~21-23 + short
                                    # boot); PLUG_BEND_SPACE follows it before the cable bends
# USB-C out of the splitter's top end (centred on the end face, ASSUMED): an
# integral pigtail's strain relief or a right-angle USB-C plug head. A straight
# USB-C plug (PLUGS["usb_c"], 22 long) does not fit the plate height (see
# DECISIONS.md), so the cradle is drawn for this short exit.
POE_USBC_EXIT = (PLUGS["usb_c"][0], PLUGS["usb_c"][1], 10.0)  # W x T reuse the USB-C plug overmold;
                                                              # length 10 ASSUMED
POE_USBC_CABLE_D = 4.0  # ASSUMED: USB-C cable outer diameter (typical 3.5-4.5)
POE_USBC_CABLE_LEN = 500.0  # ASSUMED: splitter -> board power input (a common 0.5 m cable; most
                            # integral pigtails are shorter: then a USB-C extension, TO VERIFY)
POE_END_LIP_H = 3.0  # ASSUMED: end stops above the cradle floor, below the RJ45 / USB-C openings
                     # (asserted against the centred plug envelopes)
POE_TIE = (3.6, 1.2)  # ASSUMED: common 3.6 mm nylon cable tie, width x thickness
POE_TIE_CLEARANCE = 0.2  # ASSUMED: per side, tie -> printed tunnel
POE_SCREW_L = 8  # M2.5 from inside the case into the cradle's inserts; checked in poe_mount.py

