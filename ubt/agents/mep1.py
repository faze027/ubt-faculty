"""MEP 1 - air, heating (LTHW from the boiler room [T]), water, drainage, sprinkler.
The thesis has no MEP drawings: only oval ducts drawn in the ceiling voids of the sections [D]
and a boiler / generator room in the program [T]. Everything here is designed [A]."""
import math
from shapely.geometry import Point
from .. import brief as B
from ..model import lvl_z, u_extent, relocate, grid_pts
from . import room_services as RS
from .common import end_room, wing_main_range, rooms, room_poly, service_z_range, lateral_range, move_service, ceiling_top

OWNER = "MEP1"
VENT = {"lecture", "lab", "studio", "computer", "office", "buffet", "kitchen", "library", "lobby", "wc", "amph"}
SPRINKLERED = {"B"}     # basement + amphitheatre (assumed requirement for below-ground assembly)


def _duct(m, zone, lv, sys, axis, a0, a1, lat, w, h, ztop, role, **meta):
    if axis == "x":
        bb = [a0, lat - w / 2, ztop - h, a1, lat + w / 2, ztop]
    else:
        bb = [lat - w / 2, a0, ztop - h, lat + w / 2, a1, ztop]
    return m.add(OWNER, "duct", zone, lv, bb, system=sys, axis=axis, role=role,
                 size=f"{int(w*1000)}x{int(h*1000)}", **meta)


def _pipe(m, zone, lv, sys, axis, a0, a1, lat, d, ztop, role, **meta):
    if axis == "x":
        bb = [a0, lat - d / 2, ztop - d, a1, lat + d / 2, ztop]
    elif axis == "y":
        bb = [lat - d / 2, a0, ztop - d, lat + d / 2, a1, ztop]
    return m.add(OWNER, "pipe", zone, lv, bb, system=sys, axis=axis, role=role, dia=int(d * 1000), **meta)


def _vertical(m, typ, zone, sys, u0, v0, u1, v1, z0, z1, **meta):
    return m.add(OWNER, typ, zone, "RISER", [u0, v0, z0, u1, v1, z1], system=sys, axis="z", role="riser", **meta)


