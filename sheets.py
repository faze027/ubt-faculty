"""Every drawing comes from the model: coordinated plans (C-301..304), round-0 cross-check (C-901),
section A-A (C-501) and the stats card. Nothing here is drawn by hand."""
import json, math, sys
from collections import Counter, defaultdict
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection, LineCollection
from matplotlib.patches import Polygon as MPoly, Circle, Rectangle, FancyBboxPatch
from matplotlib.backends.backend_pdf import PdfPages

from ubt import brief as B
from ubt.model import floor_global, floor_local

OUT = "out"
INK = "#1d232b"
PAPER = "#fbfaf7"
LV_NAME = {"B": "BASEMENT  -3.20", "G": "GROUND FLOOR  +0.60", "L1": "FIRST FLOOR  +3.80", "L2": "SECOND FLOOR  +7.60"}
SHEET_NO = {"B": "C-300", "G": "C-301", "L1": "C-302", "L2": "C-303"}
ROOM_FILL = {"lecture": "#edf2fa", "lab": "#edf6f0", "studio": "#f4f0f9", "computer": "#eaf4f7", "office": "#faf5e8",
             "buffet": "#fbf1e4", "kitchen": "#f6ebde", "library": "#f5f1e1", "lobby": "#f6f6f3", "corridor": "#fbfbfa",
             "wc": "#e8f2f5", "stair": "#eeeeee", "plant": "#ececec", "store": "#efefef", "amph": "#f7efe3"}


def load(path):
    d = json.load(open(path))
    return d["elements"]


def gpoly(e, bb=None):
    bb = bb or e["bb"]
    z = e["zone"]
    return [B.to_global(z, u, v) for u, v in ((bb[0], bb[1]), (bb[3], bb[1]), (bb[3], bb[4]), (bb[0], bb[4]))]


def gpts(e, pts):
    return [B.to_global(e["zone"], u, v) for u, v in pts]


def centre(e):
    bb = e["bb"]
    return B.to_global(e["zone"], (bb[0] + bb[3]) / 2, (bb[1] + bb[4]) / 2)


def on_level(e, lv):
    if e["level"] == lv:
        return True
    if e["level"] == "RISER":
        z0, z1 = B.LEVEL[lv]["ffl"], B.LEVEL[lv]["ffl"] + B.LEVEL[lv]["h"]
        return e["bb"][2] < z1 and e["bb"][5] > z0
    return False


def zones_on(lv):
    return ("W", "E", "C", "A") if lv == "G" else ("W", "E", "C")


# ------------------------------------------------------------------ plan drawing (Notion C-301 style)
POCHE = "#2a2e35"
GLASS = "#5aa9d6"
FURN_FC, FURN_EC = "#fff6cf", "#c9a227"


def L2G(z, u, v):
    return B.to_global(z, u, v)


def quad(z, seg, t, a=0.0, b=None):
    """Polygon of a wall segment between distances a..b along its centre line, thickness t."""
    u0, v0, u1, v1 = seg
    L = math.hypot(u1 - u0, v1 - v0) or 1e-9
    du, dv = (u1 - u0) / L, (v1 - v0) / L
    nu, nv = -dv * t / 2, du * t / 2
    b = L if b is None else b
    p0 = (u0 + du * a, v0 + dv * a)
    p1 = (u0 + du * b, v0 + dv * b)
    return [L2G(z, p0[0] + nu, p0[1] + nv), L2G(z, p1[0] + nu, p1[1] + nv),
            L2G(z, p1[0] - nu, p1[1] - nv), L2G(z, p0[0] - nu, p0[1] - nv)]


def along(seg, p):
    u0, v0, u1, v1 = seg
    L = math.hypot(u1 - u0, v1 - v0) or 1e-9
    return ((p[0] - u0) * (u1 - u0) + (p[1] - v0) * (v1 - v0)) / L


def wall_seg(w):
    if w["meta"].get("seg"):
        return w["meta"]["seg"], w["meta"].get("t", 0.25)
    b = w["bb"]
    if b[3] - b[0] >= b[4] - b[1]:
        c = (b[1] + b[4]) / 2
        return [b[0], c, b[3], c], b[4] - b[1]
    c = (b[0] + b[3]) / 2
    return [c, b[1], c, b[4]], b[3] - b[0]


def door_symbol(d):
    """Leaf + quarter-circle swing in global coords."""
    z = d["zone"]
    sw, bb, w = d["meta"]["swing"], d["bb"], d["meta"]["width"]
    ax_ = d["meta"].get("axis_w")
    if ax_ is None:
        ax_ = "u" if (bb[3] - bb[0]) > (bb[4] - bb[1]) else "v"
    cu, cv = (bb[0] + bb[3]) / 2, (bb[1] + bb[4]) / 2
    pts = []
    if ax_ == "u":
        side = 1 if (sw[1] + sw[4]) / 2 > cv else -1
        hu, hv = sw[0], (sw[1] if side > 0 else sw[4])
        for k in range(13):
            th = math.radians(90 * k / 12)
            pts.append(L2G(z, hu + w * math.cos(th), hv + side * w * math.sin(th)))
        leaf = [L2G(z, hu, hv), L2G(z, hu, hv + side * w)]
    else:
        side = 1 if (sw[0] + sw[3]) / 2 > cu else -1
        hu, hv = (sw[0] if side > 0 else sw[3]), sw[1]
        for k in range(13):
            th = math.radians(90 * k / 12)
            pts.append(L2G(z, hu + side * w * math.sin(th), hv + w * math.cos(th)))
        leaf = [L2G(z, hu, hv), L2G(z, hu + side * w, hv)]
    return pts, leaf


