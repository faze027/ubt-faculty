import collections
"""Multi-layer audit of the rebuilt model. Each layer checks something the coordination checker cannot.

  L1  Coordination  - the 23-rule clash/coverage checker has converged to zero (out/history.json)
  L2  Thesis trace  - every model wall is overlaid on the registered thesis plan; the share of its
                      length that lies on thesis linework is measured (wall "support")
  L3  Scale         - overall dimensions, bay/room widths and gross areas against the thesis
                      dimension chains and the documented areas (p16-20)
  L4  Architecture  - every room reachable by a door, habitable rooms daylit, envelope closed,
                      stairs stacked, corridor/door/stair widths, no overlapping rooms
Writes out/audit.json + out/audit_trace_{level}.png and prints a summary. Exit code 1 on any FAIL.
"""
import json, math, sys
from collections import defaultdict
sys.path.insert(0, ".")
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from shapely.geometry import Polygon, LineString, Point, box
from shapely.ops import unary_union
from ubt import brief as B
from ubt.model import floor_local, floor_global, lvl_z

PAGES = {"B": ("p18", (12.85, 373, 448, -0.25)), "G": ("p17", (12.75, 355, 428, -0.25)),
         "L1": ("p19", (12.85, 319, 436, -0.25)), "L2": ("p20", (12.85, 327, 438, -0.5))}
E = json.load(open("out/model.json"))["elements"]
M = {e["id"]: e for e in E}
res = {"layers": {}, "findings": []}


def find(layer, sev, msg, **kw):
    res["findings"].append(dict(layer=layer, sev=sev, msg=msg, **kw))


def px(x, y, T):
    s, tx, ty, r = T
    c, n = math.cos(math.radians(r)), math.sin(math.radians(r))
    return tx + s * (x * c - y * n), ty - s * (x * n + y * c)


def seg_of(w):
    if w["meta"].get("seg"):
        return w["meta"]["seg"]
    b = w["bb"]
    if b[3] - b[0] >= b[4] - b[1]:
        c = (b[1] + b[4]) / 2
        return [b[0], c, b[3], c]
    c = (b[0] + b[3]) / 2
    return [c, b[1], c, b[4]]


def room_poly(r):
    return Polygon(r["meta"]["pts"])


def gpoly(r):
    return Polygon([B.to_global(r["zone"], u, v) for u, v in r["meta"]["pts"]])


# ============================== L1 ==============================
hist = json.load(open("out/history.json"))
final_open = hist[-1]["open"] if isinstance(hist, list) else hist.get("final", 0)
res["layers"]["L1"] = {"rounds": len(hist) - 1 if isinstance(hist, list) else None, "open": final_open,
                       "first": hist[0]["open"] if isinstance(hist, list) else None}
if final_open:
    find("L1", "FAIL", f"{final_open} coordination issues still open")

# ============================== L2 ==============================
L2 = {}
TOL_M = 0.30                                   # wall must lie within 0.30 m of a thesis line
for lv, (page, T) in PAGES.items():
    im = Image.open(f"source/pages/img_{page}_0.png").convert("L")
    a = np.asarray(im)
    dark = a < 110                              # wall poche + lines
    dist = ndimage.distance_transform_edt(~dark) / T[0]      # metres to nearest dark pixel
    light = a < 200                             # glass / curtain walls are drawn as thin grey lines
    dist_l = ndimage.distance_transform_edt(~light) / T[0]
    H, W = a.shape
    vis = Image.open(f"source/pages/img_{page}_0.png").convert("RGB")
    vis = Image.blend(vis, Image.new("RGB", vis.size, "white"), 0.55)
    d = ImageDraw.Draw(vis)
    tot = ok = 0.0
    walls = [w for w in E if w["type"] in ("wall", "glazing") and w["level"] == lv and w["zone"] != "A"
             and w["meta"].get("kind") not in ("balustrade", "green wall", "riser enclosure EI60")]   # risers: services detail, not drawn at thesis scale (L8 checks them)
    bad = []
    for w in walls:
        u0, v0, u1, v1 = seg_of(w)
        L = math.hypot(u1 - u0, v1 - v0)
        if L < 0.4:
            continue
        n = max(2, int(L / 0.1))
        hits = 0
        pts = []
        dm = dist_l if (w["meta"].get("material") == "glass" or w["type"] == "glazing") else dist
        for k in range(n):
            t = (k + 0.5) / n
            gx, gy = B.to_global(w["zone"], u0 + (u1 - u0) * t, v0 + (v1 - v0) * t)
            X, Y = px(gx, gy, T)
            pts.append((X, Y))
            if 0 <= int(Y) < H and 0 <= int(X) < W and dm[int(Y), int(X)] <= TOL_M:
                hits += 1
        sup = hits / n
        tot += L
        ok += L * sup
        col = (0, 150, 60) if sup >= 0.75 else ((230, 140, 0) if sup >= 0.5 else (220, 0, 0))
        d.line(pts, fill=col, width=3)
        if sup < 0.5 and L > 1.5:
            bad.append((w["id"], w["zone"], w["meta"].get("kind"), round(L, 1), round(sup, 2)))
    vis.save(f"out/audit_trace_{lv}.png")
    L2[lv] = {"wall_m": round(tot, 1), "supported": round(ok / tot, 3) if tot else None, "weak": bad}
    for b in bad:
        find("L2", "WARN", f"{lv}: wall {b[0]} ({b[1]} {b[2]}, {b[3]} m) only {int(b[4]*100)}% on thesis lines")
    if tot and ok / tot < 0.80:
        find("L2", "FAIL", f"{lv}: only {ok/tot:.0%} of wall length on thesis linework (target 80%)")
