"""Room-by-room services fit-out for MEP1 (air, heat, water) and MEP2 (light, power, data, life safety).
Quantities come from ubt/services.py (EN 16798 / EN 12464 / EN 12831 / BS 5839 / EN 1838 / BS 6465).
Every ceiling terminal claims its own 600 grid slot through CeilingSlots, so nothing shares a tile."""
import math
from shapely.geometry import Point, box as sbox
from shapely.ops import unary_union
from .. import brief as B
from .. import services as SV
from ..model import lvl_z, grid_pts
from .common import rooms, room_poly

ENCLOSED = {"lecture", "computer", "studio", "lab", "library", "office", "wc", "kitchen", "amph"}
CEIL_T = {"light", "diffuser", "grille", "detector", "sensor", "sprinkler", "ap", "emergency"}


class CeilingSlots:
    """Plan footprints of ceiling terminals in one room; claim() finds the nearest free spot."""
    def __init__(self, m, rm):
        self.m, self.rm = m, rm
        self.poly = room_poly(rm)
        self.inner = self.poly.buffer(-0.45)
        wells = [sbox(*w) for w in B.stair_well(rm["level"]) + B.stair_zone(rm["level"])] if rm["zone"] == "C" else []
        self.well = unary_union(wells) if wells else None        # open stairwell: nothing to fix to
        if wells and rm.get("meta", {}).get("rtype") == "stair":
            self.well = self.poly                                   # stair core has no suspended ceiling at all
        self.taken = [sbox(e["bb"][0], e["bb"][1], e["bb"][3], e["bb"][4]) for e in m.els.values()
                      if e["type"] in CEIL_T and e["zone"] == rm["zone"] and e["level"] == rm["level"]
                      and self.poly.buffer(0.3).intersects(sbox(e["bb"][0], e["bb"][1], e["bb"][3], e["bb"][4]))]
        self.taken += [sbox(e["bb"][0] - 0.1, e["bb"][1] - 0.1, e["bb"][3] + 0.1, e["bb"][4] + 0.1) for e in m.els.values()
                       if e["type"] == "lift" and e["zone"] == rm["zone"] and e["level"] == rm["level"]]   # lift shaft: no ceiling here

    def free(self, u, v, half, clear=0.12, avoid=()):
        f = sbox(u - half, v - half, u + half, v + half)
        if not self.inner.buffer(0.15).contains(f):
            return False
        if self.well is not None and f.buffer(0.05).intersects(self.well):
            return False
        if any(f.distance(t) < clear for t in self.taken):
            return False
        return all(math.hypot(u - a, v - b) >= r for a, b, r in avoid)

    def claim(self, u, v, half, clear=0.12, avoid=(), reach=3.0):
        best = None
        for (pu, pv) in [(u, v)] + [(u + du * 0.3, v + dv * 0.3) for du in range(-10, 11) for dv in range(-10, 11)]:
            d = math.hypot(pu - u, pv - v)
            if d > reach or (best and d >= best[0]):
                continue
            if self.free(pu, pv, half, clear, avoid):
                best = (d, pu, pv)
        if best:
            _, pu, pv = best
            self.taken.append(sbox(pu - half, pv - half, pu + half, pv + half))
            return pu, pv
        return None


def ceil_z(m, rm):
    for c in m.els.values():
        if c["type"] == "ceiling" and c["meta"].get("room") == rm["id"]:
            return c["bb"][2] - 0.02
    if rm["zone"] == "A":
        return B.AMPH_ROOF - 1.7
    return soffit(rm)


def soffit(rm):
    """Underside of the slab over a room without a suspended ceiling (fittings are surface-mounted here)."""
    return lvl_z(rm["level"])[1] - B.SLAB_T


def room_need(m, rm):
    seats = sum((f["meta"].get("seats") or 0) for f in m.els.values() if f["type"] == "furniture" and f["meta"].get("room") == rm["id"])
    if not seats:                                                         # furniture not drawn yet (ARCH2 runs later)
        seats = {"lecture": int(rm["meta"]["area"] * 0.62), "computer": int(rm["meta"]["area"] * 0.33),
                 "studio": int(rm["meta"]["area"] * 0.45), "library": int(rm["meta"]["area"] * 0.13),
                 "buffet": int(rm["meta"]["area"] * 0.6), "amph": 312}.get(rm["meta"]["rtype"], 0)
    desks = int(math.ceil(rm["meta"]["area"] * 0.1)) if rm["meta"]["rtype"] == "office" else 0
    return SV.need(rm, seats, desks, room_poly(rm).length * 0.6)


