/* The Scene simulator's rules (WEBSITE_BUILD_STATUS.md 3.9) in JavaScript.
 * Stage SS-A.
 *
 * It mirrors tools/scene_model.py, the one definition; the thirteenth gate
 * (tools/check_scene_sampler.js) makes it reproduce that file's fixtures bit
 * for bit. So the order of the floating-point operations is part of the rule:
 * do not reorder a sum or a product here.
 *
 *   - the scene rule: image and depth map -> signal map and delay map;
 *   - the reader for grey PNG files with 8 or 16 bits;
 *   - the sampling rule: maps, table, B, N, seed -> histogram cube.
 *
 * ONE FILE, THREE USERS, no DOM access. A page and a Worker load it after
 * explorer-model.js (<script> or importScripts) and get MarsSceneModel; Node
 * gets it from require(). The tables and the lookup come from
 * MarsExplorerModel. In a Worker:
 *
 *     importScripts("explorer-model.js", "scene-model.js");
 *     var P = MarsSceneModel.prepare(table, B);        // per (table, B)
 *     var info = MarsSceneModel.sampleRows(P, {        // rows r0 .. r1 - 1
 *       W: W, H: H, N: N, seed: seed, S: signalMap, tau: delayMap,
 *       r0: r0, r1: r1, firstRow: r0,                  // cube[0] is row r0
 *       cube: new Uint16Array((r1 - r0) * W * table.nBins),
 *       counts: new Int32Array((r1 - r0) * W) });
 *
 * Any split of the rows gives the same cube: a pixel's draws depend only on
 * (table, B, N, seed, pixel index, its signal, its delay).
 *
 * log, exp and cos are written out below instead of taken from Math: those
 * differ in the last bit between engines (and from Python).
 *
 * Units: times in ns, depths in m, S and B in photons arriving per laser cycle.
 */
