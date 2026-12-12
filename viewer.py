"""Build the 3D viewer (three.js, single HTML file) straight from out/model.json.
Realistic mode: thesis materials (p25) - wood-texture composite panel (photo from the thesis), glass with
anthracite frames, metal sheet on the amphitheatre, concrete below ground, epoxy floors.
Coordination mode: every element in its agent / system colour (the Notion reference)."""
import json, math, random, sys
from collections import defaultdict
from shapely.geometry import Polygon, LineString
from shapely.geometry import Polygon, Point, box
from shapely.ops import unary_union
from ubt import brief as B
from ubt.model import floor_global, lvl_z
from ubt.furnish3d import Parts
from ubt.people import place as place_people
from ubt import finishes as FIN

OUT = "out"
ROOM_FILL = {"lecture": "#dbe4f3", "lab": "#d9eee2", "studio": "#e6ddf2", "computer": "#d6ebf2", "office": "#f1e7cf",
             "buffet": "#f6dcc4", "kitchen": "#efd3bd", "library": "#e8e3c9", "lobby": "#e9e9e4", "corridor": "#f4f4f1",
             "wc": "#d3e9ef", "stair": "#d4d4d4", "plant": "#d8d8d8", "store": "#dcdcdc", "amph": "#ecdcc6"}
FLOOR_REAL = {"wc": "#dcdedd", "kitchen": "#dcdedd", "plant": "#b9b7b0", "store": "#b9b7b0", "amph": "#4b4f55"}   # finishes.py
SKIP = {"room", "stair", "parapet", "roof", "site", "window"}
POLY = {"slab", "ceiling"}


def r(x, n=3):
    return round(float(x), n)


def colour(e):
    """Coordination colour (agent / system) - the Notion look."""
    t = e["type"]
    if t in ("duct", "pipe", "tray", "diffuser", "grille", "sprinkler", "radiator", "floorbox") and e.get("system"):
        return B.SYSTEM_COLOR.get(e["system"], B.AGENTS[e["owner"]]["color"])
    return {"wall": "#4b5563", "glazing": "#8fd0ec", "door": "#d6b98c", "lift": "#374151",
            "column": "#6b7280", "beam": "#8b93a1", "footing": "#a3a9b4", "truss": "#c0392b",
            "light": "#ffe27a", "detector": "#ef4444", "sensor": "#14b8a6", "db": "#111827", "equipment": "#cbd5e1",
            "furniture": "#c58b4f", "hanger": "#c2185b", "sleeve": "#ec4899", "opening": "#f472b6"}.get(t, B.AGENTS[e["owner"]]["color"])


def real(e):
    """Realistic material key for an instanced element."""
    t, k = e["type"], e["meta"].get("kind", "") or ""
    if t == "wall":
        return "green" if k == "green wall" else "plaster"
    if t in ("column", "beam", "footing"):
        return "concrete_fair"
    if t == "truss":
        return "steel"
    if t == "door":
        return "glass" if "glass" in k else "door"
    if t == "glazing":
        return "glass"
    if t == "furniture":
        return {"stage": "timber_dark", "serving counter": "counter", "seat row": "seat"}.get(k, "furniture")
    if t == "lift":
        return "steel"
    if t in ("duct",):
        return "galv" if e["system"] in ("SA", "EA") else "sys"
    if t in ("light",):
        return "light"
    if t in ("diffuser", "grille"):
        return "grille"                                    # white powder-coated ceiling diffuser / grille
    if t in ("socket", "ap", "emergency", "detector", "sensor"):
        return "grille"                                    # white plastic / powder-coated
    if t == "exit sign":
        return "exit"                                      # lit green running-man sign
    if t == "fixture":
        return "steel" if ("stainless" in k or "dishwasher" in k or "sump" in k) else "sanitary"
    if t in ("db", "panel", "switchboard"):
        return "equip"                                     # grey powder-coated steel cabinet
    if t == "radiator":
        return "radiator"                                  # white steel panel radiator
    return "sys" if e.get("system") else "equip"


# ------------------------------------------------------------------ facade pieces
PIECES = defaultdict(list)       # (mat, level, owner) -> [[x, y, z, sx, sy, sz, rot, a], ...]
TIP = defaultdict(list)
RAILS = []                       # sloped stair handrails: [x0, y0, z0, x1, y1, z1] (three.js coords)


SLAB_TOPS = {}          # level -> slab top heights, filled from the model before anything is exported


def _top_fix(mat, lv, z1):
    """No face may share a plane with a slab top (z-fighting = the 'glitchy' white lines on the roof).
    Inner leaf + partitions stop at the slab soffit; the outer cladding rises 5 mm past the slab top."""
    tops = SLAB_TOPS.get(lv) or ([lvl_z(lv)[1]] if lv in B.LEVEL else [])
    if not any(abs(z1 - z_) <= 0.015 for z_ in tops):
        return z1
    return z1 - B.SLAB_T if mat in ("lining", "plaster") else z1 + 0.005


def piece(mat, lv, owner, zone, seg, a, b, z0, z1, t, off=0.0, tip=""):
    z1 = _top_fix(mat, lv, z1)
    u0, v0, u1, v1 = seg
    L = math.hypot(u1 - u0, v1 - v0) or 1e-9
    du, dv = (u1 - u0) / L, (v1 - v0) / L
    m = (a + b) / 2
    pu, pv = u0 + du * m - dv * off, v0 + dv * m + du * off
    gx, gy = B.to_global(zone, pu, pv)
    rot = math.radians(B.ZONES[zone]["angle"]) + math.atan2(dv, du)
    ov = 0.012 if mat in ("panel", "concrete", "metal", "lining") else 0.0   # cm rounding left slits between pieces
    PIECES[(mat, lv, owner)].append([r(gx), r((z0 + z1) / 2), r(-gy), r(b - a + ov), r(max(z1 - z0, 0.01)), r(t), r(rot, 4), r(a - ov / 2, 3)])
    TIP[(mat, lv, owner)].append(tip)


_FLOORS = {}
_TIERS = set()


def inner_side(zone, lv, seg):
    """+1 / -1: which side of the wall's centre line (left normal = +) is inside the floor plate."""
    from ubt.model import floor_local
    key = (zone, lv)
    if key not in _FLOORS:
        try:
            _FLOORS[key] = floor_local(zone, lv)
        except Exception:
            _FLOORS[key] = None
    fp = _FLOORS[key]
    if fp is None or fp.is_empty:
        return 0
    u0, v0, u1, v1 = seg
    L = math.hypot(u1 - u0, v1 - v0) or 1e-9
    mu, mv = (u0 + u1) / 2, (v0 + v1) / 2
    nu, nv = -(v1 - v0) / L, (u1 - u0) / L
    for s_ in (1, -1):
        if fp.contains(Point(mu + s_ * 0.5 * nu, mv + s_ * 0.5 * nv)):
            return s_
    return 0


def wpiece(mat, lv, zone, seg, a, b, z0, z1, t, lin, tip):
    """Exterior wall piece: cladding on the outer 45 %, white-painted inner leaf on the inside 55 %
    (so window reveals read cladding outside, plaster inside)."""
    if not lin:
        piece(mat, lv, "ARCH1", zone, seg, a, b, z0, z1, t, tip=tip)
        return
    sd = lin["side"]
    piece(mat, lv, "ARCH1", zone, seg, a, b, z0, z1, t * 0.45, off=-sd * t * 0.275, tip=tip)
    piece("lining", lv, "ARCH1", zone, seg, a, b, z0, z1, t * 0.55, off=sd * t * 0.225, tip="inner leaf - white paint [U]")


def along(seg, p):
    u0, v0, u1, v1 = seg
    L = math.hypot(u1 - u0, v1 - v0) or 1e-9
    return ((p[0] - u0) * (u1 - u0) + (p[1] - v0) * (v1 - v0)) / L


def _ov3(a, b, t=0.01):
    return a[0] < b[3] - t and b[0] < a[3] - t and a[1] < b[4] - t and b[1] < a[4] - t and a[2] < b[5] - t and b[2] < a[5] - t


DOOR_HOST = {}          # wall / glazing id -> [door elements] whose opening passes through it


def map_doors(E):
    """Every door sits inside one wall or glazing element; the viewer must cut the opening out of it so you can walk through."""
    DOOR_HOST.clear()
    hosts = [e for e in E if e["type"] in ("wall", "glazing")]
    for d in (e for e in E if e["type"] == "door"):
        for h in hosts:
            if h["zone"] == d["zone"] and _ov3(h["bb"], d["bb"]):
                DOOR_HOST.setdefault(h["id"], []).append(d)


def seg_span(seg, bb):
    """Along-seg interval covered by a local bb (plan corners projected)."""
    al = [along(seg, (u, v)) for u in (bb[0], bb[3]) for v in (bb[1], bb[4])]
    return min(al), max(al)


def cut_box(bb, doors):
    """Split an axis-aligned wall box around door openings: full-height piers + lintel above (+ upstand below)."""
    ax = 0 if bb[3] - bb[0] >= bb[4] - bb[1] else 1
    lo, hi = bb[ax], bb[ax + 3]
    ivs = sorted((max(lo, d["bb"][ax]), min(hi, d["bb"][ax + 3]), d) for d in doors)
    out, pos = [], lo
    def sub(a, b, z0, z1):
        if b - a > 0.005 and z1 - z0 > 0.005:
            q = list(bb); q[ax], q[ax + 3], q[2], q[5] = a, b, z0, z1; out.append(q)
    for a, b, d in ivs:
        sub(pos, a, bb[2], bb[5])
        sub(a, b, d["bb"][5], bb[5])                    # lintel
        sub(a, b, bb[2], d["bb"][2])                    # (wall continuing below a door on an upper level)
        pos = max(pos, b)
    sub(pos, hi, bb[2], bb[5])
    return out


def build_facade(E):
    map_doors(E)
    DOORS = [e for e in E if e["type"] == "door"]
    wins = defaultdict(list)
    for w in E:
        if w["type"] == "window":
            wins[w["meta"]["wall"]].append(w)
    for w in E:
        if w["type"] == "wall" and w["meta"].get("kind") == "exterior":
            seg, t, z0, z1, lv, z = w["meta"]["seg"], w["meta"].get("t", 0.25) + 0.03, w["bb"][2], w["bb"][5], w["level"], w["zone"]
            L = math.hypot(seg[2] - seg[0], seg[3] - seg[1])
            mat = {"panel": "panel", "concrete": "concrete", "glass": "glass", "metal": "metal"}[w["meta"]["material"]]
            tip = f'{w["id"]} exterior wall - {w["meta"]["material"]}'
            if mat == "glass":                              # curtain wall: pane + mullions + transoms, open at doors
                ds = sorted((seg_span(seg, d["bb"]) + (d,) for d in DOOR_HOST.get(w["id"], [])), key=lambda c: c[0])
                spans, pos = [], 0.0
                for da, db, d in ds:
                    if da > pos + 0.01:
                        spans.append((pos, da))
                    hd = d["bb"][5]                           # over the door: glass + transom, jamb posts either side
                    piece("glass", lv, "ARCH1", z, seg, da, db, hd, z1, 0.03, tip=tip)
                    piece("frame", lv, "ARCH1", z, seg, da, db, hd, hd + 0.08, 0.18, tip=f'{d["id"]} door head')
                    for j in (da, db - 0.08):
                        piece("frame", lv, "ARCH1", z, seg, j, j + 0.08, z0, z1, 0.18, tip=f'{d["id"]} door jamb')
                    pos = max(pos, db)
                if L > pos + 0.01:
                    spans.append((pos, L))
                for p0, p1 in spans:
                    piece("glass", lv, "ARCH1", z, seg, p0, p1, z0, z1, 0.03, tip=tip)
                    n = max(1, round((p1 - p0) / 1.5))
                    for k in range(n + 1):
                        a = min(max(p0 + k * (p1 - p0) / n - 0.03, p0), p1 - 0.06)
                        piece("frame", lv, "ARCH1", z, seg, a, a + 0.06, z0, z1, 0.18, tip=tip)
                    for zz in (z0, z0 + 1.1, z1 - 0.06):
                        piece("frame", lv, "ARCH1", z, seg, p0, p1, zz, zz + 0.06, 0.14, tip=tip)
                continue
            if mat in ("panel", "concrete", "metal") and lv in ("B", "G", "L1", "L2"):
                side = inner_side(z, lv, seg)
                if side:
                    lin = dict(mat="lining", side=side)
            else:
                lin = None
            if mat not in ("panel", "concrete", "metal") or lv not in ("B", "G", "L1", "L2") or not side:
                lin = None
            cuts = sorted((min(along(seg, x["meta"]["seg"][:2]), along(seg, x["meta"]["seg"][2:])),
                           max(along(seg, x["meta"]["seg"][:2]), along(seg, x["meta"]["seg"][2:])), x) for x in wins[w["id"]])
            cuts = sorted(cuts + [seg_span(seg, d["bb"]) + (d,) for d in DOOR_HOST.get(w["id"], [])], key=lambda c: c[0])
            pos = 0.0
            for a, b, x in cuts + [(L, L, None)]:
                if a > pos + 0.01:
                    wpiece(mat, lv, z, seg, pos, a, z0, z1, t, lin, tip)
                if x is not None and x["type"] == "door":     # door through an exterior wall: open, cladding above / below
                    wpiece(mat, lv, z, seg, a, b, z0, x["bb"][2], t, lin, tip)
                    wpiece(mat, lv, z, seg, a, b, x["bb"][5], z1, t, lin, tip)
                    pos = max(pos, b)
                    continue
                if x is not None and b > a and any(d["zone"] == x["zone"] and d["level"] == x["level"] and _ov3(x["bb"], d["bb"]) for d in DOORS):   # a door passes through this window
                    s0, s1 = z0 + x["meta"]["sill"], z0 + x["meta"]["head"]
                    wpiece(mat, lv, z, seg, a, b, z0, s0, t, lin, tip)
                    wpiece(mat, lv, z, seg, a, b, s1, z1, t, lin, tip)
                    pos = max(pos, b)
                    continue
                if x is not None and b > a:
                    s0, s1 = z0 + x["meta"]["sill"], z0 + x["meta"]["head"]
                    wpiece(mat, lv, z, seg, a, b, z0, s0, t, lin, tip)
                    wpiece(mat, lv, z, seg, a, b, s1, z1, t, lin, tip)
                    wt = f'{x["id"]} window {x["meta"]["width"]:.1f} x {x["meta"]["head"]-x["meta"]["sill"]:.2f} m'
                    piece("glass", lv, "ARCH1", z, seg, a, b, s0, s1, 0.02, off=0.04, tip=wt)
                    for (pa, pb, qa, qb) in ((a, a + 0.06, s0, s1), (b - 0.06, b, s0, s1), (a, b, s0, s0 + 0.06), (a, b, s1 - 0.06, s1)):
                        piece("frame", lv, "ARCH1", z, seg, pa, pb, qa, qb, 0.09, off=0.04, tip=wt)
                    piece("frame", lv, "ARCH1", z, seg, a - 0.02, b + 0.02, s0 - 0.04, s0, 0.32, off=-0.04, tip="sill")
                pos = max(pos, b)
            if lv == "B" and mat == "concrete" and side:   # building base: where the plinth meets the ground
                out = -side                                  # left normal * side points inside
                piece("gravel", lv, "ARCH1", z, seg, 0, L, -0.02, 0.012, 0.35, off=out * (t / 2 + 0.175),
                      tip="gravel drainage strip 350 mm along the plinth")
                piece("coping", lv, "ARCH1", z, seg, 0, L, -0.02, 0.02, 0.012, off=out * (t / 2 + 0.356),
                      tip="galvanised steel edging to the gravel strip")
                for a, b, x in [c for c in cuts if c[2]["type"] == "window"]:   # basement windows: 2 m light wells, grating
                    piece("grating", lv, "ARCH1", z, seg, a - 0.15, b + 0.15, -0.05, -0.006, 1.0, off=out * (t / 2 + 0.5),
                          tip=f'light well {b - a + 0.3:.1f} x 1.0 m, galvanised steel grating 30 x 30 mm over {x["id"]}')
        elif w["type"] == "glazing" and w["meta"].get("seg"):
            seg, z0, z1, lv, z = w["meta"]["seg"], w["bb"][2], w["bb"][5], w["level"], w["zone"]
            L = math.hypot(seg[2] - seg[0], seg[3] - seg[1])
            tip = f'{w["id"]} {w["meta"].get("kind")}'
            dcs = sorted(seg_span(seg, d["bb"]) + (d,) for d in DOOR_HOST.get(w["id"], []))
            if dcs:                                          # glass door opening: panes beside, glass + frame above
                pos = 0.0
                for a, b, d in dcs + [(L, L, None)]:
                    if a > pos + 0.01:
                        piece("glass", lv, "ARCH1", z, seg, pos, a, z0, z1, 0.03, tip=tip)
                    if d is not None:
                        if z1 > d["bb"][5] + 0.01:
                            piece("glass", lv, "ARCH1", z, seg, a, b, d["bb"][5], z1, 0.03, tip=tip)
                        piece("frame", lv, "ARCH1", z, seg, a, b, d["bb"][5], d["bb"][5] + 0.08, 0.14, tip=f'{d["id"]} door head')
                        for q in (a, b - 0.06):
                            piece("frame", lv, "ARCH1", z, seg, q, q + 0.06, z0, d["bb"][5], 0.14, tip=f'{d["id"]} door jamb')
                    pos = max(pos, b)
                for zz in (z1 - 0.06,):
                    piece("frame", lv, "ARCH1", z, seg, 0, L, zz, zz + 0.06, 0.12, tip=tip)
                continue
            piece("glass", lv, "ARCH1", z, seg, 0, L, z0, z1, 0.03, tip=tip)
            sp = w["meta"].get("mullion") or 1.5
            n = max(1, round(L / sp))
            for k in range(n + 1):
                a = min(max(k * L / n - 0.03, 0), L - 0.06)
                piece("frame", lv, "ARCH1", z, seg, a, a + 0.06, z0, z1, 0.14, tip=tip)
            for zz in (z0, z1 - 0.06):
                piece("frame", lv, "ARCH1", z, seg, 0, L, zz, zz + 0.06, 0.12, tip=tip)
        elif w["type"] == "glazing" and w["meta"].get("kind") == "balustrade":
            b = w["bb"]
            seg = [b[0], (b[1] + b[4]) / 2, b[3], (b[1] + b[4]) / 2] if b[3] - b[0] > b[4] - b[1] else \
                  [(b[0] + b[3]) / 2, b[1], (b[0] + b[3]) / 2, b[4]]
            L = math.hypot(seg[2] - seg[0], seg[3] - seg[1])
            piece("glass_in", w["level"], "ARCH1", w["zone"], seg, 0, L, b[2], b[5], 0.02, tip=f'{w["id"]} glass balustrade')
            piece("steel", w["level"], "ARCH1", w["zone"], seg, 0, L, b[5] - 0.05, b[5], 0.06, tip="handrail")
        elif w["type"] == "parapet":
            seg = w["meta"]["seg"]
            L = math.hypot(seg[2] - seg[0], seg[3] - seg[1])
            piece("panel", "ROOF", "ARCH1", w["zone"], seg, 0, L, w["bb"][2], w["bb"][5], 0.2, tip=f'{w["id"]} parapet')
            piece("coping", "ROOF", "ARCH1", w["zone"], seg, -0.02, L + 0.02, w["bb"][5], w["bb"][5] + 0.04, 0.3, tip="coping")
        elif w["type"] == "stair":
            stair_pieces(w)
        elif w["type"] == "furniture" and w["meta"].get("kind") == "auditorium seat row":
            b = w["bb"]
            key = (round(b[0], 2), round(b[2], 3))
            if key not in _TIERS:
                _TIERS.add(key)
                rm = next(x for x in E if x["id"] == w["meta"]["room"])
                rb = rm["bb"]
                sg = [b[0] - 0.15, (rb[1] + rb[4]) / 2, b[3] + 0.15, (rb[1] + rb[4]) / 2]
                piece("carpet", "G", "ARCH1", w["zone"], sg, 0, 0.9, B.AMPH_FLOOR[0], b[2], rb[4] - rb[1], tip="Amphitheatre tier (carpet)")
                if abs(b[2] - B.AMPH_FLOOR[1]) < 0.01 and ("land", key[0]) not in _TIERS:   # top row: cross-aisle landing to the foyer doors
                    _TIERS.add(("land", key[0]))
                    u0, u1 = b[3] + 0.15, rb[3] + 0.27      # runs through the 250 mm wall as the door threshold
                    lg = [u0, (rb[1] + rb[4]) / 2, u1, (rb[1] + rb[4]) / 2]
                    piece("carpet", "G", "ARCH1", w["zone"], lg, 0, u1 - u0, B.AMPH_FLOOR[0], b[2], rb[4] - rb[1],
                          tip=f"Amphitheatre top cross-aisle {u1 - u0:.1f} m wide, level with the foyer")
        elif w["type"] in ("roof", "site"):
            b = w["bb"]
            mat = {"stone": "stone", "gravel": "gravel", "metal": "metal"}.get(w["meta"].get("material"), "metal")
            seg = [b[0], (b[1] + b[4]) / 2, b[3], (b[1] + b[4]) / 2]
            lv = "ROOF" if w["type"] == "roof" else w["level"]
            if w["meta"].get("skylight"):
                s = w["meta"]["skylight"]          # roof with a glazed strip
                for (v0_, v1_) in ((b[1], s[1]), (s[3], b[4])):
                    sg = [b[0], (v0_ + v1_) / 2, b[3], (v0_ + v1_) / 2]
                    piece(mat, lv, "ARCH1", w["zone"], sg, 0, b[3] - b[0], b[2], b[5], v1_ - v0_, tip=w["meta"]["kind"])
                sg = [b[0], (s[1] + s[3]) / 2, b[3], (s[1] + s[3]) / 2]
                for (u0_, u1_) in ((b[0], s[0]), (s[2], b[3])):
                    piece(mat, lv, "ARCH1", w["zone"], sg, u0_ - b[0], u1_ - b[0], b[2], b[5], s[3] - s[1], tip=w["meta"]["kind"])
                piece("glass", lv, "ARCH1", w["zone"], sg, s[0] - b[0], s[2] - b[0], b[2], b[2] + 0.03, s[3] - s[1], tip="skylight")
                n = int((s[2] - s[0]) / 1.5)
                for k in range(n + 1):
                    a = s[0] - b[0] + k * (s[2] - s[0]) / n
                    piece("frame", lv, "ARCH1", w["zone"], sg, a - 0.04, a + 0.04, b[2], b[2] + 0.1, s[3] - s[1], tip="skylight")
                continue
            if w["meta"].get("kind") == "external stair":
                n = 18
                for k in range(n):
                    zt = b[2] + (b[5] - b[2]) * (k + 1) / n
                    sg = [b[0], (b[1] + b[4]) / 2, b[3], (b[1] + b[4]) / 2]
                    vv0 = b[1] + (b[4] - b[1]) * k / n
                    piece("metal", lv, "ARCH1", w["zone"], [b[0], vv0 + (b[4] - b[1]) / n / 2, b[3], vv0 + (b[4] - b[1]) / n / 2],
                          0, b[3] - b[0], b[2], zt, (b[4] - b[1]) / n, tip="external stair (metal clad)")
                continue
            kind = w["meta"].get("kind", "")
            if kind.startswith("steps") or kind.startswith("ramp"):    # entrance steps / ramp: they rise toward the plateau (+u), not solid blocks
                steps = kind.startswith("steps")
                n = max(1, round((b[5] - b[2]) / 0.15)) if steps else 32
                d = (b[3] - b[0]) / n
                for k in range(n):
                    zt = b[2] + (b[5] - b[2]) * (k + 1) / n
                    piece(mat, lv, "ARCH1", w["zone"], seg, k * d, (k + 1) * d, b[2], zt, b[4] - b[1], tip=kind)
                continue
            piece(mat, lv, "ARCH1", w["zone"], seg, 0, b[3] - b[0], b[2], b[5], b[4] - b[1], tip=kind)


def rail(zone, u0, v0, z0, u1, v1, z1):
    a, b = B.to_global(zone, u0, v0), B.to_global(zone, u1, v1)
    RAILS.append([r(a[0]), r(z0), r(-a[1]), r(b[0]), r(z1), r(-b[1])])


