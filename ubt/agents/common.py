"""Helpers shared by the agents: ceilings, service zones, room lookups."""
from shapely.geometry import Polygon, Point, box
from .. import brief as B
from ..model import lvl_z


def room_poly(r):
    return Polygon(r["meta"]["pts"])


def rooms(m, zone=None, level=None, types=None, exclude=()):
    out = []
    for r in m.els.values():
        if r["type"] != "room":
            continue
        if zone and r["zone"] != zone:
            continue
        if level and r["level"] != level:
            continue
        if types and r["meta"]["rtype"] not in types:
            continue
        if r["meta"]["rtype"] in exclude:
            continue
        out.append(r)
    return out


def ceiling_top(m, zone, level, bb):
    """Highest ceiling (incl. 50 mm build-up) under the footprint of bb, or None."""
    best = None
    fp = box(bb[0], bb[1], bb[3], bb[4])
    for c in m.els.values():
        if c["type"] != "ceiling" or c["zone"] != zone or c["level"] != level:
            continue
        if Polygon(c["meta"]["pts"]).intersects(fp) and Polygon(c["meta"]["pts"]).intersection(fp).area > 1e-4:
            top = c["bb"][5] + 0.05
            best = top if best is None else max(best, top)
    return best


def service_z_range(m, e):
    """Vertical window a horizontal service may occupy."""
    z0, z1 = lvl_z(e["level"]) if e["level"] in B.LEVEL else (B.AMPH_FLOOR[0], B.AMPH_ROOF)
    if e["zone"] == "A":
        return B.AMPH_ROOF - 2.2, B.AMPH_ROOF - B.SLAB_T
    hi = z1 - B.SLAB_T
    ct = ceiling_top(m, e["zone"], e["level"], e["bb"])
    lo = ct if ct is not None else z0 + 2.6
    return lo, hi


CEILING_ITEMS = {"light", "detector", "sensor", "diffuser", "grille", "sprinkler"}


def snap_to_ceilings(m, owner):
    """Ceiling fittings follow the room's current ceiling: recessed + flush where there is a ceiling,
    surface-mounted on the soffit where there is none (one rule for every agent: room_services.snap_terminals)."""
    from .room_services import snap_terminals
    return snap_terminals(m)


def corridor_lat(zone):
    if zone in ("W", "E"):
        return (B.CORR[0] + 0.05, B.CORR[1] - 0.05)
    if zone == "C":
        return (0.35, 2.95)
    return (0.5, 16.9)


def lateral_range(m, e):
    """Sideways window for relocation, by role of the service."""
    role = e["meta"].get("role")
    c = (e["bb"][0] + e["bb"][3]) / 2 if e["axis"] == "y" else (e["bb"][1] + e["bb"][4]) / 2
    if role == "main" and e["zone"] in ("W", "E") and e["axis"] == "x":
        return corridor_lat(e["zone"])
    if role == "main" and e["zone"] == "C" and e["axis"] == "x":
        return (max(0.35, c - 2.0), min(13.75, c + 2.0))
    if role in ("run", "branch") and e["meta"].get("room"):
        r = m.els.get(e["meta"]["room"])
        if r:
            x0, y0, _, x1, y1, _ = r["bb"]
            if e["axis"] == "x":        # runs along u: may move in v inside the room
                return (y0 + 0.3, y1 - 0.3)
            c = (e["bb"][0] + e["bb"][3]) / 2
            return (max(x0 + 0.3, c - 1.5), min(x1 - 0.3, c + 1.5))
    return (c - 1.0, c + 1.0)


WEB_MAX = 0.20      # biggest service allowed through a beam web opening (engineer to confirm)


def move_service(m, e):
    """Owner's fix for one of its services: clear move -> else through beam webs (small services only)."""
    from ..model import relocate
    lo, hi = service_z_range(m, e)
    lat = lateral_range(m, e)
    if relocate(m, e, lat, (lo, hi)):
        e["meta"]["moved"] = True
        e["meta"].pop("blocked", None)
        return True
    h = e["bb"][5] - e["bb"][2]
    if h <= WEB_MAX + 1e-6 and relocate(m, e, lat, (lo, hi), allow_reshape=False, ignore_beams=True):
        e["meta"]["moved"] = True
        e["meta"]["through_beams"] = True
        e["meta"].pop("blocked", None)
        return True
    e["meta"]["blocked"] = True
    return False


def end_room(m, zone, lv):
    """Wing end room that spans the full width (thesis B, L1, L2, and G east) - or None."""
    for r in m.q(type="room", zone=zone, level=lv):
        if r["bb"][1] < 1.0 and r["bb"][4] > 15.0 and r["bb"][0] < 1.0:
            return r
    return None


def wing_main_range(m, zone, lv):
    """Corridor mains run from the end-room wall (or the end wall) to the gallery-block cut."""
    from ..model import u_extent
    exts = [u_extent(zone, lv, v) for v in (B.CORR[0], B.CORR[1])]
    u0, u1 = max(x[0] for x in exts) + 0.4, min(x[1] for x in exts) - 0.4
    er = end_room(m, zone, lv)
    if er:
        u0 = er["bb"][3] + 0.65
    return u0, u1
