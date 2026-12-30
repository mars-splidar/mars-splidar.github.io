# What is in this folder, and whose it is

The files in this folder were made by others and are redistributed under their
licences. They are not part of MaRS. `manifest.json` lists every file with its
size and sha256.

## The depth-estimation model: `model_v16s.onnx`

- **Name:** Depth Anything V2 Small.
- **Made by:** Lihe Yang, Bingyi Kang, Zilong Huang, Zhen Zhao, Xiaogang Xu,
  Jiashi Feng and Hengshuang Zhao.
- **Paper:** *Depth Anything V2*, NeurIPS 2024, arXiv:2406.09414.
- **Source:** <https://github.com/DepthAnything/Depth-Anything-V2>, weights at
  <https://huggingface.co/depth-anything/Depth-Anything-V2-Small>.
- **Licence:** Apache License 2.0, `licences/Apache-2.0.txt`. The makers'
  repository has no NOTICE file.

**This is a modified file.** It was changed twice:

1. The onnx-community repository exported the makers' weights to the ONNX
   format: `onnx/model.onnx` of
   <https://huggingface.co/onnx-community/depth-anything-v2-small> at commit
   `4472b7362082ad9968fee890ca0f1e5aca36b93d` (sha256
   `afb6a5c28f3b6bf1618c6e43f02073ef9dfdc70e937502d51603e57b0a1df10c`), under
   the Apache License 2.0.
2. The MaRS project page changed that file on 2026-12-29: the 208 weight arrays
   of 256 values or more are stored as 16-bit floating-point numbers, each
   followed by a conversion back to 32 bits. The arithmetic stays 32-bit.
   `tools/build_depth_model.py` in this repository makes the file.

## The runtime: `ort.wasm.min.mjs`, `ort-wasm-simd-threaded.mjs`, `ort-wasm-simd-threaded.wasm`

- **Name:** ONNX Runtime Web, version 1.31.1, the build for the CPU.
- **Made by:** Microsoft Corporation and contributors.
- **Source:** the npm package `onnxruntime-web` 1.31.1, folder `dist/`,
  unchanged. The code is <https://github.com/microsoft/onnxruntime> at tag
  `v1.31.1`.
- **Licence:** MIT, `licences/onnxruntime-LICENSE.txt`. The notices for the
  third-party code in the runtime are in
  `licences/onnxruntime-ThirdPartyNotices.txt`. Both texts are from the tag
  `v1.31.1`.
