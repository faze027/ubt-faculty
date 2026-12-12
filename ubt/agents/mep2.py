"""MEP 2 - power, cable tray, lighting, data, fire detection, occupancy (BMS) sensors.
Thesis gives only the generator room [T]. All of this is designed [A]."""
import math
from shapely.geometry import Point
from .. import brief as B
from ..model import lvl_z, u_extent, relocate, grid_pts
from . import room_services as RS
from .common import wing_main_range, rooms, room_poly, service_z_range, lateral_range, move_service

OWNER = "MEP2"
OCC_DRAFT = {"lecture", "office", "wc", "studio"}               # draft forgets labs/computer/library
OCC_REQUIRED = {"lecture", "office", "wc", "studio", "lab", "computer", "library"}


def _tray(m, zone, lv, sys, axis, a0, a1, lat, w, h, ztop, role="main", **meta):
    bb = [a0, lat - w / 2, ztop - h, a1, lat + w / 2, ztop] if axis == "x" else \
         [lat - w / 2, a0, ztop - h, lat + w / 2, a1, ztop]
    return m.add(OWNER, "tray", zone, lv, bb, system=sys, axis=axis, role=role, size=f"{int(w*1000)}x{int(h*1000)}", **meta)


def _ceil_z(m, rm):
    return RS.ceil_z(m, rm)


def draft(m):
    zb, _ = lvl_z("B")
    m.add(OWNER, "equipment", "C", "B", [9.0, 5.6, zb, 12.0, 7.8, zb + 2.2], kind="Generator 400 kVA")
    m.add(OWNER, "equipment", "C", "B", [12.6, 5.4, zb, 15.2, 6.2, zb + 2.0], kind="Main LV switchboard")
    # cable ladder risers
    for zone, (s0, t0, s1, t1) in list(B.SHAFT.items()):
        if zone == "C":
            s0, t0, s1, t1 = B.ELEC_C
        m.add(OWNER, "tray", zone, "RISER", [s1 - 0.45, t1 - 0.95, zb + 0.3, s1 - 0.1, t1 - 0.6, B.ROOF - 0.1],
              system="PWR", axis="z", role="riser", size="350 ladder")
    for lv in ("B", "G", "L1", "L2"):
        z0, z1 = lvl_z(lv)
        ztop = z1 - B.SLAB_T - 0.01
        for zone in ("W", "E"):
            sh = B.SHAFT[zone]
            m.add(OWNER, "db", zone, lv, [sh[0] + 0.9, sh[3] - 0.3, z0 + 0.3, sh[0] + 1.5, sh[3] - 0.1, z0 + 2.0],
                  kind=f"DB-{zone}-{lv}")
            u0, u1 = wing_main_range(m, zone, lv)
            ext = (u0 - 0.4, u1 + 0.4)
            # naive draft: both trays down the middle of the corridor, at the top
            _tray(m, zone, lv, "PWR", "x", ext[0] + 0.4, ext[1] - 0.4, 8.1, 0.3, 0.06, ztop)
            _tray(m, zone, lv, "DATA", "x", ext[0] + 0.4, ext[1] - 0.4, 6.35 if (zone, lv) == ("W", "G") else 8.45, 0.2, 0.05, ztop - (0.34 if (zone, lv) == ("W", "G") else 0))
        e = B.ELEC_C
        m.add(OWNER, "db", "C", lv, [e[0] + 0.1, e[1] + 0.1, z0 + 0.3, e[0] + 0.7, e[1] + 0.3, z0 + 2.0], kind=f"DB-C-{lv}")
        u_lo = 0.6 if lv == "L2" else B.C_GROUND_U0 + 0.4
        _tray(m, "C", lv, "PWR", "x", u_lo, 21.9, 12.95, 0.3, 0.06, ztop)
        _tray(m, "C", lv, "DATA", "x", u_lo, 21.9, 13.35, 0.2, 0.05, ztop)
    for rm in rooms(m):
        poly = room_poly(rm)
        zc = _ceil_z(m, rm)
        t = rm["meta"]["rtype"]
        step = 3.0 if t == "corridor" else 2.4
        lifts = [e["bb"] for e in m.els.values() if e["type"] == "lift" and e["zone"] == rm["zone"] and e["level"] == rm["level"]]
        for (u, v) in grid_pts(poly, step):
            if any(b[0] - 0.4 < u < b[3] + 0.4 and b[1] - 0.4 < v < b[4] + 0.4 for b in lifts):
                continue                                  # no light in the lift shaft
            m.add(OWNER, "light", rm["zone"], rm["level"], [u - 0.3, v - 0.3, zc - 0.02, u + 0.3, v + 0.3, zc + 0.08],
                  system="LTG", room=rm["id"])
        # smoke detectors: draft = room centroid only
        c = poly.representative_point() if not poly.contains(poly.centroid) else poly.centroid
        _det(m, rm, c.x, c.y, zc)
        if t in OCC_DRAFT:
            _occ(m, rm, c.x + 0.7, c.y, zc)
        if t == "computer":
            for (u, v) in grid_pts(poly, 2.4):
                z0 = lvl_z(rm["level"])[0]
                m.add(OWNER, "floorbox", rm["zone"], rm["level"], [u - 0.15, v - 0.15, z0 - 0.08, u + 0.15, v + 0.15, z0],
                      system="DATA", room=rm["id"])
    RS.mep2(m)                                      # room-by-room services to the brief (ubt/services.py)


