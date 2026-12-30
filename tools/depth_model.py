#!/usr/bin/env python3
"""Depth from one image, the site's part of the rule: the one definition (stage SS-D2).

    python3 tools/depth_model.py --fixtures                  # write tools/fixtures/depth_parity.json
    python3 tools/depth_model.py --views MIDDLEBURY_DIR      # first: the two views as raw RGB (needs Pillow)
    python3 tools/depth_model.py --reference MODEL.onnx      # first: the float32 reference outputs (needs onnxruntime)

WEBSITE_BUILD_STATUS.md 3.10 in Python. The depth-estimation model itself
(Depth Anything V2 Small, demos/depth/) is not part of MaRS and not in here.
Here is what the site does before and after it:

  * the size of the model's input for an image of w0 x h0, or None when no
    estimate is offered;
  * the image -> the input tensor, float32 [1, 3, h, w];
  * the model's output q (larger is nearer) -> rho, depth and delay on the
    scene's W x H.

demos/js/depth-model.js mirrors this file, and tools/check_depth.js (the
fifteenth gate) makes it reproduce the fixtures written here BIT FOR BIT, so
the order of the floating-point operations is part of the rule. The box
filter, the nearest-neighbour step and the percentile range are scene_model's:
this file imports it and changes nothing in it.

Everything is float64 except the tensor and the model's output. numpy only.
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import scene_model as sm  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
FIXTURES = REPO / "tools" / "fixtures" / "depth_parity.json"
FILES = REPO / "tools" / "fixtures" / "depth"

LONG_INPUT = 322                      # the input's long side, pixels
PATCH = 14                            # both sides are multiples of the model's patch
MIN_LONG, MIN_SHORT = 210, 98         # no estimate if the input would be smaller: see input_size
MEAN = (0.485, 0.456, 0.406)          # red, green, blue
STD = (0.229, 0.224, 0.225)


class NotFinite(ValueError):
    """The model's output holds a value that is not a finite number."""


