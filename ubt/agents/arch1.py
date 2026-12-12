"""ARCH 1 - plan + envelope: rooms, partitions, doors, stairs, exterior walls, windows, curtain walls,
parapets, roof, entrance. Every room/wall below was traced off the thesis plans p17-p20 on a
registered metre grid (tools/uvgrid.py, crops in source/crops/uv_*.png). Facade materials: thesis p25."""
import hashlib
import math
from shapely.geometry import box, Point, Polygon
from shapely.ops import unary_union
from .. import brief as B
from ..model import clip_room, floor_local, floor_global, lvl_z, u_extent

from .common import CEILING_ITEMS
OWNER = "ARCH1"
S, N = B.BAND_S, B.BAND_N          # (0.25, 6.60) / (9.65, 16.00)
X = 40                              # "to the end of the wing" - clipped by the gallery-block cut
E0 = 8.0                            # wing end-room wall (dimension chain 25 | 775 | 25)

# ------------------------------------------------------------------------------------------------
# Rooms (zone, level, name, type, u0, v0, u1, v1, occupants) - [D] traced, see AUDIT.md
# ------------------------------------------------------------------------------------------------
ROOMS = [
    # ---------- WEST WING ----------
    # B (p18): end lecture hall full width; 4 labs off the corridor
    ("W", "B", "Lecture hall B-1", "lecture", 0.25, 0.25, E0, 16.0, 64),
    ("W", "B", "Lab B-1 (building materials)", "lab", 8.25, N[0], 16.25, N[1], 24),
    ("W", "B", "Lab B-2 (geotechnics)", "lab", 16.5, N[0], X, N[1], 24),
    ("W", "B", "Lab B-3 (hydraulics)", "lab", 8.25, S[0], 16.25, S[1], 24),
    ("W", "B", "Lab B-4 (structures)", "lab", 16.5, S[0], X, S[1], 24),
    # G (p17): offices on the south band, open buffet hall north, entrance hall at the east end
    ("W", "G", "Administration 1", "office", 0.25, S[0], 3.9, S[1], 3),
    ("W", "G", "Administration 2", "office", 4.15, S[0], E0, S[1], 3),
    ("W", "G", "Professors room", "office", 8.25, S[0], 16.25, S[1], 16),
    ("W", "G", "Departments ARK / NDE", "office", 16.5, S[0], 24.25, S[1], 8),
    ("W", "G", "Buffet west", "buffet", 0.25, N[0], E0, 16.0, 40),
    ("W", "G", "Buffet kitchen", "kitchen", 8.25, N[0], 16.25, 16.0, 4),
    ("W", "G", "Buffet east", "buffet", 16.5, N[0], 24.25, 16.0, 40),
    ("W", "G", "Entrance hall (west)", "lobby", 24.5, 0.25, X, 16.0, 0),
    # L1 (p19): group-work hall wraps a closed corridor - three rooms, no walls between them
    ("W", "L1", "Group-work hall W - end", "studio", 0.25, 0.25, E0, 16.0, 40),
    ("W", "L1", "Group-work hall W - north", "studio", E0, N[0], X, N[1], 60),
    ("W", "L1", "Group-work hall W - south", "studio", E0, S[0], X, S[1], 50),
    # L2 (p20): four lecture rooms
    ("W", "L2", "Lecture 2-1", "lecture", 0.25, 0.25, E0, 16.0, 64),
    ("W", "L2", "Lecture 2-2", "lecture", 8.25, N[0], 18.25, N[1], 48),
    ("W", "L2", "Lecture 2-3", "lecture", 18.5, N[0], X, N[1], 40),
    ("W", "L2", "Lecture 2-4", "lecture", 8.25, S[0], X, S[1], 72),
    # ---------- EAST WING ----------
    ("E", "B", "Lecture hall B-2", "lecture", 0.25, 0.25, E0, 16.0, 64),
    ("E", "B", "Lab B-5 (concrete)", "lab", 8.25, N[0], X, N[1], 24),
    ("E", "B", "Lecture hall B-3", "lecture", 8.25, S[0], X, S[1], 70),
    ("E", "G", "Computer lab 1", "computer", 0.25, 0.25, E0, 16.0, 40),
    ("E", "G", "Computer lab 2", "computer", 8.25, N[0], X, N[1], 24),
    ("E", "G", "Computer lab 3", "computer", 8.25, S[0], X, S[1], 30),
    ("E", "L1", "Group-work hall E - end", "studio", 0.25, 0.25, E0, 16.0, 40),
    ("E", "L1", "Group-work hall E - north", "studio", E0, N[0], X, N[1], 36),
    ("E", "L1", "Group-work hall E - south", "studio", E0, S[0], X, S[1], 48),
    ("E", "L2", "Lecture 2-5", "lecture", 0.25, 0.25, E0, 16.0, 64),
    ("E", "L2", "Lecture 2-6", "lecture", 8.25, N[0], X, N[1], 66),
    ("E", "L2", "Lecture 2-7", "lecture", 8.25, S[0], X, S[1], 60),
    # ---------- GALLERY BLOCK ----------
    ("C", "B", "Boiler room", "plant", 8.25, 0.25, 15.5, 4.75, 0),
    ("C", "B", "Generator + LV room", "plant", 8.25, 5.0, 15.5, 8.55, 0),
    ("C", "B", "Model store", "store", 8.25, 8.8, 15.5, 13.85, 0),
    ("C", "L2", "Library", "library", -2.5, 0.25, 8.0, 13.85, 60),
]
# core, all four levels [D]: two stairs + two WC rooms at the back of the gallery block
WC_BLOCK = (23.2, 3.15, 29.05, 10.85)                # [M] p18-20 (block 585 x 770)
CORE = [                                             # stairs are open to the hall [D]
    ("Stair 1", "stair", *B.STAIR_CORES[0]),
    ("WC women", "wc", 23.45, 3.4, 29.05, 6.92),
    ("WC men + accessible", "wc", 23.45, 7.17, 29.05, 10.6),
    ("Stair 2", "stair", *B.STAIR_CORES[1]),
]
HALL_C = {"B": "Basement hall", "G": "Entrance hall + gallery", "L1": "Gallery L1", "L2": "Gallery L2"}
END_ROOM_LEVELS = ("B", "L2")                  # end room spans the wing; corridor stops at u = 8.25
OPEN_CORRIDOR = {("W", "G")}                  # buffet hall: circulation band has no walls (bulkhead only)
ROOM_HEIGHT_USE = {"lecture", "lab", "studio", "computer", "office", "buffet", "library", "lobby"}

