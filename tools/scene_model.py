#!/usr/bin/env python3
"""The rules of the demo lab's Scene simulator: the one definition (stage SS-A).

    python3 tools/scene_model.py              # reproduce the planning test vectors
    python3 tools/scene_model.py --fixtures   # write tools/fixtures/scene_parity.json
                                              # and tools/fixtures/scene/*.png

WEBSITE_BUILD_STATUS.md 3.9 in Python. Three things are defined here:

  * the scene rule: an image and a depth map -> a signal map and a delay map;
  * the reader for grey PNG files with 8 or 16 bits (and a small writer, for
    the fixtures and the example scenes);
  * the sampling rule: the two maps, a lookup table, B, N and a seed -> a
    histogram cube of uint16.

demos/js/scene-model.js mirrors this file. tools/check_scene_sampler.js (the
thirteenth gate) makes it reproduce the fixtures written here BIT FOR BIT, so
the order of the floating-point operations below is part of the rule:

  * plain Python floats and integers on every path that feeds a draw; numpy
    only holds arrays. Sums run left to right from their first term. No numpy
    sum, dot or @ (they may reorder);
  * a Lagrange weight starts at 1 and takes (x - g_m) / (g_k - g_m), m
    ascending, the division first;
  * a stored PMF is decoded here again, as the page decodes it: p_max * (c * c)
    with c = code / 65535, divided by the left-to-right sum. (explorer_model.py
    sums pairwise, which differs in the last bits.)

THE MATHS LIBRARY. log, exp and cos differ in the last bit between Python's
library and the JavaScript engines (measured by SS-A on the sampler's own
arguments: 4 to 10 % of them), so `log`, `exp` and `cos` below are written out
in + - * / only, after fdlibm, and mirrored in the JavaScript. The draws are
then the same numbers in Python, Node and every browser. sqrt is exact
everywhere and is the library's.

The tables are read through tools/explorer_model.py. Needs numpy only.
Units: times in ns, depths in m, S and B in photons arriving per laser cycle.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
import struct
import sys
import zlib
from bisect import bisect_right
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import explorer_model as em  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
SCENES_DIR = REPO / "demos" / "data" / "scenes"
FIXTURES = REPO / "tools" / "fixtures" / "scene_parity.json"
PNG_DIR = REPO / "tools" / "fixtures" / "scene"

C_M_PER_NS = 0.299792458     # speed of light
LONG_SIDE = 128              # the cube's long side, pixels
MIN_SIDE = 8                 # below this an image is refused
MASK = 0xFFFFFFFF
TWO32 = 4294967296.0


class Refused(ValueError):
    """An input the rules refuse, with a reason the page can show."""


# --------------------------------------------------------------------------
# log, exp, cos in + - * / only
#
# After fdlibm (e_log.c, e_exp.c, k_cos.c, k_sin.c, e_rem_pio2.c):
#   Copyright (C) 1993, 2004 by Sun Microsystems, Inc. All rights reserved.
#   Permission to use, copy, modify, and distribute this software is freely
#   granted, provided that this notice is preserved.
# --------------------------------------------------------------------------
LN2_HI, LN2_LO = 6.93147180369123816490e-01, 1.90821492927058770002e-10
SQRT_HALF = 0.7071067811865476


def log(x: float) -> float:
    """Natural logarithm of a positive, normal, finite x."""
    m, k = math.frexp(x)                       # x = m 2^k, 0.5 <= m < 1
    if m < SQRT_HALF:
        m, k = m * 2.0, k - 1
    f = m - 1.0
    hfsq = 0.5 * f * f
    s = f / (2.0 + f)
    z = s * s
    w = z * z
    t1 = w * (3.999999999940941908e-01 + w * (2.222219843214978396e-01 + w * 1.531383769920937332e-01))
    t2 = z * (6.666666666666735130e-01 + w * (2.857142874366239149e-01
              + w * (1.818357216161805012e-01 + w * 1.479819860511658591e-01)))
    r = t2 + t1
    return s * (hfsq + r) + k * LN2_LO - hfsq + f + k * LN2_HI


def exp(x: float) -> float:
    """e^x for |x| < 700."""
    if not abs(x) < 700.0:
        raise ValueError("exp: argument out of range")
    k = int(1.44269504088896338700e+00 * x + (0.5 if x >= 0 else -0.5))      # truncated
    hi = x - k * LN2_HI
    lo = k * LN2_LO
    r = hi - lo
    t = r * r
    c = r - t * (1.66666666666666019037e-01 + t * (-2.77777777770155933842e-03
                 + t * (6.61375632143793436117e-05 + t * (-1.65339022054652515390e-06
                 + t * 4.13813679705723846039e-08))))
    y = 1.0 + (r * c / (2.0 - c) - lo + hi)
    return math.ldexp(y, k)


def cos(x: float) -> float:
    """cos x for 0 <= x <= 7 (the sampler's argument is 2 pi u, 0 <= u < 1)."""
    if not 0.0 <= x <= 7.0:
        raise ValueError("cos: argument out of range")
    n = math.floor(x * 6.36619772367581382433e-01 + 0.5)
    t = x - n * 1.57079632673412561417e+00
    w = n * 6.07710050630396597660e-11
    r = t - w
    w = n * 2.02226624879595063154e-21 - ((t - r) - w)
    a = r - w                                  # x - n pi/2 = a + b
    b = (r - a) - w
    z = a * a
    w = z * z
    if n % 2 == 0:
        p = z * (4.16666666666666019037e-02 + z * (-1.38888888888741095749e-03 + z * 2.48015872894767294178e-05)) \
            + w * w * (-2.75573143513906633035e-07 + z * (2.08757232129817482790e-09 + z * -1.13596475577881948265e-11))
        hz = 0.5 * z
        w = 1.0 - hz
        y = w + (((1.0 - w) - hz) + (z * p - a * b))
        return y if n % 4 == 0 else -y
    p = 8.33333333332248946124e-03 + z * (-1.98412698298579493134e-04 + z * 2.75573137070700676789e-06) \
        + z * w * (-2.50507602534068634195e-08 + z * 1.58969099521155010221e-10)
    v = z * a
    y = a - ((z * (0.5 * b - v * p) - b) - v * -1.66666666666666324348e-01)
    return -y if n % 4 == 1 else y


def rint(x: float) -> int:
    """Nearest integer, halves to even."""
    return round(x)


def clamp(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else hi if x > hi else x


def count_clamped(values, lo: float, hi: float) -> int:
    """How many values the sampler would move to an edge of [lo, hi]."""
    return sum(1 for x in values if x < lo or x > hi)


# --------------------------------------------------------------------------
# the scene rule. Maps are flat lists of floats in row order; NaN = missing.
# --------------------------------------------------------------------------
def fit_size(w: int, h: int) -> tuple[int, int]:
    """(W, H) of the cube for an image of w x h: long side at most 128, never enlarged."""
    s = min(1.0, LONG_SIDE / max(w, h))
    W, H = rint(w * s), rint(h * s)
    if W < MIN_SIDE or H < MIN_SIDE:
        raise Refused("the image is too small or too narrow")
    return W, H


def luma(r: float, g: float, b: float) -> float:
    return 0.299 * r + 0.587 * g + 0.114 * b


def box_weights(n: int, N: int) -> list[tuple[int, list[float], float]]:
    """For each of N output samples over n source samples: (first source index,
    covered shares, covered length).

    Output i covers [a, b) = [(i n) / N, ((i + 1) n) / N); source j its share
    min(j + 1, b) - max(j, a). The mean is the weighted sum divided by b - a.
    """
    out = []
    for i in range(N):
        a, b = (i * n) / N, ((i + 1) * n) / N
        j0, j1 = math.floor(a), min(n, math.ceil(b))
        out.append((j0, [min(j + 1, b) - max(j, a) for j in range(j0, j1)], b - a))
    return out


def resample_area(src, w: int, h: int, W: int, H: int) -> list[float]:
    """Exact box filter w x h -> W x H: along x first, then y, sums ascending."""
    wx, wy = box_weights(w, W), box_weights(h, H)
    tmp = []
    for y in range(h):
        row = src[y * w:(y + 1) * w]
        for j0, ws, d in wx:
            s = 0.0
            for k, c in enumerate(ws):
                s += c * row[j0 + k]
            tmp.append(s / d)
    out = []
    for j0, ws, d in wy:
        for x in range(W):
            s = 0.0
            for k, c in enumerate(ws):
                s += c * tmp[(j0 + k) * W + x]
            out.append(s / d)
    return out


def resample_area_np(src: np.ndarray, W: int, H: int) -> np.ndarray:
    """resample_area with one numpy operation per term (same operations, same
    order, a whole column or row at a time). --fixtures shows the two equal."""
    h, w = src.shape
    tmp = np.empty((h, W))
    for i, (j0, ws, d) in enumerate(box_weights(w, W)):
        s = np.zeros(h)
        for k, c in enumerate(ws):
            s = s + c * src[:, j0 + k]
        tmp[:, i] = s / d
    out = np.empty((H, W))
    for i, (j0, ws, d) in enumerate(box_weights(h, H)):
        s = np.zeros(W)
        for k, c in enumerate(ws):
            s = s + c * tmp[j0 + k]
        out[i] = s / d
    return out


def relative_signal(luma_map) -> list[float]:
    """g = value / largest value; all 0 if the largest is 0."""
    top = max(luma_map)
    return [v / top if top > 0 else 0.0 for v in luma_map]


def signal_map(g, S: float) -> list[float]:
    return [S * v for v in g]


def depth_values(samples, bit_depth: int) -> list[float]:
    """The samples of a grey PNG as depth values. In a 16-bit file 0 is missing."""
    if bit_depth == 16:
        return [float(v) if v != 0 else math.nan for v in samples]
    return [float(v) for v in samples]


def resample_nearest(src, w: int, h: int, W: int, H: int) -> list[float]:
    xs = [min(w - 1, math.floor((x + 0.5) * w / W)) for x in range(W)]
    ys = [min(h - 1, math.floor((y + 0.5) * h / H)) for y in range(H)]
    return [src[y * w + x] for y in ys for x in xs]


def fill_depth(d, W: int, H: int) -> tuple[list[float], int]:
    """Missing values (NaN) from the first known 4-neighbour (up, left, right,
    down), in rounds that read the values as they were when the round began."""
    d = list(d)
    todo = [p for p in range(W * H) if d[p] != d[p]]
    n = len(todo)
    if n == W * H:
        raise Refused("the depth map holds no measurement")
    while todo:
        new, left = [], []
        for p in todo:
            y, x = divmod(p, W)
            for ok, q in ((y > 0, p - W), (x > 0, p - 1), (x < W - 1, p + 1), (y < H - 1, p + W)):
                if ok and d[q] == d[q]:
                    new.append((p, d[q]))
                    break
            else:
                left.append(p)
        for p, v in new:
            d[p] = v
        todo = left
    return d, n


def relative_depth(d, bright_near: bool = False) -> dict:
    """{'rel', 'lo', 'hi', 'below', 'above'}: 0 nearest .. 1 farthest (3.9, step 5).

    The range runs from the 0.5th to the 99.5th percentile, so a few stray
    values do not set it: of the n values in ascending order, lo is number k
    and hi number n - 1 - k, k = floor((n - 1) / 200). `below` and `above` are
    how many values lie outside; those are clipped. 0.5 everywhere if hi = lo.
    `bright_near` turns the clipped map round.
    """
    v = sorted(d)
    k = (len(v) - 1) // 200
    lo, hi = v[k], v[len(v) - 1 - k]
    out = {"lo": lo, "hi": hi, "below": sum(1 for x in d if x < lo), "above": sum(1 for x in d if x > hi)}
    if hi == lo:
        return {"rel": [0.5] * len(v), **out}
    rel = [clamp((x - lo) / (hi - lo), 0.0, 1.0) for x in d]
    return {"rel": [1.0 - x for x in rel] if bright_near else rel, **out}


def depth_limits(delay_range) -> tuple[float, float]:
    """(nearest, farthest) depth, m, in whole decimetres inside a delay range in ns."""
    lo, hi = delay_range
    return math.ceil(10 * lo * C_M_PER_NS / 2) / 10, math.floor(10 * hi * C_M_PER_NS / 2) / 10


def delay_map(rel, near: float, far: float) -> list[float]:
    return [(2 * (near + v * (far - near))) / C_M_PER_NS for v in rel]


# --------------------------------------------------------------------------
# grey PNG
# --------------------------------------------------------------------------
PNG_SIG = b"\x89PNG\r\n\x1a\n"
DAMAGED = "damaged file"


def decode_grey_png(data: bytes) -> dict:
    """{'width', 'height', 'bit_depth', 'samples'} of a grey PNG with 8 or 16 bits.

    Colour type 0, not interlaced, all five filter types, any number of IDAT
    chunks. Other chunks are ignored, so no gamma or colour correction. The
    CRC of IHDR and IDAT is checked. Anything else raises Refused.
    """
    if data[:8] != PNG_SIG:
        raise Refused("not a PNG file")
    pos, head, idat, ended = 8, None, [], False
    while pos + 12 <= len(data):
        n, typ = struct.unpack(">I4s", data[pos:pos + 8])
        if pos + 12 + n > len(data):
            raise Refused(DAMAGED)
        body = data[pos + 8:pos + 8 + n]
        if typ in (b"IHDR", b"IDAT") and zlib.crc32(typ + body) != struct.unpack(">I", data[pos + 8 + n:pos + 12 + n])[0]:
            raise Refused(DAMAGED)
        if head is None:
            if typ != b"IHDR" or n != 13:
                raise Refused(DAMAGED)
            head = struct.unpack(">IIBBBBB", body)
            w, h, bits, colour, comp, filt, lace = head
            if colour != 0:
                raise Refused("not a greyscale PNG")
            if bits not in (8, 16):
                raise Refused("not 8 or 16 bits per pixel")
            if lace != 0:
                raise Refused("interlaced")
            if w == 0 or h == 0 or comp != 0 or filt != 0:
                raise Refused(DAMAGED)
        elif typ == b"IDAT":
            idat.append(body)
        elif typ == b"IEND":
            ended = True
            break
        pos += 12 + n
    if head is None or not ended:
        raise Refused(DAMAGED)
    bpp = bits // 8
    stride = w * bpp
    size = h * (stride + 1)
    try:
        z = zlib.decompressobj()
        raw = z.decompress(b"".join(idat), size + 1)
        if len(raw) == size and not z.eof:
            raw += z.decompress(z.unconsumed_tail, 1)
    except zlib.error:
        raise Refused(DAMAGED) from None
    if len(raw) != size or not z.eof or z.unused_data:           # short, long, cut off, or junk after it
        raise Refused(DAMAGED)
    prev, out = bytearray(stride), bytearray()
    for y in range(h):
        f = raw[y * (stride + 1)]
        row = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        if f > 4:
            raise Refused(DAMAGED)
        for i in range(stride if f else 0):
            a = row[i - bpp] if i >= bpp else 0
            b = prev[i]
            if f == 1:
                p = a
            elif f == 2:
                p = b
            elif f == 3:
                p = (a + b) >> 1
            else:
                c = prev[i - bpp] if i >= bpp else 0
                p = paeth(a, b, c)
            row[i] = (row[i] + p) & 255
        out += row
        prev = row
    samples = list(out) if bits == 8 else [out[2 * i] << 8 | out[2 * i + 1] for i in range(w * h)]
    return {"width": w, "height": h, "bit_depth": bits, "samples": samples}


def paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else b if pb <= pc else c


def png_chunk(typ: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + typ + body + struct.pack(">I", zlib.crc32(typ + body))


def encode_grey_png(samples, w: int, h: int, bits: int, *, filters=None, idat: int = 1, extra=()) -> bytes:
    """A grey PNG. filters: the filter type of each row (repeated); None takes,
    per row, the type with the smallest sum of absolute differences. idat: the
    number of IDAT chunks. extra: (type, body) chunks before them."""
    bpp = bits // 8
    stride = w * bpp
    data = bytes(samples) if bits == 8 else struct.pack(f">{w * h}H", *samples)
    prev, raw = bytes(stride), bytearray()
    for y in range(h):
        row = data[y * stride:(y + 1) * stride]
        left = bytes(bpp) + row[:-bpp]
        ul = bytes(bpp) + prev[:-bpp]

        def filtered(f):
            pred = (bytes(stride) if f == 0 else left if f == 1 else prev if f == 2
                    else [(a + b) >> 1 for a, b in zip(left, prev)] if f == 3
                    else [paeth(a, b, c) for a, b, c in zip(left, prev, ul)])
            return bytes((v - p) & 255 for v, p in zip(row, pred))
        if filters is None:
            cand = [(sum(min(v, 256 - v) for v in fr), f, fr) for f, fr in ((f, filtered(f)) for f in range(5))]
            _, f, fr = min(cand)
        else:
            f = filters[y % len(filters)]
            fr = filtered(f)
        raw.append(f)
        raw += fr
        prev = row
    z = zlib.compress(bytes(raw), 9)
    cut = [len(z) * k // idat for k in range(idat + 1)]
    return (PNG_SIG + png_chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, bits, 0, 0, 0, 0))
            + b"".join(png_chunk(t, b) for t, b in extra)
            + b"".join(png_chunk(b"IDAT", z[a:b]) for a, b in zip(cut, cut[1:])) + png_chunk(b"IEND", b""))


# --------------------------------------------------------------------------
# random numbers and the alias table
# --------------------------------------------------------------------------
def rotl(x: int, k: int) -> int:
    return ((x << k) | (x >> (32 - k))) & MASK


class Rng:
    """xoshiro128**, one stream per pixel, seeded from (seed, pixel index)."""
    __slots__ = ("a", "b", "c", "d")

    def __init__(self, seed: int, p: int):
        z = (seed ^ ((p + 1) * 0x9E3779B9)) & MASK
        s = []
        for _ in range(4):
            z = (z + 0x9E3779B9) & MASK
            t = ((z ^ (z >> 16)) * 0x85EBCA6B) & MASK
            t = ((t ^ (t >> 13)) * 0xC2B2AE35) & MASK
            s.append(t ^ (t >> 16))
        self.a, self.b, self.c, self.d = s

    def u32(self) -> int:
        b = self.b
        r = (rotl((b * 5) & MASK, 7) * 9) & MASK
        c = self.c ^ self.a
        d = self.d ^ b
        self.b = b ^ c
        self.a ^= d
        self.c = c ^ ((b << 9) & MASK)
        self.d = rotl(d, 11)
        return r


def alias(p) -> tuple[list[float], list[int]]:
    """(q, alias) of a PMF."""
    n = len(p)
    q, al = [v * n for v in p], [0] * n
    small = [i for i in range(n) if q[i] < 1]
    large = [i for i in range(n) if not q[i] < 1]
    while small and large:
        s, l = small.pop(), large.pop()
        al[s] = l
        q[l] = q[l] + q[s] - 1
        (small if q[l] < 1 else large).append(l)
    for i in small + large:
        q[i] = 1.0
    return q, al


def alias_draw(q, al, d: int) -> int:
    """The bin that the 32-bit number d picks."""
    x = d / TWO32 * len(q)
    k = int(x)
    return k if x - k < q[k] else al[k]


# --------------------------------------------------------------------------
# the sampling rule
# --------------------------------------------------------------------------
class SceneTable:
    """A shipped table with the arrays the sampler reads, as plain floats."""

    def __init__(self, td_ns: float, sigma_t_ns: float, manifest: dict | None = None):
        m = manifest or em.load_manifest()
        self.em = em.load_table(td_ns, sigma_t_ns, manifest=m)       # checks bytes and sha256
        e = em.manifest_entry(m, td_ns, sigma_t_ns)
        self.S, self.B = [float(x) for x in m["grids"]["S"]], [float(x) for x in m["grids"]["B"]]
        self.nS, self.nB, self.n_bins = len(self.S), len(self.B), e["n_bins"]
        raw = gzip.decompress((em.TABLES_DIR / e["file"]).read_bytes())
        d = em.decode_payload(raw, self.nS, self.nB, self.n_bins)
        self.codes, self.pmf_max = d["codes"], d["pmf_max"].ravel().tolist()
        mu, s2 = d["mu"].ravel().tolist(), d["sigma2"].ravel().tolist()
        self.rate = [1 / x for x in mu]
        self.ln_cv2 = [log(s / (x * x)) for s, x in zip(s2, mu)]
        self.tr, self.tau_ref = float(m["model"]["t_r_ns"]), float(m["model"]["tau_ref_ns"])
        self.delay_range = em.delay_range(m, sigma_t_ns)

    def pmf(self, i: int, j: int) -> list[float]:
        top, p, s = self.pmf_max[i * self.nB + j], [], 0.0
        for code in self.codes[i, j].tolist():
            c = code / 65535
            p.append(top * (c * c))
            s += p[-1]
        return [v / s for v in p]


def cell(g, x: float) -> tuple[int, float]:
    i = min(max(bisect_right(g, x) - 1, 0), len(g) - 2)
    return i, (x - g[i]) / (g[i + 1] - g[i])


def lagrange4(g, x: float, i: int) -> tuple[int, list[float]]:
    a, w = min(max(i - 1, 0), len(g) - 4), []
    for k in range(4):
        v = 1.0
        for m in range(4):
            if m != k:
                v *= (x - g[a + m]) / (g[a + k] - g[a + m])
        w.append(v)
    return a, w


def dot4(w, x, a: int, step: int = 1) -> float:
    return w[0] * x[a] + w[1] * x[a + step] + w[2] * x[a + 2 * step] + w[3] * x[a + 3 * step]


class Prepared:
    """Everything that depends on (table, B) only (3.9, sampling rule 2)."""

    def __init__(self, t: SceneTable, B: float):
        self.t = t
        self.B = clamp(float(B), t.B[0], t.B[-1])
        self.clamped_B = self.B != B
        self.j, v = cell(t.B, self.B)
        b, wb = lagrange4(t.B, self.B, self.j)
        nB, j = t.nB, self.j
        self.q0 = [(1 - v) * t.rate[i * nB + j] for i in range(t.nS)]
        self.q1 = [v * t.rate[i * nB + j + 1] for i in range(t.nS)]
        self.Q = [a + c for a, c in zip(self.q0, self.q1)]
        self.R = [dot4(wb, t.rate, i * nB + b) for i in range(t.nS)]
        self.L = [dot4(wb, t.ln_cv2, i * nB + b) for i in range(t.nS)]
        self._alias = {}

    def line_pmf(self, i: int) -> list[float]:
        q0, q1, Q = self.q0[i], self.q1[i], self.Q[i]
        return [(q0 * a + q1 * b) / Q for a, b in zip(self.t.pmf(i, self.j), self.t.pmf(i, self.j + 1))]

    def line_alias(self, i: int):
        if i not in self._alias:
            self._alias[i] = alias(self.line_pmf(i))
        return self._alias[i]

    def pixel(self, S: float, N: int) -> dict:
        """The scalars of a pixel (rule 3): its S cell, mean, sd, and the
        probability that a photon comes from line i + 1."""
        S = clamp(S, self.t.S[0], self.t.S[-1])
        i, u = cell(self.t.S, S)
        a, w = lagrange4(self.t.S, S, i)
        r, ell = dot4(w, self.R, a), dot4(w, self.L, a)
        T = N * self.t.tr
        return {"i": i, "mean": T * r, "sd": math.sqrt((T * r) * exp(ell)),
                "p1": (u * self.Q[i + 1]) / ((1 - u) * self.Q[i] + u * self.Q[i + 1])}


def normal(a: int, b: int) -> float:
    """Box-Muller from two 32-bit numbers."""
    u1, u2 = (a + 0.5) / TWO32, b / TWO32
    return math.sqrt(-2 * log(u1)) * cos((2 * math.pi) * u2)


def draw_count(mean: float, sd: float, z: float) -> int:
    return max(0, rint(mean + sd * z))


def shift_bins(tau: float, t: SceneTable) -> int:
    """Whole bins, modulo n_bins, that the delay moves the timing PMF by."""
    return rint((tau - t.tau_ref) / (t.tr / t.n_bins)) % t.n_bins


def sample_pixel(P: Prepared, N: int, seed: int, p: int, S: float, tau: float) -> tuple[int, dict]:
    """(count, {bin: photons}) of pixel p."""
    t, nb = P.t, P.t.n_bins
    x = P.pixel(S, N)
    g = Rng(seed, p)
    a, b = g.u32(), g.u32()
    n = draw_count(x["mean"], x["sd"], normal(a, b))
    thr = x["p1"] * TWO32
    (q0, a0), (q1, a1) = P.line_alias(x["i"]), P.line_alias(x["i"] + 1)
    sh = shift_bins(clamp(tau, *t.delay_range), t)
    hist, u32 = {}, g.u32
    for _ in range(n):
        if u32() < thr:
            k = alias_draw(q1, a1, u32())
        else:
            k = alias_draw(q0, a0, u32())
        k = (k + sh) % nb
        hist[k] = hist.get(k, 0) + 1
    return n, hist


def sample_cube(P: Prepared, S_map, tau_map, W: int, H: int, N: int, seed: int,
                r0: int = 0, r1: int | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Rows [r0, r1) of the cube: (uint16 [rows * W, n_bins], int32 counts [rows * W])."""
    r1 = H if r1 is None else r1
    cube = np.zeros(((r1 - r0) * W, P.t.n_bins), dtype="<u2")
    counts = np.zeros((r1 - r0) * W, dtype="<i4")
    for p in range(r0 * W, r1 * W):
        n, hist = sample_pixel(P, N, seed, p, S_map[p], tau_map[p])
        counts[p - r0 * W] = n
        for k, v in hist.items():
            cube[p - r0 * W, k] = v
    return cube, counts


# --------------------------------------------------------------------------
# expectations, for the gate and the page's read-outs (these feed no draw)
# --------------------------------------------------------------------------
def expected_histogram(t: SceneTable, S: float, B: float, N: int, tau: float) -> np.ndarray:
    """The count mean times the shifted PMF; S, B and tau clamped as the sampler clamps them."""
    pmf, mu, s2 = t.em.lookup(S, B, clamp=True)
    return em.count_stats(mu, s2, N, t_r_ns=t.tr)[0] * np.roll(pmf, shift_bins(clamp(tau, *t.delay_range), t))


def rounded_count_stats(mean: float, sd: float) -> tuple[float, float, float]:
    """Mean, variance and fourth central moment of max(0, rint(X)), X ~ Normal(mean, sd^2)."""
    def cdf(x):
        return 0.5 * (1.0 + math.erf((x - mean) / (sd * math.sqrt(2.0))))
    lo, hi = max(0, math.floor(mean - 12 * sd) - 1), max(1, math.ceil(mean + 12 * sd) + 1)
    pr = [(k, cdf(k + 0.5) - (cdf(k - 0.5) if k > 0 else 0.0)) for k in range(lo, hi + 1)]
    m = math.fsum(k * p for k, p in pr)
    return m, math.fsum((k - m) ** 2 * p for k, p in pr), math.fsum((k - m) ** 4 * p for k, p in pr)


# --------------------------------------------------------------------------
# the planning session's test vectors (stage document T1)
# --------------------------------------------------------------------------
STREAM_VECTORS = [
    (1, 0, [2466671647, 704075991, 1425070668, 2363080060]),
    (1, 1, [3323055920, 4094919203, 72823972, 4041064188]),
    (20261228, 0, [1214191514, 9014008, 2393031521, 991187347]),
    (20261228, 16383, [102916963, 1406352826, 3035093025, 1218259112]),
    (4294967295, 7, [164968517, 1693579800, 1974871375, 1192447425]),
]
ALIAS_VECTORS = [
    ([0.1, 0.2, 0.3, 0.4], [0.4, 0.8, 1, 0.8000000000000003], [3, 3, 0, 2]),
    ([0.5, 0.05, 0.05, 0.2, 0.2], [1, 0.25, 0.25, 0.25, 0.25], [0, 0, 4, 0, 3]),
]


def check_vectors() -> int:
    bad = 0
    for seed, p, want in STREAM_VECTORS:
        g = Rng(seed, p)
        got = [g.u32() for _ in range(4)]
        bad += got != want
        print(f"  stream seed {seed}, pixel {p}: {got} {'ok' if got == want else 'EXPECTED ' + str(want)}")
    for p, q, al in ALIAS_VECTORS:
        got = alias(p)
        bad += got != (q, al)
        print(f"  alias {p}: q {got[0]}, alias {got[1]} {'ok' if got == (q, al) else 'EXPECTED ' + str((q, al))}")
    print(f"  {len(STREAM_VECTORS) + len(ALIAS_VECTORS) - bad} of {len(STREAM_VECTORS) + len(ALIAS_VECTORS)} vectors reproduced")
    return bad


# --------------------------------------------------------------------------
# the fixtures (tools/fixtures/scene_parity.json, tools/fixtures/scene/*.png)
# --------------------------------------------------------------------------
def sha(a) -> str:
    return hashlib.sha256(a if isinstance(a, bytes) else a.tobytes()).hexdigest()


def sha_f64(v) -> str:
    return sha(np.asarray(v, dtype="<f8"))


def made_pixels(w: int, h: int, seed: int, block: int):
    """w x h 32-bit numbers in blocks of `block` pixels (0: all zero), from the
    random streams: row y reads stream y // block, one number per block."""
    if block == 0:
        return np.zeros((h, w), dtype=np.uint32)
    rows = []
    for k in range((h + block - 1) // block):
        g = Rng(seed, k)
        rows.append([g.u32() for _ in range((w + block - 1) // block)])
    a = np.array(rows, dtype=np.uint32)
    return a.repeat(block, axis=0)[:h].repeat(block, axis=1)[:, :w]


def made_scene(c: dict) -> dict:
    """One scene-rule case: build the inputs, apply the rule."""
    w, h = c["image"]["w"], c["image"]["h"]
    px = made_pixels(w, h, c["image"]["seed"], c["image"]["block"])
    rgb = [(px >> s & 255).astype(np.float64) for s in (0, 8, 16)]
    lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    W, H = fit_size(w, h)
    small = resample_area(lum.ravel().tolist(), w, h, W, H)
    if resample_area_np(lum, W, H).tobytes() != np.array(small).tobytes():
        raise AssertionError("resample_area_np differs from resample_area")
    S = signal_map(relative_signal(small), c["S"])
    filled, below, above, dc = 0, 0, 0, c["depth"]
    if dc is None:
        rel = [0.5] * (W * H)
    else:
        dw, dh = dc["w"], dc["h"]
        dp = made_pixels(dw, dh, dc["seed"], dc["block"])
        if dc["kind"] == "grey16":
            v = dc["base"] + (dp >> 16) % dc["span"] if "span" in dc else (dp >> 16) | 1
            for first, step, n, value in dc.get("strays", []):
                v.reshape(-1)[first:first + step * n:step] = value
            for x0, y0, x1, y1 in dc["holes"]:
                v[y0:y1, x0:x1] = 0
            d = depth_values(v.ravel().tolist(), 16)
        elif dc["kind"] == "grey8":
            d = depth_values((dp >> 24).ravel().tolist(), 8)
        else:
            d = [luma(v & 255, v >> 8 & 255, v >> 16 & 255) for v in dp.ravel().tolist()]
        d, filled = fill_depth(resample_nearest(d, dw, dh, W, H), W, H)
        r = relative_depth(d, c["bright_near"])
        rel, below, above = r["rel"], r["below"], r["above"]
    m = em.load_manifest()
    tau = delay_map(rel, c["near"], c["far"])
    return {**c, "expect": {
        "W": W, "H": H, "signal_sha256": sha_f64(S), "delay_sha256": sha_f64(tau), "filled": filled,
        "below": below, "above": above,
        "clamped_S": count_clamped(S, m["grids"]["S"][0], m["grids"]["S"][-1]),
        "clamped_tau": count_clamped(tau, *em.delay_range(m, c["sigma_t_ns"]))}}


def scene_rule_cases() -> list[dict]:
    lim = {sg: depth_limits(em.delay_range(em.load_manifest(), sg)) for sg in (0.2, 2, 5)}
    out = []

    def add(name, w, h, depth, *, block=16, near=3.2, far=11.8, bright=False, sg=2, S=8.0):
        k = 100 + len(out)
        if depth is not None:
            kind, dw, dh, dblock, *holes = depth
            depth = {"kind": kind, "w": dw, "h": dh, "seed": k + 1000, "block": dblock, "holes": holes}
        out.append({"name": name, "image": {"w": w, "h": h, "seed": k, "block": block}, "depth": depth,
                    "near": near, "far": far, "bright_near": bright, "sigma_t_ns": sg, "S": S})
    add("square, 8-bit depth", 256, 256, ("grey8", 256, 256, 32))
    add("landscape 640 x 480", 640, 480, ("grey16", 640, 480, 24))
    add("portrait 480 x 640", 480, 640, ("grey16", 480, 640, 24))
    add("noise, landscape, no whole ratio", 333, 217, ("grey8", 333, 217, 7), block=1)
    add("noise, portrait, no whole ratio", 217, 333, ("grey16", 217, 333, 1), block=1)
    add("smaller than 128", 60, 45, ("grey16", 60, 45, 5), block=3)
    add("smaller than 128, larger depth", 100, 100, ("grey8", 431, 377, 11), block=9)
    add("exactly 128", 128, 128, ("grey16", 128, 128, 1), block=1)
    add("129 x 129", 129, 129, ("grey16", 129, 129, 1), block=1)
    add("half-way height: 256 x 129 -> 64", 256, 129, ("grey8", 256, 129, 4), block=1)
    add("half-way height: 256 x 131 -> 66", 256, 131, ("grey8", 256, 131, 4), block=1)
    add("3000 x 2000", 3000, 2000, ("grey16", 750, 500, 25))
    add("depth of another size and shape", 500, 300, ("grey16", 97, 211, 6))
    add("depth smaller than the map", 400, 400, ("grey16", 31, 17, 1))
    add("holes: isolated", 256, 256, ("grey16", 128, 128, 8, *[[x, y, x + 1, y + 1] for x, y in
                                                                ((5, 5), (64, 64), (100, 20), (33, 90), (34, 91))]))
    add("holes: at the border", 256, 256, ("grey16", 128, 128, 6, [0, 0, 9, 14], [120, 50, 128, 70], [40, 121, 77, 128]))
    add("holes: slits one pixel wide, so the order of the neighbours counts", 128, 128,
        ("grey16", 128, 128, 1, [20, 30, 21, 37], [60, 0, 61, 4], [90, 90, 97, 91], [50, 124, 51, 128], [100, 20, 102, 22]))
    add("hole wider than 30", 256, 256, ("grey16", 128, 128, 5, [30, 40, 75, 82]))
    add("hole: all but one corner", 200, 160, ("grey16", 200, 160, 9, [0, 0, 199, 160], [199, 0, 200, 157]))
    add("bright means near, holes", 320, 240, ("grey16", 320, 240, 12, [100, 60, 180, 140]), bright=True)
    add("bright means near, colour depth", 320, 240, ("rgb", 320, 240, 12), bright=True)
    add("colour depth", 200, 300, ("rgb", 100, 150, 5))
    add("flat depth", 256, 256, ("grey8", 256, 256, 0))
    add("flat depth, bright means near", 256, 192, ("grey8", 256, 192, 0), bright=True)
    add("no depth map", 256, 192, None)
    add("all-black image", 256, 192, ("grey8", 256, 192, 16), block=0)
    for sg in (0.2, 2, 5):
        add(f"depth limits of the {sg} ns pulse", 300, 200, ("grey16", 300, 200, 10), near=lim[sg][0], far=lim[sg][1], sg=sg)
    add("nearest and farthest 0.5 m apart", 300, 200, ("grey16", 300, 200, 10), near=7.1, far=7.6)
    add("clamped signal and delay", 300, 200, ("grey16", 300, 200, 10), near=1.0, far=14.5, S=14.0)
    add("signal 0", 300, 200, ("grey8", 300, 200, 10), S=0.0)
    add("extreme shape 1000 x 63", 1000, 63, ("grey8", 1000, 63, 10))

    # step 5: the 0.5th and 99.5th percentile. Depth values base .. base + span - 1, then
    # strays: [first index, step, how many, value]. 128 x 128 clips k = 81 values at each end
    def range_case(name, strays, *, side=(128, 128), base=20000, span=4000, block=1, bright=False):
        w, h = side
        add(name, w, h, ("grey16", w, h, block), block=1, bright=bright)
        out[-1]["depth"].update(base=base, span=span, strays=strays)
    range_case("range: stray values at the far end", [[37, 211, 40, 65535]])
    range_case("range: stray values at the near end", [[37, 211, 40, 1]])
    range_case("range: stray values at both ends", [[37, 211, 30, 1], [90, 171, 50, 65535]])
    range_case("range: as many strays as are clipped, at both ends", [[5, 97, 81, 1], [50, 97, 81, 65535]])
    range_case("range: one stray more than is clipped, at both ends", [[5, 97, 82, 1], [50, 97, 82, 65535]])
    range_case("range: strays at both ends, bright means near", [[37, 211, 30, 1], [90, 171, 50, 65535]], bright=True)
    range_case("range: the two percentiles are equal, with strays", [[37, 211, 20, 1], [90, 171, 25, 65535]], base=30000, span=1)
    range_case("range: the same, bright means near", [[37, 211, 20, 1], [90, 171, 25, 65535]], base=30000, span=1, bright=True)
    range_case("range: 196 values, nothing clipped", [[3, 1, 1, 1], [100, 1, 1, 65535]], side=(14, 14))
    range_case("range: 200 values, nothing clipped", [[3, 1, 1, 1], [100, 1, 1, 65535]], side=(20, 10))
    range_case("range: 208 values, one clipped at each end", [[3, 1, 1, 1], [100, 1, 1, 65535]], side=(26, 8))
    return out


REFUSED_SIZES = [[1000, 58], [7, 7], [58, 1000]]


def png_files() -> dict:
    """{file name: (bytes, samples or None, reason or None)}"""
    out = {}

    def ramp(w, h, bits, seed):
        g, top = Rng(seed, 0), (1 << bits) - 1
        return [(x * top // max(w - 1, 1) * 5 // 8 + y * top // max(h - 1, 1) * 3 // 8
                 + (g.u32() >> 28)) & top for y in range(h) for x in range(w)]

    def add(name, w, h, bits, seed, **kw):
        s = ramp(w, h, bits, seed)
        out[name] = (encode_grey_png(s, w, h, bits, **kw), s, None)
    for bits in (8, 16):
        for f in range(5):
            add(f"grey{bits}_filter{f}.png", 21, 13, bits, 10 * bits + f, filters=[f])
        add(f"grey{bits}_mixed.png", 40, 30, bits, 10 * bits + 5, filters=[4, 0, 3, 1, 2, 4, 2, 3])
    add("grey16_first_rows.png", 9, 5, 16, 170, filters=[3, 4, 2, 1, 0])
    add("grey16_idat5.png", 40, 30, 16, 171, idat=5)
    add("grey8_1x1.png", 1, 1, 8, 172)
    add("grey16_1x1.png", 1, 1, 16, 173)
    add("grey16_128x96.png", 128, 96, 16, 174)
    add("grey16_gama_text.png", 24, 18, 16, 175,
        extra=[(b"gAMA", struct.pack(">I", 45455)), (b"tEXt", b"Comment\0a fixture")])
    ok, s, _ = out["grey16_mixed.png"]
    head = struct.pack(">IIBBBBB", 40, 30, 16, 0, 0, 0, 1)
    out["bad_interlaced.png"] = (ok[:8] + png_chunk(b"IHDR", head) + ok[33:], None, "interlaced")
    rgb = zlib.compress(b"".join(b"\0" + bytes((7 * x + 3 * y) & 255 for x in range(3 * 16)) for y in range(16)), 9)
    out["bad_colour.png"] = (PNG_SIG + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 16, 16, 8, 2, 0, 0, 0))
                             + png_chunk(b"IDAT", rgb) + png_chunk(b"IEND", b""), None, "not a greyscale PNG")
    out["bad_truncated.png"] = (ok[:len(ok) * 3 // 5], None, DAMAGED)
    z = ok[41:-16]                              # the zlib stream of the single IDAT
    out["bad_cut_stream.png"] = (ok[:33] + png_chunk(b"IDAT", z[:len(z) * 3 // 5]) + png_chunk(b"IEND", b""), None, DAMAGED)
    out["bad_flipped_byte.png"] = (ok[:90] + bytes([ok[90] ^ 16]) + ok[91:], None, DAMAGED)
    out["bad_trailing.png"] = (ok[:33] + png_chunk(b"IDAT", z + b"xyz") + png_chunk(b"IEND", b""), None, DAMAGED)
    return out


def _cube_case(c: dict) -> dict:
    P = Prepared(table(c["td_ns"], c["sigma_t_ns"]), c["B"])
    cube, counts = sample_cube(P, c["S"], c["tau_ns"], 6, 6, c["N"], c["seed"])
    p = c["pixel"]
    return {**c, "expect": {
        "counts": counts.tolist(), "cube_sha256": sha(cube), "clamped_B": P.clamped_B,
        "clamped_S": count_clamped(c["S"], P.t.S[0], P.t.S[-1]), "clamped_tau": count_clamped(c["tau_ns"], *P.t.delay_range),
        "pixel_hist": [[int(k), int(cube[p, k])] for k in np.flatnonzero(cube[p])]}}


_TABLES: dict = {}


def table(td: float, sg: float) -> SceneTable:
    if (td, sg) not in _TABLES:
        _TABLES[td, sg] = SceneTable(td, sg)
    return _TABLES[td, sg]


def _scene_rows(job):
    c, S, tau, W, H, r0, r1 = job
    cube, counts = sample_cube(Prepared(table(c["td_ns"], c["sigma_t_ns"]), c["B"]), S, tau, W, H, c["N"], c["seed"], r0, r1)
    return cube.tobytes(), int(counts.sum())


def load_scene(entry: dict, S: float, near: float, far: float, scenes_dir: Path = SCENES_DIR):
    """(signal map, delay map, W, H) of a shipped example, from its two PNG files."""
    s, d = (decode_grey_png((scenes_dir / entry["files"][k]["file"]).read_bytes()) for k in ("signal", "depth"))
    r = relative_depth(depth_values(d["samples"], 16))
    return (signal_map(relative_signal([float(v) for v in s["samples"]]), S), delay_map(r["rel"], near, far),
            s["width"], s["height"], [r["below"], r["above"]])


def write_fixtures() -> None:
    import random
    rnd = random.Random(20261228)
    m = em.load_manifest()
    gS, gB = [float(x) for x in m["grids"]["S"]], [float(x) for x in m["grids"]["B"]]
    all_tables = [(e["td_ns"], e["sigma_t_ns"]) for e in m["tables"]]
    fx: dict = {"version": 1, "made_by": "tools/scene_model.py --fixtures",
                "tables_digest": em.sha256("".join(e["sha256_raw"] for e in m["tables"]).encode())}

    # 1 streams, maths, directed draws, alias tables
    fx["streams"] = [[s, p, w] for s, p, w in STREAM_VECTORS]
    for _ in range(50):
        s, p = rnd.getrandbits(32), rnd.randrange(128 * 128)
        g = Rng(s, p)
        fx["streams"].append([s, p, [g.u32() for _ in range(4)]])
    u = lambda: rnd.getrandbits(32) / TWO32                                        # noqa: E731
    pools = {"log": (log, math.log, lambda: rnd.choice((u() + 2.0 ** -33, u() * 3))),
             "exp": (exp, math.exp, lambda: -9 * u() + 1), "cos": (cos, math.cos, lambda: (2 * math.pi) * u())}
    fx["maths"] = []
    for name, (f, lib, arg) in pools.items():
        differ = same = 0
        while differ < 20 or same < 20:            # half of them where the C library's last bit differs
            x = arg()
            if f(x) != lib(x) and differ < 20:
                differ += 1
            elif f(x) == lib(x) and same < 20:
                same += 1
            else:
                continue
            fx["maths"].append([name, x, f(x)])
    ab = [(0, 0), (0, 1 << 31), (MASK, 0), (MASK, MASK), (1, 1 << 30), (1 << 31, 3 << 30), (12345, 1 << 29)]
    ab += [(rnd.getrandbits(32), rnd.getrandbits(32)) for _ in range(40)]
    fx["normal"] = [[a, b, normal(a, b)] for a, b in ab]
    fx["count"] = [[a, s, z, draw_count(a, s, z)] for a, s, z in (
        (2.5, 0.0, 0.0), (3.5, 0.0, 0.0), (0.5, 0.0, 0.0), (1.5, 0.0, 0.0), (1163.5, 0.0, 0.0), (1164.5, 0.0, 0.0),
        (2.0, 1.0, -3.0), (0.4, 1.0, -0.6), (100.0, 0.5, 1.0), (101.0, 0.5, 1.0), (100.0, 4.0, 0.12), (1000.0, 4.4, -2.0))]
    dyadic = [0.125, 0.125, 0.5, 0.25]                                             # q = .5, .5, 1, 1
    q, al = alias(dyadic)
    fx["alias_draw"] = [[dyadic, d, alias_draw(q, al, d)] for d in
                        (0, (1 << 29) - 1, 1 << 29, (1 << 29) + 1, 1 << 30, (1 << 30) + (1 << 29) - 1, (1 << 30) + (1 << 29),
                         1 << 31, 3 << 30, MASK)]
    fx["shift"] = [[td, sg, tau, shift_bins(tau, table(td, sg))] for td, sg, tau in (
        (75, 2, 50.0), (75, 2, 51.0), (75, 2, 49.0), (75, 2, 51.4), (75, 2, 48.6), (75, 2, 10.0), (75, 2, 90.0),
        (75, 0.2, 50.25), (75, 0.2, 50.75), (75, 0.2, 49.75), (75, 0.2, 10.0), (75, 0.2, 90.0), (75, 5, 20.8), (75, 5, 79.2))]
    fx["alias_small"] = [[p, *alias(p)] for p, _, _ in ALIAS_VECTORS]
    fx["alias_lines"] = []
    for k in range(40):
        td, sg = [(75, 2), (75, 0.2), (15, 2), (105, 5), (45, 0.2), (30, 5), (60, 2), (90, 2)][k % 8]
        B, i = rnd.choice(gB) if k % 5 == 0 else rnd.uniform(gB[0], gB[-1]), rnd.randrange(len(gS)) if k > 1 else k * 26
        q, al = Prepared(table(td, sg), B).line_alias(i)
        fx["alias_lines"].append([td, sg, B, i, sha_f64(q), sha(np.asarray(al, dtype="<i4"))])

    # 2 pixel scalars
    pts = [(S, B) for S in (gS[0], gS[1], gS[5], gS[8], gS[20], gS[-2], gS[-1]) for B in (gB[0], gB[1], gB[4], gB[9], gB[-2], gB[-1])]
    pts += [(S, B) for S in (10.3, 14.0, 0.0, 5.0) for B in (0.0, 0.049, 10.3, 20.0, 1.0)]
    pts += [(rnd.choice(gS), rnd.uniform(0.05, 10.2)) for _ in range(40)] + [(rnd.uniform(0, 10.2), rnd.choice(gB)) for _ in range(40)]
    pts += [(rnd.uniform(0, 10.2) ** 2 / 10.2, rnd.uniform(0.05, 10.2)) for _ in range(188)]
    fx["scalars"] = []
    for k, (S, B) in enumerate(pts):
        td, sg = all_tables[k % 21]
        N = (200, 500, 1000, 317)[k // 21 % 4]
        x = Prepared(table(td, sg), B).pixel(S, N)
        fx["scalars"].append([td, sg, S, B, N, x["i"], x["mean"], x["sd"], x["p1"]])

    # 3, 4 small cubes, and those the gate samples in other splits
    cubes = []
    for k in range(44):
        td, sg = [(75, 2), (15, 2), (105, 2), (75, 0.2), (15, 0.2), (105, 0.2), (75, 5), (15, 5), (105, 5), (45, 2), (60, 0.2)][k % 11]
        lo, hi = em.delay_range(m, sg)
        S = [round(rnd.uniform(0, 10.2), 6) for _ in range(36)]
        tau = [round(rnd.uniform(lo, hi), 6) for _ in range(36)]
        S[3], S[17], S[30], S[8] = 0.0, 0.0, 10.2, gS[k % 27]
        tau[0], tau[35], tau[8] = lo, hi, 51.0
        if k % 4 == 1:
            S[5], S[6], tau[10], tau[11] = 11.5, -0.5, lo - 3.0, hi + 4.0
        B = [0.5, 0.05, 10.2, round(rnd.uniform(0.05, 10.2), 6), 2.2, 12.0 if k % 2 else 0.01][k % 6]
        cubes.append({"td_ns": td, "sigma_t_ns": sg, "B": B, "N": (200, 500, 1000)[k % 3],
                      "seed": (1, 0, MASK, 20261228, rnd.getrandbits(32))[k % 5], "S": S, "tau_ns": tau, "pixel": (8, 0, 35, 21)[k % 4]})
    fx["split_cubes"] = [0, 7, 14, 25, 41]

    # 6 statistics: the points and the rounded draw's moments; the gate samples them
    fx["statistics"] = []
    for S, B, td, sg, tau, N in ((2.2, 8.2, 75, 2, 62.0, 1000), (0.33, 0.61, 75, 2, 30.0, 1000), (9.2, 0.2, 75, 2, 50.0, 1000),
                                 (0.0, 1.0, 75, 2, 50.0, 200), (5.05, 3.3, 75, 2, 80.0, 100), (4.2, 4.2, 15, 2, 50.0, 1000),
                                 (8.2, 8.2, 75, 0.2, 40.0, 1000), (2.2, 8.2, 75, 5, 60.0, 1000), (8.0, 0.5, 105, 2, 30.0, 1000),
                                 (1.7, 0.5, 45, 5, 70.0, 500)):
        x = Prepared(table(td, sg), B).pixel(S, N)
        fx["statistics"].append([td, sg, S, B, N, tau, 101 + len(fx["statistics"]), *rounded_count_stats(x["mean"], x["sd"])])

    # 7 expected histograms
    fx["expected"] = []
    for k in range(30):
        td, sg = all_tables[(5 * k) % 21]
        S, B, N = rnd.uniform(0, 10.2), rnd.uniform(0.05, 10.2), rnd.choice((200, 500, 1000))
        tau = rnd.uniform(*em.delay_range(m, sg))
        if k in (4, 9, 13):
            S, B, tau = 12.0, 0.01, 5.0
        e = expected_histogram(table(td, sg), S, B, N, tau)
        pick = [int(np.argmax(e)), 0, len(e) - 1, rnd.randrange(len(e)), rnd.randrange(len(e))]
        fx["expected"].append([td, sg, S, B, N, tau, [[b, float(e[b])] for b in pick], math.fsum(e.tolist()),
                               math.fsum((e * e).tolist()), math.fsum((np.arange(len(e)) * e).tolist())])

    # 8 PNG files and the scene rule
    files = png_files()
    fx["png"] = []
    for name, (b, samples, reason) in files.items():
        if reason is None:
            d = decode_grey_png(b)
            if d["samples"] != samples:
                raise AssertionError(name + ": the reader does not give back the samples")
            fx["png"].append([name, d["width"], d["height"], d["bit_depth"], sha(np.asarray(samples, dtype="<u2"))])
        else:
            try:
                decode_grey_png(b)
                raise AssertionError(name + " was not refused")
            except Refused as e:
                if str(e) != reason:
                    raise AssertionError(f"{name}: refused as {e}, expected {reason}") from None
            fx["png"].append([name, reason])
    fx["refused_sizes"] = REFUSED_SIZES
    for w, h in REFUSED_SIZES:
        try:
            fit_size(w, h)
            raise AssertionError(f"{w} x {h} was not refused")
        except Refused:
            pass

    # 5 whole scenes, and the slow parts, on several cores
    runs = []
    if (SCENES_DIR / "scenes.json").exists():
        sc = json.loads((SCENES_DIR / "scenes.json").read_text(encoding="utf-8"))["scenes"]
        runs = [(e, 2) for e in sc] + [(sc[0], 0.2)]
    with ProcessPoolExecutor(max(1, min(12, (os.cpu_count() or 2) - 2))) as ex:
        rule = ex.map(made_scene, scene_rule_cases())
        small = ex.map(_cube_case, cubes)
        scenes = []
        for e, sg in runs:
            c = {"id": e["id"], "td_ns": 75, "sigma_t_ns": sg, "S": 8.0, "B": 0.5, "N": 200, "near": 3.2, "far": 11.8, "seed": 1}
            S, tau, W, H, clipped = load_scene(e, c["S"], c["near"], c["far"])
            cuts = list(range(0, H, 8)) + [H]
            scenes.append((c, S, tau, W, H, clipped, ex.map(_scene_rows, [(c, S, tau, W, H, a, b) for a, b in zip(cuts, cuts[1:])])))
        fx["scene_rule"], fx["cubes"], fx["scenes"] = list(rule), list(small), []
        for c, S, tau, W, H, clipped, rows in scenes:
            hs, total = hashlib.sha256(), 0
            for b, n in rows:
                hs.update(b)
                total += n
            fx["scenes"].append({**c, "expect": {"W": W, "H": H, "signal_sha256": sha_f64(S), "delay_sha256": sha_f64(tau),
                                                 "below": clipped[0], "above": clipped[1], "registrations": total, "cube_sha256": hs.hexdigest()}})

    # one case per line
    lines = []
    for k, v in fx.items():
        if isinstance(v, list) and k != "split_cubes":
            lines.append(json.dumps(k) + ": [\n" + ",\n".join(json.dumps(x, separators=(",", ":"), allow_nan=False) for x in v) + "\n]")
        else:
            lines.append(json.dumps(k) + ": " + json.dumps(v))
    PNG_DIR.mkdir(parents=True, exist_ok=True)
    for old in PNG_DIR.glob("*.png"):
        if old.name not in files:
            print(f"  note: {old.name} is not a fixture any more; remove it by hand")
    for name, (b, _, _) in files.items():
        (PNG_DIR / name).write_bytes(b)
    FIXTURES.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")
    print("  " + ", ".join(f"{k} {len(v)}" for k, v in fx.items() if isinstance(v, list)))
    print(f"  wrote {FIXTURES.relative_to(REPO)} ({FIXTURES.stat().st_size:,} bytes) and {len(files)} files in {PNG_DIR.relative_to(REPO)}/")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fixtures", action="store_true", help="write the parity fixtures")
    args = ap.parse_args()
    print("The planning session's test vectors (stage SS-A, T1):")
    if check_vectors():
        sys.exit("FAIL: the test vectors are not reproduced; nothing written")
    if args.fixtures:
        write_fixtures()
