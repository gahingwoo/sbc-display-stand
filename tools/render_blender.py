"""Blender side of tools/render.py: blender -b --factory-startup -P tools/render_blender.py -- scene.json

Builds the scene from scene.json (parts as GLB files, materials, the lit
screen, the HDRI, cameras) and renders every entry of scene["renders"] with
Cycles to a transparent PNG; render times go to scene["times"].
Runs inside Blender's own Python (bpy, mathutils, numpy).
"""

import json
import math
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector

SCENE = json.loads(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8").read())


def log(msg):
    print(f"[render] {msg}", flush=True)


def srgb_to_linear(c):
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


# ---------------------------------------------------------------------------
# Render settings and device
# ---------------------------------------------------------------------------
def setup_render():
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    device = "CPU"
    if SCENE["device"] != "CPU":
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            prefs.compute_device_type = "METAL"
            prefs.refresh_devices()
            gpus = [d for d in prefs.devices if d.type == "METAL"]
            for d in prefs.devices:
                d.use = d.type == "METAL"
            if gpus:
                device = "GPU (Metal: " + ", ".join(d.name for d in gpus) + ")"
                cy.device = "GPU"
        except Exception as e:  # noqa: BLE001
            log(f"Metal unavailable ({e}); CPU")
    if device == "CPU":
        cy.device = "CPU"
    cy.samples = SCENE["samples"]
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.005
    cy.use_denoising = True
    cy.denoiser = "OPENIMAGEDENOISE"
    try:
        cy.denoising_use_gpu = cy.device == "GPU"
    except AttributeError:
        pass
    cy.max_bounces = 12
    cy.glossy_bounces = 6
    cy.transparent_max_bounces = 8
    cy.caustics_reflective = False
    cy.caustics_refractive = False
    cy.sample_clamp_indirect = 10.0
    r = sc.render
    r.resolution_x, r.resolution_y = SCENE["size"]
    r.resolution_percentage = 100
    r.film_transparent = True  # the gradient is laid under it afterwards; the camera never sees the HDRI
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGBA"
    r.image_settings.color_depth = "8"
    vs = sc.view_settings
    vs.view_transform = "AgX"
    for look in ("AgX - Medium High Contrast", "Medium High Contrast"):
        try:
            vs.look = look
            break
        except TypeError:
            continue
    vs.exposure = 0.0
    return device


# ---------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------
def principled(name, color, metallic=0.0, roughness=0.5, coat=0.0, coat_roughness=0.1, specular=0.5,
               emission=None, image=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*srgb_to_linear(color), 1.0)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = roughness
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = coat_roughness
    b.inputs["Specular IOR Level"].default_value = specular
    if image is not None:  # the picture: an emissive map under the glossy layer
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(image)
        tex.interpolation = "Cubic"
        nt.links.new(tex.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = emission
    return m


def material_for(cat, finish):
    key = f"{cat}@{finish}" if cat == "petg" else cat
    m = bpy.data.materials.get(key)
    if m is None:
        spec = dict(SCENE["materials"][cat])
        color = spec.pop("color") or SCENE["finishes"][finish]["petg"]
        spec.pop("emission", None)
        m = principled(key, color, **spec)
    return m


# ---------------------------------------------------------------------------
# Scene
# ---------------------------------------------------------------------------
def import_parts():
    objs = []  # (object, material class)
    for row in SCENE["parts"]:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=row["file"])
        new = [o for o in bpy.data.objects if o not in before]
        for o in new:
            if o.type == "MESH":
                o.name = row["id"]
                objs.append((o, row["cat"]))
    return objs


def screen_quad():
    c = [Vector(p) / 1000.0 for p in SCENE["screen"]["corners_mm"]]  # bl, br, tr, tl (world, m)
    me = bpy.data.meshes.new("screen_picture")
    me.from_pydata(c, [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="UVMap")
    for loop, xy in zip(me.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[loop.index].uv = xy
    o = bpy.data.objects.new("screen_picture", me)
    bpy.context.scene.collection.objects.link(o)
    spec = dict(SCENE["materials"]["screen"])
    o.data.materials.append(principled("screen", spec.pop("color"), image=SCENE["screen"]["image"],
                                       emission=spec.pop("emission"), **spec))
    o.visible_shadow = False
    return o


def world():
    w = bpy.data.worlds.new("studio")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes["Background"]
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(SCENE["hdri"])
    mp = nt.nodes.new("ShaderNodeMapping")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])
    nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = SCENE["hdri_strength"]
    return mp


def turn_lights(mp, az):
    """The studio turns with the camera (lights fixed relative to it): the HDRI's rotation about Z is
    hdri_rotation_deg - camera azimuth, so every view gets the same key / fill / rim and the glass
    never mirrors a softbox head-on."""
    mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(SCENE["hdri_rotation_deg"] - az))


