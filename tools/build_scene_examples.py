#!/usr/bin/env python3
"""The Scene simulator's example scenes (stage SS-A), from the Middlebury stereo datasets.

    python3 tools/build_scene_examples.py --sources <dir> [--only reindeer art ...] [--out <dir>]
    python3 tools/build_scene_examples.py --check     # writes nothing, needs no sources: the gate form

`--sources` is a folder with <year>/<Scene>/ holding the files of SOURCES below
(the left view, its disparity map and, where the set has one, dmin.txt), and
sources.json, which records where each file came from and when. Per scene this
writes to demos/data/scenes/ (or --out):

  <id>_signal.png  8-bit grey, rint(255 g), g the relative brightness (3.9, step 2)
  <id>_depth.png   16-bit grey, 1 + rint(65534 rel), rel the depth over its whole
                   range, 0 the nearest point; no pixel is 0 (no missing value).
                   The range from the 0.5th to the 99.5th percentile (3.9, step 5)
                   is taken by whoever reads the file, as for an uploaded depth map
  <id>_view.jpg    colour, 256 x 256, for display only
  scenes.json      the files with bytes and sha256, and the provenance

DEPTH FROM DISPARITY. 2005 and 2006 sets, from their pages: focal length 3740
pixels, baseline 160 mm, "add the value in dmin.txt to each disparity value".
The disparity file of the half-size images holds full-size disparities (the
page: divide by 2 for half-size pixels; the files' values are the same at the
three sizes, and so is dmin.txt), so in full-size pixels
    depth = 3740 * 160 mm / (intensity + dmin).
2003 sets: the page gives disparity = intensity / 4 and no focal length,
baseline or offset, so depth is known up to a factor, 1 / disparity. The
relative depth is (d - d_min) / (d_max - d_min): the factor cancels. An offset
would not cancel; the page mentions none. Intensity 0 is "unknown" in all sets.

After building, run `python3 tools/scene_model.py --fixtures`: the thirteenth
gate samples every shipped scene and must know its cube.

--check needs numpy only; building needs Pillow.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import scene_model as sm  # noqa: E402

OUT = sm.SCENES_DIR
SHIPPED = ("reindeer", "art", "moebius", "teddy")
VERSION = 1
PAGE = "https://vision.middlebury.edu/stereo/data/"
CREDIT = {
    2003: "Scene from the Middlebury stereo datasets (Scharstein and Szeliski, CVPR 2003).",
    2005: "Scene from the Middlebury stereo datasets (Scharstein and Pal, CVPR 2007).",
    2006: "Scene from the Middlebury stereo datasets (Scharstein and Pal, CVPR 2007).",
}
CITE = {
    2003: "D. Scharstein and R. Szeliski. High-accuracy stereo depth maps using structured light. CVPR 2003, volume 1, pages 195-202.",
    2005: "D. Scharstein and C. Pal. Learning conditional random fields for stereo. CVPR 2007. (The page also offers: H. Hirschmueller "
          "and D. Scharstein. Evaluation of cost functions for stereo matching. CVPR 2007.)",
}
CITE[2006] = CITE[2005]
TERMS = ("The datasets page grants permission to use and publish all its images and disparity maps, and requests a citation of the "
         "paper of the set used.")
# id: (year, the set's name, display name)
SCENES = {
    "reindeer": (2005, "Reindeer", "Reindeer"), "art": (2005, "Art", "Art"),
    "cones": (2003, "cones", "Cones"), "teddy": (2003, "teddy", "Teddy"),
    "books": (2005, "Books", "Books"), "dolls": (2005, "Dolls", "Dolls"),
    "laundry": (2005, "Laundry", "Laundry"), "moebius": (2005, "Moebius", "Moebius"),
    "aloe": (2006, "Aloe", "Aloe"), "baby1": (2006, "Baby1", "Baby"), "bowling2": (2006, "Bowling2", "Bowling"),
    "flowerpots": (2006, "Flowerpots", "Flowerpots"), "midd1": (2006, "Midd1", "Middlebury"), "rocks1": (2006, "Rocks1", "Rocks"),
}
FOCAL_PX, BASELINE_MM = 3740, 160
MAX_SCENE, MAX_FOLDER = 60_000, 300_000


def names(year: int) -> tuple[str, str]:
    return ("im2.png", "disp2.png") if year == 2003 else ("view1.png", "disp1.png")


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def build_scene(sid: str, sources: Path, record: dict, out: Path) -> dict:
    import io
    import numpy as np
    from PIL import Image
    year, sset, name = SCENES[sid]
    view, disp = names(year)
    used = [view, disp] + ([] if year == 2003 else ["dmin.txt"])
    src = {}
    for f in used:
        key = f"{year}/{sset}/{f}"
        b = (sources / key).read_bytes()
        if sha256(b) != record[key]["sha256"]:
            sys.exit(f"FAIL: {key} is not the file sources.json records")
        src[f] = b
    img = np.array(Image.open(io.BytesIO(src[view])).convert("RGB"))
    dim = Image.open(io.BytesIO(src[disp]))
    if dim.mode != "L" or dim.size != img.shape[1::-1]:
        sys.exit(f"FAIL: {sid}: the disparity map is {dim.mode} {dim.size}, the view {img.shape}")
    dis = np.array(dim)
    h, w = dis.shape
    side = min(w, h)
    x0, y0 = (w - side) // 2, (h - side) // 2
    img, dis = img[y0:y0 + side, x0:x0 + side], dis[y0:y0 + side, x0:x0 + side]
    if year == 2003:
        dmin = None
        formula = "depth = 1 / (intensity / 4), up to a constant factor, which cancels in the relative depth; intensity 0 is unknown"
        consts = {"disparity_scale": 4, "focal_length_px": None, "baseline_mm": None, "dmin": None,
                  "note": "the page of the 2003 sets gives no focal length, baseline or offset; no offset is assumed"}

        def depth(v):
            return 1.0 / (v / 4)
    else:
        dmin = int(src["dmin.txt"].decode().split()[0])
        formula = "depth_mm = 3740 * 160 / (intensity + dmin), disparities in full-size pixels; intensity 0 is unknown"
        consts = {"disparity_scale": 1, "focal_length_px": FOCAL_PX, "baseline_mm": BASELINE_MM, "dmin": dmin,
                  "note": "half-size images; the intensities and dmin are the full-size ones"}

        def depth(v):
            return FOCAL_PX * BASELINE_MM / (v + dmin)
    # the scene rule of 3.9
    W, H = sm.fit_size(side, side)
    g = sm.relative_signal(sm.resample_area([sm.luma(*px) for px in img.reshape(-1, 3).tolist()], side, side, W, H))
    d = [depth(v) if v else math.nan for v in dis.ravel().tolist()]
    d, filled = sm.fill_depth(sm.resample_nearest(d, side, side, W, H), W, H)
    lo, hi = min(d), max(d)
    rel = [(v - lo) / (hi - lo) for v in d]                            # the whole range; step 5 is the reader's
    sig = [sm.rint(255 * v) for v in g]
    dep = [1 + sm.rint(65534 * v) for v in rel]
    buf = io.BytesIO()
    Image.fromarray(img).resize((256, 256), Image.LANCZOS).save(buf, "JPEG", quality=85, optimize=True)
    files = {"signal": (sm.encode_grey_png(sig, W, H, 8), {"bit_depth": 8}),
             "depth": (sm.encode_grey_png(dep, W, H, 16), {"bit_depth": 16}),
             "view": (buf.getvalue(), {"width": 256, "height": 256})}
    entry = {"id": sid, "name": name, "W": W, "H": H, "files": {}}
    for k, (b, extra) in files.items():
        f = f"{sid}_{k}.{'jpg' if k == 'view' else 'png'}"
        (out / f).write_bytes(b)
        entry["files"][k] = {"file": f, "bytes": len(b), "sha256": sha256(b), **extra}
    entry.update({
        "credit": CREDIT[year], "cite": CITE[year], "dataset": f"Middlebury stereo datasets, {year}", "year": year,
        "dataset_page": f"{PAGE}scenes{year}/",
        "sources": [{"url": record[f"{year}/{sset}/{f}"]["url"], "bytes": len(src[f]), "sha256": sha256(src[f]),
                     "retrieved_utc": record[f"{year}/{sset}/{f}"]["retrieved_utc"]} for f in used],
        "crop": {"x": x0, "y": y0, "width": side, "height": side, "of": [w, h]},
        "depth_constants": consts, "depth_formula": formula,
        "filled_share": round(filled / (W * H), 4)})
    return entry


def build(sources: Path, ids, out: Path) -> int:
    record = json.loads((sources / "sources.json").read_text(encoding="utf-8"))["files"]
    tmp = Path(tempfile.mkdtemp(prefix="scenes_"))                    # outside OneDrive; each file is copied in once
    try:
        scenes = [build_scene(i, sources, record, tmp) for i in ids]
        doc = {"version": VERSION, "made_by": "tools/build_scene_examples.py", "terms": TERMS, "terms_url": PAGE,
               "signal": "8-bit grey: signal relative to the brightest pixel, value / largest value",
               "depth": "16-bit grey, 1 to 65535: relative depth, 1 the nearest point, 65535 the farthest", "scenes": scenes}
        (tmp / "scenes.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        out.mkdir(parents=True, exist_ok=True)
        for f in sorted(tmp.iterdir()):
            shutil.copyfile(f, out / f.name)
            if sha256((out / f.name).read_bytes()) != sha256(f.read_bytes()):
                sys.exit(f"FAIL: {f.name} changed in the copy")
    finally:
        shutil.rmtree(tmp)
    stale = {p.name for p in out.iterdir()} - {f["file"] for s in scenes for f in s["files"].values()} - {"scenes.json"}
    if stale:
        print("  note: not part of this set, remove by hand:", ", ".join(sorted(stale)))
    for s in scenes:
        b = {k: v["bytes"] for k, v in s["files"].items()}
        print(f"  {s['id']:<11} {s['W']} x {s['H']}  signal {b['signal']:>6,}  depth {b['depth']:>6,}  view {b['view']:>6,}  "
              f"total {sum(b.values()):>6,} bytes, filled {100 * s['filled_share']:.1f} %")
    return check(out)


def check(folder: Path) -> int:
    bad: list[str] = []
    print(f"Example scenes (tools/build_scene_examples.py --check): {folder.name}/")
    try:
        doc = json.loads((folder / "scenes.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"FAIL: scenes.json: {e}")
        return 1
    if doc.get("version") != VERSION or not doc.get("scenes"):
        bad.append("scenes.json: another version, or no scenes")
    if doc.get("terms") != TERMS or doc.get("terms_url") != PAGE:
        bad.append("scenes.json: the terms of use or their address are not the recorded ones")
    if any(s in json.dumps(doc) for s in ("/home/", "file://", ":\\\\")):
        bad.append("scenes.json holds a path of a workstation")
    named, ids, folder_bytes = {"scenes.json"}, [], (folder / "scenes.json").stat().st_size
    for s in doc.get("scenes", []):
        sid, n = s.get("id", "?"), 0
        ids.append(sid)
        for k in ("signal", "depth", "view"):
            f = s.get("files", {}).get(k)
            if not f:
                bad.append(f"{sid}: no {k} file")
                continue
            named.add(f["file"])
            p = folder / f["file"]
            if not p.is_file():
                bad.append(f"{f['file']}: missing")
                continue
            b = p.read_bytes()
            n += len(b)
            if len(b) != f["bytes"]:
                bad.append(f"{f['file']}: {len(b)} bytes, scenes.json says {f['bytes']}")
            if sha256(b) != f["sha256"]:
                bad.append(f"{f['file']}: sha256 differs from scenes.json")
            if k == "view":
                if b[:2] != b"\xff\xd8" or b[-2:] != b"\xff\xd9":
                    bad.append(f"{f['file']}: not a whole JPEG file")
                continue
            try:
                png = sm.decode_grey_png(b)
            except sm.Refused as e:
                bad.append(f"{f['file']}: refused by the reader ({e})")
                continue
            if (png["width"], png["height"]) != (s["W"], s["H"]) or max(s["W"], s["H"]) != sm.LONG_SIDE:
                bad.append(f"{f['file']}: {png['width']} x {png['height']}, expected {s['W']} x {s['H']} with a long side of {sm.LONG_SIDE}")
            if png["bit_depth"] != f["bit_depth"] or png["bit_depth"] != (8 if k == "signal" else 16):
                bad.append(f"{f['file']}: {png['bit_depth']} bits")
            lo, hi = min(png["samples"]), max(png["samples"])
            if k == "signal" and hi != 255:
                bad.append(f"{f['file']}: the largest signal value is {hi}, not 255")
            if k == "depth" and (lo, hi) != (1, 65535):
                bad.append(f"{f['file']}: depth values {lo} to {hi}, expected 1 to 65535")
        folder_bytes += n
        if n > MAX_SCENE:
            bad.append(f"{sid}: {n:,} bytes, the budget is {MAX_SCENE:,}")
        year = s.get("year")
        if year not in CREDIT or s.get("credit") != CREDIT[year] or s.get("cite") != CITE[year]:
            bad.append(f"{sid}: the credit line or the citation is not the one for its set")
        src = s.get("sources", [])
        if len(src) != (2 if year == 2003 else 3) or not all(
                x.get("url", "").startswith(f"{PAGE}scenes{year}/") and len(x.get("sha256", "")) == 64 and x.get("bytes") for x in src):
            bad.append(f"{sid}: source URLs, byte counts or sha256 missing")
        if not s.get("depth_formula") or not s.get("depth_constants") or not s.get("crop") or "filled_share" not in s:
            bad.append(f"{sid}: formula, constants, crop or filled share missing")
        print(f"  {sid}: {s.get('W')} x {s.get('H')}, {n:,} bytes, {s.get('dataset')}")
    if len(set(ids)) != len(ids):
        bad.append("two scenes share an id")
    extra = sorted(p.name for p in folder.iterdir() if p.name not in named)
    if extra:
        bad.append("files scenes.json does not name: " + ", ".join(extra))
    if folder_bytes > MAX_FOLDER and folder == OUT:
        bad.append(f"the folder is {folder_bytes:,} bytes, the budget is {MAX_FOLDER:,}")
    for b in bad:
        print("FAIL: " + b)
    if not bad:
        print(f"PASS: {len(ids)} scenes, {folder_bytes:,} bytes (budget {MAX_FOLDER:,})")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="check the shipped files; writes nothing")
    ap.add_argument("--sources", type=Path, help="folder with the downloaded files and sources.json")
    ap.add_argument("--only", nargs="+", choices=list(SCENES), default=list(SHIPPED), help=f"scenes to build (default: {' '.join(SHIPPED)})")
    ap.add_argument("--out", type=Path, default=OUT, help="another output folder, for candidates")
    a = ap.parse_args()
    if a.check:
        return check(a.out)
    if not a.sources:
        ap.error("--sources is needed to build")
    return build(a.sources, a.only, a.out)


if __name__ == "__main__":
    sys.exit(main())
