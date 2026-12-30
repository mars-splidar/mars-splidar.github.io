#!/usr/bin/env node
/* The fifteenth gate (stage SS-D2): depth from one image. The files of
 * demos/depth/ are the pinned ones, demos/js/depth-model.js reproduces the
 * fixtures of tools/depth_model.py BIT FOR BIT, and the committed model, run
 * here with the committed runtime, gives the pinned output.
 *
 *     node tools/check_depth.js                    # Node >= 20; writes nothing; a few seconds
 *     node tools/check_depth.js --write-outputs    # not the gate: writes the model's outputs for the
 *                                                  # two views into tools/fixtures/depth/ (*_v16s.f32)
 *
 * It needs no browser, no Python and no package. It holds no second copy of a
 * rule. Groups (WEBSITE_BUILD_STATUS.md 3.10):
 *
 *   1  the files: bytes and sha256 against the manifest, nothing missing,
 *      nothing extra, and the pinned hashes; the fixture files
 *   2  the constants, in Python's fixtures, in JavaScript and in the manifest
 *   3  the size of the model's input
 *   4  the input tensor, from the image's pixels
 *   5  from the model's output to rho, depth and delay
 *   6  the model itself, run by the function the page's Worker runs
 *      (runModel of demos/js/depth-worker.mjs), one WebAssembly thread
 *
 * Every group runs, also after another has failed. It exits 1 on any
 * difference, or if a group holds another number of cases than COUNTS says.
 *
 * Group 6 asks two things of the output: that its bytes are the pinned ones,
 * and that it lies within BOUNDS of the float32 model's. The bytes were the same
 * in Chrome, Firefox, WebKit and Node on two x86 processors. On another
 * architecture they may differ in the last bits; there the difference is
 * printed and the bounds decide.
 */
"use strict";
const fs = require("fs"), path = require("path"), crypto = require("crypto"), { pathToFileURL } = require("url");
const REPO = path.resolve(__dirname, ".."), DEPTH = path.join(REPO, "demos/depth"), FILES = path.join(REPO, "tools/fixtures/depth");
const M = require(path.join(REPO, "demos/js/explorer-model.js")), S = require(path.join(REPO, "demos/js/scene-model.js")), D = require(path.join(REPO, "demos/js/depth-model.js"));

const COUNTS = { files: 9, pins: 4, fixture_files: 6, constants: 12, sizes: 54, tensors: 13, outputs: 26, model: 2 };
/* whoever replaces a file of demos/depth/ changes these on purpose: README.md, "Depth from one image" */
const PINS = {
  "model_v16s.onnx": "9515a68547a3c9c9c2e56f6eaf99b27f33755aee153d08612337514d790f5e49",
  "ort.wasm.min.mjs": "c21d9c326d453a4a61398270c804d5979e118540597cb0c07f7b3d64e6098234",
  "ort-wasm-simd-threaded.mjs": "30ed0b5cd1182ede931fea448afb567d4dc705ec957af09f108a2be5f770dac3",
  "ort-wasm-simd-threaded.wasm": "4b884c203b0fa48d057be3332c65513ff85aa3c5bddd6946acc0fab7ecda001d"
};
const VIEWS = {
  reindeer: { w0: 671, h0: 555, tensor: "cea80bb89c079494734265c84f98a27aafda7e772c8935abd09c0ad810364130",
              output: "3e3cc735903d8e7ed63dd6796998dc1a8c2eba21c4a683030a9a62e557396702" },
  teddy: { w0: 450, h0: 375, tensor: "97b314c5c75fa738022dc4eb7ed74b92489f18fe7754511851433d8973e1493d",
           output: "fc2528332f14e9d838ff63c264fecb4386070881ab17531d13f5def955788bcd" }
};
/* against the float32 model, on the scene's grid, at 3.2 and 11.8 m, time bins of 0.4 ns */
const BOUNDS = { mean: 0.001, p99: 0.003, share: 0.10, bins: 3 }, NEAR = 3.2, FAR = 11.8, BIN = 0.4;

