#!/usr/bin/env python3
"""Lookup tables for the demo lab's Single-pixel explorer: calibrate, export, verify, check.

Stage 03-A (WEBSITE_BUILD_STATUS.md 3.8; build_instructions/stage_03A_tables.md).
One table per sensor configuration (t_d, sigma_t): 7 dead times x 3 pulse
widths = 21 files in demos/data/tables/, plus manifest.json. The format and
the lookup rule are defined once, in tools/explorer_model.py.

The model is the package `mars_lidar`. It is imported, never copied, and its
checkout is read only: this script writes nothing there (no bytecode, no git
lock). --check needs numpy only, not the package.

    MARS=/path/to/the/package/checkout            # read only
    PY=/path/to/a/python/with/mars_lidar/installed   # by absolute path

    $PY tools/export_explorer_tables.py --calibrate --mars-repo $MARS   # M1 to M6
    $PY tools/export_explorer_tables.py --mars-repo $MARS               # the 21 tables + manifest
    python3 tools/export_explorer_tables.py --fixtures                  # tools/fixtures/explorer_parity.json
    $PY tools/export_explorer_tables.py --verify --mars-repo $MARS      # M7, M8, from the shipped files
    python3 tools/export_explorer_tables.py --restate-m6                # 03-B, once: M6's restated limits
    python3 tools/export_explorer_tables.py --check                     # the gate; writes nothing

Everything is computed in a work directory outside OneDrive (--work), cached
there per table and per measurement, and each final file is copied into the
repo once and its sha256 checked after the copy and again at the end.

Count statistics are compared at N = 1000 laser cycles. Tolerance T:
  mean      relative error <= 0.1 %
  variance  relative error <= 1 %, or standard deviations within 0.02 counts
  against a Monte Carlo run of 10^4 exposures: mean within max(4 SE, 0.1 %),
            variance within 6 % or 0.02 counts of standard deviation
  timing PMF, interpolated against direct: largest bin difference <= 3 % of
            the peak, and <= 1 % at >= 95 % of the tested points
A measurement outside T is reported as failed. T is never changed here.

M6's exactness bound, as restated by the author on 2026-12-09 (stage 03-B):
a PMF rolled by whole bins equals a recomputation at that delay within the
eigen-solver's tolerance, 1e-8 of the peak, and mu within 1e-12 relative.
(Stage 03-A had asked for 1e-12 on the PMF too and measured up to 3.9e-11:
two solutions of the package's eigen-solver, ARPACK at tol 1e-8, differ by
that much.) --restate-m6 rewrote the three M6.roll_exact records of the
manifest to the restated limits once, without re-measuring; --check fails if
a roll number passes 1e-8, if mu passes 1e-12, or if a record says otherwise.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True          # nothing is written into the package checkout

import argparse
import datetime
import gzip
import hashlib
import inspect
import json
import math
import os
import platform
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
import explorer_model as em  # noqa: E402

SCRIPT = "tools/export_explorer_tables.py"
TABLES_DIR = REPO / "demos" / "data" / "tables"
FIXTURES = REPO / "tools" / "fixtures" / "explorer_parity.json"
SITE_CONFIG = REPO / "js" / "site.config.js"

# ---- fixed by the author and the planning session (stage doc, section 1) ----
T_R = 100.0
TAU_REF = 50.0
TD_NS = (15, 30, 45, 60, 75, 90, 105)
SIGMA_T_NS = (0.2, 2.0, 5.0)
CUTOFF, RANK = 6, 5                      # the package defaults; checked at import
N_REF = 1000                             # cycles at which count statistics are compared
REF_POINTS = tuple(round(0.2 + k, 1) for k in range(10))    # 0.2, 1.2, ..., 9.2
DELAY_STEP_NS = 0.4

# ---- calibrated by this stage (M1 to M6); change one only with a measurement ----
MODEL_BINS = 4000
# The stage's defaults were S = 0, 0.05, 0.1, 0.2, 0.3, 0.45, 0.7, then 1.2 to 10.2 in steps of 0.5, B the same
# without 0, and 18 to 82 ns for the 5 ns pulse. M5 added the lines 0.95 (S and B) and B = 0.07, 0.14; M6 narrowed
# the 5 ns range (build_instructions/review/03A/calibration.txt).
_STEPS = tuple(round(1.2 + 0.5 * k, 1) for k in range(19))                 # 1.2, 1.7, ..., 10.2
S_GRID = (0.0, 0.05, 0.1, 0.2, 0.3, 0.45, 0.7, 0.95) + _STEPS
B_GRID = (0.05, 0.07, 0.1, 0.14, 0.2, 0.3, 0.45, 0.7, 0.95) + _STEPS
DELAY_RANGE_NS = {0.2: (10.0, 90.0), 2.0: (10.0, 90.0), 5.0: (20.8, 79.2)}

# ---- tolerance T and the other acceptance bounds ----
T_MEAN_REL = 1e-3
T_VAR_REL = 1e-2
T_SD_ABS = 0.02
T_MC_MEAN_REL = 1e-3
T_MC_SE = 4.0
T_MC_VAR_REL = 6e-2
T_PMF_MAX = 3e-2
T_PMF_1PCT_SHARE = 0.95
SOLVER_TOL = 1e-8                        # the tolerance of the package's eigen-solver (ARPACK)
BOUND_ROLL_EXACT_PMF = SOLVER_TOL        # M6: a roll against a recomputation, pulse well inside, of the peak
BOUND_ROLL_EXACT_MU = 1e-12              # M6: mu at that delay against mu at the reference delay, relative
BOUND_ROLL_RANGE = 1e-3                  # M6: the same at the ends of the delay range
BOUND_RECOMPUTE = 1e-9                   # M7: mu, sigma^2 of a file against a recomputation
BOUND_ENCODE_PEAK = 5e-5                 # M8: decoded PMF against its float64 source, of the peak
BOUND_ENCODE_SUM = 1e-4                  # M8: |sum - 1| before the renormalisation
NEG_PMF_REL = SOLVER_TOL                 # a negative PMF entry smaller than it (of the peak) is clipped to 0
BUDGET_250 = 400_000                     # bytes after gzip, per 250-bin table
BUDGET_1000 = 1_200_000                  # per 1000-bin table
BUDGET_TOTAL = 12_000_000

# The package is unreleased and its checkout moves while this stage runs (commits outside src/).
# What must not move is the model: the git tree of src/ and the two reference files, as at ec53b91,
# the commit the stage was planned on. Approved by Weijian on 2026-12-09, after the checkout had moved
# to c8dc574 and then to a3acf6e with the same src/. The manifest records the commit at export time.
PACKAGE_SRC_TREE = "90558e952b611079396d9aa9a5ec93a5450547da"
PACKAGE_REF_BLOBS = {
    "reproduce/results/eccv2026/count_model_predictions.npz": "fd567d4805a8e9280e2bb4609ebaf85615b2caf1",
    "reproduce/results/eccv2026/count_monte_carlo.npz": "ba92319c31a994c59859cf464593f2064103a0a4",
}
LOOKUP_BLOCK = {"pmf": "bilinear on pmf/mu, normalised", "scalars": "lagrange4 on 1/mu and ln(sigma2/mu^2)"}

SEED = 20261208
EXAMPLES = (("Pile-up before the peak", 2.2, 8.2), ("Strong return", 9.2, 0.2),
            ("Bright signal and background", 8.2, 8.2), ("Low flux", 0.2, 0.2))

# The planning session's cloud numbers (reference/explorer_probes/MEASUREMENTS.md, sections 1, 2, 8)
CLOUD_SIX = {   # (S, B, td): (mean, var) at 1024 states
    (0.2, 0.2, 75): (313.1335, 192.0381), (4.2, 4.2, 75): (1066.3542, 32.8496),
    (4.2, 4.2, 105): (815.4852, 14.3328), (9.2, 9.2, 75): (1183.7715, 16.1776),
    (9.2, 0.2, 75): (999.9108, 0.0911), (0.2, 9.2, 75): (1166.7605, 18.0572)}
CLOUD_M1 = {    # M: (points, var > 1 %, var > 2 %, worst var %, max SD diff, worst mean %, core-s per point)
    1024: ("700", 11.0, 5.0, -14.00, 0.086, -0.531, 0.06),
    2000: ("700", 3.3, 1.6, -3.54, 0.033, -0.090, 0.25),
    2048: ("700", 5.3, 3.4, -10.03, 0.050, -0.206, None),
    4000: ("86 worst", 5.8, 0.0, -1.29, 0.014, -0.037, 1.5),
    4096: ("86 worst", 26.7, 14.0, -3.82, 0.018, -0.044, 1.95)}


def say(*a):
    print(*a, flush=True)


def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sig_key(sig: float) -> str:
    return f"sig{sig:.1f}".replace(".", "p")


# ==========================================================================
# the package: import it, check the checkout, never write there
# ==========================================================================
def git_ro(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "--no-optional-locks", "-C", str(repo), *args],
                          check=True, capture_output=True, text=True).stdout.strip()


def package_info(mars_repo: str | None) -> dict:
    """Import mars_lidar, check that it is the checkout's own source and that the checkout is clean."""
    if not mars_repo:
        sys.exit("FAIL: this mode needs --mars-repo <path to the package checkout>")
    repo = Path(mars_repo).resolve()
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        import mars_lidar as ml
        import scipy
    except ImportError as e:
        sys.exit(f"FAIL: cannot import the package ({e}). Run with the interpreter that has it installed.")
    src = Path(ml.__file__).resolve()
    if repo not in src.parents:
        sys.exit(f"FAIL: mars_lidar is imported from {src}, not from {repo}")
    commit = git_ro(repo, "rev-parse", "HEAD")
    modified = git_ro(repo, "status", "--porcelain", "--untracked-files=no")
    if modified:
        sys.exit(f"FAIL: the package checkout has modified tracked files:\n{modified}\nStop and ask Weijian.")
    tree = git_ro(repo, "rev-parse", "HEAD:src")
    if tree != PACKAGE_SRC_TREE:
        sys.exit(f"FAIL: the package checkout is at {commit[:7]} and its src/ is git tree {tree[:7]}, not "
                 f"{PACKAGE_SRC_TREE[:7]} (src/ as at ec53b91). Stop and ask Weijian which state to use.")
    for path, blob in PACKAGE_REF_BLOBS.items():
        if git_ro(repo, "rev-parse", f"HEAD:{path}") != blob or git_ro(repo, "hash-object", str(repo / path)) != blob:
            sys.exit(f"FAIL: {path} in the package checkout is not the file of ec53b91. Stop and ask Weijian.")
    sig = inspect.signature(ml.mars_statistics).parameters
    if sig["cutoff"].default != CUTOFF or sig["rank"].default != RANK:
        sys.exit("FAIL: the package defaults for cutoff and rank are no longer 6 and 5")
    return {"module": ml, "repo": repo, "package": "mars_lidar", "package_version": ml.__version__,
            "package_commit": commit,
            "package_commit_note": f"src/ is git tree {tree[:7]}, as at ec53b91; the reference files are unchanged",
            "python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__}


def site_commit() -> str:
    try:
        head = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], check=True,
                              capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain", "--",
                                SCRIPT, "tools/explorer_model.py"], check=True,
                               capture_output=True, text=True).stdout.strip()
        return head + ("+dirty" if dirty else "")
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown"


def machine() -> dict:
    cpu = platform.processor() or "unknown"
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    return {"cpu": cpu, "logical_cores": os.cpu_count()}


# ==========================================================================
# evaluating the model, in a pool of single-threaded processes
# ==========================================================================
def _eval_point(a):
    """One model call. a = (td, sigma_t, S, B, tau, model_bins, num_bins)."""
    td, sig, S, B, tau, M, nb = a
    import mars_lidar as ml
    t0 = time.perf_counter()
    try:
        p = ml.SystemParams(tr=T_R, td=float(td), sigma_t=float(sig), num_bins=int(nb))
        st = ml.mars_statistics(p, float(S), float(B), float(tau), model_bins=int(M))
    except Exception as e:  # any exception stops the run; never skip a point
        raise RuntimeError(f"the model failed at t_d={td} sigma_t={sig} S={S} B={B} tau={tau} "
                           f"model_bins={M}: {type(e).__name__}: {e}") from e
    return float(st.mu), float(st.sigma2), np.asarray(st.pmf, dtype=np.float64), time.perf_counter() - t0


def _mc_point(a):
    """One Monte Carlo run of the package's reference simulator at tau = 50 ns."""
    td, sig, S, B, nb, seed, n_real = a
    import mars_lidar as ml
    t0 = time.perf_counter()
    p = ml.SystemParams(tr=T_R, td=float(td), sigma_t=float(sig), num_bins=int(nb))
    res = ml.simulate_reference(p, float(S), float(B), TAU_REF, N_REF, n_realizations=int(n_real), rng=int(seed))
    c = np.asarray(res.counts, dtype=np.float64)
    return float(c.mean()), float(c.var(ddof=1)), np.asarray(res.histograms).sum(axis=0).astype(np.float64), \
        time.perf_counter() - t0


