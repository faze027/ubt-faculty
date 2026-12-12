"""Blender (5.x) script: dress the CC0 Quaternius base characters for the viewer and export two web figures.

    blender -b --factory-startup -P tools/make_people.py -- ../assets_dl out/assets [preview.png]

Sources (both CC0 1.0, quaternius.itch.io, downloaded 2026-12-12, kept outside the repo in ../assets_dl):
  Universal Base Characters [Standard]  - Superhero_Male / _Female FullBody glTF + hairstyles rigged to the Head bone
  Universal Animation Library [Standard] - UAL1_Standard.glb (same 65-bone rig)

The free bodies are base meshes (underwear, bald, athletic build). Here they get:
  * clothing zones cut from the body by height / reach in the T-pose: shoes, trousers, top, sleeves (forearm),
    each its own material so the viewer can recolour per person (sleeves can take the skin material = T-shirt);
  * the sculpted muscle detail smoothed out of the clothed zones and the clothes pushed out a few mm;
  * a slightly narrower chest / shoulders (the 'superhero' build reads as a bodybuilder);
  * three hairstyles each, bound to the character's own skeleton; eyebrows kept;
  * six animations: Idle, Idle_Talking, Walk, Walk_Formal, Sitting_Idle, Sitting_Talking.
Output: people_m.glb, people_f.glb (textures 1024 px JPEG)."""
import bpy, bmesh, sys, os, math
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT = argv[0], argv[1]
PREVIEW = argv[2] if len(argv) > 2 else None
UBC = os.path.join(SRC, "ubc", "x", "Universal Base Characters[Standard]")
BODY_DIR = os.path.join(UBC, "Base Characters", "Godot - UE")
HAIR_DIR = os.path.join(UBC, "Hairstyles", "Rigged to Head Bone", "glTF (Godot -Unreal)")
UAL = os.path.join(SRC, "ual", "x", "Universal Animation Library[Standard]", "Unreal-Godot", "UAL1_Standard.glb")
KEEP_GUARD = ["Idle_Loop", "Walk_Loop", "Jog_Fwd_Loop", "Sprint_Loop", "Punch_Cross", "Punch_Jab", "Interact"]   # For My Lashes guard
KEEP = ["Idle_Loop", "Idle_Talking_Loop", "Walk_Loop", "Walk_Formal_Loop", "Sitting_Idle_Loop", "Sitting_Talking_Loop"]
SETS = {"m": ("Superhero_Male_FullBody.gltf", ["Hair_SimpleParted", "Hair_Buzzed", "Hair_Beard"]),
        "f": ("Superhero_Female_FullBody.gltf", ["Hair_Long", "Hair_Buns", "Hair_BuzzedFemale"])}
os.makedirs(OUT, exist_ok=True)


def imp(path, merge=False):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path, merge_vertices=merge)   # merged: seams must not crack when the cloth is smoothed
    new = [o for o in bpy.data.objects if o not in before]
    for o in list(new):
        if o.type == "MESH" and o.name.startswith("Icosphere"):
            bpy.data.objects.remove(o, do_unlink=True)
            new.remove(o)
    return new


def mat(name, rgb, rough=0.85):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    return m


def shrink_textures(maxpx=1024):
    for im in bpy.data.images:
        if im.size[0] > maxpx:
            im.scale(maxpx, maxpx)
        im.file_format = "JPEG"


