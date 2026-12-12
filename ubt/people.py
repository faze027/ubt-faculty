"""People in the viewer: who sits where, who stands talking, who walks - placed from the model so nobody blocks a route.

Figures: tools/make_people.py (CC0 Quaternius base characters, dressed). The viewer recolours clothes / hair / skin per person.
Rules
  seated   on real chairs (the '@chair' instances furnish3d places at desks / buffet / reading tables), in clusters
  talking  standing groups of 2-3 in halls, galleries and foyers: within 0.8-2.0 m of a wall (beside the flow, not in it),
           >= 2.5 m from every door, clear of furniture, columns, stairs and stairwells
  walking  back and forth along one side of corridors and halls, on a line clear of furniture and columns
Nobody is solid in walk mode (people are not in the collision sets), so even a walker can never block the visitor.
Output (viewer coords: x, y up, z = -plan y):
  {t:'sit'|'talk'|'walk', g:'m'|'f', l: level, a: animation, p:[x,y,z], r: rotation about y, v: variant, w:[[x,z],[x,z]] (walk)}"""
import math
import random
from shapely.geometry import Polygon, Point, LineString, box
from shapely.ops import unary_union
from . import brief as B

SIT_ROOMS = {"lecture": (2, 3), "computer": (1, 2), "buffet": (2, 3), "library": (1, 3)}   # rtype: (rooms, people per room)
TALK_ROOMS = {"lobby", "buffet", "library"}
TALK_NAMES = ("Gallery", "Basement hall", "Buffet - circulation", "Entrance hall")
WALK_TYPES = {"corridor", "lobby"}


def _poly(e):
    return Polygon(e["meta"]["pts"])


def _bbpoly(b, grow=0.0):
    return box(b[0] - grow, b[1] - grow, b[3] + grow, b[4] + grow)


def _v(zone, u, v, z):
    x, y = B.to_global(zone, u, v)
    return [round(x, 3), round(z, 3), round(-y, 3)]


def _rot(zone, du, dv):
    """Viewer rotation about +y for a figure that faces +z in its own frame, looking along local (du, dv)."""
    gx, gy = B.to_global(zone, du, dv)
    ox, oy = B.to_global(zone, 0, 0)
    dx, dy = gx - ox, gy - oy                       # plan direction; viewer: x = dx, z = -dy
    return round(math.atan2(dx, -dy), 4)


