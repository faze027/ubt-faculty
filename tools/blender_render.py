"""Photoreal stills of the UBT Faculty model in Blender Cycles (free, GPU path tracing).

Input : out/blender/model.glb  + out/blender/views.json   (written by viewer.html?export, slimmed by glb_slim.py)
Output: out/renders/blender/<view>.png  and  out/blender/ubt_faculty.blend  (open it to look around / tweak)

Run (headless):
  blender -b -P tools/blender_render.py -- [--views 01_exterior,04_studio] [--samples 256] [--res 1920x1080] [--preview]
--preview = 960x540, 64 samples (quick check). Nothing outside out/ is touched.
"""
import argparse
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "out"))
GLB = os.path.join(OUT, "blender", "model.glb")
VIEWS = os.path.join(OUT, "blender", "views.json")
RENDERS = os.path.join(OUT, "renders", "blender")
BLEND = os.path.join(OUT, "blender", "ubt_faculty.blend")

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument("--views", default="all")
ap.add_argument("--samples", type=int, default=0)
ap.add_argument("--res", default="1920x1080")
ap.add_argument("--preview", action="store_true")
ap.add_argument("--no-render", action="store_true", help="only build + save the .blend")
A = ap.parse_args(argv)

INTERIOR = {"03_lecture_2-4", "04_studio", "05_computer_lab", "06_library", "07_amphitheatre"}


def three_to_blender_vec(p):            # three.js / glTF (Y up) -> Blender (Z up)
    return Vector((p[0], -p[2], p[1]))


Q_UP = Quaternion((1, 0, 0), math.radians(90))     # the same axis change, as a rotation


def set_input(node, names, value):
    for n in names:
        if n in node.inputs:
            node.inputs[n].default_value = value
            return True
    return False


# ------------------------------------------------------------------ scene
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=GLB)
meta = json.load(open(VIEWS))

# ------------------------------------------------------------------ materials: what glTF cannot say
for mat in bpy.data.materials:
    if not mat.use_nodes:
        continue
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        continue
    name = mat.name.lower()
    if name.startswith("glass"):                              # real glazing: clear, thin, reflective
        set_input(bsdf, ["Transmission Weight", "Transmission"], 1.0)
        set_input(bsdf, ["Roughness"], 0.02)
        set_input(bsdf, ["IOR"], 1.52)
        set_input(bsdf, ["Alpha"], 1.0)
        for attr, val in (("blend_method", "OPAQUE"), ("surface_render_method", "DITHERED")):
            if hasattr(mat, attr):
                try:
                    setattr(mat, attr, val)
                except Exception:
                    pass
    if name == "light" or name.startswith("light_"):          # LED panels: ~4400 lm over 0.36 m2
        set_input(bsdf, ["Emission Strength"], 9.0)
    if name.startswith("exit"):
        set_input(bsdf, ["Emission Strength"], 6.0)

# ------------------------------------------------------------------ sky + sun (same CC0 HDRI as the viewer)
world = bpy.data.worlds.new("sky")
scene.world = world
world.use_nodes = True
wn = world.node_tree.nodes
wl = world.node_tree.links
wn.clear()
env = wn.new("ShaderNodeTexEnvironment")
env.image = bpy.data.images.load(os.path.join(OUT, meta.get("hdri", "assets/sky.hdr")))
mapn = wn.new("ShaderNodeMapping")
coord = wn.new("ShaderNodeTexCoord")
bg = wn.new("ShaderNodeBackground")
outn = wn.new("ShaderNodeOutputWorld")
mapn.inputs["Rotation"].default_value[2] = -float(meta.get("skyRot", 0.0))
bg.inputs["Strength"].default_value = 1.0
wl.new(coord.outputs["Generated"], mapn.inputs["Vector"])
wl.new(mapn.outputs["Vector"], env.inputs["Vector"])
wl.new(env.outputs["Color"], bg.inputs["Color"])
wl.new(bg.outputs["Background"], outn.inputs["Surface"])