def stair_pieces(s):
    """Dog-leg stair (brief.stair_plan): two flights, full-width half landing, a solid spine wall between the flights
    (so nobody steps off the upper flight into the well) and, on the top floor, a glass guard round the open well."""
    b, lv, z = s["bb"], s["level"], s["zone"]
    z0, z1 = b[2], b[5]
    if s["meta"].get("flights", 2) == 0:                 # top landing: the flight below arrives here through the well
        bl = {"L2": "L1", "L1": "G", "G": "B"}[lv]
        sb = B.stair_bb((b[0] - 0.1, b[1] - 0.1, b[3] + 0.1, b[4] + 0.1), bl)
        p = B.stair_plan(sb, sb[5] - sb[2])
        mid, top = p["mid"], z0 + 1.1
        piece("glass_in", lv, "ARCH1", z, [p["u_top"], mid, p["u_head"], mid], 0, p["u_head"] - p["u_top"], z0, top, 0.02,
              tip="stairwell guard (glass)")
        piece("glass_in", lv, "ARCH1", z, [p["u_head"], b[1], p["u_head"], mid], 0, mid - b[1], z0, top, 0.02,
              tip="stairwell guard (glass)")
        for seg in ([p["u_top"], mid, p["u_head"], mid], [p["u_head"], b[1], p["u_head"], mid]):
            L = math.hypot(seg[2] - seg[0], seg[3] - seg[1])
            piece("steel", lv, "ARCH1", z, seg, 0, L, top, top + 0.05, 0.06, tip="handrail")
        return
    H = z1 - z0
    p = B.stair_plan(b, H)
    n, n1, mid, land, r_ = p["n"], p["n1"], p["mid"], B.STAIR_LAND, p["r"]
    go, NOS, TT = B.STAIR_GOING, 0.025, 0.04            # going, oak nosing overhang, oak tread thickness
    w1, w2 = (b[1] + mid) / 2, (mid + b[4]) / 2         # flight centre lines (low-v / high-v half)
    f1w, f2w = mid - b[1] - 0.06, b[4] - mid - 0.06

    # Flight 1 stands ON its floor: where the slab under it is solid (not over the stairwell of the flight below, which
    # needs the headroom), its steps are solid down to the floor. So the stair grows out of the floor instead of floating
    # in the hall, and it covers the strip of slab between the two halves of the stairwell opening.
    below = {"G": "B", "L1": "G", "L2": "L1"}.get(lv)
    if below:
        sb = B.stair_bb((b[0] - 0.1, b[1] - 0.1, b[3] + 0.1, b[4] + 0.1), below)
        solid_to = B.stair_plan(sb, sb[5] - sb[2])["u_head"]
    else:
        solid_to = 1e9

    def step(ua, vc, w, zt, tip, back, solid=False):     # one step: white body, oak tread with a nosing
        piece("stair", lv, "ARCH1", z, [ua, vc, ua + go, vc], 0, go, (z0 - 0.02) if solid else zt - r_ - 0.17, zt - TT, w, tip=tip)
        a0 = -NOS if not back else 0.0
        b0 = go if not back else go + NOS
        piece("tread", lv, "ARCH1", z, [ua, vc, ua + go, vc], a0, b0, zt - TT, zt, w + 0.01, tip=tip)

    for k in range(n1):                                  # flight 1: rises along +u on the low-v half
        zt = z0 + H * (k + 1) / n
        ua = p["u_start"] + k * go
        step(ua, w1, f1w, zt, f'{s["id"]} stair flight 1', False, solid=ua + go <= solid_to + 1e-6)
        piece("glass_in", lv, "ARCH1", z, [ua, mid - 0.03, ua + go, mid - 0.03], 0, go, zt, zt + 0.92, 0.012, tip="stair balustrade (glass)")
    zl = z0 + H * n1 / n
    piece("stair", lv, "ARCH1", z, [p["u_land"], (b[1] + b[4]) / 2, b[3], (b[1] + b[4]) / 2], 0, land, zl - 0.2, zl - TT,
          b[4] - b[1], tip="half landing")
    piece("tread", lv, "ARCH1", z, [p["u_land"], (b[1] + b[4]) / 2, b[3], (b[1] + b[4]) / 2], -NOS, land, zl - TT, zl,
          b[4] - b[1], tip="half landing")
    for k in range(n - n1):                              # flight 2: rises back along -u on the high-v half
        zt = zl + H * (k + 1) / n
        ua = p["u_land"] - (k + 1) * go
        step(ua, w2, f2w, zt, f'{s["id"]} stair flight 2', True)
        # no wall between the flights: an open well with a frameless glass guard + steel handrail on each flight's inner edge
        piece("glass_in", lv, "ARCH1", z, [ua, mid + 0.03, ua + go, mid + 0.03], 0, go, zt, zt + 0.92, 0.012, tip="stair balustrade (glass)")
    # continuous sloped handrails, 0.9 m over the nosings: inner edge of each flight (on the glass) and on the walls
    za, zb = z0 + r_, z0 + H * n1 / n                       # flight 1 first / last nosing
    u0f, u1f = p["u_start"], p["u_start"] + (n1 - 1) * go + go / 2
    for v in (mid - 0.03, b[1] + 0.06):
        rail(z, u0f - 0.3, v, za + 0.9 - r_, u1f, v, zb + 0.9)
    zc, zd = zl + r_, zl + H * (n - n1) / n
    u0s, u1s = p["u_land"] - go / 2, p["u_land"] - (n - n1) * go
    for v in (mid + 0.03, b[4] - 0.06):
        rail(z, u0s, v, zc + 0.9 - r_, u1s - 0.3, v, zd + 0.9)


def door_leaves(d):
    """Open leaf (or two for a double door) standing in the swing zone, hinged at the jamb."""
    b, s, k = d["bb"], d["meta"]["swing"], d["meta"].get("kind", "")
    if "sliding" in k:
        return []
    w = d["meta"].get("width", 1.0)
    double = "double" in k
    t = 0.045
    out = []
    if d["meta"].get("axis_w") == "u":            # opening runs along u, leaf swings into +/- v
        c = (b[1] + b[4]) / 2
        v_wall, sgn = (s[1], 1) if abs(s[1] - c) < abs(s[4] - c) else (s[4], -1)
        ln = w / 2 if double else w
        hinges = [b[0] + 0.05, b[3] - 0.05 - t] if double else [b[0] + 0.05]
        for h in hinges:
            v0, v1 = sorted((v_wall, v_wall + sgn * ln))
            out.append([h, v0, b[2], h + t, v1, b[5] - 0.02])
    else:
        c = (b[0] + b[3]) / 2
        u_wall, sgn = (s[0], 1) if abs(s[0] - c) < abs(s[3] - c) else (s[3], -1)
        ln = w / 2 if double else w
        hinges = [b[1] + 0.05, b[4] - 0.05 - t] if double else [b[1] + 0.05]
        for h in hinges:
            u0, u1 = sorted((u_wall, u_wall + sgn * ln))
            out.append([u0, h, b[2], u1, h + t, b[5] - 0.02])
    return out


SPOTS = [("Main entrance (outside, east plateau)", None), ("Entrance hall + gallery", "Entrance hall + gallery"),
         ("Buffet west", "Buffet west"), ("Computer lab 1", "Computer lab 1"), ("Administration 2", "Administration 2"),
         ("Lecture hall B-1 (basement)", "Lecture hall B-1"), ("Lab B-2 (geotechnics)", "Lab B-2 (geotechnics)"),
         ("Group-work hall W - north (L1)", "Group-work hall W - north"), ("Gallery L1", "Gallery L1"),
         ("Lecture 2-4 (L2)", "Lecture 2-4"), ("Library (L2)", "Library"), ("Amphitheatre", "Amphitheatre"),
         ("Stair 1", "Stair 1")]
# more destinations for the panel's Visit list (appended, so the walk=<index> links above keep working)
SPOTS += [("Lecture hall B-2 (basement)", "Lecture hall B-2"), ("Lecture hall B-3 (basement)", "Lecture hall B-3")] + \
         [(f"Lecture {k} (L2)", f"Lecture {k}") for k in ("2-1", "2-2", "2-3", "2-5", "2-6", "2-7")] + \
         [(f"Studio {w} - {s_} (L1)", f"Group-work hall {w} - {s_}") for w, s_ in
          (("W", "south"), ("W", "end"), ("E", "north"), ("E", "south"), ("E", "end"))] + \
         [("Lab B-1 (building materials)", "Lab B-1 (building materials)"), ("Lab B-3 (hydraulics)", "Lab B-3 (hydraulics)"),
          ("Lab B-4 (structures)", "Lab B-4 (structures)"), ("Lab B-5 (concrete)", "Lab B-5 (concrete)"),
          ("Computer lab 2", "Computer lab 2"), ("Computer lab 3", "Computer lab 3"),
          ("Buffet east", "Buffet east"), ("Administration 1", "Administration 1"),
          ("Departments ARK / NDE", "Departments ARK / NDE"), ("Professors room", "Professors room"),
          ("Amphitheatre foyer", "Amphitheatre foyer"), ("Basement hall", "Basement hall"), ("Gallery L2", "Gallery L2")]
# panel groups: (title, [labels in display order], short name shown on the button)
VISIT = [("Main spaces", ["Main entrance (outside, east plateau)", "Entrance hall + gallery", "Amphitheatre",
                          "Amphitheatre foyer", "Library (L2)", "Gallery L1", "Gallery L2", "Basement hall", "Stair 1"]),
         ("Studios (L1)", ["Group-work hall W - north (L1)", "Studio W - south (L1)", "Studio W - end (L1)",
                           "Studio E - north (L1)", "Studio E - south (L1)", "Studio E - end (L1)"]),
         ("Lecture halls", ["Lecture hall B-1 (basement)", "Lecture hall B-2 (basement)", "Lecture hall B-3 (basement)",
                            "Lecture 2-1 (L2)", "Lecture 2-2 (L2)", "Lecture 2-3 (L2)", "Lecture 2-4 (L2)",
                            "Lecture 2-5 (L2)", "Lecture 2-6 (L2)", "Lecture 2-7 (L2)"]),
         ("Labs (basement)", ["Lab B-1 (building materials)", "Lab B-2 (geotechnics)", "Lab B-3 (hydraulics)",
                              "Lab B-4 (structures)", "Lab B-5 (concrete)"]),
         ("Computer labs (G)", ["Computer lab 1", "Computer lab 2", "Computer lab 3"]),
         ("Cafe + offices (G)", ["Buffet west", "Buffet east", "Administration 1", "Administration 2",
                                 "Departments ARK / NDE", "Professors room"])]
SHORT = {"Main entrance (outside, east plateau)": "Entrance (outside)", "Entrance hall + gallery": "Main hall",
         "Group-work hall W - north (L1)": "Studio W - north", "Lab B-2 (geotechnics)": "B-2 Geotechnics",
         "Lab B-1 (building materials)": "B-1 Materials", "Lab B-3 (hydraulics)": "B-3 Hydraulics",
         "Lab B-4 (structures)": "B-4 Structures", "Lab B-5 (concrete)": "B-5 Concrete", "Library (L2)": "Library (L2)",
         "Departments ARK / NDE": "Departments", "Professors room": "Professors"}


def visit_groups():
    idx = {lab: i for i, (lab, _) in enumerate(SPOTS)}
    def short(l):
        return SHORT.get(l, l.replace(" (L1)", "").replace(" (basement)", "").replace("Lecture hall ", "Hall ")
                             .replace("Lecture ", "Hall ").replace("Computer lab ", "Lab ").replace("Administration ", "Admin "))
    return [dict(t=t, s=[[idx[l], short(l)] for l in ls]) for t, ls in VISIT]


def walk_spots(E):
    """Teleport points: at the back of each room looking at its board (or across the room)."""
    from shapely.geometry import Polygon as P_
    rooms = {}
    for e in E:
        if e["type"] == "room":
            rooms.setdefault(e["meta"]["name"], e)
    boards = {e["meta"]["room"]: e for e in E if e["type"] == "furniture" and e["meta"]["kind"] == "whiteboard"}
    out = []
    for label, name in SPOTS:
        if name is None:
            x, y = B.to_global("C", -9.0, 4.0)
            fx, fy = B.to_global("C", 9.0, 7.5)
            out.append(dict(n=label, p=[r(x), r(y)], z=0.0, f=[r(fx), r(fy)]))
            continue
        rm = rooms[name]
        poly = P_(rm["meta"]["pts"])
        c = poly.representative_point() if name != "Stair 1" else P_(rm["meta"]["pts"]).centroid
        cu, cv = c.x, c.y
        tu, tv = cu + 3, cv
        b = boards.get(rm["id"])
        if b:
            bu, bv = (b["bb"][0] + b["bb"][3]) / 2, (b["bb"][1] + b["bb"][4]) / 2
            th = math.radians(b["meta"]["rot"])
            k = 1.0
            while poly.buffer(-0.5).contains(Point(bu + math.cos(th) * (k + 0.5), bv + math.sin(th) * (k + 0.5))):
                k += 0.5
            cu, cv, tu, tv = bu + math.cos(th) * k, bv + math.sin(th) * k, bu, bv
        x, y = B.to_global(rm["zone"], cu, cv)
        fx, fy = B.to_global(rm["zone"], tu, tv)
        z = rm["bb"][2]
        if rm["meta"]["rtype"] == "amph":
            rows = [e for e in E if e["type"] == "furniture" and e["meta"].get("kind") == "auditorium seat row"]
            top = max(rows, key=lambda e: e["bb"][2])
            cu, cv, z = (top["bb"][0] + top["bb"][3]) / 2 - 0.1, (rm["bb"][1] + rm["bb"][4]) / 2, top["bb"][2]
            x, y = B.to_global(rm["zone"], cu, cv)
            fx, fy = B.to_global(rm["zone"], 1.0, cv)
            out.append(dict(n=label, p=[r(x), r(y)], z=r(z), f=[r(fx), r(fy)]))
            continue
        out.append(dict(n=label, p=[r(x), r(y)], z=r(z), f=[r(fx), r(fy)]))
    return out


TUFTS = []


def _rings(g):
    """shapely (Multi)Polygon -> [[outer, [holes...]], ...] in plan metres."""
    out = []
    for p_ in getattr(g, "geoms", [g]):
        if p_.is_empty or p_.area < 0.5:
            continue
        out.append([[[r(x, 2), r(y, 2)] for x, y in p_.exterior.coords],
                    [[[r(x, 2), r(y, 2)] for x, y in h.coords] for h in p_.interiors]])
    return out


def site_data():
    """Landscape (deterministic): 7 m paver apron, a main path from the street to the entrance, a campus loop,
    lawns, an avenue + scattered groups of deciduous trees, shrub beds on the apron edge, benches, lamps, bins."""
    fp = unary_union([floor_global(zz, "G" if zz == "A" else lv) for zz in B.ZONES for lv in ("G", "L2")
                      if not floor_global(zz, "G" if zz == "A" else lv).is_empty])
    apron = fp.buffer(7.0, join_style=2).simplify(0.5)
    rnd = random.Random(7)
    # main path: along the street view axis to the entrance plaza
    ax0, ax1 = (10.5, -38.5), (31.5, -18.0)
    dx, dy = ax1[0] - ax0[0], ax1[1] - ax0[1]
    L = math.hypot(dx, dy)
    ux, uy = dx / L, dy / L
    start = (ax0[0] - ux * 45, ax0[1] - uy * 45)
    main_axis = LineString([start, ax1])
    main_path = main_axis.buffer(2.5, cap_style=2).difference(apron)
    loop_axis = fp.buffer(17, join_style=1).exterior
    loop = loop_axis.buffer(1.5).difference(apron)
    amph_stair = LineString([(-20.0, 2.0), (-38.0, -14.0)]).buffer(1.5, cap_style=2).difference(apron)   # west footpath
    paths = unary_union([main_path, loop, amph_stair])
    lawn_zone = fp.buffer(75, join_style=1)
    lawn = lawn_zone.difference(apron).difference(paths)
    hard = unary_union([apron, paths])
    # trees: avenue both sides of the main path, then groups on the lawn
    trees = []
    sp = ("tree_small_02", "island_tree_02")
    d = 6.0
    while d < main_axis.length - 4:
        for side in (-1, 1):
            px, py = start[0] + ux * d - uy * 7.5 * side, start[1] + uy * d + ux * 7.5 * side
            if apron.buffer(4).contains(Point(px, py)) or math.hypot(px - ax0[0], py - ax0[1]) < 16:
                continue                                    # no trunk right beside the street-view camera
            trees.append([r(px, 2), r(py, 2), r(rnd.uniform(0.9, 1.1), 2), sp[0], r(rnd.uniform(0, 6.283), 3)])
        d += 11.0
    tries = 0
    view_clear = main_axis.buffer(9)
    while len(trees) < 70 and tries < 20000:
        tries += 1
        x, y = rnd.uniform(*fp.bounds[0::2]) + rnd.uniform(-45, 45), rnd.uniform(*fp.bounds[1::2]) + rnd.uniform(-45, 45)
        P_ = Point(x, y)
        dist = fp.distance(P_)
        if dist < 13 or dist > 48 or hard.buffer(3.5).contains(P_) or view_clear.contains(P_):
            continue
        if any(math.hypot(x - t[0], y - t[1]) < 8.5 for t in trees):
            continue
        trees.append([r(x, 2), r(y, 2), r(rnd.uniform(0.75, 1.25), 2), sp[rnd.random() < 0.45], r(rnd.uniform(0, 6.283), 3)])
    # shrub beds: a planted strip just outside the apron, broken where paths arrive
    shrubs = []
    edge = apron.buffer(1.6, join_style=2).exterior
    t = 0.0
    while t < edge.length:
        q = edge.interpolate(t)
        if not paths.buffer(1.5).contains(q) and not view_clear.buffer(-6).contains(q):
            shrubs.append([r(q.x, 2), r(q.y, 2), r(rnd.uniform(0.7, 1.0), 2), "bush", r(rnd.uniform(0, 6.283), 3)])
        t += rnd.uniform(1.1, 1.7)                     # close planting: reads as one bed, not single sprigs
    # benches + bins along the main path, lamps along both paths
    benches, lamps, bins = [], [], []
    d = 10.0
    while d < main_axis.length - 6:
        for side in (-1, 1):
            bx, by = start[0] + ux * d - uy * 3.3 * side, start[1] + uy * d + ux * 3.3 * side
            if apron.buffer(1).contains(Point(bx, by)):
                continue
            rot = math.atan2(uy, ux) + (math.pi / 2 if side > 0 else -math.pi / 2)
            benches.append([r(bx, 2), r(by, 2), r(rot, 3)])
            bins.append([r(bx + ux * 1.6, 2), r(by + uy * 1.6, 2), 0])
        d += 22.0
    for axis, step, off in ((main_axis, 16.0, 3.0), (loop_axis, 20.0, 1.9)):
        t = 4.0
        while t < axis.length:
            q = axis.interpolate(t)
            q2 = axis.interpolate(min(t + 0.5, axis.length))
            tx, ty = q2.x - q.x, q2.y - q.y
            n = math.hypot(tx, ty) or 1
            lx, ly = q.x - ty / n * off, q.y + tx / n * off
            if not apron.buffer(0.5).contains(Point(lx, ly)):
                lamps.append([r(lx, 2), r(ly, 2), r(math.atan2(ty, tx), 3)])
            t += step
    gfp = unary_union([floor_global(zz, "G") for zz in B.ZONES if not floor_global(zz, "G").is_empty])
    hole = gfp.buffer(0.05, join_style=2).simplify(0.05)          # the L2 overhang at the entrance is paved underneath
    hole = max(hole.geoms, key=lambda g: g.area) if hole.geom_type != "Polygon" else hole
    site = dict(lawn=_rings(lawn), paths=_rings(paths), trees=trees, shrubs=shrubs, benches=benches, lamps=lamps, bins=bins,
                cx=r((fp.bounds[0] + fp.bounds[2]) / 2, 1), cy=r((fp.bounds[1] + fp.bounds[3]) / 2, 1),
                lawn_r=r(75 + max(fp.bounds[2] - fp.bounds[0], fp.bounds[3] - fp.bounds[1]) / 2, 1))
    return dict(o=[[r(x, 2), r(y, 2)] for x, y in apron.exterior.coords],
                h=[[r(x, 2), r(y, 2)] for x, y in hole.exterior.coords]), site