def place(E, FP, seed=11):
    rnd = random.Random(seed)
    els = {e["id"]: e for e in E}
    rooms = [e for e in E if e["type"] == "room"]
    out = []

    def person(**kw):
        kw.setdefault("g", rnd.choice("mf"))
        kw.setdefault("v", rnd.randrange(1000))
        out.append(kw)

    # ------------------------------------------------ seated: real chairs, clustered (neighbours talk to each other)
    hard = {}                                            # walls, columns, risers: a chair touching one is not used
    for e in E:
        if e["type"] in ("wall", "column", "riser", "lift", "stair"):
            hard.setdefault((e["zone"], e["level"]), []).append(_bbpoly(e["bb"], 0.3))
    hard = {k: unary_union(v) for k, v in hard.items()}
    chairs = {}
    for (k, lv, o), rows in FP.out.items():
        if not k.startswith("@chair") or k.startswith("@chair_side"):
            continue
        for row, tip in zip(rows, FP.tip[(k, lv, o)]):
            fid = tip.split(" ")[0]
            f = els.get(fid)
            if f and f["meta"].get("room"):
                u, v = B.to_local(f["zone"], row[0], -row[2])
                if hard.get((f["zone"], f["level"])) is not None and hard[(f["zone"], f["level"])].contains(Point(u, v)):
                    continue
                chairs.setdefault(f["meta"]["room"], []).append((row, f))
    for rtype, (nrooms, per) in SIT_ROOMS.items():
        cand = [r for r in rooms if r["meta"]["rtype"] == rtype and r["id"] in chairs]
        rnd.shuffle(cand)
        for r in cand[:nrooms]:
            cs = chairs[r["id"]]
            seed_c = rnd.choice(cs)[0]
            cs = sorted(cs, key=lambda c: math.dist((c[0][0], c[0][2]), (seed_c[0], seed_c[2])))   # a cluster round one seat
            for row, f in cs[:per]:
                talk = rtype in ("buffet", "library") or rnd.random() < 0.45
                person(t="sit", l=r["level"], a="Sitting_Talking_Loop" if talk else "Sitting_Idle_Loop",
                       p=[row[0], row[1], row[2]], r=row[6])

    # ------------------------------------------------ obstacles per (zone, level), zone-local
    obst = {}
    for e in E:
        if e["type"] in ("furniture", "column", "stair", "lift", "riser") or (e["type"] == "wall" and e["meta"].get("kind") != "exterior"):
            grow = {"stair": 1.5, "lift": 1.2}.get(e["type"], 0.45)
            obst.setdefault((e["zone"], e["level"]), []).append(_bbpoly(e["bb"], grow))
    doors = {}
    for d in E:
        if d["type"] == "door":
            b = d["bb"]
            doors.setdefault((d["zone"], d["level"]), []).append(Point((b[0] + b[3]) / 2, (b[1] + b[4]) / 2))
    wells = {lv: unary_union([box(*w).buffer(1.2) for w in B.stair_well(below)])
             for lv, below in (("G", "B"), ("L1", "G"), ("L2", "L1")) if B.stair_well(below)}
    for lv in ("B", "G", "L1", "L2"):                   # the stairwell opening AT a level (gallery void handled by the room shape)
        if B.stair_well(lv):
            wells[lv] = unary_union([wells.get(lv, Polygon()), unary_union([box(*w).buffer(1.2) for w in B.stair_well(lv)])])

    def free_area(r, inner, outer, extra=0.0):
        P = _poly(r)
        if r["zone"] == "C" and r["level"] in wells:
            P = P.difference(wells[r["level"]])
        A = P.buffer(-inner).difference(P.buffer(-outer)) if outer else P.buffer(-inner)
        bad = unary_union(obst.get((r["zone"], r["level"]), []) + [p.buffer(2.5) for p in doors.get((r["zone"], r["level"]), [])])
        if extra:
            bad = bad.buffer(extra)
        return A.difference(bad), P

    # ------------------------------------------------ talking groups beside the flow
    groups = []
    talk_rooms = sorted(rooms, key=lambda r: r["id"])
    rnd.shuffle(talk_rooms)                             # spread the groups over all floors
    for r in talk_rooms:
        if not (r["meta"]["rtype"] in TALK_ROOMS or r["meta"]["name"].startswith(TALK_NAMES)) or r["meta"]["area"] < 45:
            continue
        A, P = free_area(r, 1.3, 2.4, extra=0.75)       # centre 1.3-2.4 m in from a wall (members 0.8-2.0 m off it), 0.75 m more round furniture
        if A.is_empty:
            continue
        if len(groups) >= 7:
            break
        n = 1 if r["meta"]["area"] < 150 else 2
        pts = []
        x0, y0, x1, y1 = A.bounds
        for _ in range(400):
            q = Point(rnd.uniform(x0, x1), rnd.uniform(y0, y1))
            if A.contains(q) and all(q.distance(p) > 5.0 for p in pts):
                pts.append(q)
                if len(pts) == n:
                    break
        for q in pts:
            k = rnd.choice((2, 2, 3))
            a0 = rnd.uniform(0, math.tau)
            for i in range(k):
                ang = a0 + i * math.tau / k
                u, v = q.x + 0.55 * math.cos(ang), q.y + 0.55 * math.sin(ang)
                person(t="talk", l=r["level"], a="Idle_Talking_Loop" if i != k - 1 or rnd.random() < .5 else "Idle_Loop",
                       p=_v(r["zone"], u, v, r["bb"][2]), r=_rot(r["zone"], q.x - u, q.y - v))
            groups.append((r["level"], r["meta"]["name"], k))

    # ------------------------------------------------ walkers: one side of corridors / halls, back and forth
    for r in rooms:
        if r["meta"]["rtype"] not in WALK_TYPES or r["meta"]["area"] < 25 or r["level"] not in ("B", "G", "L1", "L2"):
            continue
        A, P = free_area(r, 0.6, None)
        if A.is_empty:
            continue
        rect = P.minimum_rotated_rectangle
        c = list(rect.exterior.coords)[:4]
        e0, e1 = (c[0], c[1]), (c[1], c[2])
        long_e, short_e = (e0, e1) if math.dist(*e0) >= math.dist(*e1) else (e1, e0)
        ax = ((long_e[1][0] - long_e[0][0]) / math.dist(*long_e), (long_e[1][1] - long_e[0][1]) / math.dist(*long_e))
        nx = (-ax[1], ax[0])
        cx, cy = rect.centroid.x, rect.centroid.y
        W = math.dist(*short_e)
        best = None
        for off in (0.28 * W, -0.28 * W, 0.15 * W, -0.15 * W):
            L = math.dist(*long_e)
            line = LineString([(cx + nx[0] * off - ax[0] * L, cy + nx[1] * off - ax[1] * L),
                               (cx + nx[0] * off + ax[0] * L, cy + nx[1] * off + ax[1] * L)]).intersection(A)
            segs = [g for g in getattr(line, "geoms", [line]) if g.geom_type == "LineString"]
            if segs:
                s = max(segs, key=lambda g: g.length)
                if s.length > 6 and (best is None or s.length > best.length):
                    best = s
        if best is None:
            continue
        (u0, v0), (u1, v1) = best.coords[0], best.coords[-1]
        a, b = _v(r["zone"], u0, v0, r["bb"][2]), _v(r["zone"], u1, v1, r["bb"][2])
        person(t="walk", l=r["level"], a=rnd.choice(("Walk_Loop", "Walk_Loop", "Walk_Formal_Loop")), p=a, r=0,
               w=[[a[0], a[2]], [b[0], b[2]]], s=round(rnd.uniform(0, 1), 3))
    return out, groups
