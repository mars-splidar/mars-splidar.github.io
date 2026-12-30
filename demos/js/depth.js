/* Depth from one image: what a page calls (stage SS-D2). WEBSITE_BUILD_STATUS.md
 * 3.10. The Scene simulator (scene.js) loads this file when an image comes
 * without a depth map.
 *
 * A classic script. Load it after explorer-model.js, scene-model.js and
 * depth-model.js; it sets one global, MarsDepth, and does nothing until it is
 * called. The files of demos/depth/ (64.6 MB) are requested by estimate() and
 * by nothing else.
 *
 *   MarsDepth.supported()        can this browser do it? true or false. Requests nothing.
 *   MarsDepthModel.inputSize(w0, h0)      null: too small or too narrow, offer no estimate
 *
 *   var job = MarsDepth.estimate({ pixels: rgba, width: w0, height: h0, onStage: f });
 *     pixels    8-bit RGBA (canvas ImageData.data) or RGB, at the image's own size.
 *               Read before estimate() returns, and not kept.
 *     onStage   optional; called with
 *                 { stage: "fetching", done, total }   bytes. Only when something has to be
 *                                       fetched: a later estimate has it in Cache Storage.
 *                                       `done` starts at what is kept already, never falls,
 *                                       and ends at `total`
 *                 { stage: "starting" }                the runtime and the model are set up
 *                 { stage: "estimating" }              the model runs
 *   job.result    a Promise of { q, w, h }: the model's output, w * h float32 values,
 *                 all finite, larger is nearer. MarsDepthModel makes the delay map of it.
 *                 It is rejected with an Error whose .kind is
 *                   "load"   the files did not load: a request or a checksum failed
 *                   "run"    the depth could not be estimated: the runtime or the model
 *                            failed, or the output holds a value that is not a number
 *                 .detail says what happened, in words that are not for the page.
 *   job.giveUp()  ends the Worker at once, whatever it is doing. After it onStage is not
 *                 called, and job.result is neither fulfilled nor rejected. Without effect
 *                 when the estimate is over.
 *
 * One estimate at a time: estimate() gives up the one that is still running.
 * An image that is too small or too narrow, or pixels that do not fit the size, throw a
 * RangeError from estimate() itself.
 *
 * The work is in depth-worker.mjs, a module Worker that is ended after every
 * estimate. Everything comes from the site's own origin, by paths relative to
 * this script.
 */
(function (root) {
  "use strict";

  var WORKER = new URL("depth-worker.mjs", document.currentScript.src).href;
  var running = null, kept = null;

  /* a module that uses one SIMD instruction: the runtime needs WebAssembly with SIMD */
  var SIMD = [0, 97, 115, 109, 1, 0, 0, 0, 1, 5, 1, 96, 0, 1, 123, 3, 2, 1, 0, 10, 10, 1, 8, 0, 65, 0, 253, 15, 253, 98, 11];

  function moduleWorkers() {
    var asked = false;
    /* a browser with module Workers reads `type`; the address is not valid, so no Worker starts */
    try { new Worker("http://[", { get type() { asked = true; return "module"; } }).terminate(); } catch (e) { /* always */ }
    return asked;
  }

  /* A private window of WebKit drops a cache when the last handle on it closes,
     and the Worker's closes with the Worker. So the page holds one too. */
  function hold(name) {
    if (!kept && root.caches) kept = root.caches.open(name).catch(function () { kept = null; });
  }

  /* Cache Storage is not needed: without it every estimate fetches the files */
  function supported() {
    try {
      return typeof Worker === "function" && typeof WebAssembly === "object" && WebAssembly.validate(new Uint8Array(SIMD)) &&
             !!(root.crypto && root.crypto.subtle) && typeof ReadableStream === "function" && moduleWorkers();
    } catch (e) { return false; }
  }

  function failure(kind, detail) {
    var e = new Error(kind === "load" ? "the depth model did not load" : "the depth could not be estimated");
    e.kind = kind; e.detail = detail;
    return e;
  }

  function estimate(o) {
    var D = root.MarsDepthModel, input = D.inputTensor(o.pixels, o.width, o.height), onStage = o.onStage;
    var w = input.w, h = input.h, worker = null, over = false, ready = false, job;
    o = null;                                            /* the pixels are not kept while the files load */

    function end() {
      over = true;
      if (worker) { worker.onmessage = worker.onerror = worker.onmessageerror = null; worker.terminate(); worker = null; }
      if (running === job) running = null;
    }

    if (running) running.giveUp();
    job = {
      giveUp: function () { if (!over) end(); },
      result: new Promise(function (resolve, reject) {
        function fail(kind, detail) { if (!over) { end(); reject(failure(kind, detail)); } }
        try { worker = new Worker(WORKER, { type: "module" }); } catch (e) { fail("run", String(e)); return; }
        /* before the Worker's first word an error means that its script did not load */
        worker.onerror = function (ev) { if (ev.preventDefault) ev.preventDefault(); fail(ready ? "run" : "load", ev.message || "the Worker's script did not load"); };
        worker.onmessageerror = function () { fail("run", "a message of the Worker could not be read"); };
        worker.onmessage = function (ev) {
          var m = ev.data;
          if (over) return;
          if (m.type === "ready") { ready = true; hold(m.cache); }
          else if (m.type === "failed") fail(m.kind, m.detail);
          else if (m.type === "result") {
            if (!D.allFinite(m.q)) fail("run", "the output holds a value that is not a number");
            else { end(); resolve({ q: m.q, w: w, h: h }); }
          } else if (onStage) onStage(m.type === "fetching" ? { stage: m.type, done: m.done, total: m.total } : { stage: m.type });
        };
        worker.postMessage({ x: input.x, w: w, h: h }, [input.x.buffer]);
        input = null;
      })
    };
    if (!over) running = job;
    return job;
  }

  root.MarsDepth = { supported: supported, estimate: estimate };
})(self);
