/* Depth from one image, the site's part of the rule (WEBSITE_BUILD_STATUS.md
 * 3.10) in JavaScript. Stage SS-D2.
 *
 * It mirrors tools/depth_model.py, the one definition; the fifteenth gate
 * (tools/check_depth.js) makes it reproduce that file's fixtures bit for bit.
 * So the order of the floating-point operations is part of the rule: do not
 * reorder a sum or a product here.
 *
 *   image (8-bit RGB or RGBA) -> the model's input tensor
 *   the model's output        -> rho, depth and delay on the scene's W x H
 *
 * The model itself, Depth Anything V2 Small, is not part of MaRS. depth.js
 * fetches it and runs it.
 *
 * ONE FILE, THREE USERS, no DOM access. A page and a Worker load it after
 * explorer-model.js and scene-model.js and get MarsDepthModel; Node gets it
 * from require(). The box filter, the nearest-neighbour step and the
 * percentile range are MarsSceneModel's.
 *
 *     var size = MarsDepthModel.inputSize(w0, h0);        // null: offer no estimate
 *     var x = MarsDepthModel.inputTensor(pixels, w0, h0); // { x, w, h }
 *     ... the model gives q, w x h float32 values, larger is nearer ...
 *     var near01 = MarsDepthModel.relativeNearness(q, w, h, W, H);   // .rho, 1 is the nearest
 *     var at = MarsDepthModel.place(near01.rho, near, far);          // .depth in m, .tau in ns
 *
 * A change of the nearest or the farthest point needs the last line only.
 */
(function (root, factory) {
  "use strict";
  if (typeof module === "object" && module.exports) module.exports = factory(require("./scene-model.js"), require("./explorer-model.js"));
  else root.MarsDepthModel = factory(root.MarsSceneModel, root.MarsExplorerModel);
})(typeof self !== "undefined" ? self : this, function (S, M) {
  "use strict";

  var LONG_INPUT = 322;                   /* the input's long side, pixels */
  var PATCH = 14;                         /* both sides are multiples of the model's patch */
  var MIN_LONG = 210, MIN_SHORT = 98;     /* no estimate if the input would be smaller */
  var MEAN = [0.485, 0.456, 0.406];       /* red, green, blue */
  var STD = [0.229, 0.224, 0.225];

  /* { w, h } of the model's input for an image of w0 x h0, or null: no estimate.
     Nothing is enlarged: a side that rounds to more than the image has goes down
     to the multiple of 14 below it. An input below MIN_LONG or MIN_SHORT gets no
     estimate: there the model often orders near and far wrongly. So a small image
     gets none, and neither does a very long and narrow one. */
  function inputSize(w0, h0) {
    var long = Math.max(w0, h0), s = Math.min(LONG_INPUT, long) / long;
    function side(n) {
      var m = PATCH * Math.max(2, M.rint(n * s / PATCH));
      return m > n ? PATCH * Math.floor(n / PATCH) : m;
    }
    var w = side(w0), h = side(h0);
    return Math.max(w, h) >= MIN_LONG && Math.min(w, h) >= MIN_SHORT ? { w: w, h: h } : null;
  }

  /* 8-bit pixels in row order, three or four numbers each (a fourth is ignored)
     -> { x: Float32Array of 3 h w in the order channel, row, column; w, h } */
  function inputTensor(px, w0, h0) {
    var size = inputSize(w0, h0), n = px.length / (w0 * h0);
    if (!size) throw new RangeError("no estimate for an image of " + w0 + " x " + h0);
    if (n !== 3 && n !== 4) throw new RangeError("inputTensor: the pixels do not fit the size");
    var w = size.w, h = size.h, out = new Float32Array(3 * w * h), line = new Float64Array(w0), c;
    /* resampleArea reads its source one row at a time, through subarray(). So a
       source that makes the row when asked spares a float64 copy of the image
       (96 MB per channel for 12 megapixels). */
    var source = { subarray: function (from, to) {
      for (var x = 0, q = from * n + c; from + x < to; x++, q += n) line[x] = px[q];
      return line;
    } };
    for (c = 0; c < 3; c++) {
      var v = S.resampleArea(source, w0, h0, w, h), at = c * w * h;
      for (var k = 0; k < v.length; k++) out[at + k] = (v[k] / 255 - MEAN[c]) / STD[c];
    }
    return { x: out, w: w, h: h };
  }

  function allFinite(q) {
    for (var k = 0; k < q.length; k++) if (!isFinite(q[k])) return false;
    return true;
  }

  /* The model's output on the scene's W x H, relative: { rho, lo, hi, below,
     above }. rho runs from 0 to 1 and 1 is the nearest; 0.5 everywhere if the
     range is empty. An output with a value that is not a finite number throws an
     error whose .notFinite is true. */
  function relativeNearness(q, w, h, W, H) {
    if (q.length !== w * h) throw new RangeError("relativeNearness: the output does not fit its size");
    if (!allFinite(q)) { var e = new Error("the model's output holds a value that is not a number"); e.notFinite = true; throw e; }
    var d = S.resampleNearest(q, w, h, W, H);
    for (var k = 0; k < d.length; k++) d[k] = d[k] + 0;      /* -0 -> 0, which Python and JavaScript sort differently */
    var r = S.relativeDepth(d);
    return { rho: r.rel, lo: r.lo, hi: r.hi, below: r.below, above: r.above };
  }

  /* { depth: m, tau: ns }: linear in inverse depth, rho = 1 at `near`, rho = 0 at `far` */
  function place(rho, near, far) {
    var a = 1 / far, b = (1 / near) - (1 / far), depth = new Float64Array(rho.length), tau = new Float64Array(rho.length);
    for (var k = 0; k < rho.length; k++) {
      depth[k] = 1 / (a + rho[k] * b);
      tau[k] = (2 * depth[k]) / S.C_M_PER_NS;
    }
    return { depth: depth, tau: tau };
  }

  return {
    LONG_INPUT: LONG_INPUT, PATCH: PATCH, MIN_LONG: MIN_LONG, MIN_SHORT: MIN_SHORT, MEAN: MEAN, STD: STD,
    inputSize: inputSize, inputTensor: inputTensor, allFinite: allFinite, relativeNearness: relativeNearness, place: place
  };
});