class Pool:
    """A spawn pool whose workers use one BLAS thread each."""

    def __init__(self, jobs: int):
        import multiprocessing as mp
        for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
            os.environ[v] = "1"
        os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
        self.jobs = jobs
        self.pool = mp.get_context("spawn").Pool(jobs)

    def map(self, fn, items, chunksize=None):
        items = list(items)
        if not items:
            return []
        cs = chunksize or max(1, min(8, len(items) // (4 * self.jobs) or 1))
        return self.pool.map(fn, items, chunksize=cs)

    def close(self):
        self.pool.close()
        self.pool.join()


def cached(work: Path, name: str, key_obj, compute):
    """A measurement's arrays, computed once per (name, inputs) and kept in the work directory."""
    key = hashlib.sha1(json.dumps(key_obj, sort_keys=True, default=float).encode()).hexdigest()[:12]
    f = work / "calib" / f"{name}_{key}.npz"
    if f.exists():
        d = np.load(f)
        return {k: d[k] for k in d.files}
    out = compute()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp.npz")
    np.savez(tmp, **out)
    tmp.replace(f)
    return out


def evaluate(work: Path, pool: Pool, name: str, pts, *, keep_pmf=False):
    """Model results at pts = [(td, sig, S, B, tau, M, nb), ...], cached under `name`."""
    pts = [tuple(float(x) if i < 5 else int(x) for i, x in enumerate(p)) for p in pts]

    def compute():
        t0 = time.perf_counter()
        res = pool.map(_eval_point, pts)
        out = {"mu": np.array([r[0] for r in res]), "sigma2": np.array([r[1] for r in res]),
               "sec": np.array([r[3] for r in res]), "wall": np.array(time.perf_counter() - t0)}
        if keep_pmf:
            nbs = sorted({p[6] for p in pts})
            for nb in nbs:
                out[f"pmf{nb}"] = np.array([r[2] for r, p in zip(res, pts) if p[6] == nb]).reshape(-1, nb)
        return out

    out = cached(work, name, pts, compute)
    if keep_pmf:
        idx = {nb: 0 for nb in {p[6] for p in pts}}
        pm = []
        for p in pts:
            pm.append(out[f"pmf{p[6]}"][idx[p[6]]])
            idx[p[6]] += 1
        out["pmf"] = pm
    return out


def counts_at_ref(mu, sigma2):
    T = N_REF * T_R
    mu, sigma2 = np.asarray(mu, float), np.asarray(sigma2, float)
    return T / mu, T * sigma2 / mu ** 3


# ==========================================================================
# tolerance T
# ==========================================================================
def judge_counts(mean, var, mean_ref, var_ref):
    mean, var, mean_ref, var_ref = (np.asarray(x, float) for x in (mean, var, mean_ref, var_ref))
    mean_rel = np.abs(mean - mean_ref) / mean_ref
    var_rel = np.abs(var - var_ref) / var_ref
    sd_diff = np.abs(np.sqrt(var) - np.sqrt(var_ref))
    var_margin = np.minimum(var_rel / T_VAR_REL, sd_diff / T_SD_ABS)
    ok = (mean_rel <= T_MEAN_REL) & (var_margin <= 1.0)
    return {"mean_rel": mean_rel, "var_rel": var_rel, "sd_diff": sd_diff, "var_margin": var_margin, "ok": ok,
            "mean_signed": (mean - mean_ref) / mean_ref, "var_signed": (var - var_ref) / var_ref}


def judge_counts_mc(mean, var, mc_mean, mc_var, n_real):
    mean, var, mc_mean, mc_var = (np.asarray(x, float) for x in (mean, var, mc_mean, mc_var))
    se = np.sqrt(mc_var / n_real)
    mean_margin = np.abs(mean - mc_mean) / np.maximum(T_MC_SE * se, T_MC_MEAN_REL * mc_mean)
    var_rel = np.abs(var - mc_var) / mc_var
    sd_diff = np.abs(np.sqrt(var) - np.sqrt(mc_var))
    var_margin = np.minimum(var_rel / T_MC_VAR_REL, sd_diff / T_SD_ABS)
    return {"mean_margin": mean_margin, "var_rel": var_rel, "sd_diff": sd_diff, "var_margin": var_margin,
            "mean_rel": np.abs(mean - mc_mean) / mc_mean, "se": se,
            "ok": (mean_margin <= 1.0) & (var_margin <= 1.0)}


def pt_str(p) -> str:
    return f"t_d {p[0]:g}, sigma_t {p[1]:g}, S {p[2]:g}, B {p[3]:g}"


def report_counts(label: str, pts, mean, var, mean_ref, var_ref, *, cid: str, gated=True, reference="") -> dict:
    """Print the comparison in the stage doc's form and return its record for the manifest."""
    j = judge_counts(mean, var, mean_ref, var_ref)
    n = len(pts)
    im, iv, isd = int(np.argmax(j["mean_rel"])), int(np.argmax(j["var_rel"])), int(np.argmax(j["sd_diff"]))
    bad = np.flatnonzero(~j["ok"])
    say(f"  {label}: {n} points")
    say(f"    mean      > 0.1 %: {np.mean(j['mean_rel'] > 1e-3) * 100:5.1f} % of points   "
        f"worst {j['mean_signed'][im] * 100:+.4f} % at {pt_str(pts[im])}")
    say(f"    variance  > 1 %: {np.mean(j['var_rel'] > 1e-2) * 100:5.1f} %   > 2 %: {np.mean(j['var_rel'] > 2e-2) * 100:5.1f} %   "
        f"worst {j['var_signed'][iv] * 100:+.3f} % at {pt_str(pts[iv])} (reference variance {np.asarray(var_ref)[iv]:.4f})")
    say(f"    largest difference of standard deviations: {j['sd_diff'][isd]:.5f} counts at {pt_str(pts[isd])}"
        f"   (> 0.02: {np.mean(j['sd_diff'] > T_SD_ABS) * 100:.1f} %)")
    say(f"    outside T: {len(bad)} of {n}" + ("" if not len(bad) else "  -> " + "; ".join(
        f"[{pt_str(pts[i])}: mean {j['mean_signed'][i] * 100:+.3f} %, var {j['var_signed'][i] * 100:+.2f} %, "
        f"SD diff {j['sd_diff'][i]:.4f}]" for i in bad[:6])))
    return {"id": cid, "kind": "counts" if gated else "info_counts", "reference": reference, "n": n,
            "mean_rel_worst": float(j["mean_rel"].max()), "mean_share_gt_0p1pct": float(np.mean(j["mean_rel"] > 1e-3)),
            "var_rel_worst": float(j["var_rel"].max()), "var_share_gt_1pct": float(np.mean(j["var_rel"] > 1e-2)),
            "var_share_gt_2pct": float(np.mean(j["var_rel"] > 2e-2)),
            "sd_diff_worst": float(j["sd_diff"].max()), "var_margin_worst": float(j["var_margin"].max()),
            "n_outside_T": int(len(bad)),
            "worst_mean_point": pt_str(pts[im]), "worst_var_point": pt_str(pts[iv]),
            "pass": bool(len(bad) == 0)}


# ==========================================================================
# the grid of the 21 tables, cached per table
# ==========================================================================
def table_cache_file(work: Path, td, sig, M) -> Path:
    return work / "points" / f"td{int(td):03d}_{sig_key(sig)}_M{M}.npz"


def ensure_tables(work: Path, pool: Pool | None, M: int, S_grid, B_grid) -> dict:
    """float64 results on the whole grid for the 21 tables; computes only what the cache lacks.

    Resumable per table: each table's cache is written when its points are done.
    Any exception from the model stops the run.
    """
    tables, t_all, n_new = {}, time.perf_counter(), 0
    want = [(round(float(s), 6), round(float(b), 6)) for s in S_grid for b in B_grid]
    for sig in SIGMA_T_NS:
        nb = em.n_bins_for(sig)
        for td in TD_NS:
            f = table_cache_file(work, td, sig, M)
            if f.exists():
                d = np.load(f)
                have = {(round(float(s), 6), round(float(b), 6)): i for i, (s, b) in enumerate(zip(d["S"], d["B"]))}
                c = {k: d[k] for k in ("S", "B", "mu", "sigma2", "pmf", "sec")}
            else:
                have, c = {}, {"S": np.zeros(0), "B": np.zeros(0), "mu": np.zeros(0), "sigma2": np.zeros(0),
                               "pmf": np.zeros((0, nb)), "sec": np.zeros(0)}
            missing = [k for k in want if k not in have]
            if missing:
                if pool is None:
                    sys.exit(f"FAIL: {f.name} lacks {len(missing)} grid points and this mode does not compute")
                t0 = time.perf_counter()
                res = pool.map(_eval_point, [(td, sig, s, b, TAU_REF, M, nb) for s, b in missing])
                c = {"S": np.concatenate([c["S"], [k[0] for k in missing]]),
                     "B": np.concatenate([c["B"], [k[1] for k in missing]]),
                     "mu": np.concatenate([c["mu"], [r[0] for r in res]]),
                     "sigma2": np.concatenate([c["sigma2"], [r[1] for r in res]]),
                     "pmf": np.concatenate([c["pmf"], np.array([r[2] for r in res]).reshape(-1, nb)]),
                     "sec": np.concatenate([c["sec"], [r[3] for r in res]])}
                f.parent.mkdir(parents=True, exist_ok=True)
                tmp = f.with_suffix(".tmp.npz")
                np.savez(tmp, **c)
                tmp.replace(f)
                have = {(round(float(s), 6), round(float(b), 6)): i for i, (s, b) in enumerate(zip(c["S"], c["B"]))}
                n_new += len(missing)
                say(f"    computed t_d {td:3d} ns, sigma_t {sig:g} ns: {len(missing):4d} points in "
                    f"{time.perf_counter() - t0:6.1f} s  ({np.mean([r[3] for r in res]):.2f} s per point in a worker)")
            idx = np.array([have[k] for k in want])
            shape = (len(S_grid), len(B_grid))
            tables[(td, sig)] = {"pmf": c["pmf"][idx].reshape(*shape, nb), "mu": c["mu"][idx].reshape(shape),
                                 "sigma2": c["sigma2"][idx].reshape(shape), "sec": c["sec"][idx].reshape(shape)}
    if n_new:
        say(f"    {n_new} model evaluations in {time.perf_counter() - t_all:.0f} s wall time")
    return tables


def clean_pmf(pmf: np.ndarray) -> tuple[np.ndarray, float]:
    """Clip the eigen-solver's negatives to 0; stop on one larger than the solver's tolerance.

    The stationary distribution is an eigenvector solved to a tolerance of
    1e-8, so a bin that is empty in truth can come out at minus a few 1e-10
    of the peak. One code step of the format is 5.8e-11 of the peak at 0.
    Returns the PMFs and the most negative entry as a share of its PMF's peak.
    """
    rel = float((pmf.min(axis=-1) / pmf.max(axis=-1)).min())
    if rel < -NEG_PMF_REL:
        raise ValueError(f"a PMF has a negative entry of {rel:.3e} of its peak; not a solver artefact")
    return np.maximum(pmf, 0.0), min(rel, 0.0)


def plain_bilinear(table: em.Table, S: float, B: float) -> np.ndarray:
    """Bilinear on the PMF itself: section 3.8's rule before stage 03-A. Kept to show what the change bought."""
    i, u = em.cell(table.S, S)
    j, v = em.cell(table.B, B)
    p = table.pmf
    return ((1 - u) * (1 - v)) * p[i, j] + (u * (1 - v)) * p[i + 1, j] + ((1 - u) * v) * p[i, j + 1] + (u * v) * p[i + 1, j + 1]


def memory_table(td, sig, t: dict, S_grid, B_grid, M) -> em.Table:
    """The table as the page will see it: encoded to the file format and decoded again."""
    pmf, _ = clean_pmf(t["pmf"])
    raw = em.encode_payload(pmf, t["mu"], t["sigma2"])
    return em.Table.from_payload(raw, td, sig, S_grid, B_grid, pmf.shape[-1],
                                 delay_range_ns=DELAY_RANGE_NS[sig], model_bins=M)


# ==========================================================================
# --calibrate: M1 to M6
# ==========================================================================
def calibrate(args) -> int:
    pkg = package_info(args.mars_repo)
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    mach = machine()
    say("Stage 03-A calibration, M1 to M6  (count statistics at N = 1000 cycles)")
    say(f"  {utc_now()}  work dir {work}")
    say(f"  mars_lidar {pkg['package_version']} @ {pkg['package_commit'][:7]} ({pkg['package_commit_note']})")
    say(f"  Python {pkg['python']}, NumPy {pkg['numpy']}, SciPy {pkg['scipy']}; {mach['cpu']}, "
        f"{mach['logical_cores']} logical cores")
    say(f"  {args.jobs} worker processes for the model, one BLAS thread each (the model is memory-bound here: measured "
        f"3.8, 4.0, 3.5, 3.2, 3.1 points/s at 4000 states with 1, 2, 4, 8, 14 processes); {args.jobs_mc} for Monte Carlo")
    say("  T: mean <= 0.1 %; variance <= 1 % or SD within 0.02 counts; Monte Carlo: mean within max(4 SE, 0.1 %), "
        "variance within 6 % or 0.02 counts of SD; timing PMF <= 3 % of the peak and <= 1 % at >= 95 % of points")
    ref = np.load(pkg["repo"] / "reproduce/results/eccv2026/count_model_predictions.npz")
    assert int(ref["N"]) == N_REF and float(ref["tr"]) == T_R and float(ref["sigma_t"]) == 2.0
    tau_p = float(ref["tau"])
    sel = np.isin(ref["td"], TD_NS)
    rS, rB, rTD = ref["S"][sel], ref["B"][sel], ref["td"][sel]
    rMean, rVar = ref["mean_mars"][sel], ref["var_mars"][sel]
    ref_pts = [(t, 2.0, s, b) for s, b, t in zip(rS, rB, rTD)]
    assert len(ref_pts) == 700
    checks, rep = [], {}
    rng = np.random.default_rng(SEED)
    M = MODEL_BINS

    # ---------------- M1 ----------------
    say("\n" + "=" * 100)
    say(f"M1. Baseline at sigma_t = 2 ns against the paper's stored predictions "
        f"({int(ref['model_bins'])} states, tau {tau_p:g} ns, N {N_REF})")
    one = Pool(1)
    pool = Pool(args.jobs)
    six = [(0.2, 0.2, 75), (4.2, 4.2, 75), (4.2, 4.2, 105), (9.2, 9.2, 75), (9.2, 0.2, 75), (0.2, 9.2, 75)]
    r6 = evaluate(work, one, "m1_six", [(t, 2.0, s, b, tau_p, 1024, 256) for s, b, t in six])
    m6_, v6_ = counts_at_ref(r6["mu"], r6["sigma2"])
    say("  Six rows at 1024 states, 256 bins (MEASUREMENTS.md section 1); 'cloud' is the planning session's value")
    say("     S    B   t_d |       mean  ref. mean     error  cloud mean |      var  ref. var    error  cloud var")
    for k, (s, b, t) in enumerate(six):
        i = int(np.flatnonzero((np.abs(rS - s) < 1e-9) & (np.abs(rB - b) < 1e-9) & (rTD == t))[0])
        say(f"   {s:4.1f} {b:4.1f} {t:5d} | {m6_[k]:10.4f} {rMean[i]:10.4f} {(m6_[k] / rMean[i] - 1) * 100:+8.3f} % "
            f"{CLOUD_SIX[(s, b, t)][0]:10.4f} | {v6_[k]:8.4f} {rVar[i]:9.4f} {(v6_[k] / rVar[i] - 1) * 100:+7.2f} % "
            f"{CLOUD_SIX[(s, b, t)][1]:9.4f}")
    rep["M1_six_max_diff_from_cloud"] = {
        "mean_rel": float(max(abs(m6_[k] / CLOUD_SIX[x][0] - 1) for k, x in enumerate(six))),
        "var_rel": float(max(abs(v6_[k] / CLOUD_SIX[x][1] - 1) for k, x in enumerate(six)))}

    m_list = [(1024, 256), (2000, 250), (2048, 256), (4000, 250), (4096, 256)]
    t_idx = np.linspace(0, 699, 12).astype(int)
    rows = {}
    for Mi, nb in m_list:
        tm = evaluate(work, one, f"m1_time_M{Mi}", [(rTD[i], 2.0, rS[i], rB[i], tau_p, Mi, nb) for i in t_idx])
        r = evaluate(work, pool, f"m1_M{Mi}", [(t, 2.0, s, b, tau_p, Mi, nb) for t, _, s, b in ref_pts])
        mean, var = counts_at_ref(r["mu"], r["sigma2"])
        say(f"\n  {Mi} model states, {nb} stored bins, tau {tau_p:g} ns: "
            f"{float(np.mean(tm['sec'])):.3f} s per point in one process alone (12 points), "
            f"{float(np.mean(r['sec'])):.3f} s in a worker of the pool of {args.jobs}, 700 points in {float(r['wall']):.0f} s wall")
        c = report_counts(f"M = {Mi}", ref_pts, mean, var, rMean, rVar, cid=f"M1.M{Mi}", gated=False,
                          reference="count_model_predictions.npz, 2^14 states, tau 40 ns")
        c["sec_per_point_one_process"] = float(np.mean(tm["sec"]))
        c["sec_per_point_in_pool"] = float(np.mean(r["sec"]))
        c["var_signed_worst"] = float(judge_counts(mean, var, rMean, rVar)["var_signed"][np.argmax(np.abs(var / rVar - 1))])
        c["mean_signed_worst"] = float(((mean - rMean) / rMean)[np.argmax(np.abs(mean / rMean - 1))])
        rows[Mi] = c
        checks.append(c)
    say("\n  M1 summary, this workstation ('here') beside the planning session's cloud container ('cloud').")
    say("  Cloud rows for 4000 and 4096 were measured on its 86 worst points only; cloud cost is core-seconds per point.")
    say("      M | var > 1 %        | var > 2 %        | worst var error     | largest SD diff   | worst mean error      | s per point")
    say("        | here     cloud   | here     cloud   | here      cloud     | here     cloud    | here       cloud      | here   cloud")
    for Mi, _ in m_list:
        c, cl = rows[Mi], CLOUD_M1[Mi]
        say(f"   {Mi:4d} | {c['var_share_gt_1pct'] * 100:5.1f} %  {cl[1]:5.1f} % | {c['var_share_gt_2pct'] * 100:5.1f} %  {cl[2]:5.1f} % | "
            f"{c['var_signed_worst'] * 100:+7.2f} %  {cl[3]:+7.2f} % | {c['sd_diff_worst']:.4f}   {cl[4]:.3f}   | "
            f"{c['mean_signed_worst'] * 100:+7.3f} %  {cl[5]:+7.3f} %  | {c['sec_per_point_one_process']:5.2f}  "
            f"{'  -- ' if cl[6] is None else format(cl[6], '5.2f')}   (cloud points: {cl[0]})")
    rep["M1"] = {str(Mi): {k: rows[Mi][k] for k in (
        "var_share_gt_1pct", "var_share_gt_2pct", "var_signed_worst", "sd_diff_worst", "mean_signed_worst",
        "mean_share_gt_0p1pct", "n_outside_T", "sec_per_point_one_process", "sec_per_point_in_pool")} for Mi, _ in m_list}

    # ---------------- M2 ----------------
    say("\n" + "=" * 100)
    say("M2. Choose M")
    c2 = dict(rows[M], id="M2.reference_700", kind="counts")
    checks.append(c2)
    if c2["pass"]:
        say(f"  M = {M} passes T at all 700 reference points "
            f"(worst mean {c2['mean_signed_worst'] * 100:+.4f} %, largest SD difference {c2['sd_diff_worst']:.4f} counts). Chosen: {M}.")
    else:
        say(f"  M = {M} does NOT pass T at all 700 reference points ({c2['n_outside_T']} outside). Measuring {2 * M}:")
        r = evaluate(work, pool, f"m2_M{2 * M}", [(t, 2.0, s, b, tau_p, 2 * M, 250) for t, _, s, b in ref_pts])
        mean, var = counts_at_ref(r["mu"], r["sigma2"])
        checks.append(report_counts(f"M = {2 * M}", ref_pts, mean, var, rMean, rVar, cid=f"M2.M{2 * M}", gated=False))
    rep["M2"] = {"model_bins": M, "why_not_4096": "the dead time is rounded up to whole states; with 4000 states "
                 "(0.025 ns) all seven dead times are whole numbers of states"}

    # ---------------- M3 ----------------
    say("\n" + "=" * 100)
    say(f"M3. The other pulse widths: convergence ({M} against {2 * M} states) and Monte Carlo; sigma_t = 2 ns is the control")
    big = pool
    mcpool = Pool(args.jobs_mc)
    S_lo, S_hi, B_lo, B_hi = S_GRID[0], S_GRID[-1], B_GRID[0], B_GRID[-1]
    for sig in SIGMA_T_NS:
        nb = em.n_bins_for(sig)
        pts = [(int(rng.choice(TD_NS)), sig, round(float(rng.uniform(S_lo, S_hi)), 4),
                round(float(rng.uniform(B_lo, B_hi)), 4)) for _ in range(52)]
        pts += [(t, sig, s, b) for t in (15, 105) for s in (S_lo, S_hi) for b in (B_lo, B_hi)]
        a = evaluate(work, pool, f"m3_conv_{sig_key(sig)}_M{M}", [(t, g, s, b, TAU_REF, M, nb) for t, g, s, b in pts])
        b2 = evaluate(work, big, f"m3_conv_{sig_key(sig)}_M{2 * M}", [(t, g, s, b, TAU_REF, 2 * M, nb) for t, g, s, b in pts])
        say(f"\n  Convergence, sigma_t = {sig:g} ns ({nb} bins; 52 random points over the grid ranges and the seven "
            f"dead times + the 8 corners; {float(np.mean(b2['sec'])):.1f} s per point at {2 * M} states)")
        checks.append(report_counts(f"{M} against {2 * M} states", pts, *counts_at_ref(a["mu"], a["sigma2"]),
                                    *counts_at_ref(b2["mu"], b2["sigma2"]), cid=f"M3.convergence.{sig_key(sig)}",
                                    reference=f"{2 * M} model states, same call"))
    mc_cfg = [(2.2, 8.2, 75), (9.2, 0.2, 75), (8.2, 8.2, 75), (0.2, 0.2, 75), (4.2, 4.2, 105), (4.2, 4.2, 15),
              (0.0, 5.0, 75), (0.05, 0.05, 45)]
    n_real = 10_000
    mc_pts = [(t, sig, s, b) for sig in SIGMA_T_NS for s, b, t in mc_cfg]
    mc_args = [(t, sig, s, b, em.n_bins_for(sig), 7000 + k, n_real) for k, (t, sig, s, b) in enumerate(mc_pts)]

    def run_mc():
        t0 = time.perf_counter()
        res = mcpool.map(_mc_point, mc_args, chunksize=1)
        out = {"mean": np.array([r[0] for r in res]), "var": np.array([r[1] for r in res]),
               "sec": np.array([r[3] for r in res]), "wall": np.array(time.perf_counter() - t0)}
        for k, r in enumerate(res):
            out[f"h{k}"] = r[2]
        return out

    mc = cached(work, "m3_mc", mc_args, run_mc)
    mod = evaluate(work, pool, f"m3_mc_model_M{M}", [(t, sig, s, b, TAU_REF, M, em.n_bins_for(sig)) for t, sig, s, b in mc_pts],
                   keep_pmf=True)
    mm, mv = counts_at_ref(mod["mu"], mod["sigma2"])
    jm = judge_counts_mc(mm, mv, mc["mean"], mc["var"], n_real)
    tv = np.array([0.5 * np.abs(mc[f"h{k}"] / mc[f"h{k}"].sum() - mod["pmf"][k]).sum() for k in range(len(mc_pts))])
    say(f"\n  Monte Carlo: ml.simulate_reference, tau 50 ns, N {N_REF}, {n_real} exposures, seeds 7000 + row "
        f"({float(mc['sec'].sum()):.0f} s of simulation in total)")
    say("   sigma_t    S     B   t_d |   MC mean   model mean   diff      4 SE  |   MC var  model var    diff    SD diff |  timing TV | T")
    for k, (t, sig, s, b) in enumerate(mc_pts):
        say(f"   {sig:5g} {s:6.2f} {b:5.2f} {t:5d} | {mc['mean'][k]:9.3f}  {mm[k]:9.3f}  {(mm[k] / mc['mean'][k] - 1) * 100:+7.3f} % "
            f"{4 * jm['se'][k]:6.3f} | {mc['var'][k]:8.4f}  {mv[k]:8.4f}  {(mv[k] / mc['var'][k] - 1) * 100:+6.2f} %  {jm['sd_diff'][k]:.4f} | "
            f"  {tv[k]:.5f} | {'ok' if jm['ok'][k] else 'OUTSIDE T'}")
    for sig in SIGMA_T_NS:
        ii = [k for k, p in enumerate(mc_pts) if p[1] == sig]
        w = int(np.argmax(jm["mean_margin"][ii]))
        checks.append({"id": f"M3.monte_carlo.{sig_key(sig)}", "kind": "counts_mc", "n": len(ii),
                       "reference": f"ml.simulate_reference, {n_real} exposures",
                       "mean_rel_worst": float(jm["mean_rel"][ii].max()), "mean_margin_worst": float(jm["mean_margin"][ii].max()),
                       "var_rel_worst": float(jm["var_rel"][ii].max()), "sd_diff_worst": float(jm["sd_diff"][ii].max()),
                       "var_margin_worst": float(jm["var_margin"][ii].max()), "n_outside_T": int(np.sum(~jm["ok"][ii])),
                       "timing_tv_worst": float(tv[ii].max()), "worst_mean_point": pt_str(mc_pts[ii[w]]),
                       "pass": bool(np.all(jm["ok"][ii]))})
        say(f"   sigma_t {sig:g}: worst mean difference {jm['mean_rel'][ii].max() * 100:.3f} %, worst variance difference "
            f"{jm['var_rel'][ii].max() * 100:.2f} %, largest SD difference {jm['sd_diff'][ii].max():.4f}, largest timing TV "
            f"{tv[ii].max():.5f}, outside T: {int(np.sum(~jm['ok'][ii]))} of {len(ii)}")

    # ---------------- M4 ----------------
    say("\n" + "=" * 100)
    say(f"M4. Low flux: the whole grid of the 21 tables at {M} states, then convergence where S < 0.2 or B < 0.2")
    say(f"  S grid ({len(S_GRID)}): {list(S_GRID)}")
    say(f"  B grid ({len(B_GRID)}): {list(B_GRID)}")
    tables = ensure_tables(work, pool, M, S_GRID, B_GRID)
    n_pts = sum(t["mu"].size for t in tables.values())
    finite = all(np.all(np.isfinite(t["mu"])) and np.all(t["mu"] > 0) and np.all(np.isfinite(t["sigma2"]))
                 and np.all(t["sigma2"] > 0) and np.all(np.isfinite(t["pmf"])) for t in tables.values())
    neg = min(clean_pmf(t["pmf"])[1] for t in tables.values())
    sum_dev = max(float(np.abs(t["pmf"].sum(axis=-1) - 1).max()) for t in tables.values())
    say(f"  {n_pts} grid points over 21 tables: no exception. mu and sigma^2 finite and positive: {finite}. "
        f"Most negative PMF entry {neg:.2e} of its PMF's peak (the eigen-solver's tolerance is 1e-8; clipped to 0). "
        f"Largest |sum - 1| {sum_dev:.1e}.")
    say(f"  Cost: {np.mean([t['sec'].mean() for t in tables.values()]):.2f} s per point in a worker "
        f"({sum(float(t['sec'].sum()) for t in tables.values()) / 3600:.2f} core-hours for the grid)")
    checks.append({"id": "M4.grid", "kind": "grid", "n": int(n_pts), "n_expected": len(S_GRID) * len(B_GRID) * 21,
                   "n_exceptions": 0, "all_finite_positive": bool(finite), "pmf_most_negative_of_peak": neg,
                   "pass": bool(finite and n_pts == len(S_GRID) * len(B_GRID) * 21 and neg >= -NEG_PMF_REL)})
    lf = []
    for k in range(42):
        sig, td = SIGMA_T_NS[k % 3], TD_NS[(k * 3 + k // 7) % 7]
        if k % 2:
            lf.append((td, sig, round(float(rng.uniform(S_lo, 0.2)), 4), round(float(rng.uniform(B_lo, B_hi)), 4)))
        else:
            lf.append((td, sig, round(float(rng.uniform(S_lo, S_hi)), 4), round(float(rng.uniform(B_lo, 0.2)), 4)))
    lf += [(t, sig, 0.0, B_lo) for sig in SIGMA_T_NS for t in (15, 105)]
    a = evaluate(work, pool, f"m4_low_M{M}", [(t, g, s, b, TAU_REF, M, em.n_bins_for(g)) for t, g, s, b in lf])
    b2 = evaluate(work, big, f"m4_low_M{2 * M}", [(t, g, s, b, TAU_REF, 2 * M, em.n_bins_for(g)) for t, g, s, b in lf])
    say(f"\n  Low-flux convergence: {len(lf)} points with S < 0.2 or B < 0.2 (14 per pulse width over the seven dead times, "
        "plus S = 0 at the lowest B for 15 and 105 ns)")
    checks.append(report_counts(f"{M} against {2 * M} states", lf, *counts_at_ref(a["mu"], a["sigma2"]),
                                *counts_at_ref(b2["mu"], b2["sigma2"]), cid="M4.low_flux_convergence",
                                reference=f"{2 * M} model states, same call"))

    # ---------------- M5 ----------------
    say("\n" + "=" * 100)
    say("M5. Interpolation: tools/explorer_model.py's lookup on the encoded tables against a direct computation "
        f"at {M} states")
    say("  Timing PMF rule: the four corner PMFs mixed with the bilinear weights times each corner's 1/mu, normalised "
        "(changed by stage 03-A; approved by Weijian on 2026-12-09).")
    say("  The first run of this stage, with bilinear on the PMF itself and the default grids, is kept as "
        "calibration_run1_default_grids.txt.")
    mem = {k: memory_table(k[0], k[1], t, S_GRID, B_GRID, M) for k, t in tables.items()}
    Sg, Bg = np.array(S_GRID), np.array(B_GRID)
    for sig in SIGMA_T_NS:
        nb = em.n_bins_for(sig)
        rnd = [(int(rng.choice(TD_NS)), sig, round(float(rng.uniform(S_lo, S_hi)), 4), round(float(rng.uniform(B_lo, B_hi)), 4))
               for _ in range(600)]
        cells = [(i, j) for i in range(len(Sg) - 1) for j in range(len(Bg) - 1) if Sg[i] < 0.7 or Bg[j] < 0.7]
        ctr = [(TD_NS[(k + int(sig * 10)) % 7], sig, round(float((Sg[i] + Sg[i + 1]) / 2), 6),
                round(float((Bg[j] + Bg[j + 1]) / 2), 6)) for k, (i, j) in enumerate(cells)]
        say(f"\n  sigma_t = {sig:g} ns ({nb} bins)")
        for name, pts in (("random", rnd), ("centres", ctr)):
            d = evaluate(work, pool, f"m5_{name}_{sig_key(sig)}_M{M}", [(t, g, s, b, TAU_REF, M, nb) for t, g, s, b in pts],
                         keep_pmf=True)
            look = [mem[(t, g)].lookup(s, b) for t, g, s, b in pts]
            what = (f"{len(pts)} random off-grid points, uniform over the grid ranges and the seven dead times" if name == "random"
                    else f"{len(pts)} centres of the cells that touch S < 0.7 or B < 0.7")
            checks.append(report_counts(what, pts, *counts_at_ref([x[1] for x in look], [x[2] for x in look]),
                                        *counts_at_ref(d["mu"], d["sigma2"]), cid=f"M5.counts.{name}.{sig_key(sig)}",
                                        reference=f"direct computation, {M} states"))
            perr = np.array([np.abs(x[0] - q).max() / q.max() for x, q in zip(look, d["pmf"])])
            w = int(np.argmax(perr))
            ok = bool(perr.max() <= T_PMF_MAX and np.mean(perr <= 0.01) >= T_PMF_1PCT_SHARE)
            say(f"    timing PMF: largest bin difference {perr.max() * 100:.3f} % of the peak at {pt_str(pts[w])}; "
                f"<= 1 % at {np.mean(perr <= 0.01) * 100:.1f} % of points; > 3 % at {int(np.sum(perr > T_PMF_MAX))} points"
                f"   -> {'within T' if ok else 'OUTSIDE T'}")
            if not ok:
                bad = np.argsort(-perr)[:12]
                say("      largest: " + "; ".join(f"[{pt_str(pts[i])}: {perr[i] * 100:.2f} %]" for i in bad))
            checks.append({"id": f"M5.pmf.{name}.{sig_key(sig)}", "kind": "pmf_interp", "n": len(pts),
                           "pmf_err_worst": float(perr.max()), "share_le_1pct": float(np.mean(perr <= 0.01)),
                           "n_gt_3pct": int(np.sum(perr > T_PMF_MAX)), "worst_point": pt_str(pts[w]), "pass": ok})
            plain = np.array([np.abs(plain_bilinear(mem[(t, g)], s, b) - q).max() / q.max()
                              for (t, g, s, b), q in zip(pts, d["pmf"])])
            wp = int(np.argmax(plain))
            say(f"    for the record, bilinear on the PMF itself (section 3.8's rule before stage 03-A): largest "
                f"{plain.max() * 100:.3f} % of the peak at {pt_str(pts[wp])}; <= 1 % at {np.mean(plain <= 0.01) * 100:.1f} % "
                f"of points; > 3 % at {int(np.sum(plain > T_PMF_MAX))} points")
            checks.append({"id": f"M5.pmf_plain_bilinear.{name}.{sig_key(sig)}", "kind": "info", "n": len(pts),
                           "note": "bilinear on the PMF itself, the rule this stage replaced; not what the page does",
                           "pmf_err_worst": float(plain.max()), "share_le_1pct": float(np.mean(plain <= 0.01)),
                           "n_gt_3pct": int(np.sum(plain > T_PMF_MAX)), "worst_point": pt_str(pts[wp])})
    rep["grids"] = {"S": list(S_GRID), "B": list(B_GRID)}

    # ---------------- M6 ----------------
    say("\n" + "=" * 100)
    say("M6. Delay: a roll of the stored PMF by whole bins against a recomputation at that delay")
    exact_cfg = [(75, 2.2, 8.2), (15, 9.2, 0.2), (105, 0.2, 0.2), (45, 0.0, 5.0), (90, 10.2, 10.2)]
    exact_tau = {0.2: (20.0, 35.2, 50.4, 64.8, 80.0), 2.0: (30.0, 40.4, 50.4, 60.0, 70.0), 5.0: (42.0, 46.0, 50.4, 54.0, 58.0)}
    range_cfg = [(t, s, b) for t in (15, 75, 105) for s, b in ((10.2, 0.05), (9.2, 0.2), (2.2, 8.2), (0.2, 0.2), (0.05, 10.2))]
    rep["M6"] = {}
    for sig in SIGMA_T_NS:
        nb = em.n_bins_for(sig)
        say(f"\n  sigma_t = {sig:g} ns ({nb} bins of {T_R / nb:g} ns)")
        base = evaluate(work, pool, f"m6_ref_{sig_key(sig)}_M{M}",
                        [(t, sig, s, b, TAU_REF, M, nb) for t, s, b in exact_cfg + range_cfg], keep_pmf=True)
        ref_of = {c: k for k, c in enumerate(exact_cfg + range_cfg)}
        pts = [(t, sig, s, b, tau, M, nb) for t, s, b in exact_cfg for tau in exact_tau[sig]]
        d = evaluate(work, pool, f"m6_exact_{sig_key(sig)}_M{M}", pts, keep_pmf=True)
        e_p = np.array([np.abs(em.shift(base["pmf"][ref_of[(p[0], p[2], p[3])]], p[4]) - q).max() / q.max()
                        for p, q in zip(pts, d["pmf"])])
        e_mu = np.array([abs(d["mu"][k] / base["mu"][ref_of[(p[0], p[2], p[3])]] - 1) for k, p in enumerate(pts)])
        e_s2 = np.array([abs(d["sigma2"][k] / base["sigma2"][ref_of[(p[0], p[2], p[3])]] - 1) for k, p in enumerate(pts)])
        w = int(np.argmax(e_p))
        ok = bool(e_p.max() <= BOUND_ROLL_EXACT_PMF and e_mu.max() <= BOUND_ROLL_EXACT_MU)
        from mars_lidar.atlas import shift_pmf
        same = all(np.array_equal(em.shift(base["pmf"][ref_of[(p[0], p[2], p[3])]], p[4]),
                                  shift_pmf(base["pmf"][ref_of[(p[0], p[2], p[3])]], p[4], T_R, tau_ref=TAU_REF))
                   for p in pts)
        say(f"    pulse well inside the period (delays {list(exact_tau[sig])} ns, {len(exact_cfg)} settings): "
            f"roll against recomputation, largest bin difference {e_p.max():.2e} of the peak "
            f"(t_d {pts[w][0]:g}, S {pts[w][2]:g}, B {pts[w][3]:g}, tau {pts[w][4]:g}); mu {e_mu.max():.2e} relative; "
            f"sigma^2 {e_s2.max():.2e} relative   -> "
            f"{'within 1e-8 (PMF) and 1e-12 (mu)' if ok else 'ABOVE 1e-8 (PMF) or 1e-12 (mu): FAILED'}")
        say(f"      em.shift against the package's shift_pmf on the same PMFs: {'bit-identical' if same else 'DIFFERENT'}. "
            f"The two sides of the comparison above are two solutions of the package's eigen-solver (tolerance "
            f"{SOLVER_TOL:g}); the recomputation is "
            + ("within" if e_p.max() <= SOLVER_TOL else "OUTSIDE") + " that tolerance.")
        checks.append({"id": f"M6.roll_exact.{sig_key(sig)}", "kind": "roll_exact", "n": len(pts),
                       "pmf_err_worst": float(e_p.max()), "mu_rel_worst": float(e_mu.max()),
                       "sigma2_rel_worst": float(e_s2.max()), "limit": BOUND_ROLL_EXACT_PMF,
                       "mu_limit": BOUND_ROLL_EXACT_MU, "solver_tolerance": SOLVER_TOL, "shift_equals_package": bool(same), "pass": ok})

        def end_error(k_steps: int):
            h = k_steps * DELAY_STEP_NS
            pp = [(t, sig, s, b, round(TAU_REF + sgn * h, 6), M, nb) for t, s, b in range_cfg for sgn in (-1, 1)]
            dd = evaluate(work, pool, f"m6_ends_{sig_key(sig)}_k{k_steps}_M{M}", pp, keep_pmf=True)
            err = np.array([np.abs(em.shift(base["pmf"][ref_of[(p[0], p[2], p[3])]], p[4]) - q).max() / q.max()
                            for p, q in zip(pp, dd["pmf"])])
            emu = np.array([abs(dd["mu"][k] / base["mu"][ref_of[(p[0], p[2], p[3])]] - 1) for k, p in enumerate(pp)])
            i = int(np.argmax(err))
            return float(err.max()), pp[i], float(emu.max())

        k_max = int(round((TAU_REF - 10.0) / DELAY_STEP_NS))        # no wider than 10 to 90 ns
        scan = {}
        e, wp, emu = end_error(k_max)
        scan[k_max] = (e, wp, emu)
        if e <= BOUND_ROLL_RANGE:
            k_best = k_max
        else:                                                       # largest passing k, by bisection
            lo, hi = 0, k_max                                        # lo passes (no shift), hi fails
            while hi - lo > 1:
                mid = (lo + hi) // 2
                scan[mid] = end_error(mid)
                lo, hi = (mid, hi) if scan[mid][0] <= BOUND_ROLL_RANGE else (lo, mid)
            k_best = lo
            if k_best + 1 not in scan:
                scan[k_best + 1] = end_error(k_best + 1)
        say("    ends of the range (15 settings x both ends), largest bin difference of roll against recomputation:")
        for k in sorted(scan, reverse=True):
            e, wp, emu = scan[k]
            say(f"      {TAU_REF - k * DELAY_STEP_NS:5.1f} to {TAU_REF + k * DELAY_STEP_NS:5.1f} ns: {e:.2e} of the peak "
                f"(t_d {wp[0]:g}, S {wp[2]:g}, B {wp[3]:g}, tau {wp[4]:g}); mu {emu:.1e} relative   "
                f"{'pass' if e <= BOUND_ROLL_RANGE else 'fail'}")
        widest = (round(TAU_REF - k_best * DELAY_STEP_NS, 1), round(TAU_REF + k_best * DELAY_STEP_NS, 1))
        lo_c, hi_c = DELAY_RANGE_NS[sig]
        k_c = int(round((TAU_REF - lo_c) / DELAY_STEP_NS))
        if k_c not in scan:
            scan[k_c] = end_error(k_c)
        e_c = scan[k_c][0]
        say(f"    widest passing range: {widest[0]:g} to {widest[1]:g} ns. The script's range for this pulse width: "
            f"{lo_c:g} to {hi_c:g} ns, {e_c:.2e} of the peak at its ends"
            + ("" if widest == (lo_c, hi_c) else "   ** NOT the widest passing range: update DELAY_RANGE_NS **"))
        checks.append({"id": f"M6.range.{sig_key(sig)}", "kind": "roll_range", "range_ns": [lo_c, hi_c],
                       "widest_passing_ns": list(widest), "pmf_err_at_ends": float(e_c), "limit": BOUND_ROLL_RANGE,
                       "mu_rel_at_ends": float(scan[k_c][2]),
                       "pass": bool(e_c <= BOUND_ROLL_RANGE and widest == (lo_c, hi_c))})
        rep["M6"][f"{sig:g}"] = {"range_ns": [lo_c, hi_c], "widest_passing_ns": list(widest),
                                 "scan": {f"{TAU_REF - k * DELAY_STEP_NS:g}-{TAU_REF + k * DELAY_STEP_NS:g}": scan[k][0]
                                          for k in sorted(scan, reverse=True)}}
    for p in (one, pool, mcpool):
        p.close()

    # ---------------- summary ----------------
    say("\n" + "=" * 100)
    say("Summary of the gated checks")
    for c in checks:
        if not c["kind"].startswith("info"):
            say(f"  {'pass' if c['pass'] else 'FAIL'}  {c['id']}")
    failed = [c["id"] for c in checks if not c["kind"].startswith("info") and not c["pass"]]
    out = {"measured_utc": utc_now(), "machine": mach, "jobs": args.jobs, "jobs_mc": args.jobs_mc,
           "generator": {k: pkg[k] for k in ("package", "package_version", "package_commit", "python", "numpy", "scipy")},
           "model_bins": M, "grids": {"S": list(S_GRID), "B": list(B_GRID)},
           "delay_range_ns": {f"{k:g}": list(v) for k, v in DELAY_RANGE_NS.items()},
           "checks": checks, "report": rep}
    (work / "calibration.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    say(f"\n{'ALL GATED CHECKS PASS' if not failed else 'FAILED: ' + ', '.join(failed)}   -> {work / 'calibration.json'}")
    return 0 if not failed else 1


# ==========================================================================
# export: the 21 files and the manifest
# ==========================================================================
def copy_verified(src: Path, dst: Path) -> str:
    """Copy one final file into the repo once and check its sha256 after the copy."""
    want = em.sha256(src.read_bytes())
    shutil.copyfile(src, dst)
    got = em.sha256(dst.read_bytes())
    if got != want:
        sys.exit(f"FAIL: {dst} has sha256 {got} after the copy, expected {want}")
    return want


def load_calibration(work: Path) -> dict:
    f = work / "calibration.json"
    if not f.exists():
        sys.exit(f"FAIL: {f} is missing. Run --calibrate first: the manifest's validation block comes from its results.")
    cal = json.loads(f.read_text(encoding="utf-8"))
    if cal["model_bins"] != MODEL_BINS or cal["grids"] != {"S": list(S_GRID), "B": list(B_GRID)} \
            or cal["delay_range_ns"] != {f"{k:g}": list(v) for k, v in DELAY_RANGE_NS.items()}:
        sys.exit("FAIL: calibration.json was measured with another M, grid or delay range. Run --calibrate again.")
    return cal


def encoding_error(pmf64: np.ndarray, codes: np.ndarray, p_max: np.ndarray) -> tuple[float, float]:
    """M8: decoded PMF against its float64 source, of the peak; and |sum - 1| before renormalising."""
    dec = em.decode_pmf(codes, p_max, normalise=False)
    return float((np.abs(dec - pmf64).max(axis=-1) / pmf64.max(axis=-1)).max()), float(np.abs(dec.sum(axis=-1) - 1).max())


def tables_digest(entries: list[dict]) -> str:
    return em.sha256("".join(e["sha256_raw"] for e in entries).encode())


def build_manifest(pkg: dict, entries: list[dict], validation: dict) -> dict:
    return {
        "version": em.FORMAT_VERSION,
        "generated_utc": utc_now(),
        "generator": {"script": SCRIPT, "site_commit": site_commit(), "package": pkg["package"],
                      "package_version": pkg["package_version"], "package_commit": pkg["package_commit"],
                      "python": pkg["python"], "numpy": pkg["numpy"], "scipy": pkg["scipy"]},
        "model": {"t_r_ns": T_R, "tau_ref_ns": TAU_REF, "model_bins": MODEL_BINS, "cutoff": CUTOFF, "rank": RANK},
        "grids": {"td_ns": list(TD_NS), "sigma_t_ns": list(SIGMA_T_NS), "S": list(S_GRID), "B": list(B_GRID)},
        "encoding": {"pmf": "uint16 = floor or ceiling of 65535 * sqrt(p / p_max), whichever keeps the running sum of the "
                             "decoded values closest to the running sum of p along the bins; "
                             "decode p = p_max * (u / 65535)^2, then divide by the sum",
                     "container": "gzip level 9, mtime 0; little-endian, C order, every section at a multiple of 8 bytes"},
        "lookup": dict(LOOKUP_BLOCK),
        "delay": {"step_ns": DELAY_STEP_NS, "range_ns": {f"{k:g}": list(v) for k, v in DELAY_RANGE_NS.items()}},
        "tables": entries,
        "validation": validation,
    }


def validation_block(cal: dict, extra_checks: list[dict], extra_report: dict) -> dict:
    ids = {c["id"] for c in extra_checks}
    return {
        "tolerance_T": {"N": N_REF, "mean_rel": T_MEAN_REL, "var_rel": T_VAR_REL, "sd_abs_counts": T_SD_ABS,
                        "monte_carlo_mean": "max(4 SE, 0.1 %)", "monte_carlo_var_rel": T_MC_VAR_REL,
                        "pmf_max_of_peak": T_PMF_MAX, "pmf_share_within_1pct": T_PMF_1PCT_SHARE},
        "measured_utc": cal["measured_utc"], "machine": cal["machine"],
        "checks": [c for c in cal["checks"] if c["id"] not in ids] + extra_checks,
        "report": {**cal["report"], **extra_report},
    }


def write_json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def export(args) -> int:
    pkg = package_info(args.mars_repo)
    work = Path(args.work)
    cal = load_calibration(work)
    t0 = time.perf_counter()
    say(f"Export: 21 tables at {MODEL_BINS} model states, S x B = {len(S_GRID)} x {len(B_GRID)}; work dir {work}")
    cal_failed = [c["id"] for c in cal["checks"] if not c["kind"].startswith("info") and not c["pass"]]
    if cal_failed:
        say(f"  NOTE: the calibration recorded {len(cal_failed)} failed check(s): {', '.join(cal_failed)}. "
            "They go into the manifest as failed.")
    pool = Pool(args.jobs)
    tables = ensure_tables(work, pool, MODEL_BINS, S_GRID, B_GRID)
    pool.close()
    say(f"  {sum(t['mu'].size for t in tables.values())} model evaluations on the grid; "
        f"{sum(float(t['sec'].sum()) for t in tables.values()) / 3600:.2f} core-hours inside the workers "
        "(points already in the work directory are not computed again)")
    out = work / "out"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    entries, enc_peak, enc_sum, neg = [], 0.0, 0.0, 0.0
    for sig in SIGMA_T_NS:
        for td in TD_NS:
            t = tables[(td, sig)]
            pmf, n = clean_pmf(t["pmf"])
            neg = min(neg, n)
            raw = em.encode_payload(pmf, t["mu"], t["sigma2"])
            d = em.decode_payload(raw, len(S_GRID), len(B_GRID), pmf.shape[-1])
            e1, e2 = encoding_error(t["pmf"], d["codes"], d["pmf_max"])
            enc_peak, enc_sum = max(enc_peak, e1), max(enc_sum, e2)
            gz = em.gzip_bytes(raw)
            name = em.table_filename(td, sig)
            (out / name).write_bytes(gz)
            layout, total = em.payload_layout(len(S_GRID), len(B_GRID), pmf.shape[-1])
            assert total == len(raw)
            entries.append({"td_ns": td, "sigma_t_ns": sig, "file": name, "n_bins": int(pmf.shape[-1]),
                            "bytes_gz": len(gz), "sha256_gz": em.sha256(gz), "bytes_raw": len(raw),
                            "sha256_raw": em.sha256(raw), "layout": layout})
    total_gz = sum(e["bytes_gz"] for e in entries)
    over = [e["file"] for e in entries if e["bytes_gz"] > (BUDGET_1000 if e["n_bins"] == 1000 else BUDGET_250)]
    say(f"  encoded: largest decode error {enc_peak:.2e} of the peak, largest |sum - 1| {enc_sum:.2e}; "
        f"most negative PMF entry clipped: {neg:.1e} of its peak")
    say("\n  file                     bytes (gzip)   bytes (raw)   shape pmf        sha256 (gzip)")
    for e in entries:
        say(f"  {e['file']:22s} {e['bytes_gz']:12d} {e['bytes_raw']:13d}   {str(e['layout'][0]['shape']):15s}  {e['sha256_gz']}")
    say(f"  total after gzip: {total_gz} bytes ({total_gz / 1e6:.2f} MB); budgets: {BUDGET_250 / 1e3:.0f} kB per 250-bin table "
        f"(largest {max(e['bytes_gz'] for e in entries if e['n_bins'] == 250)}), {BUDGET_1000 / 1e6:.1f} MB per 1000-bin table "
        f"(largest {max(e['bytes_gz'] for e in entries if e['n_bins'] == 1000)}), {BUDGET_TOTAL / 1e6:.0f} MB in total")
    if over or total_gz > BUDGET_TOTAL:
        say(f"\nFAIL: over budget ({over or 'total'}). Nothing was copied into the repo. Options: a difference along the "
            "bin axis before gzip; 500 bins for the 0.2 ns tables. Report the sizes before choosing.")
        return 2
    prev = work / "verify.json"
    extra_checks, extra_report = [], {}
    if prev.exists():
        v = json.loads(prev.read_text(encoding="utf-8"))
        if v.get("tables_digest") == tables_digest(entries):
            extra_checks, extra_report = v["checks"], v["report"]
    manifest = build_manifest(pkg, entries, validation_block(cal, extra_checks, extra_report))
    write_json(out / em.MANIFEST_NAME, manifest)

    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    names = [e["file"] for e in entries] + [em.MANIFEST_NAME]
    hashes = {n: copy_verified(out / n, TABLES_DIR / n) for n in names}
    for stale in sorted(p for p in TABLES_DIR.iterdir() if p.name not in names):
        say(f"  removing {stale.name}: not part of this export")
        stale.unlink()
    for n, h in hashes.items():                                   # ... and again at the end
        if em.sha256((TABLES_DIR / n).read_bytes()) != h:
            sys.exit(f"FAIL: {TABLES_DIR / n} changed after it was copied")
    say(f"\n  copied {len(names)} files into {TABLES_DIR.relative_to(REPO)}/; sha256 equal after each copy and at the end")
    say(f"  generator: {manifest['generator']}")
    say(f"  validation: {len(manifest['validation']['checks'])} recorded checks"
        + ("" if extra_checks else " (M7 and M8 are added by --verify)"))
    say(f"  done in {time.perf_counter() - t0:.0f} s")
    return 0


# ==========================================================================
# --fixtures: the parity cases 03-B's JavaScript must reproduce
# ==========================================================================
def fixture_cases(manifest: dict) -> list[dict]:
    rng = np.random.default_rng(SEED + 5)
    S, B = manifest["grids"]["S"], manifest["grids"]["B"]

    def tau_steps(sig, k=None):
        lo, hi = em.delay_range(manifest, sig)
        kmax = int(round((TAU_REF - lo) / DELAY_STEP_NS))
        k = int(rng.integers(-kmax, kmax + 1)) if k is None else k
        return round(TAU_REF + k * DELAY_STEP_NS, 1)

    def n_cycles():
        return int(round(math.exp(rng.uniform(math.log(200), math.log(100_000)))))

    cases = []

    def add(kind, td, sig, s, b, N, tau):
        cases.append({"id": len(cases), "kind": kind, "td_ns": int(td), "sigma_t_ns": float(sig), "S": float(s),
                      "B": float(b), "N": int(N), "tau_ns": float(tau)})

    for _, s, b in EXAMPLES:                      # the four examples of guide 0.10, and the same (S, B) elsewhere
        add("example", 75, 2.0, s, b, 1000, 50.0)
        add("example", 75, 2.0, s, b, 1000, 62.0)
        add("example", 75, 2.0, s, b, 1000, 10.0)
        add("example", 75, 2.0, s, b, 1000, 90.0)
        for sig in (0.2, 5.0):
            add("example_other_pulse", 75, sig, s, b, 1000, 50.0)
            add("example_other_pulse", 75, sig, s, b, 1000, tau_steps(sig))
    for sig in SIGMA_T_NS:                        # the ends of every range
        lo, hi = em.delay_range(manifest, sig)
        for s in (S[0], S[-1]):
            for b in (B[0], B[-1]):
                for N, tau in ((200, lo), (100_000, hi)):
                    add("range_end", int(rng.choice(TD_NS)), sig, s, b, N, tau)
    for td in TD_NS:                              # every table once at a grid point, default delay
        for sig in SIGMA_T_NS:
            add("grid_point", td, sig, S[int(rng.integers(len(S)))], B[int(rng.integers(len(B)))], n_cycles(), 50.0)
    for _ in range(30):                           # grid points at a random delay
        sig = float(rng.choice(SIGMA_T_NS))
        add("grid_point", int(rng.choice(TD_NS)), sig, S[int(rng.integers(len(S)))], B[int(rng.integers(len(B)))],
            n_cycles(), tau_steps(sig))
    for _ in range(24):                           # on one grid line only
        sig = float(rng.choice(SIGMA_T_NS))
        if rng.random() < 0.5:
            s, b = S[int(rng.integers(len(S)))], round(float(rng.uniform(B[0], B[-1])), 3)
        else:
            s, b = round(float(rng.uniform(S[0], S[-1])), 3), B[int(rng.integers(len(B)))]
        add("grid_line", int(rng.choice(TD_NS)), sig, s, b, n_cycles(), tau_steps(sig))
    for _ in range(40):                           # low flux, where the grid is dense
        sig = float(rng.choice(SIGMA_T_NS))
        add("low_flux", int(rng.choice(TD_NS)), sig, round(float(rng.uniform(0, 0.7)), 3),
            round(float(rng.uniform(B[0], 0.7)), 3), n_cycles(), tau_steps(sig))
    for _ in range(200):                          # anywhere
        sig = float(rng.choice(SIGMA_T_NS))
        add("random", int(rng.choice(TD_NS)), sig, round(float(rng.uniform(S[0], S[-1])), 3),
            round(float(rng.uniform(B[0], B[-1])), 3), n_cycles(), tau_steps(sig))
    return cases


def fixture_expect(case: dict, tables: dict, tables_dir: Path, manifest: dict) -> dict:
    key = (case["td_ns"], case["sigma_t_ns"])
    if key not in tables:
        tables[key] = em.load_table(*key, tables_dir, manifest=manifest)
    return em.explorer_state(tables[key], case["S"], case["B"], case["N"], case["tau_ns"])


def build_fixtures(tables_dir: Path) -> dict:
    manifest = em.load_manifest(tables_dir)
    tables: dict = {}
    cases = fixture_cases(manifest)
    for c in cases:
        c["expect"] = fixture_expect(c, tables, tables_dir, manifest)
    return {
        "version": 1,
        "made_by": f"{SCRIPT} --fixtures, from tools/explorer_model.py and demos/data/tables/",
        "tables_digest": tables_digest(manifest["tables"]),
        "model_bins": manifest["model"]["model_bins"],
        "tolerance": {"relative": 1e-9, "note": "every number below, reproduced by the page's JavaScript from the same "
                      "table files; max_bin exactly, except where max_unique is false"},
        "definitions": {
            "inputs": "td_ns, sigma_t_ns pick the table; S, B photons arriving per laser cycle; N laser cycles; "
                      "tau_ns the delay, a whole number of 0.4 ns steps from 50 ns",
            "mu, sigma2": "the lookup of status 3.8: 4-node Lagrange on 1/mu and ln(sigma2/mu^2), ns and ns^2",
            "mean, var": "N * t_r / mu and N * t_r * sigma2 / mu^3, t_r = 100 ns",
            "poisson_mean": "N * (S + B); the Poisson variance is the same number",
            "shift_bins": "rint((tau - 50) / bin_width): how far the stored PMF is rolled",
            "registered": "the timing PMF of status 3.8 (the four corner PMFs mixed with the bilinear weights times "
                          "each corner's 1/mu, normalised), rolled, divided by bin_width (density per ns)",
            "arrival": "(S * Normal(t; tau, sigma_t) + B / t_r) / (S + B) at the bin centres (density per ns)",
            "max, max_bin, max_unique": "the largest density, the index of the first bin that holds it, and whether "
                                        "no other bin is within 1e-9 of it (relative)",
            "sum_sq": "sum of the squared densities",
            "first_moment": "sum of bin_centre * density * bin_width, ns",
        },
        "cases": cases,
    }


def compare_expect(a, b, path="") -> list[str]:
    """Differences between two `expect` trees beyond 1e-12 relative (numbers) or at all (integers, booleans)."""
    out = []
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append(f"{path}{k}: missing")
            else:
                out += compare_expect(a[k], b[k], f"{path}{k}.")
    elif isinstance(a, bool) or isinstance(a, int):
        if a != b:
            out.append(f"{path[:-1]}: {a} != {b}")
    else:
        if not (math.isfinite(a) and math.isfinite(b)) or abs(a - b) > 1e-12 * max(abs(a), abs(b), 1e-300):
            out.append(f"{path[:-1]}: {a!r} != {b!r}")
    return out


def fixtures(args) -> int:
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    fx = build_fixtures(TABLES_DIR)
    tmp = work / "explorer_parity.json"
    write_json(tmp, fx)
    FIXTURES.parent.mkdir(parents=True, exist_ok=True)
    h = copy_verified(tmp, FIXTURES)
    kinds = {}
    for c in fx["cases"]:
        kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
    say(f"{len(fx['cases'])} parity cases -> {FIXTURES.relative_to(REPO)} ({FIXTURES.stat().st_size} bytes, sha256 {h[:16]}...)")
    say("  " + ", ".join(f"{k} {v}" for k, v in kinds.items()))
    say(f"  tables covered: {len({(c['td_ns'], c['sigma_t_ns']) for c in fx['cases']})} of 21; "
        f"cases whose registered maximum is not unique: {sum(not c['expect']['registered']['max_unique'] for c in fx['cases'])}; "
        f"arrival: {sum(not c['expect']['arrival']['max_unique'] for c in fx['cases'])}")
    return 0


# ==========================================================================
# --verify: M7 and M8, from the shipped files
# ==========================================================================
def verify(args) -> int:
    pkg = package_info(args.mars_repo)
    ml = pkg["module"]
    work = Path(args.work)
    manifest = em.load_manifest(TABLES_DIR)
    M = manifest["model"]["model_bins"]
    Sg, Bg = np.array(manifest["grids"]["S"]), np.array(manifest["grids"]["B"])
    say("Stage 03-A verification, M7 and M8, from the shipped files in demos/data/tables/")
    say(f"  {utc_now()}  manifest generated {manifest['generated_utc']}, site commit {manifest['generator']['site_commit'][:12]}")
    say(f"  mars_lidar {pkg['package_version']} @ {pkg['package_commit'][:7]}; Python {pkg['python']}, NumPy {pkg['numpy']}, "
        f"SciPy {pkg['scipy']}")
    if manifest["generator"]["package_commit"] != pkg["package_commit"]:
        say(f"  note: the tables were exported at package commit {manifest['generator']['package_commit'][:7]}; the "
            f"checkout is now at {pkg['package_commit'][:7]} with the same src/ tree {PACKAGE_SRC_TREE[:7]}")
    shipped = {(e["td_ns"], e["sigma_t_ns"]): em.load_table(e["td_ns"], e["sigma_t_ns"], TABLES_DIR, manifest=manifest)
               for e in manifest["tables"]}          # load_table checks bytes and sha256 against the manifest
    say(f"  {len(shipped)} tables read and inflated; byte counts and sha256 equal the manifest")
    checks, rep = [], {}

    # ---- M7a: the paper's 700 reference points, from the sigma_t = 2 tables ----
    say("\n" + "=" * 100)
    say("M7. Against the paper")
    res = pkg["repo"] / "reproduce/results/eccv2026"
    ref, mcp = np.load(res / "count_model_predictions.npz"), np.load(res / "count_monte_carlo.npz")
    sel = np.isin(ref["td"], TD_NS)
    assert np.array_equal(ref["S"], mcp["S"]) and np.array_equal(ref["B"], mcp["B"]) and np.array_equal(ref["td"], mcp["td"])
    pts = [(float(t), 2.0, float(s), float(b)) for s, b, t in zip(ref["S"][sel], ref["B"][sel], ref["td"][sel])]
    on_grid = all(np.abs(Sg - p[2]).min() < 1e-12 and np.abs(Bg - p[3]).min() < 1e-12 for p in pts)
    look = [shipped[(int(p[0]), 2.0)].lookup(p[2], p[3]) for p in pts]
    mean, var = counts_at_ref([x[1] for x in look], [x[2] for x in look])
    say(f"\n  (a) The 700 reference points read from the seven sigma_t = 2 ns tables (all are grid points: {on_grid}; "
        f"tables at tau 50 ns, reference at tau {float(ref['tau']):g} ns)")
    checks.append(report_counts("against count_model_predictions.npz (2^14 states)", pts, mean, var,
                                ref["mean_mars"][sel], ref["var_mars"][sel], cid="M7.reference_700",
                                reference="count_model_predictions.npz, 2^14 states"))
    n_mc = int(mcp["n_realizations"])
    jm = judge_counts_mc(mean, var, mcp["mean"][sel], mcp["var"][sel], n_mc)
    i1, i2 = int(np.argmax(jm["mean_rel"])), int(np.argmax(jm["var_rel"]))
    say(f"  against count_monte_carlo.npz ({n_mc} exposures; reported, not a gate): 700 points")
    say(f"    mean: worst {jm['mean_rel'][i1] * 100:.3f} % at {pt_str(pts[i1])}; outside max(4 SE, 0.1 %) at "
        f"{int(np.sum(jm['mean_margin'] > 1))} points")
    say(f"    variance: worst {jm['var_rel'][i2] * 100:.2f} % at {pt_str(pts[i2])}; largest SD difference "
        f"{jm['sd_diff'].max():.4f}; outside (6 % or 0.02 counts of SD) at {int(np.sum(jm['var_margin'] > 1))} points")
    say(f"    outside T (Monte Carlo form) at {int(np.sum(~jm['ok']))} of 700 points")
    jp = judge_counts_mc(ref["mean_mars"][sel], ref["var_mars"][sel], mcp["mean"][sel], mcp["var"][sel], n_mc)
    say(f"    for comparison, the paper's own 2^14-state predictions against the same Monte Carlo: outside at "
        f"{int(np.sum(~jp['ok']))} of 700 points (mean at {int(np.sum(jp['mean_margin'] > 1))}, variance at "
        f"{int(np.sum(jp['var_margin'] > 1))}); points outside for the tables but not for the paper's predictions: "
        f"{int(np.sum(~jm['ok'] & jp['ok']))}")
    checks.append({"id": "M7.monte_carlo_700", "kind": "info_counts_mc", "n": 700, "reference": "count_monte_carlo.npz",
                   "mean_rel_worst": float(jm["mean_rel"].max()), "var_rel_worst": float(jm["var_rel"].max()),
                   "sd_diff_worst": float(jm["sd_diff"].max()), "n_outside_T": int(np.sum(~jm["ok"])),
                   "n_mean_outside": int(np.sum(jm["mean_margin"] > 1)), "n_var_outside": int(np.sum(jm["var_margin"] > 1)),
                   "n_outside_T_paper_predictions": int(np.sum(~jp["ok"])),
                   "n_outside_T_tables_only": int(np.sum(~jm["ok"] & jp["ok"])),
                   "pass": bool(np.all(jm["ok"]))})

    # ---- M7b: the paper's atlas ----
    atlas_file = pkg["repo"] / "assets/atlas_td75.npz"
    atlas = ml.Atlas.load(atlas_file)
    tb = shipped[(75, 2.0)]
    aS = [round(0.2 + k, 1) for k in range(11)]
    aB = [round(0.2 + 0.5 * k, 1) for k in range(20)]
    apts, am, av, tm, tv_, cdf = [], [], [], [], [], []
    edges_a = np.arange(atlas.pmf.shape[-1] + 1) * (T_R / atlas.pmf.shape[-1])
    edges_t = np.arange(tb.n_bins + 1) * tb.bin_width
    for b in aB:
        pm, mu, s2 = atlas.lookup(np.array(aS), b)
        for k, s in enumerate(aS):
            p2, mu2, s22 = tb.lookup(s, b)
            apts.append((75.0, 2.0, s, b))
            am.append(float(mu[k])); av.append(float(s2[k])); tm.append(mu2); tv_.append(s22)
            ca = np.concatenate([[0.0], np.cumsum(pm[k].astype(np.float64))])
            ca = ca / ca[-1]
            ct = np.concatenate([[0.0], np.cumsum(p2)])
            cdf.append(float(np.abs(np.interp(edges_t, edges_a, ca) - ct).max()))
    say(f"\n  (b) t_d 75 ns, sigma_t 2 ns against the paper's atlas ({atlas_file.name}: {atlas.model_bins} states, "
        f"{atlas.pmf.shape[-1]} bins, nearest grid point) at S in {{0.2, 1.2, ..., 10.2}}, B in {{0.2, 0.7, ..., 9.7}}")
    checks.append(report_counts("mu and sigma^2 as count statistics at N = 1000", apts, *counts_at_ref(tm, tv_),
                                *counts_at_ref(am, av), cid="M7.atlas", reference="assets/atlas_td75.npz"))
    w = int(np.argmax(cdf))
    say(f"    timing distributions, through their cumulative sums (the atlas's read at the table's {tb.n_bins + 1} bin edges): "
        f"largest difference {max(cdf):.2e} at S {apts[w][2]:g}, B {apts[w][3]:g}")
    checks.append({"id": "M7.atlas_cdf", "kind": "info", "n": len(apts), "cdf_diff_worst": float(max(cdf)), "pass": True})

    # ---- M7c: recompute random grid points with the package ----
    rng = np.random.default_rng(SEED + 7)
    rpts = []
    for e in manifest["tables"]:
        for _ in range(10):
            rpts.append((e["td_ns"], e["sigma_t_ns"], int(rng.integers(len(Sg))), int(rng.integers(len(Bg)))))
    pool = Pool(args.jobs)
    t0 = time.perf_counter()
    rr = pool.map(_eval_point, [(t, g, Sg[i], Bg[j], TAU_REF, M, em.n_bins_for(g)) for t, g, i, j in rpts])
    pool.close()
    e_mu = np.array([abs(shipped[(t, g)].mu[i, j] / r[0] - 1) for (t, g, i, j), r in zip(rpts, rr)])
    e_s2 = np.array([abs(shipped[(t, g)].sigma2[i, j] / r[1] - 1) for (t, g, i, j), r in zip(rpts, rr)])
    e_p = np.array([np.abs(shipped[(t, g)].pmf[i, j] - r[2]).max() / r[2].max() for (t, g, i, j), r in zip(rpts, rr)])
    ok = bool(e_mu.max() <= BOUND_RECOMPUTE and e_s2.max() <= BOUND_RECOMPUTE and e_p.max() <= BOUND_ENCODE_PEAK)
    say(f"\n  (c) {len(rpts)} random grid points (10 per table) recomputed with the package at {M} states "
        f"({time.perf_counter() - t0:.0f} s): mu {e_mu.max():.1e} relative, sigma^2 {e_s2.max():.1e} relative "
        f"(bound 1e-9), PMF {e_p.max():.2e} of the peak (bound 5e-5)   -> {'pass' if ok else 'FAIL'}")
    checks.append({"id": "M7.recompute", "kind": "recompute", "n": len(rpts), "mu_rel_worst": float(e_mu.max()),
                   "sigma2_rel_worst": float(e_s2.max()), "pmf_err_worst": float(e_p.max()), "pass": ok})

    # ---- M8: the encoding ----
    say("\n" + "=" * 100)
    say("M8. Encoding: the decoded PMF of every shipped file against the float64 PMF it was made from")
    src = ensure_tables(work, None, M, Sg, Bg)       # the export's float64 arrays, from the work directory
    e_peak, e_sum, e_sc, n_p, worst = 0.0, 0.0, 0.0, 0, None
    for e in manifest["tables"]:
        key = (e["td_ns"], e["sigma_t_ns"])
        raw = gzip.decompress((TABLES_DIR / e["file"]).read_bytes())
        d = em.decode_payload(raw, len(Sg), len(Bg), e["n_bins"])
        a, b = encoding_error(src[key]["pmf"], d["codes"], d["pmf_max"])
        if a > e_peak:
            worst = e["file"]
        e_peak, e_sum = max(e_peak, a), max(e_sum, b)
        e_sc = max(e_sc, float(np.abs(d["mu"] / src[key]["mu"] - 1).max()), float(np.abs(d["sigma2"] / src[key]["sigma2"] - 1).max()))
        n_p += len(Sg) * len(Bg)
    ok = bool(e_peak <= BOUND_ENCODE_PEAK and e_sum <= BOUND_ENCODE_SUM and e_sc == 0.0)
    say(f"  {n_p} PMFs in 21 files: largest error {e_peak:.2e} of the peak (bound 5e-5; in {worst}); largest |sum - 1| "
        f"before the renormalisation {e_sum:.2e} (bound 1e-4); mu and sigma^2 stored exactly: {e_sc == 0.0}   "
        f"-> {'pass' if ok else 'FAIL'}")
    checks.append({"id": "M8.encoding", "kind": "encoding", "n": n_p, "pmf_err_worst": e_peak, "sum_err_worst": e_sum,
                   "scalars_exact": bool(e_sc == 0.0), "pass": ok})

    # ---- T5: the lookup reference and the fixtures against the package ----
    say("\n" + "=" * 100)
    say("T5. tools/explorer_model.py and the parity fixtures against the package")
    fx = json.loads(FIXTURES.read_text(encoding="utf-8"))
    diffs, tabs = [], {}
    for c in fx["cases"]:
        diffs += [f"case {c['id']}: {d}" for d in compare_expect(c["expect"], fixture_expect(c, tabs, TABLES_DIR, manifest))]
    fresh = build_fixtures(TABLES_DIR)
    same_inputs = [{k: c[k] for k in c if k != "expect"} for c in fx["cases"]] == \
        [{k: c[k] for k in c if k != "expect"} for c in fresh["cases"]]
    say(f"  {len(fx['cases'])} fixture cases; recomputed from the shipped tables: {len(diffs)} differences beyond 1e-12; "
        f"case list equals a fresh build: {same_inputs}; tables digest matches: {fx['tables_digest'] == tables_digest(manifest['tables'])}")
    e_arr, e_roll, e_poi, n_arr = 0.0, 0, 0.0, 0
    for c in fx["cases"]:
        tbl = tabs[(c["td_ns"], c["sigma_t_ns"])]
        p = ml.SystemParams(tr=T_R, td=float(c["td_ns"]), sigma_t=c["sigma_t_ns"], num_bins=tbl.n_bins)
        want = ml.arrival_pdf(p.bin_centers, p, c["S"], c["B"], c["tau_ns"])
        got = em.arrival_density(tbl.bin_centers, c["sigma_t_ns"], c["S"], c["B"], c["tau_ns"])
        e_arr = max(e_arr, float(np.abs(got / want - 1).max()), float(np.abs(tbl.bin_centers - p.bin_centers).max()))
        pmf = tbl.lookup(c["S"], c["B"])[0]
        e_roll += int(not np.array_equal(em.shift(pmf, c["tau_ns"]),
                                         ml.atlas.shift_pmf(pmf, c["tau_ns"], T_R, tau_ref=TAU_REF)))
        pm, pv = ml.count_stats(p, c["S"], c["B"], c["tau_ns"], c["N"], model="poisson")
        e_poi = max(e_poi, abs(pm / c["expect"]["poisson_mean"] - 1), abs(pv / c["expect"]["poisson_mean"] - 1))
        n_arr += 1
    ok = bool(len(fx["cases"]) >= 300 and not diffs and same_inputs and e_arr <= 1e-12 and e_roll == 0 and e_poi <= 1e-12)
    say(f"  arrival_density against ml.arrival_pdf at the bin centres, all {n_arr} cases: largest relative difference "
        f"{e_arr:.1e} (bound 1e-12)")
    say(f"  shift against mars_lidar.atlas.shift_pmf: {e_roll} of {n_arr} cases differ; "
        f"Poisson mean and variance against ml.count_stats(model='poisson'): {e_poi:.1e} relative   -> {'pass' if ok else 'FAIL'}")
    for d in diffs[:8]:
        say("    " + d)
    checks.append({"id": "T5.fixtures", "kind": "fixtures", "n": len(fx["cases"]), "n_differences": len(diffs),
                   "arrival_rel_worst": e_arr, "shift_mismatches": e_roll, "poisson_rel_worst": e_poi, "pass": ok})

    # ---- record M7, M8 in the manifest's validation block ----
    cal = load_calibration(work)
    out = {"tables_digest": tables_digest(manifest["tables"]), "checks": checks,
           "report": {"verified_utc": utc_now(), "M7_M8_read_from": "the shipped files in demos/data/tables/"}}
    write_json(work / "verify.json", out)
    manifest["validation"] = validation_block(cal, checks, out["report"])
    tmp = work / "manifest.verified.json"
    write_json(tmp, manifest)
    copy_verified(tmp, TABLES_DIR / em.MANIFEST_NAME)
    failed = [c["id"] for c in checks if not c["kind"].startswith("info") and not c["pass"]]
    say("\n" + "=" * 100)
    for c in checks:
        say(f"  {'pass' if c.get('pass') else ('note' if c['kind'].startswith('info') else 'FAIL')}  {c['id']}")
    say(f"\n{'ALL GATED CHECKS PASS' if not failed else 'FAILED: ' + ', '.join(failed)}; the manifest's validation block now holds "
        f"{len(manifest['validation']['checks'])} checks (M1 to M8)")
    return 0 if not failed else 1


# ==========================================================================
# --check: the gate. numpy only; writes nothing
# ==========================================================================
REQUIRED_CHECKS = (
    ["M2.reference_700", "M4.grid", "M4.low_flux_convergence", "M7.reference_700", "M7.atlas", "M7.recompute",
     "M8.encoding", "T5.fixtures"]
    + [f"{a}.{sig_key(s)}" for s in SIGMA_T_NS for a in (
        "M3.convergence", "M3.monte_carlo", "M5.counts.random", "M5.counts.centres", "M5.pmf.random", "M5.pmf.centres",
        "M6.roll_exact", "M6.range")])


def within_limits(c: dict) -> list[str]:
    """Why a recorded validation result is outside its limit (empty when it is inside). The limits live here."""
    k, bad = c.get("kind", ""), []

    def need(cond, text):
        if not cond:
            bad.append(text)

    if k == "counts":
        need(c["mean_rel_worst"] <= T_MEAN_REL, f"mean {c['mean_rel_worst']:.3e} > 0.1 %")
        need(c["var_margin_worst"] <= 1.0, f"variance outside (1 % or 0.02 counts of SD): margin {c['var_margin_worst']:.3f}")
        need(c["n_outside_T"] == 0, f"{c['n_outside_T']} points outside T")
    elif k == "counts_mc":
        need(c["mean_margin_worst"] <= 1.0, f"mean outside max(4 SE, 0.1 %): margin {c['mean_margin_worst']:.3f}")
        need(c["var_margin_worst"] <= 1.0, f"variance outside (6 % or 0.02 counts of SD): margin {c['var_margin_worst']:.3f}")
        need(c["n_outside_T"] == 0, f"{c['n_outside_T']} points outside T")
    elif k == "pmf_interp":
        need(c["pmf_err_worst"] <= T_PMF_MAX, f"timing PMF {c['pmf_err_worst']:.4f} of the peak > 3 %")
        need(c["share_le_1pct"] >= T_PMF_1PCT_SHARE, f"timing PMF within 1 % at only {c['share_le_1pct'] * 100:.1f} % of points")
    elif k == "grid":
        need(c["n_exceptions"] == 0 and c["all_finite_positive"] and c["n"] == c["n_expected"]
             == len(S_GRID) * len(B_GRID) * len(TD_NS) * len(SIGMA_T_NS), "the grid was not computed completely")
    elif k == "roll_exact":
        # Restated by the author on 2026-12-09: the PMF within the eigen-solver's tolerance (1e-8 of the peak),
        # mu within 1e-12. 03-A had 1e-12 on both and measured the PMF side at up to 3.9e-11.
        need(c["pmf_err_worst"] <= BOUND_ROLL_EXACT_PMF,
             f"roll {c['pmf_err_worst']:.2e} of the peak > the eigen-solver's tolerance 1e-8")
        need(c["mu_rel_worst"] <= BOUND_ROLL_EXACT_MU, f"mu {c['mu_rel_worst']:.2e} > 1e-12")
        need(c.get("limit") == BOUND_ROLL_EXACT_PMF and c.get("mu_limit") == BOUND_ROLL_EXACT_MU,
             f"the record's limits ({c.get('limit')!r}, {c.get('mu_limit')!r}) are not the restated 1e-8 and 1e-12")
        need(c.get("shift_equals_package") is True, "the roll is not the package's shift_pmf")
    elif k == "roll_range":
        need(c["pmf_err_at_ends"] <= BOUND_ROLL_RANGE, f"roll at the range ends {c['pmf_err_at_ends']:.2e} > 1e-3")
        need(c["range_ns"] == c["widest_passing_ns"], "the range is not the widest passing one")
    elif k == "recompute":
        need(c["mu_rel_worst"] <= BOUND_RECOMPUTE and c["sigma2_rel_worst"] <= BOUND_RECOMPUTE, "mu or sigma^2 > 1e-9")
        need(c["pmf_err_worst"] <= BOUND_ENCODE_PEAK, f"PMF {c['pmf_err_worst']:.2e} > 5e-5")
    elif k == "encoding":
        need(c["pmf_err_worst"] <= BOUND_ENCODE_PEAK, f"decode error {c['pmf_err_worst']:.2e} of the peak > 5e-5")
        need(c["sum_err_worst"] <= BOUND_ENCODE_SUM, f"|sum - 1| {c['sum_err_worst']:.2e} > 1e-4")
        need(c["scalars_exact"], "mu or sigma^2 not stored exactly")
    elif k == "fixtures":
        need(c["n"] >= 300 and c["n_differences"] == 0 and c["arrival_rel_worst"] <= 1e-12 and c["shift_mismatches"] == 0
             and c["poisson_rel_worst"] <= 1e-12, "the fixtures did not match the package")
    elif not k.startswith("info"):
        bad.append(f"unknown kind {k!r}")
    if not k.startswith("info"):
        need(c.get("pass") is True, "recorded as failed")
    return bad


def restate_m6(args) -> int:
    """Stage 03-B, once: the three M6.roll_exact records of the manifest get the author's restated limits.

    Nothing is measured again and no number changes: each record gets limit 1e-8 (the PMF, of the peak) and
    mu_limit 1e-12, and its verdict is recomputed from its own recorded numbers. Every other byte of the
    manifest stays as it is (the script refuses otherwise). The new manifest is written in the work directory
    outside OneDrive and copied into the repo once, its sha256 checked after the copy.
    """
    import difflib
    mf = TABLES_DIR / em.MANIFEST_NAME
    old = mf.read_text(encoding="utf-8")
    m = json.loads(old)
    if json.dumps(m, indent=1, ensure_ascii=False) + "\n" != old:
        say("FAIL: the manifest does not round-trip through json.dumps(indent=1); refusing to rewrite it")
        return 1
    n = 0
    for k, c in enumerate(m["validation"]["checks"]):
        if c.get("kind") != "roll_exact":
            continue
        new = {}
        for key, val in c.items():
            if key == "limit":
                new["limit"] = BOUND_ROLL_EXACT_PMF
                new["mu_limit"] = BOUND_ROLL_EXACT_MU
            elif key in ("mu_limit",):
                continue
            elif key == "pass":
                new["pass"] = bool(c["pmf_err_worst"] <= BOUND_ROLL_EXACT_PMF and c["mu_rel_worst"] <= BOUND_ROLL_EXACT_MU)
            else:
                new[key] = val
        m["validation"]["checks"][k] = new
        n += 1
        say(f"  {c['id']}: PMF {c['pmf_err_worst']:.3e} of the peak, mu {c['mu_rel_worst']:.2e} -> limits 1e-8 and "
            f"1e-12, pass {new['pass']} (was limit {c['limit']:g}, pass {c['pass']})")
    if n != 3:
        say(f"FAIL: {n} M6.roll_exact records, expected 3")
        return 1
    text = json.dumps(m, indent=1, ensure_ascii=False) + "\n"
    if text == old:
        say("The three records already carry the restated limits; nothing to do.")
        return 0
    diff = [d for d in difflib.unified_diff(old.splitlines(), text.splitlines(), lineterm="", n=0)
            if not d.startswith(("---", "+++", "@@"))]
    allowed = {'    "limit": 1e-12,', '    "limit": 1e-08,', '    "mu_limit": 1e-12,',
               '    "pass": false', '    "pass": true'}
    stray = [d for d in diff if d[1:] not in allowed]
    say(f"  {len(diff)} changed lines in the manifest: " + ", ".join(sorted({d for d in diff})))
    if stray:
        say(f"FAIL: lines outside the three records would change: {stray[:4]}")
        return 1
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    tmp = work / em.MANIFEST_NAME
    tmp.write_text(text, encoding="utf-8")
    sha = copy_verified(tmp, mf)
    say(f"  {mf.relative_to(REPO)} rewritten: sha256 {sha} (checked after the copy)")
    return 0


def check(args) -> int:
    fails: list[str] = []
    n_ok = 0

    def ok(cond, text):
        nonlocal n_ok
        if cond:
            n_ok += 1
        else:
            fails.append(text)
        return cond

    say(f"Explorer tables gate ({SCRIPT} --check): {TABLES_DIR.relative_to(REPO)}/")
    mf = TABLES_DIR / em.MANIFEST_NAME
    if not mf.exists():
        say(f"FAIL: {mf.relative_to(REPO)} is missing")
        return 1
    text = mf.read_text(encoding="utf-8")
    try:
        m = json.loads(text)
    except json.JSONDecodeError as e:
        say(f"FAIL: the manifest is not JSON: {e}")
        return 1

    # the manifest's blocks and fixed lists
    for blk in ("generator", "model", "grids", "lookup", "delay", "tables", "validation"):
        ok(blk in m, f"manifest: no '{blk}' block")
    if fails:
        for f in fails:
            say("FAIL: " + f)
        return 1
    ok(m.get("version") == em.FORMAT_VERSION, "manifest: version is not 2")
    g = m["generator"]
    for key in ("script", "site_commit", "package", "package_version", "package_commit", "python", "numpy", "scipy"):
        ok(isinstance(g.get(key), str) and g[key], f"generator: no '{key}'")
    ok(g.get("script") == SCRIPT and g.get("package") == "mars_lidar", "generator: script or package name changed")
    ok(re.fullmatch(r"[0-9a-f]{40}", str(g.get("site_commit"))) is not None,
       f"generator: site_commit {g.get('site_commit')!r} is not a clean commit")
    ok(re.fullmatch(r"[0-9a-f]{40}", str(g.get("package_commit"))) is not None, "generator: package_commit is not a commit")
    ok(m["model"] == {"t_r_ns": T_R, "tau_ref_ns": TAU_REF, "model_bins": MODEL_BINS, "cutoff": CUTOFF, "rank": RANK},
       f"model block is not the calibrated one: {m['model']}")
    gr = m["grids"]
    ok(gr.get("td_ns") == list(TD_NS), "grids: the dead times are not exactly 15, 30, 45, 60, 75, 90, 105 ns")
    ok(gr.get("sigma_t_ns") == list(SIGMA_T_NS), "grids: the pulse widths are not exactly 0.2, 2, 5 ns")
    S, B = np.array(gr.get("S", []), float), np.array(gr.get("B", []), float)
    ok(len(S) >= 4 and np.all(np.diff(S) > 0), "grids: S is not strictly increasing")
    ok(len(B) >= 4 and np.all(np.diff(B) > 0), "grids: B is not strictly increasing")
    ok(len(S) > 0 and S[0] == 0.0, "grids: S does not start at 0")
    ok(len(B) > 0 and B[0] > 0.0, "grids: B does not start above 0")
    for r in REF_POINTS:
        ok(np.any(np.abs(S - r) < 1e-12) and np.any(np.abs(B - r) < 1e-12), f"grids: the reference point {r} is not a grid point")
    ok(gr.get("S") == list(S_GRID) and gr.get("B") == list(B_GRID), "grids: S or B is not the calibrated grid of this script")
    ok(m["lookup"] == LOOKUP_BLOCK, "lookup block changed")
    ok(m["delay"] == {"step_ns": DELAY_STEP_NS, "range_ns": {f"{k:g}": list(v) for k, v in DELAY_RANGE_NS.items()}},
       "delay block is not the calibrated one")

    # the files
    want = {(td, sig): em.table_filename(td, sig) for sig in SIGMA_T_NS for td in TD_NS}
    ents = {(e.get("td_ns"), e.get("sigma_t_ns")): e for e in m["tables"]}
    ok(len(m["tables"]) == 21 and set(ents) == set(want), "tables: not exactly one entry per (t_d, sigma_t)")
    on_disk = sorted(p.name for p in TABLES_DIR.iterdir())
    ok(on_disk == sorted(list(want.values()) + [em.MANIFEST_NAME]),
       f"{TABLES_DIR.relative_to(REPO)}/ does not hold exactly the 21 tables and the manifest: {on_disk}")
    nS, nB = len(S), len(B)
    total_gz, loaded = 0, {}
    for key, name in want.items():
        e = ents.get(key)
        if e is None:
            continue
        tag = name
        ok(e.get("file") == name, f"{tag}: the manifest names {e.get('file')!r}")
        nb = em.n_bins_for(key[1])
        ok(e.get("n_bins") == nb, f"{tag}: n_bins {e.get('n_bins')} is not {nb}")
        layout, total = em.payload_layout(nS, nB, nb)
        ok(e.get("layout") == layout, f"{tag}: layout (shapes, offsets) does not match the format")
        ok(e.get("bytes_raw") == total, f"{tag}: bytes_raw {e.get('bytes_raw')} is not {total}")
        ok(e.get("bytes_gz", 0) <= (BUDGET_1000 if nb == 1000 else BUDGET_250), f"{tag}: over its byte budget")
        f = TABLES_DIR / name
        if not ok(f.exists(), f"{tag}: file missing"):
            continue
        gz = f.read_bytes()
        total_gz += len(gz)
        ok(len(gz) == e.get("bytes_gz"), f"{tag}: {len(gz)} bytes on disk, the manifest says {e.get('bytes_gz')}")
        ok(em.sha256(gz) == e.get("sha256_gz"), f"{tag}: sha256 of the gzip bytes differs from the manifest")
        try:
            raw = gzip.decompress(gz)
        except Exception as ex:  # truncated or corrupt
            ok(False, f"{tag}: cannot inflate ({type(ex).__name__}: {ex})")
            continue
        ok(len(raw) == e.get("bytes_raw"), f"{tag}: inflates to {len(raw)} bytes, the manifest says {e.get('bytes_raw')}")
        ok(em.sha256(raw) == e.get("sha256_raw"), f"{tag}: sha256 of the inflated payload differs from the manifest")
        if len(raw) != total:
            continue
        d = em.decode_payload(raw, nS, nB, nb)
        p = em.decode_pmf(d["codes"], d["pmf_max"], normalise=False)
        ok(np.all(np.isfinite(d["pmf_max"])) and np.all(d["pmf_max"] > 0) and np.all(d["pmf_max"] <= 1),
           f"{tag}: pmf_max not in (0, 1]")
        ok(np.all(d["codes"].max(axis=-1) == em.U16_MAX), f"{tag}: a PMF's largest code is not 65535")
        ok(np.all(np.isfinite(p)) and p.min() >= 0, f"{tag}: a decoded PMF has a negative or non-finite entry")
        ok(float(np.abs(p.sum(axis=-1) - 1).max()) <= BOUND_ENCODE_SUM,
           f"{tag}: a decoded PMF sums to 1 only within {float(np.abs(p.sum(axis=-1) - 1).max()):.2e}")
        ok(np.all(np.isfinite(d["mu"])) and np.all(d["mu"] > 0), f"{tag}: mu not finite and positive")
        ok(np.all(np.isfinite(d["sigma2"])) and np.all(d["sigma2"] > 0), f"{tag}: sigma2 not finite and positive")
        # count mean never above the Poisson mean, and at most one registration per dead time
        with np.errstate(all="ignore"):
            arriving = (S[:, None] + B[None, :]) / T_R
            ok(np.all(1.0 / d["mu"] <= arriving * (1 + 1e-9)) and np.all(d["mu"] >= key[0] * (1 - 1e-9)),
               f"{tag}: mu is outside its physical range (registration rate above the arrival rate, or mu below t_d)")
        loaded[key] = True
    ok(total_gz <= BUDGET_TOTAL, f"tables: {total_gz} bytes in total, over the budget")

    # the validation block: every required result present and within its limit
    val = m["validation"]
    recs = {c.get("id"): c for c in val.get("checks", [])}
    for cid in REQUIRED_CHECKS:
        if not ok(cid in recs, f"validation: no result for {cid}"):
            continue
    n_val = 0
    for cid, c in recs.items():
        try:
            why = within_limits(c)
        except (KeyError, TypeError) as ex:
            why = [f"malformed record ({type(ex).__name__}: {ex})"]
        n_val += 1
        ok(not why, f"validation {cid}: " + "; ".join(why))
    rep = val.get("report", {})
    ok(rep.get("grids") == {"S": list(S_GRID), "B": list(B_GRID)}, "validation: measured on another (S, B) grid")
    ok(rep.get("M2", {}).get("model_bins") == MODEL_BINS, "validation: measured with another number of model states")

    # the parity fixtures follow from the tables
    n_cases = 0
    if ok(FIXTURES.exists(), f"{FIXTURES.relative_to(REPO)} is missing") and len(loaded) == 21:
        fx = json.loads(FIXTURES.read_text(encoding="utf-8"))
        n_cases = len(fx.get("cases", []))
        ok(n_cases >= 300, f"fixtures: {n_cases} cases, fewer than 300")
        ok(fx.get("tables_digest") == tables_digest(m["tables"]), "fixtures: built from other tables")
        ok(fx.get("model_bins") == MODEL_BINS, "fixtures: another number of model states")
        diffs, tabs = [], {}
        try:
            for c in fx["cases"]:
                diffs += [f"case {c['id']} {d}" for d in compare_expect(c["expect"], fixture_expect(c, tabs, TABLES_DIR, m))]
        except Exception as ex:
            diffs.append(f"cannot recompute ({type(ex).__name__}: {ex})")
        ok(not diffs, f"fixtures: {len(diffs)} values differ from a recomputation with tools/explorer_model.py, "
           f"e.g. {diffs[:2]}")
        ok(len({(c["td_ns"], c["sigma_t_ns"]) for c in fx["cases"]}) == 21, "fixtures: not every table is covered")

    # the package is unreleased: no link to its repository, and codeUrl stays null
    host, host2 = "github" + ".com", "git" + "lab"
    for path in (mf, FIXTURES, HERE / "explorer_model.py", Path(__file__).resolve()):
        if path.exists():
            t = path.read_text(encoding="utf-8")
            ok(host not in t.lower() and host2 not in t.lower(), f"{path.relative_to(REPO)}: names a code host")
    ok("://" not in text, "manifest: contains a URL")
    cfg = SITE_CONFIG.read_text(encoding="utf-8") if SITE_CONFIG.exists() else ""
    ok(re.search(r"^\s*codeUrl\s*:\s*null\s*,", cfg, re.M) is not None, "js/site.config.js: codeUrl is not null")

    if fails:
        for f in fails:
            say("FAIL: " + f)
        say(f"\n{len(fails)} failure(s); {n_ok} checks passed")
        return 1
    say(f"  21 tables + manifest: bytes, sha256 (gzip and inflated), layout, grids, PMFs, mu, sigma^2: ok ({total_gz} bytes)")
    say(f"  validation: {n_val} recorded results, the {len(REQUIRED_CHECKS)} required ones present, all within T and "
        "the other limits")
    say(f"  fixtures: {n_cases} cases reproduced from the tables; no code-host URL; codeUrl is null")
    say(f"PASS: {n_ok} checks")
    return 0


# ==========================================================================
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--calibrate", action="store_true", help="measurements M1 to M6 (needs the package)")
    mode.add_argument("--verify", action="store_true", help="M7 and M8 from the shipped files (needs the package)")
    mode.add_argument("--fixtures", action="store_true", help="write tools/fixtures/explorer_parity.json (numpy only)")
    mode.add_argument("--check", action="store_true", help="the gate: numpy only, writes nothing")
    mode.add_argument("--restate-m6", action="store_true",
                      help="stage 03-B, once: M6's restated limits into the manifest's three roll_exact records")
    ap.add_argument("--mars-repo", help="the mars_lidar checkout (read only)")
    ap.add_argument("--work", default=str(Path(tempfile.gettempdir()) / "mars_explorer_tables"),
                    help="work directory outside OneDrive; caches every computation (default: %(default)s)")
    ap.add_argument("--jobs", type=int, default=2,
                    help="worker processes for the model (default %(default)s; it is memory-bound, more rarely help)")
    ap.add_argument("--jobs-mc", type=int, default=max(1, (os.cpu_count() or 2) - 4),
                    help="worker processes for the Monte Carlo runs (default %(default)s)")
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.fixtures:
        return fixtures(args)
    if args.restate_m6:
        return restate_m6(args)
    if args.calibrate:
        return calibrate(args)
    if args.verify:
        return verify(args)
    return export(args)


if __name__ == "__main__":
    sys.exit(main())
