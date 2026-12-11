"""Download the CC0 Poly Haven models the Blender render uses (1k glTF + textures) into out/assets/polyhaven/<id>/.
Licence: CC0 (polyhaven.com/license). Free, no account. Run once:  python tools/get_polyhaven.py
Only files listed by the official API (api.polyhaven.com) and served from dl.polyhaven.org are fetched."""
import json
import os
import sys
import urllib.request
from urllib.parse import urlparse

IDS = ["tree_small_02", "island_tree_02", "shrub_02", "shrub_04", "grass_bermuda_01", "grass_medium_01",
       "street_lamp_01", "modular_street_seating", "metal_trash_can",
       "potted_plant_01", "potted_plant_02", "potted_plant_04", "book_encyclopedia_set_01", "desk_lamp_arm_01",
       "wall_clock", "planter_box_01"]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "assets", "polyhaven")
UA = {"User-Agent": "ubt-faculty-render/1.0"}


def get(url):
    host = urlparse(url).hostname or ""
    if not (host == "api.polyhaven.com" or host.endswith(".polyhaven.org")):
        raise ValueError(f"refusing non-Poly Haven URL: {url}")
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120).read()


def main(ids):
    for aid in ids:
        d = os.path.join(OUT, aid)
        os.makedirs(d, exist_ok=True)
        files = json.loads(get(f"https://api.polyhaven.com/files/{aid}").decode("utf-8"))
        g = files["gltf"]["1k"]["gltf"]
        todo = [(f"{aid}_1k.gltf", g["url"])] + [(rel, inc["url"]) for rel, inc in g.get("include", {}).items()]
        for rel, url in todo:
            dst = os.path.normpath(os.path.join(d, rel))
            if not dst.startswith(os.path.normpath(d)):
                raise ValueError(f"bad path in manifest: {rel}")
            if os.path.exists(dst):
                continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            open(dst, "wb").write(get(url))
        size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(d) for f in fs)
        print(f"{aid:28s} {size / 1e6:6.1f} MB")


if __name__ == "__main__":
    main(sys.argv[1:] or IDS)