def draft(m):
    zb, _ = lvl_z("B")
    # ---------------- plant ----------------
    m.add(OWNER, "equipment", "C", "B", [9.0, 0.6, zb, 12.0, 2.6, zb + 2.0], kind="Boiler 2 x 250 kW")
    m.add(OWNER, "equipment", "C", "B", [12.6, 0.6, zb, 14.4, 2.0, zb + 1.8], kind="Sprinkler pumps + tank")
    for zone, (u0, v0, u1, v1) in (("W", (19.4, 9.4, 26.2, 12.6)), ("E", (13.0, 9.4, 19.8, 12.6)),
                                   ("C", (16.0, 0.4, 21.0, 3.6))):
        m.add(OWNER, "equipment", zone, "ROOF", [u0, v0, B.ROOF, u1, v1, B.ROOF + 2.2],
              kind=f"AHU-{zone} with heat recovery")
    m.add(OWNER, "equipment", "A", "ROOF", [2.0, 6.0, B.AMPH_ROOF, 8.0, 9.5, B.AMPH_ROOF + 2.2], kind="AHU-A")

    # ---------------- risers in each shaft ----------------
    for zone, (s0, t0, s1, t1) in B.SHAFT.items():
        top = B.ROOF + 0.6
        _vertical(m, "duct", zone, "SA", s0 + 0.1, t0 + 0.1, s0 + 0.7, t0 + 0.6, zb + 2.6, top, size="600x500")
        _vertical(m, "duct", zone, "EA", s0 + 0.85, t0 + 0.1, s0 + 1.45, t0 + 0.6, zb + 2.6, top, size="600x500")
        for i, sys in enumerate(("LTHW", "LTHW", "CW", "HW")):
            _vertical(m, "pipe", zone, sys, s0 + 0.15 + i * 0.2, t1 - 0.45, s0 + 0.25 + i * 0.2, t1 - 0.35,
                      zb + 0.3, B.LEVEL["L2"]["ffl"] + 3.0, dia=100)
    # drainage stacks: WC block + buffet kitchen [A]
    for (u, v) in ((28.6, 3.8), (28.6, 6.6), (28.6, 10.2)):
        _vertical(m, "pipe", "C", "DR", u - 0.055, v - 0.055, u + 0.055, v + 0.055, zb + 0.2,
                  B.ROOF + 0.5, dia=110)
    _vertical(m, "pipe", "W", "DR", 12.6, 15.3, 12.71, 15.41, zb + 0.2, B.LEVEL["L1"]["ffl"], dia=110)

    for lv in ("B", "G", "L1", "L2"):
        z0, z1 = lvl_z(lv)
        ztop = z1 - B.SLAB_T - 0.01          # naive draft: everyone wants the top of the void
        # ---------- wing corridor mains ----------
        for zone in ("W", "E"):
            u0, u1 = wing_main_range(m, zone, lv)
            hm = 0.2 if lv == "G" else 0.3          # G is 3.20 f-t-f: flat mains (thesis conflict)
            hb = 0.15 if lv == "G" else 0.2
            sa = _duct(m, zone, lv, "SA", "x", u0, u1, 7.6, 0.6, hm, ztop, "main")
            ea = _duct(m, zone, lv, "EA", "x", u0, u1, 8.7, 0.5, hm, ztop, "main")
            f = _pipe(m, zone, lv, "LTHW", "x", u0, u1, 9.15, 0.08, ztop, "main")
            r = _pipe(m, zone, lv, "LTHW", "x", u0, u1, 9.27, 0.08, ztop, "main")
            sh = B.SHAFT[zone]
            _duct(m, zone, lv, "SA", "y", 7.6, sh[1] + 0.1, sh[0] + 0.4, 0.6, 0.3, ztop, "branch", parent=sa)
            _duct(m, zone, lv, "EA", "y", 8.7, sh[1] + 0.1, sh[0] + 1.15, 0.5, 0.3, ztop, "branch", parent=ea)
            if lv in SPRINKLERED:
                spr = _pipe(m, zone, lv, "SPR", "x", u0, u1, 7.05, 0.1, ztop, "main")
            if zone == "W" and lv == "G":
                for s, lat in (("CW", 9.0), ("HW", 9.05)):
                    _pipe(m, zone, lv, s, "x", 9.0, sh[0], lat, 0.05, z0 + B.CEIL_MIN["corridor"] + 0.18, "main")  # low: under the crossings
            # ---------- room branches + runs ----------
            for rm in rooms(m, zone, lv, types=VENT):
                x0, y0, _, x1, y1, _ = rm["bb"]
                poly = room_poly(rm)
                if rm is end_room(m, zone, lv):
                    _end_room(m, zone, lv, rm, sa, ea, u0, ztop, z0)
                    continue
                north = y0 >= B.BAND_N[0] - 0.01
                vm = (y0 + y1) / 2
                ub = min(max((x0 + x1) / 2, x0 + 1.0), x1 - 1.0)
                corr_edge = B.CORR[1] if north else B.CORR[0]
                b = _duct(m, zone, lv, "SA", "y", min(7.6, vm), max(7.6, vm), ub, 0.3, hb, ztop, "branch",
                          parent=sa, room=rm["id"])
                ex = [u_extent(zone, lv, vm + d) for d in (-0.2, 0.2)]
                ra, rb = max([x0] + [x[0] for x in ex if x]) + 0.8, min([x1] + [x[1] for x in ex if x]) - 0.8
                run = _duct(m, zone, lv, "SA", "x", ra, rb, vm, 0.25, hb, ztop, "run",
                            parent=b, room=rm["id"])
                n = max(1, int((x1 - x0 - 1.6) // 4.0) + 1)
                for i in range(n):
                    uu = x0 + 0.8 + (x1 - x0 - 1.6) * (i + 0.5) / n
                    if poly.contains(Point(uu, vm)):
                        m.add(OWNER, "diffuser", zone, lv, [uu - 0.3, vm - 0.3, z0 + 2.0, uu + 0.3, vm + 0.3, z0 + 2.1],
                              system="SA", room=rm["id"], at_ceiling=True)
                ue = min(ub + 1.6, x1 - 0.6)
                ve = vm + (1.2 if north else -1.2)
                if lv == "G" and not north:
                    # 3.20 m storey: no room for EA to cross the SA main -> transfer grille in the
                    # corridor wall, air extracted from the corridor main (standard practice)
                    m.add(OWNER, "grille", zone, lv, [ue - 0.3, y1 - 0.3, z0 + 2.0, ue + 0.3, y1, z0 + 2.1],
                          system="EA", room=rm["id"], at_ceiling=True, kind="transfer grille")
                    m.add(OWNER, "grille", zone, lv, [ue - 0.25, 8.45, z0 + B.CEIL_MIN["corridor"], ue + 0.25, 8.95, z0 + B.CEIL_MIN["corridor"] + 0.1],
                          system="EA", kind="corridor extract")
                    vr = y0 + 0.1
                    k = max(1, int((x1 - x0) // 3.5))
                    for i in range(k):
                        uu = x0 + (x1 - x0) * (i + 0.5) / k
                        m.add(OWNER, "radiator", zone, lv, [uu - 0.6, vr, z0 + 0.15, uu + 0.6, vr + 0.1, z0 + 0.75],
                              system="LTHW", room=rm["id"])
                    continue
                _duct(m, zone, lv, "EA", "y", min(8.7, ve), max(8.7, ve), ue, 0.25, hb, ztop, "branch",
                      parent=ea, room=rm["id"])
                m.add(OWNER, "grille", zone, lv, [ue - 0.25, ve - 0.25, z0 + 2.0, ue + 0.25, ve + 0.25, z0 + 2.1],
                      system="EA", room=rm["id"], at_ceiling=True)
                # radiators under the outer windows
                vr = (y1 - 0.2) if north else (y0 + 0.1)
                k = max(1, int((x1 - x0) // 3.5))
                for i in range(k):
                    uu = x0 + (x1 - x0) * (i + 0.5) / k
                    if poly.buffer(0.01).contains(Point(uu, vr + 0.05)):
                        m.add(OWNER, "radiator", zone, lv, [uu - 0.6, vr, z0 + 0.15, uu + 0.6, vr + 0.1, z0 + 0.75],
                              system="LTHW", room=rm["id"])
        # ---------- gallery block ----------
        zone = "C"
        u_lo = 0.6 if lv == "L2" else B.C_GROUND_U0 + 0.4
        sh = B.SHAFT["C"]
        sa = _duct(m, zone, lv, "SA", "x", u_lo, sh[0] - 0.1, 1.3, 0.8, 0.3, ztop, "main")
        ea = _duct(m, zone, lv, "EA", "x", u_lo, sh[0] - 0.1, 2.4, 0.6, 0.3, ztop, "main")
        _duct(m, zone, lv, "SA", "y", 0.4, 1.3, sh[0] + 0.4, 0.5, 0.3, ztop, "branch", parent=sa)   # into shaft
        _duct(m, zone, lv, "EA", "y", 0.4, 2.4, sh[0] + 1.15, 0.5, 0.3, ztop, "branch", parent=ea)
        for s, lat in (("CW", 3.4), ("HW", 3.55)):
            _pipe(m, zone, lv, s, "y", 1.6, 9.8, 22.1 if s == "CW" else 22.25, 0.05, ztop, "main")
        if lv in SPRINKLERED:
            _pipe(m, zone, lv, "SPR", "x", u_lo, 21.4, 0.55, 0.1, ztop, "main")
        for rm in rooms(m, "C", lv, types=VENT):
            x0, y0, _, x1, y1, _ = rm["bb"]
            if rm["meta"]["rtype"] == "wc":       # WC extract through the core wall
                vm = (y0 + y1) / 2
                _duct(m, zone, lv, "EA", "x", 21.4, x0 + 2.0, vm, 0.25, 0.2, ztop, "branch", parent=ea, room=rm["id"])
                m.add(OWNER, "grille", zone, lv, [x0 + 1.75, vm - 0.25, z0 + 2.0, x0 + 2.25, vm + 0.25, z0 + 2.1],
                      system="EA", room=rm["id"], at_ceiling=True)
                for s, lat in (("CW", vm - 0.6), ("HW", vm - 0.75)):
                    _pipe(m, zone, lv, s, "x", 22.1, x0 + 2.5, lat, 0.05, ztop, "branch", room=rm["id"])
                continue
            poly = room_poly(rm)
            for (uu, vv) in grid_pts(poly, 5.0)[:12]:
                m.add(OWNER, "diffuser", zone, lv, [uu - 0.3, vv - 0.3, z0 + 2.0, uu + 0.3, vv + 0.3, z0 + 2.1],
                      system="SA", room=rm["id"], at_ceiling=True)
    # ---------- amphitheatre ----------
    zt = B.AMPH_ROOF - 1.0 - 0.01
    for u in (4.4, 13.0):
        sa = _duct(m, "A", "G", "SA", "y", 0.8, 16.6, u, 0.8, 0.4, zt, "main")
        for v in (2.5, 6.5, 10.5, 14.5):
            m.add(OWNER, "diffuser", "A", "G", [u - 0.3, v - 0.3, zt - 0.7, u + 0.3, v + 0.3, zt - 0.4], system="SA")
    _duct(m, "A", "G", "EA", "y", 0.8, 16.6, 8.0, 0.7, 0.4, zt, "main")
    spr = _pipe(m, "A", "G", "SPR", "x", 0.8, 13.4, 8.4, 0.1, zt, "main")
    # ---------- sprinkler heads + branch lines (basement + amph) - naive 3.4 m grid ----------
    for rm in rooms(m, level="B", exclude=("stair",)) + rooms(m, "A", "G", types={"amph"}):
        _heads(m, rm, step=3.4, fallback=False)
    RS.mep1(m)                                      # room-by-room services to the brief (ubt/services.py)


def _end_room(m, zone, lv, rm, sa, ea, u_main, ztop, z0):
    """Full-width end room: SA + EA mains continue through the end wall as runs; SA spurs feed
    diffuser rows at 1/4 and 3/4 of the width, EA stays near the wall so nothing crosses."""
    x0, y0, _, x1, y1, _ = rm["bb"]
    poly = room_poly(rm)
    um = (x0 + x1) / 2
    ra = _duct(m, zone, lv, "SA", "x", x0 + 1.0, u_main, 7.6, 0.5, 0.3, ztop, "run", parent=sa, room=rm["id"])
    _duct(m, zone, lv, "EA", "x", um + 1.2, u_main, 8.7, 0.4, 0.3, ztop, "run", parent=ea, room=rm["id"])
    for uu in (x0 + 1.8, um - 0.4):
        for vt in (y0 + 3.2, y1 - 3.2):
            _duct(m, zone, lv, "SA", "y", min(7.6, vt), max(7.6, vt), uu, 0.25, 0.2, ztop, "branch",
                  parent=ra, room=rm["id"])
            m.add(OWNER, "diffuser", zone, lv, [uu - 0.3, vt - 0.3, z0 + 2.0, uu + 0.3, vt + 0.3, z0 + 2.1],
                  system="SA", room=rm["id"], at_ceiling=True)
    for uu in (um + 2.0, x1 - 1.0):
        m.add(OWNER, "grille", zone, lv, [uu - 0.25, 8.45, z0 + 2.0, uu + 0.25, 8.95, z0 + 2.1],
              system="EA", room=rm["id"], at_ceiling=True)
    for vr in (y0 + 0.1, y1 - 0.2):
        for k in range(3):
            uu = x0 + (x1 - x0) * (k + 0.5) / 3
            m.add(OWNER, "radiator", zone, lv, [uu - 0.6, vr, z0 + 0.15, uu + 0.6, vr + 0.1, z0 + 0.75],
                  system="LTHW", room=rm["id"])


def _heads(m, rm, step, fallback):
    from ..model import grid_pts
    poly = room_poly(rm)
    lv = rm["level"]
    z0 = B.AMPH_ROOF - 1.7 if rm["zone"] == "A" else lvl_z(lv)[0] + 2.9
    pts = grid_pts(poly, step) if fallback else _strict_grid(poly, step)
    for (u, v) in pts:
        m.add(OWNER, "sprinkler", rm["zone"], lv, [u - 0.05, v - 0.05, z0, u + 0.05, v + 0.05, z0 + 0.1],
              system="SPR", room=rm["id"])
    return len(pts)


def _strict_grid(poly, step):
    x0, y0, x1, y1 = poly.bounds
    out = []
    x = math.floor(x0 / step) * step + step / 2
    while x < x1:
        y = math.floor(y0 / step) * step + step / 2
        while y < y1:
            if poly.contains(Point(x, y)):
                out.append((x, y))
            y += step
        x += step
    return out


def fix(m, issues):
    if any(it["rule"] == "R25" and it["owner"] == OWNER for it in issues):
        RS.mep1(m)
    done = 0
    seen = set()
    for it in issues:
        if it["rule"] == "R17":
            rm = m.els[it["a"]]
            for s in [e for e in m.q(type="sprinkler") if e["meta"].get("room") == rm["id"]]:
                m.remove(s["id"])
            area = rm["meta"]["area"]
            need = math.ceil(area / B.SPRINKLER_AREA)
            step = 3.4
            while len(grid_pts(room_poly(rm), step)) < need and step > 1.8:
                step -= 0.1
            _heads(m, rm, step=step, fallback=True)
            done += 1
            continue
        eid = it["a"] if m.els.get(it["a"], {}).get("owner") == OWNER else it["b"]
        e = m.els.get(eid)
        if not e or eid in seen or e["owner"] != OWNER or e["axis"] not in ("x", "y"):
            continue
        seen.add(eid)
        if move_service(m, e):
            done += 1
        elif e["meta"].get("role") == "run" and _split_run(m, e):
            done += 1
    return done


def _split_run(m, e):
    """A room run that cannot pass under a beam is split per bay, each fed by its own branch."""
    beams = [b for b in m.q(type="beam", zone=e["zone"], level=e["level"]) if b["meta"].get("span") == "v"]
    cuts = sorted((b["bb"][0], b["bb"][3]) for b in beams if e["bb"][0] < b["bb"][0] and b["bb"][3] < e["bb"][3])
    if not cuts:
        return False
    segs, a = [], e["bb"][0]
    for c0, c1 in cuts:
        segs.append((a, c0 - 0.15))
        a = c1 + 0.15
    segs.append((a, e["bb"][3]))
    branch = m.els.get(e["meta"].get("parent"))
    main_id = branch["meta"].get("parent") if branch else None
    bu = (branch["bb"][0] + branch["bb"][3]) / 2 if branch else None
    lat = (e["bb"][1] + e["bb"][4]) / 2
    w, h = e["bb"][4] - e["bb"][1], e["bb"][5] - e["bb"][2]
    for s0, s1 in segs:
        if s1 - s0 < 0.6:
            continue
        fed = bu is not None and s0 <= bu <= s1
        pid = branch["id"] if fed else None
        if not fed:                      # this bay needs its own branch from the corridor main
            pid = _duct(m, e["zone"], e["level"], "SA", "y", min(7.6, lat), max(7.6, lat), (s0 + s1) / 2,
                        0.25, 0.2, e["bb"][5], "branch", parent=main_id, room=e["meta"].get("room"))
        _duct(m, e["zone"], e["level"], "SA", "x", s0, s1, lat, w, h, e["bb"][5], "run",
              parent=pid, room=e["meta"].get("room"), split=True)
    for h_ in [x for x in m.els.values() if x["type"] == "hanger" and x["meta"].get("host") == e["id"]]:
        m.remove(h_["id"])
    m.remove(e["id"])
    return True