# window rhythm: thesis p25 "loje e hapjeve" on the long facades - vertical slots of varying width
WIN_W = (0.6, 0.9, 1.2, 1.8, 0.9, 0.6, 1.2)


def _room(m, zone, level, name, typ, poly, occ):
    z0, z1 = lvl_z(level)
    x0, y0, x1, y1 = poly.bounds
    return m.add(OWNER, "room", zone, level, [x0, y0, z0, x1, y1, z1], name=name,
                 rtype=typ, pts=[list(map(lambda c: round(c, 3), p)) for p in poly.exterior.coords],
                 area=round(poly.area, 1), occ=occ)


def _wall(m, zone, level, u0, v0, u1, v1, fire=False, kind="partition", h=None, z0=None, **meta):
    lz0, lz1 = lvl_z(level)
    z0 = lz0 if z0 is None else z0
    return m.add(OWNER, "wall", zone, level, [u0, v0, z0, u1, v1, lz1 if h is None else z0 + h],
                 fire=fire, kind=kind, **meta)


def _door(m, zone, lv, wall_axis, pos, line, width, side, room=None, kind="door"):
    """wall_axis 'u': wall runs along u at v=line; door spans u pos..pos+width; swing side +1/-1 in v."""
    z0, _ = lvl_z(lv)
    t = 0.125
    if wall_axis == "u":
        bb = [pos, line - t, z0, pos + width, line + t, z0 + 2.1]
        sw = [pos, line + t, z0, pos + width, line + t + width, z0 + 0.05] if side > 0 else \
             [pos, line - t - width, z0, pos + width, line - t, z0 + 0.05]
    else:
        bb = [line - t, pos, z0, line + t, pos + width, z0 + 2.1]
        sw = [line + t, pos, z0, line + t + width, pos + width, z0 + 0.05] if side > 0 else \
             [line - t - width, pos, z0, line - t, pos + width, z0 + 0.05]
    return m.add(OWNER, "door", zone, lv, bb, room=room, swing=sw, width=width, axis_w=wall_axis, kind=kind)


def _clean(p):
    if p is None or p.is_empty:
        return None
    if p.geom_type != "Polygon":
        p = max(p.geoms, key=lambda g: g.area)
    return p if p.area > 0.5 else None


