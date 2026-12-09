#!/usr/bin/env node
/* The twelfth gate (stage 03-B): the page's own lookup code reproduces the
 * parity fixtures of tools/explorer_model.py.
 *
 *     node tools/check_explorer_parity.js          # Node >= 18; writes nothing
 *
 * It loads demos/js/explorer-model.js, the file the page loads, and nothing
 * else of the rule: no second copy of it lives here. Through that file's own
 * inflate and decoder it reads the 21 tables of demos/data/tables/ (byte
 * counts and sha256 against the manifest), then reproduces every case of
 * tools/fixtures/explorer_parity.json:
 *
 *   - the file must hold exactly 371 cases, built from these tables
 *     (its tables_digest is the one below and the manifest's);
 *   - mu, sigma2, mean, var, poisson_mean, and each curve's max, sum_sq and
 *     first_moment within 1e-9 relative; shift_bins exactly; max_bin exactly
 *     where max_unique is true, and max_unique itself equal;
 *   - the displayed-precision cases of the stage document (T4).
 *
 * It prints the largest relative difference per field and exits 1 on any
 * failure.
 */
"use strict";

var fs = require("fs");
var path = require("path");
var crypto = require("crypto");

var REPO = path.resolve(__dirname, "..");
var M = require(path.join(REPO, "demos", "js", "explorer-model.js"));
var TABLES = path.join(REPO, "demos", "data", "tables");
var FIXTURES = path.join(REPO, "tools", "fixtures", "explorer_parity.json");

var EXPECTED_CASES = 371;
var EXPECTED_DIGEST = "12560f8f625b0bcbc9d7890149367ab2c8c17d493723c1dda8b3b5a7a11d3c4c";
var REL = 1e-9;
var NUM_FIELDS = ["mu", "sigma2", "mean", "var", "poisson_mean"];
var CURVE_FIELDS = ["max", "sum_sq", "first_moment"];

/* stage document T4: value -> text */
var FORMAT_CASES = [
  ["mean", 1163.7701, "1,160"], ["mean", 999.9108, "1,000"], ["mean", 313.159, "313"],
  ["mean", 95.548, "95.5"], ["mean", 23608.05, "23,600"], ["mean", 116377.0, "116,000"],
  ["variance", 19.3986, "19"], ["variance", 0.0911, "0.091"], ["variance", 192.083, "190"],
  ["variance", 811.06, "810"], ["variance", 2712.03, "2,700"],
  ["mu", 85.9276, "85.9"], ["mu", 100.009, "100"], ["mu", 319.327, "319"],
  ["sigma2", 123.0746, "120"], ["sigma2", 0.911, "0.91"], ["sigma2", 62545.25, "63,000"],
  ["share", 11.19, "11"], ["share", 7.13, "7.1"], ["share", 78.29, "78"]
];

var fails = [], nChecks = 0;
function ok(cond, text) { nChecks++; if (!cond) fails.push(text); return cond; }
function sha256(b) { return crypto.createHash("sha256").update(b).digest("hex"); }
function rel(a, b) { return Math.abs(a - b) / Math.max(Math.abs(a), Math.abs(b), 1e-300); }

