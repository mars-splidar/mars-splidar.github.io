/* The Single-pixel explorer (guide 0.10), stage 03-B: the page's behaviour.
 *
 * Drawing, the sweep and the read-outs are ported from the approved concept
 * (build_instructions/review/concepts/explorer/index.html). Every number comes
 * from js/explorer-model.js (window.MarsExplorerModel): the table loader, the
 * lookup rule of WEBSITE_BUILD_STATUS.md 3.8 and the displayed precision. This
 * file holds no copy of the rule.
 *
 * TABLES. manifest.json first, then one table per (t_d, sigma_t) when it is
 * first needed, kept in memory. While the table for the controls' setting
 * loads, the last curves stay, dimmed, and nothing is drawn from another
 * table. If it fails (a fetch, the inflate, the byte count, or no
 * DecompressionStream), a plain message replaces the plots.
 *
 * DRAWING. Every change marks what it touches and asks for one animation
 * frame; a frame draws what was marked. No loop runs while nothing moves.
 */
(function () {
  "use strict";

  var M = window.MarsExplorerModel;
  var root = document.getElementById("explorer-root");
  if (!root || !M || root._marsExplorer) return;
  root._marsExplorer = true;

  var BASE = root.getAttribute("data-tables") || "data/tables/";
  var TD = [15, 30, 45, 60, 75, 90, 105], SIGS = [0.2, 2, 5], HALF = [3, 12, 25];
  var KSTEP = 0.4;                   /* the delay moves in whole 0.4 ns steps */
  var C = { green: "#0E7A46", red: "#B03A2E", grey: "#5A5A5A", dark: "#1F1F1F", frame: "#7b817d",
            grid: "#e9ecea", delay: "#444", aged: "#8E6F3E", agedText: "#806438" };
  var FONT = '"IBM Plex Sans", "IBM Plex Sans Fallback", Arial, sans-serif', MATH = '"STIX Two Text", "Times New Roman", serif';
  var DASH = [6, 3];
  var PRESETS = {
    pile:   { s: 2.2, b: 8.2, note: "Background photons that arrive early in the period blind the detector before the return. The registered peak is lower than the arrival peak and sits earlier." },
    strong: { s: 9.2, b: 0.2, note: "A strong return fires the detector almost once per laser cycle, so the count barely fluctuates. A Poisson model predicts far more photons and far more spread." },
    bright: { s: 8.2, b: 8.2, note: "High signal and high background, the operating point of the count comparison on the project page." },
    low:    { s: 0.2, b: 0.2, note: "Even at 0.4 arriving photons per cycle, a 75 ns dead time removes a visible share of the counts." }
  };
  /* the default: Pile-up before the peak, delay 50 ns, Poisson comparison on */
  var st = { s: 2.2, b: 8.2, td: 4, sig: 1, n: 1000, k: 0, preset: "pile" };

  var $ = function (id) { return document.getElementById(id); };
  var inS = $("ex-in-s"), inB = $("ex-in-b"), inN = $("ex-in-n"), inTau = $("ex-in-tau"), inPois = $("ex-in-pois");
  var chips = Array.prototype.slice.call(document.querySelectorAll(".ex-chip"));
  var reduced = false;                 /* set by motion() below */
  var manifest = null, manifestFailed = false, tables = {}, lastQ = null;
  var hotTimer = null, sweep = null;

  /* ---------------------------------------------------------- frames */
  var TIME = 1, COUNT = 2, ALL = 3, dirty = 0, raf = 0;
  function schedule(f) { dirty |= f; if (!raf) raf = requestAnimationFrame(onFrame); }
  function onFrame() { raf = 0; var f = dirty; dirty = 0; render(f); }

  /* ---------------------------------------------------------- tables */
  function tableKey() { return TD[st.td] + "/" + SIGS[st.sig]; }
  function want(retry) {               /* the entry for the controls' setting, fetched if new;
                                          a failed one is fetched again only when chosen again */
    if (!manifest) return null;
    var k = tableKey(), e = tables[k];
    if (e && (e.state !== "failed" || !retry)) return e;
    e = tables[k] = { state: "loading", t: null };
    M.fetchTable(BASE, manifest, TD[st.td], SIGS[st.sig]).then(function (t) {
      e.state = "ready"; e.t = t; schedule(ALL);
    }, function (err) {
      e.state = "failed";
      if (window.console && console.warn) console.warn("MaRS explorer:", err);
      schedule(ALL);
    });
    return e;
  }

  /* ---------------------------------------------------------- controls */
  function kRange(sigIdx) {            /* the slider's whole steps for the manifest's delay range */
    var r = M.delayRange(manifest, SIGS[sigIdx]);
    return [Math.round((r[0] - M.TAU_REF_NS) / KSTEP), Math.round((r[1] - M.TAU_REF_NS) / KSTEP)];
  }
  function tauOf(k) { return (10 * M.TAU_REF_NS + 4 * k) / 10; }   /* 50 + 0.4 k, without drift */
  function snap(v, lo, hi) { return Math.min(hi, Math.max(lo, Math.round(v * 20) / 20)); }
  function nFromSlider(v) { var n = Math.pow(10, v), q = n < 1000 ? 10 : n < 10000 ? 100 : 1000; return Math.round(n / q) * q; }

  function segment(id, values, onpick) {
    values.forEach(function (v, i) {
      var b = document.createElement("button");
      b.type = "button"; b.textContent = String(v); b.setAttribute("aria-label", v + " nanoseconds");
      b.setAttribute("aria-pressed", "false");
      b.addEventListener("click", function () { onpick(i); });
      $(id).appendChild(b);
    });
  }
  segment("ex-seg-td", TD, function (i) { st.td = i; st.preset = null; want(true); schedule(ALL); });
  segment("ex-seg-sig", SIGS, function (i) {
    stopSweep(); st.sig = i; st.preset = null;
    if (manifest) { var r = kRange(i); st.k = Math.max(r[0], Math.min(r[1], st.k)); }   /* clamp the delay */
    want(true); schedule(ALL);
  });

  /* ---------------------------------------------------------- maths for the count plot */
  function erf(x) { var s = x < 0 ? -1 : 1; x = Math.abs(x); var t = 1 / (1 + 0.3275911 * x);
    return s * (1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x)); }
  function Phi(z) { return 0.5 * (1 + erf(z / Math.SQRT2)); }
  function lgamma(x) { var g = 7, c = [0.99999999999980993, 676.5203681218851, -1259.1392167224028, 771.32342877765313, -176.61502916214059, 12.507343278686905, -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7];
    x -= 1; var a = c[0], t = x + g + 0.5; for (var i = 1; i < g + 2; i++) a += c[i] / (x + i);
    return 0.5 * Math.log(2 * Math.PI) + (x + 0.5) * Math.log(t) - t + Math.log(a); }
  var F = M.fmt;                       /* displayed precision (T4): the model file's one definition */

  /* ---------------------------------------------------------- canvas: plots drawn like a paper figure */
  function setup(cv) {
    var r = cv.getBoundingClientRect(), d = window.devicePixelRatio || 1;
    var w = Math.round(r.width * d), h = Math.round(r.height * d);
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
    var ctx = cv.getContext("2d"); ctx.setTransform(d, 0, 0, d, 0, 0); ctx.clearRect(0, 0, r.width, r.height);
    return { ctx: ctx, w: r.width, h: r.height };
  }
  function ticks(lo, hi, n) {
    var span = hi - lo, step = Math.pow(10, Math.floor(Math.log10(span / n))), e = span / n / step;
    step *= e >= 5 ? 5 : e >= 2 ? 2 : 1;
    var out = [], v = Math.ceil(lo / step - 1e-9) * step;
    for (; v <= hi + 1e-9; v += step) out.push(Math.round(v / step) * step);
    out.step = step; return out;
  }
  function tickFmt(t) { var d = Math.max(0, -Math.floor(Math.log10(t.step) + 1e-9)); return function (v) { return v === 0 ? "0" : v.toFixed(d); }; }
  function frame(ctx, L, Tp, W, H, xt, yt, X, Y, xfmt, yfmt, xlab) {
    ctx.font = "12px " + FONT; ctx.lineWidth = 1; ctx.fillStyle = C.grey;
    ctx.strokeStyle = C.grid;
    yt.forEach(function (v) { if (Y(v) > Tp + 1) { ctx.beginPath(); ctx.moveTo(L, Math.round(Y(v)) + 0.5); ctx.lineTo(L + W, Math.round(Y(v)) + 0.5); ctx.stroke(); } });
    ctx.strokeStyle = C.frame; ctx.strokeRect(L + 0.5, Tp + 0.5, W, H);
    ctx.textAlign = "right"; ctx.textBaseline = "middle";
    yt.forEach(function (v) { var y = Math.round(Y(v)) + 0.5; ctx.beginPath(); ctx.moveTo(L, y); ctx.lineTo(L + 4, y); ctx.stroke(); ctx.fillText(yfmt(v), L - 6, y); });
    ctx.textAlign = "center"; ctx.textBaseline = "top";
    xt.forEach(function (v) { var x = Math.round(X(v)) + 0.5; ctx.beginPath(); ctx.moveTo(x, Tp + H); ctx.lineTo(x, Tp + H - 4); ctx.stroke(); ctx.fillText(xfmt(v), x, Tp + H + 5); });
    ctx.fillStyle = C.dark; ctx.fillText(xlab, L + W / 2, Tp + H + 19);
  }
  function stepPath(ctx, X, Y, arr, x0, dx, i0, i1) {
    ctx.beginPath();
    for (var i = i0; i <= i1; i++) { var xa = X(x0 + i * dx), xb = X(x0 + (i + 1) * dx), y = Y(arr[i]);
      if (i === i0) ctx.moveTo(xa, y); else ctx.lineTo(xa, y); ctx.lineTo(xb, y); }
  }
  function curves(ctx, X, Y, reg, arr, showArr, x0, dx, i0, i1, L, Tp, W, H) {
    ctx.save(); ctx.beginPath(); ctx.rect(L, Tp, W, H); ctx.clip();
    stepPath(ctx, X, Y, reg, x0, dx, i0, i1); ctx.lineTo(X(x0 + (i1 + 1) * dx), Y(0)); ctx.lineTo(X(x0 + i0 * dx), Y(0)); ctx.closePath();
    ctx.fillStyle = "rgba(14,122,70,0.15)"; ctx.fill();
    if (showArr) { stepPath(ctx, X, Y, arr, x0, dx, i0, i1); ctx.setLineDash(DASH); ctx.strokeStyle = C.red; ctx.lineWidth = 1.8; ctx.lineJoin = "round"; ctx.stroke(); ctx.setLineDash([]); }
    stepPath(ctx, X, Y, reg, x0, dx, i0, i1); ctx.strokeStyle = C.green; ctx.lineWidth = 2.2; ctx.lineJoin = "round"; ctx.stroke();
    ctx.restore();
  }
  function delayMark(ctx, x, Tp, H) {
    ctx.setLineDash([2, 3]); ctx.strokeStyle = C.delay; ctx.lineWidth = 1.2; ctx.beginPath(); ctx.moveTo(x, Tp); ctx.lineTo(x, Tp + H); ctx.stroke(); ctx.setLineDash([]);
    ctx.fillStyle = C.delay; ctx.font = "italic 14px " + MATH; ctx.textAlign = "center"; ctx.textBaseline = "bottom"; ctx.fillText("\u03c4", x, Tp - 2);
  }

  /* ---------------------------------------------------------- timing plots */
  function drawTime(t, reg, arr, tau, showArr, ymax) {
    var g = setup($("ex-cv-time")), ctx = g.ctx, L = 44, R = 16, Tp = 24, Bm = 36, W = g.w - L - R, H = g.h - Tp - Bm, n = reg.length, bw = t.binWidth, TR = t.tr;
    var X = function (x) { return L + x / TR * W; }, Y = function (v) { return Tp + H - v / ymax * H; }, yt = ticks(0, ymax, 4);
    frame(ctx, L, Tp, W, H, [0, 20, 40, 60, 80, 100], yt, X, Y, String, tickFmt(yt), "Time in the laser period (ns)");
    curves(ctx, X, Y, reg, arr, showArr, 0, bw, 0, n - 1, L, Tp, W, H);
    delayMark(ctx, X(tau), Tp, H);
    /* the dead-time scale bar inside the plot, drawn to length */
    var td = t.td, x0 = X(0) + 8, x1 = Math.min(X(td), L + W - 6), yb = Tp + 13;
    ctx.strokeStyle = C.aged; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(x0, yb); ctx.lineTo(x1, yb); ctx.moveTo(x0, yb - 4); ctx.lineTo(x0, yb + 4);
    if (td <= TR) { ctx.moveTo(x1, yb - 4); ctx.lineTo(x1, yb + 4); } else { ctx.moveTo(x1 - 5, yb - 4); ctx.lineTo(x1, yb); ctx.lineTo(x1 - 5, yb + 4); }
    ctx.stroke();
    ctx.font = "500 12px " + FONT; var lab = "dead time " + td + " ns", lw = ctx.measureText(lab).width;
    ctx.fillStyle = "#fff"; ctx.fillRect(x0 + 8, yb - 8, lw + 8, 16); ctx.fillStyle = C.agedText; ctx.textAlign = "left"; ctx.textBaseline = "middle"; ctx.fillText(lab, x0 + 12, yb + 0.5);
  }
  function drawDetail(t, reg, arr, tau, showArr, ymax, half) {
    var g = setup($("ex-cv-detail")), ctx = g.ctx, L = 44, R = 8, Tp = 24, Bm = 36, W = g.w - L - R, H = g.h - Tp - Bm, n = reg.length, bw = t.binWidth;
    var X = function (d) { return L + (d + half) / (2 * half) * W; }, Y = function (v) { return Tp + H - v / ymax * H; }, yt = ticks(0, ymax, 4), xt = ticks(-half, half, 4);
    frame(ctx, L, Tp, W, H, xt, yt, X, Y, function (v) { return (v > 0 ? "+" : v < 0 ? "\u2212" : "") + Math.abs(v); }, tickFmt(yt), "Time relative to the delay (ns)");
    var i0 = Math.max(0, Math.floor((tau - half) / bw) - 1), i1 = Math.min(n - 1, Math.ceil((tau + half) / bw) + 1);
    curves(ctx, X, Y, reg, arr, showArr, -tau, bw, i0, i1, L, Tp, W, H);
    delayMark(ctx, X(0), Tp, H);
  }

  /* ---------------------------------------------------------- count plot */
  function drawCount(m, v, pm, showP) {
    var g = setup($("ex-cv-count")), ctx = g.ctx, L = 48, R = 12, Tp = 8, Bm = 36, W = g.w - L - R, H = g.h - Tp - Bm, i, k;
    var sd = Math.sqrt(v), sdp = Math.sqrt(pm), half = Math.max(5 * sd, 4);
    var lo = Math.floor(m - half), hi = Math.ceil(m + half);
    var pIn = showP && Math.abs(pm - m) < 9 * Math.max(sd, sdp);
    if (pIn) { lo = Math.min(lo, Math.floor(pm - 4.5 * sdp)); hi = Math.max(hi, Math.ceil(pm + 4.5 * sdp)); }
    lo = Math.max(0, lo);
    var n = hi - lo + 1, mars = new Float64Array(n), pois = pIn ? new Float64Array(n) : null, ymax = 0;
    for (i = 0; i < n; i++) { k = lo + i; mars[i] = Phi((k + 0.5 - m) / sd) - Phi((k - 0.5 - m) / sd); ymax = Math.max(ymax, mars[i]);
      if (pois) { pois[i] = Math.exp(k * Math.log(pm) - pm - lgamma(k + 1)); ymax = Math.max(ymax, pois[i]); } }
    ymax *= 1.12;
    var X = function (c) { return L + (c - (lo - 0.5)) / n * W; }, Y = function (p) { return Tp + H - p / ymax * H; }, yt;
    var xfmt = function (x) { return F.fixed(x, 0); }, nt = W < 320 ? 4 : 6, W0 = W, xt, mw;
    ctx.font = "12px " + FONT;                    /* the tick labels' font, to measure them */
    for (;;) {
      xt = ticks(lo, hi, nt).filter(function (x) { return x === Math.round(x); });
      W = W0;
      /* 03-C (D2): a tick label stays centred on its tick and inside the canvas.
         If the last one would cross the right edge, the plot area is narrowed
         just enough for it (by a few px, and only in those states). */
      if (xt.length) {
        var xl = xt[xt.length - 1], fl = (xl - (lo - 0.5)) / n, wl = ctx.measureText(xfmt(xl)).width;
        W = Math.min(W0, (g.w - 1 - wl / 2 - L) / fl);
      }
      /* 03-C: no two labels overlap. Six- and seven-digit counts (N up to
         100,000) are 40 to 46 px wide; ask for fewer ticks until neighbouring
         labels are at least 8 px apart. */
      mw = 0; xt.forEach(function (x) { mw = Math.max(mw, ctx.measureText(xfmt(x)).width); });
      if (xt.length < 2 || nt <= 2 || (xt[1] - xt[0]) / n * W >= mw + 8) break;
      nt--;
    }
    var box = showP && !pIn;           /* the Poisson distribution is off the plot: a box says where it is */
    if (box) {
      var right = pm > m, txt = "Poisson: " + F.poisson(pm) + " \u00b1 " + F.poisson(sdp);
      txt = right ? txt + "  \u2192" : "\u2190  " + txt;
      ctx.font = "500 12px " + FONT;
      var bwid = Math.ceil(ctx.measureText(txt).width) + 12, bx = right ? L + W - bwid - 8 : L + 8, by = Tp + 8;
      /* 03-C: the box never covers the y-axis labels. At 320 px a long label
         (N near 100,000) is wider than the plot area: the box then starts just
         inside the frame and runs into the right margin, inside the canvas. */
      bx = Math.max(bx, L + 2);
      /* 03-D (R1): if the MaRS line (2.2 px wide) would pass under the box
         (its border 1.2 px wide), the plot's top is raised just enough that
         the line stays 4 px below the box, under it and within 4 px either
         side of it. Otherwise the top stays at 1.12 x the peak. */
      var top = 0, near = 0, bb = by + 21.1, xa, xb;
      for (i = 0; i < n; i++) {
        xa = X(lo + i - 0.5) - 1.1; xb = X(lo + i + 0.5) + 1.1;
        if (xb >= bx - 0.1 && xa <= bx + bwid + 1.1) top = Math.max(top, mars[i]);
        if (xb >= bx - 4.1 && xa <= bx + bwid + 5.1) near = Math.max(near, mars[i]);
      }
      if (Y(top) - 1.1 < bb) ymax = near * H / (Tp + H - (bb + 4 + 1.1));
    }
    yt = ticks(0, ymax, 4);
    frame(ctx, L, Tp, W, H, xt, yt, X, Y, xfmt, tickFmt(yt), "Registrations per exposure");
    curves(ctx, X, Y, mars, pois, !!pois, lo - 0.5, 1, 0, n - 1, L, Tp, W, H);
    if (box) {
      ctx.font = "500 12px " + FONT;
      ctx.fillStyle = "#fff"; ctx.fillRect(bx, by, bwid, 20); ctx.setLineDash(DASH); ctx.strokeStyle = C.red; ctx.lineWidth = 1.2; ctx.strokeRect(bx + 0.5, by + 0.5, bwid, 20); ctx.setLineDash([]);
      ctx.fillStyle = C.red; ctx.textAlign = "left"; ctx.textBaseline = "middle"; ctx.fillText(txt, bx + 6, by + 10.5);
    }
  }

  /* ---------------------------------------------------------- render */
  function setText(id, s) { var el = $(id); if (el.textContent !== s) el.textContent = s; }
  function setHTML(id, s) { var el = $(id); if (el._html !== s) { el.innerHTML = s; el._html = s; } }
  function pressed(nodes, test) { Array.prototype.forEach.call(nodes, function (b, i) { b.setAttribute("aria-pressed", test(b, i) ? "true" : "false"); }); }

  function controls() {
    var nTxt = F.cycles(st.n);
    setText("ex-val-s", F.sb(st.s)); setText("ex-val-b", F.sb(st.b));
    setText("ex-val-td", TD[st.td] + " ns"); setText("ex-val-sig", SIGS[st.sig] + " ns");
    setText("ex-val-n", nTxt + " cycles"); setText("ex-sub-count", "In one exposure of " + nTxt + " laser cycles");
    inS.value = st.s; inB.value = st.b; inN.value = Math.log10(st.n);
    inS.setAttribute("aria-valuetext", F.sb(st.s) + " photons per laser cycle");
    inB.setAttribute("aria-valuetext", F.sb(st.b) + " photons per laser cycle");
    inN.setAttribute("aria-valuetext", nTxt + " laser cycles");
    pressed($("ex-seg-td").children, function (b, i) { return i === st.td; });
    pressed($("ex-seg-sig").children, function (b, i) { return i === st.sig; });
    pressed(chips, function (c) { return c.getAttribute("data-preset") === st.preset; });
    setText("ex-note", st.preset ? PRESETS[st.preset].note : "");
    setText("ex-h-detail", "Around the delay (\u00b1" + HALF[st.sig] + " ns)");
    if (manifest) { var r = kRange(st.sig); inTau.min = r[0]; inTau.max = r[1]; }
    inTau.value = st.k;
    var tau = tauOf(st.k);
    inTau.setAttribute("aria-valuetext", F.delay(tau) + " nanoseconds");
    $("ex-cv-detail").setAttribute("aria-label", "The same two distributions within " + HALF[st.sig] + " ns of the delay, against the time relative to the delay");
    setText("ex-rd-shift", "delay " + F.delay(tau) + " ns" + (st.k === 0 ? "" : ", shifted " + (st.k > 0 ? "+" : "\u2212") + F.delay(Math.abs(st.k) * KSTEP) + " ns"));
    setText("ex-rd-same", st.k === 0 ? "" : "unchanged");
    setText("ex-tv-s", F.sb(st.s)); setText("ex-tv-b", F.sb(st.b)); setText("ex-tv-td", TD[st.td] + " ns");
    setText("ex-tv-sig", SIGS[st.sig] + " ns"); setText("ex-tv-n", nTxt);
    $("ex-lg-arr").hidden = !inPois.checked;
    $("ex-row-pois").hidden = !inPois.checked;
  }

  function status(state) {             /* "ready", "loading" or "error" */
    root.setAttribute("data-state", state);
    setText("ex-status", state === "loading" ? "Loading table\u2026" : "");
    $("ex-error").hidden = state !== "error";
  }

  function render(f) {
    controls();
    if (manifestFailed) { status("error"); return; }
    var e = want();
    if (!e || e.state === "loading") { status("loading"); return; }   /* keep the last curves, dimmed */
    if (e.state === "failed") { status("error"); return; }
    status("ready");
    var t = e.t, S = st.s, B = st.b, N = st.n, tau = tauOf(st.k), half = HALF[st.sig], showArr = inPois.checked, i;
    var q = lastQ && lastQ.t === t && lastQ.S === S && lastQ.B === B ? lastQ.q : M.lookup(t, S, B);
    lastQ = { t: t, S: S, B: B, q: q };
    var c = M.countStats(q.mu, q.sigma2, N, t.tr), pm = M.poissonStats(S, B, N).mean;
    var reg = M.registeredDensity(t, q.pmf, tau), arr = M.arrivalDensity(t, S, B, tau), nb = t.nBins;
    if (f & TIME) {
      var rmax = 0, amax = 0;
      for (i = 0; i < nb; i++) { if (reg[i] > rmax) rmax = reg[i]; if (arr[i] > amax) amax = arr[i]; }
      var ymax = Math.max(rmax, showArr ? amax : 0) * 1.12;   /* one vertical scale for both plots */
      drawTime(t, reg, arr, tau, showArr, ymax); drawDetail(t, reg, arr, tau, showArr, ymax, half);
    }
    /* the read-outs are recomputed on every frame and written only when they change */
    setText("ex-rd-mean", F.mean(c.mean));
    setText("ex-rd-var", F.variance(c.variance));
    setText("ex-rd-pmean", F.poisson(pm)); setText("ex-rd-pvar", F.poisson(pm));
    setHTML("ex-rd-mu", "<var>&mu;</var> = " + F.mu(q.mu) + " ns, <var>&sigma;</var>&sup2; = " + F.sigma2(q.sigma2) + " ns&sup2;");
    if (f & COUNT) drawCount(c.mean, c.variance, pm, showArr);
    var sm = M.timingSummary(t, reg, arr, tau, half, S, c.mean, pm);
    var txt = M.timingSentence(sm, SIGS[st.sig]);   /* the template lives in the model file, where the gate tests it */
    setHTML("ex-insight", txt);
    var said = txt.replace(/<[^>]+>/g, "") + " MaRS, with dead time: mean " + F.mean(c.mean) + ", variance " + F.variance(c.variance) + "." +
               (showArr ? " Poisson, no dead time: mean " + F.poisson(pm) + ", variance " + F.poisson(pm) + "." : "");
    announce(said);
  }

  /* the polite live region gets the sentence and the count table once a
     change has settled, never on every frame of a drag or a sweep; the
     first state after the page loads is not announced */
  var liveTimer = null, lastSaid = null;
  function announce(text) {
    if (lastSaid === null) { lastSaid = text; return; }
    clearTimeout(liveTimer);
    liveTimer = setTimeout(function () { if (text !== lastSaid && sweep === null) { lastSaid = text; setText("ex-live", text); } }, 700);
  }

  /* ---------------------------------------------------------- delay and sweep */
  function touchedDelay() {
    $("ex-inv-hint").classList.add("is-done"); $("ex-st-shift").classList.add("is-hot"); $("ex-st-mu").classList.add("is-hot");
    clearTimeout(hotTimer);
    hotTimer = setTimeout(function () { $("ex-st-shift").classList.remove("is-hot"); $("ex-st-mu").classList.remove("is-hot"); }, 900);
  }
  function stopSweep() {
    if (sweep === null) return;
    cancelAnimationFrame(sweep); sweep = null;
    $("ex-btn-sweep").setAttribute("aria-pressed", "false"); setText("ex-lab-sweep", "Sweep"); $("ex-ico-sweep").setAttribute("d", "M7 4v16l13 -8z");
  }
  function startSweep() {               /* a 7 s sine over 0.8 of the delay range */
    if (!manifest) return;
    var r = kRange(st.sig), amp = 0.8 * Math.min(-r[0], r[1]), t0 = null, ph = Math.asin(Math.max(-1, Math.min(1, st.k / amp)));
    $("ex-btn-sweep").setAttribute("aria-pressed", "true"); setText("ex-lab-sweep", "Pause"); $("ex-ico-sweep").setAttribute("d", "M6 5h4v14h-4zM14 5h4v14h-4z");
    var step = function (ts) {
      if (t0 === null) t0 = ts;
      var k = Math.round(amp * Math.sin(ph + (ts - t0) / 7000 * 2 * Math.PI));
      sweep = requestAnimationFrame(step);
      if (k !== st.k) { st.k = k; touchedDelay(); if (raf) { cancelAnimationFrame(raf); raf = 0; } var f = dirty | TIME; dirty = 0; render(f); }
    };
    sweep = requestAnimationFrame(step);
  }

  /* ---------------------------------------------------------- the dock (phones: <= 640 px wide, >= 560 px high)
     The five controls are moved into the dock and back; none is copied, so
     one control per parameter exists in the DOM at every width. */
  var dock = $("ex-dock"), dockTabs = $("ex-dock-tabs"), dockCtl = $("ex-dock-ctl"), ctl = $("ex-ctl"), chk = ctl.querySelector(".ex-chk");
  var tabs = Array.prototype.slice.call(dockTabs.querySelectorAll(".ex-dock__tab"));
  var items = tabs.map(function (b) { return $("ex-c-" + b.getAttribute("data-param")); });
  var dockMq = window.matchMedia ? window.matchMedia("(max-width: 640px) and (min-height: 560px)") : null;
  var docked = false, tabSel = 0;
  function selectTab(i, focus) {
    tabSel = i;
    tabs.forEach(function (b, j) { b.setAttribute("aria-selected", j === i ? "true" : "false"); b.tabIndex = j === i ? 0 : -1; });
    items.forEach(function (el, j) { el.hidden = j !== i; });
    if (focus) tabs[i].focus();
    schedule(ALL);
  }
  function dockSpace() {               /* the page clears the dock only while the explorer is shown */
    var on = docked && !$("demo-0").hidden, de = document.documentElement;
    de.classList.toggle("has-ex-dock", on);
    if (on) de.style.setProperty("--ex-dock-h", dock.offsetHeight + "px");
  }
  function setDock(on) {
    if (on === docked) return;
    docked = on;
    if (on) {
      items.forEach(function (el, j) { dockCtl.appendChild(el); el.setAttribute("role", "tabpanel"); el.setAttribute("aria-labelledby", tabs[j].id); });
      dockTabs.setAttribute("role", "tablist");
      tabs.forEach(function (b, j) { b.setAttribute("role", "tab"); b.setAttribute("aria-controls", items[j].id); });
      dock.hidden = false;
      selectTab(tabSel, false);
    } else {
      items.forEach(function (el) { ctl.insertBefore(el, chk); el.removeAttribute("role"); el.removeAttribute("aria-labelledby"); el.hidden = false; });
      dockTabs.removeAttribute("role");
      tabs.forEach(function (b) { ["role", "aria-controls", "aria-selected", "tabindex"].forEach(function (a) { b.removeAttribute(a); }); });
      dock.hidden = true;
    }
    dockSpace(); schedule(ALL);
  }
  tabs.forEach(function (b, j) {
    b.addEventListener("click", function () { selectTab(j, false); });
    b.addEventListener("keydown", function (ev) {
      var n = tabs.length, k = ev.key === "ArrowRight" ? (j + 1) % n : ev.key === "ArrowLeft" ? (j - 1 + n) % n :
              ev.key === "Home" ? 0 : ev.key === "End" ? n - 1 : -1;
      if (k < 0 || !docked) return;
      ev.preventDefault(); selectTab(k, true);
    });
  });
  if (dockMq) {
    var onMq = function () { setDock(dockMq.matches); };
    if (dockMq.addEventListener) dockMq.addEventListener("change", onMq); else dockMq.addListener(onMq);
    onMq();
  }
  document.addEventListener("mars:demo", dockSpace);
  /* SS-B: plots drawn while the panel was hidden (the page opened at #demo-1) have no size */
  document.addEventListener("mars:demo", function (ev) { if (ev.detail === 0) schedule(ALL); });
  /* a control that takes focus under the dock is scrolled above it (the
     browsers do not all honour scroll-padding-bottom when focus moves) */
  document.addEventListener("focusin", function (ev) {
    if (!docked || $("demo-0").hidden || dock.contains(ev.target) || !ev.target.getBoundingClientRect) return;
    var r = ev.target.getBoundingClientRect(), top = dock.getBoundingClientRect().top - 12;
    if (r.bottom > top) window.scrollTo({ top: window.pageYOffset + r.bottom - top, behavior: "instant" });
  });

  /* ---------------------------------------------------------- events */
  inS.addEventListener("input", function () { stopSweep(); st.s = snap(+inS.value, 0, 10.2); st.preset = null; schedule(ALL); });
  inB.addEventListener("input", function () { stopSweep(); st.b = snap(+inB.value, 0.05, 10.2); st.preset = null; schedule(ALL); });
  inN.addEventListener("input", function () { var v = +inN.value; st.n = nFromSlider(v); st.preset = null; schedule(COUNT | TIME); });
  inN.addEventListener("change", function () { inN.value = Math.log10(st.n); });
  inN.addEventListener("keydown", function (ev) {   /* a key press moves N to the next value it shows */
    var dir = { ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1, PageUp: 10, PageDown: -10 }[ev.key];
    if (!dir) return;
    ev.preventDefault();
    var v = Math.log10(st.n), n = st.n, steps = Math.abs(dir), lo = +inN.min, hi = +inN.max;
    while (steps-- > 0) {
      while (nFromSlider(v) === n && v > lo && v < hi) v = Math.min(hi, Math.max(lo, v + 0.001 * (dir > 0 ? 1 : -1)));
      n = nFromSlider(v);
    }
    if (n !== st.n) { stopSweep(); st.n = n; st.preset = null; schedule(COUNT | TIME); }
  });
  inTau.addEventListener("input", function () { stopSweep(); st.k = +inTau.value; touchedDelay(); schedule(TIME); });
  inPois.addEventListener("change", function () { schedule(ALL); });
  $("ex-btn-sweep").addEventListener("click", function () { if (sweep === null) startSweep(); else stopSweep(); });
  /* no autoplay; the sweep stops when its panel leaves the screen, the tab is
     hidden or the other demo is shown; with reduced motion there is no Sweep */
  if (window.IntersectionObserver) {
    new IntersectionObserver(function (es) { es.forEach(function (e) { if (!e.isIntersecting) stopSweep(); }); }).observe($("ex-inv"));
  }
  document.addEventListener("visibilitychange", function () { if (document.hidden) stopSweep(); });
  document.addEventListener("mars:demo", function (ev) { if (ev.detail !== 0) stopSweep(); });
  var rmq = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;
  function motion() { reduced = !!(rmq && rmq.matches); $("ex-btn-sweep").hidden = reduced; if (reduced) stopSweep(); }
  if (rmq) { if (rmq.addEventListener) rmq.addEventListener("change", motion); else rmq.addListener(motion); }
  motion();
  chips.forEach(function (c) {
    c.addEventListener("click", function () {
      var p = PRESETS[c.getAttribute("data-preset")];
      st.s = p.s; st.b = p.b; st.td = 4; st.sig = 1; st.n = 1000; st.preset = c.getAttribute("data-preset");
      if (manifest) { var r = kRange(1); st.k = Math.max(r[0], Math.min(r[1], st.k)); }
      want(true); schedule(ALL);
    });
  });
  window.addEventListener("resize", function () { dockSpace(); schedule(ALL); });

  /* ---------------------------------------------------------- start: the manifest, then the default table */
  status("loading");
  fetch(BASE + "manifest.json").then(function (r) {
    if (!r.ok) throw new Error("manifest.json: HTTP " + r.status);
    return r.json();
  }).then(function (m) {
    if (m.version !== M.FORMAT_VERSION) throw new Error("manifest.json: format version " + m.version);
    manifest = m;
    setText("ex-foot", "Table computed with " + m.model.model_bins + " model states.");
    want(); schedule(ALL);
  }).catch(function (err) {
    manifestFailed = true;
    if (window.console && console.warn) console.warn("MaRS explorer:", err);
    schedule(ALL);
  });
  if (document.fonts && document.fonts.load) {      /* the canvases' fonts, then redraw once */
    Promise.all(["12px " + FONT, "500 12px " + FONT, "italic 14px " + MATH].map(function (f) { return document.fonts.load(f, "0\u03c4"); }))
      .then(function () { schedule(ALL); }, function () {});
  }
})();