def _count(m, rm, typ, system=None, kind=None):
    return sum(1 for e in m.els.values() if e["type"] == typ and e["meta"].get("room") == rm["id"]
               and (system is None or e.get("system") == system) and (kind is None or kind in (e["meta"].get("kind") or "")))


def _doors(m, rm):
    p = room_poly(rm).buffer(0.35)
    return [d for d in m.els.values() if d["type"] == "door" and d["zone"] == rm["zone"] and d["level"] == rm["level"]
            and p.intersects(sbox(d["bb"][0], d["bb"][1], d["bb"][3], d["bb"][4]))]


def _perimeter_points(rm, spacing, doors, start=0.6):
    """Points along the inside of the room boundary every `spacing` m, clear of doors; with the wall normal."""
    poly = room_poly(rm)
    pts = list(poly.exterior.coords)
    out = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        L = math.hypot(x1 - x0, y1 - y0)
        if L < 1.2:
            continue
        tx, ty = (x1 - x0) / L, (y1 - y0) / L
        nx, ny = -ty, tx                                                  # inward normal for CCW rings
        if not poly.contains(Point((x0 + x1) / 2 + nx * 0.2, (y0 + y1) / 2 + ny * 0.2)):
            nx, ny = -nx, -ny
        s = start
        while s < L - start + 1e-6:
            u, v = x0 + tx * s + nx * 0.03, y0 + ty * s + ny * 0.03
            if all(sbox(d["bb"][0], d["bb"][1], d["bb"][3], d["bb"][4]).distance(Point(u, v)) > 0.5 for d in doors):
                out.append((u, v, abs(tx) > abs(ty)))
            s += spacing
    return out