def draw_plan(ax, E, lv, mono=False, lw=1.0, services=True):
    from shapely.geometry import Polygon as SPoly
    ax.set_aspect("equal")
    ax.axis("off")
    els = [e for e in E if on_level(e, lv) or (lv == "G" and e["zone"] == "A" and e["level"] == "G")]
    by = defaultdict(list)
    for e in els:
        by[e["type"]].append(e)
    # ---- site: entrance plateau, light well, external stair ----
    for s in [e for e in E if e["type"] == "site" and (e["level"] == lv or (lv == "G" and e["level"] == "G"))]:
        ax.add_patch(MPoly(gpoly(s), closed=True, fc="#eceae4", ec="#b9b5aa", lw=0.3 * lw, zorder=0.6))
    # ---- floor plates (paper white) ----
    for z in zones_on(lv):
        p = floor_global(z, lv)
        if not p.is_empty:
            ax.add_patch(MPoly(list(p.exterior.coords), closed=True, fc="#ffffff", ec="none", zorder=1))
    if lv in ("G", "L1"):                                   # L2 cantilever above, dashed
        p = floor_global("C", "L2")
        ax.add_patch(MPoly(list(p.exterior.coords), closed=True, fc="none", ec="#8b9099", lw=0.5 * lw,
                           ls=(0, (6, 4)), zorder=1.2))
    # ---- rooms: pale tints ----
    for r in by["room"]:
        fc = "#ffffff" if mono else ROOM_FILL.get(r["meta"]["rtype"], "#fff")
        ax.add_patch(MPoly(gpts(r, r["meta"]["pts"]), closed=True, fc=fc, ec="none", zorder=1.5))
    # ---- gallery void ----
    if lv in ("L1", "L2"):
        gu0, gu1, gv0, gv1 = B.void(lv)
        pts = [B.to_global("C", u, v) for u, v in ((gu0, gv0), (gu1, gv0), (gu1, gv1), (gu0, gv1))]
        ax.add_patch(MPoly(pts, closed=True, fc="#ffffff", ec="#6b7280", lw=0.4 * lw, zorder=2))
        ax.plot([pts[0][0], pts[2][0]], [pts[0][1], pts[2][1]], color="#9aa0a8", lw=0.3 * lw, zorder=2)
        ax.plot([pts[1][0], pts[3][0]], [pts[1][1], pts[3][1]], color="#9aa0a8", lw=0.3 * lw, zorder=2)
        c = ((pts[0][0] + pts[2][0]) / 2, (pts[0][1] + pts[2][1]) / 2)
        ax.text(*c, "VOID", ha="center", va="center", fontsize=4 * lw, color="#6b7280", weight="bold", zorder=2.1,
                bbox=dict(fc="white", ec="none", pad=0.6))
    col = lambda a: "#9aa0a8" if mono else B.AGENTS[a]["color"]
    # ---- furniture: pale yellow, thin ----
    fur = [f for f in by["furniture"]]
    ax.add_collection(PolyCollection([gpoly(f) for f in fur], fc="#f3f4f6" if mono else FURN_FC,
                                     ec="#c4c7cc" if mono else FURN_EC, lw=0.18 * lw, zorder=3))
    # ---- structure: beams dashed, columns solid ----
    ax.add_collection(PolyCollection([gpoly(b) for b in by["beam"]], fc="none", ec="#8b93a1", lw=0.25 * lw,
                                     linestyle=(0, (4, 3)), zorder=4))
    if services:
        # ducts: double-line outline + light fill; pipes: centre lines; trays: dashed outline
        for e in by["duct"]:
            if e["axis"] not in ("x", "y"):
                continue
            c_ = "#9aa0a8" if mono else B.SYSTEM_COLOR.get(e["system"], "#555")
            ax.add_patch(MPoly(gpoly(e), closed=True, fc=c_, alpha=0.10, ec="none", zorder=5))
            ax.add_patch(MPoly(gpoly(e), closed=True, fc="none", ec=c_, lw=0.45 * lw, zorder=5.1))
        for e in by["tray"]:
            if e["axis"] not in ("x", "y"):
                continue
            c_ = "#9aa0a8" if mono else B.SYSTEM_COLOR.get(e["system"], "#555")
            ax.add_patch(MPoly(gpoly(e), closed=True, fc="none", ec=c_, lw=0.4 * lw, ls=(0, (3, 1.5)), zorder=6))
        segs, cols = [], []
        for e in by["pipe"]:
            if e["axis"] not in ("x", "y"):
                continue
            b = e["bb"]
            if e["axis"] == "x":
                c = (b[1] + b[4]) / 2
                segs.append([B.to_global(e["zone"], b[0], c), B.to_global(e["zone"], b[3], c)])
            else:
                c = (b[0] + b[3]) / 2
                segs.append([B.to_global(e["zone"], c, b[1]), B.to_global(e["zone"], c, b[4])])
            cols.append("#9aa0a8" if mono else B.SYSTEM_COLOR.get(e["system"], "#555"))
        ax.add_collection(LineCollection(segs, colors=cols, lw=0.7 * lw, zorder=7))
        ris = [e for e in els if e["axis"] == "z" and e["type"] in ("duct", "pipe", "tray")]
        ax.add_collection(PolyCollection([gpoly(e) for e in ris], fc=["#ffffff"] * len(ris),
                                         ec=["#9aa0a8" if mono else B.SYSTEM_COLOR.get(e["system"], "#555") for e in ris],
                                         lw=0.7 * lw, zorder=8))
    ax.add_collection(PolyCollection([gpoly(c) for c in by["column"]], fc=POCHE, ec=POCHE, lw=0.2 * lw, zorder=9))
    # ---- walls: interior poche ----
    inner = [w for w in by["wall"] if w["meta"].get("kind") != "exterior"]
    fills = []
    for w in inner:
        k = w["meta"].get("kind")
        fills.append("#7fb069" if k == "green wall" else ("#3b4048" if w["meta"].get("fire") else "#5d636c"))
    ax.add_collection(PolyCollection([gpoly(w) for w in inner], fc=fills if not mono else "#b8bcc2", ec="none", zorder=10))
    # ---- exterior walls with window openings ----
    wins = defaultdict(list)
    for w in by["window"]:
        wins[w["meta"]["wall"]].append(w)
    for w in [w for w in by["wall"] if w["meta"].get("kind") == "exterior"]:
        seg, t = wall_seg(w)
        z = w["zone"]
        L = math.hypot(seg[2] - seg[0], seg[3] - seg[1])
        mat = w["meta"].get("material")
        if mat == "glass":                                   # curtain wall: thin double line + mullions
            ax.add_patch(MPoly(quad(z, seg, 0.12), closed=True, fc="#e3f1f9", ec=GLASS, lw=0.4 * lw, zorder=10))
            n = max(1, int(L / 1.5))
            for k in range(n + 1):
                ax.add_patch(MPoly(quad(z, seg, 0.22, k * L / n - 0.04, k * L / n + 0.04), closed=True,
                                   fc=POCHE, ec="none", zorder=10.2))
            continue
        cuts = sorted((max(0, along(seg, ww["meta"]["seg"][:2])), min(L, along(seg, ww["meta"]["seg"][2:])))
                      for ww in wins[w["id"]])
        cuts = [(min(a_, b_), max(a_, b_)) for a_, b_ in cuts]
        pos = 0.0
        fc_ = "#8a8f96" if mat == "concrete" else POCHE
        for a_, b_ in sorted(cuts) + [(L, L)]:
            if a_ > pos + 0.01:
                ax.add_patch(MPoly(quad(z, seg, t, pos, a_), closed=True, fc=fc_ if not mono else "#9aa0a8",
                                   ec="none", zorder=10))
            if b_ > a_:
                ax.add_patch(MPoly(quad(z, seg, t, a_, b_), closed=True, fc="#ffffff", ec="#4b5058", lw=0.25 * lw,
                                   zorder=10))
                ax.add_patch(MPoly(quad(z, seg, 0.04, a_, b_), closed=True, fc=GLASS, ec="none", zorder=10.1))
            pos = max(pos, b_)
    for g in by["glazing"]:
        seg = g["meta"].get("seg") or wall_seg(g)[0]
        k = g["meta"].get("kind")
        th = 0.05 if k == "balustrade" else 0.12
        ax.add_patch(MPoly(quad(g["zone"], seg, th), closed=True, fc="#e3f1f9", ec=GLASS, lw=0.35 * lw, zorder=10))
    # ---- doors: opening + leaf + swing ----
    ax.add_collection(PolyCollection([gpoly(d) for d in by["door"]], fc="#ffffff", ec="none", zorder=10.5))
    for d in by["door"]:
        arc, leaf = door_symbol(d)
        ax.plot([p[0] for p in arc], [p[1] for p in arc], color="#4b5058", lw=0.25 * lw, zorder=10.6)
        ax.plot([p[0] for p in leaf], [p[1] for p in leaf], color=POCHE, lw=0.6 * lw, zorder=10.6)
    # ---- stairs: treads + arrow ----
    for s in by["stair"]:
        bb = s["bb"]
        segs = []
        mid = (bb[1] + bb[4]) / 2
        n = int((bb[3] - bb[0] - 1.2) / 0.3)
        for half in ((bb[1], mid - 0.05), (mid + 0.05, bb[4])):
            for i in range(n + 1):
                u = bb[0] + 0.3 * i
                segs.append([B.to_global("C", u, half[0]), B.to_global("C", u, half[1])])
        ax.add_collection(LineCollection(segs, colors="#4b5058", lw=0.25 * lw, zorder=3))
        a0, a1 = B.to_global("C", bb[0] + 0.2, mid), B.to_global("C", bb[3] - 0.2, mid)
        ax.plot([a0[0], a1[0]], [a0[1], a1[1]], color="#4b5058", lw=0.4 * lw, zorder=3)
    for l in by["lift"]:
        q = gpoly(l)
        ax.add_patch(MPoly(q, closed=True, fc="#ffffff", ec=POCHE, lw=0.6 * lw, zorder=10))
        ax.plot([q[0][0], q[2][0]], [q[0][1], q[2][1]], color=POCHE, lw=0.35 * lw, zorder=10)
        ax.plot([q[1][0], q[3][0]], [q[1][1], q[3][1]], color=POCHE, lw=0.35 * lw, zorder=10)
    # ---- STRUCT2: sleeves / openings ----
    so = by["sleeve"] + by["opening"]
    ax.add_collection(PolyCollection([gpoly(e) for e in so], fc="none", ec=col("STRUCT2"), lw=0.4 * lw, zorder=11))
    # ---- devices ----
    if not mono and services:
        def pts(t):
            return [centre(e) for e in by[t]]

        def sc(t, **kw):
            p = pts(t)
            if p:
                ax.scatter([a for a, _ in p], [b for _, b in p], zorder=13, **kw)
        sc("light", marker="o", s=4.0 * lw, facecolors="#fffbe6", edgecolors="#8a7400", linewidths=0.35)
        for d_ in by["diffuser"]:
            q = gpoly(d_)
            ax.add_patch(MPoly(q, closed=True, fc="white", ec=B.SYSTEM_COLOR["SA"], lw=0.4 * lw, zorder=12.5))
            ax.plot([q[0][0], q[2][0]], [q[0][1], q[2][1]], color=B.SYSTEM_COLOR["SA"], lw=0.3 * lw, zorder=12.6)
            ax.plot([q[1][0], q[3][0]], [q[1][1], q[3][1]], color=B.SYSTEM_COLOR["SA"], lw=0.3 * lw, zorder=12.6)
        for g_ in by["grille"]:
            q = gpoly(g_)
            ax.add_patch(MPoly(q, closed=True, fc="white", ec=B.SYSTEM_COLOR["EA"], lw=0.4 * lw, zorder=12.5,
                               hatch="////" if lw >= 1 else None))
        sc("sprinkler", marker="o", s=2.2 * lw, c=B.SYSTEM_COLOR["SPR"], linewidths=0)
        sc("detector", marker="o", s=5 * lw, facecolors="#ffffff", edgecolors="#d0122f", linewidths=0.5)
        sc("sensor", marker="^", s=5 * lw, c=B.AGENTS["MEP2"]["color"], linewidths=0)
        sc("floorbox", marker="D", s=2.2 * lw, c=B.SYSTEM_COLOR["DATA"], linewidths=0)
        sc("db", marker="s", s=9 * lw, c="#111", linewidths=0)
        for r in by["radiator"]:
            ax.add_patch(MPoly(gpoly(r), closed=True, fc=B.SYSTEM_COLOR["LTHW"], ec="none", zorder=8))
        for q in by["equipment"]:
            ax.add_patch(MPoly(gpoly(q), closed=True, fc="#e4e7ec", ec=INK, lw=0.4 * lw, zorder=8))
    # ---- room labels: uppercase, bold, area below ----
    if not mono:
        for r in by["room"]:
            if r["meta"]["area"] < 9 or (r["meta"]["rtype"] == "corridor" and r["meta"]["area"] < 60):
                continue
            poly = SPoly(gpts(r, r["meta"]["pts"]))
            c = poly.buffer(-1.0).representative_point() if not poly.buffer(-1.0).is_empty else poly.representative_point()
            ax.text(c.x, c.y + 0.35, r["meta"]["name"].upper(), ha="center", va="bottom", fontsize=3.5 * lw,
                    color=INK, weight="bold", zorder=14)
            ax.text(c.x, c.y - 0.05, f'{r["meta"]["area"]:.0f} m²', ha="center", va="top", fontsize=3.1 * lw,
                    color="#4b5563", zorder=14)
    return by