def dress(body, arm):
    """Split the body's faces into zones (T-pose, +Z up, character faces -Y): skin / top / sleeve / trousers / shoes."""
    me = body.data
    zs = [v.co.z for v in me.vertices]
    H = max(zs) - min(zs)
    z0 = min(zs)
    hb = {b.name: (arm.matrix_world @ b.head_local) for b in arm.data.bones}
    waist = hb["pelvis"].z + 0.10 * H * 0.6
    neck = hb["neck_01"].z - 0.02
    ankle = hb["foot_l"].z + 0.035
    elbow_x = abs(hb["lowerarm_l"].x)
    wrist_x = abs(hb["hand_l"].x) - 0.03
    skin_mat = me.materials[0]
    mats = {"skin": 0}
    for name, rgb in (("Top", (0.20, 0.27, 0.40)), ("Sleeve", (0.20, 0.27, 0.40)), ("Trousers", (0.10, 0.11, 0.14)), ("Shoes", (0.05, 0.05, 0.05))):
        me.materials.append(mat(name, rgb, 0.9 if name != "Shoes" else 0.45))
        mats[name] = len(me.materials) - 1
    bm = bmesh.new()
    bm.from_mesh(me)
    # straight seams: cut the mesh along the hem / cuff planes first, so zones end on a clean line, not a sawtooth
    for co, no in (((0, 0, waist), (0, 0, 1)), ((0, 0, ankle), (0, 0, 1)), ((0, 0, neck), (0, 0, 1)),
                   ((elbow_x, 0, 0), (1, 0, 0)), ((-elbow_x, 0, 0), (1, 0, 0)), ((wrist_x, 0, 0), (1, 0, 0)), ((-wrist_x, 0, 0), (1, 0, 0)),
                   ((0.085, 0, 0), (1, 0, 0)), ((-0.085, 0, 0), (1, 0, 0))):
        geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co, plane_no=no)
    bm.faces.ensure_lookup_table()
    zone = {}
    for f in bm.faces:
        c = f.calc_center_median()
        ax = abs(c.x)
        if c.z >= neck and ax < 0.085:                      # head + neck (shoulders stay covered)
            k = "skin"
        elif c.z < ankle:
            k = "Shoes"
        elif c.z < waist and ax < 0.35:
            k = "Trousers"
        elif ax < elbow_x:
            k = "Top"
        elif ax < wrist_x:
            k = "Sleeve"
        else:
            k = "skin"
        f.material_index = mats[k]
        zone[f.index] = k
    # clothed verts: smooth the sculpted anatomy away, then push the fabric out
    push = {"Top": 0.008, "Sleeve": 0.007, "Trousers": 0.014, "Shoes": 0.014}   # seams are merged, so no gaps; looser trousers
    vz = {}
    for f in bm.faces:
        k = zone[f.index]
        for v in f.verts:
            if k != "skin" and vz.get(v.index, "skin") == "skin":
                vz[v.index] = k
            elif k == "skin":
                vz[v.index] = "edge" if vz.get(v.index, "skin") != "skin" else "skin"
    cloth = [v for v in bm.verts if vz.get(v.index) in push]
    for _ in range(4):
        bmesh.ops.smooth_vert(bm, verts=cloth, factor=0.4, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    shoes = [v for v in bm.verts if vz.get(v.index) == "Shoes"]
    for _ in range(8):                                   # toes -> a shoe shape
        bmesh.ops.smooth_vert(bm, verts=shoes, factor=0.6, use_axis_x=True, use_axis_y=True, use_axis_z=False)
    bm.normal_update()
    chest_lo, chest_hi = waist, neck
    for v in cloth:
        v.co += v.normal * push[vz[v.index]]
    sh_x = abs(hb["upperarm_l"].x)
    for v in bm.verts:                                   # calmer build: narrower chest, slimmer shoulders and upper arms
        z, ax = v.co.z, abs(v.co.x)
        if chest_lo < z < chest_hi + 0.12 and ax < sh_x:
            t = min(1.0, (z - chest_lo) / max(0.01, chest_hi - chest_lo))
            v.co.x *= 1.0 - 0.10 * t
            v.co.y *= 1.0 - 0.07 * t
        elif sh_x <= ax < elbow_x + 0.05 and z > chest_lo:  # deltoid / biceps: pull the bulk in towards the bone line
            cz = hb["upperarm_l"].z
            v.co.z = cz + (z - cz) * 0.88
            v.co.y *= 0.88
            v.co.x -= math.copysign(0.02, v.co.x)
    bm.to_mesh(me)
    bm.free()
    bpy.context.view_layer.objects.active = body       # imported custom normals no longer fit the edited shape
    with bpy.context.temp_override(object=body, active_object=body):
        bpy.ops.mesh.customdata_custom_splitnormals_clear()
    for poly in me.polygons:
        poly.use_smooth = True
    me.update()


def behead(body, arm):
    """Guard only: remove the head (a camera is mounted on the neck in the game) and leave a short neck stub."""
    hb = {b.name: (arm.matrix_world @ b.head_local) for b in arm.data.bones}
    cut = hb["neck_01"].z + 0.06
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, cut), plane_no=(0, 0, 1))
    dead = [f for f in bm.faces if f.calc_center_median().z > cut and abs(f.calc_center_median().x) < 0.2]
    bmesh.ops.delete(bm, geom=dead, context="FACES")
    bm.to_mesh(body.data)
    bm.free()