const failures = [];
let cur = null;
const fail = t => failures.push(t);
const sha = a => crypto.createHash("sha256").update(ArrayBuffer.isView(a) ? new Uint8Array(a.buffer, a.byteOffset, a.byteLength) : a).digest("hex");
const floats = b => new Float32Array(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength));
const fixture = name => fs.readFileSync(path.join(FILES, name));
function group(n, name, want) { cur = { n, name, want, cases: 0, equal: 0, bad: [] }; }
/* one case: `pairs` are [what, got, wanted], compared bit for bit */
function same(id, pairs) {
  const d = pairs.filter(p => !Object.is(p[1], p[2]));
  cur.cases++;
  if (!d.length) cur.equal++; else cur.bad.push(id + ": " + d.map(p => p[0] + " " + p[1] + ", expected " + p[2]).join("; ").slice(0, 400));
}
function done(note) {
  console.log("  " + cur.n + "  " + (cur.name + " ".repeat(44)).slice(0, 44) + cur.equal + " of " + cur.cases + " equal" + (note ? "; " + note : ""));
  if (cur.cases !== cur.want) fail("group " + cur.n + ", " + cur.name + ": " + cur.cases + " cases, expected " + cur.want);
  if (cur.bad.length) fail("group " + cur.n + ", " + cur.name + ": " + cur.bad.length + " of " + cur.cases + " differ, e.g. " + cur.bad.slice(0, 3).join(" | "));
}
/* an exception inside a group fails that group and lets the next one run */
async function guarded(n, f) { try { await f(); } catch (e) { fail("group " + n + ": " + (e && e.stack || e)); } }

/* test inputs, not a rule: depth_model.py's made_image and made_output, on scene_model.py's made_pixels */
function madePixels(o) {
  const a = new Uint32Array(o.w * o.h), b = o.block;
  if (b) for (let y = 0; y < o.h; y++) {
    if (y % b) { a.copyWithin(y * o.w, (y - 1) * o.w, y * o.w); continue; }
    for (let g = new S.Rng(o.seed, y / b), x = 0, v = 0; x < o.w; x++) { if (x % b === 0) v = g.u32(); a[y * o.w + x] = v; }
  }
  return a;
}
function madeOutput(c) {
  const p = madePixels({ w: c.w, h: c.h, seed: c.seed, block: 1 }), q = new Float32Array(p.length), n = c.levels;
  const named = { nan: NaN, inf: Infinity, "-inf": -Infinity, "-0": -0 };
  for (let k = 0; k < q.length; k++) q[k] = n === 0 ? Math.floor(p[k] / 256) / 16777216 * 12 : Math.floor(p[k] / 4294967296 * n) * 0.75 + (n === 1 ? 3.1 : 0);
  for (const [i, step, count, v] of c.set || []) for (let k = 0; k < count; k++) if (i + k * step < q.length) q[i + k * step] = typeof v === "string" ? named[v] : v;
  return q;
}

function outputToMap(q, w, h, W, H, near, far) {
  const r = D.relativeNearness(q, w, h, W, H);
  return Object.assign(r, D.place(r.rho, near, far));
}
/* two outputs of one image, on the scene's grid */
function difference(a, b) {
  const n = a.rho.length, d = new Float64Array(n), bin = t => M.rint((t - 50) / BIN);
  let mean = 0, moved = 0, far = 0;
  for (let k = 0; k < n; k++) {
    d[k] = Math.abs(a.rho[k] - b.rho[k]); mean += d[k] / n;
    const e = Math.abs(bin(a.tau[k]) - bin(b.tau[k]));
    if (e) moved++;
    far = Math.max(far, e);
  }
  d.sort();
  const at = 0.99 * (n - 1), i = Math.floor(at);
  return { mean, p99: d[i] + (at - i) * (d[Math.min(i + 1, n - 1)] - d[i]), share: moved / n, bins: far };
}

async function runViews(write) {
  const { runModel } = await import(pathToFileURL(path.join(REPO, "demos/js/depth-worker.mjs")).href);
  const file = n => path.join(DEPTH, n), href = n => pathToFileURL(file(n)).href;
  for (const [name, v] of Object.entries(VIEWS)) {
    const t0 = performance.now(), x = D.inputTensor(fixture(name + ".rgb"), v.w0, v.h0);
    const q = await runModel({ runtimeJs: href("ort.wasm.min.mjs"), runtimeGlue: href("ort-wasm-simd-threaded.mjs"),
      wasm: new Uint8Array(fs.readFileSync(file("ort-wasm-simd-threaded.wasm"))), model: new Uint8Array(fs.readFileSync(file("model_v16s.onnx"))), x: x.x, w: x.w, h: x.h });
    await write(name, v, q, x, performance.now() - t0);
  }
}

