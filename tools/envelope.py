"""L8 envelope check on the RENDERED geometry (viewer.html): is every metre of every floor's outer edge
closed by a facade box (panel / glass / frame / concrete / metal) at sill, mid and head height?"""
import json, math, re, sys
sys.path.insert(0, ".")
from shapely.geometry import Polygon
from shapely.ops import unary_union
from ubt import brief as B
from ubt.model import floor_global, lvl_z

SOLID = ("panel", "glass", "frame", "concrete", "metal", "steel", "lining", "coping")


def load():
    h = open("out/viewer.html", encoding="utf-8").read()
    return json.loads(re.search(r"const D = (\{.*?\});\n", h, re.S).group(1))


def rect(a):
    cx, cy, cz, sx, sy, sz, rot = a[:7]
    c, s = math.cos(rot), math.sin(rot)
    pts = []
    for dx, dz in ((-sx / 2, -sz / 2), (sx / 2, -sz / 2), (sx / 2, sz / 2), (-sx / 2, sz / 2)):
        x = cx + dx * c + dz * s          # three: rotation about +Y
        z = cz - dx * s + dz * c
        pts.append((x, -z))               # -> plan (x, y)
    return Polygon(pts)


def check(D=None, tol=0.12):
    D = D or load()
    boxes = [(rect(a), a[1] - a[4] / 2, a[1] + a[4] / 2, 0.30 if p["k"].split("|")[0] in ("glass", "frame") else tol)
             for p in D["pieces"] if p["k"].split("|")[0] in SOLID for a in p["m"]]       # glass sits back in its reveal
    for d in json.load(open("out/model.json"))["elements"]:      # a door in the outer wall is an opening, not a hole
        if d["type"] == "door":
            b = d["bb"]
            boxes.append((Polygon([B.to_global(d["zone"], u, v) for u, v in ((b[0], b[1]), (b[3], b[1]), (b[3], b[4]), (b[0], b[4]))]),
                          b[2], b[5], 0.30))
    out = []
    for lv in ("G", "L1", "L2"):
        z0, z1 = lvl_z(lv)
        plate = unary_union([floor_global(z, lv).buffer(0.08, join_style=2) for z in ("W", "E", "C")]).buffer(-0.08, join_style=2)
        rings = [P.exterior for P in getattr(plate, "geoms", [plate])]
        for zh in (z0 + 0.15, z0 + 1.5, z1 - 0.25):
            cov = unary_union([r.buffer(tb) for r, a, b, tb in boxes if a <= zh <= b])
            for ring in rings:
                gap = ring.difference(cov)
                for g in getattr(gap, "geoms", [gap]):
                    if g.length > 0.05:
                        out.append(dict(level=lv, z=round(zh, 2), len=round(g.length, 2), at=[round(v, 2) for v in g.coords[0]],
                                        to=[round(v, 2) for v in g.coords[-1]]))
    return out


if __name__ == "__main__":
    gaps = check()
    print(len(gaps), "envelope gaps")
    for g in sorted(gaps, key=lambda g: -g["len"])[:40]:
        print(g)