# ============================================================ MEP1: air, heat, water
def mep1(m, owner="MEP1"):
    for rm in rooms(m):
        n = room_need(m, rm)
        t, lv, zone = rm["meta"]["rtype"], rm["level"], rm["zone"]
        z0 = lvl_z(lv)[0] if lv in B.LEVEL else B.AMPH_FLOOR[0]
        poly = room_poly(rm)
        slots = CeilingSlots(m, rm)
        zc = ceil_z(m, rm)
        if t == "amph":
            _amph(m, rm, n, owner)
            continue
        # -- supply: top up diffusers on the room's SA run (or the room grid where there is no run) --
        have = _count(m, rm, "diffuser", "SA")
        run = [e for e in m.els.values() if e["type"] == "duct" and e.get("system") == "SA" and e["meta"].get("room") == rm["id"] and e["meta"].get("role") == "run"]
        for i in range(max(0, n["diffusers"] - have)):
            if run:
                r = run[0]["bb"]
                lat = (r[1] + r[4]) / 2
                tgt = (r[0] + (r[3] - r[0]) * (i + 0.5) / max(1, n["diffusers"] - have), lat)
            else:
                g = grid_pts(poly, 4.0) or [(poly.centroid.x, poly.centroid.y)]
                tgt = g[i % len(g)]
            s = slots.claim(*tgt, 0.3)
            if s:
                u, v = s
                m.add(owner, "diffuser", zone, lv, [u - 0.3, v - 0.3, zc - 0.1, u + 0.3, v + 0.3, zc], system="SA", room=rm["id"], at_ceiling=True,
                      kind=f"600 swirl {SV.DIFFUSER_LS} l/s", src="[EN16798]")
        # -- extract: grilles (G south rooms: transfer grilles into the corridor extract) --
        have = _count(m, rm, "grille", "EA")
        transfer = any("transfer" in (e["meta"].get("kind") or "") for e in m.els.values() if e["type"] == "grille" and e["meta"].get("room") == rm["id"])
        for i in range(max(0, n["grilles"] - have)):
            if transfer:
                tg = next(e for e in m.els.values() if e["type"] == "grille" and e["meta"].get("room") == rm["id"] and "transfer" in (e["meta"].get("kind") or ""))
                b = tg["bb"]
                du = 0.9 * (i + 1) * (1 if (b[0] + b[3]) / 2 < (rm["bb"][0] + rm["bb"][3]) / 2 else -1)
                m.add(owner, "grille", zone, lv, [b[0] + du, b[1], b[2], b[3] + du, b[4], b[5]], system="EA", room=rm["id"], kind="transfer grille", src="[EN16798]")
                continue
            ea = [e for e in m.els.values() if e["type"] == "grille" and e["meta"].get("room") == rm["id"]]
            if ea:
                b = ea[0]["bb"]
                tgt = ((b[0] + b[3]) / 2 + 2.4 * (i + 1) * (1 if (b[0] + b[3]) / 2 < poly.centroid.x else -1), (b[1] + b[4]) / 2)
            else:
                tgt = (poly.centroid.x + 1.5, poly.centroid.y)
            s = slots.claim(*tgt, 0.3, reach=6.0)
            if s:
                u, v = s
                m.add(owner, "grille", zone, lv, [u - 0.3, v - 0.3, zc - 0.1, u + 0.3, v + 0.3, zc], system="EA", room=rm["id"], at_ceiling=True,
                      kind=f"600 extract {SV.GRILLE_LS} l/s", src="[EN16798]")
        # -- heat: radiators under windows / trench convectors in glazed lobbies --
        have = _count(m, rm, "radiator", "LTHW")
        need_r = n["radiators"]
        if need_r > have:
            ext = [e for e in m.els.values() if e["type"] == "radiator" and e["meta"].get("room") == rm["id"]]
            lobby = t in ("lobby", "corridor", "library") or not ext
            pts = _perimeter_points(rm, 1.6, _doors(m, rm), start=0.9)
            if ext:   # same wall as the existing radiators
                ey = (ext[0]["bb"][1] + ext[0]["bb"][4]) / 2
                pts = [p for p in pts if abs(p[1] - ey) < 0.4 and p[2]] or pts
            taken = [((e["bb"][0] + e["bb"][3]) / 2, (e["bb"][1] + e["bb"][4]) / 2) for e in ext]
            for (u, v, horiz) in pts:
                if have >= need_r:
                    break
                if any(math.hypot(u - a, v - b) < 1.5 for a, b in taken):
                    continue
                hx, hy = (0.6, 0.05) if horiz else (0.05, 0.6)
                if lobby:
                    m.add(owner, "radiator", zone, lv, [u - hx, v - hy, z0 - 0.12, u + hx, v + hy, z0 - 0.005], system="LTHW", room=rm["id"],
                          kind="trench convector 1200 (floor)", src="[EN12831]")
                else:
                    m.add(owner, "radiator", zone, lv, [u - hx, v - hy, z0 + 0.15, u + hx, v + hy, z0 + 0.75], system="LTHW", room=rm["id"],
                          kind="type-22 panel 1200x600", src="[EN12831]")
                taken.append((u, v))
                have += 1
        # -- water: sanitary fittings --
        if t in SV.WATER and not _count(m, rm, "fixture"):
            _fixtures(m, rm, owner, z0)
        if t in SV.WATER:
            _water(m, rm, owner, z0)