def main():
    E = json.load(open(f"{OUT}/model.json"))["elements"]
    issues = json.load(open(f"{OUT}/issues_round00.json"))
    hist = json.load(open(f"{OUT}/history.json"))
    q = json.load(open(f"{OUT}/quantities.json"))
    try:
        audit = json.load(open(f"{OUT}/audit.json"))
    except FileNotFoundError:
        audit = None
    for e in E:
        if e["type"] == "slab":
            SLAB_TOPS.setdefault(e["level"], set()).add(round(e["bb"][5], 3))
    build_facade(E)
    FP = Parts()
    n_parts = 0
    groups = defaultdict(lambda: {"m": [], "ids": []})
    polys = []
    ROOM_BY_ID = {e["id"]: e for e in E if e["type"] == "room"}
    SLAB_DONE = {}
    E = sorted(E, key=lambda e: (e["type"] != "slab", {"C": 0, "W": 1, "E": 2}.get(e["zone"], 3)))   # gallery slab wins the seam
    for e in E:
        t = e["type"]
        if t in SKIP or (t == "wall" and e["meta"].get("kind") == "exterior") or \
                (t == "glazing" and (e["meta"].get("seg") or e["meta"].get("kind") == "balustrade")):
            continue
        bb = e["bb"]
        if t in POLY and e["meta"].get("pts"):
            pts = [B.to_global(e["zone"], u, v) for u, v in e["meta"]["pts"]]
            holes = [[B.to_global(e["zone"], u, v) for u, v in h] for h in e["meta"].get("holes", [])]
            if t == "slab":                 # wing and gallery slabs overlap at the seams: clip so no two faces share a plane
                key = (e["level"], round(bb[5], 2))
                P = Polygon(pts, holes).buffer(0)
                prev = SLAB_DONE.get(key)
                if prev is not None:
                    P = P.difference(prev)
                SLAB_DONE[key] = P if prev is None else prev.union(P)
                parts = [g for g in getattr(P, "geoms", [P]) if g.area > 0.05]
                for g in parts:
                    polys.append(dict(id=e["id"], o=e["owner"], l=e["level"], t=t, z0=r(bb[2]), z1=r(bb[5]), a=r(math.radians(B.ZONES[e["zone"]]["angle"]), 4),
                                      p=[[r(x, 3), r(y, 3)] for x, y in g.exterior.coords], h=[[[r(x, 3), r(y, 3)] for x, y in hh.coords] for hh in g.interiors]))
                continue
            if t == "ceiling" and e["zone"] == "C" and e["level"] in B.LEVEL:   # stops at a stair: plasterboard bulkhead up to the slab
                cuts = [box(*w) for w in B.stair_well(e["level"]) + B.stair_zone(e["level"])]
                zs = lvl_z(e["level"])[1] - B.SLAB_T
                if cuts and zs - bb[2] > 0.1:
                    cp = Polygon(e["meta"]["pts"])
                    rm_ = ROOM_BY_ID.get(e["meta"].get("room"))
                    edge = cp.exterior.intersection(unary_union(cuts).boundary)
                    if rm_ is not None:
                        edge = edge.difference(Polygon(rm_["meta"]["pts"]).exterior.buffer(0.02))   # not where a wall already closes it
                    for g in getattr(edge, "geoms", [edge]):
                        if g.geom_type != "LineString" or g.length < 0.3:
                            continue
                        st = g.buffer(0.03, cap_style=2)
                        polys.append(dict(id=e["id"], o=e["owner"], l=e["level"], t="bulkhead", z0=r(bb[2]), z1=r(zs), a=r(math.radians(B.ZONES[e["zone"]]["angle"]), 4),
                                          p=[[r(x, 3), r(y, 3)] for x, y in (B.to_global("C", u, v) for u, v in st.exterior.coords)], h=[]))
            polys.append(dict(id=e["id"], o=e["owner"], l=e["level"], t=t, z0=r(bb[2]), z1=r(bb[5]), a=r(math.radians(B.ZONES[e["zone"]]["angle"]), 4),
                              p=[[r(x, 2), r(y, 2)] for x, y in pts], h=[[[r(x, 2), r(y, 2)] for x, y in hh] for hh in holes]))
            continue
        if t in ("wall", "lift", "column"):   # interior walls/cores stop under the slab above
            top = _top_fix("plaster", e["level"], bb[5])
            if top != bb[5]:
                bb = list(bb[:5]) + [top]
        du, dv, dz = bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]
        if t in ("diffuser", "grille", "detector", "sensor", "ap", "emergency", "light") and e["meta"].get("flush"):   # face in the ceiling plane
            th = 0.012 if t in ("diffuser", "grille", "light", "emergency", "ap") else 0.025
            bb = [bb[0], bb[1], bb[2] - th, bb[3], bb[4], bb[2] + 0.002]
            dz = th + 0.002
        if t == "hanger":
            du, dv = max(du, 0.03), max(dv, 0.03)
        if t == "furniture":
            n_parts += FP.unit(e)
            continue
        if t == "door":                                     # leaves drawn OPEN (90 deg into the swing) so you can walk through
            for lb in door_leaves(e):
                gx, gy = B.to_global(e["zone"], (lb[0] + lb[3]) / 2, (lb[1] + lb[4]) / 2)
                g = groups[f'{e["owner"]}|{e["level"]}|{colour(e)}|door|{real(e)}']
                g["m"].append([r(gx), r((lb[2] + lb[5]) / 2), r(-gy), r(lb[3] - lb[0]), r(lb[5] - lb[2]), r(lb[4] - lb[1]),
                               r(math.radians(B.ZONES[e["zone"]]["angle"]), 4)])
                g["ids"].append(f'{e["id"]} door - {e["meta"].get("kind")} {e["meta"].get("width", 0):.2f} m (shown open)')
            continue
        if t in ("wall", "glazing") and DOOR_HOST.get(e["id"]):     # door openings cut out of the wall
            key = f'{e["owner"]}|{e["level"]}|{colour(e)}|{t}|{real(e)}'
            for q in cut_box(bb, DOOR_HOST[e["id"]]):
                gx, gy = B.to_global(e["zone"], (q[0] + q[3]) / 2, (q[1] + q[4]) / 2)
                groups[key]["m"].append([r(gx), r((q[2] + q[5]) / 2), r(-gy), r(q[3] - q[0]), r(max(q[5] - q[2], 0.01)), r(q[4] - q[1]),
                                         r(math.radians(B.ZONES[e["zone"]]["angle"]), 4)])
                groups[key]["ids"].append(f'{e["id"]} {t} (door opening cut)')
            continue
        gx, gy = B.to_global(e["zone"], (bb[0] + bb[3]) / 2, (bb[1] + bb[4]) / 2)
        key = f'{e["owner"]}|{e["level"]}|{colour(e)}|{t}|{real(e)}'
        g = groups[key]
        g["m"].append([r(gx), r((bb[2] + bb[5]) / 2), r(-gy), r(du), r(max(dz, 0.01)), r(dv),
                       r(math.radians(B.ZONES[e["zone"]]["angle"]), 4)])
        g["ids"].append(f'{e["id"]} {t}{(" " + e["system"]) if e.get("system") else ""}{(" - " + e["meta"]["kind"]) if e["meta"].get("kind") else ""}')
    rooms = []
    BELOW = {"G": "B", "L1": "G", "L2": "L1"}
    for e in E:
        if e["type"] == "room":
            t = e["meta"]["rtype"]
            P = Polygon(e["meta"]["pts"]).buffer(0)
            if e["zone"] == "C" and e["level"] in BELOW:       # no floor over the stairwell rising from below
                for w in B.stair_well(BELOW[e["level"]]):
                    P = P.difference(box(*w))
            for g in [q for q in getattr(P, "geoms", [P]) if q.area > 0.05]:
                gl = lambda ring: [[r(x, 2), r(y, 2)] for x, y in (B.to_global(e["zone"], u, v) for u, v in ring.coords)]
                rooms.append(dict(l=e["level"], z=r(e["bb"][2]), c=ROOM_FILL.get(t, "#eee"), f=FLOOR_REAL.get(t, "#c9cbcc"),
                                  n=e["meta"]["name"], a=e["meta"]["area"], p=gl(g.exterior), h=[gl(h) for h in g.interiors]))
    apron, site = site_data()
    trees = []
    pieces = [dict(k=f"{m}|{lv}|{o}", m=v, ids=TIP[(m, lv, o)]) for (m, lv, o), v in PIECES.items()]
    furn = [dict(k=f"{m}|{lv}|{o}", m=v, ids=FP.tip[(m, lv, o)][:1] if len(set(FP.tip[(m, lv, o)])) == 1 else FP.tip[(m, lv, o)])
            for (m, lv, o), v in FP.out.items()]
    spots = walk_spots(E)
    # exterior doors (ground-floor doors on the building outline) + the outline, for the game's escape route
    gfp = unary_union([floor_global(zz, "G") for zz in B.ZONES if not floor_global(zz, "G").is_empty]).buffer(0.05, join_style=2)
    gfp = max(gfp.geoms, key=lambda g: g.area) if gfp.geom_type != "Polygon" else gfp
    ext_doors = []
    for e in E:
        if e["type"] == "door" and e["level"] == "G":
            b = e["bb"]; c = B.to_global(e["zone"], (b[0] + b[3]) / 2, (b[1] + b[4]) / 2)
            if gfp.boundary.distance(Point(c)) < 1.0:
                ext_doors.append([r(c[0], 2), r(-c[1], 2), e["id"]])
    exits = dict(foot=[[r(x, 2), r(-y, 2)] for x, y in gfp.exterior.coords], doors=ext_doors)
    wx, wy = B.to_global("C", 3.0, 6.55)                         # walk start: on the plateau in front of the main entrance
    fx, fy = B.to_global("C", 9.0, 6.55)
    data = dict(groups=[dict(k=k, **v) for k, v in groups.items()], polys=polys, rooms=rooms, pieces=pieces, rails=RAILS,
                apron=apron, trees=trees, site=site,  furn=furn, walk=dict(p=[r(wx), r(wy)], f=[r(fx), r(fy)]), spots=spots, exits=exits, visit=visit_groups(),
                spec=dict(s={k: v["src"] for k, v in FIN.SURFACES.items()}, f={k: v["src"] for k, v in FIN.FURNITURE.items()}),
                issues=[dict(r=i["rule"], o=i["owner"], l=i["level"], p=i["loc"], d=i["desc"]) for i in issues],
                hist=[h["open"] for h in hist], counts=hist[-1]["counts"], agents=B.AGENTS, q=q,
                audit=audit and dict(summary=audit["summary"], trace={k: v["supported"] for k, v in audit["layers"]["L2"].items()},
                                     dims=sum(1 for c in audit["layers"]["L3"]["dims"] if c["ok"]),
                                     ndims=len(audit["layers"]["L3"]["dims"])),
                levels={l["name"]: l["ffl"] for l in B.LEVELS}, people=place_people(E, FP)[0])
    html = TEMPLATE.replace("__DATA__", json.dumps(data, separators=(",", ":")))
    open(f"{OUT}/viewer.html", "w", encoding="utf-8").write(html)
    if "--game" in sys.argv:                                     # For My Lashes: same scene, game flag on, game script loaded after it
        g = sys.argv[sys.argv.index("--game") + 1]
        gh = html.replace("const GAME = /*GAME*/false;", "const GAME = true;").replace(
            "<title>UBT Faculty of Architecture - six-agent coordinated model</title>", "<title>For My Lashes</title>").replace(
            "</body></html>", '<script type="module" src="game/main.js"></script>\n</body></html>').replace(
            "</style></head><body>",                             # game page: never show the viewer UI, even before the scene runs
            "#fmlboot{position:fixed;inset:0;z-index:50;display:flex;align-items:center;justify-content:center;background:#0d0a0f;"
            "color:#f3d6e4;font:600 15px Inter,system-ui,sans-serif;letter-spacing:.12em;text-transform:uppercase}</style></head>"
            '<body class="game"><div id="fmlboot">Loading the building…</div>').replace(
            "https://cdn.jsdelivr.net/npm/three@0.187.0/build/three.module.js", "./vendor/three/build/three.module.js").replace(
            "https://cdn.jsdelivr.net/npm/three@0.187.0/examples/jsm/", "./vendor/three/examples/jsm/")   # three.js from the game repo: no CDN to block
        open(g, "w", encoding="utf-8").write(gh)
        print("game scene ->", g)
    print("viewer.html", len(html) // 1024, "KB,", sum(len(g["m"]) for g in groups.values()), "instances,",
          sum(len(p["m"]) for p in pieces), "facade/stair pieces,", n_parts, "furniture parts,", len(polys), "polys")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>UBT Faculty of Architecture - six-agent coordinated model</title>