# ------------------------------------------------------------------------------------------------
def draft(m):
    shafts = {k: box(*v) for k, v in B.SHAFT.items()}
    elec = box(*B.ELEC_C)
    core_boxes = [box(*WC_BLOCK)] + [box(u0, v0, u1, v1) for _, t, u0, v0, u1, v1 in CORE if t == "stair"]
    for lv in ("B", "G", "L1", "L2"):
        z0, z1 = lvl_z(lv)
        # ---------------- rooms ----------------
        for zone, level, name, typ, u0, v0, u1, v1, occ in ROOMS:
            if level != lv:
                continue
            p = clip_room(zone, level, u0, v0, u1, v1)
            if p is None:
                continue
            if zone in shafts:
                p = p.difference(shafts[zone])
            p = _clean(p)
            if p:
                _room(m, zone, lv, name, typ, p, occ)
        # service risers: 100 mm EI60 blockwork on the sides a room or corridor wall does not already close
        for zone, (s0, t0, s1, t1) in list(B.SHAFT.items()) + [("C", B.ELEC_C)]:
            have = [w["bb"] for w in m.q(type="wall", zone=zone, level=lv)]
            T_ = 0.1
            for (a0, b0, a1, b1) in ((s0, t0, s0 + T_, t1), (s1 - T_, t0, s1, t1), (s0, t1 - T_, s1, t1), (s0, t0, s1, t0 + T_)):
                cu, cv = (a0 + a1) / 2, (b0 + b1) / 2
                hu, hv = (a1 - a0) / 2 + 0.06, (b1 - b0) / 2 + 0.06
                closed = any(w[0] <= cu - hu + 0.12 and w[3] >= cu + hu - 0.12 and w[1] <= cv + 0.12 and w[4] >= cv - 0.12
                             if hu > hv else
                             w[1] <= cv - hv + 0.12 and w[4] >= cv + hv - 0.12 and w[0] <= cu + 0.12 and w[3] >= cu - 0.12
                             for w in have)
                if not closed:
                    _wall(m, zone, lv, a0, b0, a1, b1, fire=True, kind="riser enclosure EI60", src="[EN1366-1] riser shaft")
        # wing corridors
        for zone in ("W", "E"):
            open_ = (zone, lv) in OPEN_CORRIDOR
            p = _clean(clip_room(zone, lv, 0.25 if open_ else E0 + 0.25, B.CORR[0],
                                 24.25 if open_ else X, N[0] if open_ else B.CORR[1]))
            _room(m, zone, lv, "Buffet - circulation" if open_ else f"Corridor {zone}-{lv}", "corridor", p, 0)
        # gallery-block hall / ring (everything that is not core, plant or library)
        u_start = 8.25 if lv != "L2" else 8.1
        hall = box(u_start, 0.25, 29.05, 13.85)
        for cb in core_boxes:
            hall = hall.difference(cb)
        hall = hall.difference(shafts["C"]).difference(elec)
        if lv == "B":
            hall = hall.difference(box(8.0, 0.0, 15.75, 14.1))
        if lv in ("L1", "L2"):
            vu0, vu1, vv0, vv1 = B.void(lv)
            hall = hall.difference(box(vu0, vv0, vu1, vv1))
        hall = _clean(hall)
        _room(m, "C", lv, HALL_C[lv], "corridor" if lv in ("L1", "L2") else "lobby", hall, 0)
        for name, typ, u0, v0, u1, v1 in CORE:
            _room(m, "C", lv, name, typ, clip_room("C", lv, u0, v0, u1, v1), 0)
            if typ == "stair":
                top = lv == B.STAIR_TOP                     # top floor: landing + guard round the well, roof by hatch
                m.add(OWNER, "stair", "C", lv, B.stair_bb((u0, v0, u1, v1), lv),
                      flights=0 if top else 2, landing="top landing" if top else "u1")
        _partitions(m, lv)
    _amphitheatre(m)
    _envelope(m)
    _seam_walls(m)
    _amph_link(m)


def _partitions(m, lv):
    z0, z1 = lvl_z(lv)
    t = 0.25
    # ---------------- wings ----------------
    for zone in ("W", "E"):
        corridor = (zone, lv) not in OPEN_CORRIDOR
        if corridor:
            for v in B.WALL_CORR:                                     # corridor fire walls
                e = u_extent(zone, lv, v)
                _wall(m, zone, lv, E0, v - 0.125, e[1], v + 0.125, fire=True, kind="corridor")
        # end-room wall: full width (B, L2, G-E) or just the corridor tube end (L1)
        if lv in END_ROOM_LEVELS or (zone, lv) == ("E", "G"):
            _wall(m, zone, lv, E0, S[0], E0 + t, N[1], kind="partition")
            _door(m, zone, lv, "v", 7.55, E0 + 0.125, 1.2, -1, kind="double door")
        elif lv == "L1":
            _wall(m, zone, lv, E0, B.CORR[0] - 0.25, E0 + t, B.CORR[1] + 0.25, kind="corridor", fire=True)
            _door(m, zone, lv, "v", 7.55, E0 + 0.125, 1.2, -1, kind="double door")
        # cross walls between rooms in the bands
        for zz, level, name, typ, u0, v0, u1, v1, occ in ROOMS:
            if zz != zone or level != lv or u0 < E0 + 0.1 or typ in ("studio", "lobby", "buffet", "kitchen"):
                continue
            if v1 - v0 < 7:                                          # band rooms only
                _wall(m, zone, lv, u0 - t, v0, u0, v1)
        if (zone, lv) == ("W", "G"):
            _wall(m, zone, lv, 3.9, S[0], 4.15, S[1])
            _wall(m, zone, lv, E0, S[0], E0 + t, S[1])
            _wall(m, zone, lv, 24.25, S[0], 24.5, S[1])
            _wall(m, zone, lv, 0.25, S[1], 24.5, S[1] + t, kind="corridor", fire=True)   # office wall to buffet
            # kitchen block [D] p17: side walls, serving counter towards the buffet
            _wall(m, zone, lv, 8.0, 13.8, 8.25, 16.0)          # p17 draws only the back 2.2 m: the servery is open to the buffet
            _wall(m, zone, lv, 16.25, 13.8, 16.5, 16.0)
            m.add(OWNER, "furniture", zone, lv, [8.25, 9.9, z0, 15.0, 10.5, z0 + 1.05], kind="serving counter")
            for u in (1.5, 5.4, 9.8, 18.0):
                _door(m, zone, lv, "u", u, S[1] + 0.125, 1.0, -1)
        # doors of the band rooms off the corridor
        if corridor:
            for r in [r for r in m.q(type="room", zone=zone, level=lv)
                      if r["meta"]["rtype"] not in ("corridor",) and r["bb"][0] > E0 - 0.1]:
                x0, y0, _, x1, y1, _ = r["bb"]
                north = y0 >= N[0] - 0.01
                vw = B.WALL_CORR[1] if north else B.WALL_CORR[0]
                e = u_extent(zone, lv, vw + (0.3 if north else -0.3))
                hi = min(x1, e[1]) if e else x1
                for du in ((hi - 1.6,) if r["meta"]["rtype"] == "studio" else (x0 + 0.6, hi - 1.6)):
                    if du > x0 + 0.3 and du + 1.0 < hi:
                        _door(m, zone, lv, "u", du, vw, 1.0, 1 if north else -1, room=r["id"])
    # ---------------- gallery block ----------------
    zone = "C"
    wu0, wv0, wu1, wv1 = WC_BLOCK                      # WC block; the stairs either side are open
    _wall(m, zone, lv, wu0, wv0, wu0 + t, wv1, kind="partition")
    _wall(m, zone, lv, wu0, wv0, wu1, wv0 + t, kind="stair", fire=True)
    _wall(m, zone, lv, wu0, wv1 - t, wu1, wv1, kind="stair", fire=True)
    _wall(m, zone, lv, wu0, 6.92, wu1, 7.17)
    for vv in (5.6, 7.35):
        _door(m, zone, lv, "v", vv, wu0 + 0.125, 0.9, -1)
    if lv == "B":
        _wall(m, zone, lv, 15.5, 0.25, 15.75, 13.85, fire=True, kind="plant")
        _wall(m, zone, lv, 8.25, 4.75, 15.5, 5.0, fire=True, kind="plant")
        _wall(m, zone, lv, 8.25, 8.55, 15.5, 8.8, fire=True, kind="plant")
        for vv in (1.4, 6.2, 10.8):                         # 1.4: clear of column C/15.05,2.75 (was 2.0, half-blocked)
            _door(m, zone, lv, "v", vv, 15.625, 1.2, 1, kind="fire door")
    if lv in ("G", "L1"):                                  # green wall at the end of the atrium [T] p25
        _wall(m, zone, lv, 21.2, 3.05, 21.4, 10.75, kind="green wall", finish="living wall")
    if lv in ("L1", "L2"):                                 # glass balustrade round the void
        gu0, gu1, gv0, gv1 = B.void(lv)
        sides = [(gu0, gv0 - 0.05, gu1, gv0), (gu0, gv1, gu1, gv1 + 0.05)]
        if lv == "L2":
            sides.append((gu0 - 0.05, gv0, gu0, gv1))
        for bb in sides:
            m.add(OWNER, "glazing", zone, lv, [bb[0], bb[1], z0, bb[2], bb[3], z0 + 1.1], kind="balustrade")