def _amph(m, rm, n, owner):
    """Auditorium: under-seat swirl diffusers in the tier risers (displacement), extract high at the back."""
    rows = [e for e in m.els.values() if e["type"] == "furniture" and e["meta"].get("kind") == "auditorium seat row" and e["meta"].get("room") == rm["id"]]
    for e in m.els.values():          # existing ceiling jets belong to this room
        if e["type"] == "diffuser" and e["zone"] == "A" and not e["meta"].get("room"):
            e["meta"]["room"] = rm["id"]
    if _count(m, rm, "diffuser", kind="under-seat"):
        return
    per = 25.0
    need = math.ceil(n["supply_ls"] / per)
    tiers = sorted({round(r["bb"][2], 2) for r in rows}) or [B.AMPH_FLOOR[0] + 0.3 * i for i in range(10)]
    placed = 0
    for zt in tiers:
        for v in [1.4 + i * 1.1 for i in range(15)]:
            if placed >= need:
                break
            r = next((r for r in rows if abs(r["bb"][2] - zt) < 0.01 and r["bb"][1] <= v <= r["bb"][4]), None)
            if not r:
                continue
            u = r["bb"][0] + 0.05
            m.add(owner, "diffuser", "A", "G", [u - 0.1, v - 0.1, zt - 0.02, u + 0.1, v + 0.1, zt], system="SA", room=rm["id"],
                  kind="under-seat swirl 25 l/s (tier riser)", src="[EN16798] displacement")
            placed += 1
    if _count(m, rm, "radiator") < n["radiators"]:
        pts = _perimeter_points(rm, 1.6, _doors(m, rm), start=1.0)
        have = _count(m, rm, "radiator")
        for (u, v, horiz) in pts:
            if have >= n["radiators"]:
                break
            near = [r for r in rows if r["bb"][0] - 1.2 <= u <= r["bb"][3] + 1.2 and r["bb"][1] - 1.2 <= v <= r["bb"][4] + 1.2]
            zf = min([r["bb"][2] for r in near], default=B.AMPH_FLOOR[0])
            hx, hy = (0.6, 0.05) if horiz else (0.05, 0.6)
            m.add(owner, "radiator", "A", "G", [u - hx, v - hy, zf + 0.1, u + hx, v + hy, zf + 0.5], system="LTHW", room=rm["id"],
                  kind="low wall convector 1200 (tier)", src="[EN12831]")
            have += 1
    zt = ceil_z(m, rm) + 0.02
    for i in range(max(0, n["grilles"] - _count(m, rm, "grille", "EA"))):
        v = 1.2 + i * (15.0 / max(1, n["grilles"] - 1))
        u = 11.5                                                   # over the upper tiers: extract where the warm air collects
        m.add(owner, "grille", "A", "G", [u - 0.3, v - 0.3, zt, u + 0.3, v + 0.3, zt + 0.25], system="EA", room=rm["id"],
              at_ceiling=True, kind="ceiling extract 160 l/s (displacement return)", src="[EN16798]")


def _water(m, rm, owner, z0):
    """CW + HW branch from the zone's riser shaft through the ceiling void, dropping in the wet wall;
    DR 110 stack from the trap down to the basement drain (B rooms: under-slab drain to the shaft)."""
    zone, lv = rm["zone"], rm["level"]
    poly = room_poly(rm)
    pipes = [e for e in m.els.values() if e["type"] == "pipe" and e["meta"].get("room") == rm["id"]]
    have = {e["system"] for e in pipes}
    fx = [e for e in m.els.values() if e["type"] == "fixture" and e["meta"].get("room") == rm["id"]]
    # shared stacks (WC core, kitchen) serve the room when one stands within 3 m of its fittings
    for e in m.els.values():
        if e["type"] == "pipe" and e["system"] == "DR" and e["zone"] == zone and e.get("axis") == "z" and e["meta"].get("room") != rm["id"]:
            c = Point((e["bb"][0] + e["bb"][3]) / 2, (e["bb"][1] + e["bb"][4]) / 2)
            if e["bb"][5] >= lvl_z(lv)[0] if lv in B.LEVEL else False:
                if any(sbox(f["bb"][0], f["bb"][1], f["bb"][3], f["bb"][4]).distance(c) < 3.0 for f in fx):
                    sv = e["meta"].setdefault("serves", [])
                    if rm["id"] not in sv:
                        sv.append(rm["id"])
                    have.add("DR")
    if not fx or zone not in ("W", "E"):
        return
    f = max(fx, key=lambda e: e["bb"][0])                     # fixture nearest the shaft (+u)
    fu = (f["bb"][0] + f["bb"][3]) / 2
    wall_v = f["bb"][4] - 0.12 if f["bb"][4] > (rm["bb"][1] + rm["bb"][4]) / 2 else f["bb"][1] + 0.12
    z1 = lvl_z(lv)[1]
    zt = z1 - B.SLAB_T - 0.02
    sh_u = B.SHAFT[zone][0] + 0.2
    for i, sysn in enumerate(("CW", "HW")):
        if sysn in have:
            continue
        v = wall_v + (0.0 if i == 0 else (0.1 if wall_v < (rm["bb"][1] + rm["bb"][4]) / 2 else -0.1))
        u_end = min(fu, min(e["bb"][0] for e in fx)) - 0.1 - 0.15 * i     # staggered drops
        east = u_end > sh_u
        v += (0.22 if wall_v < (rm["bb"][1] + rm["bb"][4]) / 2 else -0.22) if east else 0.0   # rooms past the shaft: own lateral
        u_a, u_b = sorted((u_end, sh_u if not east else B.SHAFT[zone][2] - 0.2))
        m.add(owner, "pipe", zone, lv, [u_a, v - 0.03, zt - 0.06 - i * 0.08, u_b, v + 0.03, zt - i * 0.08], system=sysn, axis="x",
              role="branch", size="28 Cu", room=rm["id"], src="[BS6465]")
        m.add(owner, "pipe", zone, lv, [u_end - 0.03, v - 0.03, z0 + 1.0, u_end + 0.03, v + 0.03, zt - i * 0.08], system=sysn, axis="z",
              role="drop", size="22 Cu", room=rm["id"])
    if "DR" not in have:
        u = fu + 0.5
        north = wall_v < (rm["bb"][1] + rm["bb"][4]) / 2
        v = rm["bb"][1] - 0.1 if north else rm["bb"][4] + 0.1          # inside the corridor wet wall
        zb = lvl_z("B")[0]
        if lv == "B":   # basement is below the sewer: stack to a packaged pump sump in the room
            m.add(owner, "pipe", zone, lv, [u - 0.055, v - 0.055, z0 + 0.05, u + 0.055, v + 0.055, z0 + 0.5], system="DR", axis="z",
                  role="stack", size="110 PP", room=rm["id"], src="[EN12056]")
            su = u + (0.5 if u + 1.0 < rm["bb"][3] else -0.5)
            sv_ = rm["bb"][1] + 0.4 if v < rm["bb"][1] else rm["bb"][4] - 0.4
            m.add(owner, "fixture", zone, lv, [su - 0.3, sv_ - 0.3, z0, su + 0.3, sv_ + 0.3, z0 + 0.05], system="DR", room=rm["id"],
                  kind="packaged pump sump (below sewer level)", src="[EN12050]")
            m.add(owner, "pipe", zone, lv, [su - 0.02, sv_ - 0.02, z0 + 0.05, su + 0.02, sv_ + 0.02, z0 + 0.6], system="DR", axis="z",
                  role="rising main 40", size="40 PE pumped", room=rm["id"])
        else:
            m.add(owner, "pipe", zone, "RISER", [u - 0.055, v - 0.055, zb - 0.35, u + 0.055, v + 0.055, z0 + 0.5], system="DR", axis="z",
                  role="stack", size="110 PP (wet-wall stack)", room=rm["id"], src="[EN12056]")


