/* Depth from one image: the Worker (stage SS-D2). depth.js starts one for an
 * estimate and ends it afterwards. Ending it is the only thing that gives the
 * memory back.
 *
 * It fetches the manifest of demos/depth/, then the runtime and the model from
 * the site's own origin, checks each file's sha256 before use, keeps checked
 * files in Cache Storage under their sha256, and runs the model once on one
 * WebAssembly thread. Nothing runs from a file that was not checked: the two
 * scripts of the runtime are imported from the checked bytes, not by address.
 *
 *   in    { x, w, h }                              one message, the input tensor
 *   out   { type: "ready", cache }                 the script runs; the cache's name
 *         { type: "fetching", done, total }        bytes, only if something has to be fetched
 *         { type: "starting" }, { type: "estimating" }
 *         { type: "result", q }                    w * h float32 values
 *         { type: "failed", kind: "load" | "run", detail }
 *
 * The fifteenth gate (tools/check_depth.js) imports runModel from this file
 * and runs the committed model with it in Node.
 */

/* A new name when the layout of the cache changes, not when a file does: files
   are kept under their sha256, and those the manifest no longer names are dropped. */
export const CACHE = "mars-depth-v1", CACHE_PREFIX = "mars-depth-";

/* One estimate. runtimeJs, runtimeGlue: addresses of the runtime's two scripts;
   wasm, model: their bytes. -> Float32Array of h * w values */
export async function runModel({ runtimeJs, runtimeGlue, wasm, model, x, w, h, onStart }) {
  const ort = await import(runtimeJs);
  ort.env.logLevel = "error";
  ort.env.wasm.numThreads = 1;
  ort.env.wasm.proxy = false;
  ort.env.wasm.wasmBinary = wasm;
  ort.env.wasm.wasmPaths = { mjs: runtimeGlue };
  const session = await ort.InferenceSession.create(model, { executionProviders: ["wasm"], logSeverityLevel: 3 });
  if (onStart) onStart();
  const out = await session.run({ [session.inputNames[0]]: new ort.Tensor("float32", x, [1, 3, h, w]) });
  const t = out[session.outputNames[0]], q = await t.getData();
  if (!(q instanceof Float32Array) || q.length !== w * h) throw new Error("the output has " + t.type + " " + t.dims);
  return q.slice();
}

class LoadError extends Error {}

const hex = b => Array.from(new Uint8Array(b), v => v.toString(16).padStart(2, "0")).join("");
const good = async (u8, f) => u8.length === f.bytes && hex(await crypto.subtle.digest("SHA-256", u8)) === f.sha256;

async function estimate({ x, w, h }) {
  const base = new URL("../depth/", import.meta.url);
  const address = f => new URL(f.path, base).href, key = f => new URL("sha256-" + f.sha256, base).href;

  async function get(url, mode) {
    let r;
    try { r = await fetch(url, { cache: mode, credentials: "same-origin" }); } catch (e) { throw new LoadError(url + ": " + e.message); }
    if (!r.ok) throw new LoadError(url + ": HTTP " + r.status);
    return r;
  }

  /* revalidated, so that an old manifest never meets new files */
  let manifest;
  try { manifest = await (await get(new URL("manifest.json", base).href, "no-cache")).json(); } catch (e) { throw e instanceof LoadError ? e : new LoadError("manifest.json: " + e.message); }
  const files = manifest.fetched, total = manifest.fetched_bytes, have = {};

  /* without Cache Storage, or if it refuses, everything still works and is fetched each time */
  let cache = null;
  try { cache = await caches.open(CACHE); } catch { cache = null; }
  if (cache) for (const f of files) {
    try {
      const r = await cache.match(key(f));
      if (!r) continue;
      const u8 = new Uint8Array(await r.arrayBuffer());
      if (await good(u8, f)) have[f.role] = u8; else await cache.delete(key(f));
    } catch { /* fetched below */ }
  }

  /* `done` never goes back: a file that is fetched twice counts once */
  let before = files.reduce((n, f) => n + (have[f.role] ? f.bytes : 0), 0), told = -1;
  const tell = n => { if (n > told) { told = n; postMessage({ type: "fetching", done: n, total }); } };

  async function fetchFile(f, mode) {
    const r = await get(address(f), mode), u8 = new Uint8Array(f.bytes);
    let n = 0, last = 0;
    try {
      /* the size comes from the manifest: content-length is that of the compressed response */
      for (const reader = r.body.getReader(); ;) {
        const { done, value } = await reader.read();
        if (done) break;
        if (n + value.length > f.bytes) { reader.cancel().catch(() => {}); return null; }
        u8.set(value, n); n += value.length;
        if (n - last >= 262144) { last = n; tell(before + n); }
      }
    } catch (e) { throw new LoadError(address(f) + ": " + e.message); }
    return n === f.bytes && await good(u8, f) ? u8 : null;
  }
  for (const f of files) {
    if (have[f.role]) continue;
    tell(before);
    const u8 = await fetchFile(f, "default") || await fetchFile(f, "reload");
    if (!u8) throw new LoadError(address(f) + ": its sha256 is not the manifest's");
    have[f.role] = u8;
    before += f.bytes; tell(before);
    if (cache) try { await cache.put(key(f), new Response(u8, { headers: { "Content-Type": "application/octet-stream" } })); } catch { /* not kept */ }
  }
  if (cache) try {                                             /* what an earlier version of the site kept */
    const now = new Set(files.map(key));
    for (const r of await cache.keys()) if (!now.has(r.url)) await cache.delete(r);
    for (const n of await caches.keys()) if (n.startsWith(CACHE_PREFIX) && n !== CACHE) await caches.delete(n);
  } catch { /* they stay */ }

  postMessage({ type: "starting" });
  const script = u8 => URL.createObjectURL(new Blob([u8], { type: "text/javascript" }));
  const q = await runModel({ runtimeJs: script(have["runtime-js"]), runtimeGlue: script(have["runtime-glue"]), wasm: have["runtime-wasm"], model: have.model,
                             x, w, h, onStart: () => postMessage({ type: "estimating" }) });
  postMessage({ type: "result", q }, [q.buffer]);
}

if (typeof WorkerGlobalScope !== "undefined" && self instanceof WorkerGlobalScope) {
  self.onmessage = ev => {
    estimate(ev.data).catch(e => postMessage({ type: "failed", kind: e instanceof LoadError ? "load" : "run", detail: String(e && e.message || e) }));
  };
  postMessage({ type: "ready", cache: CACHE });
}