async function gate() {
  const t0 = performance.now(), fx = JSON.parse(fs.readFileSync(path.join(REPO, "tools/fixtures/depth_parity.json"), "utf8"));
  let man = { fetched: [], texts: [], input: {} };
  try { man = JSON.parse(fs.readFileSync(path.join(DEPTH, "manifest.json"), "utf8")); } catch (e) { fail("manifest.json: " + e.message); }
  const listed = man.fetched.concat(man.texts);

  await guarded(1, () => {
    group(1, "files of demos/depth/", COUNTS.files);
    const there = [];
    (function walk(d, at) { for (const e of fs.readdirSync(d, { withFileTypes: true })) e.isDirectory() ? walk(path.join(d, e.name), at + e.name + "/") : there.push(at + e.name); })(DEPTH, "");
    for (const f of listed) {
      const p = path.join(DEPTH, f.path), b = there.includes(f.path) ? fs.readFileSync(p) : Buffer.alloc(0);
      same(f.path, [["there", there.includes(f.path), true], ["bytes", b.length, f.bytes], ["sha256", sha(b), f.sha256]]);
    }
    /* the manifest cannot list itself */
    const extra = there.filter(n => n !== "manifest.json" && !listed.some(f => f.path === n));
    same("the folder", [["files the manifest does not list", extra.join(", "), ""], ["the bytes a visitor fetches", man.fetched_bytes, man.fetched.reduce((n, f) => n + f.bytes, 0)],
      ["the roles", man.fetched.map(f => f.role).join(), "runtime-js,runtime-glue,runtime-wasm,model"]]);
    done((man.fetched_bytes || 0).toLocaleString("en-US") + " bytes for a visitor to fetch");
    group(1, "pinned files", COUNTS.pins);
    for (const n of Object.keys(PINS)) same(n, [["sha256 in the manifest", (man.fetched.find(f => f.path === n) || {}).sha256, PINS[n]]]);
    done();
    group(1, "fixture files", COUNTS.fixture_files);
    for (const [n, bytes, h] of fx.files) { const b = fixture(n); same(n, [["bytes", b.length, bytes], ["sha256", sha(b), h]]); }
    done();
  });

  await guarded(2, () => {
    group(2, "constants, in three places", COUNTS.constants);
    const js = { long_side: D.LONG_INPUT, patch: D.PATCH, min_long: D.MIN_LONG, min_short: D.MIN_SHORT, mean: D.MEAN, std: D.STD };
    for (const [k, v] of Object.entries(fx.constants)) {
      same(k + ", JavaScript", [["value", JSON.stringify(js[k]), JSON.stringify(v)]]);
      same(k + ", manifest", [["value", JSON.stringify(man.input[k]), JSON.stringify(v)]]);
    }
    done();
  });

  await guarded(3, () => {
    group(3, "size of the model's input", COUNTS.sizes);
    for (const [w0, h0, want] of fx.sizes) {
      const s = D.inputSize(w0, h0);
      same(w0 + " x " + h0, [["input", JSON.stringify(s && [s.w, s.h]), JSON.stringify(want)]]);
    }
    done(fx.sizes.filter(f => !f[2]).length + " of them get no estimate");
  });

  await guarded(4, () => {
    group(4, "input tensor", COUNTS.tensors);
    for (const c of fx.tensors) {
      const px = c.file ? fixture(c.file) : new Uint8Array(madePixels(c).buffer);      /* little-endian: R, G, B, then "alpha", which is ignored */
      const x = D.inputTensor(px, c.w, c.h), pairs = [["w", x.w, c.expect[0]], ["h", x.h, c.expect[1]], ["sha256", sha(x.x), c.expect[2]]];
      if (c.file) pairs.push(["the pinned sha256", sha(x.x), VIEWS[c.name].tensor]);
      same(c.name, pairs);
      if (c.name === "teddy") {                                                        /* the same picture as RGBA, any alpha */
        const a = new Uint8Array(4 * c.w * c.h);
        for (let k = 0; k < c.w * c.h; k++) { a.set(px.subarray(3 * k, 3 * k + 3), 4 * k); a[4 * k + 3] = 37 * k; }
        same(c.name + ", RGBA with a varying alpha", [["sha256", sha(D.inputTensor(a, c.w, c.h).x), VIEWS.teddy.tensor]]);
      }
    }
    done("the two pinned ones among them");
  });

  await guarded(5, () => {
    group(5, "output to rho, depth and delay", COUNTS.outputs);
    for (const c of fx.outputs) {
      const q = c.file ? floats(fixture(c.file)) : madeOutput(c);
      let r = null, why = null;
      try { r = outputToMap(q, c.w, c.h, c.W, c.H, c.near, c.far); } catch (e) { why = e.notFinite === true ? "not finite" : String(e); }
      if (!r || c.expect === "not finite") { same(c.name, [["refused as", why, typeof c.expect === "string" ? c.expect : null]]); continue; }
      same(c.name, [["lo", r.lo, c.expect.lo], ["hi", r.hi, c.expect.hi], ["below", r.below, c.expect.below], ["above", r.above, c.expect.above],
        ["rho", sha(r.rho), c.expect.rho_sha256], ["depth", sha(r.depth), c.expect.depth_sha256], ["delay", sha(r.tau), c.expect.tau_sha256]]);
    }
    done(fx.outputs.filter(c => c.expect === "not finite").length + " of them refused, as they should be");
  });

  await guarded(6, async () => {
    group(6, "the committed model, run here", COUNTS.model);
    const rows = [], strict = process.arch === "x64";
    await runViews((name, v, q, x, ms) => {
      const got = sha(q), size = S.fitSize(v.w0, v.h0), map = a => outputToMap(a, x.w, x.h, size.W, size.H, NEAR, FAR);
      const d = difference(map(q), map(floats(fixture(name + "_float32.f32"))));
      const over = Object.keys(BOUNDS).filter(k => !(d[k] <= BOUNDS[k])).map(k => k + " " + d[k]);
      if (got !== v.output && !strict) rows.push("     note: " + name + "'s output has sha256 " + got + " on " + process.arch + ", not the pinned one; the bounds decide");
      same(name, [["the output's sha256", strict || got === v.output ? got : v.output, v.output], ["bounds not kept", over.join(", "), ""]]);
      rows.push("     " + (name + " ".repeat(9)).slice(0, 9) + "against float32: mean " + d.mean.toExponential(1) + " (at most " + BOUNDS.mean + "), 99th percentile " + d.p99.toExponential(1) +
        " (" + BOUNDS.p99 + "), " + (100 * d.share).toFixed(1) + " % in another 0.4 ns bin (" + 100 * BOUNDS.share + " %), at most " + d.bins + " bins away (" + BOUNDS.bins + "); " + (ms / 1000).toFixed(1) + " s");
    });
    done("sha256 of the output" + (strict ? "" : " not demanded on " + process.arch) + ", and the bounds");
    rows.forEach(r => console.log(r));
  });

  failures.forEach(f => console.log("FAIL: " + f));
  const s = ((performance.now() - t0) / 1000).toFixed(1) + " s";
  if (failures.length) { console.log("\n" + failures.length + " failure(s), " + s); return 1; }
  console.log("PASS: " + Object.values(COUNTS).reduce((a, n) => a + n, 0) + " cases in 6 groups, " + s);
  return 0;
}

async function main() {
  if (process.argv.includes("--write-outputs")) {
    await runViews((name, v, q) => {
      fs.writeFileSync(path.join(FILES, name + "_v16s.f32"), new Uint8Array(q.buffer, q.byteOffset, q.byteLength));
      console.log(name + "_v16s.f32: sha256 " + sha(q) + (sha(q) === v.output ? ", the pinned one" : ", NOT the pinned one"));
    });
    return 0;
  }
  console.log("Depth gate (node tools/check_depth.js), Node " + process.version + ", " + process.arch);
  return gate();
}
main().then(c => process.exit(c), e => { console.log("FAIL: " + (e && e.stack || e)); process.exit(1); });