sun_dir = three_to_blender_vec(meta["sun"]).normalized()          # direction TO the sun
sun = bpy.data.lights.new("sun", "SUN")
sun.energy = 4.0
sun.angle = math.radians(0.55)
sun_ob = bpy.data.objects.new("sun", sun)
scene.collection.objects.link(sun_ob)
sun_ob.rotation_mode = "QUATERNION"
sun_ob.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(sun_dir)

# ------------------------------------------------------------------ landscape: real CC0 models from Poly Haven
# out/assets/polyhaven/<id>/<id>_1k.gltf (downloaded by tools/get_polyhaven.py). Missing ones keep the viewer proxies.
PH = os.path.join(OUT, "assets", "polyhaven")
SITE = meta.get("site") or {}
LIB = {}


def _lib_root():
    lib_root = bpy.data.collections.get("asset_library")
    if lib_root is None:
        lib_root = bpy.data.collections.new("asset_library")
        scene.collection.children.link(lib_root)
    return lib_root


KIT = {   # packs that are kits of parts: build one item from named parts
    "modular_street_seating": ["seat", "seat_back", "crossbar", "back_support_l", "back_support_r", "legs_single",
                               "legs_double", "arm_rest_01", "arm_rest_02", "suspended_support_01"],
    "metal_trash_can": ["metal_trash_can", "metal_trash_can_handle_left", "metal_trash_can_handle_right"]}


def ph_asset(aid):
    if aid == "modern_lamp" and aid not in LIB:           # modelled LED street light (tools/modern_lamp.py)
        sys.path.insert(0, HERE)
        from modern_lamp import make_modern_lamp
        col = bpy.data.collections.new("lib_modern_lamp")
        _lib_root().children.link(col)
        LIB[aid] = [make_modern_lamp("modern_lamp_v0", col)]
        return LIB[aid]
    if aid == "bush" and aid not in LIB:                  # dense shrubs from the tree's leaf sprays (tools/ph_bush.py)
        tree = ph_asset("tree_small_02")
        if not tree:
            LIB[aid] = None
            return None
        sys.path.insert(0, HERE)
        from ph_bush import make_bush
        col = bpy.data.collections.new("lib_bush")
        _lib_root().children.link(col)
        LIB[aid] = [make_bush(tree[0], 40 + b, f"bush_v{b}", col) for b in range(3)]
        return LIB[aid]
    return _ph_asset(aid)