<style>
:root{--ink:#1d232b;--mute:#6b7280;--line:#e5e2da;--paper:#fbfaf7}
*{box-sizing:border-box}html,body{margin:0;height:100%;font:13px/1.4 system-ui,-apple-system,Segoe UI,sans-serif;color:var(--ink);background:#dfe6ec;overflow:hidden}
#c{position:fixed;inset:0;width:100%;height:100%;display:block}
#panel{position:fixed;left:12px;top:12px;bottom:12px;width:286px;background:rgba(251,250,247,.96);border:1px solid var(--line);border-radius:10px;padding:14px 16px;overflow:auto;box-shadow:0 6px 24px rgba(0,0,0,.08)}
h1{font-size:14px;margin:0 0 2px;letter-spacing:.01em}.sub{color:var(--mute);font-size:11.5px;margin-bottom:10px}
h2{font-size:10.5px;letter-spacing:.08em;text-transform:uppercase;color:var(--mute);margin:14px 0 6px}
.ag{display:flex;align-items:center;gap:8px;padding:3px 0;cursor:pointer;user-select:none}
.ag input{margin:0}.sw{width:12px;height:12px;border-radius:2px;flex:none}.ag .n{margin-left:auto;font-variant-numeric:tabular-nums;color:var(--mute)}
.seg{display:flex;gap:4px;flex-wrap:wrap}.seg button,.btn{border:1px solid var(--line);background:#fff;border-radius:6px;padding:5px 9px;font:inherit;font-size:12px;cursor:pointer}
.seg button.on,.btn.on{background:var(--ink);color:#fff;border-color:var(--ink)}
.btn{width:100%;margin-top:5px;text-align:left}
.vg{margin-top:6px}.vg>b{display:block;font-size:11px;font-weight:600;color:var(--ink);margin:8px 0 3px}
.vg .grid{display:grid;grid-template-columns:1fr 1fr;gap:4px}.vg .grid button{border:1px solid var(--line);background:#fff;border-radius:6px;padding:4px 7px;font:inherit;font-size:11.5px;cursor:pointer;text-align:left;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.vg .grid button:hover{border-color:#9aa0a8}.vg .grid button.on{background:var(--ink);color:#fff;border-color:var(--ink)}.btn:hover,.seg button:hover{border-color:#9aa0a8}
label.tg{display:flex;gap:8px;align-items:center;padding:2px 0;cursor:pointer}
input[type=range]{width:100%}
.big{display:flex;gap:8px;margin-top:6px}.big div{flex:1;background:#fff;border:1px solid var(--line);border-radius:8px;padding:6px 8px}
.big b{display:block;font-size:19px;font-variant-numeric:tabular-nums}.big span{font-size:10.5px;color:var(--mute)}
#tip{position:fixed;pointer-events:none;background:var(--ink);color:#fff;padding:4px 8px;border-radius:5px;font-size:11.5px;display:none;max-width:340px}
.foot{color:var(--mute);font-size:10.5px;margin-top:14px}
table{width:100%;border-collapse:collapse;font-size:11.5px}td{padding:1px 0}td:last-child{text-align:right;font-variant-numeric:tabular-nums}
.lbl{position:fixed;pointer-events:none;font:700 12px/1 system-ui;letter-spacing:.14em;color:var(--ink);display:none;text-shadow:0 0 6px #fff}
.lbl small{display:block;font-weight:500;letter-spacing:.02em;color:var(--mute);margin-top:4px;font-size:11px}
#card{position:fixed;right:18px;bottom:18px;width:300px;background:#fff;border:1px solid var(--line);border-radius:12px;padding:14px 16px;box-shadow:0 10px 30px rgba(0,0,0,.12);display:none}
#card h3{margin:0 0 8px;font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:var(--mute)}
#card .row{display:flex;justify-content:space-between;padding:3px 0;border-bottom:1px solid #f1efe9;font-variant-numeric:tabular-nums}
#card .row b{font-weight:600}
#busy{position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);color:var(--mute);font-size:12px}
.game #panel,.game #card,.game #hud,.game #spd,.game #cross,.game .lbl,.game #tip,.game #busy{display:none!important}
</style></head><body>
<canvas id="c"></canvas>
<div id="busy">building model...</div>
<div id="panel">
  <h1>UBT Faculty of Architecture &amp; Civil Eng.</h1>
  <div class="sub">Lipjan campus, Kosovo - rebuilt from D. Nila's 2016 thesis - one model, six agents</div>
  <div class="big"><div><b id="nEl"></b><span>elements</span></div><div><b id="n0" style="color:#c2410c"></b><span>issues round 0</span></div><div><b id="nE" style="color:#15803d"></b><span>open now</span></div></div>
  <h2>Views</h2>
  <button class="btn" data-v="ext">1 - Exterior (thesis materials)</button>
  <button class="btn" data-v="street">2 - Main entrance, eye level</button>
  <button class="btn" data-v="cut">3 - Ground floor cut-away</button>
  <button class="btn" data-v="above">4 - Above the ceiling (corridor)</button>
  <button class="btn" data-v="explode">5 - Exploded: structure / MEP / architecture</button>
  <label class="tg" style="display:flex;gap:8px;align-items:center;margin-top:4px">Explode <input type="range" id="exR" min="0" max="1" step="0.02" value="0" style="flex:1"></label>
  <button class="btn" data-v="coord">6 - Coordination colours (all agents)</button>
  <button class="btn" data-v="clash">7 - Round-0 cross-check (red = issue)</button>
  <button class="btn" data-v="walk" style="font-weight:600">8 - Walk inside (first person)</button>
  <h2>Visit</h2>
  <div id="visit"></div>
  <h2>Style</h2>
  <div class="seg" id="sty"><button data-s="real">Realistic</button><button data-s="coord">Agent colours</button></div>
  <h2>Level</h2>
  <div class="seg" id="lv"></div>
  <h2>Agents</h2><div id="ags"></div>
  <h2>Show</h2>
  <label class="tg"><input type="checkbox" id="tSlab" checked> Slabs + roof</label>
  <label class="tg"><input type="checkbox" id="tCeil" checked> Ceilings</label>
  <label class="tg"><input type="checkbox" id="tFac" checked> Facade</label>
  <label class="tg"><input type="checkbox" id="tSite" checked> Site, ground + trees</label>
  <label class="tg"><input type="checkbox" id="tIss"> Round-0 issues</label>
  <h2>Quantities</h2><table id="qt"></table>
  <div class="foot">Architecture, levels &amp; structure: thesis (p16-25). Facade panel texture: the thesis's own material photo (p25). MEP: designed here, concept level. Not for construction.<br>Drag = orbit, right-drag = pan, wheel = zoom, hover = element id.</div>
</div>
<div id="tip"></div>
<div class="lbl" id="lb0">STRUCTURE<small></small></div><div class="lbl" id="lb1">MEP<small></small></div><div class="lbl" id="lb2">ARCHITECTURE<small></small></div>
<div id="card"></div>
<div id="hud" style="position:fixed;left:50%;bottom:16px;transform:translateX(-50%);background:rgba(29,35,43,.82);color:#fff;padding:7px 14px;border-radius:8px;font-size:12px;display:none;white-space:nowrap"></div>
<div id="spd" style="position:fixed;left:50%;bottom:52px;transform:translateX(-50%);background:rgba(29,35,43,.82);color:#fff;padding:4px 6px;border-radius:8px;font-size:12px;display:none;white-space:nowrap;gap:4px;align-items:center">
  <span style="opacity:.7;padding:0 6px">Speed</span>
  <button data-spd="0">1× walk</button><button data-spd="1">2× brisk</button><button data-spd="2">4× jog</button><button data-spd="3">8× fast</button>
</div>
<style>#spd button{background:transparent;color:#fff;border:1px solid rgba(255,255,255,.25);border-radius:6px;padding:3px 8px;font:inherit;cursor:pointer}
#spd button.on{background:#fff;color:#1d232b;border-color:#fff}</style>
<div id="cross" style="position:fixed;left:50%;top:50%;width:6px;height:6px;margin:-3px;border-radius:50%;background:#fff;box-shadow:0 0 0 1px #0006;display:none;pointer-events:none"></div>
<script type="importmap">{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@0.187.0/build/three.module.js","three/addons/":"https://cdn.jsdelivr.net/npm/three@0.187.0/examples/jsm/"}}</script>
<script type="module">
import * as THREE from 'three';
const GAME = /*GAME*/false;   // For My Lashes: the game drives this scene (no viewer UI)
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { mergeGeometries, mergeVertices } from 'three/addons/utils/BufferGeometryUtils.js';
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import * as SkeletonUtils from 'three/addons/utils/SkeletonUtils.js';
const D = __DATA__;
const AG = Object.keys(D.agents);
const CEIL_KINDS = ['light','diffuser','grille','detector','sensor','ap','emergency','sprinkler'];
const DISC = {STRUCT1:0, STRUCT2:0, MEP1:1, MEP2:1, ARCH1:2, ARCH2:2};     // exploded layers (top -> bottom)
const canvas = document.getElementById('c');
const renderer = new THREE.WebGLRenderer({canvas, antialias:true, preserveDrawingBuffer:true});
renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
renderer.toneMapping = THREE.NeutralToneMapping; renderer.toneMappingExposure = 0.82;   // Khronos PBR Neutral: photographic contrast, true colour
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.shadowMap.autoUpdate = false; renderer.shadowMap.needsUpdate = true;   // nothing moves: redraw shadows only when the sun box, the view set-up or the scene changes
const scene = new THREE.Scene();
const SKY = new THREE.Color('#d9e4ee'); scene.background = SKY; scene.fog = new THREE.FogExp2(SKY, 0.0011);   // aerial perspective: ~18 % haze at 400 m, ~70 % at 1 km
let skyTex = null;
const pmrem = new THREE.PMREMGenerator(renderer);
const roomEnv = pmrem.fromScene(new RoomEnvironment(), 0.04).texture; scene.environment = roomEnv; let skyEnv = null;
const camera = new THREE.PerspectiveCamera(38, 1, 0.3, 1500);
const controls = new OrbitControls(camera, canvas); controls.enableDamping = true; controls.maxPolarAngle = Math.PI * 0.495;
const hemi = new THREE.HemisphereLight(0xeaf2fb, 0x8f8a7a, 0.6); scene.add(hemi);
const sun = new THREE.DirectionalLight(0xfff1dc, 2.9);
const SUN = new THREE.Vector3(70, 110, 60).normalize();       // replaced by the HDRI's own sun direction once loaded
let mn=[1e9,1e9], mx=[-1e9,-1e9];
for (const p of D.polys) for (const [x,y] of p.p) { mn=[Math.min(mn[0],x),Math.min(mn[1],y)]; mx=[Math.max(mx[0],x),Math.max(mx[1],y)]; }
const C = new THREE.Vector3((mn[0]+mx[0])/2, 3, -(mn[1]+mx[1])/2);
scene.add(sun, sun.target);
sun.castShadow = true; sun.shadow.mapSize.set(GAME ? 2048 : 4096, GAME ? 2048 : 4096); sun.shadow.bias = -0.0003; sun.shadow.normalBias = 0.025;
function sunFrame(c, half) {       // shadow camera centred on c (whole site from the air, tight box around you when walking)
  renderer.shadowMap.needsUpdate = true;
  sun.target.position.copy(c); sun.position.copy(c).addScaledVector(SUN, 160);
  Object.assign(sun.shadow.camera, {left:-half, right:half, top:half, bottom:-half, near:20, far:340}); sun.shadow.camera.updateProjectionMatrix();
}
sunFrame(C, 95);
// sky: CC0 HDRI (Poly Haven) as background + image-based lighting; the sun light is aimed at the HDRI's sun
new HDRLoader().load('assets/sky.hdr', t => {
  t.mapping = THREE.EquirectangularReflectionMapping;
  const {data, width: w, height: h} = t.image; const f16 = data instanceof Uint16Array;
  const val = i => f16 ? THREE.DataUtils.fromHalfFloat(data[i]) : data[i];
  let best = -1, bi = 0;
  for (let i = 0; i < w * h; i += 3) { const L = val(i*4) + val(i*4+1) + val(i*4+2); if (L > best) { best = L; bi = i; } }
  const row = Math.floor(bi / w), col = bi % w;
  const el = (row < h / 2 ? 0.5 - (row + .5) / h : (row + .5) / h - 0.5) * Math.PI, az = ((col + .5) / w - 0.5) * 2 * Math.PI;
  // rotate the sky so its sun comes from the south-west of the site (lights the entrance facades)
  const want = Math.atan2(60, 70), rotY = az - want;
  scene.backgroundRotation.set(0, rotY, 0); scene.environmentRotation.set(0, rotY, 0);
  SUN.set(Math.cos(el) * Math.cos(want), Math.sin(el), Math.cos(el) * Math.sin(want)).normalize();
  // horizon colour for the haze
  let hr = 0, hg = 0, hb = 0, n = 0; const r0 = Math.floor(h * 0.47);
  for (let x = 0; x < w; x += 4) { const i = (r0 * w + x) * 4; hr += val(i); hg += val(i+1); hb += val(i+2); n++; }
  const hz = new THREE.Color(hr/n, hg/n, hb/n); const m = Math.max(hz.r, hz.g, hz.b); hz.multiplyScalar(0.92 / m);
  scene.fog.color.copy(hz);
  skyTex = t; skyEnv = pmrem.fromEquirectangular(t).texture; scene.environment = skyEnv; scene.environmentIntensity = 0.9;
  hemi.intensity = 0.12; sun.intensity = 3.2; sun.color.set('#fff3e2');
  if (W.on) sunFrame(W.feet, 28); else sunFrame(C, 95);
  apply();
});

// ---------------- materials ----------------
const tl = new THREE.TextureLoader();
// facade panel sheet (tools/make_wood.py v3): 9.6 x 4.8 m, 100 unique 0.48 x 0.96 m panels; UV unit = 2.4 m
const woodT = (f, srgb) => tl.load(f, t => { if (srgb) t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.anisotropy = 8; t.repeat.set(2.4 / 9.6, 2.4 / 4.8); t.needsUpdate = true; });
const wood = woodT('tex_wood_panel.jpg', true), woodBump = woodT('tex_wood_bump.jpg'), woodNor = woodT('tex_wood_nor.jpg'), woodRough = woodT('tex_wood_rough.jpg');
const S = (o) => new THREE.MeshStandardMaterial(o);
// PBR sets (CC0 Poly Haven, colour-calibrated to finishes.py by tools/make_pbr.py). rep = repeats per UV unit.
const TX = {};
function tx(name, kind, rep, srgb) {
  const k = name + kind;
  if (!TX[k]) { const clones = []; TX[k] = tl.load(`assets/${name}_${kind}.jpg`, t => { t.needsUpdate = true; for (const c of clones) c.needsUpdate = true; });
    TX[k].clones = clones; TX[k].wrapS = TX[k].wrapT = THREE.RepeatWrapping; TX[k].anisotropy = 8; if (srgb) TX[k].colorSpace = THREE.SRGBColorSpace; }
  const t = TX[k].clone(); t.repeat.set(rep, rep);
  if (TX[k].image) t.needsUpdate = true; else TX[k].clones.push(t);      // copies must re-upload once the image arrives
  return t;
}
function pbr(name, rep, o = {}, maps = 'anr') {
  const m = {roughness: 1, ...o};
  if (maps.includes('a')) m.map = tx(name, 'alb', rep, true);
  if (maps.includes('n')) { m.normalMap = tx(name, 'nor', rep); m.normalScale = new THREE.Vector2(o.ns ?? 1, o.ns ?? 1); }
  if (maps.includes('r')) m.roughnessMap = tx(name, 'rough', rep);
  delete m.ns; const mm = S(m); mm.userData.tex = name; return mm;
}
const PU = 2.4;
const GLASS_IN = new THREE.MeshPhysicalMaterial({color:'#dfeeee', roughness:.03, metalness:0, transparent:true, opacity:.16, specularIntensity:1, envMapIntensity:1.4, side:THREE.DoubleSide, depthWrite:false});    // facade pieces: 1 UV unit = 2.4 m
function ribs() {          // standing-seam metal sheet ("llamarine", thesis p25): seam every 0.4 m
  const c = document.createElement('canvas'); c.width = 512; c.height = 8; const g = c.getContext('2d');
  g.fillStyle = '#d8dadc'; g.fillRect(0, 0, 512, 8);
  for (let i = 0; i < 6; i++) { const x = i * 512 / 6; g.fillStyle = '#9a9ea3'; g.fillRect(x, 0, 6, 8); g.fillStyle = '#f2f3f4'; g.fillRect(x + 6, 0, 3, 8); }
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace; return t;
}
function gratingTex() {                        // pressed-steel grating, 30 mm mesh over a dark light well; 1 UV unit = 2.4 m
  const c = document.createElement('canvas'); c.width = c.height = 256; const g = c.getContext('2d');
  g.fillStyle = '#0c0d0e'; g.fillRect(0, 0, 256, 256);
  g.fillStyle = '#c9ccd0'; for (let i = 0; i < 8; i++) { g.fillRect(i * 32, 0, 5, 256); g.fillRect(0, i * 32, 256, 3); }
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace;
  t.repeat.set(10, 10); t.anisotropy = 8; return t;
}
const REAL = {
  panel: S({map: wood, normalMap: woodNor, normalScale: new THREE.Vector2(0.9, 0.9), roughnessMap: woodRough, roughness: 1.25, metalness: 0, envMapIntensity: .55}),
  concrete: pbr('concrete', PU / 2.0, {roughness: 1, ns: 0.8, color: '#b9b3a8'}),   // warm fair-faced plinth: reads heavier than the paving
  concrete_fair: pbr('concrete', 1 / 2.0, {roughness: .95, ns: 0.32, color: '#e4e2dc'}),   // columns / beams / footings (box UVs: 1 unit = 1 face)
  glass: location.search.includes('export')           // Blender: true transmission. Browser: clear reflective glass (transmission re-renders the whole scene every frame)
    ? new THREE.MeshPhysicalMaterial({color:'#e9f2f1', roughness:.02, metalness:0, transmission:1, thickness:.012, ior:1.52, specularIntensity:1, envMapIntensity:1.2, side:THREE.DoubleSide})
    : new THREE.MeshPhysicalMaterial({color:'#dfeceb', roughness:.02, metalness:0, transparent:true, opacity:.14, specularIntensity:1, envMapIntensity:1.6, side:THREE.DoubleSide, depthWrite:false}),
  frame: S({color:'#2f3236', roughness:.45, metalness:.6}), steel: S({color:'#5d636a', roughness:.4, metalness:.7}),
  metal: pbr('metal', PU / 2.0, {color:'#ffffff', roughness:.55, metalness:.75, ns: 1.4}), coping: S({color:'#6f757b', roughness:.35, metalness:.8}),
  grating: S({map: gratingTex(), color:'#9aa0a6', roughness:.45, metalness:.8}),
  stone: pbr('floor', PU / 1.6, {roughness: .7, color: '#b8b6b0'}), carpet: pbr('carpet', PU / 1.0, {roughness: 1}), gravel: pbr('gravel', PU / 1.5, {roughness: 1, ns: 1.5}),
  stair: pbr('plaster', PU / 2.0, {roughness: .8, ns: 0.25, color: '#eceae4'}),   // stair body + risers: smooth white
  tread: pbr('oak', PU / 1.2, {roughness: .5, ns: .6}),                            // oak treads and landings
  plaster: pbr('plaster', PU / 1.2, {roughness: .95, ns: 0.18}), lining: pbr('plaster', PU / 1.2, {roughness: .95, ns: 0.18}),   // larger, softer relief: textured, not sandy
  green: (() => {   // living wall (thesis entrance hall): dense mixed foliage, procedural, 1 tile = 1.2 m
    let sd = 777; const R = () => (sd = (sd * 16807) % 2147483647) / 2147483647;
    const draw = (g, w, h, bump) => { g.fillStyle = bump ? '#202020' : '#1f2e17'; g.fillRect(0, 0, w, h);
      for (let i = 0; i < 2600; i++) { const x = R() * w, y = R() * h, r = 7 + R() * 14, a = R() * Math.PI * 2, l = 22 + R() * 30;
        for (const [ox, oy] of [[0,0],[w,0],[-w,0],[0,h],[0,-h]]) { g.save(); g.translate(x + ox, y + oy); g.rotate(a);
          if (bump) { const gr = g.createRadialGradient(0, 0, 0, 0, 0, r); gr.addColorStop(0, '#fff'); gr.addColorStop(1, '#333'); g.fillStyle = gr; }
          else g.fillStyle = `hsl(${85 + R() * 45},${35 + R() * 30}%,${l}%)`;
          g.beginPath(); g.ellipse(0, 0, r, r * .55, 0, 0, Math.PI * 2); g.fill(); g.restore(); } } };
    sd = 777; const map = canvasTex(1024, 1024, (g, w, h) => draw(g, w, h, false));
    sd = 777; const bump = canvasTex(1024, 1024, (g, w, h) => draw(g, w, h, true)); bump.colorSpace = THREE.NoColorSpace;
    map.repeat.set(PU / 1.2, PU / 1.2); bump.repeat.set(PU / 1.2, PU / 1.2);
    return S({map, bumpMap: bump, bumpScale: 3, roughness: .7}); })(),
  glass_in: GLASS_IN, door: pbr('oak', 1 / 1.0, {roughness: .55, ns: .5}), exit: S({color:'#1f9d55', emissive:'#22c55e', emissiveIntensity:1.4, roughness:.4}),
  sanitary: new THREE.MeshPhysicalMaterial({color:'#f7f7f5', roughness:.12, clearcoat:.8, clearcoatRoughness:.06}), furniture: S({color:'#d7c3a2', roughness:.75}), seat: S({color:'#9b3b33', roughness:.8}),
  counter: S({color:'#e9e6df', roughness:.5}), timber_dark: S({color:'#6b4f39', roughness:.7}),
  galv: S({color:'#c5cad0', roughness:.35, metalness:.8}), light: S({color:'#fffbe8', emissive:'#fff6e0', emissiveIntensity:2.2}),
  equip: S({color:'#cbd2da', roughness:.6, metalness:.3}),
  grille: S({color:'#f1f1ef', roughness:.45, metalness:.2}), radiator: S({color:'#f3f3f1', roughness:.4, metalness:.1}),
  slab: pbr('concrete', 1 / 2.0, {roughness: 1}), ceiling: S({color:'#f3f2ee', roughness:.95, side:THREE.DoubleSide}),
};
function canvasTex(w, h, draw, rep = 1) { const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t; }
// 600 x 600 mineral-fibre ceiling grid (white T-bar)
const ceilTex = canvasTex(256, 256, (g, w, h) => { g.fillStyle = '#f4f3ef'; g.fillRect(0, 0, w, h);
  for (let i = 0; i < 2500; i++) { g.fillStyle = `rgba(0,0,0,${Math.random()*0.05})`; g.fillRect(Math.random()*w, Math.random()*h, 2, 2); }
  g.fillStyle = '#d9d8d3'; g.fillRect(0, 0, w, 5); g.fillRect(0, 0, 5, h); });
// patterned feature wall (blue-grey geometric, as in the UBT classroom photo)
const featTex = canvasTex(256, 256, (g, w, h) => { g.fillStyle = '#e9eef4'; g.fillRect(0, 0, w, h); g.strokeStyle = '#4a6f9c'; g.lineWidth = 5;
  for (let y = -64; y <= h + 64; y += 64) for (let x = -64; x <= w + 64; x += 64) { const o = ((y / 64) % 2) * 32;
    g.beginPath(); g.moveTo(x + o, y); g.lineTo(x + o + 32, y + 32); g.lineTo(x + o, y + 64); g.lineTo(x + o - 32, y + 32); g.closePath(); g.stroke(); }
  g.strokeStyle = '#8fa9c6'; g.lineWidth = 2; for (let x = 0; x <= w; x += 32) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, h); g.stroke(); } });
// what the services really look like on site (the code colours stay in the Coordination style)
const SYS_REAL = {
  '#2f5bff': REAL.galv, '#8a4dff': REAL.galv,                                              // supply / extract: galvanised spiral + rectangular
  '#00a5d6': S({color:'#b8734a', roughness:.32, metalness:.95}),                          // cold water: copper
  '#e23d3d': S({color:'#ecebe6', roughness:.85, metalness:0}),                            // hot water: white PIR lagging
  '#e8590c': S({color:'#d3d6d9', roughness:.38, metalness:.75}),                          // heating: foil-faced insulation
  '#7a5230': S({color:'#3a3d41', roughness:.6, metalness:0}),                             // drainage: dark grey uPVC
  '#d0122f': S({color:'#a3241c', roughness:.42, metalness:.35}),                          // sprinkler: red-painted steel (real)
  '#0f8b7d': S({color:'#b9bec4', roughness:.4, metalness:.7}),                            // power: galvanised cable tray
  '#d9a300': S({color:'#b9bec4', roughness:.4, metalness:.7}),                            // data: galvanised basket tray
};
const PIPE_GEO = new THREE.CylinderGeometry(.5, .5, 1, 14);
const qA = new THREE.Quaternion(), qZ = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0,0,1), Math.PI / 2),
      qX = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1,0,0), Math.PI / 2);
const COORD = {};
const coordMat = c => COORD[c] || (COORD[c] = S({color:c, roughness:.75}));
const glassC = new THREE.MeshStandardMaterial({color:'#8fd0ec', transparent:true, opacity:.45, depthWrite:false});

const layers = [];   // {obj, owner, level, kind, real, coord}
const add = (obj, owner, level, kind, real, coord, extra={}) => { obj.userData.owner = owner; scene.add(obj); layers.push({obj, owner, level, kind, real, coord, ...extra}); return obj; };
const box = new THREE.BoxGeometry(1,1,1);
const m4 = new THREE.Matrix4(), qq = new THREE.Quaternion(), up = new THREE.Vector3(0,1,0), V3 = (x,y,z) => new THREE.Vector3(x,y,z);

// ---- instanced model elements ----
for (const g of D.groups) {
  const [owner, level, col, type, rk] = g.k.split('|');
  const sysCol = rk === 'sys';
  const rm = sysCol ? (SYS_REAL[col] || REAL.galv) : (REAL[rk] || REAL.equip);
  const cm = ['glazing','opening','sleeve'].includes(type) ? glassC : coordMat(col);
  if (['plaster','concrete_fair','glass','green'].includes(rk)) {
    const mesh = new THREE.Mesh(mergeGeometries(g.m.map(a => pieceGeo([a[0],a[1],a[2],a[3],a[4],a[5],a[6],0])), false), rk === 'glass' ? GLASS_IN : rm);
    mesh.castShadow = rk !== 'glass'; mesh.receiveShadow = true; mesh.userData.ids = g.ids.length === 1 ? g.ids : [g.ids[0]];
    add(mesh, owner, level, type, rm, cm); continue;
  }
  const round = ['pipe','sprinkler','hanger'].includes(type);               // pipes are round, not boxes
  const im = new THREE.InstancedMesh(round ? PIPE_GEO : box, rm, g.m.length);
  g.m.forEach((a, i) => { qq.setFromAxisAngle(up, a[6]);
    if (round) { const [sx, sy, sz] = [a[3], a[4], a[5]].map(v => Math.max(v, .012));   // zero-size pipe -> NaN normals -> black frame
      if (sy >= sx && sy >= sz) m4.compose(V3(a[0],a[1],a[2]), qq, V3(sx, sy, sz));
      else if (sx >= sz) m4.compose(V3(a[0],a[1],a[2]), qA.copy(qq).multiply(qZ), V3(sy, sx, sz));
      else m4.compose(V3(a[0],a[1],a[2]), qA.copy(qq).multiply(qX), V3(sx, sz, sy)); }
    else m4.compose(V3(a[0],a[1],a[2]), qq, V3(Math.max(a[3], .002), Math.max(a[4], .002), Math.max(a[5], .002)));
    im.setMatrixAt(i, m4); });
  im.castShadow = !['light','sprinkler','hanger','sensor','detector'].includes(type); im.receiveShadow = true;
  im.userData.ids = g.ids;
  add(im, owner, level, type, rm, cm);
}
// ---- facade / stairs / roof / site pieces: merged, world-scaled UVs (panel texture 2.4 x 2.4 m) ----
function pieceGeo(a) {
  const [x,y,z,sx,sy,sz,rot,off] = a;
  const g = new THREE.BoxGeometry(sx, sy, sz);
  const uv = g.attributes.uv, T = 2.4;
  const dims = [[sz,sy],[sz,sy],[sx,sz],[sx,sz],[sx,sy],[sx,sy]];
  for (let f = 0; f < 6; f++) for (let k = 0; k < 4; k++) {
    const i = f*4 + k; const [w,h] = dims[f];
    uv.setXY(i, uv.getX(i) * w / T + (f >= 4 ? off / T : 0), uv.getY(i) * h / T + (y - sy/2) / T);
  }
  qq.setFromAxisAngle(up, rot); m4.compose(V3(x,y,z), qq, V3(1,1,1)); g.applyMatrix4(m4);
  return g;
}
{ // sloped stair handrails (steel tube on brackets)
  const gs = [];
  for (const [x0, y0, z0, x1, y1, z1] of D.rails || []) { const a = V3(x0, y0, z0), b = V3(x1, y1, z1), L = a.distanceTo(b);
    const g = new THREE.CylinderGeometry(0.022, 0.022, L, 10); g.rotateX(Math.PI / 2); g.lookAt(b.clone().sub(a)); g.translate((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2); gs.push(g); }
  if (gs.length) { const m = new THREE.Mesh(mergeGeometries(gs), REAL.steel); m.castShadow = true; m.userData = {ids: ['stair handrail']}; scene.add(m); }
}
for (const p of D.pieces) {
  const [mat, level, owner] = p.k.split('|');
  const geo = mergeGeometries(p.m.map(pieceGeo), false);
  const mesh = new THREE.Mesh(geo, REAL[mat] || REAL.equip);
  mesh.castShadow = !mat.startsWith('glass'); mesh.receiveShadow = true;
  mesh.userData.ids = [p.ids[0] || mat];
  const cm = mat.startsWith('glass') ? glassC : coordMat(mat === 'stair' ? '#9ca3af' : D.agents.ARCH1.color);
  add(mesh, owner, level, 'facade', mesh.material, cm, {stair: mat === 'stair' || mat === 'tread', floor: ['stair','tread','stone','gravel','carpet'].includes(mat), fac: !['stair','tread','carpet'].includes(mat), site: ['stone','gravel'].includes(mat) || (mat === 'metal' && p.ids[0] && p.ids[0].startsWith('external'))});
}
// ---- slabs + ceilings ----
function shape(pts, holes) {
  const s = new THREE.Shape(pts.map(([x,y]) => new THREE.Vector2(x, y)));
  for (const h of holes || []) s.holes.push(new THREE.Path(h.map(([x,y]) => new THREE.Vector2(x, y))));
  return s;
}
const ROOF_GRAVEL = pbr('gravel', 1 / 1.4, {color:'#9a9893', roughness:1, ns:1.2});
for (const p of D.polys) {
  const geo = new THREE.ExtrudeGeometry(shape(p.p, p.h), {depth: Math.max(p.z1 - p.z0, 0.02), bevelEnabled: false});
  geo.rotateX(-Math.PI/2); geo.translate(0, p.z0, 0);
  const ceil = p.t === 'ceiling';
  let mat = REAL.slab;
  if (p.t === 'slab' && p.l === 'L2') mat = ROOF_GRAVEL;
  if (p.t === 'bulkhead') mat = REAL.plaster;                 // plasterboard closing the void over a ceiling that stops at a stair      // top slab = the flat roof: grey gravel ballast on the membrane
  if (ceil) { const t = ceilTex.clone(); t.needsUpdate = true; t.repeat.set(1/0.6, 1/0.6); t.rotation = -p.a;
              const n = tx('ceiling', 'nor', 1 / 0.6); n.rotation = -p.a;
              mat = S({map: t, normalMap: n, normalScale: new THREE.Vector2(.6, .6), roughness:.95, side:THREE.DoubleSide}); }
  const mesh = new THREE.Mesh(geo, mat);
  mesh.castShadow = !ceil; mesh.receiveShadow = true;
  mesh.userData.ids = [p.id + ' ' + p.t];
  add(mesh, p.o, p.l, p.t, mesh.material, ceil ? coordMat('#efe6d8') : coordMat('#c4c9d1'));
}
// ---- room floors (epoxy) ----
for (const r of D.rooms) {
  const geo = new THREE.ShapeGeometry(shape(r.p, r.h || [])); geo.rotateX(-Math.PI/2); geo.translate(0, r.z + 0.012, 0);
  const lin = c => c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  const amph = r.f === '#4b4f55';
  const base = amph ? [78, 82, 88] : [196, 196, 192], tc = new THREE.Color(r.f);   // tc is linear already
  const tint = new THREE.Color(tc.r / lin(base[0]/255), tc.g / lin(base[1]/255), tc.b / lin(base[2]/255));
  const fm = amph ? pbr('carpet', 1 / 1.0, {roughness: 1}) : pbr('floor', 1 / 1.6, {roughness: .55, ns: .5});
  fm.color.copy(tint); fm.side = THREE.DoubleSide;
  const mesh = new THREE.Mesh(geo, fm);
  mesh.receiveShadow = true; mesh.userData.ids = [r.n + ' - ' + r.a + ' m²'];
  add(mesh, 'ARCH1', r.l, 'room', mesh.material, S({color: r.c, roughness:.9}));
}
// ---- furniture: real parts (finishes.py), instanced per colour ----
const FM = {};
const fmat = c => FM[c] || (FM[c] =
  c === '#cfa36f' ? pbr('oak', 1 / 1.0, {roughness: .5, ns: .4}) :                         // beech veneer tops [U]
  c === '#9b2a2a' ? pbr('fabric', 1 / 0.25, {roughness: 1, ns: .8}) :                     // red upholstery [U]
  S({color: c, roughness: ['#111214','#1a1b1d'].includes(c) ? .3 : ['#fafbfb','#fbfbfb','#f1f1ef','#f4f4f2','#ecebe6'].includes(c) ? .38 : (c === '#d9dcdf' || c === '#c8ccd0' ? .3 : .55),
       metalness: (c === '#d9dcdf' || c === '#c8ccd0' || c === '#b9bec4') ? .75 : 0}));
const booksMat = S({color:'#ffffff', roughness:.7});
const rbox = new RoundedBoxGeometry(1, 1, 1, 2, 0.08);       // softened edges (relative), like real furniture
// ---- detailed furniture models (real-world sizes, metres). Local frame: user faces -Z, +X = right, +Y = up ----
const steel = S({color:'#2a2c2f', roughness:.32, metalness:.85}), chrome = S({color:'#d6d9dd', roughness:.12, metalness:1});
const blackPlastic = S({color:'#141517', roughness:.38});
function tube(a, b, r, seg = 10) {      // cylinder from point a to point b
  const d = new THREE.Vector3().subVectors(b, a), g = new THREE.CylinderGeometry(r, r, d.length(), seg);
  g.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(up, d.clone().normalize())); g.translate((a.x+b.x)/2, (a.y+b.y)/2, (a.z+b.z)/2); return g;
}
function rrect(w, d, r) { const s = new THREE.Shape(), x = -w/2, y = -d/2;
  s.moveTo(x + r, y); s.lineTo(x + w - r, y); s.quadraticCurveTo(x + w, y, x + w, y + r); s.lineTo(x + w, y + d - r);
  s.quadraticCurveTo(x + w, y + d, x + w - r, y + d); s.lineTo(x + r, y + d); s.quadraticCurveTo(x, y + d, x, y + d - r);
  s.lineTo(x, y + r); s.quadraticCurveTo(x, y, x + r, y); return s; }
function slabXZ(w, d, t, r, y) { const g = new THREE.ExtrudeGeometry(rrect(w, d, r), {depth: t, bevelEnabled: true, bevelThickness: .005, bevelSize: .006, bevelSegments: 2, curveSegments: 6});
  g.rotateX(-Math.PI / 2); g.translate(0, y, 0); return g; }
function shellBack(R, ang, h, y0, zc) {      // curved polypropylene back: annulus sector extruded upward
  const s = new THREE.Shape(), n = 14;
  for (let i = 0; i <= n; i++) { const a = -ang + 2 * ang * i / n; (i ? s.lineTo : s.moveTo).call(s, R * Math.sin(a), -R * Math.cos(a)); }
  for (let i = n; i >= 0; i--) { const a = -ang + 2 * ang * i / n; s.lineTo((R + .011) * Math.sin(a), -(R + .011) * Math.cos(a)); }
  const g = new THREE.ExtrudeGeometry(s, {depth: h, bevelEnabled: true, bevelThickness: .004, bevelSize: .004, bevelSegments: 2});
  g.rotateX(-Math.PI / 2); g.translate(0, y0, zc); return g; }
// ---- computer kit textures: keycap legends + four screen states (no brand marks) ----
const vent0 = S({color:'#050506', roughness:.8});
const KEYS = (() => {                      // 104-key ISO/ANSI-style layout in key units (1 u = 19 mm)
  const out = [], Z = [-.052, -.027, -.008, .011, .030, .049];
  const row = (r, list, x = 0) => { for (const [l, w] of list) { if (l !== null) out.push({l, w, h: 1, x, z: Z[r]}); x += w; } };
  const F = n => [...Array(4)].map((_, i) => ['F' + (n + i), 1]);
  row(0, [['Esc', 1], [null, 1], ...F(1), [null, .5], ...F(5), [null, .5], ...F(9), [null, .25], ['PrtSc', 1], ['ScrLk', 1], ['Pause', 1]]);
  row(1, [...'`1234567890-='.split('').map(c => [c, 1]), ['Backspace', 2], [null, .25], ['Ins', 1], ['Home', 1], ['PgUp', 1], [null, .25], ['Num', 1], ['/', 1], ['*', 1], ['-', 1]]);
  row(2, [['Tab', 1.5], ...'QWERTYUIOP[]'.split('').map(c => [c, 1]), ['\\', 1.5], [null, .25], ['Del', 1], ['End', 1], ['PgDn', 1], [null, .25], ['7', 1], ['8', 1], ['9', 1]]);
  row(3, [['Caps', 1.75], ...'ASDFGHJKL;\''.split('').map(c => [c, 1]), ['Enter', 2.25], [null, 3.5], ['4', 1], ['5', 1], ['6', 1]]);
  row(4, [['Shift', 2.25], ...'ZXCVBNM,./'.split('').map(c => [c, 1]), ['Shift', 2.75], [null, 1.25], ['↑', 1], [null, 1.25], ['1', 1], ['2', 1], ['3', 1]]);
  row(5, [['Ctrl', 1.25], ['⊞', 1.25], ['Alt', 1.25], ['', 6.25], ['Alt', 1.25], ['Fn', 1.25], ['≡', 1.25], ['Ctrl', 1.25], [null, .25], ['←', 1], ['↓', 1], ['→', 1], [null, .25], ['0', 2], ['.', 1]]);
  out.push({l: '+', w: 1, h: 2, x: 21.5, z: Z[2]}, {l: 'Enter', w: 1, h: 2, x: 21.5, z: Z[4]});
  return out; })();
const KEYCAP = S({roughness:.55, map: canvasTex(2048, 576, (g, w, h) => {
  g.fillStyle = '#1b1c1f'; g.fillRect(0, 0, w, h);
  const sx = w / (22.5 * .019), sz = h / .12;
  g.fillStyle = '#d4d6d9'; g.textAlign = 'center'; g.textBaseline = 'middle';
  for (const k of KEYS) {
    const cx = (k.x + k.w / 2) * .019 * sx, cz = (k.z + (k.h - 1) * .019 / 2 + .060) * sz, big = k.l.length === 1;
    g.font = (big ? 'bold 34px' : '600 19px') + ' Arial, sans-serif';
    big ? g.fillText(k.l, cx - k.w * .019 * sx * .22, cz - 12) : g.fillText(k.l, cx, cz);
  }
  g.fillStyle = '#c8ffd0'; for (let i = 0; i < 3; i++) g.fillRect(w - 230 + i * 60, 40, 14, 5);    // lock LEDs
})});
KEYCAP.map.wrapS = KEYCAP.map.wrapT = THREE.ClampToEdgeWrapping;
const scrTex = draw => canvasTex(1024, 576, (g, w, h) => { draw(g, w, h);
  g.fillStyle = 'rgba(18,20,26,.92)'; g.fillRect(0, h - 30, w, 30);                       // taskbar
  for (let i = 0; i < 7; i++) { g.fillStyle = ['#e9edf2','#3b82f6','#f59e0b','#10b981','#ef4444','#a78bfa','#94a3b8'][i]; g.fillRect(w / 2 - 105 + i * 30, h - 23, 16, 16); }
  g.fillStyle = '#e5e7eb'; g.font = '13px Arial'; g.textAlign = 'right'; g.fillText('10:42', w - 14, h - 11); });
const wall = (g, w, h) => { const gr = g.createLinearGradient(0, 0, w, h); gr.addColorStop(0, '#0b1f44'); gr.addColorStop(.55, '#1f5fae'); gr.addColorStop(1, '#79b4f0');
  g.fillStyle = gr; g.fillRect(0, 0, w, h); g.globalAlpha = .25;
  for (let i = 0; i < 6; i++) { g.strokeStyle = '#cfe4ff'; g.lineWidth = 30 - i * 4; g.beginPath(); g.moveTo(0, h * .9 - i * 40); g.bezierCurveTo(w * .3, h * .4 - i * 30, w * .6, h * 1.0 - i * 50, w, h * .35 - i * 20); g.stroke(); }
  g.globalAlpha = 1; };
const SCREEN_DRAW = [
  (g, w, h) => { wall(g, w, h); g.fillStyle = '#20242b'; g.fillRect(60, 30, 880, 480);           // CAD: floor plan on a dark model space
    g.fillStyle = '#2f343d'; g.fillRect(60, 30, 880, 34); g.fillRect(60, 64, 120, 446);
    for (let i = 0; i < 14; i++) { g.fillStyle = '#4b5361'; g.fillRect(70 + i * 30, 38, 20, 18); g.fillRect(72, 74 + i * 30, 100, 18); }
    g.strokeStyle = '#e6e6e6'; g.lineWidth = 3; g.strokeRect(240, 110, 620, 340);
    g.lineWidth = 2; for (const [x0, y0, x1, y1] of [[240,250,520,250],[520,110,520,450],[680,110,680,330],[520,330,860,330],[380,250,380,450]]) { g.beginPath(); g.moveTo(x0, y0); g.lineTo(x1, y1); g.stroke(); }
    g.strokeStyle = '#38bdf8'; g.setLineDash([6, 5]); g.strokeRect(250, 120, 260, 120); g.setLineDash([]);
    g.strokeStyle = '#facc15'; g.beginPath(); g.arc(520, 290, 32, -Math.PI / 2, 0); g.stroke();
    g.fillStyle = '#9ca3af'; g.font = '12px Arial'; g.fillText('PLAN  1:100', 250, 470); },
  (g, w, h) => { wall(g, w, h); for (let i = 0; i < 5; i++) { g.fillStyle = 'rgba(255,255,255,.85)'; g.fillRect(22, 24 + i * 78, 40, 40); } },
  (g, w, h) => { wall(g, w, h); g.fillStyle = '#f8fafc'; g.fillRect(40, 20, 940, 500);           // browser: course page
    g.fillStyle = '#e2e8f0'; g.fillRect(40, 20, 940, 46); g.fillStyle = '#fff'; g.fillRect(200, 30, 560, 26);
    g.fillStyle = '#16325c'; g.fillRect(40, 66, 940, 70); g.fillStyle = '#fff'; g.font = 'bold 26px Arial'; g.fillText('Faculty of Architecture', 70, 110);
    g.fillStyle = '#cbd5e1'; g.fillRect(70, 160, 360, 220);
    for (let i = 0; i < 12; i++) { g.fillStyle = i % 4 ? '#94a3b8' : '#334155'; g.fillRect(460, 165 + i * 26, 300 + (i * 53) % 180, 9); } },
  null];
const SCREENS = SCREEN_DRAW.map(d => d ? new THREE.MeshPhysicalMaterial({color:'#000', emissive:'#fff', emissiveMap: scrTex(d), emissiveIntensity:.62, roughness:.06, clearcoat:.5, clearcoatRoughness:.05})
                                        : new THREE.MeshPhysicalMaterial({color:'#06080b', roughness:.05, clearcoat:1, clearcoatRoughness:.03}));   // switched off: glossy black
const MODELS = {};
function model(name, col) {
  const key = name + (col || ''); if (MODELS[key]) return MODELS[key];
  const P = (geos, mat) => ({geo: mergeGeometries(geos.map(g => g.index ? g.toNonIndexed() : g), false), mat});
  const shell = S({color: col || '#1c1d1f', roughness: .42});
  let parts;
  if (name.startsWith('chair')) {          // UBT classroom chair: black PP shell on 4 steel legs [U]
    const sh = [slabXZ(.44, .42, .012, .07, .438), shellBack(.62, .34, .30, .56, -.41)];
    const lg = [];
    for (const [x, z] of [[-.19, -.17], [.19, -.17], [-.19, .17], [.19, .17]]) lg.push(tube(V3(x * 1.1, 0, z * 1.12), V3(x, .44, z), .011));
    for (const x of [-.17, .17]) lg.push(tube(V3(x, .44, .17), V3(x, .62, .205), .010));
    lg.push(tube(V3(-.19, .40, -.15), V3(.19, .40, -.15), .009), tube(V3(-.19, .40, .15), V3(.19, .40, .15), .009));
    parts = [P(sh, shell), P(lg, steel)];
    if (name !== 'chair') { const rot = name.endsWith('R') ? Math.PI / 2 : -Math.PI / 2; for (const q of parts) q.geo.rotateY(rot); }
  } else if (name === 'stool') {           // studio stool: round seat, gas lift, chrome base + foot ring [U]
    const seat = new THREE.CylinderGeometry(.17, .165, .045, 28); seat.translate(0, .64, 0);
    const ring = new THREE.TorusGeometry(.17, .008, 8, 32); ring.rotateX(Math.PI / 2); ring.translate(0, .30, 0);
    const base = new THREE.CylinderGeometry(.2, .21, .018, 32); base.translate(0, .009, 0);
    const col_ = new THREE.CylinderGeometry(.022, .022, .56, 14); col_.translate(0, .33, 0);
    const cover = new THREE.CylinderGeometry(.034, .034, .2, 14); cover.translate(0, .18, 0);
    parts = [P([seat], shell), P([ring, base, col_], chrome), P([cover], blackPlastic)];
  } else if (name === 'monitor') {         // 23.8" IPS office monitor, Dell P2422H class: 538 x 166 x 365-495 mm [U]
    const dark = S({color:'#232528', roughness:.45, metalness:.15}), vent = S({color:'#08090a', roughness:.8});
    const base = slabXZ(.205, .160, .010, .035, .0);                                          // flat rectangular foot
    const cs = new THREE.Shape(); cs.moveTo(-.032, 0); cs.lineTo(.032, 0); cs.lineTo(.030, .33); cs.lineTo(-.030, .33); cs.lineTo(-.032, 0);
    const hole = new THREE.Path(); hole.absellipse(0, .085, .016, .028, 0, Math.PI * 2, false); cs.holes.push(hole);   // cable-management hole
    const col_ = new THREE.ExtrudeGeometry(cs, {depth: .022, bevelEnabled: true, bevelThickness: .003, bevelSize: .003, bevelSegments: 2, curveSegments: 16});
    col_.translate(0, .012, -.050);
    const panel = new RoundedBoxGeometry(.538, .322, .012, 3, .003); panel.translate(0, .330, .035);   // 6 mm side/top bezels
    const hump = new RoundedBoxGeometry(.380, .230, .032, 4, .012); hump.translate(0, .318, .016);     // electronics housing
    const vesa = new RoundedBoxGeometry(.11, .11, .012, 2, .004); vesa.translate(0, .330, -.004);
    const ribs = []; for (let i = 0; i < 9; i++) { const r = new THREE.BoxGeometry(.24, .0035, .003); r.translate(0, .405 + i * .0075, -.0005 + i * .0002); ribs.push(r); }
    const logo = new THREE.CircleGeometry(.006, 20); logo.translate(0, .1765, .0412);
    const led = new THREE.BoxGeometry(.003, .0015, .001); led.translate(.250, .1725, .0412);
    const scr = new THREE.PlaneGeometry(.527, .2965); scr.translate(0, .3355, .0413);          // 16:9 active area, 17 mm chin
    parts = [P([base, col_, panel, hump, vesa], dark), P(ribs, vent), P([logo], chrome),
             P([led], S({color:'#fff', emissive:'#dfe8ff', emissiveIntensity:1.5})),
             {geo: scr, mat: SCREENS[0], variants: SCREENS}];
  } else if (name === 'keyboard') {        // full-size membrane keyboard + mouse, KB216 / MS116 class [U]
    const body = S({color:'#121315', roughness:.5});
    const KD = .135, yF = .012, yB = .024;                                                    // wedge: 12 mm front, 24 mm back
    const ks = new THREE.Shape(); ks.moveTo(-KD/2, 0); ks.lineTo(KD/2, 0); ks.lineTo(KD/2, yB); ks.lineTo(-KD/2, yF); ks.lineTo(-KD/2, 0);
    const kb = new THREE.ExtrudeGeometry(ks, {depth: .438, bevelEnabled: true, bevelThickness: .002, bevelSize: .002, bevelSegments: 2});
    kb.rotateY(Math.PI / 2); kb.translate(-.219, 0, 0);                    // shape x -> world -z: front (user, +z) is the low edge
    const ytop = z => yF + (yB - yF) * (KD/2 - z) / KD;
    const U = .019, X0 = -.2138, caps = [];
    const capUV = (g, x0, x1, z0, z1) => { const uv = g.attributes.uv, pos = g.attributes.position, nor = g.attributes.normal;
      for (let i = 0; i < uv.count; i++) { if (nor.getY(i) > .5) uv.setXY(i, (pos.getX(i) - X0) / (22.5 * U), 1 - (pos.getZ(i) + .060) / .12); else uv.setXY(i, .001, .999); } };
    for (const k of KEYS) {
      const w = k.w * U - .0035, d = k.h * U - .0035, x = X0 + (k.x + k.w / 2) * U, z = k.z + (k.h - 1) * U / 2;
      const g = new THREE.BoxGeometry(w, .008, d); g.translate(x, ytop(z) + .003, z); capUV(g); caps.push(g);
    }
    const mouse = new THREE.SphereGeometry(1, 36, 18, 0, Math.PI * 2, 0, Math.PI / 2), mp = mouse.attributes.position;
    for (let i = 0; i < mp.count; i++) { const zz = mp.getZ(i); mp.setXYZ(i, mp.getX(i) * .0305 * (1 - .12 * Math.max(0, -zz)), mp.getY(i) * .036 * (.82 + .18 * (zz * .5 + .5)), zz * .0565); }
    mouse.computeVertexNormals(); mouse.translate(.285, .001, 0);
    const seam = new THREE.BoxGeometry(.0012, .003, .046); seam.translate(.285, .0335, -.028);
    const wheel = new THREE.CylinderGeometry(.0085, .0085, .0065, 20); wheel.rotateZ(Math.PI / 2); wheel.translate(.285, .031, -.026);
    parts = [P([kb], body), {geo: mergeGeometries(caps.map(g => g.toNonIndexed()), false), mat: KEYCAP}, P([mouse], S({color:'#17181a', roughness:.35})),
             P([seam], vent0), P([wheel], S({color:'#3a3c40', roughness:.9}))];
  } else if (name === 'laptop') {          // 14" laptop, open ~110 deg, screen toward the user (+z) [U]
    const alu = S({color:'#b9bcc0', roughness:.32, metalness:.85}), deck = S({color:'#2a2c2f', roughness:.55});
    const base = new RoundedBoxGeometry(.322, .015, .222, 3, .004); base.translate(0, .0075, 0);
    const keys = new THREE.BoxGeometry(.28, .002, .11); keys.translate(0, .0155, -.028);
    const pad = new THREE.BoxGeometry(.11, .0012, .068); pad.translate(0, .0152, .065);
    const lid = new RoundedBoxGeometry(.322, .214, .006, 3, .003); lid.translate(0, .107, 0);
    const scr = new THREE.PlaneGeometry(.3, .188); scr.translate(0, .110, .0032);
    for (const g of [lid, scr]) { g.rotateX(-.33); g.translate(0, .015, -.108); }
    parts = [P([base, lid], alu), P([keys, pad], deck), {geo: scr, mat: SCREENS[(+col || 0) % SCREENS.length]}];
  } else if (name === 'mug') {             // 300 ml ceramic mug
    const ceramic = S({color: col || '#f4f2ee', roughness:.18, metalness:0});
    const body = new THREE.CylinderGeometry(.041, .038, .095, 28, 1, true); body.translate(0, .0475, 0);
    const inner = new THREE.CylinderGeometry(.037, .035, .09, 28, 1, true); inner.scale(-1, 1, 1); inner.translate(0, .05, 0);
    const bottom = new THREE.CircleGeometry(.038, 28); bottom.rotateX(-Math.PI / 2); bottom.translate(0, .001, 0);
    const rim = new THREE.TorusGeometry(.039, .0022, 6, 28); rim.rotateX(Math.PI / 2); rim.translate(0, .095, 0);
    const handle = new THREE.TorusGeometry(.024, .0055, 8, 20, Math.PI); handle.rotateZ(-Math.PI / 2); handle.translate(.041, .05, 0);
    const coffee = new THREE.CircleGeometry(.036, 24); coffee.rotateX(-Math.PI / 2); coffee.translate(0, .07, 0);
    parts = [P([body, inner, bottom, rim, handle], ceramic), P([coffee], S({color:'#2b1a10', roughness:.08}))];
  } else if (name === 'bottle') {          // 750 ml steel water bottle, coloured powder coat
    const coat = S({color: col || '#2f6db5', roughness:.38, metalness:.35});
    const body = new THREE.CylinderGeometry(.036, .036, .2, 28); body.translate(0, .1, 0);
    const neck = new THREE.CylinderGeometry(.024, .036, .03, 28); neck.translate(0, .215, 0);
    const cap = new THREE.CylinderGeometry(.026, .026, .035, 24); cap.translate(0, .247, 0);
    const loop = new THREE.TorusGeometry(.014, .003, 6, 16); loop.translate(0, .272, 0);
    parts = [P([body, neck], coat), P([cap, loop], S({color:'#1b1c1e', roughness:.5}))];
  } else if (name === 'pencup') {          // mesh pen pot with pencils, a pen and a scale rule
    const pot = new THREE.CylinderGeometry(.04, .036, .1, 24, 1, true); pot.translate(0, .05, 0);
    const base = new THREE.CircleGeometry(.036, 24); base.rotateX(-Math.PI / 2); base.translate(0, .002, 0);
    const pens = [], cols = ['#e2b33c', '#2a2a2a', '#c0392b', '#2e5c9a', '#3f7a4f', '#eeeeee'];
    for (let i = 0; i < 6; i++) { const a = i * 1.05, r = .016; const g = new THREE.CylinderGeometry(.0042, .0042, .17, 6);
      g.rotateZ(.1 * Math.cos(a)); g.rotateX(.1 * Math.sin(a)); g.translate(Math.cos(a) * r, .095, Math.sin(a) * r); pens.push([g, cols[i]]); }
    parts = [P([pot, base], S({color:'#2b2d30', roughness:.6, metalness:.6, side:THREE.DoubleSide}))].concat(pens.map(([g, c]) => P([g], S({color:c, roughness:.5}))));
  } else if (name === 'lamp') {            // architect's desk lamp: weighted base, two arms, shade + warm LED
    const blk = S({color:'#1e1f21', roughness:.35, metalness:.5});
    const base = new THREE.CylinderGeometry(.075, .08, .02, 28); base.translate(0, .01, 0);
    const a1 = tube(V3(0, .02, 0), V3(0, .32, -.08), .007), a2 = tube(V3(0, .32, -.08), V3(0, .40, .16), .007);
    const shade = new THREE.ConeGeometry(.065, .11, 28, 1, true); shade.translate(0, -.055, 0); shade.rotateX(.45); shade.translate(0, .40, .17);
    const bulb = new THREE.CircleGeometry(.05, 24); bulb.rotateX(Math.PI / 2 + .45); bulb.translate(0, .345, .195);
    parts = [P([base, a1, a2, shade], S({color:'#1e1f21', roughness:.35, metalness:.5, side:THREE.DoubleSide})),
             P([bulb], S({color:'#fff6e4', emissive:'#ffe9c4', emissiveIntensity:3}))];
  } else if (name === 'plant' || name === 'floorplant') {   // snake plant in a matt pot: upright, believable from any side
    const big = name === 'floorplant', k = big ? 2.6 : 1;
    const pot = new THREE.CylinderGeometry(.075 * k, .058 * k, .12 * k, 28); pot.translate(0, .06 * k, 0);
    const soil = new THREE.CircleGeometry(.071 * k, 24); soil.rotateX(-Math.PI / 2); soil.translate(0, .112 * k, 0);
    const leaves = []; let seed = 7;
    const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    for (let i = 0; i < (big ? 16 : 9); i++) {
      const h = (.16 + rnd() * .16) * k * (big ? 1.2 : 1), w = (.022 + rnd() * .012) * k;
      const sh = new THREE.Shape(); sh.moveTo(-w / 2, 0); sh.quadraticCurveTo(-w * .7, h * .5, 0, h); sh.quadraticCurveTo(w * .7, h * .5, w / 2, 0); sh.lineTo(-w / 2, 0);
      const g = new THREE.ShapeGeometry(sh, 6); const a = rnd() * Math.PI * 2, r = rnd() * .04 * k;
      g.rotateX(-(rnd() - .5) * .5); g.rotateY(a); g.translate(Math.cos(a) * r, .11 * k, Math.sin(a) * r); leaves.push(g);
    }
    parts = [P([pot], S({color: big ? '#e9e6df' : '#d7d2c8', roughness:.75})), P([soil], S({color:'#3a2a1e', roughness:1})),
             P(leaves, S({color:'#3d6b35', roughness:.55, side:THREE.DoubleSide}))];
  } else if (name === 'plate') {
    const pl = new THREE.CylinderGeometry(.11, .085, .018, 36); pl.translate(0, .009, 0);
    parts = [P([pl], S({color:'#fbfbf9', roughness:.15}))];
  } else if (name === 'beaker') {          // borosilicate lab beaker
    const gl = new THREE.CylinderGeometry(.035, .035, .1, 24, 1, true); gl.translate(0, .05, 0);
    parts = [P([gl], new THREE.MeshPhysicalMaterial({color:'#eef6f7', roughness:.05, transparent:true, opacity:.25, side:THREE.DoubleSide, depthWrite:false}))];
  }
  return (MODELS[key] = parts);
}
for (const p of D.furn) {
  const [col, level, owner] = p.k.split('|');
  if (col.startsWith('@')) {                     // detailed instanced model
    const [name, c] = col.slice(1).split(':');
    for (const part of model(name, c)) {
      const mats = part.variants || [part.mat];
      mats.forEach((mat, vi) => {                 // screens: different content per seat (incl. some switched off)
        const sel = p.m.map((a, i) => i).filter(i => mats.length === 1 || ((i * 7 + (i >> 2)) % mats.length) === vi);
        if (!sel.length) return;
        const im = new THREE.InstancedMesh(part.geo, mat, sel.length);
        sel.forEach((i, j) => { const a = p.m[i]; qq.setFromAxisAngle(up, a[6]); m4.compose(V3(a[0],a[1],a[2]), qq, V3(1,1,1)); im.setMatrixAt(j, m4); });
        im.castShadow = !part.variants; im.receiveShadow = true; im.userData.ids = sel.map(i => p.ids[i] ?? p.ids[0]);
        add(im, owner, level, 'furniture', im.material, coordMat(D.agents[owner].color));
      });
    }
    continue;
  }
  if (col === 'woodpanel') {                     // wood-composite wall boards (thesis Fig 16), world-scaled 2.4 m tile
    for (const a of p.m) {
      const g = new THREE.BoxGeometry(a[3], a[4], a[5]), uv = g.attributes.uv;
      for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * Math.max(a[3], a[5]) / 2.4 + a[0] * .37, uv.getY(i) * a[4] / 2.4 + a[2] * .29);
      const mesh = new THREE.Mesh(g, REAL.panel);
      g.rotateY(a[6]); g.translate(a[0], a[1], a[2]); mesh.castShadow = mesh.receiveShadow = true; mesh.userData.ids = [p.ids[0]];
      add(mesh, owner, level, 'furniture', mesh.material, coordMat(D.agents[owner].color));
    }
    continue;
  }
  if (col === 'feature') {                       // world-scaled pattern, one mesh per panel
    for (const a of p.m) {
      const t = featTex.clone(); t.needsUpdate = true; t.repeat.set(a[3] / 1.2, a[4] / 1.2);
      const g = new THREE.BoxGeometry(a[3], a[4], a[5]); const mesh = new THREE.Mesh(g, S({map: t, roughness:.85}));
      g.rotateY(a[6]); g.translate(a[0], a[1], a[2]); mesh.receiveShadow = true; mesh.userData.ids = [p.ids[0]];
      add(mesh, owner, level, 'furniture', mesh.material, coordMat(D.agents[owner].color));
    }
    continue;
  }
  const im = new THREE.InstancedMesh(box, col === 'books' ? booksMat : fmat(col), p.m.length);
  p.m.forEach((a, i) => { qq.setFromAxisAngle(up, a[6]); m4.compose(V3(a[0],a[1],a[2]), qq, V3(a[3],a[4],a[5])); im.setMatrixAt(i, m4);
                          if (a[7]) im.setColorAt(i, new THREE.Color(a[7])); });
  im.castShadow = p.m.length < 4000; im.receiveShadow = true; im.userData.ids = p.ids;
  add(im, owner, level, 'furniture', im.material, coordMat(D.agents[owner].color));
}
// ---- site: grass, paving apron, trees ----
const site = new THREE.Group(); scene.add(site);
// site surfaces stop at the building footprint (the amphitheatre and the basement light wells are below ground)
const ring = []; for (let i = 0; i < 72; i++) { const a = i / 72 * Math.PI * 2; ring.push([C.x + 2500 * Math.cos(a), -C.z + 2500 * Math.sin(a)]); }
// lawn to the horizon (the client now wants grass + trees), paved apron + paths, kerb
// grey, but real surfaces: weathered concrete ground (CC0 texture, 3 m bays) + a 7 m grey paver apron round the
// building, one continuous closed surface - the only cut is the ground-floor footprint itself
const GROUND = pbr('grass', 1 / 2.2, {color:'#a9a985', roughness:1, ns:1.0});        // CC0 lawn texture, toned to a late-summer Kosovo lawn
const PAVE = pbr('pavers', 1 / 1.6, {color:'#c9c7c2', roughness:1, ns:1.1});
const grass = new THREE.Mesh(new THREE.ShapeGeometry(shape(ring, [D.apron.o])), GROUND);
grass.geometry.rotateX(-Math.PI/2); grass.position.y = -0.02; grass.receiveShadow = true; site.add(grass);
const apron = new THREE.Mesh(new THREE.ShapeGeometry(shape(D.apron.o, [D.apron.h])), PAVE);
apron.geometry.rotateX(-Math.PI/2); apron.position.y = -0.015; apron.receiveShadow = true; site.add(apron);
const PROXY = {trees: [], shrubs: [], benches: [], lamps: [], bins: []};
// paths (same pavers), trees, shrubs, benches, lamps, bins: the site plan in D.site
for (const [o, hs] of D.site.paths) { const g = new THREE.ShapeGeometry(shape(o, hs)); g.rotateX(-Math.PI/2);
  const m = new THREE.Mesh(g, PAVE); m.position.y = -0.013; m.receiveShadow = true; site.add(m); }
{
  const bark = S({color:'#5a4a3c', roughness:.95, name:'proxy_tree_bark'}), leafA = S({color:'#4d6a34', roughness:.85, name:'proxy_tree_leaf'}),
        leafB = S({color:'#5e7a3a', roughness:.85, name:'proxy_tree_leaf2'});
  const crownGeo = (seed, n, rad) => { const gs = []; let sd = seed; const rr = () => (sd = (sd * 16807) % 2147483647) / 2147483647;
    for (let i = 0; i < n; i++) { const g = mergeVertices(new THREE.IcosahedronGeometry(rad * (.55 + rr() * .45), 3)), pa = g.attributes.position;
      const ph = rr() * 10;                                     // smooth lumpy crown: displacement is a function of position, so no tears
      for (let k = 0; k < pa.count; k++) { const x = pa.getX(k), y = pa.getY(k), z = pa.getZ(k);
        const f = 1 + .14 * Math.sin(x * 2.1 + ph) * Math.cos(z * 1.7 - ph) + .08 * Math.sin(y * 3.3 + x * 1.3 + ph); pa.setXYZ(k, x * f, y * f, z * f); }
      const a = rr() * 6.283, d = rr() * rad * .75; g.translate(Math.cos(a) * d, (rr() - .3) * rad * .9, Math.sin(a) * d); g.computeVertexNormals(); gs.push(g); }
    return mergeGeometries(gs); };
  const trunk = new THREE.CylinderGeometry(.16, .26, 1, 10); trunk.translate(0, .5, 0);
  const crowns = [crownGeo(11, 9, 2.4), crownGeo(29, 8, 2.2)];
  const mk = (geo, mat, list, f) => { const im = new THREE.InstancedMesh(geo, mat, list.length);
    list.forEach((t, i) => { f(t, m4); im.setMatrixAt(i, m4); }); im.castShadow = im.receiveShadow = true; im.userData.proxy = true; site.add(im); return im; };
  if (!location.search.includes('export')) {             // horizon: far tree belt + low hills, so the lawn never ends in a hard line
    // hills: a ring from 380 m to 1.6 km rising to ~45 m, gentle noise
    const hg = new THREE.RingGeometry(380, 1600, 160, 14), hp = hg.attributes.position;
    for (let k = 0; k < hp.count; k++) { const x = hp.getX(k), y = hp.getY(k), r_ = Math.hypot(x, y), a = Math.atan2(y, x);
      const n = .55 + .25 * Math.sin(a * 3 + 1.3) + .15 * Math.sin(a * 7.1 + 4) + .08 * Math.sin(a * 17.3);
      hp.setZ(k, Math.max(0, n) * 45 * THREE.MathUtils.smoothstep(r_, 380, 900)); }
    hg.computeVertexNormals(); hg.rotateX(-Math.PI / 2); hg.translate(C.x, -0.05, C.z);
    const hills = new THREE.Mesh(hg, pbr('grass', 1 / 12, {color:'#6f7a52', roughness:1, ns:.6}));
    hills.receiveShadow = true; site.add(hills);
  }
  const T = D.site.trees;
  PROXY.trees.push(mk(trunk, bark, T, (t, M) => M.compose(V3(t[0], 0, -t[1]), qq.setFromAxisAngle(up, t[4]), V3(t[2], 4.2 * t[2], t[2]))));
  [0, 1].forEach(v => { const L = T.filter((t, i) => i % 2 === v);
    PROXY.trees.push(mk(crowns[v], v ? leafB : leafA, L, (t, M) => M.compose(V3(t[0], 6.2 * t[2], -t[1]), qq.setFromAxisAngle(up, t[4]), V3(t[2], t[2], t[2])))); });
  const bush = crownGeo(5, 5, .55);
  PROXY.shrubs.push(mk(bush, S({color:'#4d6a34', roughness:.85, name:'proxy_shrub'}), D.site.shrubs, (t, M) => M.compose(V3(t[0], .38 * t[2], -t[1]), qq.setFromAxisAngle(up, t[4]), V3(t[2], t[2] * .8, t[2]))));
  const benchG = mergeGeometries([0, 1, 2, 3].map(i => { const g = new THREE.BoxGeometry(1.8, .035, .09); g.translate(0, .45, -.18 + i * .12); return g; })
    .concat([0, 1].map(i => { const g = new THREE.BoxGeometry(1.8, .09, .035); g.translate(0, .62 + i * .12, -.24); return g; })));
  const benchL = mergeGeometries([-.75, .75].map(x => { const g = new THREE.BoxGeometry(.06, .45, .5); g.translate(x, .225, -.05); return g; }));
  const benchWood = pbr('oak', 1, {roughness:.7}); benchWood.name = 'proxy_bench';
  PROXY.benches.push(mk(benchG, benchWood, D.site.benches, (t, M) => M.compose(V3(t[0], 0, -t[1]), qq.setFromAxisAngle(up, t[2]), V3(1,1,1))));
  const proxySteel = steel.clone(); proxySteel.name = 'proxy_steel';
  PROXY.benches.push(mk(benchL, proxySteel, D.site.benches, (t, M) => M.compose(V3(t[0], 0, -t[1]), qq.setFromAxisAngle(up, t[2]), V3(1,1,1))));
  const pole = new THREE.CylinderGeometry(.05, .075, 5.2, 12); pole.translate(0, 2.6, 0);   // same shape as tools/modern_lamp.py
  const head = mergeGeometries([new THREE.BoxGeometry(.05, .045, .85).translate(0, 5.12, .42), new THREE.BoxGeometry(.28, .07, .62).translate(0, 5.19, 1.16)]);
  PROXY.lamps.push(mk(pole, proxySteel, D.site.lamps, (t, M) => M.compose(V3(t[0], 0, -t[1]), qq.setFromAxisAngle(up, t[2]), V3(1,1,1))));
  PROXY.lamps.push(mk(head, proxySteel, D.site.lamps, (t, M) => M.compose(V3(t[0], 0, -t[1]), qq.setFromAxisAngle(up, t[2]), V3(1,1,1))));
  const binG = new THREE.CylinderGeometry(.24, .24, .85, 20); binG.translate(0, .425, 0);
  PROXY.bins.push(mk(binG, proxySteel, D.site.bins, (t, M) => M.compose(V3(t[0], 0, -t[1]), qq, V3(1,1,1))));
}
// real CC0 Poly Haven models (viewer-weight LODs from tools/make_site_lod.py) replace the proxies; the GLB export

// far tree belt: each real tree is "photographed" once into a texture (albedo, transparent background) and shown on
// crossed cards, so ~300 distant trees cost almost nothing and still look like the near ones
function treeBelt(VAR, SC) {
  const cards = [];
  for (const aid of ['tree_small_02', 'island_tree_02']) for (const parts of (VAR[aid] || []).slice(0, 2)) {
    if (!parts) continue;
    const g = new THREE.Group(); for (const q of parts) { const m = new THREE.Mesh(q.geo, q.mat); m.applyMatrix4(q.local); g.add(m); }
    g.scale.setScalar(SC[aid] || 1); g.updateMatrixWorld(true);
    const bb = new THREE.Box3().setFromObject(g), sz = bb.getSize(new THREE.Vector3()), w = Math.max(sz.x, sz.z), h = sz.y;
    const cam = new THREE.OrthographicCamera(-w / 2, w / 2, h, 0, -50, 50); cam.position.set((bb.min.x + bb.max.x) / 2, bb.min.y, (bb.min.z + bb.max.z) / 2 + 10);
    const sc = new THREE.Scene(); sc.add(g, new THREE.AmbientLight(0xffffff, Math.PI * .9));
    const dl = new THREE.DirectionalLight(0xffffff, .9); dl.position.set(3, 6, 8); sc.add(dl);
    const rtt = new THREE.WebGLRenderTarget(512, Math.round(512 * h / w), {samples: 4}); rtt.texture.colorSpace = THREE.SRGBColorSpace;
    const old = renderer.getRenderTarget(), oc = renderer.getClearColor(new THREE.Color()), oa = renderer.getClearAlpha();
    renderer.setRenderTarget(rtt); renderer.setClearColor(0x000000, 0); renderer.clear(); renderer.render(sc, cam);
    renderer.setRenderTarget(old); renderer.setClearColor(oc, oa);
    const geo = mergeGeometries([0, Math.PI / 2].map(a => { const pg = new THREE.PlaneGeometry(w, h); pg.translate(0, h / 2, 0); pg.rotateY(a); return pg; }));
    const n = geo.attributes.normal; for (let i = 0; i < n.count; i++) n.setXYZ(i, 0, 1, 0);       // lit like foliage from above, not like a wall
    cards.push(new THREE.InstancedMesh(geo, new THREE.MeshStandardMaterial({map: rtt.texture, alphaTest: .45, side: THREE.DoubleSide, roughness: .9}), 1));
  }
  if (!cards.length) return;
  let sd = 4242; const rr = () => (sd = (sd * 16807) % 2147483647) / 2147483647;
  const R0 = D.site.lawn_r + 20, rows = cards.map(() => []), M = new THREE.Matrix4(), Q = new THREE.Quaternion();
  for (let i = 0; i < 320; i++) { const a = rr() * 6.283, d = R0 + Math.pow(rr(), .8) * 260, s_ = .75 + rr() * .6;
    rows[i % cards.length].push(M.compose(V3(C.x + d * Math.cos(a), -.05, C.z + d * Math.sin(a)), Q.setFromAxisAngle(up, rr() * 6.283), V3(s_, s_, s_)).clone()); }
  cards.forEach((c, k) => { const im = new THREE.InstancedMesh(c.geometry, c.material, rows[k].length);
    rows[k].forEach((mm, i) => im.setMatrixAt(i, mm)); im.frustumCulled = false; site.add(im); NO_AO.add(im); });
}
// for Blender keeps the proxies, because blender_render.py swaps in the full-detail originals itself
if (!location.search.includes('export')) new GLTFLoader().load('assets/site_lod.glb', g => {
  g.scene.updateMatrixWorld(true);
  const VAR = {};                                            // asset -> [ [ {geo, mat, local} ... ] per variant ]
  g.scene.traverse(o => { const m = /^(.+?)__(\d+)$/.exec(o.name); if (!m) return;
    const parts = []; o.traverse(c => { if (c.isMesh) parts.push({geo: c.geometry, mat: c.material, local: c.matrixWorld.clone()}); });
    (VAR[m[1]] ||= [])[+m[2]] = parts; });
  for (const parts of Object.values(VAR)) for (const v of parts) for (const q of v || []) {
    const mt = q.mat;
    if (mt.transparent || mt.alphaTest > 0) { mt.transparent = false; mt.alphaTest = .22; mt.depthWrite = true; mt.side = THREE.DoubleSide; }   // low cut-off: leaves survive mip-mapping at distance
    if (mt.name && mt.name.includes('glass')) { mt.transparent = true; mt.alphaTest = 0; mt.opacity = .35; }
  }
  const SC = {tree_small_02: 2.0, island_tree_02: 2.5, shrub_02: 0.75, shrub_04: 3.0};   // same as blender_render.py
  const M = new THREE.Matrix4(), Q = new THREE.Quaternion();
  const placeAll = (kind, rows, f) => {                      // f(row, n) -> [asset, variantIndex, x, y, yaw, scale]
    const buckets = new Map();
    rows.forEach((t, n) => { const [aid, k, x, y, yaw, sc] = f(t, n); const vs = VAR[aid]; if (!vs || !vs.length) return;
      const vi = k % vs.length, key = aid + '#' + vi + '@' + Math.floor(x / 40) + ',' + Math.floor(y / 40);   // 40 m tiles: lets camera + shadow culling skip what is out of view
      if (!buckets.has(key)) buckets.set(key, {parts: vs[vi], mats: []});
      Q.setFromAxisAngle(up, yaw); M.compose(V3(x, 0, -y), Q, V3(sc, sc, sc)); buckets.get(key).mats.push(M.clone()); });
    if (!buckets.size) return;
    for (const {parts, mats} of buckets.values()) for (const q of parts) {
      const im = new THREE.InstancedMesh(q.geo, q.mat, mats.length);
      mats.forEach((mm, i) => im.setMatrixAt(i, mm.clone().multiply(q.local)));
      im.castShadow = im.receiveShadow = true; im.computeBoundingSphere(); site.add(im);
    }
    for (const p of PROXY[kind]) p.visible = false;
  };
  placeAll('trees', D.site.trees, (t, n) => [t[3], n * 7 + 3, t[0], t[1], t[4], t[2] * (SC[t[3]] || 1)]);
  placeAll('shrubs', D.site.shrubs, (t, n) => [t[3], n * 7 + 3, t[0], t[1], t[4], t[2] * (SC[t[3]] || 1)]);
  placeAll('benches', D.site.benches, t => ['modular_street_seating', 0, t[0], t[1], t[2], 1]);
  placeAll('lamps', D.site.lamps, t => ['modern_lamp', 0, t[0], t[1], t[2], 1]);
  placeAll('bins', D.site.bins, t => ['metal_trash_can', 0, t[0], t[1], 0, 1]);
  if (!location.search.includes('export')) treeBelt(VAR, SC);              // Blender builds its own tree belt
  renderer.shadowMap.needsUpdate = true;
  sdAll();
  window.SITE_REAL = true;
});
{ // 150 mm kerb where the apron meets the ground
  const o = D.apron.o, kg = [];
  for (let i = 0; i < o.length - 1; i++) { const [x0, y0] = o[i], [x1, y1] = o[i + 1], L = Math.hypot(x1 - x0, y1 - y0); if (L < .05) continue;
    const g = new THREE.BoxGeometry(L + .15, .12, .15); g.rotateY(Math.atan2(y1 - y0, x1 - x0)); g.translate((x0 + x1) / 2, .03, -(y0 + y1) / 2); kg.push(g); }
  const kerb = new THREE.Mesh(mergeGeometries(kg), pbr('concrete', 1 / 1.0, {color:'#d4d2cc', roughness:.9}));
  kerb.castShadow = kerb.receiveShadow = true; site.add(kerb);
}
// ---- round-0 issues ----
const issG = new THREE.Group(); scene.add(issG);
const sph = new THREE.SphereGeometry(.45, 12, 8), red = new THREE.MeshBasicMaterial({color:'#e00000', transparent:true, opacity:.8});
for (const i of D.issues) { const s = new THREE.Mesh(sph, red); s.position.set(i.p[0], i.p[2], -i.p[1]); s.userData = {ids:[i.r + ' ' + i.d + ' -> ' + i.o], level: i.l}; issG.add(s); }
issG.visible = false;

// ---------------- UI state ----------------
const st = {style:'real', level:'ALL', agents: Object.fromEntries(AG.map(a => [a, true])), slab:true, ceil:true, fac:true, site:true, explode:0, iss:false, cutAbove:null, view:'ext'};
const lvEl = document.getElementById('lv');
for (const l of ['ALL','B','G','L1','L2']) { const b = document.createElement('button'); b.textContent = l; b.onclick = () => { st.level = l; st.cutAbove = null; apply(); }; lvEl.appendChild(b); }
document.querySelectorAll('#sty button').forEach(b => b.onclick = () => { st.style = b.dataset.s; apply(); });
const agEl = document.getElementById('ags');
for (const a of AG) {
  const d = document.createElement('label'); d.className = 'ag';
  d.innerHTML = `<input type="checkbox" checked><span class="sw" style="background:${D.agents[a].color}"></span><b>${a}</b><span class="n">${D.counts[a].toLocaleString()}</span>`;
  d.title = D.agents[a].scope; d.querySelector('input').onchange = e => { st.agents[a] = e.target.checked; apply(); };
  agEl.appendChild(d);
}
const tot = Object.values(D.counts).reduce((a,b) => a+b, 0);
document.getElementById('nEl').textContent = tot.toLocaleString();
document.getElementById('n0').textContent = D.hist[0]; document.getElementById('nE').textContent = D.hist[D.hist.length-1];
document.getElementById('qt').innerHTML = Object.entries(D.q).map(([k,v]) => `<tr><td>${k}</td><td>${Math.round(v).toLocaleString()}</td></tr>`).join('');
const TG = [['tSlab','slab'],['tCeil','ceil'],['tFac','fac'],['tSite','site'],['tIss','iss']];
for (const [id, key] of TG) document.getElementById(id).onchange = e => { st[key] = e.target.checked; apply(); };
const ORDER = ['B','G','L1','L2','ROOF'];
const EXD = 30, EXF = 4;      // exploded spacing: between disciplines / extra gap between floors (m)
const lvOK = l => {
  if (st.cutAbove) return l === 'RISER' || ORDER.indexOf(l) <= ORDER.indexOf(st.cutAbove);
  return st.level === 'ALL' || l === st.level || l === 'RISER' && st.level !== 'ALL' || (st.level === 'L2' && l === 'ROOF');
};
const card = document.getElementById('card');
document.getElementById('exR').oninput = e => { st.explode = +e.target.value; apply(); };
function apply() {
  renderer.shadowMap.needsUpdate = true;
  for (const b of lvEl.children) b.classList.toggle('on', b.textContent === st.level && !st.cutAbove);
  document.querySelectorAll('#sty button').forEach(b => b.classList.toggle('on', b.dataset.s === st.style));
  document.querySelectorAll('[data-v]').forEach(b => b.classList.toggle('on', b.dataset.v === st.view));
  for (const L of layers) {
    let v = st.agents[L.owner] && lvOK(L.level);
    if (L.kind === 'slab') v = v && st.slab; if (L.kind === 'ceiling') v = v && st.ceil;
    if (L.kind === 'facade' && L.fac && !L.site) v = v && st.fac;
    if (L.site) v = v && st.site;
    if (st.level === 'B' && L.site) v = false;
    if (st.style === 'real' && ['opening','sleeve'].includes(L.kind)) v = false;   // clash markers, not objects
    if (st.view === 'walk' && ['duct','pipe','tray','hanger','sleeve','opening','sprinkler','riser','cable'].includes(L.kind)) v = false;   // above ceiling / in shafts
    L.obj.visible = v;
    L.obj.material = st.style === 'real' ? L.real : L.coord;
    const onCeil = CEIL_KINDS.includes(L.kind);
    if (onCeil) v = v && st.ceil && st.agents.ARCH2;                       // ceiling fittings only exist in a ceiling
    L.obj.visible = v;
    // exploded: disciplines pull apart (structure top, MEP middle, architecture bottom) AND floors open up, so every
    // floor of every discipline is visible at once
    L.obj.position.y = st.explode * (EXD * (2 - DISC[onCeil ? 'ARCH2' : L.owner]) + EXF * Math.max(0, ORDER.indexOf(L.level)));
  }
  site.visible = st.site && st.level !== 'B' && st.explode === 0;
  scene.background = st.style === 'real' && !st.explode ? (skyTex || SKY) : new THREE.Color(st.explode ? '#e9ebee' : '#f4f3ef');
  issG.visible = st.iss; for (const s of issG.children) s.visible = lvOK(s.userData.level);
  for (const [id, key] of TG) document.getElementById(id).checked = st[key];
  for (const d of agEl.children) d.querySelector('input').checked = st.agents[d.querySelector('b').textContent];
  card.style.display = st.explode ? 'block' : 'none';
  document.getElementById('exR').value = st.explode;
}
// stats card (Notion style)
{
  const a = D.audit, q = D.q;
  const rows = [['Elements in the model', tot.toLocaleString()], ['Issues found in round 0', D.hist[0]], ['Rounds to zero', D.hist.length - 1],
    ['Open issues now', D.hist[D.hist.length - 1]], ['Ductwork (m)', Math.round(q['Duct length (m)'] || 0).toLocaleString()],
    ['Pipework (m)', Math.round(q['Pipe length (m)'] || 0).toLocaleString()], ['Cable tray (m)', Math.round(q['Cable tray length (m)'] || 0).toLocaleString()]];
  if (a) rows.push(['Walls on thesis lines', Object.values(a.trace).map(x => Math.round(x*100) + '%').join(' / ')],
                   ['Thesis dimensions met', a.dims + ' / ' + a.ndims], ['Audit FAIL / WARN', a.summary.FAIL + ' / ' + a.summary.WARN]);
  card.innerHTML = '<h3>Six agents - one model</h3>' + rows.map(([k,v]) => `<div class="row"><span>${k}</span><b>${v}</b></div>`).join('');
}
// ---------------- camera moves ----------------
let anim = null;
function fly(pos, tgt, ms = 1500) {
  const p0 = camera.position.clone(), t0 = controls.target.clone(), s = performance.now();
  anim = t => { let k = Math.min(1, (t - s) / ms); k = k < .5 ? 4*k*k*k : 1 - Math.pow(-2*k + 2, 3)/2;
    camera.position.lerpVectors(p0, pos, k); controls.target.lerpVectors(t0, tgt, k); if (k >= 1) anim = null; };
}
const G2 = (x, y, z) => V3(x, z, -y);       // plan (x, y) + height -> three
const all = (on) => AG.forEach(a => st.agents[a] = on.includes(a));
const ARCH = ['ARCH1','ARCH2','STRUCT1'];
const V = {
  ext: () => { Object.assign(st, {style:'real', level:'ALL', cutAbove:null, slab:true, ceil:true, fac:true, site:true, explode:0, iss:false}); all(ARCH); apply(); fly(G2(C.x + 62, -C.z - 92, 21), G2(C.x + 2, -C.z - 2, 7)); },
  roof: () => { Object.assign(st, {style:'real', level:'ALL', cutAbove:null, slab:true, ceil:true, fac:true, site:true, explode:0, iss:false}); all(ARCH); apply(); fly(G2(C.x + 20, -C.z - 48, 46), G2(C.x + 4, -C.z + 2, 8)); },
  street: () => { Object.assign(st, {style:'real', level:'ALL', cutAbove:null, slab:true, ceil:true, fac:true, site:true, explode:0, iss:false}); all(ARCH); apply(); fly(G2(10.5, -38.5, 1.7), G2(31.5, -18.0, 6.5)); },
  cut: () => { Object.assign(st, {style:'real', level:'ALL', cutAbove:'G', slab:true, ceil:false, fac:true, site:true, explode:0, iss:false}); all(ARCH); apply(); fly(G2(C.x - 20, -C.z - 62, 52), G2(C.x, -C.z, 0)); },
  above: () => { Object.assign(st, {style:'real', level:'G', cutAbove:null, slab:false, ceil:false, fac:true, site:false, explode:0, iss:false}); all(AG); apply(); fly(G2(4.2, 7.4, 2.05), G2(28, 6.2, 2.6)); },
  explode: () => { Object.assign(st, {style:'real', level:'ALL', cutAbove:null, slab:true, ceil:true, fac:false, site:false, explode:1, iss:false}); all(AG); apply(); fly(G2(C.x - 118, -C.z - 104, 92), G2(C.x + 4, -C.z, 38)); },
  coord: () => { Object.assign(st, {style:'coord', level:'ALL', cutAbove:null, slab:true, ceil:false, fac:false, site:false, explode:0, iss:false}); all(AG); apply(); fly(G2(C.x - 70, -C.z - 75, 55), C); },
  clash: () => { Object.assign(st, {style:'coord', level:'ALL', cutAbove:null, slab:false, ceil:false, fac:false, site:false, explode:0, iss:true}); all(AG.filter(a => a !== 'ARCH2')); apply(); fly(G2(C.x - 60, -C.z - 65, 60), C); },
};
document.querySelectorAll('[data-v]').forEach(b => b.onclick = () => { if (W.on && b.dataset.v !== 'walk') stopWalk(); st.view = b.dataset.v; V[b.dataset.v](); b.blur(); });
window.V = V; window.st = st; window.apply = apply;
// ---------------- walk mode (first person) ----------------
const amb = new THREE.AmbientLight(0xfff8ee, 0); scene.add(amb);
// indoor light rig: 8 downlights (4000 K) sit in the nearest real ceiling fittings around you, so desks and floors get
// pools of light and walls a natural falloff instead of the flat studio fill
const RIG = []; for (let i = 0; i < (GAME ? 3 : 8); i++) {   // game: 3 (each spot costs every pixel)
  const sl = new THREE.SpotLight(0xfff4e8, 0, 10, 1.25, 1, 2); scene.add(sl, sl.target); RIG.push(sl); }
let FIT = null;
function placeRig(on) {
  if (!FIT) { FIT = []; const M = new THREE.Matrix4(), v = new THREE.Vector3();
    for (const l of layers.filter(l => l.kind === 'light')) { const o = l.obj; if (!o.isInstancedMesh) continue;
      for (let i = 0; i < o.count; i++) { o.getMatrixAt(i, M); FIT.push(v.setFromMatrixPosition(M).applyMatrix4(o.matrixWorld).clone()); } } }
  const f = W.feet, c = on ? FIT.filter(p => p.y > f.y + 1.5 && p.y < f.y + 4.5).sort((a, b) => a.distanceToSquared(f) - b.distanceToSquared(f)).slice(0, RIG.length) : [];
  RIG.forEach((sl, i) => { const p = c[i]; sl.intensity = p ? 5 : 0; if (!p) return;
    sl.position.set(p.x, p.y - .05, p.z); sl.target.position.set(p.x, p.y - 3, p.z); sl.target.updateMatrixWorld(); });
}
const hud = document.getElementById('hud'), cross = document.getElementById('cross'), spd = document.getElementById('spd');
// walking speed: 1x = 1.4 m/s (normal walk), 2x / 4x / 8x to cross the campus quickly; Shift doubles whatever is set
const SPEEDS = [1, 2, 4, 8];
const setSpeed = i => { W.spd = Math.max(0, Math.min(SPEEDS.length - 1, i)); spd.querySelectorAll('button').forEach(b => b.classList.toggle('on', +b.dataset.spd === W.spd)); };
spd.querySelectorAll('button').forEach(b => b.addEventListener('click', e => { e.stopPropagation(); setSpeed(+b.dataset.spd); b.blur(); }));
spd.addEventListener('mousedown', e => e.stopPropagation());
const W = {on:false, feet:new THREE.Vector3(), yaw:0, pitch:0, vy:0, keys:{}, drag:false, room:''};
const EYE = 1.62, RAD = 0.3, STEP = 0.45;
const visitEl = document.getElementById('visit');            // grouped one-click destinations (walk mode)
visitEl.innerHTML = D.visit.map(g => `<div class="vg"><b>${g.t}</b><div class="grid">` +
  g.s.map(([i, n]) => `<button data-spot="${i}" title="${D.spots[i].n}">${n}</button>`).join('') + '</div></div>').join('');
visitEl.querySelectorAll('button').forEach(b => b.onclick = () => {
  startWalk(D.spots[+b.dataset.spot]);
  visitEl.querySelectorAll('button').forEach(x => x.classList.toggle('on', x === b)); b.blur();
});
const COLL = new Set(['wall','column','furniture','lift','equipment','glazing','door']);
function startWalk(s) {
  s = s || {p: D.walk.p, z: 0.6, f: D.walk.f};
  st.view = 'walk';
  Object.assign(st, {style:'real', level:'ALL', cutAbove:null, slab:true, ceil:true, fac:true, site:true, explode:0, iss:false}); all(AG); apply();
  for (const L of layers) if (['duct','pipe','tray','hanger','sleeve','opening','sprinkler'].includes(L.kind)) L.obj.visible = false;
  W.on = true; anim = null; controls.enabled = false; camera.near = 0.05; camera.fov = 62; camera.updateProjectionMatrix();
  W.feet.copy(G2(s.p[0], s.p[1], s.z + 0.02)); W.pitch = 0; W.vy = 0;
  { const dx = s.f[0] - s.p[0], dz = -(s.f[1] - s.p[1]); W.yaw = Math.atan2(-dx, -dz); }
  amb.intensity = 0.18; scene.environmentIntensity = 0.75; hud.style.display = 'block'; spd.style.display = 'flex'; setSpeed(W.spd || 0); cross.style.display = 'block'; sunFrame(W.feet, 28);
  document.querySelectorAll('[data-v]').forEach(b => b.classList.toggle('on', b.dataset.v === 'walk'));
}
function stopWalk() { W.on = false; controls.enabled = true; amb.intensity = 0; placeRig(false); scene.environmentIntensity = 0.9; if (skyEnv) { scene.environment = skyEnv; scene.environmentRotation.y = scene.backgroundRotation.y; } sunFrame(C, 95); camera.near = 0.3; camera.fov = 38; camera.updateProjectionMatrix();
  hud.style.display = 'none'; spd.style.display = 'none'; cross.style.display = 'none'; if (document.pointerLockElement) document.exitPointerLock(); }
V.walk = () => startWalk();
addEventListener('keydown', e => { if (!W.on) return; W.keys[e.code] = true; if (e.code === 'Escape' && !GAME) { stopWalk(); st.view = 'ext'; V.ext(); }
  const dg = !GAME && /^(Digit|Numpad)([1-4])$/.exec(e.code); if (dg) setSpeed(+dg[2] - 1);
  if (e.code === 'Equal' || e.code === 'NumpadAdd') setSpeed(W.spd + 1);
  if (e.code === 'Minus' || e.code === 'NumpadSubtract') setSpeed(W.spd - 1);
  if (['ArrowUp','ArrowDown','ArrowLeft','ArrowRight','Space'].includes(e.code)) e.preventDefault(); });
addEventListener('keyup', e => { W.keys[e.code] = false; });
// no drift: a key held while the window loses focus never gets its keyup, so let go of everything when focus or the mouse lock goes
const releaseAll = () => { for (const k in W.keys) W.keys[k] = false; W.drag = false; };
addEventListener('blur', releaseAll);
document.addEventListener('visibilitychange', () => { if (document.hidden) releaseAll(); });
document.addEventListener('pointerlockchange', () => { if (!document.pointerLockElement) releaseAll(); });
canvas.addEventListener('mousedown', e => { if (!W.on) return; W.drag = true; if (canvas.requestPointerLock) try { canvas.requestPointerLock(); } catch (_) {} });
addEventListener('mouseup', () => { W.drag = false; });
addEventListener('mousemove', e => { if (!W.on || !(W.drag || document.pointerLockElement === canvas)) return;
  W.yaw -= e.movementX * 0.0025; W.pitch = Math.max(-1.3, Math.min(1.3, W.pitch - e.movementY * 0.0025)); });
const wr = new THREE.Raycaster(), DOWN = V3(0, -1, 0);
const walkSets = (c) => {
  const vis = layers.filter(l => l.obj.visible), box = new THREE.Box3(V3(c.x - NEAR, c.y - 3, c.z - NEAR), V3(c.x + NEAR, c.y + 6, c.z + NEAR));
  const near = o => objBox(o).intersectsBox(box);
  const coll = vis.filter(l => COLL.has(l.kind) && l.kind !== 'door' || (l.kind === 'facade' && !l.floor)).map(l => l.obj);
  return {
    c: c.clone(), sig: vis.length + ':' + site.visible, grid: cgGrid(coll, vis.length + ':' + site.visible, box.min.x, box.max.x, box.min.z, box.max.z, c.y - .3, c.y + 2),
    floor: vis.filter(l => ['room','slab'].includes(l.kind) || l.floor).map(l => l.obj).filter(near).concat(site.visible ? [grass, apron] : []),
    over: vis.filter(l => ['ceiling','slab'].includes(l.kind)).map(l => l.obj).filter(near),
  };
};
// collision speed-up: raycasting the whole building each frame cost ~70 ms on a laptop GPU machine. Instead, the
// wall / furniture triangles within NEAR m of you are copied (world space) into a 2 m grid of tiny meshes, rebuilt
// when you have walked 3 m or the visible layers change; floors / ceilings are pre-filtered by bounding box.
const NEAR = 8, CELL = 1, _bb = new THREE.Box3(), _tb = new THREE.Box3(), _m = new THREE.Matrix4(), _mi = new THREE.Matrix4(),
      _a = new THREE.Vector3(), _b = new THREE.Vector3(), _c = new THREE.Vector3();
const MAT_F = new THREE.MeshBasicMaterial(), MAT_D = new THREE.MeshBasicMaterial({side: THREE.DoubleSide});
function objBox(o) {
  if (o.isInstancedMesh) { if (!o.boundingBox) o.computeBoundingBox(); return _bb.copy(o.boundingBox).applyMatrix4(o.matrixWorld); }
  if (!o.geometry.boundingBox) o.geometry.computeBoundingBox(); return _bb.copy(o.geometry.boundingBox).applyMatrix4(o.matrixWorld);
}
// The collision cells are cached: built once per 8 m tile (all heights, 1 m cells, 1 m height bands) and reused. Rebuilding
// them around you every 3 m / every 25 cm of climbing cost ~25-80 ms each time and made walking stutter, worst on stairs.
const TILE = 8, CG = {sig: null, tiles: new Set(), cells: new Map()};
function cgTile(objs, tx, tz) {
  const box = new THREE.Box3(V3(tx * TILE, -60, tz * TILE), V3((tx + 1) * TILE - 1e-6, 200, (tz + 1) * TILE - 1e-6));
  for (const m of collGrid(objs, box, true)) CG.cells.set(m.userData.key, m);
}
function cgGrid(objs, sig, x0, x1, z0, z1, y0, y1) {
  if (CG.sig !== sig) { CG.sig = sig; CG.tiles.clear(); CG.cells.clear(); }
  for (let tx = Math.floor(x0 / TILE); tx <= Math.floor(x1 / TILE); tx++) for (let tz = Math.floor(z0 / TILE); tz <= Math.floor(z1 / TILE); tz++) {
    const k = tx + ',' + tz; if (!CG.tiles.has(k)) { CG.tiles.add(k); cgTile(objs, tx, tz); } }
  const out = [];
  for (let cx = Math.floor(x0 / CELL); cx <= Math.floor(x1 / CELL); cx++) for (let cz = Math.floor(z0 / CELL); cz <= Math.floor(z1 / CELL); cz++)
    for (let cy = Math.floor(y0 / CELL); cy <= Math.floor(y1 / CELL); cy++) { const m = CG.cells.get(cx + ',' + cy + ',' + cz); if (m) out.push(m); }
  return out;
}
function collPrebuild() {                                         // build every tile up front (the game does this behind its loading screen)
  const vis = layers.filter(l => l.obj.visible), coll = vis.filter(l => COLL.has(l.kind) && l.kind !== 'door' || (l.kind === 'facade' && !l.floor)).map(l => l.obj);
  const bb = new THREE.Box3(); for (const o of coll) bb.union(objBox(o));
  cgGrid(coll, vis.length + ':' + site.visible, Math.max(bb.min.x, -150), Math.min(bb.max.x, 150), Math.max(bb.min.z, -150), Math.min(bb.max.z, 150), 0, 0);
  return CG.cells.size;
}
function collGrid(objs, box, banded) {
  const cells = new Map();
  for (const o of objs) { if (!o.geometry || !objBox(o).intersectsBox(box)) continue;
    const g = o.geometry, pa = g.attributes.position, ix = g.index, n = ix ? ix.count : pa.count, two = o.material && o.material.side !== THREE.FrontSide;
    if (!g.boundingBox) g.computeBoundingBox();
    for (let k = 0, cnt = o.isInstancedMesh ? o.count : 1; k < cnt; k++) {
      if (o.isInstancedMesh) { o.getMatrixAt(k, _mi); _m.multiplyMatrices(o.matrixWorld, _mi); } else _m.copy(o.matrixWorld);
      if (!_tb.copy(g.boundingBox).applyMatrix4(_m).intersectsBox(box)) continue;
      const fl = _m.determinant() < 0 ? 1 : 0;                         // mirrored piece: keep the face's outward side
      for (let i = 0; i < n; i += 3) {
        _a.fromBufferAttribute(pa, ix ? ix.getX(i) : i).applyMatrix4(_m); _b.fromBufferAttribute(pa, ix ? ix.getX(i + 1 + fl) : i + 1 + fl).applyMatrix4(_m);
        _c.fromBufferAttribute(pa, ix ? ix.getX(i + 2 - fl) : i + 2 - fl).applyMatrix4(_m);
        const x0 = Math.min(_a.x, _b.x, _c.x), x1 = Math.max(_a.x, _b.x, _c.x), z0 = Math.min(_a.z, _b.z, _c.z), z1 = Math.max(_a.z, _b.z, _c.z);
        if (x1 < box.min.x || x0 > box.max.x || z1 < box.min.z || z0 > box.max.z || Math.max(_a.y, _b.y, _c.y) < box.min.y || Math.min(_a.y, _b.y, _c.y) > box.max.y) continue;
        for (let cx = Math.floor(Math.max(x0, box.min.x) / CELL); cx <= Math.floor(Math.min(x1, box.max.x) / CELL); cx++)
          for (let cz = Math.floor(Math.max(z0, box.min.z) / CELL); cz <= Math.floor(Math.min(z1, box.max.z) / CELL); cz++) {
            const y0 = banded ? Math.floor(Math.max(Math.min(_a.y, _b.y, _c.y), box.min.y) / CELL) : 0, y1 = banded ? Math.floor(Math.min(Math.max(_a.y, _b.y, _c.y), box.max.y) / CELL) : 0;
            for (let cy = y0; cy <= y1; cy++) {
              const key = banded ? cx + ',' + cy + ',' + cz : cx + ',' + cz; let c = cells.get(key); if (!c) cells.set(key, c = []);   // every face blocks from both sides (one-sided walls / windows let you through one way)
              c.push(_a.x, _a.y, _a.z, _b.x, _b.y, _b.z, _c.x, _c.y, _c.z); } } } } }
  const out = [];
  for (const [key, arr] of cells) { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(arr, 3));
    const ks = key.split(',').map(Number), cx = ks[0], cz = ks[ks.length - 1], cy = banded ? ks[1] : 0;   // bounds = the cell, not the (often 30 m long) triangles in it
    g.boundingBox = banded ? new THREE.Box3(V3(cx * CELL, cy * CELL, cz * CELL), V3((cx + 1) * CELL, (cy + 1) * CELL, (cz + 1) * CELL))
                           : new THREE.Box3(V3(cx * CELL, box.min.y, cz * CELL), V3((cx + 1) * CELL, box.max.y, (cz + 1) * CELL));
    g.boundingSphere = g.boundingBox.getBoundingSphere(new THREE.Sphere()); const m = new THREE.Mesh(g, MAT_D); m.userData.key = key; out.push(m); }
  return out;
}
let WS = null, wsT = 0;
function floorAt(p) {
  wr.set(V3(p.x, p.y + 1.2, p.z), DOWN); wr.far = 4.0;
  const hs = wr.intersectObjects(WS.floor, false).filter(h => h.point.y <= p.y + STEP);
  return hs[0] || null;
}
function blocked(from, dir, dist) {
  for (const hgt of [0.5, 1.25]) {
    wr.set(V3(from.x, from.y + hgt, from.z), dir); wr.far = dist + RAD;
    const h = wr.intersectObjects(WS.grid, false)[0];
    if (h) return true;
  }
  return false;
}
window.WT = {floorAt: p => floorAt(p), blocked: (f, d, l) => blocked(f, d, l), prebuild: collPrebuild, near: p => { WS = walkSets(p); return WS; }};   // used by the walk-connectivity test
let lastT = performance.now();
function walkStep(t) {
  const dt = Math.max(0, Math.min(0.05, (t - lastT) / 1000)); lastT = Math.max(lastT, t);   // never a step backwards
  if (!W.on) return;
  if (!WS || Math.hypot(WS.c.x - W.feet.x, WS.c.z - W.feet.z) > 3 || Math.abs(WS.c.y - W.feet.y) > .25) { WS = walkSets(W.feet); wsT = t; }
  else if (t - wsT > 1000) { wsT = t; if (WS.sig !== layers.filter(l => l.obj.visible).length + ':' + site.visible) WS = walkSets(W.feet); }
  const k = W.keys, run = W.speed != null ? W.speed : 1.4 * SPEEDS[W.spd || 0] * (k.ShiftLeft || k.ShiftRight ? 2 : 1);
  let f = (k.KeyW || k.ArrowUp ? 1 : 0) - (k.KeyS || k.ArrowDown ? 1 : 0);
  let s = (k.KeyD || W.arrowStrafe && k.ArrowRight ? 1 : 0) - (k.KeyA || W.arrowStrafe && k.ArrowLeft ? 1 : 0);
  if (!W.arrowStrafe) { if (k.ArrowLeft) W.yaw += 1.8 * dt; if (k.ArrowRight) W.yaw -= 1.8 * dt; }   // game: arrows move like W A S D
  const fw = V3(-Math.sin(W.yaw), 0, -Math.cos(W.yaw)), rt = V3(Math.cos(W.yaw), 0, -Math.sin(W.yaw));
  const mv = fw.multiplyScalar(f).add(rt.multiplyScalar(s));
  if (mv.lengthSq() > 0) {
    mv.normalize().multiplyScalar(run * dt);
    const n = Math.max(1, Math.ceil(mv.length() / 0.2)); mv.divideScalar(n);   // fast: short sub-steps, every one collision-checked
    for (let i = 0; i < n; i++) {
      for (const ax of ['x', 'z']) {
        const d = V3(0, 0, 0); d[ax] = mv[ax];
        const L = Math.abs(d[ax]); if (L < 1e-6) continue;
        if (!blocked(W.feet, d.clone().normalize(), L)) {
          const np = W.feet.clone().add(d); const fl = floorAt(np);
          if (fl) { W.feet.copy(np); if (n > 1 && Math.abs(fl.point.y - W.feet.y) < STEP) { W.feet.y = fl.point.y; W.vy = 0; } }   // fast: stay on each tread
        }
      }
    }
  }
  const fl = floorAt(W.feet);
  if (fl) {
    if (fl.point.y >= W.feet.y - 0.02) { W.feet.y += (fl.point.y - W.feet.y) * Math.min(1, dt * 14); W.vy = 0; }
    else { W.vy -= 9.81 * dt; W.feet.y = Math.max(fl.point.y, W.feet.y + W.vy * dt); if (W.feet.y === fl.point.y) W.vy = 0; }
    const u = fl.object.userData; if (fl.object.userData.ids && fl.object.userData.ids[0] && !/slab|stair/.test(u.ids[0])) W.room = u.ids[0];
  }
  camera.position.set(W.feet.x, W.feet.y + EYE, W.feet.z);
  if (sun.target.position.distanceToSquared(W.feet) > 25) sunFrame(W.feet, 28);
  // indoors (a ceiling or slab overhead): neutral interior light (white walls stay white); outdoors: the sky
  if (!W.dark && t - (W.inT || 0) > 400) { W.inT = t; wr.set(camera.position, up); wr.far = 8;
    const inside = wr.intersectObjects(WS.over, false).length > 0;
    W.inside = inside;
    scene.environment = inside || !skyEnv ? roomEnv : skyEnv; scene.environmentIntensity = inside ? 0.45 : 0.9; placeRig(inside);
    scene.environmentRotation.y = inside ? 0 : scene.backgroundRotation.y; amb.intensity = inside ? 0.08 : 0.1; }
  camera.rotation.set(W.pitch, W.yaw, 0, 'YXZ');
  if (!GAME) hud.innerHTML = `<b>${W.room || 'outside'}</b> &nbsp;·&nbsp; floor ${(W.feet.y).toFixed(2)} m &nbsp;·&nbsp; W A S D move · drag / click to look · 1-4 or +/- speed (${SPEEDS[W.spd || 0]}×) · Shift ×2 · Esc exit`;
}
window.MODEL_BOUNDS = () => Object.fromEntries(Object.entries(MODELS).map(([k, ps]) => [k, ps.map(q => { q.geo.computeBoundingBox(); return q.geo.boundingBox; })]));
window.W = W; window.startWalk = startWalk; window.camera = camera; window.controls = controls; window.fly = fly; window.scene = scene; window.THREE = THREE; window.layers = layers; window.walkStep = walkStep;
// ---------------- Blender export (?export): the realistic scene as glTF + the camera of every standard view ----------------
if (location.search.includes('export')) (async () => {
  const say = m => { document.title = m; console.log('[export] ' + m); };
  try {
    const { GLTFExporter } = await import('three/addons/exporters/GLTFExporter.js');
    for (const [k, m] of Object.entries(REAL)) if (m && !m.name) m.name = k;        // names Blender's material fix-ups key on
    for (const [k, m] of Object.entries(SYS_REAL)) if (!m.name) m.name = 'sys' + k;
    GLASS_IN.name = 'glass_in'; ROOF_GRAVEL.name = 'roof_gravel'; GROUND.name = 'ground'; PAVE.name = 'pavers';
    // 1) cameras: final pose of each view, in three.js world coordinates (Y up)
    const views = {};
    const grab = (name, fov) => { camera.updateMatrixWorld(); views[name] = {p: camera.position.toArray(), q: camera.quaternion.toArray(), fov: fov ?? camera.fov}; };
    for (const [name, key] of [['01_exterior','ext'],['02_street','street'],['11_roof','roof']]) {
      V[key](); if (anim) anim(performance.now() + 1e9); camera.lookAt(controls.target); grab(name, 38); }
    for (const [name, h] of [['03_lecture_2-4','9,0.5,-0.9'],['04_studio','7'],['05_computer_lab','3'],['06_library','10'],['07_amphitheatre','11,0,-0.3'],['08_entrance','0']]) {
      const [i, y, pt] = h.split(','); const sp = D.spots[+i];
      const feet = G2(sp.p[0], sp.p[1], sp.z + 0.02); const dx = sp.f[0] - sp.p[0], dz = -(sp.f[1] - sp.p[1]);
      const yaw = Math.atan2(-dx, -dz) + (+y || 0), pitch = +pt || 0;
      camera.position.set(feet.x, feet.y + EYE, feet.z); camera.rotation.set(pitch, yaw, 0, 'YXZ'); grab(name, 62); }
    // 2) the scene as a visitor sees it: realistic materials, ceilings + site on, services above the ceilings off
    startWalk(D.spots[0]); W.on = false; issG.visible = false;
    // wait until every texture image has arrived
    for (let n = 0; n < 120 && Object.values(TX).some(t => !t.image); n++) await new Promise(r => setTimeout(r, 500));
    // 3) instanced meshes with per-instance colours -> one instanced mesh per colour (glTF has no instance colour)
    const root = new THREE.Group(); root.name = 'UBT_FAN';
    const keep = [];
    scene.traverse(o => { if ((o.isMesh || o.isInstancedMesh) && o.visible) { let p = o.parent, v = true; while (p) { if (!p.visible) v = false; p = p.parent; } if (v) keep.push(o); } });
    let nInst = 0;
    for (const o of keep) {
      o.updateWorldMatrix(true, false);
      const mats = Array.isArray(o.material) ? o.material : [o.material];
      if (mats.some(m => !m || !(m.isMeshStandardMaterial || m.isMeshBasicMaterial))) continue;
      if (o.isInstancedMesh && o.instanceColor) {
        const byCol = new Map(), c = new THREE.Color(), mm = new THREE.Matrix4();
        for (let i = 0; i < o.count; i++) { o.getColorAt(i, c); const k = c.getHexString(); if (!byCol.has(k)) byCol.set(k, []); byCol.get(k).push(i); }
        for (const [k, ids] of byCol) {
          const m2 = o.material.clone(); m2.color.multiply(new THREE.Color('#' + k)); m2.name = (o.material.name || 'm') + '_' + k;
          const im = new THREE.InstancedMesh(o.geometry, m2, ids.length);
          ids.forEach((i, j) => { o.getMatrixAt(i, mm); im.setMatrixAt(j, mm); });
          im.matrix.copy(o.matrixWorld); im.matrixAutoUpdate = false; root.add(im); nInst += ids.length;
        }
      } else {
        const c2 = o.isInstancedMesh ? new THREE.InstancedMesh(o.geometry, o.material, o.count) : new THREE.Mesh(o.geometry, o.material);
        if (o.isInstancedMesh) { c2.instanceMatrix.copy(o.instanceMatrix); nInst += o.count; }
        c2.matrix.copy(o.matrixWorld); c2.matrixAutoUpdate = false; c2.name = (o.userData.ids && o.userData.ids[0] || '').slice(0, 60); root.add(c2);
      }
    }
    say(`exporting ${root.children.length} meshes, ${nInst} instances...`);
    const glb = await new GLTFExporter().parseAsync(root, {binary: true, onlyVisible: false, maxTextureSize: 2048});
    const put = (name, body) => fetch('/upload/' + name, {method: 'PUT', body});
    await put('views.json', JSON.stringify({views, sun: SUN.toArray(), hdri: 'assets/sky.hdr', skyRot: scene.backgroundRotation.y, site: D.site}));
    await put('model.glb', glb);
    say(`EXPORT DONE ${(glb.byteLength / 1e6).toFixed(1)} MB`);
  } catch (e) { say('EXPORT FAILED ' + e); console.error(e); }
})();
// ---------------- hover ----------------
const ray = new THREE.Raycaster(), ms = new THREE.Vector2(), tip = document.getElementById('tip');
canvas.addEventListener('pointermove', e => {
  ms.set(e.clientX / innerWidth * 2 - 1, -e.clientY / innerHeight * 2 + 1); ray.setFromCamera(ms, camera);
  const objs = layers.filter(l => l.obj.visible && l.kind !== 'slab').map(l => l.obj).concat(st.iss ? issG.children : []);
  const h = ray.intersectObjects(objs, false)[0];
  if (h) { const u = h.object.userData; tip.textContent = (u.ids[h.instanceId ?? 0] || u.ids[0] || '') + (u.owner ? '  [' + u.owner + ']' : ''); tip.style.display = 'block'; tip.style.left = e.clientX + 14 + 'px'; tip.style.top = e.clientY + 10 + 'px'; }
  else tip.style.display = 'none';
});
// exploded-view labels
const lbs = [0,1,2].map(i => document.getElementById('lb' + i));
const lbTxt = [['STRUCT1','STRUCT2'],['MEP1','MEP2'],['ARCH1','ARCH2']];
lbs.forEach((l, i) => l.querySelector('small').textContent = lbTxt[i].map(a => a + ' ' + D.counts[a].toLocaleString()).join('  ·  '));
function labels() {
  lbs.forEach((l, i) => {
    if (!st.explode) { l.style.display = 'none'; return; }
    const p = G2(mn[0] - 4, -C.z + 6, 0.6 + 3 + st.explode * (EXD * (2 - i) + EXF * 2)).project(camera);
    l.style.display = 'block'; l.style.left = ((p.x + 1) / 2 * innerWidth - 150) + 'px'; l.style.top = ((1 - p.y) / 2 * innerHeight) + 'px';
  });
}
// post-processing: multisampled HDR target -> ground-truth ambient occlusion -> tone mapping
const NOAO = location.search.includes('noao');
const NO_AO = new Set();
const rt = new THREE.WebGLRenderTarget(16, 16, {type: THREE.HalfFloatType, samples: 4});
const composer = new EffectComposer(renderer, rt);
composer.addPass(new RenderPass(scene, camera));
const gtao = new GTAOPass(scene, camera, 16, 16);
gtao.updateGtaoMaterial({radius: 1.0, distanceExponent: 1.4, thickness: 1.5, scale: 1.4, samples: 16});   // contact shadows under desks, chairs, stools
gtao.updatePdMaterial({lumaPhi: 10, depthPhi: 2, normalPhi: 3, radius: 6, rings: 2, samples: 16});
gtao.blendIntensity = 1.0; gtao.enabled = !NOAO;
{ const ov = gtao._overrideVisibility.bind(gtao);      // cut-out cards (far trees) would show as AO rectangles: keep them out of the AO pass
  gtao._overrideVisibility = () => { ov(); for (const o of NO_AO) if (o.visible) { o.visible = false; gtao._visibilityCache.push(o); } }; }
