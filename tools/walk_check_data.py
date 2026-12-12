"""Test data for the in-browser walk check: stair routes (up and down) and one point inside every room.

Writes out/walk_test.json (global plan coords; the viewer maps (x, y, z) -> three.js (x, z, -y)).
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from shapely.geometry import Polygon
from ubt import brief as B

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out")
E = json.load(open(os.path.join(OUT, "model.json")))["elements"]


def g(zone, u, v, z):
    x, y = B.to_global(zone, u, v)
    return [round(x, 3), round(y, 3), round(z, 3)]


stairs = []
for s in (e for e in E if e["type"] == "stair"):
    b, z = s["bb"], s["zone"]
    H = b[5] - b[2]
    n = max(2, round(H / 0.172)); n1 = n // 2; land = 1.4
    mid = (b[1] + b[4]) / 2; v1, v2 = (b[1] + mid) / 2, (mid + b[4]) / 2
    u_start = b[3] - land - n1 * 0.30
    u_top = b[3] - land - (n - n1) * 0.30
    route = [g(z, u_start - 1.0, v1, b[2]), g(z, b[3] - land / 2, v1, None or 0), g(z, b[3] - land / 2, v2, 0),
             g(z, u_top - 1.2, v2, b[5])]
    stairs.append({"id": s["id"], "level": s["level"], "z0": b[2], "z1": b[5], "route": route})

rooms = []
for r in (e for e in E if e["type"] == "room"):
    if r["meta"]["rtype"] == "stair":                # stair rooms: covered flight by flight by the "stairs" routes
        continue
    p = Polygon(r["meta"]["pts"]).buffer(-0.4)
    if p.area < 1.0:                                  # narrow (the amphitheatre link): use the full outline
        p = Polygon(r["meta"]["pts"])
    q = p.representative_point()
    rooms.append({"id": r["id"], "name": r["meta"]["name"], "level": r["level"], "p": g(r["zone"], q.x, q.y, r["bb"][2]),
                  "poly": [list(B.to_global(r["zone"], x, y)) for x, y in max(getattr(p, "geoms", [p]), key=lambda g: g.area).exterior.coords]})   # inset 0.4 m outline, plan coords

lifts = [{"id": e["id"], "level": e["level"], "c": g(e["zone"], (e["bb"][0] + e["bb"][3]) / 2, (e["bb"][1] + e["bb"][4]) / 2, e["bb"][2]),
          "bb": e["bb"], "zone": e["zone"]} for e in E if e["type"] == "lift"]
json.dump({"stairs": stairs, "rooms": rooms, "lifts": lifts}, open(os.path.join(OUT, "walk_test.json"), "w"))
print(len(stairs), "stairs,", len(rooms), "rooms,", len(lifts), "lift stops")