from shapely.geometry import Point as SPoint
from shapely.ops import unary_union as _uu
BUILT = {lv: _uu([floor_global(z, "G" if z == "A" else lv) for z in B.ZONES
                  if not floor_global(z, "G" if z == "A" else lv).is_empty]) for lv in ("B", "G", "L1", "L2")}


def grid_and_marks(ax, lv, lw=1.0):
    """Grid lines with bubbles at both ends + bay dimension strings (mm) on the wings."""
    for z in ("W", "E", "C"):
        g = B.GRID[z]
        fl = floor_local(z, lv)
        if fl.is_empty:
            continue
        Wd = B.ZONES[z]["Wd"]
        for i, u in enumerate(g["u"]):
            a, b = B.to_global(z, u, -2.6), B.to_global(z, u, Wd + 2.6)
            ax.plot([a[0], b[0]], [a[1], b[1]], color="#b4b9c0", lw=0.25 * lw, ls=(0, (8, 3, 1, 3)), zorder=0.5)
            for p in (a, b):
                if BUILT[lv].distance(SPoint(p)) < 1.0:      # bubble would sit on the building: skip
                    continue
                ax.add_patch(Circle(p, 0.75, fc="white", ec=INK, lw=0.4 * lw, zorder=15))
                ax.text(*p, f"{z}{i+1}", ha="center", va="center", fontsize=3.2 * lw, zorder=16)
        if z in ("W", "E"):
            for i, v in enumerate(g["v"]):
                a = B.to_global(z, -2.6, v)
                ax.plot([a[0], B.to_global(z, 1.0, v)[0]], [a[1], B.to_global(z, 1.0, v)[1]], color="#b4b9c0",
                        lw=0.25 * lw, ls=(0, (8, 3, 1, 3)), zorder=0.5)
                ax.add_patch(Circle(a, 0.75, fc="white", ec=INK, lw=0.4 * lw, zorder=15))
                ax.text(*a, "ABCD"[i], ha="center", va="center", fontsize=3.2 * lw, zorder=16)
            # bay dimension string along the outer face
            us = [0.0] + [u for u in g["u"][1:] if u < B.ZONES[z]["L"] - 1] + [u_ext(z, lv)]
            dim_string(ax, z, us, -1.4, lw)
            dim_string(ax, z, [0.0, B.BAND_S[1] + 0.125, B.CORR[1] + 0.125, Wd], None, lw, u_line=-1.4)