composer.addPass(gtao);
const bloom = new UnrealBloomPass(new THREE.Vector2(16, 16), 0.12, 0.35, 1.6);   // light panels, glints off glass and metal
composer.addPass(bloom); composer.addPass(new OutputPass());
const GRADE = new ShaderPass({      // camera look: gentle filmic contrast, warm highlights / cool shadows, vignette, fine grain
  uniforms: {tDiffuse: {value: null}, t: {value: 0}},
  vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
  fragmentShader: `uniform sampler2D tDiffuse; uniform float t; varying vec2 vUv;
    float h(vec2 p){ return fract(sin(dot(p, vec2(12.9898, 78.233)) + t) * 43758.5453); }
    void main(){ vec3 c = texture2D(tDiffuse, vUv).rgb;
      float l = dot(c, vec3(.2126, .7152, .0722));
      c = mix(vec3(l), c, .96);                                          // Neutral keeps colour: pull back slightly
      c = mix(c * vec3(.97, .99, 1.03), c * vec3(1.03, 1.0, .96), smoothstep(.2, .8, l));   // split tone
      c = c + (c - .5) * .06 * (1. - abs(c - .5) * 2.);                  // soft S-curve
      vec2 d = vUv - .5; c *= 1. - .28 * smoothstep(.35, .95, length(d * vec2(1.1, 1.)));   // lens vignette
      c += (h(vUv * 917.) - .5) * .005;                                  // film grain (barely there: more read as noise on the walls)
      gl_FragColor = vec4(clamp(c, 0., 1.), 1.); }`});
