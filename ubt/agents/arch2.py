"""ARCH 2 - ceilings, furniture, finishes. Ceiling heights from section p22 ("300" clear,
void 50+10 cm) [D]; furniture layouts follow the thesis plans p17-20 [D]; finishes p22/p25 [T]."""
import math
from shapely.geometry import Point, box
from shapely.ops import unary_union
from .. import brief as B
from ..model import lvl_z, grid_pts
from .common import rooms, room_poly
from .. import finishes as F
FURN = F.FURNITURE
B_SEATS = {k: v["seats"] for k, v in FURN.items()}

OWNER = "ARCH2"
NO_CEILING = {"stair", "plant", "store", "amph"}
FINISH = {"lecture": "epoxy", "lab": "epoxy", "studio": "epoxy", "computer": "epoxy", "office": "epoxy",
          "corridor": "epoxy", "lobby": "epoxy", "buffet": "epoxy", "library": "epoxy",
          "wc": "ceramic tile", "kitchen": "ceramic tile", "stair": "epoxy", "plant": "sealed concrete",
          "store": "sealed concrete", "amph": "carpet"}   # [T] "Dysheme Epox" on every section


def draft(m):
    for rm in rooms(m):
        t = rm["meta"]["rtype"]
        rm["meta"]["finish"] = FINISH.get(t, "epoxy")
        if rm["zone"] == "A":                       # auditorium + foyer: suspended acoustic ceiling under the 17 m beams
            zc = B.AMPH_ROOF - 1.7                    # clear of the sprinkler + duct mains under the beams
            poly = room_poly(rm)
            x0, y0, x1, y1 = poly.bounds
            m.add(OWNER, "ceiling", "A", rm["level"], [x0, y0, zc, x1, y1, zc + 0.03], room=rm["id"], h=round(zc - rm["bb"][2], 2),
                  pts=[list(p) for p in poly.exterior.coords],
                  kind="acoustic timber-slat ceiling" if t == "amph" else "mineral fibre tile")
            continue
        if t in NO_CEILING:
            continue
        if t == "stair" and rm["zone"] == "C" and B.stair_well(rm["level"]):
            continue                                            # stair core: open to the soffit, no tiles hanging over the flights
        lv = rm["level"]
        z0, _ = lvl_z(lv)
        h = B.CEIL_CORR[lv] if t == "corridor" else B.CEIL[lv]
        if t == "wc":
            h = min(h, 2.5)
        poly = room_poly(rm)
        if rm["zone"] == "C" and t == "lobby" and lv == "G":
            gu0, gu1, gv0, gv1 = B.void("L1")
            poly = poly.difference(box(gu0, gv0, gu1, gv1))     # gallery open to the roof
            if poly.geom_type != "Polygon":
                poly = max(poly.geoms, key=lambda g: g.area)
        cuts = []
        if rm["zone"] == "C":
            cuts = [box(*w) for w in B.stair_well(lv) + B.stair_zone(lv)]   # the flight above rises through here; no tiles beside the flights
            for c in cuts:
                poly = poly.difference(c)
            if poly.geom_type != "Polygon":
                poly = max(poly.geoms, key=lambda g: g.area)
        x0, y0, x1, y1 = poly.bounds
        m.add(OWNER, "ceiling", rm["zone"], lv, [x0, y0, z0 + h, x1, y1, z0 + h + 0.03],
              room=rm["id"], h=h, pts=[list(p) for p in poly.exterior.coords], kind="mineral fibre tile")

    _furniture(m)


def _put(m, rm, u, v, du, dv, kind, h=0.75, **meta):
    z0 = lvl_z(rm["level"])[0] if rm["level"] in B.LEVEL else B.AMPH_FLOOR[0]
    zb = meta.pop("z", 0.0)
    return m.els[m.add(OWNER, "furniture", rm["zone"], rm["level"], [u - du / 2, v - dv / 2, z0 + zb, u + du / 2, v + dv / 2, z0 + zb + h],
                 kind=kind, room=rm["id"], **meta)]


