"""Draw each zone's local u/v metre grid over a thesis plan (registered), crop per zone, upscale."""
import sys, math
sys.path.insert(0, ".")
from PIL import Image, ImageDraw
from ubt import brief as B
REG = {"G": (12.75, 355, 428, -0.25), "B": (12.85, 373, 448, -0.25), "L1": (12.85, 319, 436, -0.25), "L2": (12.85, 327, 438, -0.5)}
IMG = {"G": 17, "B": 18, "L1": 19, "L2": 20}
COL = {"W": (220, 0, 0), "E": (0, 140, 0), "C": (0, 0, 230), "A": (180, 0, 180)}

def px(x, y, T):
    s, tx, ty, r = T
    c, n = math.cos(math.radians(r)), math.sin(math.radians(r))
    return (tx + s * (x * c - y * n), ty - s * (x * n + y * c))

def run(level, zone, scale=3):
    T = REG[level]
    im = Image.open(f"source/pages/img_p{IMG[level]}_0.png").convert("RGB")
    W, H = im.size
    im = im.resize((W * scale, H * scale), Image.LANCZOS)
    T2 = (T[0] * scale, T[1] * scale, T[2] * scale, T[3])
    d = ImageDraw.Draw(im, "RGBA")
    z = B.ZONES[zone]
    col = COL[zone]
    L, Wd = z["L"], z["Wd"]
    for u in range(-2, int(L) + 3):
        a, b = px(*B.to_global(zone, u, -1), T2), px(*B.to_global(zone, u, Wd + 1), T2)
        d.line([a, b], fill=col + ((200,) if u % 5 == 0 else (70,)), width=2 if u % 5 == 0 else 1)
        if u % 2 == 0: d.text(a, f"u{u}", fill=col + (255,))
    for v in range(-1, int(Wd) + 2):
        a, b = px(*B.to_global(zone, -1, v), T2), px(*B.to_global(zone, L + 1, v), T2)
        d.line([a, b], fill=col + ((200,) if v % 5 == 0 else (70,)), width=2 if v % 5 == 0 else 1)
        d.text(a, f"v{v}", fill=col + (255,))
    xs, ys = zip(*[px(*B.to_global(zone, u, v), T2) for u in (-2, L + 2) for v in (-2, Wd + 2)])
    im = im.crop((max(0, min(xs)), max(0, min(ys)), min(im.width, max(xs)), min(im.height, max(ys))))
    # rotate so the zone u-axis is horizontal for easy reading
    im = im.rotate(-(z["angle"] + T[3]), expand=True, fillcolor="white")
    im.thumbnail((1500, 1500))
    im.save(f"source/crops/uv_{level}_{zone}.png")

if __name__ == "__main__":
    for lv in sys.argv[1].split(","):
        for zn in sys.argv[2].split(","):
            if zn == "A" and lv not in ("G", "B"): continue
            run(lv, zn)