composer.addPass(GRADE);
window.R = {renderer, composer, sun, hemi, amb, gtao, bloom, GRADE, GROUND, SUN, pmrem};
function resize() { const w = innerWidth, h = innerHeight; renderer.setSize(w, h, false); composer.setPixelRatio(renderer.getPixelRatio()); composer.setSize(w, h);
  camera.aspect = w / h; camera.updateProjectionMatrix(); }
addEventListener('resize', resize); resize();
const hash = location.hash.slice(1);
camera.position.copy(G2(C.x + 90, -C.z - 120, 70)); controls.target.copy(C);
if (location.search.includes('clean')) { document.getElementById('panel').style.display = 'none'; }
if (hash.startsWith('walk=')) { const s = D.spots[+hash.slice(5).split(',')[0]]; startWalk(s); const [, y, pt] = hash.split(','); if (y) W.yaw += +y; if (pt) W.pitch = +pt; }
else { st.view = V[hash] ? hash : 'ext'; V[st.view](); }
document.getElementById('busy').remove();
if (location.search.includes('selftest')) {     // L6 audit hook: measured sizes of every 3D model as built
  const pre = document.createElement('pre'); pre.id = 'selftest';
  pre.textContent = JSON.stringify(Object.fromEntries(Object.entries(MODEL_BOUNDS()).map(([k, b]) => {
    const u = b.reduce((a, x) => a.union(x), b[0].clone()); return [k, [u.min.x, u.min.y, u.min.z, u.max.x, u.max.y, u.max.z].map(v => +v.toFixed(3))]; })));
  document.body.appendChild(pre);
}