def _ph_asset(aid):
    """Import a Poly Haven glTF once and split it into variants. Packs (21 grass clumps in a row, 4 shrubs side by
    side) become separate variants by grouping meshes whose plan footprints overlap. Each variant is baked into one
    object with its base centre at the origin, kept in a hidden library collection. Returns [objects] or None."""
    if aid in LIB:
        return LIB[aid]
    f = os.path.join(PH, aid, f"{aid}_1k.gltf")
    if not os.path.exists(f):
        LIB[aid] = None
        return None
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=f)
    new = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in new if o.type == "MESH"]
    if aid in KIT:
        meshes = [o for o in meshes if o.name.split(".")[0] in KIT[aid]]
    boxes = []
    for o in meshes:
        pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
        boxes.append([min(p.x for p in pts), min(p.y for p in pts), max(p.x for p in pts), max(p.y for p in pts),
                      min(p.z for p in pts), max(p.z for p in pts)])
    parent = list(range(len(meshes)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in range(len(meshes)):
        for j in range(i + 1, len(meshes)):
            A, B_ = boxes[i], boxes[j]
            ox = min(A[2], B_[2]) - max(A[0], B_[0]); oy = min(A[3], B_[3]) - max(A[1], B_[1])
            small = min((A[2] - A[0]) * (A[3] - A[1]), (B_[2] - B_[0]) * (B_[3] - B_[1])) + 1e-9
            if ox > 0 and oy > 0 and ox * oy > 0.25 * small:   # real overlap, not neighbours touching
                parent[root(i)] = root(j)
    groups = {}
    for i in range(len(meshes)):
        groups.setdefault(0 if aid in KIT else root(i), []).append(i)
    col = bpy.data.collections.new("lib_" + aid)
    _lib_root().children.link(col)
    variants = []
    for k, idx in enumerate(groups.values()):
        x0 = min(boxes[i][0] for i in idx); y0 = min(boxes[i][1] for i in idx)
        x1 = max(boxes[i][2] for i in idx); y1 = max(boxes[i][3] for i in idx)
        z0 = min(boxes[i][4] for i in idx); z1 = max(boxes[i][5] for i in idx)
        off = Vector(((x0 + x1) / 2, (y0 + y1) / 2, z0))
        parts = []
        for i in idx:                                   # bake world transform, move base centre to the origin
            o = meshes[i]
            me = o.data.copy()
            me.transform(o.matrix_world)
            me.transform(Matrix.Translation(-off))
            ob = bpy.data.objects.new(f"{aid}_v{k}", me)
            col.objects.link(ob)
            parts.append(ob)
        if len(parts) > 1:                              # join multi-part variants (pot + soil + leaves) into one object
            with bpy.context.temp_override(active_object=parts[0], selected_editable_objects=parts, object=parts[0]):
                bpy.ops.object.join()
        v = parts[0]
        v["size"] = (x1 - x0, y1 - y0, z1 - z0)
        variants.append(v)
    for o in new:                                       # drop the raw import
        bpy.data.objects.remove(o, do_unlink=True)
    variants.sort(key=lambda o: -o["size"][2])          # tallest first
    LIB[aid] = variants
    return variants


SITE_SCALE = {"tree_small_02": 2.0, "island_tree_02": 2.5, "shrub_02": 0.75, "shrub_04": 3.0}   # mature campus sizes


def place(aid, x_plan, y_plan, yaw, scale=1.0, z=0.0, pick=None):
    vs = ph_asset(aid)
    if not vs:
        return False
    v = vs[pick % len(vs)] if pick is not None else vs[0]
    inst = bpy.data.objects.new(aid, v.data)             # linked duplicate: shares the mesh, costs nothing
    inst.location = (x_plan, y_plan, z)                  # plan (x, y) is already Blender's x, y
    inst.rotation_euler = (0, 0, yaw)
    sc = scale * SITE_SCALE.get(aid, 1.0)
    inst.scale = (sc, sc, sc)
    site_col.objects.link(inst)
    return True


site_col = bpy.data.collections.new("site")
scene.collection.children.link(site_col)
placed = {}
for kind in ("trees", "shrubs"):
    for n, t in enumerate(SITE.get(kind, [])):
        x, y, sc, aid, yaw = t
        placed[kind] = placed.get(kind, 0) + place(aid, x, y, yaw, sc, pick=n * 7 + 3)
for x, y, rot in SITE.get("benches", []):
    placed["benches"] = placed.get("benches", 0) + place("modular_street_seating", x, y, rot)
for x, y, rot in SITE.get("lamps", []):
    placed["lamps"] = placed.get("lamps", 0) + place("modern_lamp", x, y, rot)
for x, y, _ in SITE.get("bins", []):
    placed["bins"] = placed.get("bins", 0) + place("metal_trash_can", x, y, 0)
# hide the library originals from the render
lib = bpy.data.collections.get("asset_library")
if lib:
    lib.hide_render = True                               # originals stay out of the picture; GN still instances them
# proxies: drop the ones a real model replaced
REPL = {"proxy_tree_bark": "trees", "proxy_tree_leaf": "trees", "proxy_tree_leaf2": "trees", "proxy_shrub": "shrubs",
        "proxy_bench": "benches", "proxy_steel": "benches"}
for ob in list(bpy.data.objects):
    if ob.type == "MESH" and ob.data.materials:
        mn = ob.data.materials[0].name if ob.data.materials[0] else ""
        key = REPL.get(mn.split(".")[0])
        if key and placed.get(key):
            bpy.data.objects.remove(ob, do_unlink=True)
print(f"[render] site models placed: {placed}", flush=True)

# lawn texture: the CC0 grass map reads lime green in Cycles; pull it to a late-summer Kosovo lawn
for mat in bpy.data.materials:
    if not mat.use_nodes:
        continue
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if mat.name.split(".")[0] != "ground" or bsdf is None or not bsdf.inputs["Base Color"].links:
        continue
    src = bsdf.inputs["Base Color"].links[0].from_socket
    hs = nt.nodes.new("ShaderNodeHueSaturation")
    hs.inputs["Hue"].default_value = 0.47                 # a touch toward yellow-olive
    hs.inputs["Saturation"].default_value = 0.72
    hs.inputs["Value"].default_value = 0.62
    nt.links.new(src, hs.inputs["Color"])
    nt.links.new(hs.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.95
    print(f"[render] lawn material toned: {mat.name}", flush=True)

# surface detail (same idea as the viewer's shader layer): every flat-colour material gets world-space grain in colour,
# roughness and a real bump, so no surface renders as one flat value. Image-textured materials are left as they are.
def _detail(mat):
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None or any(n.type == "TEX_IMAGE" for n in nt.nodes):
        return False
    bc = bsdf.inputs["Base Color"]
    if bc.links or bsdf.inputs["Alpha"].default_value < 0.99:
        return False
    tw = bsdf.inputs.get("Transmission Weight") or bsdf.inputs.get("Transmission")
    if tw is not None and tw.default_value > 0.01:
        return False
    es = bsdf.inputs.get("Emission Strength")
    if es is not None and es.default_value > 0.3 and any(bsdf.inputs["Emission Color"].default_value[:3]):
        return False
    c = bc.default_value
    lum = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    met, rough = bsdf.inputs["Metallic"].default_value, bsdf.inputs["Roughness"].default_value
    if met >= 0.5:
        F, ca, ra, bump, streak = 70, .12, .45, .10, True
    elif rough < 0.35:
        F, ca, ra, bump, streak = 60, .05, .30, .02, False
    elif lum < 0.05:
        F, ca, ra, bump, streak = 190, .14, .30, .08, False
    elif lum < 0.35:
        F, ca, ra, bump, streak = 110, .12, .30, .10, False
    else:
        F, ca, ra, bump, streak = 38, .14, .45, .14, False
        if lum > 0.8:
            bc.default_value = (c[0] * .9, c[1] * .9, c[2] * .9, 1)
    N = nt.nodes.new
    geo = N("ShaderNodeNewGeometry")
    mp = N("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1, 1, 0.04) if streak else (1, 1, 1)      # brushed: streaks run vertically
    nt.links.new(geo.outputs["Position"], mp.inputs["Vector"])
    fine = N("ShaderNodeTexNoise"); fine.inputs["Scale"].default_value = F; fine.inputs["Detail"].default_value = 4
    mac = N("ShaderNodeTexNoise"); mac.inputs["Scale"].default_value = 0.7; mac.inputs["Detail"].default_value = 2
    nt.links.new(mp.outputs["Vector"], fine.inputs["Vector"]); nt.links.new(geo.outputs["Position"], mac.inputs["Vector"])

    def lin(src, a, b):                                    # a * src + b
        m = N("ShaderNodeMath"); m.operation = "MULTIPLY_ADD"
        nt.links.new(src, m.inputs[0]); m.inputs[1].default_value = a; m.inputs[2].default_value = b
        return m.outputs[0]
    # factor = 1 + ca*((fine-.5)*2-.4) + .07*((mac-.5)*2-.4)   (biased darker, as in the viewer)
    f1 = lin(fine.outputs["Fac"], 2 * ca, 1 - 1.4 * ca)
    f2 = lin(mac.outputs["Fac"], 2 * .07, -1.4 * .07)
    add = N("ShaderNodeMath"); add.operation = "ADD"; nt.links.new(f1, add.inputs[0]); nt.links.new(f2, add.inputs[1])
    col = N("ShaderNodeVectorMath"); col.operation = "SCALE"
    col.inputs[0].default_value = bc.default_value[:3]; nt.links.new(add.outputs[0], col.inputs["Scale"])
    nt.links.new(col.outputs["Vector"], bc)
    nt.links.new(lin(fine.outputs["Fac"], 2 * ra * rough, rough * (1 - ra)), bsdf.inputs["Roughness"])
    bp = N("ShaderNodeBump"); bp.inputs["Strength"].default_value = bump; bp.inputs["Distance"].default_value = 0.002
    nt.links.new(fine.outputs["Fac"], bp.inputs["Height"])
    if not bsdf.inputs["Normal"].links:
        nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return True


_nd = sum(1 for mat in list(bpy.data.materials) if mat.use_nodes and mat.users and _detail(mat))
print(f"[render] surface detail added to {_nd} flat materials", flush=True)

# distant tree belt: breaks the hard lawn/sky line (Blender only, beyond the site plan)
import random as _rnd
_r = _rnd.Random(11)
cx0, cy0 = float(SITE.get("cx", 30.0)), float(SITE.get("cy", 0.0))
belt = 0
for _ in range(4000):
    if belt >= 260:
        break
    a, d = _r.uniform(0, 6.283), _r.uniform(95, 240)
    x, y = cx0 + math.cos(a) * d, cy0 + math.sin(a) * d
    belt += place(("tree_small_02", "island_tree_02")[_r.random() < 0.4], x, y, _r.uniform(0, 6.283),
                  _r.uniform(0.9, 1.5), pick=belt)
print(f"[render] distant tree belt: {belt}", flush=True)

# 3D grass: scatter real grass clumps over the lawn near the building (texture beyond)
grass = bpy.data.collections.new("grass_variants")
_lib_root().children.link(grass)
for gid in ("grass_bermuda_01", "grass_medium_01"):
    for v in ph_asset(gid) or []:
        if v["size"][2] >= 0.1 and min(v["size"][0], v["size"][1]) >= 0.1:   # skip the tiny tufts
            grass.objects.link(v)
if grass.objects and SITE.get("lawn"):
    import bmesh
    from mathutils.geometry import tessellate_polygon
    me = bpy.data.meshes.new("lawn")
    bm = bmesh.new()
    for outer, holes in SITE["lawn"]:
        rings = [outer] + holes
        tris = tessellate_polygon([[Vector((p[0], p[1], 0.0)) for p in ring] for ring in rings])
        flat = [p for ring in rings for p in ring]
        vs = [bm.verts.new((p[0], p[1], 0.005)) for p in flat]
        for a, b, c in tris:
            try:
                bm.faces.new((vs[a], vs[b], vs[c]))
            except ValueError:
                pass
    bm.to_mesh(me)
    bm.free()
    lawn_ob = bpy.data.objects.new("lawn_scatter", me)
    site_col.objects.link(lawn_ob)
    # geometry nodes: distribute points (denser near the building), instance grass clumps, random yaw + size
    ng = bpy.data.node_groups.new("grass_scatter", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N = ng.nodes
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    dist = N.new("GeometryNodeDistributePointsOnFaces")
    dist.distribute_method = "POISSON"
    dist.inputs["Distance Min"].default_value = 0.1
    dist.inputs["Density Max"].default_value = 45.0
    dist.inputs["Seed"].default_value = 3
    pos = N.new("GeometryNodeInputPosition")
    cen = N.new("FunctionNodeInputVector")
    cen.vector = (float(SITE.get("cx", 30.0)), float(SITE.get("cy", 0.0)), 0.0)
    dd = N.new("ShaderNodeVectorMath")
    dd.operation = "DISTANCE"
    fall = N.new("ShaderNodeMapRange")
    fall.inputs["From Min"].default_value = 45.0         # full density within 45 m of the centre, none past 85 m
    fall.inputs["From Max"].default_value = 85.0
    fall.inputs["To Min"].default_value = 1.0
    fall.inputs["To Max"].default_value = 0.0
    inst = N.new("GeometryNodeInstanceOnPoints")
    obi = N.new("GeometryNodeCollectionInfo")
    obi.inputs["Collection"].default_value = grass
    obi.inputs["Separate Children"].default_value = True
    obi.inputs["Reset Children"].default_value = True
    inst.inputs["Pick Instance"].default_value = True
    rv = N.new("FunctionNodeRandomValue")
    rv.data_type = "FLOAT_VECTOR"
    rv.inputs["Min"].default_value = (0, 0, 0)
    rv.inputs["Max"].default_value = (0, 0, 6.283)
    rs = N.new("FunctionNodeRandomValue")
    rs.data_type = "FLOAT"
    _fl = [i for i in rs.inputs if i.type == "VALUE" and i.name in ("Min", "Max")]   # float Min / Max sockets
    _fl[0].default_value, _fl[1].default_value = 0.8, 1.35     # mown lawn: ~0.12-0.4 m tufts
    _sout = next(o for o in rs.outputs if o.type == "VALUE")
    L_ = ng.links
    L_.new(gi.outputs[0], dist.inputs["Mesh"])
    L_.new(pos.outputs[0], dd.inputs[0])
    L_.new(cen.outputs[0], dd.inputs[1])
    L_.new(dd.outputs["Value"], fall.inputs["Value"])
    L_.new(fall.outputs["Result"], dist.inputs["Density Factor"])
    L_.new(dist.outputs["Points"], inst.inputs["Points"])
    L_.new(obi.outputs[0], inst.inputs["Instance"])
    L_.new(rv.outputs[0], inst.inputs["Rotation"])
    L_.new(_sout, inst.inputs["Scale"])
    L_.new(inst.outputs[0], go.inputs[0])
    mod = lawn_ob.modifiers.new("grass", "NODES")
    mod.node_group = ng
    print("[render] 3D grass scatter on the lawn", flush=True)

# ------------------------------------------------------------------ cameras
cams = {}
for name, v in meta["views"].items():
    cd = bpy.data.cameras.new(name)
    cd.sensor_fit = "VERTICAL"
    cd.angle = math.radians(v["fov"])
    cd.clip_start = 0.05
    cd.clip_end = 3000
    ob = bpy.data.objects.new(name, cd)
    scene.collection.objects.link(ob)
    ob.location = three_to_blender_vec(v["p"])
    x, y, z, w = v["q"]
    ob.rotation_mode = "QUATERNION"
    ob.rotation_quaternion = Q_UP @ Quaternion((w, x, y, z))
    cams[name] = ob

# ------------------------------------------------------------------ Cycles on the GPU
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
device = "CPU"
for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
    try:
        prefs.compute_device_type = kind
        prefs.get_devices()
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == kind
            device = kind
            break
    except Exception:
        continue
scene.cycles.device = "GPU" if device != "CPU" else "CPU"
print(f"[render] Cycles device: {device}", flush=True)
w, h = (960, 540) if A.preview else map(int, A.res.lower().split("x"))
scene.render.resolution_x, scene.render.resolution_y = w, h
scene.render.resolution_percentage = 100
scene.cycles.use_denoising = True
scene.cycles.use_adaptive_sampling = True
scene.cycles.max_bounces = 8
scene.cycles.transmission_bounces = 8
scene.cycles.glossy_bounces = 4
scene.cycles.caustics_reflective = False
scene.cycles.caustics_refractive = False
scene.cycles.blur_glossy = 1.0
scene.render.use_persistent_data = True
scene.render.image_settings.file_format = "PNG"
try:
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
except Exception:
    try:
        scene.view_settings.view_transform = "Filmic"
        scene.view_settings.look = "Medium High Contrast"
    except Exception:
        pass

os.makedirs(os.path.dirname(BLEND), exist_ok=True)
scene.camera = cams.get("01_exterior") or next(iter(cams.values()))
bpy.ops.wm.save_as_mainfile(filepath=BLEND)
print(f"[render] saved {BLEND}", flush=True)
if A.no_render:
    sys.exit(0)

# ------------------------------------------------------------------ render
os.makedirs(RENDERS, exist_ok=True)
todo = list(cams) if A.views == "all" else [v for v in A.views.split(",") if v in cams]
for name in todo:
    inside = name in INTERIOR
    scene.camera = cams[name]
    scene.cycles.samples = A.samples or (64 if A.preview else (384 if inside else 192))
    scene.view_settings.exposure = -0.3 if inside else 0.0         # white rooms + lit panels: hold the highlights
    scene.render.filepath = os.path.join(RENDERS, name + ".png")
    print(f"[render] {name}  {w}x{h}  {scene.cycles.samples} spp ...", flush=True)
    bpy.ops.render.render(write_still=True)
print("[render] done", flush=True)
