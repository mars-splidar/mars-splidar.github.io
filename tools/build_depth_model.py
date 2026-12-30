#!/usr/bin/env python3
"""The files of demos/depth/: the model file, and the manifest (stage SS-D2).

    python3 tools/build_depth_model.py --check MODEL.onnx            # rebuild in memory, compare with the manifest
    python3 tools/build_depth_model.py MODEL.onnx --out V16S.onnx    # rebuild into a file
    python3 tools/build_depth_model.py --manifest                    # write demos/depth/manifest.json from the files there

MODEL.onnx is onnx/model.onnx of onnx-community/depth-anything-v2-small at the
commit named in SOURCE (99 MB; not in this repository). The model file of the
site, V16S, is that file with every float32 initializer of 256 values or more
stored as float16, followed by a Cast back to float32. Nothing else changes:
the graph computes in float32.

The first two need `onnx` (1.24.0 gave the shipped bytes). This is not a gate:
tools/check_depth.js, the fifteenth gate, needs neither this tool nor `onnx`.
--manifest needs numpy only.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

VERSION = 1                       # of this tool; in the manifest
REPO = Path(__file__).resolve().parent.parent
DEPTH = REPO / "demos" / "depth"
MIN_VALUES = 256                  # smaller initializers stay float32

SOURCE = {
    "repository": "https://huggingface.co/onnx-community/depth-anything-v2-small",
    "commit": "4472b7362082ad9968fee890ca0f1e5aca36b93d",
    "url": "https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/4472b7362082ad9968fee890ca0f1e5aca36b93d/onnx/model.onnx",
    "bytes": 99060839,
    "sha256": "afb6a5c28f3b6bf1618c6e43f02073ef9dfdc70e937502d51603e57b0a1df10c",
}
RUNTIME = {
    "package": "onnxruntime-web",
    "version": "1.31.1",
    "build": "CPU only (WebAssembly), used with one thread",
    "tarball": "https://registry.npmjs.org/onnxruntime-web/-/onnxruntime-web-1.31.1.tgz",
    "tarball_sha256": "bdccdb9fbb9ab537247c0c734e9b1d2b1b338b4f2a09faa58f0dc1cfa27c312c",
    "repository": "https://github.com/microsoft/onnxruntime",
    "tag": "v1.31.1",
    "tag_commit": "6af1a932e2286d5c58166085d24c68783033edee",
    "license": "MIT",
}
# role -> file. The four with a role other than text are what a visitor fetches, in this order.
FETCHED = [("runtime-js", "ort.wasm.min.mjs"), ("runtime-glue", "ort-wasm-simd-threaded.mjs"),
           ("runtime-wasm", "ort-wasm-simd-threaded.wasm"), ("model", "model_v16s.onnx")]
TEXTS = ["NOTICE.md", "licences/Apache-2.0.txt", "licences/onnxruntime-LICENSE.txt", "licences/onnxruntime-ThirdPartyNotices.txt"]


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def build(source: bytes) -> tuple[bytes, int, float]:
    """(V16S, how many initializers were stored as float16, the largest change of a weight)."""
    import numpy as np
    import onnx
    from onnx import TensorProto, helper, numpy_helper
    if sha(source) != SOURCE["sha256"]:
        raise SystemExit(f"FAIL: the source has sha256 {sha(source)}, expected {SOURCE['sha256']}")
    m = onnx.load_from_string(source)
    g, casts, worst = m.graph, [], 0.0
    for t in g.initializer:
        if t.data_type != TensorProto.FLOAT:
            continue
        a = numpy_helper.to_array(t)
        if a.size < MIN_VALUES:
            continue
        h = a.astype(np.float16)
        if not np.isfinite(h).all():
            raise SystemExit(f"FAIL: {t.name} does not fit float16")
        worst = max(worst, float(np.abs(h.astype(np.float32) - a).max()))
        casts.append(helper.make_node("Cast", [t.name + "_f16"], [t.name], name=t.name + "_to_f32", to=TensorProto.FLOAT))
        t.CopyFrom(numpy_helper.from_array(h, t.name + "_f16"))
    nodes = list(g.node)
    del g.node[:]
    g.node.extend(casts + nodes)
    # These two strings are part of the file, so of its sha256: they stay as stage SS-D1 wrote them.
    m.producer_name = "MaRS project page, stage SS-D1"
    m.doc_string = ("Depth Anything V2 Small (Apache 2.0), modified: weights stored as float16 with a Cast to float32; "
                    "from onnx-community/depth-anything-v2-small@4472b736 onnx/model.onnx")
    onnx.checker.check_model(m)
    return m.SerializeToString(), len(casts), worst


def write_manifest() -> None:
    import depth_model as dm

    def entry(role, name):
        b = (DEPTH / name).read_bytes()
        return {"role": role, "path": name, "bytes": len(b), "sha256": sha(b)}
    files = [entry(r, n) for r, n in FETCHED]
    man = {
        "version": 1,
        "made_by": "tools/build_depth_model.py --manifest",
        "fetched_bytes": sum(f["bytes"] for f in files),
        "fetched": files,
        "texts": [entry("text", n) for n in TEXTS],
        "input": {"long_side": dm.LONG_INPUT, "patch": dm.PATCH, "min_long": dm.MIN_LONG, "min_short": dm.MIN_SHORT,
                  "mean": list(dm.MEAN), "std": list(dm.STD)},
        "model": {
            "name": "Depth Anything V2 Small",
            "authors": "Lihe Yang, Bingyi Kang, Zilong Huang, Zhen Zhao, Xiaogang Xu, Jiashi Feng, Hengshuang Zhao",
            "paper": "Depth Anything V2. NeurIPS 2024. arXiv:2406.09414",
            "makers_repository": "https://github.com/DepthAnything/Depth-Anything-V2",
            "license": "Apache-2.0",
            "source": SOURCE,
            "change": f"The float32 initializers of {MIN_VALUES} values or more (208 of 334) are stored as float16, each followed by a "
                      "Cast to float32. The arithmetic stays float32.",
            "built_with": {"tool": "tools/build_depth_model.py", "tool_version": VERSION, "onnx": "1.24.0", "numpy": "2.6.0"},
            "rebuilt": "tools/build_depth_model.py gives the shipped bytes again",
        },
        "runtime": RUNTIME,
    }
    (DEPTH / "manifest.json").write_text(json.dumps(man, indent=1, ensure_ascii=True) + "\n", encoding="utf-8")
    print(f"wrote demos/depth/manifest.json: {len(files)} fetched files, {man['fetched_bytes']:,} bytes, and {len(TEXTS)} texts")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("source", nargs="?", type=Path, help="onnx/model.onnx of the source repository")
    ap.add_argument("--out", type=Path, help="write the rebuilt model file here")
    ap.add_argument("--check", type=Path, metavar="MODEL.onnx", help="rebuild in memory and compare with the manifest")
    ap.add_argument("--manifest", action="store_true", help="write demos/depth/manifest.json from the files in that folder")
    a = ap.parse_args()
    if a.manifest:
        write_manifest()
        return 0
    src = a.check or a.source
    if src is None or (a.check is None and a.out is None):
        ap.error("give --manifest, --check MODEL.onnx, or MODEL.onnx --out FILE")
    import numpy
    import onnx
    b, n, worst = build(src.read_bytes())
    print(f"onnx {onnx.__version__}, numpy {numpy.__version__}: {n} initializers stored as float16, largest change of a weight {worst:.3g}")
    print(f"rebuilt: {len(b):,} bytes, sha256 {sha(b)}")
    if a.out and not a.check:
        a.out.write_bytes(b)
        print(f"wrote {a.out}")
        return 0
    man = json.loads((DEPTH / "manifest.json").read_text(encoding="utf-8"))
    want = next(f for f in man["fetched"] if f["role"] == "model")
    same = len(b) == want["bytes"] and sha(b) == want["sha256"]
    print(f"manifest: {want['bytes']:,} bytes, sha256 {want['sha256']}")
    print("PASS: the rebuilt file is the shipped file, byte for byte" if same else "FAIL: the rebuilt file differs from the shipped file")
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