(function (root, factory) {
  "use strict";
  if (typeof module === "object" && module.exports) module.exports = factory(require("./explorer-model.js"));
  else root.MarsSceneModel = factory(root.MarsExplorerModel);
})(typeof self !== "undefined" ? self : this, function (M) {
  "use strict";

  var C_M_PER_NS = 0.299792458;   /* speed of light */
  var LONG_SIDE = 128;            /* the cube's long side, pixels */
  var MIN_SIDE = 8;               /* below this an image is refused */
  var TWO32 = 4294967296;
  var rint = M.rint;

  /* an input the rules refuse; .reason is for the page */
  function refuse(reason) { var e = new Error(reason); e.refused = true; e.reason = reason; return e; }

  /* ------------------------------------------ log, exp, cos in + - * / only
   * After fdlibm (e_log.c, e_exp.c, k_cos.c, k_sin.c, e_rem_pio2.c):
   *   Copyright (C) 1993, 2004 by Sun Microsystems, Inc. All rights reserved.
   *   Permission to use, copy, modify, and distribute this software is freely
   *   granted, provided that this notice is preserved. */
  var LN2_HI = 6.93147180369123816490e-01, LN2_LO = 1.90821492927058770002e-10;
  var SQRT_HALF = 0.7071067811865476;
  var bits = new DataView(new ArrayBuffer(8));

  /* natural logarithm of a positive, normal, finite x */
  function log(x) {
    bits.setFloat64(0, x);
    var top = bits.getUint32(0), k = (top >>> 20) - 1022;            /* x = m 2^k, 0.5 <= m < 1 */
    bits.setUint32(0, (top & 0x000FFFFF) | 0x3FE00000);
    var m = bits.getFloat64(0);
    if (m < SQRT_HALF) { m = m * 2; k = k - 1; }
    var f = m - 1, hfsq = 0.5 * f * f, s = f / (2 + f), z = s * s, w = z * z;
    var t1 = w * (3.999999999940941908e-01 + w * (2.222219843214978396e-01 + w * 1.531383769920937332e-01));
    var t2 = z * (6.666666666666735130e-01 + w * (2.857142874366239149e-01 +
             w * (1.818357216161805012e-01 + w * 1.479819860511658591e-01)));
    var r = t2 + t1;
    return s * (hfsq + r) + k * LN2_LO - hfsq + f + k * LN2_HI;
  }

  /* e^x for |x| < 700 */
  function exp(x) {
    if (!(Math.abs(x) < 700)) throw new RangeError("exp: argument out of range");
    var k = Math.trunc(1.44269504088896338700e+00 * x + (x >= 0 ? 0.5 : -0.5));
    var hi = x - k * LN2_HI, lo = k * LN2_LO, r = hi - lo, t = r * r;
    var c = r - t * (1.66666666666666019037e-01 + t * (-2.77777777770155933842e-03 +
            t * (6.61375632143793436117e-05 + t * (-1.65339022054652515390e-06 +
            t * 4.13813679705723846039e-08))));
    var y = 1 + (r * c / (2 - c) - lo + hi);
    bits.setUint32(0, (k + 1023) << 20); bits.setUint32(4, 0);       /* 2^k */
    return y * bits.getFloat64(0);
  }

  /* cos x for 0 <= x <= 7 (the sampler's argument is 2 pi u, 0 <= u < 1) */
  function cos(x) {
    if (!(x >= 0 && x <= 7)) throw new RangeError("cos: argument out of range");
    var n = Math.floor(x * 6.36619772367581382433e-01 + 0.5);
    var t = x - n * 1.57079632673412561417e+00, w = n * 6.07710050630396597660e-11, r = t - w;
    w = n * 2.02226624879595063154e-21 - ((t - r) - w);
    var a = r - w, b = (r - a) - w, z = a * a, p, y;                 /* x - n pi/2 = a + b */
    w = z * z;
    if (n % 2 === 0) {
      p = z * (4.16666666666666019037e-02 + z * (-1.38888888888741095749e-03 + z * 2.48015872894767294178e-05)) +
          w * w * (-2.75573143513906633035e-07 + z * (2.08757232129817482790e-09 + z * -1.13596475577881948265e-11));
      var hz = 0.5 * z;
      w = 1 - hz;
      y = w + (((1 - w) - hz) + (z * p - a * b));
      return n % 4 === 0 ? y : -y;
    }
    p = 8.33333333332248946124e-03 + z * (-1.98412698298579493134e-04 + z * 2.75573137070700676789e-06) +
        z * w * (-2.50507602534068634195e-08 + z * 1.58969099521155010221e-10);
    var v = z * a;
    y = a - ((z * (0.5 * b - v * p) - b) - v * -1.66666666666666324348e-01);
    return n % 4 === 1 ? -y : y;
  }

  function clamp(x, lo, hi) { return x < lo ? lo : x > hi ? hi : x; }

  /* how many values the sampler would move to an edge of [lo, hi] */
  function countClamped(map, lo, hi) {
    var n = 0;
    for (var k = 0; k < map.length; k++) if (map[k] < lo || map[k] > hi) n++;
    return n;
  }

  /* ------------------------------------------------------- the scene rule
   * Maps are Float64Arrays in row order; NaN is a missing depth. */

  /* { W, H } of the cube for an image of w x h: long side at most 128, never enlarged */
  function fitSize(w, h) {
    var s = Math.min(1, LONG_SIDE / Math.max(w, h)), W = rint(w * s), H = rint(h * s);
    if (!(W >= MIN_SIDE && H >= MIN_SIDE)) throw refuse("the image is too small or too narrow");
    return { W: W, H: H };
  }

  function luma(r, g, b) { return 0.299 * r + 0.587 * g + 0.114 * b; }

  /* the luma of an RGBA image (canvas ImageData.data); alpha ignored */
  function lumaMap(rgba) {
    var n = rgba.length >> 2, o = new Float64Array(n);
    for (var k = 0; k < n; k++) o[k] = luma(rgba[4 * k], rgba[4 * k + 1], rgba[4 * k + 2]);
    return o;
  }

  /* For each of N output samples over n source samples: the first source index,
     the covered shares, the covered length. Output i covers
     [(i n) / N, ((i + 1) n) / N); source j its share min(j + 1, b) - max(j, a). */
  function boxWeights(n, N) {
    var out = [];
    for (var i = 0; i < N; i++) {
      var a = (i * n) / N, b = ((i + 1) * n) / N, j0 = Math.floor(a), j1 = Math.min(n, Math.ceil(b));
      var ws = new Float64Array(j1 - j0);
      for (var j = j0; j < j1; j++) ws[j - j0] = Math.min(j + 1, b) - Math.max(j, a);
      out.push({ first: j0, w: ws, length: b - a });
    }
    return out;
  }

  /* exact box filter w x h -> W x H: along x first, then y, sums ascending.
     `row(y)` gives row y of the source, so an image never needs a full float copy */
  function reduceRows(row, w, h, W, H) {
    var wx = boxWeights(w, W), wy = boxWeights(h, H), tmp = new Float64Array(W * h), out = new Float64Array(W * H);
    var x, y, k, s, e, n;
    for (y = 0; y < h; y++) {
      var src = row(y);
      for (x = 0; x < W; x++) {
        e = wx[x]; n = e.w.length; s = 0;
        for (k = 0; k < n; k++) s += e.w[k] * src[e.first + k];
        tmp[y * W + x] = s / e.length;
      }
    }
    for (y = 0; y < H; y++) {
      e = wy[y]; n = e.w.length;
      for (x = 0; x < W; x++) {
        s = 0;
        for (k = 0; k < n; k++) s += e.w[k] * tmp[(e.first + k) * W + x];
        out[y * W + x] = s / e.length;
      }
    }
    return out;
  }

  function resampleArea(src, w, h, W, H) {
    return reduceRows(function (y) { return src.subarray(y * w, (y + 1) * w); }, w, h, W, H);
  }

  /* resampleArea(lumaMap(rgba), ...), one row of luma at a time */
  function resampleLuma(rgba, w, h, W, H) {
    var line = new Float64Array(w);
    return reduceRows(function (y) {
      for (var x = 0, q = 4 * y * w; x < w; x++, q += 4) line[x] = luma(rgba[q], rgba[q + 1], rgba[q + 2]);
      return line;
    }, w, h, W, H);
  }

  /* g = value / largest value; all 0 if the largest is 0. The input is the
     reduced luma, or the samples of an example's signal file */
  function relativeSignal(map) {
    var top = 0, o = new Float64Array(map.length), k;
    for (k = 0; k < map.length; k++) if (map[k] > top) top = map[k];
    if (top > 0) for (k = 0; k < map.length; k++) o[k] = map[k] / top;
    return o;
  }

  function signalMap(g, S) {
    var o = new Float64Array(g.length);
    for (var k = 0; k < g.length; k++) o[k] = S * g[k];
    return o;
  }

  /* the samples of a grey PNG as depth values; in a 16-bit file 0 is missing */
  function depthValues(png) {
    var o = Float64Array.from(png.samples);
    if (png.bitDepth === 16) for (var k = 0; k < o.length; k++) if (o[k] === 0) o[k] = NaN;
    return o;
  }

  function resampleNearest(src, w, h, W, H) {
    var o = new Float64Array(W * H);
    for (var y = 0; y < H; y++) {
      var ys = Math.min(h - 1, Math.floor((y + 0.5) * h / H));
      for (var x = 0; x < W; x++) o[y * W + x] = src[ys * w + Math.min(w - 1, Math.floor((x + 0.5) * w / W))];
    }
    return o;
  }

  /* Missing values (NaN) from the first known 4-neighbour (up, left, right,
     down), in rounds that read the values as they were when the round began.
     -> { depth, filled } */
  function fillDepth(d, W, H) {
    var o = Float64Array.from(d), todo = [], p, k;
    for (p = 0; p < W * H; p++) if (o[p] !== o[p]) todo.push(p);
    var n = todo.length;
    if (n === W * H) throw refuse("the depth map holds no measurement");
    while (todo.length) {
      var at = [], val = [], left = [];
      for (k = 0; k < todo.length; k++) {
        p = todo[k];
        var x = p % W, y = (p - x) / W, v = NaN;
        if (y > 0) v = o[p - W];
        if (v !== v && x > 0) v = o[p - 1];
        if (v !== v && x < W - 1) v = o[p + 1];
        if (v !== v && y < H - 1) v = o[p + W];
        if (v === v) { at.push(p); val.push(v); } else left.push(p);
      }
      for (k = 0; k < at.length; k++) o[at[k]] = val[k];
      todo = left;
    }
    return { depth: o, filled: n };
  }

  /* { rel, lo, hi, below, above }: 0 nearest .. 1 farthest. The range runs from
     the 0.5th to the 99.5th percentile, so a few stray values do not set it: of
     the n values in ascending order, lo is number k and hi number n - 1 - k,
     k = floor((n - 1) / 200). The `below` and `above` values outside are
     clipped. 0.5 everywhere if hi = lo. brightNear turns the clipped map round. */
  function relativeDepth(d, brightNear) {
    var n = d.length, v = Float64Array.from(d).sort(), cut = Math.floor((n - 1) / 200), lo = v[cut], hi = v[n - 1 - cut];
    var o = new Float64Array(n), below = 0, above = 0, k;
    for (k = 0; k < n; k++) {
      if (d[k] < lo) below++;
      if (d[k] > hi) above++;
      var r = hi === lo ? 0.5 : clamp((d[k] - lo) / (hi - lo), 0, 1);
      o[k] = brightNear ? 1 - r : r;
    }
    return { rel: o, lo: lo, hi: hi, below: below, above: above };
  }

  /* the nearest and farthest depth, m, in whole decimetres inside a delay range (ns) */
  function depthLimits(delayRange) {
    return { near: Math.ceil(10 * delayRange[0] * C_M_PER_NS / 2) / 10,
             far: Math.floor(10 * delayRange[1] * C_M_PER_NS / 2) / 10 };
  }

  function delayMap(rel, near, far) {
    var o = new Float64Array(rel.length);
    for (var k = 0; k < rel.length; k++) o[k] = (2 * (near + rel[k] * (far - near))) / C_M_PER_NS;
    return o;
  }

  /* ------------------------------------------------------------- grey PNG */

  var DAMAGED = "damaged file", crcTable = null;

  function crc32(u8, from, to) {
    var c, k, n;
    if (!crcTable) {
      crcTable = new Uint32Array(256);
      for (n = 0; n < 256; n++) { for (c = n, k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; crcTable[n] = c; }
    }
    for (c = 0xFFFFFFFF, k = from; k < to; k++) c = crcTable[(c ^ u8[k]) & 255] ^ (c >>> 8);
    return (c ^ 0xFFFFFFFF) >>> 0;
  }

  /* zlib bytes -> exactly `size` bytes, else damaged */
  function inflateTo(parts, size) {
    if (typeof DecompressionStream === "undefined") return Promise.reject(refuse("this browser cannot inflate the file"));
    var reader = new Blob(parts).stream().pipeThrough(new DecompressionStream("deflate")).getReader();
    var out = new Uint8Array(size), n = 0;
    function pump() {
      return reader.read().then(function (r) {
        if (r.done) { if (n !== size) throw refuse(DAMAGED); return out; }
        if (n + r.value.length > size) { reader.cancel().catch(function () {}); throw refuse(DAMAGED); }
        out.set(r.value, n); n += r.value.length;
        return pump();
      });
    }
    return pump().catch(function () { throw refuse(DAMAGED); });
  }

  function paeth(a, b, c) {
    var p = a + b - c, pa = Math.abs(p - a), pb = Math.abs(p - b), pc = Math.abs(p - c);
    return pa <= pb && pa <= pc ? a : pb <= pc ? b : c;
  }

  /* undo the row filters in place of `raw`; returns the bytes without the filter bytes */
  function unfilter(raw, h, stride, bpp) {
    var out = new Uint8Array(h * stride);
    for (var y = 0; y < h; y++) {
      var f = raw[y * (stride + 1)], src = y * (stride + 1) + 1, o = y * stride, up = o - stride;
      if (f > 4) throw refuse(DAMAGED);
      for (var i = 0; i < stride; i++) {
        var a = i >= bpp ? out[o + i - bpp] : 0, b = y > 0 ? out[up + i] : 0, p = 0;
        if (f === 1) p = a;
        else if (f === 2) p = b;
        else if (f === 3) p = (a + b) >> 1;
        else if (f === 4) p = paeth(a, b, i >= bpp && y > 0 ? out[up + i - bpp] : 0);
        out[o + i] = raw[src + i] + p;                               /* modulo 256 */
      }
    }
    return out;
  }

  /* Promise of { width, height, bitDepth, samples } for a grey PNG with 8 or
     16 bits (Uint8Array or Uint16Array). Colour type 0, not interlaced, all
     five filter types, any number of IDAT chunks. Other chunks are ignored: no
     gamma or colour correction. Rejects anything else with .reason. */
  function decodeGreyPng(bytes) {
    return Promise.resolve().then(function () {
      var sig = [137, 80, 78, 71, 13, 10, 26, 10], k;
      for (k = 0; k < 8; k++) if (bytes[k] !== sig[k]) throw refuse("not a PNG file");
      var dv = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength), pos = 8, idat = [], ended = false;
      var w = 0, h = 0, bitDepth = 0;
      while (pos + 12 <= bytes.length) {
        var n = dv.getUint32(pos), typ = String.fromCharCode(bytes[pos + 4], bytes[pos + 5], bytes[pos + 6], bytes[pos + 7]);
        var at = pos + 8;
        if (at + n + 4 > bytes.length) throw refuse(DAMAGED);
        if ((typ === "IHDR" || typ === "IDAT") && crc32(bytes, pos + 4, at + n) !== dv.getUint32(at + n)) throw refuse(DAMAGED);
        if (!bitDepth) {
          if (typ !== "IHDR" || n !== 13) throw refuse(DAMAGED);
          w = dv.getUint32(at); h = dv.getUint32(at + 4);
          if (bytes[at + 9] !== 0) throw refuse("not a greyscale PNG");
          if (bytes[at + 8] !== 8 && bytes[at + 8] !== 16) throw refuse("not 8 or 16 bits per pixel");
          if (bytes[at + 12] !== 0) throw refuse("interlaced");
          if (w === 0 || h === 0 || bytes[at + 10] !== 0 || bytes[at + 11] !== 0) throw refuse(DAMAGED);
          bitDepth = bytes[at + 8];
        } else if (typ === "IDAT") idat.push(bytes.subarray(at, at + n));
        else if (typ === "IEND") { ended = true; break; }
        pos = at + n + 4;
      }
      if (!bitDepth || !ended) throw refuse(DAMAGED);
      var bpp = bitDepth / 8, stride = w * bpp;
      if (h * (stride + 1) > 0x7FFFFFFF) throw refuse("the image is too large");
      return inflateTo(idat, h * (stride + 1)).then(function (raw) {
        var b = unfilter(raw, h, stride, bpp), s = b;
        if (bitDepth === 16) {
          s = new Uint16Array(w * h);
          for (var i = 0; i < s.length; i++) s[i] = b[2 * i] << 8 | b[2 * i + 1];
        }
        return { width: w, height: h, bitDepth: bitDepth, samples: s };
      });
    });
  }

  /* ----------------------------------------- random numbers, alias table */

  /* xoshiro128**, one stream per pixel, seeded from (seed, pixel index) */
  function Rng(seed, p) {
    var z = (seed ^ Math.imul(p + 1, 0x9E3779B9)) | 0, s = [0, 0, 0, 0];
    for (var k = 0; k < 4; k++) {
      z = (z + 0x9E3779B9) | 0;
      var t = Math.imul(z ^ (z >>> 16), 0x85EBCA6B);
      t = Math.imul(t ^ (t >>> 13), 0xC2B2AE35);
      s[k] = t ^ (t >>> 16);
    }
    this.a = s[0]; this.b = s[1]; this.c = s[2]; this.d = s[3];
  }
  Rng.prototype.u32 = function () {
    var b = this.b, r = Math.imul(b, 5);
    r = Math.imul((r << 7) | (r >>> 25), 9);
    var c = this.c ^ this.a, d = this.d ^ b;
    this.b = b ^ c;
    this.a ^= d;
    this.c = c ^ (b << 9);
    this.d = (d << 11) | (d >>> 21);
    return r >>> 0;
  };

  /* { q, alias } of a PMF */
  function alias(p) {
    var n = p.length, q = new Float64Array(n), al = new Int32Array(n), small = [], large = [], i;
    for (i = 0; i < n; i++) { q[i] = p[i] * n; (q[i] < 1 ? small : large).push(i); }
    while (small.length && large.length) {
      var s = small.pop(), l = large.pop();
      al[s] = l;
      q[l] = q[l] + q[s] - 1;
      (q[l] < 1 ? small : large).push(l);
    }
    while (small.length) q[small.pop()] = 1;
    while (large.length) q[large.pop()] = 1;
    return { q: q, alias: al };
  }

  /* the bin that the 32-bit number d picks */
  function aliasDraw(q, al, d) {
    var x = d / TWO32 * q.length, k = x | 0;
    return x - k < q[k] ? k : al[k];
  }

  /* ---------------------------------------------------- the sampling rule */

  function dot4(w, x, a, step) {
    return w[0] * x[a] + w[1] * x[a + step] + w[2] * x[a + 2 * step] + w[3] * x[a + 3 * step];
  }

  /* Everything that depends on (table, B) only. A line's alias table is built
     when it is first needed; `all` builds the 27 of them at once. */
  function prepare(table, B, all) {
    var t = table, nS = t.nS, nB = t.nB, Bc = clamp(B, t.B[0], t.B[nB - 1]);
    var cb = M.cell(t.B, Bc), j = cb.i, v = cb.u, lb = M.lagrange4(t.B, Bc, j), i, q;
    var lnCv2 = new Float64Array(nS * nB);
    for (q = 0; q < nS * nB; q++) lnCv2[q] = log(t.sigma2[q] / (t.mu[q] * t.mu[q]));
    var P = { table: t, B: Bc, clampedB: Bc !== B, j: j, q0: new Float64Array(nS), q1: new Float64Array(nS),
              Q: new Float64Array(nS), R: new Float64Array(nS), L: new Float64Array(nS), lines: new Array(nS).fill(null) };
    for (i = 0; i < nS; i++) {
      P.q0[i] = (1 - v) * t.rate[i * nB + j];
      P.q1[i] = v * t.rate[i * nB + j + 1];
      P.Q[i] = P.q0[i] + P.q1[i];
      P.R[i] = dot4(lb.w, t.rate, i * nB + lb.a, 1);
      P.L[i] = dot4(lb.w, lnCv2, i * nB + lb.a, 1);
    }
    if (all) for (i = 0; i < nS; i++) lineAlias(P, i);
    return P;
  }

  /* the timing PMF of S grid line i at the prepared B */
  function linePmf(P, i) {
    var t = P.table, p0 = M.decodePmf(t, i * t.nB + P.j), p1 = M.decodePmf(t, i * t.nB + P.j + 1);
    var p = new Float64Array(t.nBins), q0 = P.q0[i], q1 = P.q1[i], Q = P.Q[i];
    for (var k = 0; k < p.length; k++) p[k] = (q0 * p0[k] + q1 * p1[k]) / Q;
    return p;
  }

  function lineAlias(P, i) { return P.lines[i] || (P.lines[i] = alias(linePmf(P, i))); }

  /* A pixel's scalars: its S cell i, the count's mean and sd over N cycles, and
     p1, the probability that a photon comes from line i + 1 */
  function pixelScalars(P, S, N) {
    var t = P.table, Sc = clamp(S, t.S[0], t.S[t.nS - 1]), cs = M.cell(t.S, Sc), i = cs.i, u = cs.u;
    var ls = M.lagrange4(t.S, Sc, i), r = dot4(ls.w, P.R, ls.a, 1), l = dot4(ls.w, P.L, ls.a, 1), T = N * t.tr;
    return { i: i, mean: T * r, sd: Math.sqrt((T * r) * exp(l)),
             p1: (u * P.Q[i + 1]) / ((1 - u) * P.Q[i] + u * P.Q[i + 1]) };
  }

  /* Box-Muller from two 32-bit numbers */
  function normal(a, b) {
    var u1 = (a + 0.5) / TWO32, u2 = b / TWO32;
    return Math.sqrt(-2 * log(u1)) * cos((2 * Math.PI) * u2);
  }

  function drawCount(mean, sd, z) { return Math.max(0, rint(mean + sd * z)); }

  /* whole bins, 0 .. nBins - 1, that the delay moves the timing PMF by */
  function shiftOf(t, tau) {
    var k = M.shiftBins(tau, t.nBins, t.tauRef, t.tr) % t.nBins;
    return k < 0 ? k + t.nBins : k;
  }

  /* Rows [r0, r1) of the cube. job: W, H, N (laser cycles), seed (uint32), S and
     tau (maps of the whole scene), r0, r1, cube (Uint16Array) and counts
     (Int32Array), whose first row is firstRow (0 if absent). The rows are
     cleared first. -> { registrations, clampedS, clampedTau, clampedB }; the
     first three count these rows only. */
  function sampleRows(P, job) {
    var t = P.table, nb = t.nBins, W = job.W, N = job.N, first = (job.firstRow || 0) * W, cube = job.cube;
    var p0 = job.r0 * W, p1 = job.r1 * W, total = 0, nS = 0, nT = 0;
    var sLo = t.S[0], sHi = t.S[t.nS - 1], tLo = t.delayRange[0], tHi = t.delayRange[1];
    if (!(job.S.length === W * job.H && job.tau.length === W * job.H && job.r0 >= 0 && job.r1 <= job.H &&
          p0 >= first && cube.length >= (p1 - first) * nb && job.counts.length >= p1 - first))
      throw new RangeError("sampleRows: the maps or arrays do not fit the rows");
    cube.fill(0, (p0 - first) * nb, (p1 - first) * nb);
    for (var p = p0; p < p1; p++) {
      var S = job.S[p], tau = job.tau[p];
      if (S !== S || tau !== tau) throw new RangeError("sampleRows: signal or delay is not a number");
      if (S < sLo || S > sHi) nS++;
      if (tau < tLo || tau > tHi) nT++;
      var px = pixelScalars(P, S, N), g = new Rng(job.seed, p), a = g.u32(), b = g.u32();
      var n = drawCount(px.mean, px.sd, normal(a, b)), thr = px.p1 * TWO32;
      var lo = lineAlias(P, px.i), hi = lineAlias(P, px.i + 1);
      var q0 = lo.q, a0 = lo.alias, q1 = hi.q, a1 = hi.alias;
      var sh = shiftOf(t, clamp(tau, tLo, tHi)), base = (p - first) * nb;
      for (var c = 0; c < n; c++) {
        var k = g.u32() < thr ? aliasDraw(q1, a1, g.u32()) : aliasDraw(q0, a0, g.u32());
        k += sh;
        if (k >= nb) k -= nb;
        cube[base + k]++;
      }
      job.counts[p - first] = n;
      total += n;
    }
    return { registrations: total, clampedS: nS, clampedTau: nT, clampedB: P.clampedB };
  }

  /* What a pixel's histogram is on average: the table's count mean times the
     shifted timing PMF (Float64Array). S, B and tau are clamped as the sampler
     clamps them. A table number, not a draw. */
  function expectedHistogram(t, S, B, N, tau) {
    var q = M.lookup(t, clamp(S, t.S[0], t.S[t.nS - 1]), clamp(B, t.B[0], t.B[t.nB - 1]));
    var mean = M.countStats(q.mu, q.sigma2, N, t.tr).mean, nb = t.nBins, o = new Float64Array(nb);
    var sh = shiftOf(t, clamp(tau, t.delayRange[0], t.delayRange[1]));
    for (var k = 0; k < nb; k++) o[(k + sh) % nb] = mean * q.pmf[k];
    return o;
  }

  return {
    C_M_PER_NS: C_M_PER_NS, LONG_SIDE: LONG_SIDE, MIN_SIDE: MIN_SIDE,
    log: log, exp: exp, cos: cos, clamp: clamp, countClamped: countClamped,
    fitSize: fitSize, lumaMap: lumaMap, resampleArea: resampleArea, resampleLuma: resampleLuma,
    relativeSignal: relativeSignal, signalMap: signalMap, depthValues: depthValues,
    resampleNearest: resampleNearest, fillDepth: fillDepth, relativeDepth: relativeDepth,
    depthLimits: depthLimits, delayMap: delayMap, decodeGreyPng: decodeGreyPng,
    Rng: Rng, alias: alias, aliasDraw: aliasDraw, prepare: prepare, linePmf: linePmf, lineAlias: lineAlias,
    pixelScalars: pixelScalars, normal: normal, drawCount: drawCount, shiftOf: shiftOf,
    sampleRows: sampleRows, expectedHistogram: expectedHistogram
  };
});
