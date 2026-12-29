#!/usr/bin/env node
/* The thirteenth gate (stage SS-A): demos/js/scene-model.js, the file the
 * Scene simulator's page and Workers load, reproduces the fixtures of
 * tools/scene_model.py BIT FOR BIT.
 *
 *     node tools/check_scene_sampler.js          # Node >= 18; writes nothing
 *
 * It holds no second copy of a rule. Groups (WEBSITE_BUILD_STATUS.md 3.9):
 *
 *   1  streams, the maths functions, directed draws, alias tables
 *   2  pixel scalars; also within 1e-12 of explorer-model.js's lookup
 *   3  small cubes          4  the same cube from other row splits
 *   5  the shipped example scenes, from their files to the whole cube
 *   6  statistics of 20,000 pixels at one setting: count against the rounded
 *      draw, timing against the table
 *   7  expected histograms (1e-12 relative)
 *   8  the grey-PNG reader and the scene rule
 *
 * It exits 1 on any difference, if a group holds another number of cases than
 * COUNTS says, or if the fixtures were built from other tables.
 *
 * Group 6 bounds the sampled mean and variance against the ROUNDED draw,
 * max(0, rint(mean + sd Z)): that is the law the sampler follows. The distance
 * of the sampled mean from the table's mean is printed (z(table)) and not
 * bounded: where the count's standard deviation is far below 1, rounding alone
 * moves the mean by many standard errors. The bound on the timing's
 * total-variation distance holds where the pooled histogram has at least FLOOR
 * registrations per time bin; with fewer, the distance is the sample's own noise.
 *
 * Loaded by a page (after the two model files) the same checks run in a
 * browser: MarsSceneGate.run(env).
 */
