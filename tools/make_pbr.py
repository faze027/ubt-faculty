"""Calibrate the downloaded Poly Haven colour maps to the finish colours in ubt/finishes.py (measured from
UBT photos): keep each texture's real micro-detail, but move its mean colour to the spec colour.
out/assets/<name>_col.jpg -> out/assets/<name>_alb.jpg"""
import os
import numpy as np
from PIL import Image

A = os.path.join(os.path.dirname(__file__), "..", "out", "assets")
# name: (target sRGB mean, saturation keep 0..1, contrast 0..1)
SPEC = {
    "plaster":  ((238, 237, 233), 0.0, 0.30),   # white emulsion, interior walls [U]
    "plaster2": ((240, 239, 235), 0.0, 0.25),
    "concrete": ((200, 197, 190), 0.3, 0.80),   # fair-faced concrete [T]
    "pavers":   ((138, 135, 128), 0.4, 1.15),   # grey interlocking concrete pavers
    "grass":    ((104, 128, 62), 1.0, 1.00),    # maintained lawn
    "floor":    ((196, 196, 192), 0.25, 0.85),  # light grey terrazzo-look tiles
    "vinyl":    ((200, 202, 203), 0.1, 0.45),   # sealed classroom floor #c9cbcc [S]
    "ceiling":  ((242, 241, 237), 0.0, 0.35),   # mineral-fibre tile
    "carpet":   ((78, 82, 88), 0.2, 0.90),      # amphitheatre carpet #4b4f55
    "oak":      ((207, 163, 111), 1.0, 0.90),   # beech desk tops #cfa36f [U]
    "gravel":   ((158, 155, 148), 0.3, 1.00),   # roof ballast
    "fabric":   ((155, 42, 42), 0.0, 0.50),     # red auditorium upholstery #9b2a2a [U]
    "metal":    ((163, 169, 175), 0.0, 0.25),   # profiled sheet, grey #a3a9af
}

def srgb2lin(c): return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
def lin2srgb(c): return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.clip(c, 0, None) ** (1 / 2.4) - 0.055)

for name, (tgt, sat, con) in SPEC.items():
    src = os.path.join(A, f"{name}_col.jpg")
    if not os.path.exists(src):
        continue
    im = srgb2lin(np.asarray(Image.open(src).convert("RGB"), dtype=np.float64) / 255.0)
    lum = (im * [0.2126, 0.7152, 0.0722]).sum(-1, keepdims=True)
    im = lum + (im - lum) * sat                                  # saturation
    m = im.reshape(-1, 3).mean(0)
    im = m + (im - m) * con                                      # contrast around the mean
    t = srgb2lin(np.array(tgt) / 255.0)
    im = im * (t / np.maximum(im.reshape(-1, 3).mean(0), 1e-4))   # move mean to the spec colour (linear)
    out = (np.clip(lin2srgb(np.clip(im, 0, 1)), 0, 1) * 255).round().astype(np.uint8)
    Image.fromarray(out).save(os.path.join(A, f"{name}_alb.jpg"), quality=90)
    print(name, out.reshape(-1, 3).mean(0).round())
