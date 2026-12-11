import sys, pymupdf
src, out = sys.argv[1], sys.argv[2]
d = pymupdf.open(src)
print("pages", d.page_count)
with open(out + "/text.txt", "w", encoding="utf-8") as f:
    for i, p in enumerate(d):
        t = p.get_text()
        imgs = p.get_images()
        f.write(f"\n===== PAGE {i+1}  size={p.rect.width:.0f}x{p.rect.height:.0f}  images={len(imgs)} =====\n{t}")
        p.get_pixmap(dpi=110).save(f"{out}/p{i+1:02d}.png")
        dims = [(d.extract_image(x[0])['width'], d.extract_image(x[0])['height']) for x in imgs][:3]
        print(i+1, f"{p.rect.width:.0f}x{p.rect.height:.0f}", "chars", len(t), "imgs", len(imgs), dims)