def u_ext(z, lv):
    from ubt.model import u_extent
    e = u_extent(z, lv, 0.1)
    return e[1] if e else B.ZONES[z]["L"]


def dim_string(ax, z, stops, v_line, lw, u_line=None):
    """Chain dimension in mm with tick marks."""
    for a_, b_ in zip(stops, stops[1:]):
        if u_line is None:
            p0, p1 = B.to_global(z, a_, v_line), B.to_global(z, b_, v_line)
        else:
            p0, p1 = B.to_global(z, u_line, a_), B.to_global(z, u_line, b_)
        ax.plot([p0[0], p1[0]], [p0[1], p1[1]], color="#4b5563", lw=0.3 * lw, zorder=15)
        for p in (p0, p1):
            ax.plot([p[0] - 0.25, p[0] + 0.25], [p[1] - 0.25, p[1] + 0.25], color="#4b5563", lw=0.45 * lw, zorder=15)
        mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
        ang = math.degrees(math.atan2(p1[1] - p0[1], p1[0] - p0[0]))
        if ang > 90:
            ang -= 180
        if ang < -90:
            ang += 180
        ax.text(mx, my, f"{(b_ - a_) * 1000:.0f}", fontsize=2.9 * lw, ha="center", va="bottom", rotation=ang,
                rotation_mode="anchor", color="#374151", zorder=15)


def north_and_scale(ax, x, y, lw=1.0):
    ax.annotate("", xy=(x, y + 6), xytext=(x, y), arrowprops=dict(arrowstyle="-|>", color=INK, lw=0.8 * lw))
    ax.text(x, y + 7, "N", ha="center", fontsize=6 * lw, weight="bold")
    for i in range(5):
        ax.add_patch(Rectangle((x + 4 + i * 2, y), 2, 0.5, fc=INK if i % 2 == 0 else "white", ec=INK, lw=0.4))
    ax.text(x + 4, y - 1.3, "0", fontsize=4 * lw)
    ax.text(x + 14, y - 1.3, "10 m", fontsize=4 * lw, ha="center")


