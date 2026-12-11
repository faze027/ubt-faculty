import sys, pymupdf
d = pymupdf.open(sys.argv[1]); out = sys.argv[2]
for i, p in enumerate(d):
    for k, x in enumerate(p.get_images()):
        im = d.extract_image(x[0])
        if im["width"] < 400: continue
        fn = f"{out}/img_p{i+1:02d}_{k}.{im['ext']}"
        open(fn, "wb").write(im["image"]); print(fn.split('/')[-1], im["width"], im["height"])
