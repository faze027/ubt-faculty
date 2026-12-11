"""Dense shrubs built from the leaf sprays of a Poly Haven tree (CC0), for Blender scripts.
make_bush(src, seed) copies the tree object, keeps only `n` random leaf clusters, and re-packs them inside an ellipsoid
(radius r, height h) with random yaw / tilt -> a full rounded bush ~1.5 m. Same UVs + leaf material as the tree."""
import math
import bpy
import bmesh
import numpy as np


def leaf_islands(me):
    li = [k for k, m in enumerate(me.materials) if m and "leaves" in m.name.lower()]
    nf, nv = len(me.polygons), len(me.vertices)
    fmat = np.zeros(nf, np.int32); me.polygons.foreach_get("material_index", fmat)
    leaf_f = np.isin(fmat, li)
    ev = np.zeros(len(me.edges) * 2, np.int32); me.edges.foreach_get("vertices", ev); ev = ev.reshape(-1, 2)
    lstart = np.zeros(nf, np.int32); me.polygons.foreach_get("loop_start", lstart)
    ltot = np.zeros(nf, np.int32); me.polygons.foreach_get("loop_total", ltot)
    lv = np.zeros(len(me.loops), np.int32); me.loops.foreach_get("vertex_index", lv)
    fidx = np.repeat(np.arange(nf), ltot)
    is_leaf_v = np.zeros(nv, bool); is_leaf_v[lv[leaf_f[fidx]]] = True
    e = ev[is_leaf_v[ev[:, 0]] & is_leaf_v[ev[:, 1]]]
    lab = np.arange(nv)
    for _ in range(300):
        m = np.minimum(lab[e[:, 0]], lab[e[:, 1]])
        old = lab.copy()
        np.minimum.at(lab, e[:, 0], m); np.minimum.at(lab, e[:, 1], m)
        lab = lab[lab]
        if np.array_equal(old, lab):
            break
    return leaf_f, is_leaf_v, lab


def make_bush(src, seed, name, coll, n=1500, r=0.7, h=1.25, leaf=2.4):
    me = src.data.copy()
    leaf_f, is_leaf_v, lab = leaf_islands(me)
    rng = np.random.default_rng(seed)
    isl = np.unique(lab[is_leaf_v])
    pick = rng.choice(isl, size=min(n, len(isl)), replace=False)
    keep_v = np.isin(lab, pick) & is_leaf_v
    co = np.zeros(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    kv = np.where(keep_v)[0]
    uniq, inv = np.unique(lab[kv], return_inverse=True)
    cnt = np.bincount(inv)
    cen = np.stack([np.bincount(inv, weights=co[kv, a]) / cnt for a in range(3)], 1)
    # target points: denser towards the outside of the ellipsoid (a bush is a shell of leaves)
    k = len(uniq)
    d = rng.normal(size=(k, 3)); d /= np.linalg.norm(d, axis=1, keepdims=True)
    rad = rng.uniform(0.15, 1.0, k) ** 0.35
    tgt = d * rad[:, None] * np.array([r, r, h / 2]) + np.array([0, 0, h / 2])
    tgt[:, 2] = np.maximum(tgt[:, 2], 0.08 + 0.1 * rng.random(k))       # flatten the base onto the ground
    yaw = rng.uniform(0, 2 * math.pi, k); tilt = rng.uniform(-0.6, 0.6, k)
    cy, sy, ct, st = np.cos(yaw), np.sin(yaw), np.cos(tilt), np.sin(tilt)
    p = co[kv] - cen[inv]
    # tilt about x, then yaw about z
    y1 = p[:, 1] * ct[inv] - p[:, 2] * st[inv]; z1 = p[:, 1] * st[inv] + p[:, 2] * ct[inv]
    x2 = p[:, 0] * cy[inv] - y1 * sy[inv]; y2 = p[:, 0] * sy[inv] + y1 * cy[inv]
    co[kv] = np.stack([x2, y2, z1], 1) * leaf + tgt[inv]        # leaves enlarged: broadleaf hedge shrub
    me.vertices.foreach_set("co", co.ravel())
    bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table()
    drop = [f for f in bm.faces if not (leaf_f[f.index] and keep_v[f.verts[0].index])]
    bmesh.ops.delete(bm, geom=drop, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(me); bm.free()
    me.name = name
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    ob["size"] = (2 * r, 2 * r, h)
    return ob
