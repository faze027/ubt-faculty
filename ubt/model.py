"""One shared model. Every agent reads and writes it; drawings, 3D and numbers all come from it."""
import json
import numpy as np
from shapely.geometry import Polygon, box, LineString
from shapely import affinity

from . import brief as B

PREFIX = {
    "footing": "FT", "column": "COL", "beam": "BM", "slab": "SL", "truss": "TS", "wall": "WL",
    "glazing": "GZ", "door": "DR", "stair": "ST", "room": "RM", "ceiling": "CL", "furniture": "FN",
    "duct": "DU", "pipe": "PI", "tray": "TR", "diffuser": "DF", "grille": "GR", "sprinkler": "SP",
    "light": "LT", "detector": "SD", "sensor": "OS", "radiator": "RD", "equipment": "EQ",
    "db": "DB", "floorbox": "FB", "hanger": "HG", "sleeve": "SV", "opening": "OP", "lift": "LF",
}
SERVICES = {"duct", "pipe", "tray"}
STRUCT = {"column", "beam"}


class Model:
    def __init__(self):
        self.els = {}
        self.counters = {}
        self.log = []

    def add(self, owner, type, zone, level, bb, system=None, axis=None, **meta):
        p = PREFIX.get(type, type[:2].upper())
        n = self.counters.get(p, 0) + 1
        self.counters[p] = n
        eid = f"{p}-{n:05d}"
        self.els[eid] = dict(id=eid, owner=owner, type=type, zone=zone, level=level,
                             system=system, axis=axis,
                             bb=[round(float(x), 4) for x in bb], meta=meta)
        return eid

    def set_bb(self, eid, bb):
        self.els[eid]["bb"] = [round(float(x), 4) for x in bb]

    def remove(self, eid):
        self.els.pop(eid, None)

    def q(self, **kw):
        out = []
        for e in self.els.values():
            ok = True
            for k, v in kw.items():
                ev = e[k] if k in e else e["meta"].get(k)
                if isinstance(v, (set, list, tuple)):
                    if ev not in v:
                        ok = False
                        break
                elif ev != v:
                    ok = False
                    break
            if ok:
                out.append(e)
        return out

    def count_by_owner(self):
        c = {a: 0 for a in B.AGENTS}
        for e in self.els.values():
            if e["type"] != "room":
                c[e["owner"]] += 1
        return c

    def save(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"project": B.PROJECT, "levels": B.LEVELS, "zones": B.ZONES,
                       "elements": list(self.els.values())}, f)


# ======================= zone geometry (local frames) =======================
def _rect(zone):
    z = B.ZONES[zone]
    return box(0, 0, z["L"], z["Wd"])


def _global_poly(zone, poly):
    return Polygon([B.to_global(zone, x, y) for x, y in poly.exterior.coords])


def _local_poly(zone, gpoly):
    return Polygon([B.to_local(zone, x, y) for x, y in gpoly.exterior.coords])


def c_local(level):
    L, W = B.ZONES["C"]["L"], B.ZONES["C"]["Wd"]
    if level in ("L2", "ROOF"):                  # cantilevered library, slanted front [D] p20
        (a0, b0), (a1, b1) = B.C_L2_FRONT
        return Polygon([(a0, b0), (L, 0), (L, W), (a1, b1)])
    return box(B.C_GROUND_U0, 0, L, W)


def c_poly_global(level):
    return _global_poly("C", c_local(level))


_FLOOR_CACHE = {}


def floor_local(zone, level):
    """Floor plate of a zone at a level, in that zone's local frame."""
    key = (zone, level)
    if key in _FLOOR_CACHE:
        return _FLOOR_CACHE[key]
    if zone == "C":
        p = c_local(level)
    elif zone == "A":
        if level in ("G", "ROOF"):     # hall + east foyer strip, cut where it meets the west wing
            p = _rect("A").difference(_local_poly("A", _global_poly("W", _rect("W"))))
            if p.geom_type == "MultiPolygon":
                p = max(p.geoms, key=lambda g: g.area)
        else:
            p = Polygon()
    else:
        full_c = _global_poly("C", _rect("C"))           # wings are cut by the gallery block
        p = _rect(zone).difference(_local_poly(zone, full_c))
        if p.geom_type == "MultiPolygon":
            p = max(p.geoms, key=lambda g: g.area)
    _FLOOR_CACHE[key] = p
    return p


def floor_global(zone, level):
    p = floor_local(zone, level)
    return _global_poly(zone, p) if not p.is_empty else p


def u_extent(zone, level, v, u_from=0.0):
    """Usable u-range of a line at constant v inside the zone floor."""
    fl = floor_local(zone, level)
    line = LineString([(-1, v), (B.ZONES[zone]["L"] + 1, v)]).intersection(fl)
    if line.is_empty:
        return None
    xs = [c[0] for c in (line.coords if line.geom_type == "LineString"
                         else [c for g in line.geoms for c in g.coords])]
    return max(min(xs), u_from), max(xs)


def clip_room(zone, level, u0, v0, u1, v1):
    p = box(u0, v0, u1, v1).intersection(floor_local(zone, level))
    if p.is_empty or p.area < 0.5:
        return None
    if p.geom_type != "Polygon":
        p = max(p.geoms, key=lambda g: g.area)
    return p