# ------------------------------------------------------------------ sheet frame
def frame(fig, number, title, subtitle, counts, notes, extra=None, rev="REV 06 - 0 open", rev_col="#0f8b7d"):
    W, H = fig.get_size_inches()
    fig.patch.set_facecolor(PAPER)
    bx = fig.add_axes([0, 0, 1, 1], zorder=-1)
    bx.axis("off")
    bx.add_patch(Rectangle((0.012, 0.015), 0.976, 0.97, fill=False, ec=INK, lw=1.2, transform=bx.transAxes))
    side = fig.add_axes([0.80, 0.03, 0.18, 0.94])
    side.axis("off")
    side.set_xlim(0, 1)
    side.set_ylim(0, 1)
    side.add_patch(Rectangle((0, 0), 1, 1, fill=False, ec=INK, lw=0.8))
    y = 0.975
    side.text(0.05, y, "SIX-AGENT COORDINATED MODEL", fontsize=6, color="#6b7280", weight="bold", va="top")
    side.text(0.05, y - 0.02, B.PROJECT["name"], fontsize=8, weight="bold", va="top", wrap=True)
    side.text(0.05, y - 0.045, B.PROJECT["site"], fontsize=4.8, va="top", color="#374151")
    y -= 0.065
    side.plot([0, 1], [y, y], color=INK, lw=0.5)
    y -= 0.015
    side.text(0.05, y, "AGENT KEY  (elements in model)", fontsize=5.5, weight="bold", va="top")
    y -= 0.025
    for a, info in B.AGENTS.items():
        side.add_patch(Rectangle((0.05, y - 0.012), 0.06, 0.014, fc=info["color"], ec="none"))
        side.text(0.14, y, a, fontsize=5.5, weight="bold", va="top")
        side.text(0.95, y, f"{counts.get(a, 0):,}", fontsize=5.5, va="top", ha="right", family="monospace")
        side.text(0.14, y - 0.011, info["scope"], fontsize=4.2, va="top", color="#4b5563")
        y -= 0.027
    side.text(0.14, y, "TOTAL", fontsize=5.5, weight="bold", va="top")
    side.text(0.95, y, f"{sum(counts.values()):,}", fontsize=5.5, va="top", ha="right", family="monospace", weight="bold")
    y -= 0.03
    side.plot([0, 1], [y, y], color=INK, lw=0.5)
    y -= 0.015
    side.text(0.05, y, "NOTES", fontsize=5.5, weight="bold", va="top")
    y -= 0.022
    import textwrap
    for i, n in enumerate(notes):
        lines = textwrap.wrap(n, 62)
        side.text(0.05, y, f"{i+1}.", fontsize=4.6, va="top")
        side.text(0.11, y, "\n".join(lines), fontsize=4.6, va="top", linespacing=1.25)
        y -= 0.0095 * len(lines) + 0.005
    if extra:
        y = extra(side, y)
    # title block
    side.plot([0, 1], [0.16, 0.16], color=INK, lw=0.8)
    side.text(0.05, 0.145, title, fontsize=7.5, weight="bold", va="top")
    side.text(0.05, 0.118, subtitle, fontsize=5, va="top", color="#374151")
    side.text(0.05, 0.085, "Source: " + B.PROJECT["source"], fontsize=4.2, va="top", color="#4b5563")
    side.text(0.05, 0.068, B.PROJECT["status"], fontsize=4.4, va="top", color="#b42318", weight="bold")
    side.plot([0, 1], [0.05, 0.05], color=INK, lw=0.5)
    side.text(0.05, 0.035, "SHEET", fontsize=4.2, color="#6b7280", va="top")
    side.text(0.05, 0.02, number, fontsize=11, weight="bold", va="top")
    side.text(0.55, 0.035, "SCALE  1:200 @ A1", fontsize=4.2, color="#6b7280", va="top")
    side.text(0.55, 0.02, rev, fontsize=6, va="top", weight="bold", color=rev_col)
    return side


def symbols(side, y):
    side.plot([0, 1], [y, y], color=INK, lw=0.5)
    y -= 0.015
    side.text(0.05, y, "SYMBOLS", fontsize=5.5, weight="bold", va="top")
    y -= 0.028
    rows = [("s", "#fff7c2", "#8a7400", "Light fitting"), ("s", "none", B.SYSTEM_COLOR["SA"], "Supply diffuser"),
            ("s", "none", B.SYSTEM_COLOR["EA"], "Extract grille"), ("o", "#fff", "#d0122f", "Smoke detector"),
            ("o", B.SYSTEM_COLOR["SPR"], B.SYSTEM_COLOR["SPR"], "Sprinkler head"),
            ("^", B.AGENTS["MEP2"]["color"], B.AGENTS["MEP2"]["color"], "Occupancy / CO2 sensor"),
            ("D", B.SYSTEM_COLOR["DATA"], B.SYSTEM_COLOR["DATA"], "Floor box"),
            (".", B.AGENTS["STRUCT2"]["color"], B.AGENTS["STRUCT2"]["color"], "Hanger rod")]
    for i, (mk, fc, ec, txt) in enumerate(rows):
        cx = 0.08 + (i % 2) * 0.47
        side.scatter([cx], [y - 0.004], marker=mk, s=14, facecolors=fc, edgecolors=ec, linewidths=0.6)
        side.text(cx + 0.05, y, txt, fontsize=4.4, va="top")
        if i % 2:
            y -= 0.014
    y -= 0.006
    for i, s in enumerate(["SA", "EA", "LTHW", "CW", "HW", "SPR", "PWR", "DATA"]):
        cx = 0.05 + (i % 4) * 0.235
        side.add_patch(Rectangle((cx, y - 0.01), 0.05, 0.009, fc=B.SYSTEM_COLOR[s], ec="none"))
        side.text(cx + 0.065, y, s, fontsize=4.4, va="top")
        if i % 4 == 3:
            y -= 0.014
    return y - 0.005


