"""STRUCT 1 - base frame. [T] p22: RC columns + slabs, isolated RC pad footings,
steel gallery trusses with sandwich panel, prestressed beams for the 10 m L2 cantilever."""
from shapely.geometry import Point, LineString, box
from .. import brief as B
from ..model import floor_local, lvl_z

OWNER = "STRUCT1"
LEVELS = ("B", "G", "L1", "L2")


def _v_extent(zone, level, u):
    fl = floor_local(zone, level)
    seg = LineString([(u, -1), (u, B.ZONES[zone]["Wd"] + 1)]).intersection(fl)
    if seg.is_empty:
        return None
    ys = [c[1] for c in (seg.coords if seg.geom_type == "LineString" else
                         [c for g in seg.geoms for c in g.coords])]
    return min(ys), max(ys)


def draft(m):
    c = B.COL / 2
    for zone in ("W", "E", "C"):
        g = B.GRID[zone]
        for lv in LEVELS:
            z0, z1 = lvl_z(lv)
            fl = floor_local(zone, lv).buffer(0.05)
            # ---- columns ----
            for u in g["u"]:
                for v in g["v"]:
                    if not fl.contains(Point(u, v)):
                        continue
                    if zone == "C" and lv != "L2" and u < B.C_GROUND_U0 - 0.01:
                        continue
                    if zone == "C" and u < B.C_GROUND_U0 - 0.01:
                        continue            # cantilever: no columns under the library
                    gu0, gu1, gv0, gv1 = B.void("L1")
                    if zone == "C" and lv != "B" and gu0 < u < gu1 and gv0 < v < gv1:
                        continue
                    m.add(OWNER, "column", zone, lv, [u - c, v - c, z0, u + c, v + c, z1 - B.SLAB_T],
                          grid=f"{zone}{g['u'].index(u)+1}/{g['v'].index(v)+1}")
                    if lv == "B":
                        m.add(OWNER, "footing", zone, lv, [u - 0.9, v - 0.9, z0 - 0.9, u + 0.9, v + 0.9, z0 - 0.3])
            # ---- beams along v at every u grid line (span across the wing) ----
            for u in g["u"]:
                ext = _v_extent(zone, lv, u)
                if not ext or (zone == "C" and u < B.C_GROUND_U0 - 0.01 and lv != "L2"):
                    continue
                if zone == "C" and lv == "L2" and u < 0.2:
                    continue
                m.add(OWNER, "beam", zone, lv,
                      [u - B.BEAM_W / 2, ext[0], z1 - B.BEAM_D, u + B.BEAM_W / 2, ext[1], z1 - B.SLAB_T],
                      span="v")
            # ---- slab over this level (polygon) ----
            top = floor_local(zone, "L2" if lv == "L2" else ({"B": "G", "G": "L1", "L1": "L2"}[lv]))
            if zone == "C" and lv in ("G", "L1", "L2"):
                gu0, gu1, gv0, gv1 = B.void({"G": "L1", "L1": "L2", "L2": "ROOF"}[lv])
                top = top.difference(box(gu0, gv0, gu1, gv1))
            if zone == "C":
                for w in B.stair_well(lv):                      # open stairwell: the flight above rises through it
                    top = top.difference(box(*w))
            if top.geom_type != "Polygon":
                top = max(top.geoms, key=lambda q: q.area)
            x0, y0, x1, y1 = top.bounds
            m.add(OWNER, "slab", zone, lv, [x0, y0, z1 - B.SLAB_T, x1, y1, z1],
                  pts=[list(p) for p in top.exterior.coords],
                  holes=[[list(p) for p in h.coords] for h in top.interiors])
        # ground-bearing slab under the basement
        fl = floor_local(zone, "B")
        x0, y0, x1, y1 = fl.bounds
        z0, _ = lvl_z("B")
        m.add(OWNER, "slab", zone, "B", [x0, y0, z0 - B.SLAB_T, x1, y1, z0],
              pts=[list(p) for p in fl.exterior.coords], holes=[], ground=True)

    # ---- prestressed cantilever beams, gallery block, under L2 floor and roof [T] ----
    for lvl_top, zt in (("L1", B.LEVEL["L2"]["ffl"]), ("L2", B.ROOF)):
        for v in B.GRID["C"]["v"]:
            m.add(OWNER, "beam", "C", lvl_top, [-2.0 + 2.3 * v / B.ZONES["C"]["Wd"] + 0.25, v - 0.2, zt - B.PT_BEAM_D, 16.6, v + 0.2, zt - B.SLAB_T],
                  span="u", prestressed=True)
    # ---- gallery roof steel trusses H=600 at +13.55 [T][D] ----
    gu0, gu1, gv0, gv1 = B.void("ROOF")
    for u in (gu0, gu0 + 3, gu0 + 6, gu1):
        m.add(OWNER, "truss", "C", "L2", [u - 0.1, gv0 - 0.3, B.GALLERY_ROOF - 0.6, u + 0.1, gv1 + 0.3,
                                          B.GALLERY_ROOF], steel=True)
    for v in (gv0, gv1):
        m.add(OWNER, "column", "C", "L2", [gu0 - 0.15, v - 0.15, B.ROOF, gu0 + 0.15, v + 0.15, B.GALLERY_ROOF - 0.6], steel=True)
        m.add(OWNER, "column", "C", "L2", [gu1 - 0.15, v - 0.15, B.ROOF, gu1 + 0.15, v + 0.15, B.GALLERY_ROOF - 0.6], steel=True)
    # ---- amphitheatre: perimeter columns, 17 m roof beams, footings ----
    g = B.GRID["A"]
    for u in g["u"]:
        for v in g["v"]:
            if u == g["u"][1] and v == g["v"][1]:
                continue
            m.add(OWNER, "column", "A", "G", [u - c, v - c, B.AMPH_FLOOR[0], u + c, v + c, B.AMPH_ROOF - 1.0])
            m.add(OWNER, "footing", "A", "G", [u - 0.9, v - 0.9, B.AMPH_FLOOR[0] - 0.9, u + 0.9, v + 0.9, B.AMPH_FLOOR[0] - 0.3])
    for u in g["u"]:
        m.add(OWNER, "beam", "A", "G", [u - 0.2, 0.0, B.AMPH_ROOF - 1.0, u + 0.2, 17.45, B.AMPH_ROOF - B.SLAB_T], span="v")
    m.add(OWNER, "slab", "A", "G", [0, 0, B.AMPH_ROOF - B.SLAB_T, 17.45, 17.45, B.AMPH_ROOF],
          pts=[[0, 0], [17.45, 0], [17.45, 17.45], [0, 17.45], [0, 0]], holes=[])


def fix(m, issues):
    return 0    # structure is the fixed reference; it never moves