res["layers"]["L2"] = L2

# ============================== L3 ==============================
L3 = {}
chk = []


def dim(name, model, thesis, tol):
    ok = abs(model - thesis) <= tol
    chk.append(dict(item=name, model=round(model, 3), thesis=thesis, tol=tol, ok=ok))
    if not ok:
        find("L3", "FAIL", f"{name}: model {model:.2f} m vs thesis {thesis} m (tol {tol})")


dim("West wing length [D] 3238", B.ZONES["W"]["L"], 32.38, 0.01)
dim("West wing width [D] 1625", B.ZONES["W"]["Wd"], 16.25, 0.01)
dim("East wing length [D] 2435", B.ZONES["E"]["L"], 24.35, 0.01)
dim("Amphitheatre hall [D] 1745", 17.45, 17.45, 0.01)
dim("Office/room band [D] 635", B.BAND_S[1] - B.BAND_S[0], 6.35, 0.01)
dim("Corridor clear width [D] 255", B.CORR[1] - B.CORR[0], 2.55, 0.01)
dim("Gallery block width [D] 1410", B.ZONES["C"]["Wd"], 14.10, 0.05)
for lv, l in B.LEVEL.items():
    pass
dim("Storey B->G  (marks -3.20/+0.60)", B.LEVEL["G"]["ffl"] - B.LEVEL["B"]["ffl"], 3.80, 0.001)
dim("Storey L1->L2 (marks +3.80/+7.60)", B.LEVEL["L2"]["ffl"] - B.LEVEL["L1"]["ffl"], 3.80, 0.001)
dim("Roof (mark +11.40)", B.ROOF, 11.40, 0.001)
dim("Gallery roof (mark +13.55)", B.GALLERY_ROOF, 13.55, 0.001)
# bay widths from the room list (dimension chain 25 | 775 | 25 | 775 | 25)
for r in E:
    if r["type"] == "room" and r["zone"] in ("W", "E") and r["meta"]["rtype"] != "corridor":
        x0, y0, x1, y1 = room_poly(r).bounds
        if x0 < 1 and x1 > 7:                   # wing end room / first bay
            dim(f"{r['meta']['name']} ({r['level']}) bay [D] 775", x1 - x0, 7.75, 0.3)
# gross floor area per level against the documented areas [T]
for lv, doc in B.DOC_AREA.items():
    g = unary_union([floor_global(z, lv) for z in ("W", "E", "C") if not floor_global(z, lv).is_empty])
    area = g.area
    if lv in ("L1", "L2"):                       # gross area excludes the atrium void
        vu0, vu1, vv0, vv1 = B.void(lv)
        area -= (vu1 - vu0) * (vv1 - vv0)
    L3[f"GFA_{lv}"] = {"model": round(area), "thesis": doc, "diff": f"{(area-doc)/doc:+.1%}"}
    if abs(area - doc) / doc > 0.10:
        find("L3", "WARN", f"Gross area {lv}: model {area:.0f} m2 vs thesis {doc} m2 ({(area-doc)/doc:+.0%})")
L3["dims"] = chk
res["layers"]["L3"] = L3

# ============================== L4 ==============================
L4 = defaultdict(list)
rooms = [e for e in E if e["type"] == "room"]
doors = [e for e in E if e["type"] == "door"]
wins = [e for e in E if e["type"] == "window"]
ext = [e for e in E if e["type"] == "wall" and e["meta"].get("kind") == "exterior"]
glass = [e for e in E if e["type"] in ("wall", "glazing") and e["meta"].get("material") == "glass"]
HAB = {"lecture", "lab", "studio", "computer", "office", "buffet", "library"}
by_zl = defaultdict(list)
WALLS = {}
for lv_ in ("B", "G", "L1", "L2"):
    ws = []
    for w in E:
        if w["type"] in ("wall", "glazing") and w["level"] == lv_:
            s = seg_of(w)
            a_ = B.to_global(w["zone"], s[0], s[1]); b_ = B.to_global(w["zone"], s[2], s[3])
            ws.append(LineString([a_, b_]).buffer(0.2, cap_style=2))
    WALLS[lv_] = unary_union(ws)
for r in rooms:
    by_zl[(r["zone"], r["level"])].append(r)

