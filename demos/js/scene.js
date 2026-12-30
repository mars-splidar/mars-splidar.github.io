/* The Scene simulator (guide 0.10), stages SS-B and SS-D3: the page's behaviour.
 *
 * Layout, look and behaviour are the approved concept's
 * (build_instructions/review/concepts/scene_simulator/standalone/). Every
 * number comes from js/explorer-model.js (the tables and the displayed
 * precision), js/scene-model.js (the scene rule, the grey-PNG reader, the
 * sampler) and, for an estimated depth map, js/depth-model.js: this file holds
 * no copy of a rule.
 *
 * LOADING. Until its panel is first shown this file fetches nothing and
 * creates no Worker. Then: the manifest, the table of the controls' setting and
 * the four example pictures. The Workers start with the first scene.
 * js/depth-model.js and js/depth.js are added when an image first comes without
 * a depth map; what they fetch, only when the visitor asks for an estimate.
 *
 * SAMPLING. One job per sampling, frozen when it starts: the table, B, N, the
 * seed and the two maps. Row ranges go to idle Workers (js/scene-worker.js),
 * which return their buffers; a result of an older job is dropped. Without
 * Workers the same rows are sampled here, a few per timer tick.
 *
 * DRAWING. Every change marks what it touches and asks for one animation frame.
 * Only the sweep of the time slice keeps a loop running, and only while the
 * slice is on the screen. Nothing sampled from another table is ever drawn.
 */