// ---------------- surface detail: no surface is ever one flat colour ----------------
// Flat-colour materials get world-space procedural grain: colour variation, roughness variation and a real bump
// (lighting changes across the surface), tuned per family (brushed metal, dark plastic / fabric, paint / laminate).
// Photo-textured materials get large-scale tonal variation only, so a wide wall or floor never reads as one value.
// Fine grain fades out with distance (fwidth) so it never shimmers.
const SD_SKIP = new WeakSet();
const SD_GLSL = `
varying vec3 vSdW;
uniform vec4 sdA;   // fine freq, colour amp, roughness amp, bump
uniform vec4 sdB;   // macro freq, macro amp, streak (0..1), seed
float sdH(vec3 p) { p = fract(p * .1031); p += dot(p, p.zyx + 31.32); return fract((p.x + p.y) * p.z); }
float sdN(vec3 p) { vec3 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
  return mix(mix(mix(sdH(i), sdH(i + vec3(1,0,0)), f.x), mix(sdH(i + vec3(0,1,0)), sdH(i + vec3(1,1,0)), f.x), f.y),
             mix(mix(sdH(i + vec3(0,0,1)), sdH(i + vec3(1,0,1)), f.x), mix(sdH(i + vec3(0,1,1)), sdH(i + vec3(1,1,1)), f.x), f.y), f.z); }
float sdF(vec3 p) { return .5 * sdN(p) + .3 * sdN(p * 2.07 + 17.1) + .2 * sdN(p * 4.13 + 5.3); }
vec3 sdPerturb(vec3 sp, vec3 n, vec2 dH, float fd) {
  vec3 sx = normalize(dFdx(sp)), sy = normalize(dFdy(sp)); vec3 r1 = cross(sy, n), r2 = cross(n, sx);
  float det = dot(sx, r1) * fd; vec3 g = sign(det) * (dH.x * r1 + dH.y * r2); return normalize(abs(det) * n - g); }
`;
function sdParams(m) {
  if (m.map || m.normalMap) {                                   // photo-textured: soft tonal drift (+ fine grain on mineral finishes)
    if (/plaster/.test(m.userData.tex || '')) return [[5, .035, .2, .004], [.45, .11, 0, 0]];      // walls: broad trowel mottling, no fine speckle
    if (/ceiling|concrete/.test(m.userData.tex || '')) return [[12, .045, .25, .006], [.3, .10, 0, 0]];   // softer: texture without sand
    if (m.userData.tex === 'grass') return [[0, 0, 0, 0], [.06, .16, .3, 0]];                      // lawn: drier / greener patches, less saturated
    return [[0, 0, 0, 0], [.32, .07, 0, 0]];
  }
  const c = m.color || new THREE.Color(1, 1, 1), lum = .2126 * c.r + .7152 * c.g + .0722 * c.b, met = m.metalness || 0;
  if (met >= .5) return [[70, .06, .18, .006], [.6, .05, 1, 0]];            // brushed / galvanised metal: soft streaks, no glitter
  if ((m.roughness ?? 1) < .35 || m.clearcoat > 0) return [[60, .05, .3, .004], [.7, .05, 0, 0]];   // glossy: ceramic, gloss paint, glass-like plastic
  if (lum < .05) return [[190, .14, .30, .016], [.7, .06, 0, 0]];           // dark matt plastic, fabric, rubber: fine grain
  if (lum < .35) return [[110, .12, .30, .022], [.7, .06, 0, 0]];           // mid tones: painted, fabric, timber-ish
  if (lum > .8) c.multiplyScalar(.9);                                       // near-white: leave headroom so the grain shows
  return [[38, .08, .35, .03], [.8, .05, 0, 0]];                            // light paint / laminate: fine grain + soft mottling
}
function sdPatch(m) {
  if (!m || !m.isMeshStandardMaterial || m.userData.sd || SD_SKIP.has(m)) return;
  if (m.transparent || m.transmission > 0 || m.alphaTest > 0 || m.emissiveMap || m.wireframe) return;
  if (m.emissive && m.emissive.getHex() && m.emissiveIntensity > .5) return;  // lights / exit signs stay clean
  const [a, b] = sdParams(m); m.userData.sd = true;
  const A = new THREE.Vector4(...a), Bv = new THREE.Vector4(b[0], b[1], b[2], Math.random() * 50);
  m.userData.sdA = A; m.userData.sdB = Bv;
  m.onBeforeCompile = sh => {
    sh.uniforms.sdA = {value: A}; sh.uniforms.sdB = {value: Bv};
    sh.vertexShader = 'varying vec3 vSdW;\n' + sh.vertexShader.replace('#include <project_vertex>', `#include <project_vertex>
      vec4 sdw = vec4(transformed, 1.0);
      #ifdef USE_INSTANCING
        sdw = instanceMatrix * sdw;
      #endif
      vSdW = (modelMatrix * sdw).xyz;`);
    sh.fragmentShader = SD_GLSL + sh.fragmentShader
      .replace('#include <color_fragment>', `#include <color_fragment>
        float sdFw = length(fwidth(vSdW));
        vec3 sdP = (vSdW + sdB.w) * sdA.x * mix(vec3(1.), vec3(1., .04, 1.), sdB.z);
        float sdFade = sdA.x > 0. ? 1. - smoothstep(.35, 1.1, sdFw * sdA.x * mix(1., .25, sdB.z)) : 0.;
        float sdFine = sdA.x > 0. ? sdF(sdP) : .5;
        float sdMac = .6 * sdN((vSdW + sdB.w) * sdB.x) + .4 * sdN((vSdW + sdB.w) * sdB.x * 3.1 + 9.7);
        diffuseColor.rgb *= max(0., 1. + sdA.y * ((sdFine - .5) * 2. - .4) * sdFade + sdB.y * ((sdMac - .5) * 2. - .4));   // biased darker: survives on bright, clipped surfaces
        if (sdA.x == 0. && sdB.z > 0.) {                                                // lawn: tone down + straw-coloured dry patches
          float sdL = dot(diffuseColor.rgb, vec3(.2126, .7152, .0722));
          diffuseColor.rgb = mix(diffuseColor.rgb, vec3(sdL), sdB.z) * mix(vec3(1.), vec3(1.12, 1.03, .78), smoothstep(.45, .8, sdMac)); }`)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
        roughnessFactor = clamp(roughnessFactor * (1. + sdA.z * (sdFine - .5) * 2. * sdFade), .04, 1.);`)
      .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
        if (sdA.w > 0.) normal = sdPerturb(-vViewPosition, normal, vec2(dFdx(sdFine), dFdy(sdFine)) * sdA.w * 40. * sdFade, faceDirection);`);
  };
  m.customProgramCacheKey = () => 'sd1';
  m.needsUpdate = true;
}
function sdAll() {
  for (const m of Object.values(COORD)) SD_SKIP.add(m);           // Agent-colour style stays diagrammatic
  SD_SKIP.add(glassC);
  const seen = new Set();
  const visit = m => { for (const x of (Array.isArray(m) ? m : [m])) if (x && !seen.has(x)) { seen.add(x); sdPatch(x); } };
  for (const L of layers) visit(L.real);
  scene.traverse(o => { if (o.isMesh && !(o.userData && o.userData.isCoord)) visit(o.material); });
}
window.sdAll = sdAll;
if (!location.search.includes('export')) sdAll();
// adaptive resolution: hold ~40 fps on any GPU. Each second the average frame time nudges the pixel ratio between
// 0.55 and the screen's own (max 1.5); a still view is re-rendered at full sharpness after 0.6 s.
const DRS = {max: Math.min(devicePixelRatio, GAME ? 1.0 : 1.5), n: 0, acc: 0, last: 0, still: 0, cam: new THREE.Matrix4(), ao: true, moving: false};
DRS.pr = DRS.max;                                    // learned ratio while moving; a still view always gets DRS.max
function drs(t) {
  const dt = DRS.last ? t - DRS.last : 16; DRS.last = t; if (dt > 1500 || location.search.includes('export')) return;  // tab was hidden / export
  const moving = DRS.moving = !DRS.cam.equals(camera.matrixWorld); DRS.cam.copy(camera.matrixWorld);
  if (!moving) { if ((DRS.still += dt) > 600) setPR(DRS.max); return; }
  DRS.still = 0; setPR(DRS.pr);
  DRS.acc += dt; if (++DRS.n < 20 && DRS.acc < 800) return;                 // judge every 20 frames or 0.8 s, whichever first
  const avg = DRS.acc / DRS.n; DRS.n = DRS.acc = 0;
  if (avg > 28) { if (DRS.pr <= .75) DRS.ao = false; DRS.pr = Math.max(.55, DRS.pr * Math.sqrt(25 / avg)); }   // slow GPU: AO off while moving too
  else if (avg < 18) { if (!DRS.ao && DRS.pr >= .9) DRS.ao = true; else DRS.pr = Math.min(DRS.max, DRS.pr * 1.12); }
}
function setPR(p) { p = Math.round(p * 20) / 20; if (p !== renderer.getPixelRatio()) { renderer.setPixelRatio(p); resize(); } }
// ---------------- people: CC0 Quaternius figures dressed by tools/make_people.py, placed by ubt/people.py ----------------
// seated on real chairs, talking groups beside the flow, walkers along one side of corridors. Not solid: never block a route.
const PEOPLE = new THREE.Group(); PEOPLE.visible = false; scene.add(PEOPLE); const PPL = [];
const PC = {top: ['#7a2b24', '#e9e5dc', '#2f4a3b', '#3a4e7a', '#c9a36a', '#55595f', '#1f2328', '#8a8f96', '#6d2f4f', '#d8cdb8', '#2b5c7a', '#a14a2a'],
  bot: ['#24303f', '#3b342b', '#1d1e22', '#62666c', '#2e3d55', '#4a4237', '#151618', '#7b6d58'],
  shoe: ['#141414', '#f0eeea', '#3a2a20', '#2a2d33', '#8a8f96'],
  hair: ['#2a1d14', '#4a3222', '#0f0d0c', '#7a5a3a', '#b59a6e', '#1c1410', '#5e4630'],
  skin: ['#f6e7dc', '#ead1bd', '#d3ab8c', '#b88a6a', '#8f6a52', '#6e4f3c']};