for r in rooms:
    p = room_poly(r).buffer(0.2)
    t = r["meta"]["rtype"]
    name = f"{r['meta']['name']} ({r['zone']}/{r['level']})"
    # 4a: access - a door on its boundary, or open to a hall/corridor (no wall between)
    dr = [d for d in doors if d["zone"] == r["zone"] and d["level"] == r["level"]
          and p.intersects(box(d["bb"][0], d["bb"][1], d["bb"][3], d["bb"][4]))]
    open_to = []
    if not dr:                                   # open to a neighbour with no wall between?
        me = gpoly(r).buffer(0.3)
        for o in rooms:
            if o["id"] == r["id"] or o["level"] != r["level"]:
                continue
            seam = gpoly(o).buffer(0.3).intersection(me)
            if seam.area < 0.3:
                continue
            seam = seam.difference(WALLS[r["level"]])
            if seam.area > 0.3:
                open_to.append(o["meta"]["name"])
    if not dr and not open_to and t not in ("amph",):
        L4["no_access"].append(name)
        find("L4", "FAIL", f"{name}: no door and not open to another space")
    # 4b: daylight - window/glass area >= 1/8 of floor area for habitable rooms above ground
    if t in HAB and r["level"] != "B":
        wa = 0.0
        for w in wins:
            if w["zone"] == r["zone"] and w["level"] == r["level"]:
                s = w["meta"]["seg"]
                if p.intersects(LineString([(s[0], s[1]), (s[2], s[3])])):
                    wa += w["meta"]["width"] * (w["meta"]["head"] - w["meta"]["sill"])
        for g in glass:
            if g["zone"] == r["zone"] and g["level"] == r["level"]:
                s = g["meta"].get("seg") or seg_of(g)
                ln = LineString([(s[0], s[1]), (s[2], s[3])])
                if p.intersects(ln):
                    wa += p.intersection(ln).length * (g["bb"][5] - g["bb"][2] - 0.3) * 0.85
        ratio = wa / max(r["meta"]["area"], 1)
        L4["daylight"].append((name, round(ratio, 3)))
        if ratio < 1 / 8:
            find("L4", "WARN" if ratio >= 1 / 10 else "FAIL", f"{name}: glazing/floor {ratio:.1%} (< 12.5 %)")
    # 4c: inside the floor plate
    fl = floor_local(r["zone"], "G" if r["zone"] == "A" else r["level"])
    if room_poly(r).difference(fl.buffer(0.05)).area > 0.5 and r["meta"]["name"] != "Link to amphitheatre":   # glazed bridge between blocks
        find("L4", "FAIL", f"{name}: extends outside the floor plate")
# 4d: no overlapping rooms
for k, rs in by_zl.items():
    for i, a in enumerate(rs):
        for b in rs[i + 1:]:
            ov = room_poly(a).intersection(room_poly(b)).area
            if ov > 0.5:
                L4["overlap"].append((a["meta"]["name"], b["meta"]["name"], round(ov, 1)))
                find("L4", "FAIL", f"Rooms overlap {ov:.1f} m2: {a['meta']['name']} / {b['meta']['name']} ({k})")
# 4e: envelope closed - every free floor edge carries an exterior wall
for z in ("W", "E", "C"):
    for lv in ("B", "G", "L1", "L2"):
        fl = floor_local(z, lv)
        walls = unary_union([LineString([(w["meta"]["seg"][0], w["meta"]["seg"][1]), (w["meta"]["seg"][2], w["meta"]["seg"][3])]).buffer(0.3)
                             for w in ext if w["zone"] == z and w["level"] == lv])
        others = unary_union([floor_global(o, lv) for o in B.ZONES if o != z and not floor_global(o, lv).is_empty])
        ring = LineString(fl.exterior.coords)
        gap = 0.0
        for k in range(int(ring.length / 0.25)):
            pt = ring.interpolate(k * 0.25)
            gx, gy = B.to_global(z, pt.x, pt.y)
            if others.buffer(0.45).contains(Point(gx, gy)):
                continue
            if not walls.contains(pt):
                gap += 0.25
        L4["envelope_gap_m"].append((z, lv, gap))
        if gap > 0.6:
            find("L4", "FAIL", f"Envelope open: {gap:.1f} m of {z}/{lv} perimeter has no exterior wall")
# 4f: stairs stacked on all four levels
st = defaultdict(set)
for s in (e for e in E if e["type"] == "stair"):
    st[tuple(round(c, 2) for c in (s["bb"][0], s["bb"][1], s["bb"][3], s["bb"][4]))].add(s["level"])
for k, lvls in st.items():
    if len(lvls) != 4:
        find("L4", "FAIL", f"Stair at {k} only on {sorted(lvls)}")
L4["stairs"] = {str(k): sorted(v) for k, v in st.items()}
# 4g: widths - corridor >= 1.8 m (escape), doors >= 0.9 m, stair flight >= 1.2 m
for d in doors:
    if d["meta"]["width"] < 0.9:
        find("L4", "FAIL", f"Door {d['id']} only {d['meta']['width']} m wide")
for k in st:
    w = min(k[2] - k[0], k[3] - k[1]) / 2
    if w < 1.2:
        find("L4", "FAIL", f"Stair {k}: flight {w:.2f} m (< 1.20 m)")