# ---- row layouts (teaching rooms face a board on an interior wall) ----
ROW = {  # kind, unit across, desk depth, chair zone behind, min row pitch, gap between units, front zone
    "lecture":  ("lecture desk", 1.40, 0.50, 0.45, 0.95, 0.00, 2.30),
    "computer": ("pc desk", 1.60, 0.75, 0.55, 1.40, 0.00, 2.30),
    "studio":   ("drawing table", 1.40, 0.90, 0.55, 1.40, 0.25, 1.20),
}
FACE = {"x0": 180.0, "x1": 0.0, "y0": 270.0, "y1": 90.0}       # facing direction (deg, zone frame) toward that wall


def _edges(rm):
    """Interior edges of a rectangular room (not on the floor-plate perimeter)."""
    x0, y0, x1, y1 = room_poly(rm).bounds
    L, W = B.ZONES[rm["zone"]]["L"], B.ZONES[rm["zone"]]["Wd"]
    ext = {"x0": x0 < 0.5, "x1": x1 > L - 0.6, "y0": y0 < 0.5, "y1": y1 > W - 0.4}
    return (x0, y0, x1, y1), [k for k in ("x0", "x1", "y0", "y1") if not ext[k]]


def _door_spans(m, rm, edge, box_):
    """Door openings on one wall of the room, as (a0, a1) along the wall."""
    x0, y0, x1, y1 = box_
    out = []
    for d in m.q(type="door", zone=rm["zone"], level=rm["level"]):
        b = d["bb"]
        if edge in ("x0", "x1"):
            w = x0 if edge == "x0" else x1
            if b[0] - 0.3 <= w <= b[3] + 0.3 and b[4] > y0 and b[1] < y1:
                out.append((b[1], b[4]))
        else:
            w = y0 if edge == "y0" else y1
            if b[1] - 0.3 <= w <= b[4] + 0.3 and b[3] > x0 and b[0] < x1:
                out.append((b[0], b[3]))
    return out


def _free(a0, a1, spans, pad=0.25):
    segs = [(a0, a1)]
    for s0, s1 in spans:
        nxt = []
        for g0, g1 in segs:
            if s1 + pad <= g0 or s0 - pad >= g1:
                nxt.append((g0, g1))
                continue
            if s0 - pad > g0:
                nxt.append((g0, s0 - pad))
            if s1 + pad < g1:
                nxt.append((s1 + pad, g1))
        segs = nxt
    return segs


def _swings(m, rm):
    return [box(*d["meta"]["swing"][:2], *d["meta"]["swing"][3:5]).buffer(0.15)
            for d in m.q(type="door", zone=rm["zone"], level=rm["level"])]


def _wall_item(m, rm, edge, box_, a, kind, along, z, h, t=0.03, **meta):
    """A wall-mounted item centred at `a` along `edge`, `along` long, t thick."""
    x0, y0, x1, y1 = box_
    if edge in ("x0", "x1"):
        u = x0 + t / 2 if edge == "x0" else x1 - t / 2
        return _put(m, rm, u, a, t, along, kind, h, z=z, rot=FACE[edge] + 180.0)
    v = y0 + t / 2 if edge == "y0" else y1 - t / 2
    return _put(m, rm, a, v, along, t, kind, h, z=z, rot=FACE[edge] + 180.0)


def _frame(edge, box_):
    """(depth axis origin, depth sign, across range, depth range) for a front edge."""
    x0, y0, x1, y1 = box_
    if edge == "x0":
        return (lambda d, a: (x0 + d, a)), (y0, y1), x1 - x0
    if edge == "x1":
        return (lambda d, a: (x1 - d, a)), (y0, y1), x1 - x0
    if edge == "y0":
        return (lambda d, a: (a, y0 + d)), (x0, x1), y1 - y0
    return (lambda d, a: (a, y1 - d)), (x0, x1), y1 - y0


