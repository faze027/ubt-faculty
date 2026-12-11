"""Fit (scale, tx, ty, rot) so the model's wing outlines land on the thesis plan's dark wall lines."""
import sys, json, math
sys.path.insert(0, ".")
import numpy as np
from PIL import Image, ImageFilter
from ubt.model import floor_global

def samples(level, zones=("W", "E", "C")):
    pts = []
    for z in zones:
        p = floor_global(z, level)
        L = p.exterior.length
        for i in range(int(L * 4)):
            q = p.exterior.interpolate(i / 4)
            pts.append((q.x, q.y))
    return np.array(pts)

def fit(img, level, T0=(12.79, 355, 432, 0.0), zones=("W",)):
    im = np.asarray(Image.open(img).convert("L").filter(ImageFilter.GaussianBlur(2)), float)
    dark = 255 - im
    P = samples(level, zones)
    best = None
    for s in np.arange(12.5, 13.11, 0.05):
        for r in np.arange(-2, 2.01, 0.25):
            c, n = math.cos(math.radians(r)), math.sin(math.radians(r))
            X = P[:, 0] * c - P[:, 1] * n
            Y = P[:, 0] * n + P[:, 1] * c
            for tx in range(int(T0[1]) - 40, int(T0[1]) + 41, 2):
                for ty in range(int(T0[2]) - 40, int(T0[2]) + 41, 2):
                    u = (tx + s * X).astype(int); v = (ty - s * Y).astype(int)
                    ok = (u >= 0) & (u < im.shape[1]) & (v >= 0) & (v < im.shape[0])
                    sc = dark[v[ok], u[ok]].mean()
                    if best is None or sc > best[0]:
                        best = (sc, (round(s, 3), tx, ty, r))
    return best

if __name__ == "__main__":
    img, level = sys.argv[1], sys.argv[2]
    zones = tuple(sys.argv[3]) if len(sys.argv) > 3 else ("W",)
    print(fit(img, level, zones=zones))