def input_size(w0: int, h0: int) -> tuple[int, int] | None:
    """(w, h) of the model's input for an image of w0 x h0; None: no estimate.

    Nothing is enlarged: a side that rounds to more than the image has goes
    down to the multiple of 14 below it. An input with a long side below
    MIN_LONG or a short side below MIN_SHORT gets no estimate: there the model
    often orders near and far wrongly, and sometimes the wrong way round
    (measured in stage SS-D2: build_instructions/review/SSD2/small_images.txt).
    So a small image gets none, and neither does a very long and narrow one.
    """
    s = min(LONG_INPUT, max(w0, h0)) / max(w0, h0)

    def side(n):
        m = PATCH * max(2, sm.rint(n * s / PATCH))
        return PATCH * (n // PATCH) if m > n else m
    w, h = side(w0), side(h0)
    return (w, h) if max(w, h) >= MIN_LONG and min(w, h) >= MIN_SHORT else None


def input_tensor(img: np.ndarray) -> np.ndarray:
    """uint8 [h0, w0, 3 or 4] -> float32 [1, 3, h, w]. A fourth channel is ignored."""
    h0, w0 = img.shape[:2]
    size = input_size(w0, h0)
    if size is None:
        raise ValueError(f"no estimate for an image of {w0} x {h0}")
    w, h = size
    out = np.empty((1, 3, h, w), np.float32)
    for c in range(3):
        v = sm.resample_area_np(img[:, :, c].astype(np.float64), w, h)
        out[0, c] = ((v / 255 - MEAN[c]) / STD[c]).astype(np.float32)
    return out


def relative_nearness(q: np.ndarray, W: int, H: int) -> dict:
    """Model output [h, w] -> {'rho', 'lo', 'hi', 'below', 'above'}: rho runs
    from 0 to 1 and 1 is the nearest; 0.5 everywhere if the range is empty."""
    q = np.asarray(q)
    if not np.isfinite(q).all():
        raise NotFinite("the model's output holds a value that is not a number")
    h, w = q.shape
    # + 0.0 turns -0 into 0, which Python and JavaScript sort differently
    d = [v + 0.0 for v in sm.resample_nearest(q.astype(np.float64).ravel().tolist(), w, h, W, H)]
    r = sm.relative_depth(d)
    return {"rho": r["rel"], "lo": r["lo"], "hi": r["hi"], "below": r["below"], "above": r["above"]}


def place(rho, near: float, far: float) -> tuple[list[float], list[float]]:
    """(depth in m, delay in ns): linear in inverse depth, rho = 1 at `near`, rho = 0 at `far`."""
    a, b = 1 / far, (1 / near) - (1 / far)
    depth = [1 / (a + r * b) for r in rho]
    return depth, [(2 * z) / sm.C_M_PER_NS for z in depth]


def depth_from_output(q: np.ndarray, W: int, H: int, near: float, far: float) -> dict:
    r = relative_nearness(q, W, H)
    depth, tau = place(r["rho"], near, far)
    return {**r, "depth": depth, "tau": tau}


# --------------------------------------------------------------------------
# the fixtures
# --------------------------------------------------------------------------
VIEWS = {
    "reindeer": {"w": 671, "h": 555, "file": "2005/Reindeer/view1.png",
                 "png_sha256": "5ea5e4a8d8a75973d4d2159866c94f2e22580b70e280a801381d1389afea5d09",
                 "url": "https://vision.middlebury.edu/stereo/data/scenes2005/HalfSize/Reindeer/Illum1/Exp1/view1.png",
                 "cite": "D. Scharstein and C. Pal. Learning conditional random fields for stereo. CVPR 2007."},
    "teddy": {"w": 450, "h": 375, "file": "2003/teddy/im2.png",
              "png_sha256": "092142723fd63f1f4867daaf66d85e8228a4fe2c704becd0091b7b599e618f00",
              "url": "https://vision.middlebury.edu/stereo/data/scenes2003/newdata/teddy/im2.png",
              "cite": "D. Scharstein and R. Szeliski. High-accuracy stereo depth maps using structured light. CVPR 2003, "
                      "volume 1, pages 195-202."},
}
NEAR, FAR = 3.2, 11.8


def sha(b) -> str:
    return hashlib.sha256(b if isinstance(b, bytes) else np.ascontiguousarray(b).tobytes()).hexdigest()


def view(name: str) -> np.ndarray:
    v = VIEWS[name]
    return np.frombuffer((FILES / f"{name}.rgb").read_bytes(), np.uint8).reshape(v["h"], v["w"], 3)


def write_views(src: Path) -> None:
    from PIL import Image
    FILES.mkdir(parents=True, exist_ok=True)
    src_info = {"terms": "The datasets page grants permission to use and publish all its images and disparity maps, and requests a "
                         "citation of the paper of the set used.",
                "terms_url": "https://vision.middlebury.edu/stereo/data/", "views": {}}
    for name, v in VIEWS.items():
        b = (src / v["file"]).read_bytes()
        if sha(b) != v["png_sha256"]:
            raise SystemExit(f"FAIL: {v['file']} has another sha256")
        im = Image.open(src / v["file"])
        if im.mode != "RGB" or im.size != (v["w"], v["h"]):
            raise SystemExit(f"FAIL: {v['file']} is {im.mode} {im.size}")
        raw = np.asarray(im).tobytes()
        (FILES / f"{name}.rgb").write_bytes(raw)
        src_info["views"][name] = {"file": f"{name}.rgb", "format": "8-bit RGB, rows from the top, no header", "width": v["w"], "height": v["h"],
                                   "sha256": sha(raw), "from": v["url"], "png_sha256": v["png_sha256"], "cite": v["cite"]}
        print(f"  {name}.rgb: {len(raw):,} bytes")
    src_info["outputs"] = {
        "*_v16s.f32": "the output of demos/depth/model_v16s.onnx for that view: float32, 266 rows of 322, written by "
                      "`node tools/check_depth.js --write-outputs`",
        "*_float32.f32": "the same from the float32 model.onnx (manifest.json, model.source), written by "
                         "`python3 tools/depth_model.py --reference MODEL.onnx` with onnxruntime 1.31.1 on one thread"}
    (FILES / "SOURCES.json").write_text(json.dumps(src_info, indent=1) + "\n", encoding="utf-8")


def write_reference(model: Path) -> None:
    import onnxruntime as ort
    o = ort.SessionOptions()
    o.intra_op_num_threads = o.inter_op_num_threads = 1
    s = ort.InferenceSession(str(model), o, providers=["CPUExecutionProvider"])
    for name in VIEWS:
        q = s.run(None, {s.get_inputs()[0].name: input_tensor(view(name))})[0][0]
        (FILES / f"{name}_float32.f32").write_bytes(q.astype("<f4").tobytes())
        print(f"  {name}_float32.f32: {q.shape}, onnxruntime {ort.__version__}, sha256 {sha(q)}")


def made_image(c: dict) -> np.ndarray:
    """uint8 [h, w, 4] from scene_model's 32-bit pixels: R, G, B and a varying alpha."""
    p = sm.made_pixels(c["w"], c["h"], c["seed"], c["block"])
    return np.stack([(p >> s & 255).astype(np.uint8) for s in (0, 8, 16, 24)], axis=2)


def made_output(c: dict) -> np.ndarray:
    """float32 [h, w] in place of a model output. levels 0: 24-bit noise; 1: flat; n: n levels, so with
    ties. `set` puts single values in: [index, value]; "nan", "inf", "-inf" and "-0" stand for themselves."""
    p = sm.made_pixels(c["w"], c["h"], c["seed"], 1).astype(np.float64)
    n = c["levels"]
    q = np.floor(p / 256) / 2 ** 24 * 12 if n == 0 else np.floor(p / 2 ** 32 * n) * 0.75 + (3.1 if n == 1 else 0)
    q = q.astype(np.float32).ravel()
    for i, step, count, v in c.get("set", []):
        q[i:i + step * count:step] = float(v)
    return q.reshape(c["h"], c["w"])


SIZES = [
    (671, 555), (450, 375), (555, 671), (375, 450), (4032, 3024), (3024, 4032), (8064, 6048), (1920, 1080), (640, 480), (322, 322),
    (323, 323), (321, 321), (1000, 1000), (500, 333), (333, 500),
    (2000, 130), (130, 2000), (3000, 188), (5000, 28), (28, 5000), (1000, 63), (600, 30), (112, 112), (112, 28), (28, 112),     # none
    (210, 210), (209, 209), (210, 98), (98, 210), (209, 98), (98, 209), (210, 97), (97, 210), (211, 99), (218, 101), (215, 180),  # the limits
    (1000, 283), (1000, 282), (283, 1000), (282, 1000), (3220, 910), (3220, 909), (4000, 200), (200, 4000),        # and for a large image
    (1, 1), (13, 400), (400, 13),
    (315, 315), (317, 300), (300, 317), (120, 120), (300, 120), (120, 300), (119, 119), (287, 119), (133, 125), (322, 125), (324, 325),
    (329, 34), (34, 329), (35, 322), (322, 35), (322, 49), (49, 322), (238, 239),                    # a rounded side would exceed its own; halves
]
IMAGES = [
    {"name": "landscape noise, no whole ratio", "w": 701, "h": 397, "seed": 501, "block": 1},
    {"name": "portrait noise, no whole ratio", "w": 397, "h": 701, "seed": 502, "block": 1},
    {"name": "blocks, 1600 x 1200", "w": 1600, "h": 1200, "seed": 503, "block": 23},
    {"name": "smaller than the input, 250 x 190", "w": 250, "h": 190, "seed": 504, "block": 3},
    {"name": "portrait, both sides rounded down, 120 x 300", "w": 120, "h": 300, "seed": 505, "block": 1},
    {"name": "exactly the input, 322 x 266", "w": 322, "h": 266, "seed": 506, "block": 1},
    {"name": "at both limits, 210 x 98", "w": 210, "h": 98, "seed": 507, "block": 1},
    {"name": "at both limits, 98 x 210", "w": 98, "h": 210, "seed": 508, "block": 1},
    {"name": "as long and narrow as it gets, 1000 x 283", "w": 1000, "h": 283, "seed": 509, "block": 4},
    {"name": "black", "w": 280, "h": 210, "seed": 510, "block": 0},
]
OUTPUTS = [
    {"name": "noise, landscape", "of": [701, 397], "seed": 601, "levels": 0},
    {"name": "noise, portrait", "of": [397, 701], "seed": 602, "levels": 0},
    {"name": "noise, the widest range", "of": [397, 701], "seed": 602, "levels": 0, "near": 1.5, "far": 13.4},
    {"name": "noise, nearest and farthest 0.5 m apart", "of": [701, 397], "seed": 601, "levels": 0, "near": 7.1, "far": 7.6},
    {"name": "the smallest scene", "of": [210, 98], "seed": 603, "levels": 0},
    {"name": "long and narrow", "of": [283, 1000], "seed": 604, "levels": 0},
    {"name": "flat", "of": [640, 480], "seed": 605, "levels": 1},
    {"name": "all zero", "of": [640, 480], "seed": 606, "levels": 1, "set": [[0, 1, 78000, 0]]},
    {"name": "ties at both percentiles", "of": [640, 480], "seed": 607, "levels": 5},
    {"name": "ties, two levels", "of": [480, 640], "seed": 608, "levels": 2},
    {"name": "stray values at both ends", "of": [512, 512], "seed": 609, "levels": 0, "set": [[11, 1999, 40, 900], [57, 1777, 40, -300]]},
    {"name": "the two percentiles equal, with strays", "of": [512, 512], "seed": 610, "levels": 1, "set": [[11, 9973, 9, 900], [57, 9967, 9, -300]]},
    {"name": "0 and -0 mixed at the low end", "of": [512, 512], "seed": 611, "levels": 0, "set": [[0, 7, 9000, 0], [3, 14, 5000, "-0"]]},
]
FAILED = [
    {"name": "one value not a number, first", "of": [640, 480], "seed": 620, "levels": 0, "set": [[0, 1, 1, "nan"]]},
    {"name": "one value not a number, one the scene does not sample", "of": [640, 480], "seed": 620, "levels": 0, "set": [[323, 1, 1, "nan"]]},
    {"name": "one value infinite", "of": [640, 480], "seed": 620, "levels": 0, "set": [[40000, 1, 1, "inf"]]},
    {"name": "one value minus infinite", "of": [640, 480], "seed": 620, "levels": 0, "set": [[40000, 1, 1, "-inf"]]},
    {"name": "nothing but not-a-number", "of": [640, 480], "seed": 620, "levels": 1, "set": [[0, 1, 78000, "nan"]]},
]


def expect(q, W, H, near, far) -> dict:
    r = depth_from_output(q, W, H, near, far)
    f8 = lambda v: sha(np.asarray(v, dtype="<f8"))                                   # noqa: E731
    return {"lo": r["lo"], "hi": r["hi"], "below": r["below"], "above": r["above"],
            "rho_sha256": f8(r["rho"]), "depth_sha256": f8(r["depth"]), "tau_sha256": f8(r["tau"])}


def write_fixtures() -> None:
    fx: dict = {"version": 1, "made_by": "tools/depth_model.py --fixtures",
                "constants": {"long_side": LONG_INPUT, "patch": PATCH, "min_long": MIN_LONG, "min_short": MIN_SHORT, "mean": MEAN, "std": STD}}
    fx["files"] = [[p.name, p.stat().st_size, sha(p.read_bytes())] for p in sorted(FILES.iterdir()) if p.suffix in (".rgb", ".f32")]
    fx["sizes"] = [[w, h, input_size(w, h)] for w, h in SIZES]

    fx["tensors"] = []
    for name, v in VIEWS.items():
        x = input_tensor(view(name))
        fx["tensors"].append({"name": name, "file": f"{name}.rgb", "w": v["w"], "h": v["h"], "expect": [x.shape[3], x.shape[2], sha(x)]})
    for c in IMAGES:
        img = made_image(c)
        x = input_tensor(img)
        # the plain-Python filter gives the same values as its numpy form
        if c["w"] * c["h"] < 40000:
            p = sm.resample_area(img[:, :, 1].astype(np.float64).ravel().tolist(), c["w"], c["h"], x.shape[3], x.shape[2])
            y = np.array([(v / 255 - MEAN[1]) / STD[1] for v in p]).astype(np.float32)
            if y.tobytes() != x[0, 1].tobytes():
                raise AssertionError("resample_area_np differs from resample_area")
        fx["tensors"].append({**c, "expect": [x.shape[3], x.shape[2], sha(x)]})

    fx["outputs"] = []
    for name, v in VIEWS.items():
        w, h = input_size(v["w"], v["h"])
        W, H = sm.fit_size(v["w"], v["h"])
        for kind in ("v16s", "float32"):
            q = np.frombuffer((FILES / f"{name}_{kind}.f32").read_bytes(), "<f4").reshape(h, w)
            for near, far in ((NEAR, FAR), (1.5, 13.4), (4.0, 4.5)) if kind == "v16s" else ((NEAR, FAR),):
                fx["outputs"].append({"name": f"{name}, {kind}, {near} to {far} m", "file": f"{name}_{kind}.f32", "w": w, "h": h, "W": W, "H": H,
                                      "near": near, "far": far, "expect": expect(q, W, H, near, far)})
    for c in OUTPUTS + FAILED:
        w, h = input_size(*c["of"])
        W, H = sm.fit_size(*c["of"])
        c = {"near": NEAR, "far": FAR, **c, "w": w, "h": h, "W": W, "H": H}
        q = made_output(c)
        try:
            c["expect"] = expect(q, W, H, c["near"], c["far"])
        except NotFinite:
            c["expect"] = "not finite"
        fx["outputs"].append(c)
    if sum(c["expect"] == "not finite" for c in fx["outputs"]) != len(FAILED):
        raise AssertionError("the failed outputs are not the ones that should fail")

    lines = []
    for k, v in fx.items():
        if isinstance(v, list):
            lines.append(json.dumps(k) + ": [\n" + ",\n".join(json.dumps(x, separators=(",", ":"), allow_nan=False) for x in v) + "\n]")
        else:
            lines.append(json.dumps(k) + ": " + json.dumps(v))
    FIXTURES.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")
    print("  " + ", ".join(f"{k} {len(v)}" for k, v in fx.items() if isinstance(v, list)))
    print(f"  wrote {FIXTURES.relative_to(REPO)} ({FIXTURES.stat().st_size:,} bytes)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--views", type=Path, metavar="DIR", help="write the two Middlebury views as raw RGB; DIR holds the downloads")
    ap.add_argument("--reference", type=Path, metavar="MODEL.onnx", help="write the float32 reference outputs with onnxruntime")
    ap.add_argument("--fixtures", action="store_true", help="write the parity fixtures")
    a = ap.parse_args()
    if a.views:
        write_views(a.views)
    if a.reference:
        write_reference(a.reference)
    if a.fixtures:
        write_fixtures()
    if not (a.views or a.reference or a.fixtures):
        ap.print_help()