async function main() {
  console.log("Explorer parity gate (node tools/check_explorer_parity.js), Node " + process.version);
  console.log("  model: demos/js/explorer-model.js (the file the page loads)");
  var manifest = JSON.parse(fs.readFileSync(path.join(TABLES, "manifest.json"), "utf8"));
  var fx = JSON.parse(fs.readFileSync(FIXTURES, "utf8"));

  /* the tables, through the model file's own inflate and decoder */
  var tables = {}, nTables = 0, digestSrc = "";
  for (var k = 0; k < manifest.tables.length; k++) {
    var e = manifest.tables[k], tag = e.file;
    digestSrc += e.sha256_raw;
    ok(e.file === M.tableFilename(e.td_ns, e.sigma_t_ns), tag + ": not the model's file name for its configuration");
    var gz = fs.readFileSync(path.join(TABLES, e.file));
    ok(gz.length === e.bytes_gz, tag + ": " + gz.length + " bytes on disk, the manifest says " + e.bytes_gz);
    ok(sha256(gz) === e.sha256_gz, tag + ": sha256 of the gzip bytes differs from the manifest");
    var raw;
    try { raw = await M.inflate(new Uint8Array(gz.buffer, gz.byteOffset, gz.length)); }
    catch (ex) { ok(false, tag + ": cannot inflate (" + ex.message + ")"); continue; }
    ok(raw.length === e.bytes_raw, tag + ": inflates to " + raw.length + " bytes, the manifest says " + e.bytes_raw);
    ok(sha256(raw) === e.sha256_raw, tag + ": sha256 of the inflated payload differs from the manifest");
    try { tables[e.td_ns + "/" + e.sigma_t_ns] = M.decodeTable(raw, e, manifest); nTables++; }
    catch (ex) { ok(false, tag + ": " + ex.message); }
  }
  ok(manifest.tables.length === 21 && nTables === 21, "tables: " + nTables + " of 21 decoded");
  var digest = sha256(digestSrc);
  console.log("  tables: " + nTables + " decoded through the model's inflate and decoder; bytes and sha256 = manifest");

  /* the fixture file */
  var cases = fx.cases || [];
  ok(cases.length === EXPECTED_CASES, "fixtures: " + cases.length + " cases, expected " + EXPECTED_CASES);
  ok(fx.tables_digest === EXPECTED_DIGEST, "fixtures: tables_digest " + fx.tables_digest + " is not " + EXPECTED_DIGEST);
  ok(fx.tables_digest === digest, "fixtures: built from other tables than the manifest's (" + digest + ")");
  ok(fx.model_bins === manifest.model.model_bins, "fixtures: another number of model states");
  ok(fx.tolerance && fx.tolerance.relative === REL, "fixtures: the stated tolerance is not 1e-9");

  /* rule 1 on the grid lines themselves. At a grid line the two neighbouring
     cells give bit-identical numbers (the weights are exactly 0 and 1), so the
     fixtures cannot see which cell was taken; the rule (numpy's searchsorted,
     side "right") is that x = g_k lies in cell k, at its start, and the last
     line closes the last cell. */
  var nLines = 0;
  [["S", manifest.grids.S], ["B", manifest.grids.B]].forEach(function (gg) {
    var g = gg[1], n = g.length;
    for (var k = 0; k < n; k++) {
      var cl = M.cell(g, g[k]), wi = Math.min(k, n - 2), wu = k < n - 1 ? 0 : 1;
      nLines++;
      ok(cl.i === wi && cl.u === wu, "rule 1: " + gg[0] + " = " + g[k] + " gives cell " + cl.i + " at " + cl.u +
         ", expected cell " + wi + " at " + wu);
    }
  });
  console.log("  rule 1 at the grid lines: " + nLines + " lines of S and B, each in the cell it starts (the last closes the last)");

  /* every case */
  var worst = {}, where = {}, nDiff = 0, firstDiffs = [];
  function track(field, d, id) { if (!(field in worst) || d > worst[field]) { worst[field] = d; where[field] = id; } }
  function bad(text) { nDiff++; if (firstDiffs.length < 6) firstDiffs.push(text); }
  for (var c = 0; c < cases.length; c++) {
    var cs = cases[c], t = tables[cs.td_ns + "/" + cs.sigma_t_ns], x = cs.expect, got;
    if (!t) { bad("case " + cs.id + ": no table"); continue; }
    try { got = M.explorerState(t, cs.S, cs.B, cs.N, cs.tau_ns); }
    catch (ex) { bad("case " + cs.id + ": " + ex.message); continue; }
    NUM_FIELDS.forEach(function (f) {
      var d = rel(got[f], x[f]); track(f, d, cs.id);
      if (!(d <= REL)) bad("case " + cs.id + " " + f + ": " + got[f] + " vs " + x[f] + " (" + d.toExponential(2) + ")");
    });
    if (got.shift_bins !== x.shift_bins) bad("case " + cs.id + " shift_bins: " + got.shift_bins + " vs " + x.shift_bins);
    ["registered", "arrival"].forEach(function (cv) {
      CURVE_FIELDS.forEach(function (f) {
        var d = rel(got[cv][f], x[cv][f]); track(cv + "." + f, d, cs.id);
        if (!(d <= REL)) bad("case " + cs.id + " " + cv + "." + f + ": " + got[cv][f] + " vs " + x[cv][f] + " (" + d.toExponential(2) + ")");
      });
      if (got[cv].max_unique !== x[cv].max_unique) bad("case " + cs.id + " " + cv + ".max_unique: " + got[cv].max_unique + " vs " + x[cv].max_unique);
      if (x[cv].max_unique && got[cv].max_bin !== x[cv].max_bin) bad("case " + cs.id + " " + cv + ".max_bin: " + got[cv].max_bin + " vs " + x[cv].max_bin);
    });
  }
  ok(nDiff === 0, "fixtures: " + nDiff + " differences, e.g. " + JSON.stringify(firstDiffs));
  var nUnique = cases.filter(function (cs) { return cs.expect.registered.max_unique; }).length;
  console.log("  fixtures: " + cases.length + " cases (" + EXPECTED_CASES + " expected), tables_digest " + fx.tables_digest.slice(0, 12) +
              "...; shift_bins exact; registered max_bin exact in " + nUnique + " cases with a unique maximum");
  console.log("  largest relative difference per field (tolerance " + REL + "):");
  Object.keys(worst).forEach(function (f) {
    console.log("    " + (f + "                      ").slice(0, 24) + worst[f].toExponential(2) + "   (case " + where[f] + ")");
  });

  /* displayed precision */
  var nFmt = 0;
  FORMAT_CASES.forEach(function (fc) {
    var got = M.fmt[fc[0]](fc[1]);
    nFmt++;
    ok(got === fc[2], "format " + fc[0] + "(" + fc[1] + ") = " + JSON.stringify(got) + ", expected " + JSON.stringify(fc[2]));
  });
  console.log("  displayed precision: " + nFmt + " cases of the stage document (mean, variance, mu, sigma^2, share)");

  if (fails.length) {
    fails.forEach(function (f) { console.log("FAIL: " + f); });
    console.log("\n" + fails.length + " failure(s); " + (nChecks - fails.length) + " checks passed");
    process.exit(1);
  }
  console.log("PASS: " + nChecks + " checks, " + cases.length + " of " + EXPECTED_CASES + " cases within " + REL);
}

main().catch(function (ex) { console.log("FAIL: " + (ex && ex.stack || ex)); process.exit(1); });