def _row_room(m, rm, target):
    t = rm["meta"]["rtype"]
    kind, uw, dd, cz, pmin, gap, fz = ROW[t]
    box_, inner = _edges(rm)
    w_, h_ = box_[2] - box_[0], box_[3] - box_[1]
    if not inner:
        return 0
    short = [e for e in inner if (e in ("x0", "x1") and h_ <= w_ + 0.01) or (e in ("y0", "y1") and w_ <= h_ + 0.01)]
    front = (short or inner)[0]
    if not short and t == "studio":        # full-width end halls: work along the long axis, board on the south gable
        front = "y0" if h_ > w_ else "x0"
    to_uv, (a0, a1), depth = _frame(front, box_)
    rot = FACE[front]
    swings = _swings(m, rm)
    # board (+ screen) on the front wall, clear of doors
    side = 0
    segs = sorted(_free(a0 + 0.3, a1 - 0.3, _door_spans(m, rm, front, box_)), key=lambda s: s[0] - s[1])
    if segs and segs[0][1] - segs[0][0] >= 3.2:
        g0, g1 = segs[0]
        if g1 - g0 >= 6.0:
            c = (g0 + g1) / 2
            _wall_item(m, rm, front, box_, c - 1.6, "whiteboard", 3.0, 0.90, 1.20)
            _wall_item(m, rm, front, box_, c + 1.5, "screen", 2.4, 1.05, 1.60)
            lc = c - 1.6
        else:
            lc = (g0 + g1) / 2
            _wall_item(m, rm, front, box_, lc, "whiteboard", 3.0, 0.90, 1.20)
        side = 1 if lc - a0 > a1 - lc else -1
        if t == "studio":
            side = 0
    if segs and segs[0][1] - segs[0][0] >= 3.2 and side:
        dc = min(max(lc - side * 2.4, a0 + 1.0), a1 - 1.0)
        pu, pv = to_uv(1.1, dc)
        e = _put(m, rm, pu, pv, 1.4 if front in ("y0", "y1") else 0.7, 0.7 if front in ("y0", "y1") else 1.4,
                 "lecturer desk", 0.74, rot=rot + 180.0, seats=1)
        if not any(sw.intersects(box(e["bb"][0], e["bb"][1], e["bb"][3], e["bb"][4])) for sw in swings) and t != "studio":
            lcn = dc - side * 1.15
            if a0 + 0.6 <= lcn <= a1 - 0.6:
                pu, pv = to_uv(0.9, lcn)
                _put(m, rm, pu, pv, 0.6, 0.5, "lectern", 1.15, rot=rot + 180.0)
        elif any(sw.intersects(box(e["bb"][0], e["bb"][1], e["bb"][3], e["bb"][4])) for sw in swings):
            m.remove(e["id"])
    # side wall finish: feature wall (lecture / computer) or pin-up wall (studio), on an interior side wall
    sides = [e for e in inner if e != front and FACE[e] % 180 != FACE[front] % 180]
    if sides:
        se = sides[0]
        sto_uv, (s0, s1), _ = _frame(se, box_)
        for g0, g1 in _free(s0 + 0.2, s1 - 0.2, _door_spans(m, rm, se, box_), pad=0.15):
            if g1 - g0 < 1.0:
                continue
            if t == "studio":
                _wall_item(m, rm, se, box_, (g0 + g1) / 2, "pinboard", g1 - g0, 0.90, 1.20, t=0.02)
            else:
                _wall_item(m, rm, se, box_, (g0 + g1) / 2, "feature wall", g1 - g0, 0.0, 2.80, t=0.012)
    # desk rows: across blocks with a centre aisle, side aisles 0.75 (window side 0.6)
    span = a1 - a0 - 1.35
    blocks = [(a0 + 0.6, a1 - 0.75)] if span < 7.5 else [(a0 + 0.6, (a0 + a1) / 2 - 0.6), ((a0 + a1) / 2 + 0.6, a1 - 0.75)]
    per_row = []
    for b0, b1 in blocks:
        n = int((b1 - b0 + gap) // (uw + gap))
        if n:
            off = b0 + ((b1 - b0) - (n * uw + (n - 1) * gap)) / 2
            per_row += [off + uw / 2 + k * (uw + gap) for k in range(n)]
    seats_row = len(per_row) * B_SEATS[kind]
    avail = depth - fz - 0.9 - (dd + cz)
    if not seats_row or avail < 0:
        return 0
    max_rows = int(avail // pmin) + 1
    rows = max_rows if target is None else max(1, min(max_rows, math.ceil(target / seats_row)))
    pitch = pmin if rows == 1 else min(max(pmin, avail / (rows - 1)), pmin * 1.35)
    seats = 0
    for r in range(rows):
        d = fz + dd / 2 + r * pitch
        for a in per_row:
            if target is not None and seats >= target:
                break
            cu, cv = to_uv(d + cz / 2, a)
            du, dv = ((dd + cz), uw) if front in ("x0", "x1") else (uw, (dd + cz))
            fp = box(cu - du / 2, cv - dv / 2, cu + du / 2, cv + dv / 2)
            if any(sw.intersects(fp) for sw in swings) or not room_poly(rm).buffer(-0.05).contains(fp):
                continue
            _put(m, rm, cu, cv, du, dv, kind, FURN[kind]["h"], rot=rot, seats=B_SEATS[kind])
            seats += B_SEATS[kind]
    return seats


def _grid_room(m, rm, kind, pitch, target=None, margin=0.3, rot=0.0):
    f = FURN[kind]
    du, dv = (f["w"] + 1.0, f["d"] + 1.0) if f["seats"] >= 4 else (f["w"], f["d"] + 0.6)
    if rot % 180 == 90:
        du, dv = dv, du
    room = room_poly(rm)
    poly = room.buffer(-(margin + max(du, dv) / 2))
    if poly.is_empty:
        return 0
    if poly.geom_type != "Polygon":
        poly = max(poly.geoms, key=lambda g: g.area)
    swings = _swings(m, rm)
    x0, y0, x1, y1 = poly.bounds
    nx, ny = int((x1 - x0) // pitch) + 1, int((y1 - y0) // pitch) + 1
    ox, oy = x0 + ((x1 - x0) - (nx - 1) * pitch) / 2, y0 + ((y1 - y0) - (ny - 1) * pitch) / 2
    seats = 0
    for i in range(nx):
        for j in range(ny):
            if target is not None and seats >= target:
                return seats
            u, v = ox + i * pitch, oy + j * pitch
            fp = box(u - du / 2, v - dv / 2, u + du / 2, v + dv / 2)
            if any(sw.intersects(fp) for sw in swings) or not room.buffer(-margin + 0.01).contains(fp):
                continue
            _put(m, rm, u, v, du, dv, kind, f["h"], rot=rot, seats=f["seats"])
            seats += f["seats"]
    return seats


def _targets(m):
    """Split each documented capacity range (thesis) over its rooms by area."""
    out = {}
    for _, (zones, lv, types, (lo, hi), _src) in F.CAPACITY.items():
        rs = [r for r in rooms(m) if r["zone"] in zones and r["level"] == lv and r["meta"]["rtype"] in types
              and r["meta"]["rtype"] != "corridor"]
        tot = sum(r["meta"]["area"] for r in rs)
        mid = lo + (hi - lo) * 0.9          # aim high: door swings + fixed rooms trim a few seats
        for r in rs:
            out[r["id"]] = int(round(mid * r["meta"]["area"] / tot / 2.0)) * 2
    return out


def _furniture(m):
    tg = _targets(m)
    for rm in rooms(m):
        t = rm["meta"]["rtype"]
        if t in ROW:
            _row_room(m, rm, tg.get(rm["id"]))
        elif t == "lab":
            _grid_room(m, rm, "lab bench", 3.4, margin=0.6, rot=90.0)
        elif t == "buffet":
            _grid_room(m, rm, "buffet table", 1.76, target=tg.get(rm["id"]), margin=0.3)
        elif t == "office":
            box_, inner = _edges(rm)
            _grid_room(m, rm, "office desk", 2.4, margin=0.6, rot=FACE["y0"] if box_[1] < 0.5 else FACE["y1"])
        elif t == "library":
            _library(m, rm)
        elif t == "kitchen":
            x0, y0, x1, y1 = room_poly(rm).buffer(-0.6).bounds
            _put(m, rm, (x0 + x1) / 2, y1 + 0.25, x1 - x0, 0.7, "kitchen counter", 0.9)
        elif t == "amph":
            x0, y0, x1, y1 = room_poly(rm).buffer(-0.6).bounds
            rows = int((x1 - x0 - 4.0) // 0.9)
            for i in range(rows):
                u = x0 + 4.0 + i * 0.9
                zf = B.AMPH_FLOOR[0] + (B.AMPH_FLOOR[1] - B.AMPH_FLOOR[0]) * (i / max(rows - 1, 1))
                for v0, v1 in ((y0 + 0.2, (y0 + y1) / 2 - 0.6), ((y0 + y1) / 2 + 0.6, y1 - 0.2)):
                    n = int((v1 - v0) // 0.55)
                    m.add(OWNER, "furniture", "A", "G", [u - 0.3, v0, zf, u + 0.3, v1, zf + 0.45],
                          kind="auditorium seat row", room=rm["id"], rot=180.0, seats=n)


def _library(m, rm):
    """Shelving ranges toward the gallery, reading tables along the glass front (thesis p25: glazed library)."""
    poly = room_poly(rm)
    x0, y0, x1, y1 = poly.bounds
    for u in (x1 - 2.2, x1 - 3.9):                     # double-sided ranges, run along v, aisle in the middle
        for v0, v1 in ((y0 + 1.2, (y0 + y1) / 2 - 0.8), ((y0 + y1) / 2 + 0.8, y1 - 1.2)):
            n = int((v1 - v0) // 0.9)
            for k in range(n):
                v = v0 + 0.45 + k * 0.9
                _put(m, rm, u, v, 0.7, 0.9, "bookcase", 2.0, rot=0.0)
    sub = poly.intersection(box(x0, y0, x1 - 5.0, y1)).buffer(-1.0)
    if sub.is_empty:
        return
    if sub.geom_type != "Polygon":
        sub = max(sub.geoms, key=lambda g: g.area)
    for (u, v) in grid_pts(sub, 2.6, margin=0.0):
        _put(m, rm, u, v, 1.6 + 0.0, 0.8 + 1.1, "reading table", 0.74, rot=90.0, seats=4)


def fix(m, issues):
    done = 0
    for it in issues:
        if it["rule"] == "R23":
            f = m.els.get(it["a"])
            if f and f["owner"] == OWNER:
                m.remove(f["id"])         # clear the door swing
                done += 1
        elif it["rule"] in ("R10", "R01") and it.get("escalated"):
            # a service cannot fit above this ceiling: lower it, never below the minimum
            svc = m.els.get(it["svc"])
            if not svc:
                continue
            for c in m.q(type="ceiling", zone=svc["zone"], level=svc["level"]):
                cb = c["bb"]
                if not (cb[0] < svc["bb"][3] and svc["bb"][0] < cb[3] and cb[1] < svc["bb"][4] and svc["bb"][1] < cb[4]):
                    continue
                rm = m.els[c["meta"]["room"]]
                mn = B.CEIL_MIN["corridor"] if rm["meta"]["rtype"] == "corridor" else B.CEIL_MIN["room"]
                z0 = lvl_z(c["level"])[0]
                nh = max(mn, round(c["meta"]["h"] - 0.1, 2))
                if nh < c["meta"]["h"]:
                    c["meta"]["h"] = nh
                    m.set_bb(c["id"], [cb[0], cb[1], z0 + nh, cb[3], cb[4], z0 + nh + 0.03])
                    c["meta"]["lowered"] = True
                    done += 1
                else:
                    c["meta"]["at_min"] = True
            svc["meta"].pop("blocked", None)
    return done