def plan_sheet(E, lv, counts_all, hist, pdf):
    fig = plt.figure(figsize=(23.4, 16.55))
    ax = fig.add_axes([0.02, 0.03, 0.77, 0.94])
    by = draw_plan(ax, E, lv)
    grid_and_marks(ax, lv)
    xs, ys = [], []
    for z in ("W", "E", "C", "A"):
        p = floor_global(z, "G" if z == "A" else "L2")
        if not p.is_empty:
            xs += [c[0] for c in p.exterior.coords]
            ys += [c[1] for c in p.exterior.coords]
    ax.set_xlim(min(xs) - 4, max(xs) + 4)
    ax.set_ylim(min(ys) - 6, max(ys) + 4)
    north_and_scale(ax, min(xs) + 1, min(ys) - 4)
    lvc = Counter(e["owner"] for e in E if (on_level(e, lv) or (lv == "G" and e["zone"] == "A")) and e["type"] != "room")
    rooms = [e for e in E if e["type"] == "room" and e["level"] == lv]
    area = sum(r["meta"]["area"] for r in rooms)
    ax.text(min(xs) - 3, max(ys) + 3, LV_NAME[lv], fontsize=15, weight="bold", va="top")
    ax.text(min(xs) - 3, max(ys) + 0.6, f"Coordinated plan - all six agents - net room area {area:,.0f} m² (thesis {B.DOC_AREA[lv]:,} m²)",
            fontsize=7, va="top", color="#374151")
    notes = list(B.GENERAL_NOTES)
    if lv == "G":
        notes += ["G floor-to-floor is only 3.20 m (thesis levels +0.60/+3.80): ceilings dropped to 2.50 rooms / 2.30 corridor and "
                  f"{sum(1 for e in E if e['type']=='opening' and 'web' in e['meta'].get('kind',''))} beam web openings needed - "
                  "structural engineer to confirm, or raise G.",
                  "Passenger lift added in gallery core (thesis shows a stair platform lift only) - rule R22."]
    if lv == "B":
        notes += ["Basement and amphitheatre sprinklered (assumed for below-ground assembly).",
                  "Boiler, sprinkler pumps, generator and LV board in gallery-block basement [thesis p16]."]
    if lv in ("L1", "L2"):
        notes += ["Gallery void open from G to the +13.55 steel-truss roof [thesis p19-20]."]
    if lv == "L2":
        notes += ["Library cantilevers 10 m on prestressed beams, no columns below [thesis p22]."]
    rounds = " -> ".join(str(h["open"]) for h in hist)

    def extra(side, y):
        y = symbols(side, y)
        side.plot([0, 1], [y, y], color=INK, lw=0.5)
        y -= 0.015
        side.text(0.05, y, "COORDINATION", fontsize=5.5, weight="bold", va="top")
        side.text(0.05, y - 0.02, f"Open issues by round:\n{rounds}", fontsize=4.6, va="top", family="monospace")
        side.text(0.05, y - 0.05, f"Elements on this level: {sum(lvc.values()):,}", fontsize=4.6, va="top")
        return y - 0.07
    frame(fig, SHEET_NO[lv], f"{LV_NAME[lv]} - COORDINATED PLAN", "Architecture + structure + MEP from one shared model",
          counts_all, notes, extra)
    fig.savefig(f"{OUT}/{SHEET_NO[lv]}_{lv}.png", dpi=150, facecolor=PAPER)
    pdf.savefig(fig, facecolor=PAPER)
    plt.close(fig)


# ------------------------------------------------------------------ cross-check sheet
def crosscheck_sheet(E0, issues, counts0, pdf):
    fig = plt.figure(figsize=(23.4, 16.55))
    pos = {"B": [0.02, 0.50, 0.385, 0.45], "G": [0.405, 0.50, 0.385, 0.45],
           "L1": [0.02, 0.04, 0.385, 0.45], "L2": [0.405, 0.04, 0.385, 0.45]}
    for lv, p in pos.items():
        ax = fig.add_axes(p)
        draw_plan(ax, E0, lv, mono=True, lw=0.6)
        ii = [i for i in issues if i["level"] == lv]
        for i in ii:
            ax.add_patch(Circle(i["loc"][:2], 0.9, fc="none", ec="#e00000", lw=0.7, zorder=20))
        ax.text(0.01, 0.99, f"{LV_NAME[lv]}  -  {len(ii)} issues", transform=ax.transAxes, fontsize=9, weight="bold", va="top",
                color="#b00000")
        ax.autoscale_view()
    by_rule = Counter(i["rule"] for i in issues)
    by_owner = Counter(i["owner"] for i in issues)
    from ubt.checker import RULES

    def extra(side, y):
        side.plot([0, 1], [y, y], color=INK, lw=0.5)
        y -= 0.015
        side.text(0.05, y, f"ROUND-0 ISSUES  ({len(issues)})", fontsize=5.5, weight="bold", va="top", color="#b00000")
        y -= 0.022
        for r, n in sorted(by_rule.items()):
            side.text(0.05, y, r, fontsize=4.5, va="top", weight="bold")
            side.text(0.15, y, RULES[r], fontsize=4.5, va="top")
            side.text(0.95, y, str(n), fontsize=4.5, va="top", ha="right", family="monospace")
            y -= 0.0125
        y -= 0.008
        side.text(0.05, y, "ROUTED TO OWNER", fontsize=5.5, weight="bold", va="top")
        y -= 0.022
        for a, n in by_owner.most_common():
            side.add_patch(Rectangle((0.05, y - 0.011), 0.04, 0.011, fc=B.AGENTS[a]["color"]))
            side.text(0.12, y, a, fontsize=4.6, va="top")
            side.text(0.95, y, str(n), fontsize=4.6, va="top", ha="right", family="monospace")
            y -= 0.0155
        return y
    frame(fig, "C-901", "CROSS-CHECK - ROUND 0", "Naive first drafts overlaid; every red circle is one checker issue",
          counts0, ["Red circle = one issue, at the centre of the clash volume.",
                    "Drafts are deliberately naive: every service at the slab soffit, trays on the corridor axis.",
                    "Each issue goes to the owner of the more flexible element (structure > drainage > ducts > trays > pipes > sprinkler)."],
          extra, rev=f"REV 00 - {len(issues)} open", rev_col="#b00000")
    fig.savefig(f"{OUT}/C-901_crosscheck.png", dpi=150, facecolor=PAPER)
    pdf.savefig(fig, facecolor=PAPER)
    plt.close(fig)