def _fixtures(m, rm, owner, z0):
    t, zone, lv = rm["meta"]["rtype"], rm["zone"], rm["level"]
    x0, y0, _, x1, y1, _ = rm["bb"]
    add = lambda kind, u0, v0, u1, v1, h: m.add(owner, "fixture", zone, lv, [u0, v0, z0, u1, v1, z0 + h], room=rm["id"], kind=kind, system="CW", src="[BS6465]")
    if t == "wc":
        women = "women" in rm["meta"]["name"].lower()
        # cubicle row on the wall next to the drainage stack (v side nearest the stacks at v 3.8 / 6.6 / 10.2)
        vrow = y1 - 0.38 if women else y0 + 0.38
        k = 0
        u = x1 - 0.6
        n_pans = 5 if women else 2
        while k < n_pans and u > x0 + 2.2:
            add("WC pan (wall-hung) + cistern", u - 0.18, vrow - 0.27, u + 0.18, vrow + 0.27, 0.42)
            u -= 0.95; k += 1
        if not women:
            add("accessible WC + grab rails", x1 - 1.0, y1 - 0.75, x1 - 0.6, y1 - 0.2, 0.46)
            for i in range(3):
                uu = x0 + 2.4 + i * 0.75
                add("urinal", uu - 0.18, y1 - 0.4, uu + 0.18, y1 - 0.05, 0.6)
        vb = y0 + 0.28 if women else y1 - 0.28
        for i in range(3 if women else 2):
            uu = x0 + 0.8 + i * 0.7
            add("wash basin + mixer", uu - 0.25, vb - 0.22, uu + 0.25, vb + 0.22, 0.86)
    elif t == "kitchen":
        for i in range(2):
            add("stainless double sink", x0 + 1.0 + i * 1.6 - 0.6, y1 - 0.65, x0 + 1.0 + i * 1.6 + 0.6, y1 - 0.05, 0.9)
        add("commercial dishwasher", x0 + 4.6, y1 - 0.65, x0 + 5.2, y1 - 0.05, 0.85)
    elif t in ("lab", "studio"):
        # wet wall = the corridor wall (services come from the corridor void), clear of the door
        corr = B.CORR[0] if y1 <= B.CORR[0] + 0.3 else (B.CORR[1] if y0 >= B.CORR[1] - 0.3 else None)
        vw0, vw1 = (y1 - 0.6, y1 - 0.05) if corr == B.CORR[0] else (y0 + 0.05, y0 + 0.6)
        doors = _doors(m, rm)
        kind = "lab sink (chemical-resistant)" if t == "lab" else "clay / model sink"
        k, u = 0, x1 - 1.0
        while k < (2 if t == "lab" else 1) and u > x0 + 0.6:
            if all(abs(u - (d["bb"][0] + d["bb"][3]) / 2) > 1.3 for d in doors):
                add(kind, u - 0.4, vw0, u + 0.4, vw1, 0.9)
                k += 1; u -= 3.0
            else:
                u -= 0.5