const blobMat = new THREE.MeshBasicMaterial({color: '#000', transparent: true, opacity: .42, depthWrite: false, toneMapped: false,
  map: canvasTex(64, 64, (g, w, h) => { const r = g.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, w / 2); r.addColorStop(0, 'rgba(255,255,255,1)'); r.addColorStop(1, 'rgba(255,255,255,0)'); g.fillStyle = r; g.fillRect(0, 0, w, h); })});
blobMat.alphaMap = blobMat.map; blobMat.map = null;
const blobGeo = new THREE.PlaneGeometry(.8, .8).rotateX(-Math.PI / 2);
function hashRnd(seed) { let x = (seed * 2654435761) >>> 0; return () => { x ^= x << 13; x >>>= 0; x ^= x >> 17; x ^= x << 5; x >>>= 0; return (x % 100000) / 100000; }; }
function makePerson(src, p) {
  const o = SkeletonUtils.clone(src.scene), R = hashRnd(p.v + 1), pick = a => a[Math.floor(R() * a.length)];
  const top = pick(PC.top), bot = pick(PC.bot), shoe = pick(PC.shoe), hair = pick(PC.hair), skin = pick(PC.skin), tee = R() < .35;
  const hairs = [];
  o.traverse(m => { if (!m.isMesh) return; m.castShadow = false; m.receiveShadow = true; m.frustumCulled = false;
    if (/^Hair_/.test(m.name)) hairs.push(m);
    const one = !Array.isArray(m.material);
    m.material = [].concat(m.material).map(mt => { mt = mt.clone(); const n = mt.name;
      if (/^Top|^Sleeve/.test(n)) { mt.color.set(top); mt.roughness = .9; }
      if (/^Sleeve/.test(n) && tee) { mt.color.set(skin).multiply(new THREE.Color('#e6b597')); mt.roughness = .6; }
      if (/^Trousers/.test(n)) { mt.color.set(bot); mt.roughness = .85; }
      if (/^Shoes/.test(n)) mt.color.set(shoe);
      if (/^Hair/.test(n) || /^MI_Hair/.test(n)) mt.color.set(hair);
      if (/Superhero/.test(n)) mt.color.set(skin);
      if (/Eyes/.test(n)) { mt.roughness = .45; mt.envMapIntensity = .25; mt.color.set('#b8b4ae'); }
      return mt; });
    if (one) m.material = m.material[0]; });
  const hk = Math.floor(R() * (hairs.length + (p.g === 'm' ? 0 : 0))); hairs.forEach((h, k) => h.visible = k === hk);
  const s = 0.94 + R() * .1; o.scale.setScalar(s);                       // heights roughly 1.62 - 1.85 m
  o.position.set(p.p[0], p.p[1], p.p[2]); o.rotation.y = p.r;
  const blob = new THREE.Mesh(blobGeo, blobMat); blob.position.y = .012; blob.renderOrder = 2; if (p.t === 'sit') blob.scale.setScalar(.8); o.add(blob);
  const mixer = new THREE.AnimationMixer(o), clip = src.animations.find(a => a.name === p.a) || src.animations[0];
  const act = mixer.clipAction(clip); act.play(); act.time = R() * clip.duration; act.timeScale = .9 + R() * .2;
  const P = {p, o, mixer, act, src, idle: null, s};
  if (p.t === 'walk') { P.a = new THREE.Vector3(p.w[0][0], p.p[1], p.w[0][1]); P.b = new THREE.Vector3(p.w[1][0], p.p[1], p.w[1][1]);
    P.L = P.a.distanceTo(P.b); P.u = p.s * 2 * P.L; P.v = (p.a === 'Walk_Formal_Loop' ? 1.15 : 1.25) * s;
    P.idle = mixer.clipAction(src.animations.find(a => a.name === 'Idle_Loop')); }
  PEOPLE.add(o); PPL.push(P);
}
if (!location.search.includes('export') && D.people && D.people.length) {
  const gl = new GLTFLoader();
  Promise.all(['assets/people_m.glb', 'assets/people_f.glb'].map(u => gl.loadAsync(u))).then(([m, f]) => {
    for (const p of D.people) makePerson(p.g === 'm' ? m : f, p);
    window.PPL = PPL; renderer.shadowMap.needsUpdate = true;
  }).catch(e => console.warn('people not loaded', e));
}
const _pv = new THREE.Vector3(), _pd = new THREE.Vector3();
let pplT = 0;
function updPeople(t) {
  const on = st.style === 'real' && !st.explode && st.agents.ARCH2 && !W.noPeople;
  PEOPLE.visible = on && PPL.length > 0; if (!PEOPLE.visible) { pplT = t; return; }
  const dt = Math.min(.1, (t - pplT) / 1000); pplT = t;
  const cam = camera.position;
  for (const P of PPL) {
    const vis = lvOK(P.p.l) && !P.hide; P.o.visible = vis; if (!vis) continue;
    const far = P.o.position.distanceToSquared(cam);
    if (P.p.t === 'walk') {                                   // back and forth; stop politely when the visitor is right ahead
      const fwd = P.u < P.L, from = fwd ? P.a : P.b, to = fwd ? P.b : P.a;
      _pd.subVectors(to, from).normalize();
      _pv.subVectors(cam, P.o.position); _pv.y = 0;
      const block = W.on && _pv.length() < 1.6 && _pv.dot(_pd) > 0.3 && Math.abs(cam.y - EYE - P.o.position.y) < 1;
      if (block !== !!P.stopped) { P.stopped = block; if (block) { P.idle.reset().fadeIn(.3).play(); P.act.fadeOut(.3); } else { P.act.reset().fadeIn(.3).play(); P.idle.fadeOut(.3); } }
      if (!block) P.u = (P.u + P.v * dt) % (2 * P.L);
      const d = P.u < P.L ? P.u : 2 * P.L - P.u;
      P.o.position.lerpVectors(P.a, P.b, d / P.L);
      const yaw = Math.atan2(_pd.x, _pd.z); P.o.rotation.y += Math.atan2(Math.sin(yaw - P.o.rotation.y), Math.cos(yaw - P.o.rotation.y)) * Math.min(1, dt * 6);
    }
    if (far < 900) P.mixer.update(dt);                         // animate within 30 m; beyond that a held pose is invisible
    else if (far < 3600 && (t | 0) % 4 === 0) P.mixer.update(dt * 4);
  }
}
window.updPeople = updPeople;
// fittings that would float: up to 1.6 m below a ceiling / slab they get two suspension cables (pendants); in an open
// void (atrium, stairwell) with nothing within 1.6 m above they are removed
{
  const M = new THREE.Matrix4(), v = new THREE.Vector3(), rc = new THREE.Raycaster(), UPV = V3(0, 1, 0), cab = [];
  const over = layers.filter(l => ['ceiling', 'slab', 'roof'].includes(l.kind) || l.kind === 'facade').map(l => l.obj);
  let hung = 0, gone = 0;
  for (const l of layers.filter(l => l.kind === 'light')) {
    const o = l.obj; if (!o.isInstancedMesh) continue; if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
    const bb = o.geometry.boundingBox;
    for (let i = 0; i < o.count; i++) {
      o.getMatrixAt(i, M); const W2 = M.clone().premultiply(o.matrixWorld); v.set(0, bb.max.y, 0).applyMatrix4(W2);
      rc.set(V3(v.x, v.y + 0.01, v.z), UPV); rc.far = 1.6; const h = rc.intersectObjects(over, false)[0];
      if (h && h.distance < 0.08) continue;
      if (!h) { M.makeTranslation(0, -1000, 0); o.setMatrixAt(i, M); gone++; continue; }
      const ex = V3(bb.max.x * 0.8, 0, 0).applyMatrix4(W2).sub(V3(0, 0, 0).applyMatrix4(W2)), L = h.distance + 0.02;
      for (const sgn of [-1, 1]) { const g = new THREE.CylinderGeometry(0.003, 0.003, L, 4); g.translate(v.x + ex.x * sgn, v.y + L / 2, v.z + ex.z * sgn); cab.push(g); }
      hung++;
    }
    o.instanceMatrix.needsUpdate = true; o.computeBoundingBox && o.computeBoundingBox();
  }
  if (cab.length) { const m = new THREE.Mesh(mergeGeometries(cab), REAL.steel); m.userData = {ids: ['pendant cables']}; scene.add(m); }
  console.log('[lights] pendant cables', hung, 'removed in voids', gone);
}
if (GAME) document.body.classList.add('game');
window.G3 = {THREE, scene, camera, renderer, composer, W, startWalk, stopWalk, layers, D, PPL, PEOPLE, sun, hemi, amb, RIG, placeRig, GRADE, bloom, gtao,
  roomEnv, get skyEnv() { return skyEnv; }, EYE, WT, walkSets, SkeletonUtils, GLTFLoader, st, apply, V, G2, sunFrame, controls, fly, site, drs: DRS};
renderer.setAnimationLoop(t => { if (window.PAUSE3D) return; drs(t); if (W.on) walkStep(t); else if (!W.hold) { if (anim) anim(t); controls.update(); } labels(); updPeople(t);
  if (window.GAME_TICK) window.GAME_TICK(t);
  if (st.style === 'real') { gtao.enabled = !NOAO && !GAME && (DRS.ao || !DRS.moving); GRADE.uniforms.t.value = (t % 1000) / 1000; composer.render(); } else renderer.render(scene, camera); });
</script></body></html>"""

if __name__ == "__main__":
    main()
