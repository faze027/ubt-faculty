"""Viewer-weight versions of the Poly Haven site models -> out/assets/site_lod.glb   (run inside Blender:
   blender -b -P tools/make_site_lod.py)
Packs are split into variants exactly as tools/blender_render.py does (same order: tallest first), each baked with its
base centre at the origin and named <asset>__<k>. Trees: the modelled leaves (1-2 M triangles) are thinned to a random
share of leaf clusters, each kept cluster enlarged so the crown stays full, then everything is decimated to ~70k tris."""
import os
import sys
import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ph_bush import make_bush
from modern_lamp import make_modern_lamp
PH = os.path.normpath(os.path.join(HERE, "..", "out", "assets", "polyhaven"))
OUT = os.path.normpath(os.path.join(HERE, "..", "out", "assets", "site_lod.glb"))
ASSETS = ["tree_small_02", "island_tree_02", "modular_street_seating", "metal_trash_can"]   # lamps: tools/modern_lamp.py
KIT = {"modular_street_seating": ["seat", "seat_back", "crossbar", "back_support_l", "back_support_r", "legs_single",
                                  "legs_double", "arm_rest_01", "arm_rest_02", "suspended_support_01"],
       "metal_trash_can": ["metal_trash_can", "metal_trash_can_handle_left", "metal_trash_can_handle_right"]}
TREE = {"tree_small_02": 0.10, "island_tree_02": 0.14}     # share of leaf clusters kept
TARGET = {"tree": 35000, "other": 30000}     # viewer weight: ~2.5 M tris for all 70 trees

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
keep_col = bpy.data.collections.new("lod")
scene.collection.children.link(keep_col)