(function (root) {
  "use strict";

  var DIGEST = "12560f8f625b0bcbc9d7890149367ab2c8c17d493723c1dda8b3b5a7a11d3c4c";
  var COUNTS = { streams: 55, maths: 120, normal: 47, count: 12, alias_draw: 10, shift: 14, alias_small: 2,
                 alias_lines: 40, scalars: 330, cubes: 44, split_cubes: 5, scenes: 5, statistics: 10,
                 expected: 30, png: 24, refused_sizes: 3, scene_rule: 44 };
  var REL = 1e-12, PIXELS = 20000, SE = 4, TV = 0.006, FLOOR = 8000;
  var TABLES = "demos/data/tables/", SCENES = "demos/data/scenes/", PNGS = "tools/fixtures/scene/";

  function rel(a, b) { return a === b ? 0 : Math.abs(a - b) / Math.max(Math.abs(a), Math.abs(b)); }
  function bytesOf(a) { return new Uint8Array(a.buffer, a.byteOffset, a.byteLength); }
  function json(u8) { return JSON.parse(new TextDecoder().decode(u8)); }

  /* env: { M, S, read(path) -> Promise<Uint8Array>, sha256(u8) -> Promise<hex>,
     log(text), groups: [numbers] } -> Promise<{ failures, groups }> */
  async function run(env) {
    var M = env.M, S = env.S, sha = function (a) { return env.sha256(bytesOf(a)); };
    var fx = json(await env.read("tools/fixtures/scene_parity.json"));
    var manifest = json(await env.read(TABLES + "manifest.json"));
    var failures = [], groups = [], cur = null, cache = {};

    function fail(text) { failures.push(text); }
    function group(n, name) { cur = { n: n, name: name, cases: 0, equal: 0, note: "", bad: [] }; groups.push(cur); }
    /* one case: `pairs` are [what, got, wanted], compared bit for bit */
    function same(id, pairs) {
      var d = pairs.filter(function (p) { return !Object.is(p[1], p[2]); });
      cur.cases++;
      if (!d.length) { cur.equal++; return true; }
      cur.bad.push(id + ": " + d.map(function (p) { return p[0] + " " + p[1] + ", expected " + p[2]; }).join("; ").slice(0, 300));
      return false;
    }
    function done(note) {
      cur.note = note || "";
      env.log("  " + cur.n + "  " + (cur.name + "                                        ").slice(0, 40) + cur.equal + " of " + cur.cases + " equal" +
              (cur.note ? "; " + cur.note : ""));
      if (cur.bad.length) fail("group " + cur.n + ", " + cur.name + ": " + cur.bad.length + " of " + cur.cases + " differ, e.g. " + cur.bad.slice(0, 3).join(" | "));
    }
    async function table(td, sg) {
      var k = td + "/" + sg;
      if (!cache[k]) {
        var e = M.manifestEntry(manifest, td, sg), gz = await env.read(TABLES + e.file);
        if (await env.sha256(gz) !== e.sha256_gz) throw new Error(e.file + ": sha256 differs from the manifest");
        cache[k] = M.decodeTable(await M.inflate(gz), e, manifest);
      }
      return cache[k];
    }
    function want(n) { return !env.groups || env.groups.indexOf(n) >= 0; }

    /* the fixture file */
    var digestSrc = manifest.tables.map(function (e) { return e.sha256_raw; }).join("");
    var digest = await env.sha256(new TextEncoder().encode(digestSrc));
    if (fx.tables_digest !== DIGEST || digest !== DIGEST)
      fail("tables_digest: fixtures " + fx.tables_digest + ", shipped tables " + digest + ", expected " + DIGEST);
    Object.keys(COUNTS).forEach(function (k) {
      if (!fx[k] || fx[k].length !== COUNTS[k]) fail("fixtures: " + (fx[k] ? fx[k].length : "no") + " cases of " + k + ", expected " + COUNTS[k]);
    });
    if (failures.length) return { failures: failures, groups: groups };

    var k, c, t, P, x;
    if (want(1)) {
      group(1, "streams (4 numbers each)");
      fx.streams.forEach(function (f) {
        var g = new S.Rng(f[0], f[1]);
        same("seed " + f[0] + ", pixel " + f[1], f[2].map(function (v, i) { return ["number " + i, g.u32(), v]; }));
      });
      done();
      group(1, "log, exp, cos");
      fx.maths.forEach(function (f) { same(f[0] + "(" + f[1] + ")", [["value", S[f[0]](f[1]), f[2]]]); });
      done();
      group(1, "normal, count, alias draw, shift");
      fx.normal.forEach(function (f) { same("normal(" + f[0] + ", " + f[1] + ")", [["z", S.normal(f[0], f[1]), f[2]]]); });
      fx.count.forEach(function (f) { same("count(" + f.slice(0, 3) + ")", [["n", S.drawCount(f[0], f[1], f[2]), f[3]]]); });
      fx.alias_draw.forEach(function (f) { var a = S.alias(f[0]); same("alias draw " + f[1], [["bin", S.aliasDraw(a.q, a.alias, f[1]), f[2]]]); });
      for (k = 0; k < fx.shift.length; k++) {
        c = fx.shift[k];
        same("shift at " + c[2] + " ns", [["bins", S.shiftOf(await table(c[0], c[1]), c[2]), c[3]]]);
      }
      done();
      group(1, "alias tables of line PMFs");
      fx.alias_small.forEach(function (f) {
        var a = S.alias(f[0]);
        same("alias " + f[0], f[1].map(function (v, i) { return ["q" + i, a.q[i], v]; })
          .concat(f[2].map(function (v, i) { return ["alias" + i, a.alias[i], v]; })));
      });
      for (k = 0; k < fx.alias_lines.length; k++) {
        c = fx.alias_lines[k];
        x = S.lineAlias(S.prepare(await table(c[0], c[1]), c[2]), c[3]);
        same("line " + c.slice(0, 4), [["sha256 of q", await sha(x.q), c[4]], ["sha256 of alias", await sha(x.alias), c[5]]]);
      }
      done();
    }

    if (want(2)) {
      group(2, "pixel scalars");
      var worst = 0;
      for (k = 0; k < fx.scalars.length; k++) {
        c = fx.scalars[k]; t = await table(c[0], c[1]); P = S.prepare(t, c[3]);
        x = S.pixelScalars(P, c[2], c[4]);
        same("point " + c.slice(0, 5), [["i", x.i, c[5]], ["mean", x.mean, c[6]], ["sd", x.sd, c[7]], ["p1", x.p1, c[8]]]);
        var q = M.lookup(t, S.clamp(c[2], t.S[0], t.S[t.nS - 1]), S.clamp(c[3], t.B[0], t.B[t.nB - 1]));
        var cs = M.countStats(q.mu, q.sigma2, c[4], t.tr);
        worst = Math.max(worst, rel(x.mean, cs.mean), rel(x.sd, Math.sqrt(cs.variance)));
      }
      if (!(worst <= REL)) fail("group 2: mean or sd is " + worst.toExponential(2) + " from explorer-model.js's lookup and countStats (bound " + REL + ")");
      done("mean and sd within " + worst.toExponential(1) + " of lookup and countStats (bound " + REL + ")");
    }

    /* splits: [r0, r1) ranges in the order they are sampled. slabs: each range into
       arrays of its own (firstRow), put together afterwards, as Workers do it */
    async function cube(c, splits, slabs) {
      var P = S.prepare(await table(c.td_ns, c.sigma_t_ns), c.B), nb = P.table.nBins;
      var job = { W: 6, H: 6, N: c.N, seed: c.seed, S: Float64Array.from(c.S), tau: Float64Array.from(c.tau_ns),
                  cube: new Uint16Array(36 * nb), counts: new Int32Array(36) }, info = { registrations: 0, clampedS: 0, clampedTau: 0 };
      splits.forEach(function (r) {
        var part = Object.assign({}, job, { r0: r[0], r1: r[1] }), px = (r[1] - r[0]) * 6;
        if (slabs) { part.firstRow = r[0]; part.cube = new Uint16Array(px * nb); part.counts = new Int32Array(px); }
        var o = S.sampleRows(P, part);
        if (slabs) { job.cube.set(part.cube, r[0] * 6 * nb); job.counts.set(part.counts, r[0] * 6); }
        info.registrations += o.registrations; info.clampedS += o.clampedS; info.clampedTau += o.clampedTau; info.clampedB = o.clampedB;
      });
      return { cube: job.cube, counts: job.counts, info: info, nb: nb };
    }
    if (want(3)) {
      group(3, "small cubes, 6 x 6 pixels");
      for (k = 0; k < fx.cubes.length; k++) {
        c = fx.cubes[k]; x = await cube(c, [[0, 6]]);
        var hist = [], b0 = c.pixel * x.nb;
        for (var b = 0; b < x.nb; b++) if (x.cube[b0 + b]) hist.push([b, x.cube[b0 + b]]);
        same("cube " + k, [["counts", String(x.counts), String(c.expect.counts)], ["sha256", await sha(x.cube), c.expect.cube_sha256],
          ["histogram of pixel " + c.pixel, JSON.stringify(hist), JSON.stringify(c.expect.pixel_hist)],
          ["clamped B", x.info.clampedB, c.expect.clamped_B], ["clamped S", x.info.clampedS, c.expect.clamped_S],
          ["clamped delays", x.info.clampedTau, c.expect.clamped_tau],
          ["registrations", x.info.registrations, c.expect.counts.reduce(function (a, v) { return a + v; }, 0)]]);
      }
      done();
    }
    if (want(4)) {
      group(4, "row splits, in place and as slabs");
      for (k = 0; k < fx.split_cubes.length; k++) {
        c = fx.cubes[fx.split_cubes[k]];
        var one = [0, 1, 2, 3, 4, 5].map(function (r) { return [r, r + 1]; });
        var got = [];
        for (var sp of [one, one.slice().reverse(), [[2, 6], [0, 2]]]) for (var sl of [false, true]) {
          x = await cube(c, sp, sl);
          got.push(String(x.counts) === String(c.expect.counts) ? await sha(x.cube) : "other counts");
        }
        same("cube " + fx.split_cubes[k], got.map(function (h, i) { return ["split " + i, h, c.expect.cube_sha256]; }));
      }
      done("six calls, reversed, 4 + 2 rows; each into one cube and into slabs of its own");
    }

    if (want(5)) {
      group(5, "whole example scenes");
      var idx = json(await env.read(SCENES + "scenes.json")), regs = [];
      idx.scenes.forEach(function (e) {
        if (!fx.scenes.some(function (f) { return f.id === e.id; })) fail("group 5: the shipped scene " + e.id + " has no fixture");
      });
      for (k = 0; k < fx.scenes.length; k++) {
        c = fx.scenes[k];
        var e = idx.scenes.filter(function (s) { return s.id === c.id; })[0];
        if (!e) { fail("group 5: no shipped scene " + c.id); continue; }
        try {
          var ps = await S.decodeGreyPng(await env.read(SCENES + e.files.signal.file)), pd = await S.decodeGreyPng(await env.read(SCENES + e.files.depth.file));
        } catch (ex) { same("scene " + c.id, [["its files", ex.reason || ex.message, "readable"]]); continue; }
        var W = ps.width, H = ps.height, Sm = S.signalMap(S.relativeSignal(ps.samples), c.S);
        var rd = S.relativeDepth(S.depthValues(pd)), tau = S.delayMap(rd.rel, c.near, c.far);
        t = await table(c.td_ns, c.sigma_t_ns);
        var out = new Uint16Array(W * H * t.nBins);
        x = S.sampleRows(S.prepare(t, c.B), { W: W, H: H, N: c.N, seed: c.seed, S: Sm, tau: tau, r0: 0, r1: H, cube: out, counts: new Int32Array(W * H) });
        regs.push(c.id + (c.sigma_t_ns === 2 ? "" : " at " + c.sigma_t_ns + " ns") + " " + x.registrations.toLocaleString("en-US"));
        same("scene " + c.id, [["W", W, c.expect.W], ["H", H, c.expect.H], ["signal map", await sha(Sm), c.expect.signal_sha256],
          ["delay map", await sha(tau), c.expect.delay_sha256], ["values below the range", rd.below, c.expect.below],
          ["values above it", rd.above, c.expect.above], ["registrations", x.registrations, c.expect.registrations],
          ["cube", await sha(out), c.expect.cube_sha256]]);
      }
      done(regs.join(", "));
    }

    if (want(6)) {
      group(6, "statistics, " + PIXELS.toLocaleString("en-US") + " pixels per point");
      var rows = [];
      for (k = 0; k < fx.statistics.length; k++) {
        c = fx.statistics[k];
        rows.push(await statistics(c));
      }
      rows.forEach(function (r) {
        cur.cases++;
        if (!r.wrong.length) cur.equal++; else cur.bad.push(r.id + ": " + r.wrong.join("; "));
      });
      done("count within " + SE + " standard errors of the rounded draw, TV " + TV + " from " + FLOOR.toLocaleString("en-US") + " registrations per bin; z(table) is printed, not bounded");
      env.log("       td  sig     S     B     N  tau |     mean     table   rounded  z(table) z(rounded) | variance    table  rounded   z(rounded) |     TV");
      rows.forEach(function (r) { env.log("     " + r.text); });
      cur.rows = rows;
    }
    /* a row of the table; `wrong` are the bounds of 3.9 it does not meet */
    async function statistics(c) {
      var t = await table(c[0], c[1]), S0 = c[2], B = c[3], N = c[4], tau = c[5], nb = t.nBins;
      var cb = new Uint16Array(PIXELS * nb), n = new Int32Array(PIXELS), i, m = 0, v = 0, tv = 0, tot = 0, h = new Float64Array(nb);
      S.sampleRows(S.prepare(t, B), { W: PIXELS, H: 1, N: N, seed: c[6], S: new Float64Array(PIXELS).fill(S0),
        tau: new Float64Array(PIXELS).fill(tau), r0: 0, r1: 1, cube: cb, counts: n });
      for (i = 0; i < PIXELS; i++) m += n[i];
      m /= PIXELS;
      for (i = 0; i < PIXELS; i++) v += (n[i] - m) * (n[i] - m);
      v /= PIXELS - 1;
      for (i = 0; i < cb.length; i++) h[i % nb] += cb[i];
      for (i = 0; i < nb; i++) tot += h[i];
      var q = M.lookup(t, S0, B), cs = M.countStats(q.mu, q.sigma2, N, t.tr), p = M.shift(q.pmf, tau, t.tauRef, t.tr);
      for (i = 0; i < nb; i++) tv += Math.abs(h[i] / tot - p[i]) / 2;
      var se = Math.sqrt(c[8] / PIXELS), zT = (m - cs.mean) / se, zR = (m - c[7]) / se, zV = (v - c[8]) / Math.sqrt((c[9] - c[8] * c[8]) / PIXELS);
      var id = "(" + [c[0], c[1], S0, B, N].join(", ") + ")", wrong = [];
      if (!(Math.abs(zR) <= SE)) wrong.push("mean " + m + " is " + zR.toFixed(1) + " SE from the rounded draw's " + c[7]);
      if (!(Math.abs(zV) <= SE)) wrong.push("variance " + v + " is " + zV.toFixed(1) + " SE from the rounded draw's " + c[8]);
      if (tot >= FLOOR * nb && !(tv <= TV)) wrong.push("TV " + tv);
      function f(x, w, d) { return ("            " + x.toFixed(d)).slice(-w); }
      return { id: id, wrong: wrong, tv: tv, text:
        f(c[0], 4, 0) + f(c[1], 5, 1) + f(S0, 6, 2) + f(B, 6, 2) + f(N, 6, 0) + f(tau, 5, 0) + " |" + f(m, 9, 3) + f(cs.mean, 10, 3) + f(c[7], 10, 3) +
        f(zT, 9, 1) + f(zR, 11, 1) + " |" + f(v, 9, 4) + f(cs.variance, 9, 4) + f(c[8], 9, 4) + f(zV, 13, 1) + " |" + f(tv, 7, 4) + (tot >= FLOOR * nb ? "" : " (not bounded, " + Math.round(tot / nb) + " per bin)") };
    }

    if (want(7)) {
      group(7, "expected histograms");
      var far = 0;
      for (k = 0; k < fx.expected.length; k++) {
        c = fx.expected[k]; x = S.expectedHistogram(await table(c[0], c[1]), c[2], c[3], c[4], c[5]);
        var s1 = 0, s2 = 0, s3 = 0;
        for (var i = 0; i < x.length; i++) { s1 += x[i]; s2 += x[i] * x[i]; s3 += i * x[i]; }
        var d = Math.max(rel(s1, c[7]), rel(s2, c[8]), rel(s3, c[9]));
        c[6].forEach(function (p) { d = Math.max(d, rel(x[p[0]], p[1])); });
        far = Math.max(far, d); cur.cases++;
        if (d <= REL) cur.equal++; else cur.bad.push("case " + k + ": " + d.toExponential(2) + " apart");
      }
      done("within " + far.toExponential(1) + " (bound " + REL + ")");
    }

    if (want(8)) {
      group(8, "grey PNG files, read and refused");
      for (k = 0; k < fx.png.length; k++) {
        c = fx.png[k];
        var bytes = await env.read(PNGS + c[0]), res = null, why = null;
        try { res = await S.decodeGreyPng(bytes); } catch (ex) { why = ex.refused ? ex.reason : String(ex); }
        if (c.length === 2) same(c[0], [["refused as", why, c[1]]]);
        else if (!res) same(c[0], [["refused as", why, null]]);
        else same(c[0], [["width", res.width, c[1]], ["height", res.height, c[2]], ["bits", res.bitDepth, c[3]],
                         ["samples", await sha(Uint16Array.from(res.samples)), c[4]]]);
      }
      done(fx.png.filter(function (f) { return f.length === 2; }).length + " of them refused with the right reason");
      group(8, "scene rule");
      for (k = 0; k < fx.scene_rule.length; k++) {
        c = fx.scene_rule[k]; x = await sceneCase(c);
        same(c.name, Object.keys(c.expect).map(function (f) { return [f, x[f], c.expect[f]]; }));
      }
      fx.refused_sizes.forEach(function (f) {
        var why = "accepted";
        try { S.fitSize(f[0], f[1]); } catch (ex) { why = !!ex.refused; }
        same(f.join(" x ") + " refused", [["refused", why, true]]);
      });
      done();
    }
    /* test inputs, not a rule: 32-bit numbers in blocks, from the random streams
       (scene_model.py, made_pixels) */
    function madePixels(o) {
      var a = new Uint32Array(o.w * o.h), b = o.block;
      if (b) for (var y = 0; y < o.h; y++) {
        if (y % b) { a.copyWithin(y * o.w, (y - 1) * o.w, y * o.w); continue; }
        for (var g = new S.Rng(o.seed, y / b), x = 0, v = 0; x < o.w; x++) { if (x % b === 0) v = g.u32(); a[y * o.w + x] = v; }
      }
      return a;
    }
    async function sceneCase(c) {
      var w = c.image.w, h = c.image.h, size = S.fitSize(w, h), W = size.W, H = size.H;
      var rgba = new Uint8Array(madePixels(c.image).buffer);                 /* little-endian: R, G, B, then "alpha", which is ignored */
      var small = S.resampleLuma(rgba, w, h, W, H), sm = S.signalMap(S.relativeSignal(small), c.S), dc = c.depth, filled = 0, r, below = 0, above = 0;
      if (w * h <= 1e6 && await sha(S.resampleArea(S.lumaMap(rgba), w, h, W, H)) !== await sha(small)) fail(c.name + ": resampleLuma differs from resampleArea(lumaMap)");
      if (!dc) r = new Float64Array(W * H).fill(0.5);
      else {
        var px = madePixels(dc), d;
        if (dc.kind === "rgb") d = S.lumaMap(new Uint8Array(px.buffer));
        else if (dc.kind === "grey8") d = S.depthValues({ bitDepth: 8, samples: px.map(function (v) { return v >>> 24; }) });
        else {
          px = px.map(function (v) { return dc.span ? dc.base + (v >>> 16) % dc.span : v >>> 16 | 1; });
          (dc.strays || []).forEach(function (s) { for (var i = 0; i < s[2]; i++) px[s[0] + i * s[1]] = s[3]; });
          dc.holes.forEach(function (q) { for (var y = q[1]; y < q[3]; y++) px.fill(0, y * dc.w + q[0], y * dc.w + q[2]); });
          d = S.depthValues({ bitDepth: 16, samples: px });
        }
        d = S.fillDepth(S.resampleNearest(d, dc.w, dc.h, W, H), W, H);
        filled = d.filled; r = S.relativeDepth(d.depth, c.bright_near);
        below = r.below; above = r.above; r = r.rel;
      }
      var tau = S.delayMap(r, c.near, c.far), rg = M.delayRange(manifest, c.sigma_t_ns), gS = manifest.grids.S;
      return { W: W, H: H, signal_sha256: await sha(sm), delay_sha256: await sha(tau), filled: filled,
               below: below, above: above, clamped_S: S.countClamped(sm, gS[0], gS[gS.length - 1]), clamped_tau: S.countClamped(tau, rg[0], rg[1]) };
    }
    return { failures: failures, groups: groups };
  }

  root.MarsSceneGate = { run: run };

  if (typeof module === "object" && module.exports && require.main === module) {
    var fs = require("fs"), path = require("path"), crypto = require("crypto"), REPO = path.resolve(__dirname, "..");
    console.log("Scene sampler gate (node tools/check_scene_sampler.js), Node " + process.version);
    console.log("  model: demos/js/explorer-model.js and demos/js/scene-model.js (the files the page loads)");
    run({
      M: require(path.join(REPO, "demos/js/explorer-model.js")), S: require(path.join(REPO, "demos/js/scene-model.js")),
      read: async function (p) { return new Uint8Array(fs.readFileSync(path.join(REPO, p))); },
      sha256: async function (u8) { return crypto.createHash("sha256").update(u8).digest("hex"); },
      log: function (s) { console.log(s); }
    }).then(function (r) {
      r.failures.forEach(function (f) { console.log("FAIL: " + f); });
      if (r.failures.length) { console.log("\n" + r.failures.length + " failure(s)"); process.exit(1); }
      var n = r.groups.reduce(function (a, g) { return a + g.cases; }, 0);
      console.log("PASS: " + n + " cases in " + r.groups.length + " groups");
    }).catch(function (ex) { console.log("FAIL: " + (ex && ex.stack || ex)); process.exit(1); });
  }
})(typeof self !== "undefined" ? self : globalThis);
