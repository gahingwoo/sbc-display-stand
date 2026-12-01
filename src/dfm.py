"""Design-for-manufacture checks for MANUFACTURE = "cnc" / "molded".

These report what the current geometry still needs for that process; they
don't change the geometry. FDM has its own checks (export.write_stl: bed,
overhangs).

cnc: inside corners. A machined pocket can't have a sharp inside corner along
the cutter axis: every concave edge parallel to the part's Z axis (the plate
normal, the cutting direction for these parts) needs a radius >= CNC_TOOL_R.
Sharp ones (any two faces meeting at a concave, non-tangent edge, e.g. a
wall and a boss) are listed; rounded
concave faces (cylinders) are checked against CNC_TOOL_R.

molded: wall rules (ASSUMED, MOLD_RIB_MAX / MOLD_BOSS_WALL_MAX) and draft,
which is not modelled yet (TODO).
"""

from collections import defaultdict

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Plane
from build123d import Vector

import params as P
import stand as S


def _edge_faces(shape):
    """(edge, [faces]) for every edge of the shape (build123d shapes hash by
    their topology, so the same edge seen from two faces hashes the same)."""
    faces = defaultdict(list)
    edges = {}
    for f in shape.faces():
        for e in f.edges():
            h = hash(e)
            edges.setdefault(h, e)
            faces[h].append(f)
    for h, e in edges.items():
        yield e, faces[h]


def cnc_inside_corners(part, axis=(0, 0, 1), tool_r=None):
    """Concave edges parallel to `axis`: sharp ones (both faces planar) and
    rounded ones with a radius below tool_r. Returns (sharp, small) as lists
    of (x, y, z) midpoints / (x, y, z, r)."""
    tool_r = P.CNC_TOOL_R if tool_r is None else tool_r
    ax = Vector(*axis).normalized()
    sharp, small = [], []
    for e in S.cnc_concave_z_edges(part, axis):
        mid = e.position_at(0.5)
        sharp.append((mid.X, mid.Y, mid.Z))
    for f in part.faces():
        a = BRepAdaptor_Surface(f.wrapped)
        if a.GetType() != GeomAbs_Cylinder:
            continue
        cyl = a.Cylinder()
        cax = cyl.Axis().Direction()
        if abs(Vector(cax.X(), cax.Y(), cax.Z()).dot(ax)) < 0.999:
            continue
        r = cyl.Radius()
        if r >= tool_r - 1e-6:
            continue
        c = f.center()
        n = f.normal_at(c)
        loc = cyl.Location()
        axis_pt = Vector(loc.X(), loc.Y(), loc.Z())
        to_axis = axis_pt - c
        to_axis = to_axis - Vector(cax.X(), cax.Y(), cax.Z()) * to_axis.dot(Vector(cax.X(), cax.Y(), cax.Z()))
        if n.dot(to_axis) > 0:  # outward normal points at the axis: a concave round (hole / pocket corner)
            small.append((c.X, c.Y, c.Z, r))
    return sharp, small


def report(C, R):
    """DFM lines for the selected process: [(level, text)]."""
    out = []
    if P.MANUFACTURE == "cnc":
        parts = [("frame", C["frame"]), ("back_plate", C["back_plate"])]
        if C.get("cover") is not None:
            parts.append(("board_cover", C["cover"]))
        for name, part in parts:
            sharp, small = cnc_inside_corners(part)
            lvl = "WARNING" if sharp or small else "OK"
            pts = ", ".join(f"({x:.1f}, {y:.1f})" for x, y, _ in sharp[:4]) + (" ..." if len(sharp) > 4 else "")
            out.append((lvl, f"cnc {name}: {len(sharp)} sharp inside corner(s) along Z"
                        + (f" at {pts}" if sharp else "")
                        + f"; {len(small)} inside round(s) below CNC_TOOL_R {P.CNC_TOOL_R:g}"
                        + ((" -> left sharp: a relief would cut a tapped hole and a round would reach into the LCM "
                            "(smaller cutter or hand finish there)" if name == "frame" else
                            " -> left sharp: the R1 round failed at the rib junctions and notches (smaller cutter, "
                            "or simpler rib notches for a machined plate)") if sharp else "")))
        out.append(("OK", f"cnc: M2.5 tapped holes (tap drill {P.INSERT_HOLE_D:g}, {P.INSERT_LENGTH:g} deep thread) "
                          "instead of heat-set inserts; frame and back plate in one piece"))
    elif P.MANUFACTURE == "molded":
        wall = P.WALL
        rib = P.RIB_W / wall
        boss_wall = (S.boss_d(P.INSERT_HOLE_D) - P.INSERT_HOLE_D) / 2 / wall
        out.append(("OK" if rib <= P.MOLD_RIB_MAX else "WARNING",
                    f"molded: edge rib {P.RIB_W:g} = {rib:.2f} x wall {wall:g} (rule <= {P.MOLD_RIB_MAX:g})"))
        out.append(("OK" if boss_wall <= P.MOLD_BOSS_WALL_MAX else "WARNING",
                    f"molded: insert boss wall = {boss_wall:.2f} x wall (rule <= {P.MOLD_BOSS_WALL_MAX:g}, "
                    "sink marks)"))
        if P.HOLE_MODE == "selftap":
            br = P.BOARD_RIB_T / wall
            bw = (P.BOSS_PRINT_D - P.SELF_TAP_HOLE) / 2 / wall
            out.append(("OK" if br <= P.MOLD_RIB_MAX else "WARNING",
                        f"molded: board ribs {P.BOARD_RIB_T:g} = {br:.2f} x wall (rule <= {P.MOLD_RIB_MAX:g}; "
                        f"owner range 0.6..0.8)"))
            out.append(("OK" if bw <= P.MOLD_BOSS_WALL_MAX else "WARNING",
                        f"molded: board boss wall {(P.BOSS_PRINT_D - P.SELF_TAP_HOLE) / 2:.2f} = {bw:.2f} x wall "
                        f"(rule <= {P.MOLD_BOSS_WALL_MAX:g}, sink marks behind the bosses)"))
        out.append(("WARNING", "molded: draft angles are not modelled (TODO): every wall along the pull "
                               "direction needs ~1 deg before tooling"))
        out.append(("OK", "molded: one-piece frame and back plate; M2.5 inserts (ultrasonic / heat-staked)"))
    return out