def grid_pts(poly, step, margin=None):
    margin = step / 2 if margin is None else margin
    x0, y0, x1, y1 = poly.bounds
    out = []
    x = x0 + margin
    while x <= x1 - margin + 1e-6:
        y = y0 + margin
        while y <= y1 - margin + 1e-6:
            from shapely.geometry import Point
            if poly.contains(Point(x, y)):
                out.append((x, y))
            y += step
        x += step
    if not out:
        c = poly.representative_point()
        out = [(c.x, c.y)]
    return out


def lvl_z(level):
    l = B.LEVEL[level]
    return l["ffl"], l["ffl"] + l["h"]


# ======================= clash math =======================
def arr(els):
    return np.array([e["bb"] for e in els], dtype=float).reshape(-1, 6)


def overlap_matrix(A, Bm, gap=0.0):
    if len(A) == 0 or len(Bm) == 0:
        return np.zeros((len(A), len(Bm)), bool)
    a, b = A[:, None, :], Bm[None, :, :]
    return ((a[..., 0] < b[..., 3] + gap) & (b[..., 0] < a[..., 3] + gap) &
            (a[..., 1] < b[..., 4] + gap) & (b[..., 1] < a[..., 4] + gap) &
            (a[..., 2] < b[..., 5] + gap) & (b[..., 2] < a[..., 5] + gap))


def overlap(a, b, gap=0.0):
    return (a[0] < b[3] + gap and b[0] < a[3] + gap and a[1] < b[4] + gap and
            b[1] < a[4] + gap and a[2] < b[5] + gap and b[2] < a[5] + gap)


def obstacles_for(model, e, ignore_beams=False):
    """Everything a service must keep clear of: structure + other services in its zone/level."""
    out = []
    for o in model.els.values():
        if o["id"] == e["id"] or o["zone"] != e["zone"]:
            continue
        if o["id"] in (e["meta"].get("parent"),) or o["meta"].get("parent") == e["id"]:
            continue                      # connected fittings, not obstacles
        if ignore_beams and o["type"] == "beam":
            continue
        if o["meta"].get("parent") and o["meta"].get("parent") == e["meta"].get("parent") and o["type"] == e["type"]:
            pass
        if o["type"] in STRUCT or o["type"] in SERVICES or o["type"] in ("equipment", "db", "lift", "stair"):
            out.append(o)
    return out


def relocate(model, e, lat_range, z_range, allow_reshape=True, lat_step=0.025, z_step=0.025, ignore_beams=False):
    """Find the smallest move (sideways and/or down) that frees a linear service.
    Ducts may also be flattened (same area, wider, min 150 mm high). Returns True on success."""
    bb = np.array(e["bb"], float)
    ax = e["axis"]
    li = 1 if ax == "x" else 0              # lateral index (y for x-runs, x for y-runs)
    w0 = bb[3 + li] - bb[li]
    h0 = bb[5] - bb[2]
    cl0 = (bb[li] + bb[3 + li]) / 2
    cz0 = (bb[2] + bb[5]) / 2
    obs = [o for o in obstacles_for(model, e, ignore_beams)]
    if obs:
        O = arr(obs)
        along = 1 - li if ax in ("x", "y") else None
        sel = (O[:, along] < bb[3 + along]) & (O[:, 3 + along] > bb[along])
        O = O[sel]
    else:
        O = np.zeros((0, 6))
    shapes = [(w0, h0)]
    if allow_reshape and e["type"] == "duct":
        area = w0 * h0
        for f in (0.8, 0.65, 0.5):
            h = max(0.15, round(h0 * f, 3))
            w = min(1.2, round(area / h, 3))
            shapes.append((w, h))
    gap = B.CLEAR
    top_extra = B.TRAY_ACCESS if e["type"] == "tray" else 0.0
    best = None
    for si, (w, h) in enumerate(shapes):
        lats = np.arange(lat_range[0] + w / 2, lat_range[1] - w / 2 + 1e-9, lat_step)
        zs = np.arange(z_range[0] + h / 2, z_range[1] - h / 2 - top_extra + 1e-9, z_step)
        if len(lats) == 0 or len(zs) == 0:
            continue
        L, Z = np.meshgrid(lats, zs)
        L, Z = L.ravel(), Z.ravel()
        cand = np.tile(bb, (len(L), 1))
        cand[:, li] = L - w / 2
        cand[:, 3 + li] = L + w / 2
        cand[:, 2] = Z - h / 2
        cand[:, 5] = Z + h / 2 + top_extra
        if len(O):
            free = ~overlap_matrix(cand, O, gap).any(axis=1)
        else:
            free = np.ones(len(L), bool)
        if not free.any():
            continue
        cost = np.abs(L - cl0) + 0.6 * np.abs(Z - cz0) + si * 0.3
        cost[~free] = 1e9
        k = int(np.argmin(cost))
        if best is None or cost[k] < best[0]:
            nb = cand[k].copy()
            nb[5] -= top_extra
            best = (cost[k], nb, (w, h))
    if best is None:
        return False
    nb = best[1]
    if best[2] != (w0, h0):
        e["meta"]["size"] = f"{int(best[2][0]*1000)}x{int(best[2][1]*1000)}"
    model.set_bb(e["id"], nb)
    return True