# ------------------------------------------------------------------ section
def section_sheet(E, counts, pdf, u_cut=10.0, zone="W"):
    fig = plt.figure(figsize=(23.4, 16.55))
    ax = fig.add_axes([0.03, 0.05, 0.50, 0.90])
    ax.set_aspect("equal")
    ax.axis("off")
    cut = [e for e in E if e["zone"] == zone and e["bb"][0] <= u_cut <= e["bb"][3]
           and e["type"] not in ("room", "furniture", "door", "light", "detector", "sensor", "sprinkler", "floorbox", "radiator")]
    order = {"slab": 1, "wall": 2, "ceiling": 3, "beam": 4, "column": 4, "duct": 6, "pipe": 7, "tray": 7,
             "hanger": 8, "sleeve": 9, "opening": 9, "diffuser": 6, "grille": 6, "footing": 1, "equipment": 5}
    for e in sorted(cut, key=lambda e: order.get(e["type"], 5)):
        v0, z0, v1, z1 = e["bb"][1], e["bb"][2], e["bb"][4], e["bb"][5]
        t = e["type"]
        if t in ("slab", "footing"):
            kw = dict(fc="#8b9099", ec=INK, lw=0.6, hatch="////")
        elif t in ("beam", "column"):
            kw = dict(fc="#b7bcc4", ec=INK, lw=0.6, hatch="xx")
        elif t == "wall":
            kw = dict(fc="#3a4048" if e["meta"].get("fire") else "#6b7280", ec="none")
        elif t == "ceiling":
            kw = dict(fc=B.AGENTS["ARCH2"]["color"], ec="none")
        elif t in ("duct", "pipe", "tray"):
            c = B.SYSTEM_COLOR.get(e["system"], "#555")
            kw = dict(fc=c, ec=c, alpha=0.75, lw=0.5)
        elif t == "hanger":
            kw = dict(fc=B.AGENTS["STRUCT2"]["color"], ec="none")
        elif t in ("sleeve", "opening"):
            kw = dict(fc="none", ec=B.AGENTS["STRUCT2"]["color"], lw=0.8)
        else:
            kw = dict(fc="#d8dbe0", ec=INK, lw=0.3)
        ax.add_patch(Rectangle((v0, z0), v1 - v0, z1 - z0, zorder=order.get(t, 5), **kw))
    for lv in ("B", "G", "L1", "L2"):
        z = B.LEVEL[lv]["ffl"]
        ax.plot([-2.5, 18.5], [z, z], color="#9aa0a8", lw=0.4, ls="--", zorder=0)
        ax.text(18.8, z, f"{lv}  {z:+.2f}", fontsize=8, va="center")
        h = B.CEIL[lv]
        ax.text(-2.4, z + 0.15, f"ceiling {h:.2f} / {B.CEIL_CORR[lv]:.2f} corr.", fontsize=5.5, color="#6b7280")
    ax.plot([-2.5, 18.5], [B.ROOF, B.ROOF], color="#9aa0a8", lw=0.4, ls="--")
    ax.text(18.8, B.ROOF, f"ROOF  {B.ROOF:+.2f}", fontsize=8, va="center")
    ax.plot([-3, 19], [0, 0], color="#7a5230", lw=1.2)
    ax.text(-2.9, 0.12, "+-0.00 ground", fontsize=6, color="#7a5230")
    for i, v in enumerate(B.GRID[zone]["v"]):
        ax.plot([v, v], [-5.0, B.ROOF + 1.5], color="#9aa0a8", lw=0.3, ls=(0, (8, 3, 1, 3)), zorder=0)
        ax.add_patch(Circle((v, B.ROOF + 2.1), 0.45, fc="white", ec=INK, lw=0.5))
        ax.text(v, B.ROOF + 2.1, "ABCD"[i], ha="center", va="center", fontsize=7)
    ax.set_xlim(-3.5, 21)
    ax.set_ylim(-5.2, B.ROOF + 3.2)
    ax.text(-3.4, B.ROOF + 3.1, f"SECTION A-A  -  WEST WING AT u = {u_cut:.1f} m (across corridor)", fontsize=14, weight="bold", va="top")
    # inset: G floor void zoom
    ins = fig.add_axes([0.56, 0.40, 0.22, 0.30])
    ins.set_aspect("equal")
    z0 = B.LEVEL["G"]["ffl"]
    for e in sorted(cut, key=lambda e: order.get(e["type"], 5)):
        if e["level"] not in ("G", "RISER") and not (e["type"] == "slab" and e["level"] == "G"):
            continue
        v0, zz0, v1, zz1 = e["bb"][1], e["bb"][2], e["bb"][4], e["bb"][5]
        t = e["type"]
        c = B.SYSTEM_COLOR.get(e["system"], "#b7bcc4") if t in ("duct", "pipe", "tray") else \
            {"ceiling": B.AGENTS["ARCH2"]["color"], "hanger": B.AGENTS["STRUCT2"]["color"], "wall": "#3a4048"}.get(t, "#b7bcc4")
        ins.add_patch(Rectangle((v0, zz0), v1 - v0, zz1 - zz0, fc=c if t not in ("sleeve", "opening") else "none",
                                ec=INK if t in ("slab", "beam") else c, lw=0.4, alpha=0.85, zorder=order.get(t, 5)))
    ins.set_xlim(5.5, 11.0)
    ins.set_ylim(z0 + 2.2, z0 + 3.25)
    ins.set_title("Detail 1: ground-floor ceiling void\n(3.20 m storey, beam soffit +3.25)", fontsize=8)
    ins.tick_params(labelsize=5)
    ins.set_xlabel("v across wing (m)", fontsize=5)
    ins.set_ylabel("level (m)", fontsize=5)

    def extra(side, y):
        side.plot([0, 1], [y, y], color=INK, lw=0.5)
        y -= 0.015
        side.text(0.05, y, "LEVELS FROM THESIS", fontsize=5.5, weight="bold", va="top")
        y -= 0.022
        for l in B.LEVELS:
            side.text(0.05, y, f'{l["name"]:>3}  FFL {l["ffl"]:+.2f}   floor-to-floor {l["h"]:.2f} m', fontsize=4.6, va="top", family="monospace")
            y -= 0.016
        return y
    frame(fig, "C-501", "SECTION A-A - WEST WING", "Slabs, beams, ceilings and services cut from the model",
          counts, ["Section is cut straight from the 3D model; nothing is redrawn.",
                   "Ground floor: 3.20 m floor-to-floor leaves 0.10-0.30 m under beams after ceilings; small services cross beams in web openings.",
                   "Thesis section quotes 3.60 m clear at G - conflicts with its own level marks (+0.60 / +3.80)."],
          extra)
    fig.savefig(f"{OUT}/C-501_section.png", dpi=150, facecolor=PAPER)
    pdf.savefig(fig, facecolor=PAPER)
    plt.close(fig)


