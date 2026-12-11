"""Shrink the viewer's glTF export: drop duplicate images (the exporter writes one PNG per texture copy)
and store opaque images as JPEG. Geometry, materials and texture transforms are untouched.
Usage: python tools/glb_slim.py out/blender/model.glb [out/blender/model_slim.glb]"""
import hashlib
import io
import json
import struct
import sys

from PIL import Image


def read_glb(path):
    with open(path, "rb") as f:
        magic, ver, total = struct.unpack("<III", f.read(12))
        assert magic == 0x46546C67, "not a GLB"
        L, T = struct.unpack("<II", f.read(8))
        J = json.loads(f.read(L))
        L2, T2 = struct.unpack("<II", f.read(8))
        BIN = f.read(L2)
    return J, BIN


def write_glb(path, J, BIN):
    js = json.dumps(J, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    BIN += b"\0" * (-len(BIN) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(BIN)))
        f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<II", len(BIN), 0x004E4942) + BIN)


def main(src, dst):
    J, BIN = read_glb(src)
    views = J["bufferViews"]
    blob = lambda i: BIN[views[i].get("byteOffset", 0): views[i].get("byteOffset", 0) + views[i]["byteLength"]]
    # rebuild the binary buffer: every non-image view copied as is, images deduplicated + recompressed
    image_views = {im["bufferView"] for im in J.get("images", [])}
    new_bin, new_views, remap = bytearray(), [], {}

    def push(data, extra):
        while len(new_bin) % 4:
            new_bin.append(0)
        v = dict(extra, buffer=0, byteOffset=len(new_bin), byteLength=len(data))
        new_bin.extend(data)
        new_views.append(v)
        return len(new_views) - 1

    for i, v in enumerate(views):
        if i not in image_views:
            remap[i] = push(blob(i), {k: v[k] for k in v if k in ("byteStride", "target")})
    seen, img_map, new_images = {}, {}, []
    before = sum(views[im["bufferView"]]["byteLength"] for im in J.get("images", []))
    for idx, im in enumerate(J.get("images", [])):
        data = blob(im["bufferView"])
        h = hashlib.sha1(data).hexdigest()
        if h not in seen:
            pic = Image.open(io.BytesIO(data))
            mime = im.get("mimeType", "image/png")
            has_alpha = pic.mode in ("RGBA", "LA") and pic.getchannel("A").getextrema()[0] < 255
            if not has_alpha:
                buf = io.BytesIO()
                pic.convert("RGB").save(buf, "JPEG", quality=90, optimize=True)
                if len(buf.getvalue()) < len(data):
                    data, mime = buf.getvalue(), "image/jpeg"
            new_images.append({"bufferView": push(data, {}), "mimeType": mime})
            seen[h] = len(new_images) - 1
        img_map[idx] = seen[h]
    for a in J.get("accessors", []):
        if "bufferView" in a:
            a["bufferView"] = remap[a["bufferView"]]
    J["bufferViews"] = new_views
    J["images"] = new_images
    for t in J.get("textures", []):
        if "source" in t:
            t["source"] = img_map[t["source"]]
    J["buffers"] = [{"byteLength": len(new_bin)}]
    write_glb(dst, J, bytes(new_bin))
    after = sum(v["byteLength"] for v in new_views[-len(new_images):]) if new_images else 0
    print(f"images {len(img_map)} -> {len(new_images)}  ({before / 1e6:.0f} MB -> {after / 1e6:.0f} MB); file {len(new_bin) / 1e6:.0f} MB")


if __name__ == "__main__":
    src = sys.argv[1]
    main(src, sys.argv[2] if len(sys.argv) > 2 else src.replace(".glb", "_slim.glb"))