def build(key, guard=False):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    fn, hairs = SETS[key]
    if guard:
        hairs = []
    new = imp(os.path.join(BODY_DIR, fn), merge=True)
    arm = next(o for o in new if o.type == "ARMATURE")
    meshes = [o for o in new if o.type == "MESH"]
    body = max(meshes, key=lambda o: len(o.data.vertices))
    body.name = "Body"
    for o in meshes:
        if o is not body and (guard or not o.name.startswith(("Eyes", "Eyebrows"))):
            bpy.data.objects.remove(o, do_unlink=True)
    dress(body, arm)
    if guard:
        behead(body, arm)
    for h in hairs:                                      # rebind each hairstyle to this skeleton
        hn = imp(os.path.join(HAIR_DIR, h + ".gltf"))
        for o in hn:
            if o.type == "MESH":
                o.name = h
                o.parent = arm
                o.matrix_parent_inverse.identity()
                for md in o.modifiers:
                    if md.type == "ARMATURE":
                        md.object = arm
                for ms in o.material_slots:              # one shared hair material per figure, recoloured in the viewer
                    ms.material.name = "Hair"
        for o in hn:
            if o.type == "ARMATURE":
                bpy.data.objects.remove(o, do_unlink=True)
    hair_mats = [m for m in bpy.data.materials if m.name.startswith("Hair")]
    for o in bpy.data.objects if hair_mats else []:
        if o.type == "MESH" and o.name in hairs:
            for ms in o.material_slots:
                ms.material = hair_mats[0]
    # animations from the library (same bone names)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=UAL)
    for o in [o for o in bpy.data.objects if o not in before]:
        bpy.data.objects.remove(o, do_unlink=True)
    for a in list(bpy.data.actions):
        if a.name.split(".")[0] not in (KEEP_GUARD if guard else KEEP):
            bpy.data.actions.remove(a)
    arm.animation_data_create()
    for a in bpy.data.actions:
        a.name = a.name.split(".")[0]
        a.use_fake_user = True
        tr = arm.animation_data.nla_tracks.new()
        tr.name = a.name
        st = tr.strips.new(a.name, int(a.frame_range[0]), a)
        if hasattr(st, "action_slot") and a.slots:
            st.action_slot = a.slots[0]
        tr.mute = True
    arm.animation_data.action = None
    arm.name = "Rig"
    shrink_textures()
    out = os.path.join(OUT, "guard.glb" if guard else f"people_{key}.glb")
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_animations=True, export_animation_mode="NLA_TRACKS",
                              export_image_format="JPEG", export_jpeg_quality=82, export_yup=True, export_apply=False,
                              export_morph=False, export_skins=True, export_draco_mesh_compression_enable=False)
    print("WROTE", out, os.path.getsize(out) // 1024, "KB", [m.name for m in bpy.data.materials])
    return out


if os.environ.get("GUARD_ONLY"):
    build("m", guard=True)
    sys.exit(0)
outs = [build(k) for k in ("m", "f")]
with open(os.path.join(OUT, "PEOPLE_SOURCES.md"), "w", encoding="utf-8") as f:
    f.write("# People figures (people_m.glb, people_f.glb)\n\n"
            "Made by tools/make_people.py from two CC0 1.0 (public domain) packs by Quaternius (quaternius.com):\n\n"
            "- Universal Base Characters [Standard] - https://quaternius.itch.io/universal-base-characters\n"
            "- Universal Animation Library [Standard] - https://quaternius.itch.io/universal-animation-library\n\n"
            "Changes: clothing zones (top, sleeves, trousers, shoes) cut from the base bodies, anatomy smoothed under the clothes, "
            "slimmer build, hairstyles bound to the skeleton, six animations kept, textures reduced to 1024 px.\n")

if PREVIEW:                                              # lit preview: both figures, a few hair / colour variants, mid-walk
    bpy.ops.wm.read_factory_settings(use_empty=True)
    cols = [((0.55, 0.12, 0.10), (0.15, 0.17, 0.22)), ((0.85, 0.82, 0.76), (0.28, 0.24, 0.18)), ((0.12, 0.30, 0.22), (0.08, 0.09, 0.12))]
    for i, path in enumerate(outs * 2):
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=path)
        new = [o for o in bpy.data.objects if o not in before]
        rig = next(o for o in new if o.type == "ARMATURE")
        rig.location.x = i * 0.9
        hn = SETS["mf"[i % 2]][1]
        for o in new:
            if o.type == "MESH" and o.name.split(".")[0] in hn:
                o.hide_render = o.name.split(".")[0] != hn[(i // 2) % 3]
            if o.type == "MESH" and o.name.startswith("Body"):
                for ms in o.material_slots:
                    m = ms.material.copy(); ms.material = m
                    c = cols[i % 3]
                    if m.name.startswith(("Top", "Sleeve")):
                        m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*c[0], 1)
                    if m.name.startswith("Trousers"):
                        m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*c[1], 1)
        act = bpy.data.actions.get(["Idle_Talking_Loop", "Walk_Loop", "Idle_Loop"][i % 3])
        if rig.animation_data and act:
            for t in rig.animation_data.nla_tracks:
                t.mute = t.name != act.name
        bpy.context.scene.frame_set(12)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    bpy.context.scene.collection.objects.link(cam)
    cam.location = (2.25, -6.0, 1.0)
    cam.rotation_euler = (math.radians(87), 0, 0)
    cam.data.lens = 42
    bpy.context.scene.camera = cam
    for rot, e in (((0.9, 0.1, 0.5), 3.5), ((1.2, 0, -1.6), 1.2)):
        l = bpy.data.objects.new("l", bpy.data.lights.new("l", "SUN"))
        l.data.energy = e
        l.rotation_euler = rot
        bpy.context.scene.collection.objects.link(l)
    w = bpy.data.worlds.new("w")
    w.color = (0.55, 0.56, 0.58)
    bpy.context.scene.world = w
    s = bpy.context.scene
    s.render.resolution_x, s.render.resolution_y = 1100, 650
    s.render.filepath = PREVIEW
    bpy.ops.render.render(write_still=True)