# ------------------------------------------------------------------ quantities + stats card
def quantities(E):
    q = {}
    L = lambda e: max(e["bb"][3] - e["bb"][0], e["bb"][4] - e["bb"][1]) if e["axis"] in ("x", "y") else e["bb"][5] - e["bb"][2]
    q["Partition + wall length (m)"] = sum(max(w["bb"][3] - w["bb"][0], w["bb"][4] - w["bb"][1]) for w in E if w["type"] == "wall")
    q["Duct length (m)"] = sum(L(e) for e in E if e["type"] == "duct")
    q["Pipe length (m)"] = sum(L(e) for e in E if e["type"] == "pipe")
    q["Cable tray length (m)"] = sum(L(e) for e in E if e["type"] == "tray")
    c = Counter(e["type"] for e in E)
    seats = sum(2 if "2 seats" in e["meta"].get("kind", "") else (4 if "4 chairs" in e["meta"].get("kind", "") else
                (1 if e["meta"].get("kind") in ("PC desk", "office desk") else (int((e["bb"][4] - e["bb"][1]) / 0.55) if e["meta"].get("kind") == "seat row" else 0)))
                for e in E if e["type"] == "furniture")
    q["Seats / workplaces"] = seats
    for t, name in (("light", "Light fittings"), ("sprinkler", "Sprinkler heads"), ("detector", "Smoke detectors"),
                    ("sensor", "Occupancy / CO2 sensors"), ("diffuser", "Supply diffusers"), ("radiator", "Radiators"),
                    ("hanger", "Hangers"), ("sleeve", "Fire / slab sleeves"), ("column", "Columns")):
        q[name] = c[t]
    q["Beam web openings (to confirm)"] = sum(1 for e in E if e["type"] == "opening" and "web" in e["meta"].get("kind", ""))
    q["Ceilings lowered by checker"] = sum(1 for e in E if e["type"] == "ceiling" and e["meta"].get("lowered"))
    q["Net room area (m2)"] = sum(r["meta"]["area"] for r in E if r["type"] == "room")
    return q


def stats_card(E, hist, q):
    fig = plt.figure(figsize=(12, 6.75))
    fig.patch.set_facecolor("#0f1720")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.axis("off")
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 6.75)
    W = "#f5f3ee"
    ax.text(0.5, 6.25, "UBT FACULTY OF ARCHITECTURE & CIVIL ENGINEERING  -  LIPJAN CAMPUS", color="#9fb0c3", fontsize=10, weight="bold")
    ax.text(0.5, 5.65, "Six agents. One model. Zero open issues.", color=W, fontsize=22, weight="bold")
    big = [(f"{sum(hist[-1]['counts'].values()):,}", "elements in one model"), (f"{hist[0]['open']}", "issues found in round 0"),
           (f"{len(hist)-1}", "fix rounds"), (f"{hist[-1]['open']}", "open issues")]
    for i, (n, t) in enumerate(big):
        x = 0.5 + i * 2.85
        ax.text(x, 4.45, n, color="#ffcf5a" if i == 1 else ("#5ee0b0" if i == 3 else W), fontsize=34, weight="bold")
        ax.text(x, 4.05, t, color="#9fb0c3", fontsize=9)
    # rounds bar
    mx = max(h["open"] for h in hist)
    for i, h in enumerate(hist):
        x = 0.5 + i * 0.62
        hh = 1.5 * h["open"] / mx
        ax.add_patch(Rectangle((x, 1.95), 0.45, max(hh, 0.02), fc="#ffcf5a" if h["open"] else "#5ee0b0"))
        ax.text(x + 0.225, 1.95 + hh + 0.07, str(h["open"]), color=W, fontsize=7.5, ha="center")
        ax.text(x + 0.225, 1.75, f"R{i}", color="#9fb0c3", fontsize=7, ha="center")
    ax.text(0.5, 3.78, "Open issues per round", color="#9fb0c3", fontsize=8)
    # agent counts
    cnt = hist[-1]["counts"]
    for i, (a, info) in enumerate(B.AGENTS.items()):
        y = 3.45 - i * 0.27
        ax.add_patch(Rectangle((5.3, y - 0.08), 0.18, 0.16, fc=info["color"]))
        ax.text(5.6, y, a, color=W, fontsize=9, va="center", weight="bold")
        ax.text(7.2, y, f"{cnt[a]:,}", color=W, fontsize=9, va="center", ha="right", family="monospace")
    keys = ["Net room area (m2)", "Duct length (m)", "Pipe length (m)", "Cable tray length (m)", "Seats / workplaces",
            "Light fittings", "Sprinkler heads", "Occupancy / CO2 sensors", "Beam web openings (to confirm)"]
    for i, k in enumerate(keys):
        y = 3.45 - i * 0.27
        ax.text(7.7, y, k, color="#9fb0c3", fontsize=8.5, va="center")
        ax.text(11.5, y, f"{q[k]:,.0f}", color=W, fontsize=9, va="center", ha="right", family="monospace", weight="bold")
    ax.text(0.5, 0.45, "Architecture & structure from D. Nila's 2016 UBT thesis. MEP designed here at concept level. Not for construction.",
            color="#6f8196", fontsize=7.5)
    fig.savefig(f"{OUT}/stats_card.png", dpi=160, facecolor=fig.get_facecolor())
    plt.close(fig)


def main():
    E = load(f"{OUT}/model.json")
    E0 = load(f"{OUT}/model_round00.json")
    issues = json.load(open(f"{OUT}/issues_round00.json"))
    hist = json.load(open(f"{OUT}/history.json"))
    counts = hist[-1]["counts"]
    with PdfPages(f"{OUT}/UBT-FAN_coordination_set.pdf") as pdf:
        for lv in ("B", "G", "L1", "L2"):
            plan_sheet(E, lv, counts, hist, pdf)
            print("sheet", lv)
        crosscheck_sheet(E0, issues, hist[0]["counts"], pdf)
        section_sheet(E, counts, pdf)
    q = quantities(E)
    json.dump(q, open(f"{OUT}/quantities.json", "w"), indent=1)
    stats_card(E, hist, q)
    for k, v in q.items():
        print(f"{k:34s} {v:,.0f}")


if __name__ == "__main__":
    main()
