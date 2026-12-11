"""Overlay the model (floor plates + rooms + walls) on a thesis plan image to audit the layout."""
import json, sys, math
sys.path.insert(0, ".")
from PIL import Image, ImageDraw
from ubt import brief as B
from ubt.model import floor_global
S, TX, TY, ROT = 12.79, 0.0, 0.0, 0.0

def px(x, y, T):
    s, tx, ty, r = T
    c, n = math.cos(math.radians(r)), math.sin(math.radians(r))
    X, Y = x * c - y * n, x * n + y * c
    return (tx + s * X, ty - s * Y)

def draw(img, out, level, T, model="out/model.json", rooms=True):
    im = Image.open(img).convert("RGB")
    d = ImageDraw.Draw(im, "RGBA")
    for z in ("W", "E", "C", "A"):
        p = floor_global(z, "G" if z == "A" else level)
        if p.is_empty: continue
        d.line([px(*c, T) for c in p.exterior.coords], fill=(255, 0, 0, 255), width=2)
    if rooms:
        E = json.load(open(model))["elements"]
        for e in E:
            if e["type"] == "room" and e["level"] == level:
                pts = [px(*B.to_global(e["zone"], u, v), T) for u, v in e["meta"]["pts"]]
                d.line(pts + [pts[0]], fill=(0, 120, 255, 200), width=1)
                c = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
                d.text(c, e["meta"]["name"][:14], fill=(0, 80, 220, 255))
    im.save(out)

if __name__ == "__main__":
    img, out, level = sys.argv[1:4]
    T = tuple(map(float, sys.argv[4:8])) if len(sys.argv) > 4 else (S, TX, TY, ROT)
    draw(img, out, level, T, rooms=len(sys.argv) <= 8 or sys.argv[8] != "0")