(function () {
  "use strict";

  var M = window.MarsExplorerModel, SM = window.MarsSceneModel;
  var root = document.getElementById("scene-root"), panel = document.getElementById("demo-1");
  if (!root || !panel || !M || !SM || root._marsScene) return;
  root._marsScene = true;

  var TABLES = root.getAttribute("data-tables"), SCENES = root.getAttribute("data-scenes"), WORKER = root.getAttribute("data-worker");
  var TD = [15, 30, 45, 60, 75, 90, 105], SIGS = [0.2, 2, 5];
  var C = { green: "#0E7A46", grey: "#5A5A5A", dark: "#1F1F1F", frame: "#7b817d", grid: "#e9ecea", gold: "#CFB991", ink: "#14181A" };
  var DEPTH = [[236, 246, 239], [159, 214, 190], [70, 160, 150], [28, 96, 122], [20, 40, 70]];   /* near is light */
  var FONT = '"IBM Plex Sans", "IBM Plex Sans Fallback", Arial, sans-serif';
  var SWEEP = 7000;                  /* one pass of the slice through the laser period */
  var FOLLOW = 100;                  /* a dragged slider is followed while a cube takes less than this */
  var REST = 200;                    /* otherwise the cube is sampled once the slider has rested this long */
  var DIM = 150;                     /* after this the rows of the last cube are dimmed */
  var ROWS = 8;                      /* rows per message: also how soon a change can cancel */
  var VIEW_SIDE = 1024;              /* long side of the copy of an upload that is shown */
  var F = M.fmt;

  var st = { s: 8, b: 0.5, td: 4, sig: 1, n: 200, near: 3.2, far: 11.8, flip: false, seed: 20261228, expected: false };
  var sel = { x: 0, y: 0 }, view = "slice";
  var manifest = null, manifestFailed = false, tables = {};
  var scene = null;                  /* { example, name, W, H, g, depth, rho, filled, stretched, view, aspect, imageFile, depthFile };
                                        an upload also has { file, w0, h0 }. Of depth and rho (an estimate, 1 is the nearest) one at most is there */
  var opened = false;

  var $ = function (id) { return document.getElementById(id); };
  function setText(id, s) { var el = $(id); if (el.textContent !== s) el.textContent = s; }
  function setHTML(id, s) { var el = $(id); if (el._html !== s) { el.innerHTML = s; el._html = s; } }
  function each(nodes, fn) { Array.prototype.forEach.call(nodes, fn); }
  function media(q, fn) {            /* a media query that calls fn when it changes */
    var mq = window.matchMedia ? window.matchMedia(q) : { matches: false };
    if (mq.addEventListener) mq.addEventListener("change", fn); else if (mq.addListener) mq.addListener(fn);
    return mq;
  }
  var reduced = media("(prefers-reduced-motion: reduce)", function () {
    if (reduced.matches) { wanted = false; rest(); }
    schedule(ALL);
  });
  var coarse = media("(pointer: coarse)", function () { schedule(TEXT); });

  /* ---------------------------------------------------------- frames */
  var SLICE = 1, HIST = 2, INPUTS = 4, TEXT = 8, ALL = 15, dirty = 0, raf = 0;
  function schedule(f) { dirty |= f; if (!raf && opened) raf = requestAnimationFrame(onFrame); }
  function onFrame(ts) {
    raf = 0;
    var f = dirty; dirty = 0;
    if (panel.hidden) return;
    var changedText = f !== 0;       /* the sweep alone changes no read-out */
    if (sweeping()) {
      if (lastTs) t = (t + Math.min(100, ts - lastTs) / SWEEP * nb) % nb;
      lastTs = ts; f |= SLICE | HIST;
    } else lastTs = 0;
    if (f & TEXT) controls();
    if (f & INPUTS) drawInputs();
    var still = held();
    if (f & SLICE && !(still && view === "slice")) drawSlice();
    if (!still) {
      if (f & HIST) drawHist();
      if (changedText) readout();
      if (drawable() && job.done) shownCube = { scene: scene, key: job.key };
    }
    if (f) syncTime();
    if (again && job && job.done) restart();       /* finish() left it to be seen first */
    if (sweeping()) schedule(0);
  }

  /* ---------------------------------------------------------- tables */
  function key() { return TD[st.td] + "/" + SIGS[st.sig]; }
  function want(retry) {             /* the entry for the controls' setting, fetched if new; a failed
                                        one is fetched again only when chosen again */
    if (!manifest) return null;
    var k = key(), e = tables[k];
    if (e && (e.state !== "failed" || !retry)) return e;
    e = tables[k] = { state: "loading", t: null };
    M.fetchTable(TABLES, manifest, TD[st.td], SIGS[st.sig]).then(function (tb) {
      e.state = "ready"; e.t = tb;
      if (k === key()) restart();
    }, function (err) {
      e.state = "failed"; warn(err); schedule(ALL);
    });
    return e;
  }
  function state() {                 /* "ready", "loading" or "error" */
    if (manifestFailed) return "error";
    var e = want();
    return !e || e.state === "loading" ? "loading" : e.state === "failed" ? "error" : "ready";
  }
  function warn(err) { if (window.console && console.warn) console.warn("MaRS scene simulator:", err); }
  function limits() { return SM.depthLimits(manifest ? M.delayRange(manifest, SIGS[st.sig]) : [10, 90]); }
  function tenth(v) { return Math.round(v * 10) / 10; }
  function clampDepths() {           /* inside the limits of the pulse width, at least 0.5 m apart */
    var L = limits();
    st.near = tenth(SM.clamp(st.near, L.near, L.far - 0.5));
    st.far = tenth(SM.clamp(st.far, st.near + 0.5, L.far));
  }

  /* ---------------------------------------------------------- files */
  function said(text) { return { said: text }; }
  function unreadable(name) { return said(name + " could not be read as an image. Use a PNG, JPEG or WebP file."); }
  function bytesOf(url) {
    return fetch(url).then(function (r) { if (!r.ok) throw new Error(url + ": HTTP " + r.status); return r.arrayBuffer(); })
      .then(function (b) { return new Uint8Array(b); });
  }
  function bitmapOf(file) { return Promise.resolve().then(function () { return createImageBitmap(file); }); }
  /* RGBA of a bitmap at its own size, read in tiles: a phone refuses a canvas as large as its photographs */
  function pixelsOf(bm) {
    var w = bm.width, h = bm.height, out = new Uint8ClampedArray(w * h * 4), TW = Math.min(w, 4096), TH = Math.min(h, 1024);
    var c = document.createElement("canvas"); c.width = TW; c.height = TH;
    var x = c.getContext("2d", { willReadFrequently: true });
    for (var y0 = 0; y0 < h; y0 += TH) for (var x0 = 0; x0 < w; x0 += TW) {
      var tw = Math.min(TW, w - x0), th = Math.min(TH, h - y0);
      x.clearRect(0, 0, TW, TH); x.drawImage(bm, -x0, -y0);
      var d = x.getImageData(0, 0, tw, th).data;
      for (var r = 0; r < th; r++) out.set(d.subarray(r * tw * 4, (r + 1) * tw * 4), ((y0 + r) * w + x0) * 4);
    }
    return out;
  }
  function shownCopy(bm) {           /* what the page draws of an upload; the bitmap itself is freed */
    var s = Math.min(1, VIEW_SIDE / Math.max(bm.width, bm.height)), c = document.createElement("canvas");
    c.width = Math.max(1, Math.round(bm.width * s)); c.height = Math.max(1, Math.round(bm.height * s));
    var x = c.getContext("2d"); x.imageSmoothingQuality = "high"; x.drawImage(bm, 0, 0, c.width, c.height);
    return c;
  }
  function readImage(file) {         /* -> a scene without a depth map */
    return bitmapOf(file).catch(function () { throw unreadable(file.name); }).then(function (bm) {
      var size, g, shown, w = bm.width, h = bm.height;
      try {
        try { size = SM.fitSize(w, h); } catch (e) { throw said(file.name + " is too small or too narrow for the demo."); }
        try { g = SM.relativeSignal(SM.resampleLuma(pixelsOf(bm), w, h, size.W, size.H)); shown = shownCopy(bm); } catch (e) { warn(e); throw unreadable(file.name); }
      } finally { bm.close(); }
      return { example: -1, name: file.name, W: size.W, H: size.H, g: g, depth: null, rho: null, filled: 0, stretched: false,
               view: shown, aspect: w / h, imageFile: file.name, depthFile: "", file: file, w0: w, h0: h };
    });
  }
  /* -> { v, w, h }: a grey PNG through the site's reader, anything else as the browser decodes it */
  function readDepth(file) {
    function viaBrowser() {
      return bitmapOf(file).then(function (bm) {
        try { return { v: SM.lumaMap(pixelsOf(bm)), w: bm.width, h: bm.height }; } finally { bm.close(); }
      });
    }
    return file.arrayBuffer().then(function (buf) {
      var u = new Uint8Array(buf);
      if (!(u[0] === 137 && u[1] === 80 && u[2] === 78 && u[3] === 71)) return viaBrowser();
      return SM.decodeGreyPng(u).then(function (p) { return { v: SM.depthValues(p), w: p.width, h: p.height }; }, function (e) {
        if (["not a greyscale PNG", "not 8 or 16 bits per pixel", "interlaced"].indexOf(e.reason) >= 0) return viaBrowser();
        throw e;
      });
    }).catch(function (e) { warn(e); throw unreadable(file.name); });
  }
  function fitDepth(sc, d, file) {   /* gives the scene its depth map, or refuses the file and leaves the scene as it is */
    var f;
    try { f = SM.fillDepth(SM.resampleNearest(d.v, d.w, d.h, sc.W, sc.H), sc.W, sc.H); }
    catch (e) { throw said(file.name + " holds no depth value, so it was not used."); }
    sc.depth = f.depth; sc.rho = null; sc.filled = f.filled; sc.depthFile = file.name;
    sc.stretched = Math.abs(Math.log((d.w / d.h) / sc.aspect)) > Math.log(1.02);
  }

  /* ---------------------------------------------------------- the scene
     Files and examples load in their own time. `asked` numbers what replaces
     the scene (an example, an image): an older one that arrives late is
     dropped. `coming` is what the page will hold once they have arrived. */
  var asked = 0, coming = "none", loading = Promise.resolve(), waiting = null;   /* waiting: a depth map without its image */

  function useExample(i) {
    var n = ++asked, b = examples[i], name = b.getAttribute("data-name"), at = SCENES + b.getAttribute("data-example"), picture = b.querySelector("img");
    coming = "example"; waiting = null; giveUp(); refusal(""); clearNote();
    loading = Promise.all([bytesOf(at + "_signal.png").then(SM.decodeGreyPng), bytesOf(at + "_depth.png").then(SM.decodeGreyPng), picture.decode()])
      .then(function (r) {
        if (n !== asked) return;
        st.flip = false;
        setScene({ example: i, name: name, W: r[0].width, H: r[0].height, g: SM.relativeSignal(r[0].samples), depth: SM.depthValues(r[1]), rho: null,
                   filled: 0, stretched: false, view: picture, aspect: 1, imageFile: "", depthFile: "" });
        fold(true);
      }).catch(function (e) { warn(e); if (n === asked) back(said(name + " did not load. Reload the page to try again.")); });
  }
  /* an image, alone or with the depth map dropped beside it or waiting for it */
  function useImage(file, pair) {
    if (pair) waiting = pair;
    var n = ++asked, depth = waiting;
    coming = "upload"; giveUp(); refusal(""); clearNote();
    if (!depth) loadEngine();
    loading = Promise.all([readImage(file), depth ? readDepth(depth).then(null, function (e) { return { refused: e }; }) : null])
      .then(function (r) {
        if (n !== asked) return;
        var sc = r[0], why = r[1] && r[1].refused;
        if (waiting === depth) waiting = null;
        if (r[1] && !why) try { fitDepth(sc, r[1], depth); } catch (e) { why = e; }
        fold(false); setScene(sc);
        if (why) back(why);
      }).catch(function (e) {
        if (n !== asked) return;
        if (scene && scene.example < 0) waiting = null;                    /* else the depth map still waits */
        back(e);
      });
  }
  function useDepth(file) {
    var n = asked;
    refusal(""); clearNote();
    if (coming !== "upload") {       /* no image to go with: it waits for the next one */
      waiting = file; fold(false); notice();
      readDepth(file).catch(function (e) { if (waiting === file) { waiting = null; back(e); } });
      return;
    }
    loading = Promise.all([readDepth(file), loading]).then(function (r) {
      if (n !== asked) return;
      if (!scene || scene.example >= 0) { waiting = file; notice(); return; }      /* the image before it was refused */
      fitDepth(scene, r[0], file);
      if (failedEstimate) refusal("");                    /* it asked for this depth map */
      setScene(scene);
    }).catch(function (e) { if (n === asked) back(e); });
  }
  function back(e) {                 /* a refusal: the scene is as it was */
    coming = !scene ? "none" : scene.example >= 0 ? "example" : "upload";
    if (e.said) { refusal(e.said); fold(false); } else warn(e);
    notice();
  }

  function setScene(sc) {
    if (est && (est.scene !== sc || sc.depth)) giveUp();
    if (sc.rho) st.flip = false;
    if (!scene || scene.W !== sc.W || scene.H !== sc.H) sel = { x: Math.round(0.36 * sc.W), y: Math.round(0.55 * sc.H) };
    scene = sc; moved = false; rel = null;
    root.setAttribute("data-scene", "ready");
    var files = [sc.imageFile, sc.depthFile, sc.rho ? "depth estimated" : ""].filter(Boolean).join(", ");
    setText("ss-scene-label", sc.example >= 0 ? "Example: " + sc.name : (sc.depthFile ? "Your files: " : "Your file: ") + files);
    setText("ss-fold-name", sc.example >= 0 ? sc.name : files); $("ss-fold-name").classList.toggle("is-est", !!sc.rho);
    $("ss-in-flip").checked = st.flip; $("ss-in-flip").disabled = !!sc.rho; $("ss-in-flip").parentNode.classList.toggle("is-off", !!sc.rho);
    [["ss-cap-depth", !sc.rho], ["ss-cap-est", sc.rho], ["ss-map-depth", !sc.rho], ["ss-map-est", sc.rho]].forEach(function (p) { $(p[0]).hidden = !p[1]; });
    $("ss-cv-depth").setAttribute("aria-label", sc.rho ? $("ss-alt-est").textContent : DEPTH_LABEL);
    each(examples, function (b, i) { b.setAttribute("aria-pressed", i === sc.example ? "true" : "false"); });
    each([$("ss-cv-slice"), $("ss-cv-image"), $("ss-cv-depth")], function (cv) { cv.tabIndex = 0; });
    notice(); restart();
  }
  function share(a, n) { var p = Math.max(0.1, 100 * a / n); return F.fixed(p, p < 9.95 ? 1 : 0); }     /* some, so never 0.0 */
  var DEPTH_LABEL = $("ss-cv-depth").getAttribute("aria-label");
  function notice() {                /* what the scene still needs, or what was done to its depth map */
    var s = [], offer = false;
    if (waiting) s.push("Add the image too. It sets each pixel's signal.");
    else if (scene && scene.example < 0) {
      if (scene.rho) s.push("This depth map is an estimate from the image, not a measurement. It was made in your browser by Depth Anything V2 Small, a model that is not part of MaRS. An image with no depth in it, such as a screenshot, gets a depth map too.");
      else if (!scene.depth) {
        loadEngine(); offer = canEstimate();
        s.push("No depth map yet, so every pixel sits at the same distance. Add a depth map" + (offer ? ", or estimate one from the image." : " to give the scene its depth."));
      }
      if (scene.filled) s.push(share(scene.filled, scene.W * scene.H) + " % of the depth map had no measurement. Those pixels took the nearest known value.");
      if (scene.stretched) s.push("The depth map has a different shape from the image and was stretched to fit.");
    }
    onItsWay = false;
    $("ss-est").hidden = !offer; $("ss-btn-est").disabled = !!est;
    setText("ss-est-line", est && est.line || SIZE_LINE);
    note(s.join(" "));
  }
  function note(s) { setText("ss-msg-info", s); $("ss-info").hidden = !s; speak("ss-live-note", s, 300); }
  var onItsWay = false;              /* a file is being read: notice() is called when that is over */
  function clearNote() { onItsWay = true; note(""); }
  var failedEstimate = false;        /* the refusal shown is an estimate's */
  function refusal(s, ofEstimate) { failedEstimate = !!ofEstimate; setText("ss-msg-err", s); $("ss-msg-err").hidden = !s; }

  /* ---------------------------------------------------------- depth from the image (guide 0.10, v3.2)
     js/depth.js does the work and documents it. An estimate belongs to the scene
     it was started for: whatever replaces that scene, or gives it a depth map,
     gives the estimate up, and `est` is no longer it. */
  var est = null;                    /* the estimate under way: { scene, job, stage, line, keys } */
  var engine = null;                 /* the two scripts: null, "loading", "ready" or "failed" */
  var able = null;                   /* can this browser run the model? asked once */
  var SIZE_LINE = $("ss-est-line").textContent;

  function loadEngine() {            /* once per visit; without it there is no button and nothing is said */
    if (engine) return;
    engine = "loading";
    Promise.all(root.getAttribute("data-depth").split(" ").map(function (src) {
      return new Promise(function (resolve, reject) {
        var s = document.createElement("script");
        s.async = false;             /* in this order */
        s.onload = resolve; s.onerror = function () { reject(new Error(src + " did not load")); };
        s.src = src; document.head.appendChild(s);
      });
    })).then(function () { engine = "ready"; if (!onItsWay) notice(); }, function (e) { engine = "failed"; warn(e); });
  }
  function canEstimate() {
    if (engine !== "ready") return false;
    if (able === null) able = window.MarsDepth.supported();
    return able && !!window.MarsDepthModel.inputSize(scene.w0, scene.h0);
  }
  function giveUp() {
    if (est && est.job) est.job.giveUp();
    est = null;
  }
  function estimate(keys) {
    var e = est = { scene: scene, job: null, stage: "", line: "", keys: keys };
    refusal(""); notice();
    bitmapOf(e.scene.file).then(function (bm) {
      try {
        if (e !== est) return null;
        e.job = window.MarsDepth.estimate({ pixels: pixelsOf(bm), width: bm.width, height: bm.height, onStage: function (s) { stage(e, s); } });
      } finally { bm.close(); }
      return e.job.result;
    }).then(function (r) {
      if (e !== est) return;
      e.scene.rho = window.MarsDepthModel.relativeNearness(r.q, r.w, r.h, e.scene.W, e.scene.H).rho;
      est = null; setScene(e.scene);
      refocus(e, $(docked ? "ss-btn-fold" : "ss-cv-depth"));               /* the button is gone */
    }).catch(function (err) {
      if (e !== est) return;
      est = null; warn(err.detail || err);
      refusal(err.kind === "load" ? "The depth model did not load. Press the button to try again."
                                  : "The depth could not be estimated in this browser. Add a depth map instead.", true);
      fold(false); notice(); refocus(e, $("ss-btn-est"));
    });
  }
  function stage(e, s) {             /* the line beside the button; a screen reader hears each sentence once, without the number */
    if (e !== est) return;
    var fetching = s.stage === "fetching", text = fetching ? "Downloading the depth model\u2026" : "Estimating depth\u2026";
    e.line = fetching ? text + " " + Math.floor(100 * s.done / s.total) + " %" : text;
    setText("ss-est-line", e.line);
    if (e.stage !== text) { e.stage = text; speak("ss-live-note", text, 0); }
  }
  /* a button that is disabled or hidden loses the focus: if it was pressed with a key, the focus goes on
     from here, unless it is elsewhere by now */
  function refocus(e, el) {
    var a = document.activeElement;
    if (e.keys && (!a || a === document.body || a === $("ss-btn-est"))) el.focus({ preventScroll: true });
  }

  /* ---------------------------------------------------------- sampling */
  var rel = null;                    /* { of, flip, map }: the relative depth of the scene, 0 the nearest */
  var job = null;                    /* the sampling under way, or the last one: frozen when it starts */
  var full = null;                   /* the last complete cube: a job */
  var pool = [];                     /* the two cube buffers */
  var shownCube = null;              /* { scene, key } of the complete cube the canvases show */
  var gen = 0, queue = [], again = false, lastMs = 0, later = null, dimTimer = null;
  var workers = null;                /* null: not started; []: none to be had, sample here */

  function relOf() {
    var of = scene.rho || scene.depth;
    if (!rel || rel.of !== of || rel.flip !== st.flip)
      rel = { of: of, flip: st.flip, map: scene.rho ? scene.rho.map(function (r) { return 1 - r; }) : scene.depth ? SM.relativeDepth(scene.depth, st.flip).rel : new Float64Array(scene.W * scene.H).fill(0.5) };
    return rel.map;
  }
  /* an estimate is inverse depth and has its own placement (status 3.10, step 5) */
  function delays(map) { return scene.rho ? window.MarsDepthModel.place(scene.rho, st.near, st.far).tau : SM.delayMap(map, st.near, st.far); }
  function buffer(len, keep) {       /* a cube buffer that is not `keep`; never more than two are held */
    var b = pool.filter(function (x) { return x.length === len && x !== keep; })[0] || new Uint16Array(len);
    pool = keep ? [b, keep] : [b];
    return b;
  }
  function cancel() { queue = []; if (job) job.dead = true; }     /* late results are dropped; its picture may stay */
  function busy() { return !!job && !job.done && !job.dead; }

  function restart() {               /* sample the controls' setting now */
    clearTimeout(later); again = false;
    clampDepths(); schedule(ALL);
    var e = opened ? want() : null;
    if (!scene) return;
    if (!e || e.state !== "ready") { cancel(); return; }
    var tb = e.t, W = scene.W, H = scene.H, n = W * H, map = relOf(), last = full;
    if (last && (last.key !== key() || last.W !== W || last.H !== H || (docked && tb.nBins > 250))) last = null;
    full = last;
    if (nb !== tb.nBins) { t = Math.min(tb.nBins - 1, Math.floor(t) * tb.nBins / nb); nb = tb.nBins; }
    job = { gen: ++gen, scene: scene, dead: false, key: key(), table: tb, nb: tb.nBins, W: W, H: H, B: st.b, N: st.n, seed: st.seed, rel: map,
            S: SM.signalMap(scene.g, st.s), tau: delays(map),
            cube: buffer(n * tb.nBins, last && last.cube), counts: new Int32Array(n), peak: new Float32Array(n), rows: new Uint8Array(H),
            left: H, done: false, k: last ? last.k : 1, clamped: 0, cold: !workers, t0: performance.now(), prepared: null };
    queue = [];
    for (var r = 0; r < H; r += ROWS) queue.push([r, Math.min(H, r + ROWS)]);
    if (!workers) startWorkers();
    rest();
    clearTimeout(dimTimer); dimTimer = setTimeout(function () { if (busy()) schedule(ALL); }, DIM + 5);
    pump();
  }
  function changed() {               /* a slider moved */
    schedule(TEXT); clearTimeout(later);
    if (lastMs > FOLLOW || (busy() && performance.now() - job.t0 > FOLLOW)) later = setTimeout(restart, REST);
    else if (busy()) again = true;     /* let it finish, then sample the newest setting */
    else restart();
  }

  function startWorkers() {
    workers = [];
    try {
      var n = Math.max(1, Math.min((navigator.hardwareConcurrency || 2) - 1, 8));
      for (var i = 0; i < n; i++) workers.push(startWorker());
    } catch (e) { noWorkers(e); }
  }
  function startWorker() {
    var o = { w: new Worker(WORKER), busy: false, key: null, gen: 0 };
    o.w.onmessage = function (ev) {
      var m = ev.data;
      o.busy = false;
      if (busy() && m.gen === job.gen) take(m.r0, m.r1, new Uint16Array(m.cube), new Int32Array(m.counts), m.clamped);
      pump();
    };
    o.w.onerror = function (ev) { if (workers.length) { noWorkers(ev.message || "a Worker failed"); if (busy()) restart(); } };
    return o;
  }
  function noWorkers(e) { warn(e); each(workers, function (o) { o.w.terminate(); }); workers = []; }

  function pump() {                  /* hand rows to whoever is idle */
    if (!busy()) return;
    if (!workers.length) { setTimeout(sampleHere, 0, job); return; }
    each(workers, function (o) {
      if (o.busy || !queue.length) return;
      if (o.gen !== job.gen) {
        o.w.postMessage({ type: "job", gen: job.gen, table: o.key === job.key ? null : job.table, B: job.B, N: job.N, seed: job.seed,
                          W: job.W, H: job.H, S: job.S, tau: job.tau });
        o.key = job.key; o.gen = job.gen;
      }
      var q = queue.shift();
      o.busy = true; o.w.postMessage({ type: "rows", gen: job.gen, r0: q[0], r1: q[1] });
    });
  }
  function sampleHere(j) {           /* without Workers: row by row, for about 12 ms per timer tick */
    if (j !== job || !busy()) return;
    if (!j.prepared) j.prepared = SM.prepare(j.table, j.B);
    var end = performance.now() + 12;
    do {
      var q = queue[0], r = q[0], c = new Uint16Array(j.W * j.nb), k = new Int32Array(j.W);
      if (++q[0] === q[1]) queue.shift();
      var o = SM.sampleRows(j.prepared, { W: j.W, H: j.H, N: j.N, seed: j.seed, S: j.S, tau: j.tau, r0: r, r1: r + 1, firstRow: r, cube: c, counts: k });
      take(r, r + 1, c, k, o.clampedS + o.clampedTau + (o.clampedB ? 1 : 0));
    } while (j === job && queue.length && performance.now() < end);
    if (j === job) pump();
  }
  function take(r0, r1, cube, counts, clamped) {
    var j = job, r, x, k, w = win();
    j.cube.set(cube, r0 * j.W * j.nb); j.counts.set(counts, r0 * j.W); j.clamped += clamped;
    for (r = r0; r < r1; r++) j.rows[r] = 1;
    j.left -= r1 - r0;
    for (x = 0; x < counts.length; x++) {          /* each pixel's largest sum over a window of the slice's width */
      var b = x * j.nb, s = 0, best;
      for (k = 0; k < w; k++) s += cube[b + k];
      for (best = s, k = 0; k < j.nb; k++) { s += cube[b + (k + w) % j.nb] - cube[b + k]; if (s > best) best = s; }
      j.peak[r0 * j.W + x] = best;
    }
    if (!full || !j.left) j.k = brightness(j);
    if (!j.left) finish(j);
    schedule(ALL);
  }
  function finish(j) {
    j.done = true; full = j;
    if (!j.cold) lastMs = performance.now() - j.t0;        /* the first cube also waits for the Workers to start */
    if (again && !(docked && j.nb > 250)) { restart(); return; }             /* else onFrame draws it, then starts the next */
    if (!started) { started = true; wanted = !reduced.matches; }
  }
  /* one brightness scale for the whole cube: 0.42 of the 99.5th percentile of the pixels' largest sums */
  function brightness(j) {
    var a = [], r;
    for (r = 0; r < j.H; r++) if (j.rows[r]) a.push(j.peak.subarray(r * j.W, (r + 1) * j.W));
    var v = new Float32Array(a.length * j.W);
    a.forEach(function (p, i) { v.set(p, i * j.W); });
    v.sort();
    return 0.42 * Math.max(1, v[Math.min(v.length - 1, Math.floor(0.995 * v.length))]);
  }
  /* A phone does not keep the last 1000-bin cube, but its picture stays on the canvases, as it
     is, for the first 0.15 s of the next sampling. Only from the same scene and the same table. */
  function held() { return own() && busy() && !full && !slow() && !!shownCube && shownCube.scene === scene && shownCube.key === job.key; }
  function slow() { return busy() && performance.now() - job.t0 > DIM; }
  /* the cube that holds row y now: the one being sampled, else the last complete one, else none */
  function holder(y) { return job.rows[y] ? job : full; }

  /* ---------------------------------------------------------- the time of the slice */
  var t = 0, nb = 250, lastTs = 0;   /* t in time bins */
  var wanted = false;                /* the sweep: the visitor has not stopped it */
  var started = false, moved = false, onScreen = false;     /* moved: the visitor set the time himself */
  function bin() { return Math.min(nb - 1, Math.floor(t)); }
  function win() { return Math.max(1, Math.round(nb / 62.5)); }              /* 1.6 ns */
  function sliceNs() { return (bin() + 0.5) * M.T_R_NS / nb; }               /* the middle of the window's central bin */
  function metres(ns) { return F.delay(ns * SM.C_M_PER_NS / 2); }
  function own() { return !!scene && !!job && job.scene === scene; }          /* there is a cube of this scene, or one on its way */
  function drawable() { return own() && !job.dead && job.key === key() && state() === "ready"; }
  function sweeping() { return wanted && onScreen && !document.hidden && !panel.hidden && !reduced.matches && drawable(); }
  function rest() {                  /* reduced motion: the slice rests on the chosen pixel's delay */
    if (reduced.matches && !moved && own()) t = Math.min(nb - 1, Math.floor(job.tau[sel.y * job.W + sel.x] / M.T_R_NS * nb));
  }
  function setTime(bins) { wanted = false; moved = true; t = SM.clamp(bins, 0, nb - 1); schedule(SLICE | HIST | TEXT); }

  /* ---------------------------------------------------------- drawing */
  var boxes = {}, histBox = null;
  function setup(cv) {
    var r = cv.getBoundingClientRect(), d = window.devicePixelRatio || 1;
    var w = Math.round(r.width * d), h = Math.round(r.height * d);
    if (!w || !h) return null;                     /* not shown at this width */
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
    var ctx = cv.getContext("2d"); ctx.setTransform(d, 0, 0, d, 0, 0); ctx.clearRect(0, 0, r.width, r.height);
    return { ctx: ctx, w: r.width, h: r.height };
  }
  function fit(g) { var s = Math.min(g.w / scene.W, g.h / scene.H); return { x: (g.w - scene.W * s) / 2, y: (g.h - scene.H * s) / 2, w: scene.W * s, h: scene.H * s, s: s }; }
  function marker(ctx, b) {          /* gold on a dark outline */
    var r = Math.max(5, b.s * 1.3), x = b.x + (sel.x + 0.5) * b.s - r, y = b.y + (sel.y + 0.5) * b.s - r;
    ctx.lineWidth = 3.5; ctx.strokeStyle = "rgba(20,24,26,.78)"; ctx.strokeRect(x, y, 2 * r, 2 * r);
    ctx.lineWidth = 1.5; ctx.strokeStyle = C.gold; ctx.strokeRect(x, y, 2 * r, 2 * r);
  }
  function sheet(W, H) { var c = document.createElement("canvas"); c.width = W; c.height = H; var x = c.getContext("2d"); return { c: c, x: x, id: x.createImageData(W, H) }; }
  var depthSheet = null, sliceSheet = null;
  function paintImage(ctx, b) { ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = "high"; ctx.drawImage(scene.view, b.x, b.y, b.w, b.h); }
  function paintDepth(ctx, b) {      /* empty without a depth map */
    if (!scene.depth && !scene.rho) { ctx.fillStyle = C.grid; ctx.fillRect(b.x, b.y, b.w, b.h); return; }
    var map = relOf(), i, k;
    if (!depthSheet || depthSheet.of !== map) {
      depthSheet = sheet(scene.W, scene.H); depthSheet.of = map;
      for (i = 0; i < map.length; i++) {
        var v = Math.min(3.9999, map[i] * 4), a = DEPTH[Math.floor(v)], z = DEPTH[Math.floor(v) + 1], u = v - Math.floor(v);
        for (k = 0; k < 3; k++) depthSheet.id.data[4 * i + k] = a[k] + u * (z[k] - a[k]);
        depthSheet.id.data[4 * i + 3] = 255;
      }
      depthSheet.x.putImageData(depthSheet.id, 0, 0);
    }
    ctx.imageSmoothingEnabled = false; ctx.drawImage(depthSheet.c, b.x, b.y, b.w, b.h);
  }
  function drawInputs() {
    [["ss-cv-image", paintImage, true], ["ss-cv-depth", paintDepth, true], ["ss-cv-image-s", paintImage], ["ss-cv-depth-s", paintDepth]].forEach(function (p) {
      var g = setup($(p[0]));
      if (!g || !scene) return;                    /* no scene yet: the picture stays empty */
      var b = boxes[p[0]] = fit(g);
      p[1](g.ctx, b);
      if (p[2]) marker(g.ctx, b);
    });
  }
  function drawSlice() {
    if (view === "slice" && own() && !drawable()) return;             /* another table's cube: the last picture stays, dimmed */
    var g = setup($("ss-cv-slice"));
    if (!g) return;
    var ctx = g.ctx;
    ctx.fillStyle = C.ink; ctx.fillRect(0, 0, g.w, g.h);
    if (!scene) return;
    var b = boxes["ss-cv-slice"] = fit(g);
    if (view !== "slice") { (view === "image" ? paintImage : paintDepth)(ctx, b); marker(ctx, b); return; }
    if (!own()) return;
    var W = job.W, H = job.H, w = win(), first = bin() - (w >> 1), at = [], dim = slow() ? 0.4 : 1, x, y, i, q;
    for (i = 0; i < w; i++) at.push((first + i + nb) % nb);
    if (!sliceSheet || sliceSheet.c.width !== W || sliceSheet.c.height !== H) sliceSheet = sheet(W, H);
    var px = sliceSheet.id.data;
    for (y = 0, q = 0; y < H; y++) {
      var from = holder(y), a = job.rows[y] ? 1 : dim, k = job.k;
      for (x = 0; x < W; x++, q += 4) {
        var s = 0, p = (y * W + x) * nb;
        if (from) for (i = 0; i < w; i++) s += from.cube[p + at[i]];
        var L = (1 - Math.exp(-s / k)) * a;
        px[q] = 20 + 235 * L; px[q + 1] = 24 + 231 * L; px[q + 2] = 26 + 229 * L; px[q + 3] = 255;
      }
    }
    sliceSheet.x.putImageData(sliceSheet.id, 0, 0);
    ctx.imageSmoothingEnabled = false; ctx.drawImage(sliceSheet.c, b.x, b.y, b.w, b.h);
    marker(ctx, b);
    var ns = sliceNs(), txt = F.delay(ns) + " ns \u00b7 " + metres(ns) + " m";
    ctx.font = "500 12px " + FONT; ctx.textAlign = "left"; ctx.textBaseline = "middle";
    var tw = ctx.measureText(txt).width, lx = Math.min(b.x + 6, g.w - tw - 20), ly = Math.min(b.y + 6, g.h - 28);
    ctx.fillStyle = "rgba(20,24,26,.78)"; ctx.fillRect(lx, ly, tw + 14, 22);
    ctx.fillStyle = "#fff"; ctx.fillText(txt, lx + 7, ly + 11.5);
  }

  /* the histogram, drawn as the explorer draws its plots: a frame, inward ticks, a faint grid */
  function wholeTicks(hi) {          /* 0 and about three whole numbers above it */
    var step = Math.pow(10, Math.floor(Math.log10(hi / 3))), e = hi / 3 / step, out = [];
    step = Math.max(1, step * (e >= 5 ? 5 : e >= 2 ? 2 : 1));
    for (var v = 0; v <= hi; v += step) out.push(v);
    return out;
  }
  function expectation() {           /* the table's expectation for the chosen pixel, kept until something changes */
    var p = sel.y * job.W + sel.x;
    if (!job.expected || job.expected.p !== p) {
      var e = SM.expectedHistogram(job.table, job.S[p], job.B, job.N, job.tau[p]), g = grouped(e, 0), sum = 0;
      for (var i = 0; i < e.length; i++) sum += e[i];
      job.expected = { p: p, v: g, mean: sum };
    }
    return job.expected;
  }
  function grouped(a, from) {        /* 250 steps of 0.4 ns for every pulse width */
    var o = new Float64Array(250), n = nb / 250;
    for (var i = 0; i < nb; i++) o[Math.floor(i / n)] += a[from + i];
    return o;
  }
  function drawHist() {
    if (own() && !drawable()) return;       /* as in drawSlice */
    var g = setup($("ss-cv-hist"));
    if (!g) return;
    var ctx = g.ctx, L = 40, R = 12, Tp = 8, W = g.w - L - R, H = g.h - Tp - 36, X = function (ns) { return L + ns / 100 * W; }, live = own(), i;
    ctx.font = "12px " + FONT; ctx.lineWidth = 1;
    if (live) {
      var from = holder(sel.y), v = from ? grouped(from.cube, (sel.y * job.W + sel.x) * nb) : new Float64Array(250), top = 0;
      var ex = st.expected ? expectation() : null;
      for (i = 0; i < 250; i++) top = Math.max(top, v[i], ex ? ex.v[i] : 0);
      top = Math.max(4, top * 1.12);
      var yt = wholeTicks(top), Y = function (c) { return Tp + H - c / top * H; }, bw = W / 250;
      ctx.strokeStyle = C.grid;
      yt.forEach(function (c) { if (c && Y(c) > Tp + 1) line(L, Math.round(Y(c)) + 0.5, L + W, Math.round(Y(c)) + 0.5); });
      var a0 = (bin() - (win() >> 1)) * 100 / nb;                            /* the slice's window; it wraps with the period */
      ctx.fillStyle = "rgba(207,185,145,.6)";
      [a0 - 100, a0, a0 + 100].forEach(function (a) {
        var x0 = Math.max(0, a), x1 = Math.min(100, a + win() * 100 / nb);
        if (x1 > x0) ctx.fillRect(X(x0), Tp, X(x1) - X(x0), H);
      });
      ctx.globalAlpha = job.rows[sel.y] || !slow() ? 1 : 0.4; ctx.fillStyle = C.green;
      for (i = 0; i < 250; i++) if (v[i]) ctx.fillRect(L + i * bw, Y(v[i]), Math.max(bw - 0.4, 0.8), Tp + H - Y(v[i]));
      ctx.globalAlpha = 1;
      if (ex) {
        ctx.beginPath(); ctx.moveTo(L, Y(ex.v[0]));
        for (i = 0; i < 250; i++) { ctx.lineTo(L + i * bw, Y(ex.v[i])); ctx.lineTo(L + (i + 1) * bw, Y(ex.v[i])); }
        ctx.strokeStyle = C.dark; ctx.lineWidth = 1.4; ctx.lineJoin = "round"; ctx.stroke(); ctx.lineWidth = 1;
      }
    }
    ctx.strokeStyle = C.frame; ctx.strokeRect(L + 0.5, Tp + 0.5, W, H);
    ctx.fillStyle = C.grey;
    if (live) {
      ctx.textAlign = "right"; ctx.textBaseline = "middle";
      yt.forEach(function (c) { var y = Math.round(Y(c)) + 0.5; line(L, y, L + 4, y); ctx.fillText(F.cycles(c), L - 6, y); });
    }
    ctx.textAlign = "center"; ctx.textBaseline = "top";
    [0, 20, 40, 60, 80, 100].forEach(function (ns) { var x = Math.round(X(ns)) + 0.5; line(x, Tp + H, x, Tp + H - 4); ctx.fillText(String(ns), x, Tp + H + 5); });
    ctx.fillStyle = C.dark; ctx.fillText("Time in the laser period (ns)", L + W / 2, Tp + H + 19);
    histBox = live ? { x: L, w: W } : null;
    function line(x0, y0, x1, y1) { ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke(); }
  }

  /* ---------------------------------------------------------- read-outs and controls */
  function readout() {               /* of the setting that is being sampled, or was sampled last */
    if (state() !== "ready") speak("ss-live-read", "", 0);       /* the last count belongs to another table */
    if (!own()) { setText("ss-pix", "Pixel"); setHTML("ss-read", "&nbsp;"); return; }
    var p = sel.y * job.W + sel.x, from = holder(sel.y), n = drawable() && from && (from === job || !slow()) ? F.cycles(from.counts[p]) : "\u2026";
    setText("ss-pix", "Pixel (" + sel.x + ", " + sel.y + ")");
    setHTML("ss-read", "signal <b>" + F.sb(job.S[p]) + "</b> \u00b7 depth <b>" + metres(job.tau[p]) + " m</b> \u00b7 delay <b>" + F.delay(job.tau[p]) +
      " ns</b> \u00b7 <b>" + n + "</b> photons in this draw");
    if (st.expected && drawable()) setText("ss-lg-exp-t", "Expected, from the table (mean " + F.mean(expectation().mean) + " photons)");
    if (job.done && drawable())
      speak("ss-live-read", $("ss-pix").textContent + ": " + $("ss-read").textContent + (st.expected ? ". " + $("ss-lg-exp-t").textContent : ""), 700);
  }
  function syncTime() {
    var el = $("ss-in-t"), ns = sliceNs();
    if (+el.max !== nb - 1) el.max = nb - 1;
    if (+el.value !== bin()) el.value = bin();
    if (!sweeping() || document.activeElement !== el)      /* a screen reader on the slider is not read every frame of the sweep */
      el.setAttribute("aria-valuetext", F.delay(ns) + " nanoseconds, " + metres(ns) + " metres");
  }
  function slider(id, value, text) { var el = $("ss-in-" + id); if (+el.value !== value) el.value = value; el.setAttribute("aria-valuetext", text); }
  function pressed(nodes, test) { each(nodes, function (b, i) { b.setAttribute("aria-pressed", test(b, i) ? "true" : "false"); }); }
  function controls() {
    var L = limits(), N = F.cycles(st.n), S = F.sb(st.s), B = F.sb(st.b), near = F.delay(st.near), far = F.delay(st.far), s = state();
    setText("ss-val-s", S); setText("ss-tv-s", S); slider("s", st.s, S + " photons per laser cycle at the brightest pixel");
    setText("ss-val-b", B); setText("ss-tv-b", B); slider("b", st.b, B + " photons per laser cycle");
    setText("ss-val-n", N + " cycles"); setText("ss-tv-n", N); slider("n", st.n, N + " laser cycles");
    setText("ss-val-td", TD[st.td] + " ns"); setText("ss-tv-td", TD[st.td] + " ns");
    setText("ss-val-sig", SIGS[st.sig] + " ns"); setText("ss-tv-sig", SIGS[st.sig] + " ns");
    pressed($("ss-seg-td").children, function (b, i) { return i === st.td; });
    pressed($("ss-seg-sig").children, function (b, i) { return i === st.sig; });
    each([$("ss-in-near"), $("ss-in-far")], function (el) { el.min = L.near; el.max = L.far; });
    setText("ss-val-near", near + " m"); slider("near", st.near, near + " metres");
    setText("ss-val-far", far + " m"); slider("far", st.far, far + " metres");
    setHTML("ss-tv-depth", near + "\u2013" + far + '<span class="ss-unit"> m</span>');
    pressed($("ss-viewsw").children, function (b) { return b.getAttribute("data-view") === view; });
    $("ss-cv-slice").setAttribute("aria-label", view === "image" ? $("ss-cv-image").getAttribute("aria-label") : view === "depth" ? $("ss-cv-depth").getAttribute("aria-label") : SLICE_LABEL);
    $("ss-lg-exp").hidden = !st.expected || !scene;
    setText("ss-sub-slice", "Photons registered in a 1.6 ns window. " + (coarse.matches ? "Tap" : "Click") + " to choose a pixel." +
      (scene ? " " + scene.W + " \u00d7 " + scene.H + " pixels, " + F.cycles(nb) + " time bins." : ""));
    each([$("ss-btn-play"), $("ss-btn-draw"), $("ss-in-t")], function (el) { el.disabled = !scene || s === "error"; });
    $("ss-btn-play").hidden = reduced.matches; $("ss-time").classList.toggle("is-still", reduced.matches);
    $("ss-btn-play").setAttribute("aria-pressed", wanted ? "true" : "false");
    setText("ss-lab-play", wanted ? "Pause" : "Play");
    $("ss-ico-play").setAttribute("d", wanted ? "M6 5h4v14h-4zM14 5h4v14h-4z" : "M7 4v16l13 -8z");
    root.setAttribute("data-state", s);
    var status = !scene ? "" : s === "loading" ? "Loading table\u2026" : s === "ready" && slow() ? "Sampling\u2026" : "";
    setText("ss-status", status); speak("ss-live-state", status, 400);
    $("ss-error").hidden = s !== "error";
  }
  var SLICE_LABEL = $("ss-cv-slice").getAttribute("aria-label");

  /* polite live regions: each gets its text once it has settled, never on every
     frame of a drag; the sweep changes none of them */
  var timers = {}, told = {};
  function speak(id, text, ms) {
    if (told[id] === text) return;
    told[id] = text; clearTimeout(timers[id]);
    timers[id] = setTimeout(function () { setText(id, text); }, ms);
  }

  /* ---------------------------------------------------------- pointer and keys */
  function choose(x, y) {
    x = SM.clamp(x, 0, scene.W - 1); y = SM.clamp(y, 0, scene.H - 1);
    if (x === sel.x && y === sel.y) return;
    sel = { x: x, y: y }; rest(); schedule(SLICE | HIST | INPUTS);
  }
  function pick(cv, ev) {
    var b = boxes[cv.id], r = cv.getBoundingClientRect();
    if (scene && b) choose(Math.floor((ev.clientX - r.left - b.x) / b.s), Math.floor((ev.clientY - r.top - b.y) / b.s));
  }
  function scrub(cv, ev) {
    if (scene && histBox) setTime(Math.floor((ev.clientX - cv.getBoundingClientRect().left - histBox.x) / histBox.w * nb));
  }
  /* A mouse acts when it is pressed. A finger acts when it is lifted, or once it moves
     sideways: a vertical move scrolls the page (touch-action: pan-y) and changes nothing. */
  function drag(id, act) {
    var cv = $(id), down = null, on = false;
    function capture(ev) { on = true; try { cv.setPointerCapture(ev.pointerId); } catch (e) { /* the pointer is gone */ } act(cv, ev); }
    cv.addEventListener("pointerdown", function (ev) {
      if (!ev.isPrimary || ev.button !== 0) return;
      down = { x: ev.clientX, y: ev.clientY }; on = false;
      if (ev.pointerType !== "touch") capture(ev);
    });
    cv.addEventListener("pointermove", function (ev) {
      if (!down || !ev.isPrimary) return;
      var dx = Math.abs(ev.clientX - down.x), dy = Math.abs(ev.clientY - down.y);
      if (on) act(cv, ev); else if (dx > 6 && dx > dy) capture(ev);
    });
    cv.addEventListener("pointerup", function (ev) {
      if (down && !on && ev.isPrimary && Math.abs(ev.clientY - down.y) <= 10) act(cv, ev);
      down = null; on = false;
    });
    cv.addEventListener("pointercancel", function () { down = null; on = false; });
  }
  ["ss-cv-slice", "ss-cv-image", "ss-cv-depth"].forEach(function (id) {
    drag(id, pick);
    $(id).addEventListener("keydown", function (ev) {
      var d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[ev.key], m = ev.shiftKey ? 8 : 1;
      if (!d || !scene || ev.altKey || ev.ctrlKey || ev.metaKey) return;
      ev.preventDefault(); choose(sel.x + m * d[0], sel.y + m * d[1]);
    });
  });
  drag("ss-cv-hist", scrub);

  /* ---------------------------------------------------------- controls */
  function on(id, type, fn) { $(id).addEventListener(type, fn); }
  function segment(id, values, onpick) {
    values.forEach(function (v, i) {
      var b = document.createElement("button");
      b.type = "button"; b.textContent = String(v); b.setAttribute("aria-label", v + " nanoseconds"); b.setAttribute("aria-pressed", "false");
      b.addEventListener("click", function () { onpick(i); want(true); restart(); });
      $(id).appendChild(b);
    });
  }
  segment("ss-seg-td", TD, function (i) { st.td = i; });
  segment("ss-seg-sig", SIGS, function (i) { st.sig = i; clampDepths(); });
  function twentieth(v) { return Math.round(v * 20) / 20; }
  on("ss-in-s", "input", function () { st.s = SM.clamp(twentieth(+this.value), 0, 10.2); changed(); });
  on("ss-in-b", "input", function () { st.b = SM.clamp(twentieth(+this.value), 0.05, 10.2); changed(); });
  on("ss-in-n", "input", function () { st.n = Math.round(+this.value / 50) * 50; changed(); });
  on("ss-in-near", "input", function () { st.near = Math.min(+this.value, st.far - 0.5); clampDepths(); changed(); });
  on("ss-in-far", "input", function () { st.far = Math.max(+this.value, st.near + 0.5); clampDepths(); changed(); });
  on("ss-in-flip", "change", function () { st.flip = this.checked; restart(); });
  on("ss-in-exp", "change", function () { st.expected = this.checked; schedule(ALL); });
  on("ss-btn-draw", "click", function () { st.seed = (Math.imul(st.seed, 1664525) + 1013904223) >>> 0; restart(); });
  on("ss-btn-play", "click", function () { wanted = !wanted; schedule(ALL); });
  on("ss-in-t", "input", function () { setTime(+this.value); });
  each($("ss-viewsw").children, function (b) { b.addEventListener("click", function () { view = b.getAttribute("data-view"); shownCube = null; schedule(ALL); }); });

  var examples = $("ss-ex-row").children;
  each(examples, function (b, i) { b.addEventListener("click", function () { useExample(i); }); });
  function given(input, use) { on(input, "change", function () { var f = this.files[0]; this.value = ""; if (f) use(f); }); }
  given("ss-file-image", function (f) { useImage(f, null); });
  given("ss-file-depth", useDepth);
  on("ss-btn-est", "click", function (ev) { if (!est) estimate(ev.detail === 0); });
  ["dragenter", "dragover"].forEach(function (n) { on("ss-drop", n, function (ev) { ev.preventDefault(); this.classList.add("is-over"); }); });
  ["dragleave", "drop"].forEach(function (n) { on("ss-drop", n, function () { this.classList.remove("is-over"); }); });
  ["dragover", "drop"].forEach(function (n) {      /* a file let go beside the area does not replace the page */
    panel.addEventListener(n, function (ev) { if (!$("ss-drop").contains(ev.target)) { ev.preventDefault(); ev.dataTransfer.dropEffect = "none"; } });
  });
  on("ss-drop", "drop", function (ev) {            /* the depth map is the file whose name says so, else the second of two */
    ev.preventDefault();
    var fs = Array.prototype.slice.call(ev.dataTransfer.files || [], 0, 2);
    var d = fs.filter(function (f) { return /depth|disp|dpt|range/i.test(f.name); })[0] || fs[1] || null;
    var im = fs.filter(function (f) { return f !== d; })[0] || null;
    if (im) useImage(im, d); else if (d) useDepth(d);
  });

  /* ---------------------------------------------------------- step 1, folded to one row on a phone (css/scene.css) */
  function fold(shut) {
    var body = $("ss-scene-body"), b = $("ss-btn-fold"), had = body.contains(document.activeElement);
    shut = shut && !!scene;
    $("ss-scene").classList.toggle("is-folded", shut);
    b.setAttribute("aria-expanded", shut ? "false" : "true"); setText("ss-btn-fold", shut ? "Change scene" : "Done");
    if (shut && docked && had) b.focus({ preventScroll: true });             /* what had the focus is hidden now */
    schedule(INPUTS);
  }
  on("ss-btn-fold", "click", function () { fold(!$("ss-scene").classList.contains("is-folded")); });

  /* ---------------------------------------------------------- the dock (phones: <= 640 px wide, >= 560 px high)
     As the explorer's: the controls are moved into it and back, none is
     copied, so one control per parameter exists in the DOM at every width. */
  var dock = $("ss-dock"), dockTabs = $("ss-dock-tabs"), docked = false, tabSel = 0;
  var tabs = Array.prototype.slice.call(dockTabs.querySelectorAll(".ex-dock__tab"));
  var items = tabs.map(function (b) { return $("ss-c-" + b.getAttribute("data-param")); });
  function selectTab(i, focus) {
    tabSel = i;
    tabs.forEach(function (b, j) { b.setAttribute("aria-selected", j === i ? "true" : "false"); b.tabIndex = j === i ? 0 : -1; items[j].hidden = j !== i; });
    if (focus) tabs[i].focus();
  }
  function dockSpace() {             /* the page clears the dock only while this demo is shown */
    var show = docked && !panel.hidden, de = document.documentElement;
    de.classList.toggle("has-ss-dock", show);
    if (show) de.style.setProperty("--ss-dock-h", dock.offsetHeight + "px");
  }
  function setDock(yes) {
    if (yes === docked) return;
    docked = yes; dock.hidden = !yes;
    if (yes) {
      items.forEach(function (el, j) { $("ss-dock-ctl").appendChild(el); el.setAttribute("role", "tabpanel"); el.setAttribute("aria-labelledby", tabs[j].id); });
      dockTabs.setAttribute("role", "tablist");
      tabs.forEach(function (b, j) { b.setAttribute("role", "tab"); b.setAttribute("aria-controls", items[j].id); });
      $("ss-hist-foot").appendChild($("ss-btn-draw"));
      selectTab(tabSel, false);
    } else {
      items.forEach(function (el) {
        if (el.id === "ss-c-depth") $("ss-place").insertBefore(el, $("ss-place").firstChild);
        else $("ss-ctl").appendChild(el);          /* the tabs are in the controls' own order */
        el.removeAttribute("role"); el.removeAttribute("aria-labelledby"); el.hidden = false;
      });
      dockTabs.removeAttribute("role");
      tabs.forEach(function (b) { ["role", "aria-controls", "aria-selected", "tabindex"].forEach(function (a) { b.removeAttribute(a); }); });
      $("ss-head-cube").appendChild($("ss-btn-draw"));
      view = "slice";                              /* the switch is shown with the dock only */
    }
    dockSpace(); schedule(ALL);
  }
  tabs.forEach(function (b, j) {
    b.addEventListener("click", function () { selectTab(j, false); });
    b.addEventListener("keydown", function (ev) {
      var n = tabs.length, k = ev.key === "ArrowRight" ? (j + 1) % n : ev.key === "ArrowLeft" ? (j - 1 + n) % n : ev.key === "Home" ? 0 : ev.key === "End" ? n - 1 : -1;
      if (k < 0 || !docked) return;
      ev.preventDefault(); selectTab(k, true);
    });
  });
  var dockMq = media("(max-width: 640px) and (min-height: 560px)", function () { setDock(dockMq.matches); });
  /* a control that takes the focus under the dock is scrolled above it */
  document.addEventListener("focusin", function (ev) {
    if (!docked || panel.hidden || dock.contains(ev.target) || !ev.target.getBoundingClientRect) return;
    var r = ev.target.getBoundingClientRect(), top = dock.getBoundingClientRect().top - 12;
    if (r.bottom > top) window.scrollTo({ top: window.pageYOffset + r.bottom - top, behavior: "instant" });
  });

  /* ---------------------------------------------------------- start */
  function open() {                  /* the first time the panel is shown */
    opened = true;
    each(examples, function (b) { var im = b.querySelector("img"); im.src = im.getAttribute("data-src"); });
    schedule(ALL);
    fetch(TABLES + "manifest.json").then(function (r) {
      if (!r.ok) throw new Error("manifest.json: HTTP " + r.status);
      return r.json();
    }).then(function (m) {
      if (m.version !== M.FORMAT_VERSION) throw new Error("manifest.json: format version " + m.version);
      manifest = m;
      setText("ss-foot", "One table per sensor configuration, reused for every pixel and depth. Tables computed with " + m.model.model_bins + " model states.");
      restart();
    }).catch(function (err) { manifestFailed = true; warn(err); schedule(ALL); });
    if (document.fonts && document.fonts.load)     /* the canvases' fonts, then redraw once */
      Promise.all(["12px " + FONT, "500 12px " + FONT].map(function (f) { return document.fonts.load(f, "0"); })).then(function () { schedule(ALL); }, function () {});
  }
  function shown() { dockSpace(); if (!panel.hidden) { if (!opened) open(); else schedule(ALL); } }
  setDock(dockMq.matches);
  document.addEventListener("mars:demo", shown);
  document.addEventListener("visibilitychange", function () { schedule(0); });
  window.addEventListener("resize", function () { dockSpace(); schedule(ALL); });
  if (window.IntersectionObserver) new IntersectionObserver(function (es) { onScreen = es[es.length - 1].isIntersecting; schedule(0); }).observe($("ss-cv-slice"));
  else onScreen = true;
  shown();
})();
