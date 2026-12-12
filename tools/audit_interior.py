"""Two-way interior check against the thesis plans (D. Nila 2016, pages 17-20).

audit.py L2 only asks "is every model wall on a thesis line?". This also asks the reverse:
  MISSING  - thick thesis wall poche with no model wall within 0.35 m (a wall the thesis draws that we left out)
  EXTRA    - model walls with < 50 % of their length on thesis linework (a wall we invented)
Writes out/interior_<lv>.png (thesis faded; model walls green/orange/red; missing thesis walls magenta) and
out/INTERIOR_AUDIT.md. Run from the repo root after run.py:  python tools/audit_interior.py
"""
import json, math, sys
sys.path.insert(0, ".")
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from ubt import brief as B

PAGES = {"B": ("p18", (12.85, 373, 448, -0.25)), "G": ("p17", (12.75, 355, 428, -0.25)),
         "L1": ("p19", (12.85, 319, 436, -0.25)), "L2": ("p20", (12.85, 327, 438, -0.5))}
AMPH_X = {"B": 360, "G": 345, "L1": 300, "L2": 300}       # plan px: the amphitheatre lies west of this on every sheet
E = json.load(open("out/model.json"))["elements"]
SKIP = ("balustrade", "green wall", "riser enclosure EI60")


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


def g2px(w, t, T):
    u0, v0, u1, v1 = seg_of(w)
    gx, gy = B.to_global(w["zone"], u0 + (u1 - u0) * t, v0 + (v1 - v0) * t)
    return px(gx, gy, T)


md = ["# Interior audit against the thesis plans", "",
      "Model walls on the registered thesis plans, both ways. Images: `out/interior_<level>.png`",
      "(green = model wall on a thesis wall, orange/red = model wall the thesis doesn't draw, magenta = thesis wall missing from the model).", ""]
total_missing = 0
for lv, (page, T) in PAGES.items():
    a = np.asarray(Image.open(f"source/pages/img_{page}_0.png").convert("L"))
    H, W = a.shape
    dark = a < 110
    poche = ndimage.binary_opening(dark, structure=np.ones((3, 3)))          # thick filled walls only (lines, text, furniture drop out)
    poche = ndimage.binary_opening(poche, structure=np.ones((1, 7))) | ndimage.binary_opening(poche, structure=np.ones((7, 1)))   # wall-length runs
    lab, n = ndimage.label(poche)
    sizes = ndimage.sum(poche, lab, range(1, n + 1))
    poche = np.isin(lab, 1 + np.nonzero(sizes >= 40)[0])                     # drop small blobs (columns stay: they are >= 40 px)
    dist = ndimage.distance_transform_edt(~dark) / T[0]
    dist_l = ndimage.distance_transform_edt(~(a < 200)) / T[0]
    walls = [w for w in E if w["type"] in ("wall", "glazing", "column") and w["level"] == lv and w["zone"] != "A"
             and w["meta"].get("kind") not in SKIP[:2]]      # risers count as walls here (the thesis draws the shaft)
    model = np.zeros_like(poche)
    mi = Image.new("L", (W, H), 0); md_ = ImageDraw.Draw(mi)
    vis = Image.blend(Image.open(f"source/pages/img_{page}_0.png").convert("RGB"), Image.new("RGB", (W, H), "white"), 0.6)
    d = ImageDraw.Draw(vis)
    extra = []
    for w in walls:
        if w["type"] == "column":
            b = w["bb"]; pts = [px(*B.to_global(w["zone"], u, v), T) for u, v in ((b[0], b[1]), (b[3], b[1]), (b[3], b[4]), (b[0], b[4]))]
            md_.polygon(pts, fill=255); continue
        u0, v0, u1, v1 = seg_of(w)
        L = math.hypot(u1 - u0, v1 - v0)
        if L < 0.3:
            continue
        k = max(2, int(L / 0.1)); pts = [g2px(w, (i + 0.5) / k, T) for i in range(k)]
        dm = dist_l if (w["meta"].get("material") == "glass" or w["type"] == "glazing") else dist   # glass is drawn as a thin grey line
        sup = sum(1 for X, Y in pts if 0 <= int(Y) < H and 0 <= int(X) < W and dm[int(Y), int(X)] <= 0.3) / k
        md_.line(pts, fill=255, width=max(3, int(0.7 * T[0])))
        col = (0, 150, 60) if sup >= 0.75 else ((235, 140, 0) if sup >= 0.5 else (220, 0, 0))
        d.line(pts, fill=col, width=3)
        if sup < 0.5 and L >= 1.0 and w["type"] == "wall" and w["meta"].get("kind") not in SKIP:
            extra.append((w["id"], w["zone"], w["meta"].get("kind", ""), round(L, 1), int(sup * 100)))
    model = np.asarray(mi) > 0
    near = ndimage.binary_dilation(model, iterations=int(0.35 * T[0]) + 1)
    miss = poche & ~near
    lab, n = ndimage.label(miss)
    found = []
    for i, sl in enumerate(ndimage.find_objects(lab), 1):
        m = lab[sl] == i
        L = max(sl[0].stop - sl[0].start, sl[1].stop - sl[1].start) / T[0]
        cy_, cx_ = [(q.start + q.stop) / 2 for q in sl]
        if m.sum() < 30 or L < 1.0 or cx_ < AMPH_X[lv] or cy_ < 140:   # amphitheatre (drawn per sheet, own audit) / north arrow
            continue
            continue
        cy, cx = [(s.start + s.stop) / 2 for s in sl]
        found.append((round(L, 1), int(cx), int(cy)))
        d.rectangle([sl[1].start - 3, sl[0].start - 3, sl[1].stop + 3, sl[0].stop + 3], outline=(230, 0, 200), width=2)
    ys, xs = np.nonzero(miss); vis_a = np.asarray(vis).copy(); vis_a[ys, xs] = (230, 0, 200); vis = Image.fromarray(vis_a)
    vis.save(f"out/interior_{lv}.png")
    total_missing += len(found)
    md += [f"## {lv} (thesis page {page[1:]})", "",
           f"- thesis walls missing from the model (>= 1 m): **{len(found)}**" + ("".join(f"\n  - {L} m at plan px ({x}, {y})" for L, x, y in sorted(found, reverse=True))),
           f"- model walls the thesis doesn't draw (>= 1 m, < 50 % on its lines): **{len(extra)}**" + ("".join(f"\n  - {i} ({z} {k}) {L} m, {s} % on thesis lines" for i, z, k, L, s in extra)), ""]
    print(lv, "missing", len(found), "extra", len(extra))
open("out/INTERIOR_AUDIT.md", "w", encoding="utf-8").write("\n".join(md))
print("total missing", total_missing)
