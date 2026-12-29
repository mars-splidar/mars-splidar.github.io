/* The Scene simulator's sampling Worker (stage SS-B). It loads the site's two
 * model files and fills row ranges of the histogram cube. A pixel's draws
 * depend only on (table, B, N, seed, pixel, its signal, its delay), so the
 * cube does not depend on how the rows are split over Workers (status 3.9).
 *
 *   in    { type: "job", gen, table, B, N, seed, W, H, S, tau }
 *                      one per sampling; table is null if it is the last one sent
 *         { type: "rows", gen, r0, r1 }     after the job of the same gen
 *   out   { gen, r0, r1, cube, counts, clamped }     the buffers are transferred
 */
"use strict";
importScripts("explorer-model.js", "scene-model.js");
var table = null, prepared = null, job = null;
self.onmessage = function (ev) {
  var m = ev.data;
  if (m.type === "job") {
    if (m.table) table = m.table;
    job = m; job.table = null;
    prepared = self.MarsSceneModel.prepare(table, job.B);
    return;
  }
  var n = (m.r1 - m.r0) * job.W, cube = new Uint16Array(n * table.nBins), counts = new Int32Array(n);
  var o = self.MarsSceneModel.sampleRows(prepared, { W: job.W, H: job.H, N: job.N, seed: job.seed, S: job.S, tau: job.tau,
    r0: m.r0, r1: m.r1, firstRow: m.r0, cube: cube, counts: counts });
  self.postMessage({ gen: m.gen, r0: m.r0, r1: m.r1, cube: cube.buffer, counts: counts.buffer,
    clamped: o.clampedS + o.clampedTau + (o.clampedB ? 1 : 0) }, [cube.buffer, counts.buffer]);
};