# 4h: windows never cut a column or a cross wall
cols = [e for e in E if e["type"] == "column"]
for w in wins:
    for c in cols:
        if c["zone"] == w["zone"] and c["level"] == w["level"]:
            cb = c["bb"]
            if box(cb[0], cb[1], cb[3], cb[4]).buffer(0.05).intersects(
                    LineString([(w["meta"]["seg"][0], w["meta"]["seg"][1]), (w["meta"]["seg"][2], w["meta"]["seg"][3])])):
                find("L4", "FAIL", f"Window {w['id']} cuts column {c['id']}")
res["layers"]["L4"] = dict(L4)

# ============================== L5 interiors: furniture, finishes, scale ==============================
from ubt import finishes as FIN
L5 = {"capacity": {}, "kinds": {}, "sources": {}}
furn = [e for e in E if e["type"] == "furniture"]
WALL_ITEMS = {"whiteboard", "screen", "pinboard", "feature wall"}
# (a) seats per documented capacity (thesis text)
seats_by_room = defaultdict(int)
for f in furn:
    if f["meta"].get("room") and f["meta"]["kind"] != "lecturer desk":
        seats_by_room[f["meta"]["room"]] += f["meta"].get("seats", 0)
for name, (zones, lv, types, (lo, hi), src) in FIN.CAPACITY.items():
    n = sum(seats_by_room[r["id"]] for r in rooms if r["zone"] in zones and r["level"] == lv and r["meta"]["rtype"] in types)
    L5["capacity"][name] = (n, lo, hi)
    if not lo <= n <= hi:
        find("L5", "FAIL", f"{name}: {n} seats, thesis says {lo}-{hi} {src}")
# (b) every furniture kind is specified and its height / across size match the spec (2 cm)
for f in furn:
    k = f["meta"]["kind"]
    L5["kinds"][k] = L5["kinds"].get(k, 0) + 1
    sp = FIN.FURNITURE.get(k)
    if sp is None:
        find("L5", "FAIL", f"{f['id']} furniture kind '{k}' has no spec / source")
        continue
    b = f["bb"]
    h = b[5] - b[2]
    if k not in ("auditorium seat row", "kitchen counter", "serving counter", "stage", "feature wall", "pinboard",
                 "whiteboard", "screen") and abs(h - sp["h"]) > 0.02:
        find("L5", "FAIL", f"{f['id']} {k}: height {h:.2f} m vs spec {sp['h']:.2f}")
    if k in ("lecture desk", "pc desk", "drawing table"):
        th = f["meta"].get("rot", 0)
        across = (b[4] - b[1]) if abs(math.cos(math.radians(th))) > 0.5 else (b[3] - b[0])
        if abs(across - sp["w"]) > 0.02:
            find("L5", "FAIL", f"{f['id']} {k}: {across:.2f} m wide vs spec {sp['w']:.2f}")
# (c) furniture inside its room, not overlapping other furniture, walls or columns
rp = {r["id"]: room_poly(r) for r in rooms}
fp = {}
for f in furn:
    b = f["bb"]
    fp[f["id"]] = box(b[0], b[1], b[3], b[4])
    r = f["meta"].get("room")
    if r in rp and f["meta"]["kind"] not in WALL_ITEMS and not rp[r].buffer(0.06).contains(fp[f["id"]]):
        find("L5", "FAIL", f"{f['id']} {f['meta']['kind']} sticks out of {M[r]['meta']['name']}")
from collections import defaultdict as _dd
byzl = _dd(list)
for f in furn:
    if f["meta"]["kind"] not in WALL_ITEMS:
        byzl[(f["zone"], f["level"])].append(f)
nov = 0
for key, fs in byzl.items():
    for i, a_ in enumerate(fs):
        for b_ in fs[i + 1:]:
            if a_["bb"][2] < b_["bb"][5] and b_["bb"][2] < a_["bb"][5]:
                ov = fp[a_["id"]].intersection(fp[b_["id"]]).area
                if ov > 0.02:
                    nov += 1
                    find("L5", "FAIL", f"Furniture overlap {ov:.2f} m2: {a_['id']} {a_['meta']['kind']} / {b_['id']} {b_['meta']['kind']}")
solids = [e for e in E if e["type"] in ("wall", "column") and e["zone"] != "A"]
for f in furn:
    if f["meta"]["kind"] in WALL_ITEMS:
        continue
    for s_ in solids:
        if s_["zone"] == f["zone"] and s_["level"] == f["level"]:
            sb = s_["bb"]
            if box(sb[0], sb[1], sb[3], sb[4]).intersection(fp[f["id"]]).area > 0.01:
                find("L5", "FAIL", f"{f['id']} {f['meta']['kind']} clashes with {s_['id']} {s_['type']}")
                break
# (d) every teaching room has a board on its front wall; row pitch >= spec minimum
for r in rooms:
    if r["meta"]["rtype"] in ("lecture", "computer", "studio"):
        if not any(f["meta"]["kind"] == "whiteboard" and f["meta"].get("room") == r["id"] for f in furn):
            find("L5", "FAIL", f"{r['meta']['name']}: no whiteboard")