# ============================================================ MEP2: light, power, data, life safety
def mep2(m, owner="MEP2", relight=True):
    for rm in rooms(m):
        n = room_need(m, rm)
        t, lv, zone = rm["meta"]["rtype"], rm["level"], rm["zone"]
        z0 = lvl_z(lv)[0] if lv in B.LEVEL else B.AMPH_FLOOR[0]
        zc = ceil_z(m, rm)
        poly = room_poly(rm)
        diffs = [((e["bb"][0] + e["bb"][3]) / 2, (e["bb"][1] + e["bb"][4]) / 2, 1.05) for e in m.els.values()
                 if e["type"] == "diffuser" and e["meta"].get("room") == rm["id"]]
        # -- lighting: re-lay to the lumen-method count, regular grid, clear of MEP1 terminals --
        old = [e["id"] for e in m.els.values() if e["type"] == "light" and e["meta"].get("room") == rm["id"]]
        if relight and len(old) < n["lights"]:
            for i in old:
                m.remove(i)
            slots = CeilingSlots(m, rm)
            step = max(1.2, math.sqrt(rm["meta"]["area"] / max(1, n["lights"])) * 1.05)
            placed = 0
            while True:
                pts = grid_pts(poly, step)
                if len(pts) >= n["lights"] or step <= 1.2:
                    break
                step -= 0.1
            short = []
            for (u, v) in pts:
                s = slots.claim(u, v, 0.3, clear=0.05, reach=0.9)
                if not s:
                    short.append((u, v))
                    continue
                m.add(owner, "light", zone, lv, [s[0] - 0.3, s[1] - 0.3, zc - 0.02, s[0] + 0.3, s[1] + 0.3, zc + 0.08], system="LTG", room=rm["id"],
                      kind=f"LED panel 600 {SV.PANEL_LM} lm 4000 K", lux=n["lux"], src="[EN12464]")
                placed += 1
            for (u, v) in short:                              # crowded tile: take the nearest free tile further out
                if placed >= n["lights"]:
                    break
                s = slots.claim(u, v, 0.3, clear=0.03, reach=4.0)
                if s:
                    m.add(owner, "light", zone, lv, [s[0] - 0.3, s[1] - 0.3, zc - 0.02, s[0] + 0.3, s[1] + 0.3, zc + 0.08], system="LTG", room=rm["id"],
                          kind=f"LED panel 600 {SV.PANEL_LM} lm 4000 K", lux=n["lux"], src="[EN12464]")
                    placed += 1
            if not placed and n["lights"]:                     # ceiling full (tiny link / sliver): one pendant below it
                rp = poly.representative_point()
                m.add(owner, "light", zone, lv, [rp.x - 0.3, rp.y - 0.08, zc - 0.55, rp.x + 0.3, rp.y + 0.08, zc - 0.45], system="LTG", room=rm["id"],
                      kind="LED linear pendant 3000 lm 4000 K", lux=n["lux"], src="[EN12464]")
        slots = CeilingSlots(m, rm)
        # -- smoke detection: every point within 7.5 m of a detector, >= 1 m from supply diffusers --
        dets = [((e["bb"][0] + e["bb"][3]) / 2, (e["bb"][1] + e["bb"][4]) / 2) for e in m.els.values() if e["type"] == "detector" and e["meta"].get("room") == rm["id"]]
        samples = grid_pts(poly, 1.0, margin=0.3) or [(poly.centroid.x, poly.centroid.y)]
        for _ in range(20):
            far = max(samples, key=lambda p: min([math.hypot(p[0] - a, p[1] - b) for a, b in dets] or [99]))
            if min([math.hypot(far[0] - a, far[1] - b) for a, b in dets] or [99]) <= SV.DET_RADIUS:
                break
            tgt = far if not dets else (far[0] * 0.6 + poly.centroid.x * 0.4, far[1] * 0.6 + poly.centroid.y * 0.4)
            s = slots.claim(*tgt, 0.06, avoid=diffs, reach=4.0) or slots.claim(*far, 0.06, avoid=diffs, reach=5.0)
            if not s:
                break
            m.add(owner, "detector", zone, lv, [s[0] - 0.06, s[1] - 0.06, zc - 0.06, s[0] + 0.06, s[1] + 0.06, zc], room=rm["id"], kind="optical smoke detector", src="[BS5839]")
            dets.append(s)
        # -- presence / CO2 sensor in every enclosed occupied room (lighting + demand-controlled ventilation) --
        if t in ENCLOSED and not _count(m, rm, "sensor"):
            c = poly.representative_point()
            s_ = slots.claim(c.x, c.y, 0.05, reach=3.0)
            if s_:
                m.add(owner, "sensor", zone, lv, [s_[0] - 0.05, s_[1] - 0.05, zc - 0.05, s_[0] + 0.05, s_[1] + 0.05, zc], room=rm["id"],
                      kind="presence + CO2 (DCV)", src="[EN16798] DCV")
        # -- Wi-Fi access points --
        for i in range(max(0, n["aps"] - _count(m, rm, "ap"))):
            g = grid_pts(poly, max(4.0, math.sqrt(rm["meta"]["area"] / max(1, n["aps"])))) or [(poly.centroid.x, poly.centroid.y)]
            s = slots.claim(*g[i % len(g)], 0.12, reach=3.0)
            if s:
                m.add(owner, "ap", zone, lv, [s[0] - 0.12, s[1] - 0.12, zc - 0.04, s[0] + 0.12, s[1] + 0.12, zc], system="DATA", room=rm["id"], kind="Wi-Fi 6 access point", src="[S] 1 AP / 30 users")
        # -- emergency luminaires (escape routes + rooms > 60 m2) and exit signs over the exits --
        if n["exit_sign"]:
            k = max(1, math.ceil(rm["meta"]["area"] / 60.0)) if t not in ("corridor", "stair", "lobby") else max(1, math.ceil(poly.length / 2 / 10.0))
            for i in range(max(0, k - _count(m, rm, "emergency"))):
                g = grid_pts(poly, max(3.0, math.sqrt(rm["meta"]["area"] / k))) or [(poly.centroid.x, poly.centroid.y)]
                well = t == "stair" and zone == "C" and B.stair_well(lv)   # ceiling mostly open well: wall bulkhead
                s = None if well else slots.claim(*g[(i * 3) % len(g)], 0.15, reach=3.0)
                if s:
                    m.add(owner, "emergency", zone, lv, [s[0] - 0.08, s[1] - 0.08, zc - 0.05, s[0] + 0.08, s[1] + 0.08, zc], room=rm["id"], kind="recessed emergency downlight 160 mm, 3 h", src="[EN1838]")
                elif well:                                 # on the wall over the foot of flight 1
                    u0r, v0r = poly.bounds[0], poly.bounds[1]
                    ze = lvl_z(lv)[1] - B.SLAB_T - 0.25
                    m.add(owner, "emergency", zone, lv, [u0r + 0.35 + i * 0.5, v0r, ze - 0.15, u0r + 0.65 + i * 0.5, v0r + 0.08, ze], room=rm["id"],
                          kind="wall emergency bulkhead, 3 h", wall=True, src="[EN1838]")
            if not _count(m, rm, "exit sign"):
                ds = _doors(m, rm)[:3]
                for d in ds:
                    b = d["bb"]
                    cu, cv = (b[0] + b[3]) / 2, (b[1] + b[4]) / 2
                    hu, hv = (0.18, 0.02) if (b[3] - b[0]) >= (b[4] - b[1]) else (0.02, 0.18)     # 360 x 150 mm sign over the door
                    m.add(owner, "exit sign", zone, lv, [cu - hu, cv - hv, b[5] + 0.08, cu + hu, cv + hv, b[5] + 0.23], room=rm["id"],
                          kind="illuminated exit sign 360x150 (running man)", src="[EN1838]")
                if not ds:                                    # open-plan hall / stair: hanging sign on the escape line
                    c = poly.representative_point()
                    ztop = zc - 0.1 if t != "stair" else z0 + 2.4
                    m.add(owner, "exit sign", zone, lv, [c.x - 0.18, c.y - 0.02, ztop - 0.15, c.x + 0.18, c.y + 0.02, ztop], room=rm["id"],
                          kind="suspended exit sign (running man)" if t != "stair" else "wall exit sign + floor no. (stair)", src="[EN1838]")
        # -- power: double sockets on the walls / floor boxes in computer labs --
        if n["sockets"] and not _count(m, rm, "socket"):
            if t == "computer":
                fb = _count(m, rm, "floorbox")
                need_fb = math.ceil(n["sockets"] / 4)          # floor box = 4 power + 4 data
                for (u, v) in grid_pts(poly, 2.0)[: max(0, need_fb - fb)]:
                    m.add(owner, "floorbox", zone, lv, [u - 0.15, v - 0.15, z0 - 0.08, u + 0.15, v + 0.15, z0], system="DATA", room=rm["id"], kind="floor box 4P+4D", src="[S]")
                for e in m.els.values():
                    if e["type"] == "floorbox" and e["meta"].get("room") == rm["id"]:
                        e["meta"]["kind"] = "floor box 4P+4D"
            else:
                val = SV.ROOM.get(t, SV.ROOM["store"])[4][1] or 4.0
                ds = _doors(m, rm)
                pts = _perimeter_points(rm, val, ds)
                while len(pts) < n["sockets"] and val > 0.8:
                    val *= 0.8
                    pts = _perimeter_points(rm, val, ds, start=0.4)
                for (u, v, horiz) in pts[: n["sockets"]]:
                    hx, hy = (0.09, 0.025) if horiz else (0.025, 0.09)
                    m.add(owner, "socket", zone, lv, [u - hx, v - hy, z0 + 0.30, u + hx, v + hy, z0 + 0.39], system="PWR", room=rm["id"],
                          kind="double socket 16 A + USB", src="[S]")


