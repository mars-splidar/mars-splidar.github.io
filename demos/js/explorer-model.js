/* The Single-pixel explorer's model: the table format and the lookup rule of
 * WEBSITE_BUILD_STATUS.md 3.8, in JavaScript. Stage 03-B.
 *
 * ONE FILE, TWO USERS. The page (demos/index.html, through demos/js/explorer.js)
 * loads it as a classic script, which defines window.MarsExplorerModel. The
 * parity gate (tools/check_explorer_parity.js) loads the same file under Node
 * with require(), which returns the same object. No other copy of the rule
 * exists, in the page or in a test. It mirrors tools/explorer_model.py, the
 * one definition, and the gate checks it against the 371 cases that file made
 * (tools/fixtures/explorer_parity.json).
 *
 * No DOM access here. fetch, Blob and DecompressionStream are used by the
 * loader only, and exist in browsers and in Node >= 18.
 *
 * Units: times in ns. S and B are photons arriving per laser cycle. A PMF is a
 * probability per timing bin and sums to 1; a density is per ns,
 * pmf / bin_width. Bin i covers [i, i + 1) * bin_width and is timed at its
 * centre.
 */
(function (root, factory) {
  "use strict";
  var api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.MarsExplorerModel = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var T_R_NS = 100;          /* laser period */
  var TAU_REF_NS = 50;       /* the delay every stored PMF was computed at */
  var U16_MAX = 65535;
  var FORMAT_VERSION = 2;
  var LITTLE = new Uint8Array(new Uint16Array([1]).buffer)[0] === 1;

  /* ---------------------------------------------------------------- files */

  /* td075_sig2p0.bin.gz for t_d = 75 ns, sigma_t = 2 ns */
  function tableFilename(td, sig) {
    var t = String(Math.round(td)); while (t.length < 3) t = "0" + t;
    return "td" + t + "_sig" + sig.toFixed(1).replace(".", "p") + ".bin.gz";
  }

  function manifestEntry(manifest, td, sig) {
    var t = manifest.tables;
    for (var k = 0; k < t.length; k++)
      if (Math.abs(t[k].td_ns - td) < 1e-9 && Math.abs(t[k].sigma_t_ns - sig) < 1e-9) return t[k];
    throw new Error("no table for t_d = " + td + " ns, sigma_t = " + sig + " ns");
  }

  /* [lo, hi] of the delay, ns, for a pulse width (the manifest's keys are "0.2", "2", "5") */
  function delayRange(manifest, sig) {
    var r = manifest.delay.range_ns[String(sig)];
    if (!r) throw new Error("no delay range for sigma_t = " + sig);
    return [r[0], r[1]];
  }

  /* gzip bytes -> inflated bytes. A server that already inflated the file (it
     sent Content-Encoding: gzip) hands over the payload itself: no gzip magic. */
  function inflate(u8) {
    if (u8.length < 2 || u8[0] !== 0x1f || u8[1] !== 0x8b) return Promise.resolve(u8);
    if (typeof DecompressionStream === "undefined") return Promise.reject(new Error("no DecompressionStream"));
    var s = new Blob([u8]).stream().pipeThrough(new DecompressionStream("gzip"));
    var reader = s.getReader(), parts = [], n = 0;
    function pump() {
      return reader.read().then(function (r) {
        if (r.done) {
          var out = new Uint8Array(n), o = 0;
          for (var k = 0; k < parts.length; k++) { out.set(parts[k], o); o += parts[k].length; }
          return out;
        }
        parts.push(r.value); n += r.value.length;
        return pump();
      });
    }
    return pump();
  }

  function section(entry, name) {
    for (var k = 0; k < entry.layout.length; k++) if (entry.layout[k].name === name) return entry.layout[k];
    throw new Error(entry.file + ": no section " + name);
  }

  function f64(raw, sec, n) {
    var dv = new DataView(raw.buffer, raw.byteOffset, raw.byteLength), a = new Float64Array(n);
    for (var k = 0; k < n; k++) a[k] = dv.getFloat64(sec.offset + 8 * k, true);
    return a;
  }

  /* Inflated bytes -> a table. Checks the byte count and the layout against the
     manifest. The PMF codes stay a Uint16Array; a lookup decodes only the four
     corners it needs (a whole 1000-bin table as float64 would be 6 MB). */
  function decodeTable(raw, entry, manifest) {
    var g = manifest.grids, nS = g.S.length, nB = g.B.length, nb = entry.n_bins;
    if (raw.length !== entry.bytes_raw)
      throw new Error(entry.file + ": inflated to " + raw.length + " bytes, the manifest says " + entry.bytes_raw);
    var sp = section(entry, "pmf"), sx = section(entry, "pmf_max"), sm = section(entry, "mu"), ss = section(entry, "sigma2");
    if (sp.dtype !== "uint16" || sx.dtype !== "float64" || sm.dtype !== "float64" || ss.dtype !== "float64" ||
        sp.offset !== 0 || sp.shape[0] !== nS || sp.shape[1] !== nB || sp.shape[2] !== nb ||
        sx.offset < nS * nB * nb * 2 || ss.offset + 8 * nS * nB > raw.length)
      throw new Error(entry.file + ": layout does not match format version " + FORMAT_VERSION);
    var nc = nS * nB * nb, codes;
    if (LITTLE && raw.byteOffset % 2 === 0) codes = new Uint16Array(raw.buffer, raw.byteOffset, nc);
    else {
      var dv = new DataView(raw.buffer, raw.byteOffset, raw.byteLength);
      codes = new Uint16Array(nc);
      for (var k = 0; k < nc; k++) codes[k] = dv.getUint16(2 * k, true);
    }
    var mu = f64(raw, sm, nS * nB), sigma2 = f64(raw, ss, nS * nB), rate = new Float64Array(nS * nB),
        logCv2 = new Float64Array(nS * nB);
    for (var q = 0; q < nS * nB; q++) {
      if (!(mu[q] > 0 && isFinite(mu[q]) && sigma2[q] > 0 && isFinite(sigma2[q])))
        throw new Error(entry.file + ": mu or sigma2 not finite and positive");
      rate[q] = 1 / mu[q];
      logCv2[q] = Math.log(sigma2[q] / (mu[q] * mu[q]));
    }
    var tr = manifest.model.t_r_ns, bw = tr / nb, centers = new Float64Array(nb);
    for (var i = 0; i < nb; i++) centers[i] = (i + 0.5) * bw;
    return {
      td: entry.td_ns, sig: entry.sigma_t_ns, S: g.S.slice(), B: g.B.slice(), nS: nS, nB: nB, nBins: nb,
      codes: codes, pmfMax: f64(raw, sx, nS * nB), mu: mu, sigma2: sigma2, rate: rate, logCv2: logCv2,
      tr: tr, tauRef: manifest.model.tau_ref_ns, binWidth: bw, centers: centers,
      delayRange: delayRange(manifest, entry.sigma_t_ns), modelBins: manifest.model.model_bins
    };
  }

  /* The page's loader: fetch one table file, inflate it, decode it. */
  function fetchTable(baseUrl, manifest, td, sig, fetchImpl) {
    var e = manifestEntry(manifest, td, sig), f = fetchImpl || fetch;
    return f(baseUrl + e.file).then(function (r) {
      if (!r.ok) throw new Error(e.file + ": HTTP " + r.status);
      return r.arrayBuffer();
    }).then(function (buf) { return inflate(new Uint8Array(buf)); })
      .then(function (raw) { return decodeTable(raw, e, manifest); });
  }

  /* p = p_max (u / 65535)^2, then divided by its sum: one grid point's PMF */
  function decodePmf(t, q) {
    var nb = t.nBins, base = q * nb, pm = t.pmfMax[q], p = new Float64Array(nb), s = 0, k, c;
    for (k = 0; k < nb; k++) { c = t.codes[base + k] / U16_MAX; p[k] = pm * (c * c); s += p[k]; }
    for (k = 0; k < nb; k++) p[k] /= s;
    return p;
  }

  /* ---------------------------------------------------------- lookup rule */

  /* the cell g[i] <= x <= g[i + 1] and the fraction u across it (searchsorted, side "right") */
  function cell(g, x) {
    var n = g.length, i = 0;
    while (i < n && g[i] <= x) i++;
    i = Math.min(Math.max(i - 1, 0), n - 2);
    return { i: i, u: (x - g[i]) / (g[i + 1] - g[i]) };
  }

  /* first node a = clamp(i - 1, 0, n - 4) and the four Lagrange weights of a .. a + 3 */
  function lagrange4(g, x, i) {
    var n = g.length, a = Math.min(Math.max(i - 1, 0), n - 4), w = [0, 0, 0, 0];
    for (var k = 0; k < 4; k++) {
      var v = 1;
      for (var m = 0; m < 4; m++) if (m !== k) v *= (x - g[a + m]) / (g[a + k] - g[a + m]);
      w[k] = v;
    }
    return { a: a, w: w };
  }

  function inRange(t, S, B) {
    return S >= t.S[0] && S <= t.S[t.nS - 1] && B >= t.B[0] && B <= t.B[t.nB - 1];
  }

  /* (pmf, mu, sigma2) at the reference delay. Rule 2: the four corner PMFs
     mixed with the bilinear weights times each corner's rate 1/mu, normalised.
     Rule 3: r = 1/mu and l = ln(sigma2/mu^2), each with the tensor product of
     4-node Lagrange polynomials; mu = 1/r, sigma2 = e^l / r^2. Outside the
     grid the explorer offers nothing: this throws. */
  function lookup(t, S, B) {
    if (!inRange(t, S, B)) throw new RangeError("(S, B) = (" + S + ", " + B + ") is outside the table");
    var cs = cell(t.S, S), cb = cell(t.B, B), i = cs.i, j = cb.i, u = cs.u, v = cb.u, nB = t.nB, q = t.rate;
    var q00 = i * nB + j, q10 = (i + 1) * nB + j, q01 = i * nB + j + 1, q11 = (i + 1) * nB + j + 1;
    var w00 = ((1 - u) * (1 - v)) * q[q00], w10 = (u * (1 - v)) * q[q10],
        w01 = ((1 - u) * v) * q[q01], w11 = (u * v) * q[q11], den = w00 + w10 + w01 + w11;
    var p00 = decodePmf(t, q00), p10 = decodePmf(t, q10), p01 = decodePmf(t, q01), p11 = decodePmf(t, q11);
    var nb = t.nBins, pmf = new Float64Array(nb);
    for (var k = 0; k < nb; k++) pmf[k] = (w00 * p00[k] + w10 * p10[k] + w01 * p01[k] + w11 * p11[k]) / den;
    var ls = lagrange4(t.S, S, i), lb = lagrange4(t.B, B, j), r = 0, l = 0;
    for (var y = 0; y < 4; y++) {
      var ry = 0, ly = 0;
      for (var x = 0; x < 4; x++) {
        var e = (ls.a + x) * nB + lb.a + y;
        ry += ls.w[x] * t.rate[e]; ly += ls.w[x] * t.logCv2[e];
      }
      r += ry * lb.w[y]; l += ly * lb.w[y];
    }
    return { pmf: pmf, mu: 1 / r, sigma2: Math.exp(l) / (r * r) };
  }

  /* numpy's rint: round half to even */
  function rint(x) {
    var r = Math.round(x);
    if (Math.abs(x % 1) === 0.5 && r % 2 !== 0) r -= 1;
    return r;
  }

  /* Rule 4: the PMF at delay tau is the stored one rolled by rint((tau - 50) / bin_width) bins */
  function shiftBins(tau, nBins, tauRef, tr) {
    return rint((tau - (tauRef === undefined ? TAU_REF_NS : tauRef)) / ((tr === undefined ? T_R_NS : tr) / nBins));
  }

  function shift(pmf, tau, tauRef, tr) {
    var n = pmf.length, k = shiftBins(tau, n, tauRef, tr), o = new Float64Array(n);
    for (var i = 0; i < n; i++) o[(((i + k) % n) + n) % n] = pmf[i];
    return o;
  }

  /* the registered density (per ns) at delay tau, from a lookup's PMF */
  function registeredDensity(t, pmf, tau) {
    var o = shift(pmf, tau, t.tauRef, t.tr);
    for (var i = 0; i < o.length; i++) o[i] /= t.binWidth;
    return o;
  }

  /* mean and variance of the registrations in N cycles: N t_r / mu, N t_r sigma2 / mu^3 */
  function countStats(mu, sigma2, N, tr) {
    var T = N * (tr === undefined ? T_R_NS : tr);
    return { mean: T / mu, variance: T * sigma2 / (mu * mu * mu) };
  }

  /* without dead time every arriving photon is registered: mean = variance = N (S + B) */
  function poissonStats(S, B, N) {
    var m = N * (S + B);
    return { mean: m, variance: m };
  }

  /* Rule 5: the density without dead time at the bin centres,
     (S Normal(t; tau, sigma_t) + B / t_r) / (S + B). The pulse is not wrapped. */
  function arrivalDensity(t, S, B, tau) {
    var n = t.nBins, o = new Float64Array(n), sg = t.sig, c = sg * Math.sqrt(2 * Math.PI);
    for (var i = 0; i < n; i++) {
      var z = (t.centers[i] - tau) / sg;
      o[i] = (S * (Math.exp(-0.5 * z * z) / c) + B / t.tr) / (S + B);
    }
    return o;
  }

  /* four numbers that pin a drawn curve (tools/explorer_model.py curve_summary) */
  function curveSummary(d, centers, bw) {
    var n = d.length, k = 0, i, ss = 0, fm = 0, other = -Infinity;
    for (i = 1; i < n; i++) if (d[i] > d[k]) k = i;
    for (i = 0; i < n; i++) { ss += d[i] * d[i]; fm += centers[i] * d[i]; if (i !== k && d[i] > other) other = d[i]; }
    return { max: d[k], max_bin: k, max_unique: n === 1 || other < d[k] * (1 - 1e-9), sum_sq: ss, first_moment: fm * bw };
  }

  /* everything the page shows for one setting, from one table, as the fixtures record it */
  function explorerState(t, S, B, N, tau) {
    var q = lookup(t, S, B), c = countStats(q.mu, q.sigma2, N, t.tr);
    var reg = registeredDensity(t, q.pmf, tau), arr = arrivalDensity(t, S, B, tau);
    return {
      mu: q.mu, sigma2: q.sigma2, mean: c.mean, "var": c.variance,
      poisson_mean: poissonStats(S, B, N).mean,
      shift_bins: shiftBins(tau, t.nBins, t.tauRef, t.tr),
      registered: curveSummary(reg, t.centers, t.binWidth),
      arrival: curveSummary(arr, t.centers, t.binWidth)
    };
  }

  /* The computed sentence under the timing plots (guide 0.10), from the drawn
     curves. The registered peak is the largest registered bin inside the
     window around the delay, refined below one bin by a parabola through it
     and its neighbours (the concept's rule); the arrival peak is at the delay.
     The peak part is shown when S >= 0.7 and the maximum is inside the window. */
  function timingSummary(t, reg, arr, tau, half, S, mean, poissonMean) {
    var nb = t.nBins, bw = t.binWidth, amax = 0, i;
    for (i = 0; i < nb; i++) if (arr[i] > amax) amax = arr[i];
    var lo = Math.max(0, Math.floor((tau - half) / bw)), hi = Math.min(nb - 1, Math.ceil((tau + half) / bw)), ir = lo;
    for (i = lo; i <= hi; i++) if (reg[i] > reg[ir]) ir = i;
    var tp = (ir + 0.5) * bw;
    if (ir > 0 && ir < nb - 1) {
      var pa = reg[ir - 1], pb = reg[ir], pc = reg[ir + 1], d2 = pa - 2 * pb + pc;
      if (d2 < 0) tp += 0.5 * (pa - pc) / d2 * bw;
    }
    return {
      share: 100 * mean / poissonMean,
      showPeak: S >= 0.7 && ir > lo && ir < hi,
      peakShare: 100 * reg[ir] / amax,
      earlier: tau - tp
    };
  }

  /* ------------------------------------------- displayed precision (T4) */

  function sig(x, n) { return x.toLocaleString("en-US", { maximumSignificantDigits: n }); }
  function fixed(x, d) { return x.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d }); }

  var fmt = {
    sig: sig,
    fixed: fixed,
    mean: function (x) { return sig(x, 3); },          /* MaRS mean */
    variance: function (x) { return sig(x, 2); },      /* MaRS variance */
    mu: function (x) { return sig(x, 3); },            /* mu, ns */
    sigma2: function (x) { return sig(x, 2); },        /* sigma^2, ns^2 */
    poisson: function (x) { return sig(x, 3); },       /* Poisson mean, variance, SD */
    /* registered share of the arriving photons: whole percent, one decimal below 10 % */
    share: function (p) { return Number(fixed(p, 1).replace(/,/g, "")) < 10 ? fixed(p, 1) : fixed(p, 0); },
    peakShare: function (p) { return fixed(p, 0); },   /* registered peak, % of the arrival peak's height */
    /* the peak shift: one decimal, two for the 0.2 ns pulse; "at the same time" when it rounds to 0 */
    peakShift: function (earlier, sigmaT) {
      var d = sigmaT < 1 ? 2 : 1, txt = fixed(Math.abs(earlier), d);
      if (Number(txt) === 0) return { dir: "same", text: "" };
      return { dir: earlier > 0 ? "earlier" : "later", text: txt };
    },
    sb: function (x) { return fixed(x, 2); },          /* S, B */
    delay: function (x) { return fixed(x, 1); },       /* tau, ns */
    cycles: function (n) { return Math.round(n).toLocaleString("en-US"); }  /* N */
  };

  /* The sentence under the timing plots (guide 0.10), from timingSummary's
     result, as the page shows it: the numbers in <b>. The page strips the tags
     for its live region; the parity gate checks the twelve example sentences.
     (Moved here from demos/js/explorer.js in 03-C, unchanged, so that the gate
     tests the page's own template.) */
  function timingSentence(sm, sigmaT) {
    var txt = "Registered: <b>" + fmt.share(sm.share) + " %</b> of the arriving photons.";
    if (sm.showPeak) {
      var ps = fmt.peakShift(sm.earlier, sigmaT);
      txt += " Registered peak: <b>" + fmt.peakShare(sm.peakShare) + " %</b> of the arrival peak's height";
      txt += ps.dir === "same" ? ", at the same time." : ", <b>" + ps.text + " ns</b> " + ps.dir + ".";
    }
    return txt;
  }

  return {
    T_R_NS: T_R_NS, TAU_REF_NS: TAU_REF_NS, U16_MAX: U16_MAX, FORMAT_VERSION: FORMAT_VERSION,
    tableFilename: tableFilename, manifestEntry: manifestEntry, delayRange: delayRange,
    inflate: inflate, decodeTable: decodeTable, fetchTable: fetchTable, decodePmf: decodePmf,
    cell: cell, lagrange4: lagrange4, inRange: inRange, lookup: lookup,
    rint: rint, shiftBins: shiftBins, shift: shift, registeredDensity: registeredDensity,
    countStats: countStats, poissonStats: poissonStats, arrivalDensity: arrivalDensity,
    curveSummary: curveSummary, explorerState: explorerState, timingSummary: timingSummary,
    timingSentence: timingSentence, fmt: fmt
  };
});