def _fix_r24(m, issues):
    n = 0
    for it in issues:
        if it["rule"] != "R24" or it["owner"] != OWNER:
            continue
        e = m.els.get(it["a"])
        if not e or not e["meta"].get("room"):
            continue
        rm = m.els[e["meta"]["room"]]
        slots = RS.CeilingSlots(m, rm)
        fp = [t for t in slots.taken if not (abs(t.bounds[0] - e["bb"][0]) < 1e-6 and abs(t.bounds[1] - e["bb"][1]) < 1e-6)]
        slots.taken = fp
        h = (e["bb"][3] - e["bb"][0]) / 2
        s = slots.claim((e["bb"][0] + e["bb"][3]) / 2, (e["bb"][1] + e["bb"][4]) / 2, h, reach=3.0)
        if s:
            b = e["bb"]
            m.set_bb(e["id"], [s[0] - h, s[1] - (b[4] - b[1]) / 2, b[2], s[0] + h, s[1] + (b[4] - b[1]) / 2, b[5]])
        else:
            m.remove(e["id"])
        n += 1
    return n


def _det(m, rm, u, v, zc):
    return m.add(OWNER, "detector", rm["zone"], rm["level"], [u - 0.06, v - 0.06, zc - 0.06, u + 0.06, v + 0.06, zc],
                 room=rm["id"])


def _occ(m, rm, u, v, zc):
    return m.add(OWNER, "sensor", rm["zone"], rm["level"], [u - 0.05, v - 0.05, zc - 0.05, u + 0.05, v + 0.05, zc],
                 room=rm["id"], kind="occupancy/CO2")


def fix(m, issues):
    done, seen = 0, set()
    if any(it["rule"] == "R25" and it["owner"] == OWNER for it in issues):
        RS.mep2(m, relight=True); done += 1
    done += _fix_r24(m, issues)
    for it in issues:
        r = it["rule"]
        if r == "R18":
            d = m.els.get(it["a"])
            if not d or d["id"] in seen:
                continue
            seen.add(d["id"])
            rm = m.els[d["meta"]["room"]]
            diffs = [((f["bb"][0] + f["bb"][3]) / 2, (f["bb"][1] + f["bb"][4]) / 2, 1.2) for f in m.els.values()
                     if f["type"] == "diffuser" and f["meta"].get("room") == rm["id"]]
            slots = RS.CeilingSlots(m, rm)
            slots.taken = [t for t in slots.taken if not (abs(t.bounds[0] - d["bb"][0]) < 1e-6 and abs(t.bounds[1] - d["bb"][1]) < 1e-6)]
            s_ = slots.claim((d["bb"][0] + d["bb"][3]) / 2, (d["bb"][1] + d["bb"][4]) / 2, 0.06, avoid=diffs, reach=4.0)
            if s_:
                u, v = s_
                zc = d["bb"][5]
                m.set_bb(d["id"], [u - 0.06, v - 0.06, zc - 0.06, u + 0.06, v + 0.06, zc])
                done += 1
        elif r == "R19":
            rm = m.els[it["a"]]
            for l in [e for e in m.els.values() if e["type"] == "light" and e["meta"].get("room") == rm["id"]]:
                m.remove(l["id"])
            poly = room_poly(rm)
            need = math.ceil(rm["meta"]["area"] / B.LIGHT_AREA)
            step = 2.4
            while len(grid_pts(poly, step, margin=step / 2)) < need and step > 0.9:
                step -= 0.2
            zc = _ceil_z(m, rm)
            pts = grid_pts(poly, step) or [(poly.representative_point().x, poly.representative_point().y)]   # slivers: one in the middle
            slots = RS.CeilingSlots(m, rm)
            for (u, v) in pts:
                c = slots.claim(u, v, 0.3, clear=0.03, reach=4.0)
                if c:
                    u, v = c
                    m.add(OWNER, "light", rm["zone"], rm["level"], [u - 0.3, v - 0.3, zc - 0.02, u + 0.3, v + 0.3, zc + 0.08],
                          system="LTG", room=rm["id"])
                else:                                         # ceiling full: pendant hung below the terminals
                    m.add(OWNER, "light", rm["zone"], rm["level"], [u - 0.3, v - 0.08, zc - 0.55, u + 0.3, v + 0.08, zc - 0.45],
                          system="LTG", room=rm["id"], kind="LED linear pendant 3000 lm 4000 K")
            done += 1
        elif r == "R20":
            rm = m.els[it["a"]]
            c = room_poly(rm).representative_point()
            _occ(m, rm, c.x, c.y + 0.6, _ceil_z(m, rm))
            done += 1
        else:
            eid = it["a"] if m.els.get(it["a"], {}).get("owner") == OWNER else it["b"]
            e = m.els.get(eid)
            if not e or eid in seen or e["owner"] != OWNER or e["axis"] not in ("x", "y"):
                continue
            seen.add(eid)
            if move_service(m, e):
                done += 1
    return done
