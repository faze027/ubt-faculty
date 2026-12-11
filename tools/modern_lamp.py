"""Modern LED street light, modelled here (no download, nothing to license).

Poly Haven only has Victorian lamps (street_lamp_01 and street_lamp_02), so this builds a typical contemporary
campus fitting instead:
- 5.2 m tapered steel column in anthracite (RAL 7016)
- root sleeve, flange plate and a service door
- slim side arm with a 5 degree up-tilt
- flat LED luminaire head, 620 x 280 x 70 mm, with a glowing lens underneath

The arm reaches toward local -Y (Blender plan). blender_render.py and the viewer both yaw the lamp along the path
direction, so the head always overhangs the path.

Used by tools/make_site_lod.py (viewer LOD -> modern_lamp__0) and tools/blender_render.py (renders).
"""
import math
import bpy
import bmesh
from mathutils import Matrix, Vector

H = 5.2            # column height (m)
ARM = 0.85         # arm reach before the head (m)
TILT = math.radians(5)


def _mat(name, base, metal, rough, emit=None, strength=0.0):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value = (*base, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if emit:
        p.inputs["Emission Color"].default_value = (*emit, 1)
        p.inputs["Emission Strength"].default_value = strength
    return m


def _cyl(bm, r0, r1, z0, z1, seg=24, mi=0):
    """Tapered cylinder from z0 to z1. Returns the new faces."""
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r0, radius2=r1, depth=z1 - z0,
                                matrix=Matrix.Translation((0, 0, (z0 + z1) / 2)))
    fs = {f for v in res["verts"] for f in v.link_faces}
    for f in fs:
        f.material_index = mi
        f.smooth = True
    return fs


def _box(bm, sx, sy, sz, mat4, mi=0, bevel=0.0):
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=mat4 @ Matrix.Diagonal((sx, sy, sz, 1)))
    vs = res["verts"]
    if bevel:
        es = list({e for v in vs for e in v.link_edges})
        bmesh.ops.bevel(bm, geom=es + vs, offset=bevel, segments=3, affect="EDGES", profile=0.5)
        vs = [v for v in bm.verts if v.is_valid]          # bevel rebuilds verts; mark faces by position below
    for f in {f for v in res["verts"] if v.is_valid for f in v.link_faces}:
        f.material_index = mi
    return res


def make_modern_lamp(name, coll):
    steel = _mat("lamp_steel", (0.085, 0.09, 0.095), 0.75, 0.36)          # anthracite powder coat over steel
    led = _mat("lamp_led", (0.95, 0.93, 0.88), 0.0, 0.25, emit=(1.0, 0.92, 0.80), strength=3.0)
    bm = bmesh.new()
    _cyl(bm, 0.17, 0.17, 0.0, 0.025, 32)                                    # flange plate
    _cyl(bm, 0.095, 0.092, 0.025, 0.55, 24)                                 # root sleeve
    _cyl(bm, 0.075, 0.05, 0.55, H, 24)                                      # tapered column
    _cyl(bm, 0.056, 0.05, H, H + 0.03, 24)                                  # cap
    _box(bm, 0.07, 0.02, 0.32, Matrix.Translation((0, 0.074, 1.0)))         # service door (flush plate)
    # arm: leaves the column 0.12 m below the top, rises 5 deg toward -Y
    a0 = Vector((0, 0, H - 0.12))
    d = Vector((0, -math.cos(TILT), math.sin(TILT)))
    rot = Matrix.Rotation(-TILT, 4, "X")
    mid = a0 + d * (ARM / 2)
    _box(bm, 0.05, ARM, 0.045, Matrix.Translation(mid) @ rot)
    # head: flat rounded slab; its centre sits 0.31 m past the arm end
    hc = a0 + d * (ARM + 0.31)
    _box(bm, 0.28, 0.62, 0.07, Matrix.Translation(hc) @ rot, bevel=0.025)
    # LED lens: thin glowing panel set into the underside
    lc = hc + (rot @ Vector((0, 0, -0.036)))
    n_before = len(bm.faces)
    _box(bm, 0.2, 0.48, 0.006, Matrix.Translation(lc) @ rot, mi=1)
    bm.faces.ensure_lookup_table()
    for f in bm.faces[n_before:]:
        f.material_index = 1
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(steel)
    me.materials.append(led)
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    ob["size"] = (0.34, ARM + 0.62, H + 0.1)
    return ob
