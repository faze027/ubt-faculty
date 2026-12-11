"""Download CC0 PBR textures + sky HDRI from Poly Haven (polyhaven.com, CC0 public domain) into out/assets/.
Each texture: 1k colour (sRGB), OpenGL normal map, roughness map. Sources are recorded in out/assets/SOURCES.md."""
import json, os, sys, urllib.request

OUT = os.path.join(os.path.dirname(__file__), "..", "out", "assets")
TEX = {   # local name: (poly haven id, what it is used for)
    "plaster": ("painted_plaster_wall", "interior walls - white emulsion on plaster (UBT photos)"),
    "concrete": ("concrete_wall_008", "fair-faced concrete plinth / columns"),
    "pavers": ("concrete_pavers", "campus paving around the building"),
    "grass": ("grass_ground", "lawn"),
    "floor": ("terrazzo_tiles", "hall / corridor terrazzo-look tiles"),
    "carpet": ("dirty_carpet", "amphitheatre carpet (tinted)"),
    "oak": ("oak_veneer_01", "desk tops - light veneer"),
    "metal": ("box_profile_metal_sheet", "profiled metal cladding (thesis 'llamarine')"),
    "gravel": ("gravel_floor", "flat-roof gravel ballast"),
    "fabric": ("denim_fabric", "upholstery weave for auditorium seats (tinted)"),
    "vinyl": ("smooth_concrete_floor", "classroom floor - sealed / epoxy finish (micro-texture only)"),
    "ceiling": ("ceiling_interior", "mineral-fibre ceiling tile surface"),
    "plaster2": ("white_plaster_02", "white plaster micro-texture"),
}
HDRI = ("kloofendal_48d_partly_cloudy_puresky", "2k")

def get(url, path):
    if os.path.exists(path):
        return os.path.getsize(path)
    req = urllib.request.Request(url, headers={"User-Agent": "ubt-faculty-model/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r, open(path, "wb") as f:
        f.write(r.read())
    return os.path.getsize(path)

def files(aid):
    req = urllib.request.Request(f"https://api.polyhaven.com/files/{aid}", headers={"User-Agent": "ubt-faculty-model/1.0"})
    return json.load(urllib.request.urlopen(req, timeout=60))

def main():
    os.makedirs(OUT, exist_ok=True)
    rows, tot = [], 0
    only = sys.argv[1:]
    for name, (aid, use) in TEX.items():
        if only and name not in only:
            continue
        try:
            fj = files(aid)
        except Exception as ex:
            print("skip", aid, ex); continue
        for key, suf in (("Diffuse", "col"), ("nor_gl", "nor"), ("Rough", "rough")):
            if key not in fj:
                continue
            url = fj[key]["1k"]["jpg"]["url"]
            tot += get(url, os.path.join(OUT, f"{name}_{suf}.jpg"))
        rows.append(f"| {name} | [{aid}](https://polyhaven.com/a/{aid}) | {use} |")
        print("ok", name, aid)
    aid, res = HDRI
    fj = files(aid)
    tot += get(fj["hdri"][res]["hdr"]["url"], os.path.join(OUT, "sky.hdr"))
    rows.append(f"| sky.hdr | [{aid}](https://polyhaven.com/a/{aid}) | sky + image-based lighting ({res}) |")
    with open(os.path.join(OUT, "SOURCES.md"), "w", encoding="utf-8") as f:
        f.write("# Imported assets (all CC0, Poly Haven)\n\n| file | source | use |\n|---|---|---|\n" + "\n".join(rows) + "\n")
    print(f"total {tot/1e6:.1f} MB")

if __name__ == "__main__":
    main()