def _amphitheatre(m):
    """[D] p17: sunk hall 17 x 17 m, stage west, 15 rows; foyer strip on the east side, link to the
    west wing; external stepped stair at the south-west corner (metal clad) [T] p25."""
    p = clip_room("A", "G", 0.25, 0.25, 17.2, 17.2)
    a = _room(m, "A", "G", "Amphitheatre", "amph", p, 220)
    m.els[a]["bb"][2] = B.AMPH_FLOOR[0]
    m.els[a]["bb"][5] = B.AMPH_ROOF
    fp = _clean(clip_room("A", "G", 17.45, 3.8, B.ZONES["A"]["L"], 17.45))
    if fp:
        f = _room(m, "A", "G", "Amphitheatre foyer", "lobby", fp, 0)
    for (a0, b0, a1, b1) in [(0, 0, 17.45, 0.25), (0, 17.2, 17.45, 17.45), (0, 0, 0.25, 17.45),
                             (17.2, 0, 17.45, 17.45)]:
        m.add(OWNER, "wall", "A", "G", [a0, b0, B.AMPH_FLOOR[0], a1, b1, B.AMPH_ROOF], fire=False,
              kind="exterior", material="metal", seg=_seg_of(a0, b0, a1, b1))
    zg = lvl_z("G")[0]
    for vv in (7.2, 9.6):                                  # either side of column A/16.95,8.525 (8.2 put it mid-doorway)
        _door(m, "A", "G", "v", vv, 17.325, 1.2, 1, kind="double door")
    # stage
    m.add(OWNER, "furniture", "A", "G", [0.4, 4.0, B.AMPH_FLOOR[0], 3.6, 13.4, B.AMPH_FLOOR[0] + 0.6],
          kind="stage", room=a)


def _amph_link(m):
    """[design change] [D] p17 says the foyer strip links to the west wing, but the blocks meet at 13.5 deg and leave a
    ~1.3 m outdoor gap with a solid wall on both sides. Glazed link (W zone): door at the end of the G corridor, floor,
    roof slab, glass sides, door into the foyer."""
    zg, zt = lvl_z("G")
    wv0, wv1 = 7.05, 9.45                                    # inside the W/G circulation band (6.85-9.65)
    uf = B.ZONES["A"]["L"]                                   # outer face of the foyer glass (A local u)
    ends = []
    for wv in (wv0, wv1):
        av = B.to_local("A", *B.to_global("W", 0.0, wv))[1]
        ends.append(B.to_local("W", *B.to_global("A", uf, av)))
    poly = Polygon([(0.0, wv0), (0.0, wv1), ends[1], ends[0]])
    _room(m, "W", "G", "Link to amphitheatre", "corridor", poly, 0)
    x0, y0, x1, y1 = poly.bounds
    ring = [list(map(lambda c: round(c, 3), p)) for p in poly.exterior.coords]
    m.add("STRUCT1", "slab", "W", "G", [x0, y0, zg - 0.2, x1, y1, zg], pts=ring, holes=[], kind="link floor")
    m.add("STRUCT1", "slab", "W", "G", [x0, y0, zt - B.SLAB_T, x1, y1, zt], pts=ring, holes=[], kind="link roof")
    for (pu, pv) in ends:                                    # glass sides
        seg = [pu, pv, 0.0, wv0 if pv < (wv0 + wv1) / 2 else wv1]
        L = math.hypot(seg[2] - seg[0], seg[3] - seg[1])
        m.add(OWNER, "wall", "W", "G", [min(seg[0], seg[2]) - 0.05, min(seg[1], seg[3]) - 0.05, zg, max(seg[0], seg[2]) + 0.05,
              max(seg[1], seg[3]) + 0.05, zt], fire=False, kind="exterior", material="glass", seg=seg, t=0.1, length=round(L, 2), mullion=1.5)
    _door(m, "W", "G", "v", (wv0 + wv1) / 2 - 0.9, 0.125, 1.8, -1, kind="double door")
    av0, av1 = (B.to_local("A", *B.to_global("W", 0.0, wv))[1] for wv in (wv0, wv1))
    _door(m, "A", "G", "v", (av0 + av1) / 2 - 0.9, 19.825, 1.8, 1, kind="double door")


