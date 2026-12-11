"""Copy the browser viewer and the files it loads into docs/ (served by GitHub Pages).
Run after `python viewer.py`:   python tools/publish_site.py"""
import glob
import os
import shutil

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT, DOCS = os.path.join(ROOT, "out"), os.path.join(ROOT, "docs")
shutil.rmtree(DOCS, ignore_errors=True)
os.makedirs(os.path.join(DOCS, "assets"))
os.makedirs(os.path.join(DOCS, "renders"))
shutil.copy(os.path.join(OUT, "viewer.html"), os.path.join(DOCS, "index.html"))
for f in glob.glob(os.path.join(OUT, "tex_wood_*.jpg")):
    if "preview" not in f:
        shutil.copy(f, DOCS)
for f in glob.glob(os.path.join(OUT, "assets", "*.*")):          # material textures, sky.hdr, site_lod.glb, SOURCES.md
    shutil.copy(f, os.path.join(DOCS, "assets"))
for f in glob.glob(os.path.join(OUT, "renders", "blender", "*.png")):
    shutil.copy(f, os.path.join(DOCS, "renders"))
open(os.path.join(DOCS, ".nojekyll"), "w").close()               # serve files as they are
n = sum(len(fs) for _, _, fs in os.walk(DOCS))
mb = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(DOCS) for f in fs) / 1e6
print(f"docs/: {n} files, {mb:.0f} MB")