def variants(aid):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(PH, aid, f"{aid}_1k.gltf"))
    new = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in new if o.type == "MESH"]
    if aid in KIT:
        meshes = [o for o in meshes if o.name.split(".")[0] in KIT[aid]]
    boxes = []
    for o in meshes:
        pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
        boxes.append([min(p.x for p in pts), min(p.y for p in pts), max(p.x for p in pts), max(p.y for p in pts),
                      min(p.z for p in pts), max(p.z for p in pts)])
    par = list(range(len(meshes)))

    def root(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    for i in range(len(meshes)):
        for j in range(i + 1, len(meshes)):
            A, B = boxes[i], boxes[j]
            ox = min(A[2], B[2]) - max(A[0], B[0]); oy = min(A[3], B[3]) - max(A[1], B[1])
            small = min((A[2] - A[0]) * (A[3] - A[1]), (B[2] - B[0]) * (B[3] - B[1])) + 1e-9
            if ox > 0 and oy > 0 and ox * oy > 0.25 * small:   # real overlap, not neighbours touching
                par[root(i)] = root(j)
    groups = {}
    for i in range(len(meshes)):
        groups.setdefault(0 if aid in KIT else root(i), []).append(i)
    out = []
    for idx in groups.values():
        x0 = min(boxes[i][0] for i in idx); y0 = min(boxes[i][1] for i in idx)
        x1 = max(boxes[i][2] for i in idx); y1 = max(boxes[i][3] for i in idx)
        z0 = min(boxes[i][4] for i in idx); z1 = max(boxes[i][5] for i in idx)
        off = Vector(((x0 + x1) / 2, (y0 + y1) / 2, z0))
        parts = []
        for i in idx:
            me = meshes[i].data.copy()
            me.transform(meshes[i].matrix_world)
            me.transform(Matrix.Translation(-off))
            ob = bpy.data.objects.new("tmp", me)
            keep_col.objects.link(ob)
            parts.append(ob)
        if len(parts) > 1:
            with bpy.context.temp_override(active_object=parts[0], selected_editable_objects=parts, object=parts[0]):
                bpy.ops.object.join()
        out.append((z1 - z0, parts[0]))
    for o in new:
        bpy.data.objects.remove(o, do_unlink=True)
    out.sort(key=lambda t: -t[0])                            # tallest first, as in blender_render.py
    return [o for _, o in out]


def thin_leaves(ob, keep, seed):
    """Keep a random share of leaf clusters (connected islands of the leaves material), enlarge each about its centre."""
    me = ob.data
    li = [k for k, m in enumerate(me.materials) if m and "leaves" in m.name.lower()]
    if not li:
        return
    nf, nv = len(me.polygons), len(me.vertices)
    fmat = np.zeros(nf, np.int32); me.polygons.foreach_get("material_index", fmat)
    leaf_f = np.isin(fmat, li)
    ev = np.zeros(len(me.edges) * 2, np.int32); me.edges.foreach_get("vertices", ev); ev = ev.reshape(-1, 2)
    # leaf vertices
    lstart = np.zeros(nf, np.int32); me.polygons.foreach_get("loop_start", lstart)
    ltot = np.zeros(nf, np.int32); me.polygons.foreach_get("loop_total", ltot)
    lv = np.zeros(len(me.loops), np.int32); me.loops.foreach_get("vertex_index", lv)
    fidx = np.repeat(np.arange(nf), ltot)                    # loop -> face
    is_leaf_v = np.zeros(nv, bool); is_leaf_v[lv[leaf_f[fidx]]] = True
    e = ev[is_leaf_v[ev[:, 0]] & is_leaf_v[ev[:, 1]]]
    lab = np.arange(nv)
    for _ in range(200):                                     # label propagation -> islands
        m = np.minimum(lab[e[:, 0]], lab[e[:, 1]])
        old = lab.copy()
        np.minimum.at(lab, e[:, 0], m); np.minimum.at(lab, e[:, 1], m)
        lab = lab[lab]
        if np.array_equal(old, lab):
            break
    rng = np.random.default_rng(seed)
    isl = np.unique(lab[is_leaf_v])
    kept = set(isl[rng.random(len(isl)) < keep].tolist())
    keep_v = np.array([l in kept for l in lab]) & is_leaf_v
    co = np.zeros(nv * 3, np.float32); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    # enlarge kept clusters about their centroid (cluster area x 1/keep^0.5 keeps the crown's coverage)
    s = min(2.6, (1 / keep) ** 0.4)
    kv = np.where(keep_v)[0]
    labs = lab[kv]
    uniq, inv = np.unique(labs, return_inverse=True)
    cen = np.zeros((len(uniq), 3)); cnt = np.bincount(inv)
    for a in range(3):
        cen[:, a] = np.bincount(inv, weights=co[kv, a]) / cnt
    co[kv] = cen[inv] + (co[kv] - cen[inv]) * s
    me.vertices.foreach_set("co", co.ravel())
    # delete leaf faces whose cluster was dropped
    drop_v = is_leaf_v & ~keep_v
    bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table()
    df = [f for f in bm.faces if leaf_f[f.index] and drop_v[f.verts[0].index]]
    bmesh.ops.delete(bm, geom=df, context="FACES")
    bm.to_mesh(me); bm.free()
    print(f"[lod] {ob.name}: leaf clusters {len(isl)} -> {len(kept)}, scale x{s:.2f}", flush=True)


def tris(ob):
    ob.data.calc_loop_triangles()
    return len(ob.data.loop_triangles)


for aid in ASSETS:
    vs = variants(aid)
    for k, ob in enumerate(vs):
        ob.name = f"{aid}__{k}"
        ob.data.name = ob.name
        if aid == "tree_small_02" and k == 0:              # dense shrubs from this tree's leaf sprays (before thinning)
            for b in range(3):
                bo = make_bush(ob, 40 + b, f"bush__{b}", keep_col)
                mod = bo.modifiers.new("dec", "DECIMATE"); mod.ratio = min(1.0, 9000 / tris(bo))
                with bpy.context.temp_override(object=bo, active_object=bo):
                    bpy.ops.object.modifier_apply(modifier="dec")
                print(f"[lod] bush__{b}: {tris(bo)} tris", flush=True)
        if aid in TREE:
            thin_leaves(ob, TREE[aid], 7 + k)
        t0 = tris(ob)
        tgt = TARGET["tree" if aid in TREE else "other"]
        if t0 > tgt:
            mod = ob.modifiers.new("dec", "DECIMATE")
            mod.ratio = tgt / t0
            with bpy.context.temp_override(object=ob, active_object=ob):
                bpy.ops.object.modifier_apply(modifier="dec")
        print(f"[lod] {ob.name}: {t0} -> {tris(ob)} tris", flush=True)

lamp = make_modern_lamp("modern_lamp__0", keep_col)               # modelled, not downloaded
print(f"[lod] modern_lamp__0: {tris(lamp)} tris", flush=True)

bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", use_selection=False, export_apply=True,
                          export_image_format="AUTO", export_yup=True)
print(f"[lod] wrote {OUT} {os.path.getsize(OUT) / 1e6:.1f} MB", flush=True)