def _seg_of(a0, b0, a1, b1):
    if a1 - a0 >= b1 - b0:
        c = (b0 + b1) / 2
        return [a0, c, a1, c]
    c = (a0 + a1) / 2
    return [c, b0, c, b1]


# ------------------------------------------------------------------------------------------------
# Envelope: exterior walls on every free edge of every floor plate, windows, parapets, roofs
# ------------------------------------------------------------------------------------------------
def _material(zone, lv, a, b):
    """[T] p25: glass at the main entrance front + library; composite wood panel 70 %; concrete below ground."""
    (u0, v0), (u1, v1) = a, b
    if zone == "C":
        if lv in ("G", "L1") and abs(u0 - B.C_GROUND_U0) < 0.05 and abs(u1 - B.C_GROUND_U0) < 0.05:
            return "glass"
        if lv == "L2" and max(u0, u1) <= B.C_GROUND_U0 + 0.05:
            return "glass"
        if lv == "B" and abs(u0 - B.C_GROUND_U0) < 0.05 and abs(u1 - B.C_GROUND_U0) < 0.05:
            return "glass"                                 # basement front opens onto the light well
    if lv == "B":
        return "concrete"
    return "panel"


def _hash(*a):
    return int(hashlib.md5(repr(a).encode()).hexdigest()[:8], 16)


def _windows(m, zone, lv, wid, a, b, length, mat):
    """Thesis p25 "play of openings": vertical slots of irregular width and spacing. Placed per facade
    bay (between columns / cross walls), each bay ~40-50 % glazed so every room gets >= 1/8 daylight."""
    if mat not in ("panel", "concrete"):
        return 0
    z0, z1 = lvl_z(lv)
    sill, head = {"B": (1.6, 3.3), "G": (0.45, 2.8)}.get(lv, (0.5, 3.15))
    (u0, v0), (u1, v1) = a, b
    du, dv = (u1 - u0) / length, (v1 - v0) / length
    stops = [0.0, length]
    for g in B.GRID.get(zone, {}).get("u", []):
        if abs(du) > 0.5:
            s_ = (g - u0) / du
            if 0 < s_ < length:
                stops.append(s_)
    for g in B.GRID.get(zone, {}).get("v", []):
        if abs(dv) > 0.5:
            s_ = (g - v0) / dv
            if 0 < s_ < length:
                stops.append(s_)
    for w in m.q(type="wall", zone=zone, level=lv):
        if w["meta"].get("kind") == "exterior":
            continue
        bb = w["bb"]
        cu, cv = (bb[0] + bb[3]) / 2, (bb[1] + bb[4]) / 2
        s_ = ((cu - u0) * du + (cv - v0) * dv)
        p = (u0 + du * s_, v0 + dv * s_)
        if 0 < s_ < length and bb[0] - 0.45 <= p[0] <= bb[3] + 0.45 and bb[1] - 0.45 <= p[1] <= bb[4] + 0.45:
            stops.append(s_)
    stops = sorted(stops)
    out = 0
    for k, (sa, sb) in enumerate(zip(stops, stops[1:])):
        lo, hi = sa + 0.45, sb - 0.45                     # 0.45 m pier at each column / wall
        span = hi - lo
        if span < 0.6:
            continue
        h = _hash(zone, lv, round(u0, 1), round(v0, 1), k)
        target = span * (0.50 + (h % 3) * 0.05)
        widths, tot, i = [], 0.0, h
        while True:
            w = WIN_W[i % len(WIN_W)]
            i = i // 3 + 7 if i > 50 else i + 1
            if tot + w > target + 0.3 or tot + w + 0.6 * len(widths) > span:
                break
            widths.append(w)
            tot += w
        if not widths:
            widths = [min(0.6, span)]
            tot = widths[0]
        free = span - tot
        n = len(widths)
        # irregular gaps: weights from the hash, normalised to the free length
        wts = [1 + ((h >> (3 * j)) % 4) for j in range(n + 1)]
        wts[0] *= 0.6
        wts[-1] *= 0.6
        gaps = [free * x / sum(wts) for x in wts]
        pos = lo + gaps[0]
        for j, w in enumerate(widths):
            pa = (u0 + du * pos, v0 + dv * pos)
            pb = (u0 + du * (pos + w), v0 + dv * (pos + w))
            sl = sill if ((h >> j) & 3) else max(0.1, sill - 0.35)    # a few low "bench" windows
            m.add(OWNER, "window", zone, lv,
                  [min(pa[0], pb[0]) - 0.13 * abs(dv), min(pa[1], pb[1]) - 0.13 * abs(du), z0 + sl,
                   max(pa[0], pb[0]) + 0.13 * abs(dv), max(pa[1], pb[1]) + 0.13 * abs(du), z0 + head],
                  wall=wid, seg=[pa[0], pa[1], pb[0], pb[1]], sill=sl, head=head, width=w,
                  kind="aluminium tilt-turn, anthracite frame")
            out += 1
            pos += w + gaps[j + 1]
    return out


