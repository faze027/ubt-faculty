import sys
from PIL import Image, ImageDraw
src, dst, x0, y0, x1, y1, s = sys.argv[1], sys.argv[2], *map(float, sys.argv[3:8])
im = Image.open(src).convert("RGB")
d = ImageDraw.Draw(im)
for x in range(0, im.width, 10):
    d.line([(x, 0), (x, im.height)], fill=(255, 0, 0) if x % 50 == 0 else (255, 200, 200), width=1)
for y in range(0, im.height, 10):
    d.line([(0, y), (im.width, y)], fill=(0, 0, 255) if y % 50 == 0 else (200, 200, 255), width=1)
im = im.crop((int(x0), int(y0), int(x1), int(y1)))
d = ImageDraw.Draw(im)
for x in range(int(x0) - int(x0) % 50 + 50, int(x1), 50): d.text((x - x0 + 2, 2), str(x), fill=(200, 0, 0))
for y in range(int(y0) - int(y0) % 50 + 50, int(y1), 50): d.text((2, y - y0 + 2), str(y), fill=(0, 0, 200))
im = im.resize((int(im.width * s), int(im.height * s)), Image.NEAREST); im.save(dst)