def floor(z):
    bpy.ops.mesh.primitive_plane_add(size=20.0, location=(0, 0, z))
    f = bpy.context.active_object
    f.name = "shadow_catcher"
    f.is_shadow_catcher = True
    f.data.materials.append(principled("floor", (0.8, 0.8, 0.8), roughness=0.9))
    return f


def bounds(objs):
    pts = np.concatenate([np.array([o.matrix_world @ Vector(c) for c in o.bound_box]) for o in objs])
    return pts.min(0), pts.max(0)


def sample_vertices(objs, n_max=300_000):
    out = []
    for o in objs:
        me = o.data
        co = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        M = np.array(o.matrix_world)
        out.append(co @ M[:3, :3].T + M[:3, 3])
    pts = np.concatenate(out)
    if len(pts) > n_max:
        pts = pts[np.random.default_rng(0).choice(len(pts), n_max, replace=False)]
    return pts


def camera(pts, centre, az, el):
    """A 50 mm camera on the direction (az, el) from `centre`, at the distance where the model's
    projection fills SCENE['fill'] of the frame, and shifted so that projection is centred."""
    cd = bpy.data.cameras.new("cam")
    cd.lens = SCENE["lens"]
    cd.sensor_fit = "HORIZONTAL"
    cd.sensor_width = 36.0
    cd.clip_start, cd.clip_end = 0.01, 50.0
    cam = bpy.data.objects.new("cam", cd)
    bpy.context.scene.collection.objects.link(cam)
    a, e = math.radians(az), math.radians(el)
    d = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    rot = (-d).to_track_quat("-Z", "Y").to_matrix()
    W, H = SCENE["size"]
    k = cd.lens / cd.sensor_width
    R = np.array(rot)
    dist = 1.0
    for _ in range(12):
        loc = np.array(centre + d * dist)
        p = (pts - loc) @ R  # camera space: x right, y up, -z forward
        u = 0.5 + k * p[:, 0] / -p[:, 2]
        v = 0.5 + k * p[:, 1] / -p[:, 2] * W / H
        size = max(u.max() - u.min(), v.max() - v.min())
        dist *= size / SCENE["fill"]
    cam.location = centre + d * dist
    cam.rotation_euler = rot.to_euler()
    cd.shift_x = (u.max() + u.min()) / 2 - 0.5
    cd.shift_y = ((v.max() + v.min()) / 2 - 0.5) * H / W
    return cam, float(dist)


def main():
    t0 = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    device = setup_render()
    objs = import_parts()
    scr = screen_quad()
    meshes = [o for o, _ in objs] + [scr]
    for o in meshes:  # imported normals are the CAD's own (smooth faces, sharp edges); nothing to recompute
        o.select_set(False)
    lo, hi = bounds(meshes)
    floor(float(lo[2]))
    mp = world()
    pts = sample_vertices(meshes)
    centre = Vector(((lo + hi) / 2).tolist())
    log(f"device {device}; {len(objs)} meshes; bbox {np.round((hi - lo) * 1000, 1).tolist()} mm; "
        f"scene {time.time() - t0:.1f} s")
    sc = bpy.context.scene
    times = []
    for rd in SCENE["renders"]:
        fin = rd["finish"]
        for o, cat in objs:
            o.data.materials.clear()
            o.data.materials.append(material_for(cat, fin))
        v = SCENE["views"][rd["view"]]
        cam, dist = camera(pts, centre, v["az"], v["el"])
        turn_lights(mp, v["az"])
        sc.camera = cam
        sc.render.filepath = rd["raw"]
        t = time.time()
        bpy.ops.render.render(write_still=True)
        dt = time.time() - t
        times.append(dict(finish=fin, view=rd["view"], seconds=round(dt, 1), camera_distance_m=round(float(dist), 3)))
        log(f"{fin} {rd['view']}: {dt:.1f} s (camera {dist:.3f} m from the centre)")
    json.dump(dict(device=device, renders=times, scene_seconds=round(time.time() - t0, 1)),
              open(SCENE["times"], "w"), indent=1)


main()