def _free_edges(zone, lv):
    """Edges of this zone's floor plate that face outside (not another zone's floor)."""
    fl = floor_local(zone, lv)
    if fl.is_empty:
        return []
    # the amphitheatre is a separate volume: a wing never relies on it to close its own envelope
    skip = {zone} | ({"A"} if zone in ("W", "E", "C") else set())
    others = unary_union([floor_global(z, lv) for z in B.ZONES if z not in skip and not floor_global(z, lv).is_empty]
                         or [Polygon()])
    from ..model import _global_poly  # noqa
    coords = list(fl.exterior.coords)
    edges = []
    for a, b in zip(coords, coords[1:]):
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L < 0.3:
            continue
        # sample the outside of the edge at several points; keep the free sub-runs
        nx, ny = (b[1] - a[1]) / L, -(b[0] - a[0]) / L          # outward normal for a CCW ring
        if fl.contains(Point((a[0] + b[0]) / 2 + nx * 0.3, (a[1] + b[1]) / 2 + ny * 0.3)):
            nx, ny = -nx, -ny
        n = max(2, int(L / 0.25))
        free = []
        for k in range(n):
            t0 = (k + 0.5) / n
            px, py = a[0] + (b[0] - a[0]) * t0 + nx * 0.4, a[1] + (b[1] - a[1]) * t0 + ny * 0.4
            gx, gy = B.to_global(zone, px, py)
            free.append(not others.contains(Point(gx, gy)))
        k = 0
        while k < n:
            if not free[k]:
                k += 1
                continue
            j = k
            while j < n and free[j]:
                j += 1
            ta, tb = k / n, j / n
            pa = (a[0] + (b[0] - a[0]) * ta, a[1] + (b[1] - a[1]) * ta)
            pb = (a[0] + (b[0] - a[0]) * tb, a[1] + (b[1] - a[1]) * tb)
            if math.hypot(pb[0] - pa[0], pb[1] - pa[1]) > 0.3:
                edges.append((pa, pb, (-nx, -ny)))               # inward normal
            k = j
    return edges


CIRC = {"corridor", "lobby", "stair"}
SEAM_SHIFT = {"G": 0.62}      # [D] p17 trace: support 100 % at v = -0.2..-0.8, 0 % on the C edge


def _seam_walls(m):
    """Where a wing room meets the gallery block at a skewed seam, the envelope routine leaves the shared edge
    open. The thesis draws a wall on the gallery block's edge (L2 trace: Lecture 2-4 | Library). Add it on
    every C room edge whose outside neighbour is a wing room, unless both sides are circulation."""
    from shapely.geometry import Polygon as P_, Point as Pt
    added = 0
    for lv in ("B", "G", "L1", "L2"):
        wing = []
        for r in m.q(type="room", level=lv):
            if r["zone"] in ("W", "E"):
                wing.append((r, P_([B.to_global(r["zone"], u, v) for u, v in r["meta"]["pts"]])))
        cwalls = [w["bb"] for w in m.q(type="wall", zone="C", level=lv)]
        wwalls = [P_([B.to_global(w["zone"], u, v) for u, v in ((w["bb"][0], w["bb"][1]), (w["bb"][3], w["bb"][1]),
                                                                (w["bb"][3], w["bb"][4]), (w["bb"][0], w["bb"][4]))])
                  for w in m.q(type="wall", level=lv) if w["zone"] in ("W", "E")]
        for rc in m.q(type="room", zone="C", level=lv):
            x0, y0, x1, y1 = P_(rc["meta"]["pts"]).bounds
            edges = [("v", y0, x0, x1, -1), ("v", y1, x0, x1, 1), ("u", x0, y0, y1, -1), ("u", x1, y0, y1, 1)]
            for ax, line, a0, a1, side in edges:
                hits = []
                a = a0 + 0.1
                while a < a1 - 0.05:
                    pu, pv = (a, line + side * 0.45) if ax == "v" else (line + side * 0.45, a)
                    g = Pt(*B.to_global("C", pu, pv))
                    nb = next((r for r, P in wing if P.buffer(0.05).contains(g)), None)
                    covered = any(b[0] - 0.05 <= pu <= b[3] + 0.05 and b[1] - 0.05 <= pv <= b[4] + 0.05 or
                                  (b[0] - 0.05 <= (a if ax == "v" else line) <= b[3] + 0.05 and
                                   b[1] - 0.05 <= (line if ax == "v" else a) <= b[4] + 0.05) for b in cwalls)
                    eg = Pt(*B.to_global("C", *((a, line + side * 0.1) if ax == "v" else (line + side * 0.1, a))))
                    covered = covered or any(P.distance(eg) < 1.2 for P in wwalls)     # wing wall already closes the seam
                    need = nb is not None and not covered and not (nb["meta"]["rtype"] in CIRC and rc["meta"]["rtype"] in CIRC)
                    hits.append((a, need))
                    a += 0.1
                run = None
                for a, need in hits + [(a1, False)]:
                    if need and run is None:
                        run = a - 0.1
                    if not need and run is not None:
                        lo, hi = max(a0 - 0.25, run), min(a1 + 0.25, a)
                        # skewed corner: the probe 0.45 m out misses the wing room in the last metre or so, which left a
                        # 1.1 m slot straight into the corner of Lecture 2-3. Run the wall on to the corner if the room is right there.
                        def _wing_at(t):
                            q = Pt(*B.to_global("C", *((t, line + side * 0.15) if ax == "v" else (line + side * 0.15, t))))
                            return any(P.distance(q) < 0.4 for _, P in wing)          # room edge is skewed: a sliver lies between
                        if a1 - hi < 1.3 and all(_wing_at(t) for t in (hi + 0.1, (hi + a1) / 2, a1 - 0.1)):
                            hi = a1
                        if lo - a0 < 1.3 and all(_wing_at(t) for t in (lo - 0.1, (lo + a0) / 2, a0 + 0.1)):
                            lo = a0
                        if hi - lo > 0.4:
                            if ax == "v":
                                v0_, v1_ = (line - 0.2, line) if side < 0 else (line, line + 0.2)
                                sh = SEAM_SHIFT.get(lv, 0.0) * side          # [D] traced line (p17) sits outside the C edge at G
                                v0_, v1_ = v0_ + sh, v1_ + sh
                                _wall(m, "C", lv, lo, v0_, hi, v1_, kind="partition", seam=True)
                            else:
                                u0_, u1_ = (line - 0.2, line) if side < 0 else (line, line + 0.2)
                                _wall(m, "C", lv, u0_, lo, u1_, hi, kind="partition", seam=True)
                            added += 1
                        run = None
    return added