FLUSH = {"diffuser", "grille", "detector", "sensor", "ap", "emergency", "light"}


def snap_terminals(m):
    """Every ceiling terminal sits in its room's ceiling plane (face flush, body above)."""
    zc = {}
    for c in m.els.values():
        if c["type"] == "ceiling" and c["meta"].get("room"):
            zc[c["meta"]["room"]] = c["bb"][2]
    n = 0
    for e in m.els.values():
        k = e["meta"].get("kind") or ""
        if e["type"] not in FLUSH or "under-seat" in k or "transfer" in k or "high-level" in k or e["meta"].get("wall"):
            continue
        rid = e["meta"].get("room")
        if not rid or rid not in m.els:
            continue
        b = e["bb"]
        if rid in zc:                                   # recessed: face in the ceiling plane, body in the plenum
            z = zc[rid]
            h = {"diffuser": .25, "grille": .25, "detector": .05, "sensor": .04, "ap": .04, "emergency": .05, "light": .08}[e["type"]]
            new = [b[0], b[1], z, b[3], b[4], z + h]
            e["meta"]["flush"] = True
        else:                                           # no ceiling: surface-mounted on the concrete soffit
            z = soffit(m.els[rid])
            h = {"diffuser": .25, "grille": .25, "detector": .05, "sensor": .04, "ap": .04, "emergency": .06, "light": .07}[e["type"]]
            new = [b[0], b[1], z - h, b[3], b[4], z]
            e["meta"]["mount"] = "surface (soffit)"
            e["meta"].pop("flush", None)
        if any(abs(a - c) > 1e-3 for a, c in zip(new, b)):
            m.set_bb(e["id"], new)
            n += 1
    return n
