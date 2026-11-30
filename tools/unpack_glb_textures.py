#!/usr/bin/env python3
"""Move the images embedded in .glb files into one shared textures folder.

Blender's default glTF export ("glTF Binary") packs every texture into each
.glb, and Godot then extracts its own copy next to the file. This script
rewrites each .glb so its images point at files in a shared folder instead
(identical images are stored once), and optionally downsizes images that are
larger than --max-size.

Usage (from the repo root):
  python3 tools/unpack_glb_textures.py --textures low-poly-quest-game/assets/world/textures \
      --max-size 1024 low-poly-quest-game/assets/world/left_side_houses.glb ...

Needs Pillow (pip install pillow). Run it again after re-exporting a .glb
from Blender, or export with "glTF Separate" and a shared texture folder.
"""
import argparse, hashlib, io, json, os, re, struct
from PIL import Image

GLB_MAGIC, JSON_CHUNK, BIN_CHUNK = b"glTF", 0x4E4F534A, 0x004E4942


def read_glb(path):
    data = open(path, "rb").read()
    magic, _, length = struct.unpack("<4sII", data[:12])
    assert magic == GLB_MAGIC, f"{path} is not a .glb"
    off, gltf, binary = 12, None, b""
    while off < length:
        clen, ctype = struct.unpack("<II", data[off:off + 8])
        chunk = data[off + 8:off + 8 + clen]
        if ctype == JSON_CHUNK:
            gltf = json.loads(chunk)
        elif ctype == BIN_CHUNK:
            binary = chunk
        off += 8 + clen
    return gltf, binary


def write_glb(path, gltf, binary):
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    binary += b"\0" * (-len(binary) % 4)
    total = 12 + 8 + len(js) + (8 + len(binary) if binary else 0)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", GLB_MAGIC, 2, total))
        f.write(struct.pack("<II", len(js), JSON_CHUNK) + js)
        if binary:
            f.write(struct.pack("<II", len(binary), BIN_CHUNK) + binary)


def slug(name):
    name = re.sub(r"\.(webp|png|jpe?g)$", "", name, flags=re.I)
    return re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_") or "image"


def shrink(data, mime, max_size):
    """Return (bytes, ext). Downsizes if needed; PNGs are re-saved losslessly."""
    img = Image.open(io.BytesIO(data))
    ext = "jpg" if mime == "image/jpeg" else "png"
    if max_size and max(img.size) > max_size:
        scale = max_size / max(img.size)
        img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    elif ext == "jpg":
        return data, ext  # keep the original JPEG bytes untouched
    buf = io.BytesIO()
    if ext == "jpg":
        img.save(buf, "JPEG", quality=95, subsampling=0, optimize=True)
    else:
        img.save(buf, "PNG", optimize=True)
    out = buf.getvalue()
    if ext == "png" and len(out) >= len(data) and max(img.size) == max(Image.open(io.BytesIO(data)).size):
        out = data
    return out, ext


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--textures", required=True, help="shared folder for the images")
    ap.add_argument("--max-size", type=int, default=0, help="longest side in px (0 = keep)")
    ap.add_argument("glbs", nargs="+")
    a = ap.parse_args()
    os.makedirs(a.textures, exist_ok=True)
    by_hash, used_names = {}, {}

    for glb in a.glbs:
        gltf, binary = read_glb(glb)
        views = gltf.get("bufferViews", [])
        image_views = set()
        for im in gltf.get("images", []):
            if "bufferView" not in im:
                continue
            bv = views[im["bufferView"]]
            o = bv.get("byteOffset", 0)
            raw = binary[o:o + bv["byteLength"]]
            h = hashlib.sha1(raw).hexdigest()
            if h not in by_hash:
                data, ext = shrink(raw, im.get("mimeType"), a.max_size)
                base = slug(im.get("name", "image"))
                fname, n = f"{base}.{ext}", 2
                while fname in used_names:
                    fname, n = f"{base}_{n}.{ext}", n + 1
                used_names[fname] = h
                with open(os.path.join(a.textures, fname), "wb") as f:
                    f.write(data)
                by_hash[h] = fname
            image_views.add(im["bufferView"])
            rel = os.path.relpath(os.path.join(a.textures, by_hash[h]), os.path.dirname(glb))
            im.pop("bufferView"); im.pop("mimeType", None)
            im["uri"] = rel.replace(os.sep, "/")

        # Drop the image buffer views and pack the remaining ones into a new BIN chunk.
        remap, new_views, new_bin = {}, [], bytearray()
        for i, bv in enumerate(views):
            if i in image_views:
                continue
            o = bv.get("byteOffset", 0)
            new_bin += b"\0" * (-len(new_bin) % 4)
            chunk = binary[o:o + bv["byteLength"]]
            bv = dict(bv, byteOffset=len(new_bin))
            new_bin += chunk
            remap[i] = len(new_views)
            new_views.append(bv)
        gltf["bufferViews"] = new_views
        for acc in gltf.get("accessors", []):
            if "bufferView" in acc:
                acc["bufferView"] = remap[acc["bufferView"]]
            for part in ("indices", "values"):
                sp = acc.get("sparse", {}).get(part)
                if sp:
                    sp["bufferView"] = remap[sp["bufferView"]]
        gltf["buffers"][0]["byteLength"] = len(new_bin)
        write_glb(glb, gltf, bytes(new_bin))
        print(f"{glb}: {len(image_views)} images moved out, bin now {len(new_bin) / 1e6:.1f} MB")
    print(f"{len(by_hash)} unique images in {a.textures}")


if __name__ == "__main__":
    main()