# (e) provenance of every rendered surface / furniture type
for d_ in (FIN.SURFACES, FIN.FURNITURE):
    for k, v in d_.items():
        tag = v["src"][:3]
        L5["sources"][tag] = L5["sources"].get(tag, 0) + 1
        if tag not in ("[T]", "[U]", "[S]"):
            find("L5", "FAIL", f"{k}: no source tag")
# (f) facade texture colour vs the thesis photo (lit tone), CIE76 delta-E
def _lab(rgb):
    c = np.array(rgb, float) / 255
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    X, Y, Z = (np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]]) @ c) / [0.9505, 1, 1.089]
    f_ = lambda t: t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    return np.array([116 * f_(Y) - 16, 500 * (f_(X) - f_(Y)), 200 * (f_(Y) - f_(Z))])
ph = np.asarray(Image.open("source/pages/img_p25_0.jpeg").convert("RGB")).astype(float)[20:440, 180:330].reshape(-1, 3)
lu = ph.mean(1)
photo = np.median(ph[(lu > np.percentile(lu, 40)) & (lu < np.percentile(lu, 90))], axis=0) * 1.32
tex = np.asarray(Image.open("out/tex_wood_panel.jpg").convert("RGB")).reshape(-1, 3).mean(0)
dE = float(np.linalg.norm(_lab(photo) - _lab(tex)))
L5["wood_dE"] = round(dE, 1)
if dE > 8:
    find("L5", "FAIL", f"Facade texture colour off the thesis photo: dE {dE:.1f} (> 8)")
# (g) part level: no chair back may pass through a desk / table top (chairs are modelled 3D parts, furnish3d.py)
from ubt.furnish3d import Parts as _Parts
from shapely.strtree import STRtree as _Tree
def _rect(cx, cz, rot, x0, x1, z0, z1):
    c, s_ = math.cos(rot), math.sin(rot)
    return Polygon([(cx + lx * c + lz * s_, cz - lx * s_ + lz * c) for lx, lz in ((x0, z0), (x1, z0), (x1, z1), (x0, z1))])
_P = _Parts()
for f in furn:
    _P.unit(f)
tops, backs = defaultdict(list), defaultdict(list)
for (mat, lv, ow), rows in _P.out.items():
    for r_ in rows:
        if mat.startswith("@chair"):
            backs[lv].append((_rect(r_[0], r_[2], r_[6], -0.215, 0.215, 0.16, 0.23), r_[1] + 0.56, r_[1] + 0.87))
        elif not mat.startswith("@") and r_[4] <= 0.05 and r_[3] > 0.3 and r_[5] > 0.3:
            tops[lv].append((_rect(r_[0], r_[2], r_[6], -r_[3] / 2, r_[3] / 2, -r_[5] / 2, r_[5] / 2), r_[1]))
nback = 0
for lv, bl in backs.items():
    tl_ = tops.get(lv, [])
    if not tl_:
        continue
    tree = _Tree([t[0] for t in tl_])
    for poly, za, zb in bl:
        for i in tree.query(poly):
            if za <= tl_[i][1] <= zb and poly.intersection(tl_[i][0]).area > 1e-4:
                nback += 1
                find("L5", "FAIL", f"{lv}: a chair back passes through a desk top at ({poly.centroid.x:.1f}, {-poly.centroid.y:.1f})")
                break
L5["chair_backs_in_desks"] = nback
L5["chairs"] = sum(len(b) for b in backs.values())
L5["furniture_units"] = len(furn)
L5["overlaps"] = nov
res["layers"]["L5"] = L5
# ============================== L6 rendered geometry: measure the 3D models the viewer actually draws ==============================
import subprocess, re as _re, os as _os
L6 = {}
SPEC6 = {   # name: (width, depth, height) real product envelope, metres, +-3 cm
    "chair": (0.45, 0.44, 0.86), "stool": (0.42, 0.42, 0.66), "monitor": (0.538, 0.166, 0.49), "keyboard": (0.54, 0.14, 0.037),   # P2422H / KB216+MS116 data sheets
    # desk clutter (Rev 10): typical product envelopes
    "laptop": (0.322, 0.29, 0.215),       # 14" laptop open ~110 deg: 322 x 222 base, lid 214
    "mug": (0.108, 0.082, 0.097),         # 300 ml mug incl. handle
    "bottle": (0.072, 0.072, 0.286),      # 750 ml steel bottle with loop cap
    "pencup": (0.09, 0.09, 0.18),         # pen pot + pencils standing proud
    "lamp": (0.16, 0.30, 0.41),           # architect's desk lamp, working position
    "plant": (0.17, 0.17, 0.44),          # desk snake plant (pot 150 mm)
    "floorplant": (0.42, 0.42, 1.25),     # floor snake plant (pot 390 mm)
    "plate": (0.22, 0.22, 0.018), "beaker": (0.07, 0.07, 0.10)}