def _envelope(m):
    T = 0.25
    for zone in ("W", "E", "C"):
        for lv in ("B", "G", "L1", "L2"):
            z0, z1 = lvl_z(lv)
            for pa, pb, (inx, iny) in _free_edges(zone, lv):
                L = math.hypot(pb[0] - pa[0], pb[1] - pa[1])
                mat = _material(zone, lv, pa, pb)
                # centre line 0.125 inside the outer face
                ca = (pa[0] + inx * T / 2, pa[1] + iny * T / 2)
                cb = (pb[0] + inx * T / 2, pb[1] + iny * T / 2)
                bb = [min(ca[0], cb[0]) - T / 2 * abs(iny) - (0.02 if abs(iny) < 0.99 else 0),
                      min(ca[1], cb[1]) - T / 2 * abs(inx) - (0.02 if abs(inx) < 0.99 else 0), z0,
                      max(ca[0], cb[0]) + T / 2 * abs(iny), max(ca[1], cb[1]) + T / 2 * abs(inx), z1]
                wid = m.add(OWNER, "wall", zone, lv, bb, fire=False, kind="exterior", material=mat,
                            seg=[ca[0], ca[1], cb[0], cb[1]], t=T, length=round(L, 2),
                            mullion=1.5 if mat == "glass" else None)
                _windows(m, zone, lv, wid, ca, cb, L, mat)
    # ---------------- amphitheatre foyer link: glaze every open edge the hall's own walls do not close ----------------
    lv = "G"
    z0, z1 = lvl_z(lv)
    hall = [w["meta"]["seg"] for w in m.q(type="wall", zone="A", level=lv) if w["meta"].get("seg")]
    def _near_hall(p):
        for (a0, b0, a1, b1) in hall:
            L_ = math.hypot(a1 - a0, b1 - b0) or 1e-9
            t_ = max(0, min(1, ((p[0] - a0) * (a1 - a0) + (p[1] - b0) * (b1 - b0)) / L_ ** 2))
            if math.hypot(p[0] - a0 - t_ * (a1 - a0), p[1] - b0 - t_ * (b1 - b0)) < 0.4:
                return True
        return False
    for pa, pb, (inx, iny) in _free_edges("A", lv):
        L = math.hypot(pb[0] - pa[0], pb[1] - pa[1])
        n = max(2, int(L / 0.25))
        pts = [(pa[0] + (pb[0] - pa[0]) * k / n, pa[1] + (pb[1] - pa[1]) * k / n) for k in range(n + 1)]
        k = 0
        while k < n:
            if _near_hall(((pts[k][0] + pts[k + 1][0]) / 2, (pts[k][1] + pts[k + 1][1]) / 2)):
                k += 1
                continue
            j = k
            while j < n and not _near_hall(((pts[j][0] + pts[j + 1][0]) / 2, (pts[j][1] + pts[j + 1][1]) / 2)):
                j += 1
            qa, qb = pts[k], pts[j]
            Lq = math.hypot(qb[0] - qa[0], qb[1] - qa[1])
            if Lq > 0.3:
                ca = (qa[0] + inx * T / 2, qa[1] + iny * T / 2)
                cb = (qb[0] + inx * T / 2, qb[1] + iny * T / 2)
                bb = [min(ca[0], cb[0]) - T / 2, min(ca[1], cb[1]) - T / 2, z0, max(ca[0], cb[0]) + T / 2, max(ca[1], cb[1]) + T / 2, z1]
                m.add(OWNER, "wall", "A", lv, bb, fire=False, kind="exterior", material="glass",
                      seg=[ca[0], ca[1], cb[0], cb[1]], t=T, length=round(Lq, 2), mullion=1.5, src="[A] foyer link glazing")
            k = j
    # ---------------- parapets [T] p21: 0.8 m wings, 1.2 m gallery block ----------------
    for zone in ("W", "E", "C"):
        h = B.PARAPET_CENTRE if zone == "C" else B.PARAPET_WING
        for pa, pb, (inx, iny) in _free_edges(zone, "L2"):
            ca = (pa[0] + inx * 0.1, pa[1] + iny * 0.1)
            cb = (pb[0] + inx * 0.1, pb[1] + iny * 0.1)
            m.add(OWNER, "parapet", zone, "ROOF",
                  [min(ca[0], cb[0]) - 0.1, min(ca[1], cb[1]) - 0.1, B.ROOF,
                   max(ca[0], cb[0]) + 0.1, max(ca[1], cb[1]) + 0.1, B.ROOF + h],
                  seg=[ca[0], ca[1], cb[0], cb[1]], t=0.2, material="panel")
    # ---------------- gallery lantern: clerestory + skylight over the void [T] p22, p13 ----------------
    gu0, gu1, gv0, gv1 = B.void("ROOF")
    zt = B.GALLERY_ROOF
    for seg in ([gu0, gv0, gu1, gv0], [gu1, gv0, gu1, gv1], [gu1, gv1, gu0, gv1], [gu0, gv1, gu0, gv0]):
        m.add(OWNER, "glazing", "C", "ROOF",
              [min(seg[0], seg[2]) - 0.05, min(seg[1], seg[3]) - 0.05, B.ROOF + 0.3,
               max(seg[0], seg[2]) + 0.05, max(seg[1], seg[3]) + 0.05, zt - 0.6],
              kind="clerestory", seg=seg, mullion=1.5)
    m.add(OWNER, "roof", "C", "ROOF", [gu0 - 0.6, gv0 - 0.6, zt, gu1 + 0.6, gv1 + 0.6, zt + 0.08],
          kind="sandwich panel 80 mm", material="metal", skylight=[gu0 + 2.0, gv0 + 1.5, gu1 - 2.0, gv1 - 1.5])
    m.add(OWNER, "roof", "A", "ROOF", [-0.2, -0.2, B.AMPH_ROOF, 17.65, 17.65, B.AMPH_ROOF + 0.15],
          kind="standing-seam metal roof", material="metal")
    # ---------------- entrance: glazed vestibule, plateau + ramp + steps [D] p17 ----------------
    zg = lvl_z("G")[0]
    for seg, door in (([6.0, 4.55, 6.0, 8.55], True), ([6.0, 4.55, 8.0, 4.55], False), ([6.0, 8.55, 8.0, 8.55], False)):
        m.add(OWNER, "glazing", "C", "G",
              [min(seg[0], seg[2]) - 0.05, min(seg[1], seg[3]) - 0.05, zg, max(seg[0], seg[2]) + 0.05,
               max(seg[1], seg[3]) + 0.05, zg + 3.0], kind="vestibule", seg=seg, mullion=1.0)
    _door(m, "C", "G", "v", 5.65, 6.0, 1.8, -1, kind="sliding glass door")
    _door(m, "C", "G", "v", 5.65, 8.125, 1.8, -1, kind="sliding glass door")   # inner leaf of the draught lobby, into the hall
    m.add(OWNER, "site", "C", "G", [2.0, 1.5, 0.0, 8.0, 11.6, zg], kind="entrance plateau", material="stone")
    m.add(OWNER, "site", "C", "G", [-6.0, 1.5, 0.0, 2.0, 3.1, zg], kind="ramp 1:12", material="stone")
    m.add(OWNER, "site", "C", "G", [0.6, 3.5, 0.0, 2.0, 9.6, zg], kind="steps 4 x 150", material="stone")
    # basement light well in front of the gallery block (pink excavation p18)
    m.add(OWNER, "site", "C", "B", [3.5, 0.4, -3.2, 8.0, 13.7, -3.1], kind="light well floor", material="gravel")
    # amphitheatre external stair (metal sheet clad) [T] p25
    m.add(OWNER, "site", "A", "G", [-2.2, -1.2, -3.2, 0.0, 4.6, 0.0], kind="external stair", material="metal")


def fix(m, issues):
    """ARCH1 owns accessibility and layout issues (e.g. no lift - R22)."""
    done = 0
    for it in issues:
        if it["rule"] == "R22" and not m.q(type="lift"):
            # Thesis has only a stair platform lift; add one 13-person lift next to the core [design change]
            for lv in ("B", "G", "L1", "L2"):
                z0, z1 = lvl_z(lv)
                m.add(OWNER, "lift", "C", lv, [21.5, 8.2, z0, 23.1, 9.9, z1], note="added by ARCH1, R22; in the bay behind the green wall, door north, clear of stair 2")
                for f in [e for e in m.els.values() if e["zone"] == "C" and e["level"] == lv and e["type"] in CEILING_ITEMS
                          and e["bb"][0] < 23.2 and e["bb"][3] > 21.4 and e["bb"][1] < 10.0 and e["bb"][4] > 8.1]:
                    m.remove(f["id"])          # nothing hangs in the shaft (the lighting check re-lays the room)
            done += 1
    return done
