#!/usr/bin/env python3
"""check_glb.py, part of 3d-anything (https://github.com/rifff-fin/3d-anything)

Inspect a .glb and say whether it is ready for the web, Shopify and AR viewers.
Standard library only.

    python3 check_glb.py model.glb
    python3 check_glb.py model.glb --json --budget-mb 2 --max-tris 150000

Exit code 0 = no errors (warnings may still be printed), 1 = broken file.
"""

import argparse
import json
import os
import struct
import sys

COMPONENT_SIZE = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}
TYPE_COUNT = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}


def image_size(data, mime):
    try:
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            return struct.unpack(">II", data[16:24])
        if data[:2] == b"\xff\xd8":
            i = 2
            while i < len(data):
                if data[i] != 0xFF:
                    i += 1
                    continue
                marker = data[i + 1]
                if marker in (0xC0, 0xC1, 0xC2):
                    h, w = struct.unpack(">HH", data[i + 5:i + 9])
                    return w, h
                seg = struct.unpack(">H", data[i + 2:i + 4])[0]
                i += 2 + seg
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            return None
    except Exception:
        return None
    return None


def check(path, budget_mb=3.0, max_tris=200000):
    errors, warnings = [], []
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        raw = f.read()
    if len(raw) < 20 or raw[:4] != b"glTF":
        return {"file": path, "ok": False, "errors": ["not a GLB file (missing 'glTF' magic)"]}
    magic, version, length = struct.unpack("<4sII", raw[:12])
    if version != 2:
        errors.append("glTF version %d (need 2)" % version)
    if length != len(raw):
        errors.append("header length %d != file size %d" % (length, len(raw)))
    off = 12
    js = binc = None
    while off + 8 <= len(raw):
        clen, ctype = struct.unpack("<II", raw[off:off + 8])
        body = raw[off + 8:off + 8 + clen]
        if clen % 4:
            errors.append("chunk length %d not 4-byte aligned" % clen)
        if ctype == 0x4E4F534A:
            js = body
        elif ctype == 0x004E4942:
            binc = body
        off += 8 + clen
    if js is None:
        return {"file": path, "ok": False, "errors": errors + ["no JSON chunk"]}
    try:
        g = json.loads(js.decode("utf-8"))
    except Exception as e:
        return {"file": path, "ok": False, "errors": errors + ["JSON chunk is not valid JSON: %s" % e]}
    if g.get("asset", {}).get("version") != "2.0":
        errors.append("asset.version must be '2.0'")
    binc = binc or b""
    views = g.get("bufferViews", [])
    accs = g.get("accessors", [])
    for i, v in enumerate(views):
        if v.get("byteOffset", 0) + v["byteLength"] > len(binc):
            errors.append("bufferView %d runs past the binary chunk" % i)

    def acc_bytes(a):
        return a["count"] * COMPONENT_SIZE.get(a["componentType"], 0) * TYPE_COUNT.get(a["type"], 0)

    for i, a in enumerate(accs):
        if a.get("componentType") not in COMPONENT_SIZE:
            errors.append("accessor %d has an unknown componentType" % i)
            continue
        if "bufferView" in a:
            v = views[a["bufferView"]]
            if a.get("byteOffset", 0) + acc_bytes(a) > v["byteLength"]:
                errors.append("accessor %d is larger than its bufferView" % i)

    def read_indices(ai):
        a = accs[ai]
        v = views[a["bufferView"]]
        start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        fmt = {5121: "B", 5123: "H", 5125: "I"}[a["componentType"]]
        n = a["count"]
        return struct.unpack("<%d%s" % (n, fmt), binc[start:start + n * struct.calcsize(fmt)])

    tris = verts = 0
    lo, hi = [1e30] * 3, [-1e30] * 3
    for mi, mesh in enumerate(g.get("meshes", [])):
        for pi, prim in enumerate(mesh.get("primitives", [])):
            attrs = prim.get("attributes", {})
            if "POSITION" not in attrs:
                errors.append("mesh %d primitive %d has no POSITION" % (mi, pi))
                continue
            pa = accs[attrs["POSITION"]]
            if "min" not in pa or "max" not in pa:
                errors.append("POSITION accessor needs min/max")
            else:
                lo = [min(x, y) for x, y in zip(lo, pa["min"])]
                hi = [max(x, y) for x, y in zip(hi, pa["max"])]
            n = pa["count"]
            verts += n
            for name, ai in attrs.items():
                if accs[ai]["count"] != n:
                    errors.append("mesh %d primitive %d: %s count differs from POSITION" % (mi, pi, name))
            if prim.get("mode", 4) != 4:
                warnings.append("mesh %d primitive %d is not a triangle list" % (mi, pi))
            if "indices" in prim:
                idx = read_indices(prim["indices"])
                if idx and max(idx) >= n:
                    errors.append("mesh %d primitive %d: index %d >= vertex count %d" % (mi, pi, max(idx), n))
                tris += len(idx) // 3
            else:
                tris += n // 3
            if "material" in prim and prim["material"] >= len(g.get("materials", [])):
                errors.append("mesh %d primitive %d points at a missing material" % (mi, pi))

    images = []
    for i, im in enumerate(g.get("images", [])):
        mime = im.get("mimeType", "")
        if "bufferView" in im:
            v = views[im["bufferView"]]
            data = binc[v.get("byteOffset", 0): v.get("byteOffset", 0) + v["byteLength"]]
            wh = image_size(data, mime)
            images.append({"mime": mime, "bytes": len(data), "size": list(wh) if wh else None})
            if wh and max(wh) > 2048:
                warnings.append("texture %d is %dx%d; 2048 px is plenty for the web" % (i, wh[0], wh[1]))
        else:
            images.append({"uri": im.get("uri")})
            warnings.append("image %d is an external file; a single self-contained .glb is safer" % i)

    ext = g.get("extensionsUsed", [])
    if "KHR_draco_mesh_compression" in ext:
        warnings.append("Draco compression: Shopify often fails to convert Draco GLBs to USDZ. Upload an uncompressed copy there.")
    dims = [round((h - l) * 100, 1) for l, h in zip(lo, hi)] if verts else None
    if dims and (max(dims) < 1 or max(dims) > 500):
        warnings.append("model is %s cm; AR viewers use real units (metres). Re-run with --height-cm." % dims)
    if size > budget_mb * 1e6:
        warnings.append("file is %.1f MB (budget %.1f MB): lower --detail/--max-size or run gltf-transform optimize" % (size / 1e6, budget_mb))
    if tris > max_tris:
        warnings.append("%d triangles (budget %d)" % (tris, max_tris))

    return {
        "file": path,
        "ok": not errors,
        "bytes": size,
        "triangles": tris,
        "vertices": verts,
        "meshes": len(g.get("meshes", [])),
        "materials": len(g.get("materials", [])),
        "textures": images,
        "size_cm": {"x": dims[0], "y": dims[1], "z": dims[2]} if dims else None,
        "extensions": ext,
        "generator": g.get("asset", {}).get("generator"),
        "errors": errors,
        "warnings": warnings,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check a .glb for the web, Shopify and AR.")
    ap.add_argument("glb", nargs="+")
    ap.add_argument("--budget-mb", type=float, default=3.0)
    ap.add_argument("--max-tris", type=int, default=200000)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    results = [check(p, a.budget_mb, a.max_tris) for p in a.glb]
    if a.json:
        print(json.dumps(results if len(results) > 1 else results[0], indent=2))
    else:
        for r in results:
            state = "OK " if r["ok"] else "BAD"
            print("%s %s" % (state, r["file"]))
            if r.get("bytes") is not None:
                print("    %.0f KB, %s triangles, %s vertices, %s material(s), size %s cm" % (
                    r["bytes"] / 1024, r.get("triangles"), r.get("vertices"), r.get("materials"), r.get("size_cm")))
            for e in r.get("errors", []):
                print("    error:   " + e)
            for w in r.get("warnings", []):
                print("    warning: " + w)
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