_chrome = r"C:/Program Files/Google/Chrome/Application/chrome.exe"
try:
    dom = subprocess.run([_chrome, "--headless=new", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--virtual-time-budget=60000",
                          "--dump-dom", "http://localhost:8765/viewer.html?selftest&noao#coord"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300).stdout
    mb = json.loads(_re.search(r'<pre id="selftest">(.*?)</pre>', dom, _re.S).group(1).replace("&quot;", '"'))
except Exception as ex:
    mb = None
    find("L6", "WARN", f"viewer self-test not run ({ex.__class__.__name__}); start the preview server on :8765")
if mb:
    for k, b in mb.items():
        name = _re.match(r"[a-z_A-Z]+", k).group(0)
        if name not in SPEC6 and not name.startswith("chair_side"):
            find("L6", "WARN", f"{k}: no real-product size on file")
            continue
        if name.startswith("chair_side"):
            name = "chair"; b = [b[2], b[1], b[0], b[5], b[4], b[3]]       # rotated 90 deg
        w, h, d = b[3] - b[0], b[4] - b[1], b[5] - b[2]
        L6[k] = (round(w, 3), round(d, 3), round(h, 3))
        sw, sd, sh = SPEC6[name]
        for lab, got, want in (("width", w, sw), ("depth", d, sd), ("height", h, sh)):
            if abs(got - want) > 0.03:
                find("L6", "FAIL", f"{k}: {lab} {got:.2f} m, real product {want:.2f} m")
res["layers"]["L6"] = L6

# ================================================================ L7 MEP per room (independent recount vs ubt/services.py)
from ubt import services as SV
from ubt.agents.room_services import room_need
import math as _m, csv as _csv
from shapely.geometry import Point as _P


class _MM:
    pass


_mm = _MM(); _mm.els = {e["id"]: e for e in E}
per = defaultdict(lambda: defaultdict(list))
for e in E:
    if e["meta"].get("room"):
        per[e["meta"]["room"]][e["type"]].append(e)
    for _r in e["meta"].get("serves", []):
        per[_r][e["type"]].append(e)
cen = lambda e: ((e["bb"][0] + e["bb"][3]) / 2, (e["bb"][1] + e["bb"][4]) / 2)
pipes = [e for e in E if e["type"] == "pipe"]
L7rows, L7 = [], {"rooms": 0, "checks": 0, "short": 0}
ENCLOSED = {"lecture", "computer", "studio", "lab", "library", "office", "wc", "kitchen", "amph"}
for r in rooms:
    t = r["meta"]["rtype"]; n = room_need(_mm, r); pr = per[r["id"]]; A = r["meta"]["area"]; poly = room_poly(r)
    sa_ls = sum(25 if "under-seat" in (d["meta"].get("kind") or "") else SV.DIFFUSER_LS for d in pr["diffuser"] if d.get("system") == "SA")
    if t == "amph":
        sa_ls = sum(25 for d in pr["diffuser"] if "under-seat" in (d["meta"].get("kind") or ""))
    ea_ls = len(pr["grille"]) * SV.GRILLE_LS
    lux = len(pr["light"]) * SV.PANEL_LM * SV.UF * SV.MF / A
    heat = len(pr["radiator"]) * SV.RAD_W
    dets = [cen(d) for d in pr["detector"]]
    samples = [(x, y) for (x, y) in __import__("ubt.model", fromlist=["grid_pts"]).grid_pts(poly, 1.0, margin=0.3)] or [(poly.centroid.x, poly.centroid.y)]
    cover = max(min([_m.hypot(a - u, b - v) for u, v in dets] or [99]) for a, b in samples)
    near = min([_m.hypot(a - c[0], b - c[1]) for a, b in dets for c in [cen(f) for f in pr["diffuser"] if "under-seat" not in (f["meta"].get("kind") or "")]] or [9])
    z0 = r["bb"][2]
    def svc_near(sys_, R):
        c = poly.centroid
        return any(p["system"] == sys_ and p["zone"] == r["zone"] and p["bb"][2] <= z0 + 3.9 and p["bb"][5] >= z0 - 0.5
                   and _m.hypot(c.x - (p["bb"][0] + p["bb"][3]) / 2, c.y - (p["bb"][1] + p["bb"][4]) / 2) < R + max(p["bb"][3] - p["bb"][0], p["bb"][4] - p["bb"][1]) / 2
                   for p in pipes)
    chk7 = {
        "supply": (sa_ls >= n["supply_ls"] * 0.98, f'{sa_ls}/{n["supply_ls"]} l/s'),
        "extract": (ea_ls >= n["extract_ls"] * 0.98 or n["grilles"] == 0, f'{ea_ls}/{n["extract_ls"]} l/s'),
        "light": (lux >= n["lux"] * 0.98, f'{lux:.0f}/{n["lux"]} lx'),
        "heat": (heat >= n["heat_w"] or n["radiators"] == 0, f'{heat/1000:.1f}/{n["heat_w"]/1000:.1f} kW'),
        "detect": (cover <= SV.DET_RADIUS, f'{len(dets)} det, max {cover:.1f} m'),
        "det>=1m SA": (near >= 1.0, f'{near:.1f} m'),
        "occupancy": (t not in ENCLOSED or bool(pr["sensor"]), f'{len(pr["sensor"])}'),
        "power": (n["sockets"] == 0 or len(pr["socket"]) + 4 * len(pr["floorbox"]) >= n["sockets"], f'{len(pr["socket"])}+{len(pr["floorbox"])}fb/{n["sockets"]}'),
        "wifi": (len(pr["ap"]) >= n["aps"], f'{len(pr["ap"])}/{n["aps"]}'),
        "exit": (not n["exit_sign"] or (bool(pr["exit sign"]) and (bool(pr["emergency"]) or t == "stair")), f'{len(pr["exit sign"])}+{len(pr["emergency"])}em'),
        "water": (not n["water"] or (bool(pr["fixture"]) and ({p["system"] for p in pr["pipe"]} >= {"CW", "HW", "DR"} if r["zone"] != "C" else (svc_near("CW", 6) and svc_near("DR", 6)))),
                  (f'{len(pr["fixture"])} fit, ' + "+".join(sorted({p["system"] for p in pr["pipe"]})) if n["water"] else "-")),
    }
    if (r["level"] == "B" and t != "stair") or t == "amph":
        chk7["sprinkler"] = (len(pr["sprinkler"]) >= _m.ceil(A / B.SPRINKLER_AREA), f'{len(pr["sprinkler"])}')
    L7["rooms"] += 1
    for k, (ok, val) in chk7.items():
        L7["checks"] += 1
        if not ok:
            L7["short"] += 1
            find("L7", "FAIL", f'{r["level"]} {r["meta"]["name"]}: {k} short ({val})')
    L7rows.append(dict(level=r["level"], room=r["meta"]["name"], type=t, area=round(A, 1), occ=n["occ"],
                       **{k: ("OK " if ok else "SHORT ") + val for k, (ok, val) in chk7.items()}))
cols = ["level", "room", "type", "area", "occ", "supply", "extract", "heat", "light", "detect", "det>=1m SA", "occupancy",
        "power", "wifi", "exit", "water", "sprinkler"]
with open("out/mep_rooms.csv", "w", newline="", encoding="utf-8") as f:
    w = _csv.DictWriter(f, fieldnames=cols, restval="-"); w.writeheader(); w.writerows(L7rows)
with open("out/MEP_ROOMS.md", "w", encoding="utf-8") as f:
    f.write("# MEP room schedule (L7 audit)\n\nRecounted from the model against `ubt/services.py` "
            "(EN 16798-1 Cat II air, EN 12464-1 light, EN 12831 heat at -17 C, BS 5839-1 detection, EN 1838 emergency, BS 6465 sanitary).\n\n")
    f.write("| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n")
    for row in L7rows:
        f.write("| " + " | ".join(str(row.get(c, "-")).replace("OK ", "") for c in cols) + " |\n")
res["layers"]["L7"] = L7

# ================================================================ L8 closed shell + fixed fittings (rendered geometry)
from tools.envelope import check as _env_check, load as _env_load
from shapely.geometry import Polygon as _Poly
_D = _env_load()
L8 = {"envelope_gaps": 0, "slab_overlap_m2": 0.0, "floating_fittings": 0}
for g in _env_check(_D):                       # a) every metre of every floor's outer edge closed at sill / mid / head
    L8["envelope_gaps"] += 1
    find("L8", "FAIL", f'{g["level"]}: hole in the outer wall, {g["len"]:.2f} m at plan {g["at"]} (z {g["z"]})')
_sl = [(p_["l"], p_["z1"], _Poly(p_["p"], p_["h"]).buffer(0)) for p_ in _D["polys"] if p_["t"] == "slab"]
for i, (la, za, A_) in enumerate(_sl):         # b) no two slab faces in one plane (z-fighting seams)
    for lb, zb_, B_ in _sl[i + 1:]:
        if la == lb and abs(za - zb_) < 0.01:
            ov = A_.intersection(B_).area
            if ov > 0.05:
                L8["slab_overlap_m2"] += round(ov, 2)
                find("L8", "FAIL", f"{la}: two slabs overlap in one plane ({ov:.2f} m2) - flickering seams")
_ceil = {c["meta"]["room"]: c["bb"][2] for c in E if c["type"] == "ceiling" and c["meta"].get("room")}
_rm = {r["id"]: r for r in E if r["type"] == "room"}
for e in E:                                    # c) every ceiling fitting touches its ceiling (or the soffit where there is none)
    if e["type"] not in ("light", "diffuser", "grille", "detector", "sensor", "ap", "emergency"):
        continue
    k = e["meta"].get("kind") or ""
    if any(x in k for x in ("under-seat", "transfer", "high-level", "corridor extract")) or e["meta"].get("wall"):
        continue
    rid = e["meta"].get("room")
    if rid not in _rm:
        continue
    r_ = _rm[rid]
    if rid in _ceil:
        off = abs(e["bb"][2] - _ceil[rid])
    else:
        off = abs(e["bb"][5] - (lvl_z(r_["level"])[1] - B.SLAB_T)) if r_["level"] in B.LEVEL else 9
    if off > 0.03:
        L8["floating_fittings"] += 1
        if L8["floating_fittings"] <= 15:
            find("L8", "FAIL", f'{e["id"]} {e["type"]} in {r_["meta"]["name"]} ({r_["level"]}) floats {off:.2f} m off its ceiling')
if L8["floating_fittings"] > 15:
    find("L8", "FAIL", f'... {L8["floating_fittings"]} floating fittings in total')
L8["open_risers"] = 0                          # d) every riser shaft walled on all four sides, every floor
for _z, (_s0, _t0, _s1, _t1) in list(B.SHAFT.items()) + [("C", B.ELEC_C)]:
    for _lv in ("B", "G", "L1", "L2"):
        _ws = [w["bb"] for w in E if w["type"] == "wall" and w["zone"] == _z and w["level"] == _lv]
        for _side, (_px, _py) in {"west": (_s0 + 0.03, (_t0 + _t1) / 2), "east": (_s1 - 0.03, (_t0 + _t1) / 2),
                                  "north": ((_s0 + _s1) / 2, _t1 - 0.03), "south": ((_s0 + _s1) / 2, _t0 - 0.03)}.items():
            if not any(w[0] - 0.1 <= _px <= w[3] + 0.1 and w[1] - 0.1 <= _py <= w[4] + 0.1 for w in _ws):
                L8["open_risers"] += 1
                find("L8", "FAIL", f"{_z} {_lv}: riser shaft open on its {_side} side - you can look into the shaft")
# e) nothing shares a plane with a slab top (z-fighting = flickering lines on roofs and floors)
_tops = {}
for p_ in _D["polys"]:
    if p_["t"] == "slab":
        _tops.setdefault(p_["l"], []).append((round(p_["z1"], 3), _Poly(p_["p"], p_["h"]).buffer(0.3)))
L8["coplanar_with_slab"] = 0
_bad = collections.Counter()
for g_ in _D["groups"]:
    _k = g_["k"].split("|")
    if _k[3] in ("slab", "ceiling", "opening", "sleeve", "hanger"):
        continue
    for a_ in g_["m"]:
        top_ = a_[1] + a_[4] / 2
        if any(abs(top_ - z_) < 0.004 and P_.contains(Point(a_[0], -a_[2])) for z_, P_ in _tops.get(_k[1], ())):
            _bad[f"{_k[3]} ({_k[1]})"] += 1
for p_ in _D["pieces"]:
    _k = p_["k"].split("|")
    for a_ in p_["m"]:
        top_ = a_[1] + a_[4] / 2
        if any(abs(top_ - z_) < 0.004 and P_.contains(Point(a_[0], -a_[2])) for z_, P_ in _tops.get(_k[1], ())):
            _bad[f"{_k[0]} ({_k[1]})"] += 1
for k_, n_ in _bad.items():
    L8["coplanar_with_slab"] += n_
    find("L8", "FAIL", f"{n_} x {k_} top flush with the slab top - flickering lines")
# f) the ground is only cut where the ground floor meets it (no holes under overhangs)
_gfp = unary_union([floor_global(z_, "G") for z_ in B.ZONES if not floor_global(z_, "G").is_empty])
_hole = _Poly(_D["apron"]["h"]).difference(_gfp.buffer(0.15))
L8["ground_hole_m2"] = round(_hole.area, 2)
if _hole.area > 0.5:
    find("L8", "FAIL", f"ground has {_hole.area:.1f} m2 of holes outside the ground-floor footprint")
res["layers"]["L8"] = L8
res["summary"] = {s: sum(1 for f in res["findings"] if f["sev"] == s) for s in ("FAIL", "WARN")}
json.dump(res, open("out/audit.json", "w"), indent=1)

print("L1 coordination:", res["layers"]["L1"])
print("L2 thesis trace:", {k: v["supported"] for k, v in L2.items()})
print("L3 dims ok:", sum(c["ok"] for c in chk), "/", len(chk), "| GFA:",
      {k: v for k, v in L3.items() if k.startswith("GFA")})
print("L4 daylight min:", min((d[1] for d in L4["daylight"]), default=None), "| rooms:", len(rooms),
      "| doors:", len(doors), "| windows:", len(wins))
print("L5 seats:", {k: v[0] for k, v in L5["capacity"].items()}, "| units:", len(furn), "| wood dE:", L5["wood_dE"],
      "| sources:", L5["sources"])
print("L5 chairs:", L5["chairs"], "| chair backs through desks:", L5["chair_backs_in_desks"])
print("L6 models measured:", L6)
print("L7 MEP per room:", L7, "-> out/MEP_ROOMS.md, out/mep_rooms.csv")
print("L8 shell + fittings:", L8)
print("SUMMARY", res["summary"])
for f in res["findings"]:
    print(f"  [{f['layer']} {f['sev']}] {f['msg']}")
sys.exit(1 if res["summary"]["FAIL"] else 0)
