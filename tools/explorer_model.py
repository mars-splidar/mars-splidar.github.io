#!/usr/bin/env python3
"""The lookup rule of the demo lab's Single-pixel explorer, in plain numpy.

This file is the one definition of two things (WEBSITE_BUILD_STATUS.md 3.8):

  * the table format, version 2: how a file in demos/data/tables/ is laid
    out, encoded and decoded;
  * the lookup rule: how the page turns (t_d, sigma_t, S, B, N, tau) into a
    registration-time distribution and the count statistics.

The page's JavaScript mirrors this file and is tested against
tools/fixtures/explorer_parity.json, which tools/export_explorer_tables.py
builds from it. The calibration (--calibrate), the verification (--verify)
and the gate (--check) of that script all call the functions below, so no
second copy of the rule exists.

It needs numpy only. It does not import the model: the tables were computed
with the package `mars_lidar` by tools/export_explorer_tables.py.

Units: times in ns. S and B are the expected signal and background photons
arriving per laser cycle. A PMF is a probability per timing bin and sums to 1;
a density is per ns, pmf / bin_width. Bin i covers [i, i + 1) * bin_width and
is timed at its centre.

    import explorer_model as em
    t = em.load_table(75, 2)                    # one sensor configuration
    pmf, mu, sigma2 = t.lookup(2.2, 8.2)        # at the reference delay, 50 ns
    pmf_tau = em.shift(pmf, 62.0)               # the delay only rolls the PMF
    mean, var = em.count_stats(mu, sigma2, 1000)
    arriving = em.arrival_density(t.bin_centers, 2, 2.2, 8.2, 62.0)
"""
from __future__ import annotations

import gzip
import hashlib
import json
import math
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
TABLES_DIR = REPO / "demos" / "data" / "tables"
MANIFEST_NAME = "manifest.json"
FORMAT_VERSION = 2

T_R_NS = 100.0        # laser period
TAU_REF_NS = 50.0     # the delay every stored PMF was computed at
U16_MAX = 65535

# (name, dtype) of the payload's sections, in file order
SECTIONS = (("pmf", "<u2"), ("pmf_max", "<f8"), ("mu", "<f8"), ("sigma2", "<f8"))
DTYPE_NAMES = {"<u2": "uint16", "<f8": "float64"}


# --------------------------------------------------------------------------
# the table format
# --------------------------------------------------------------------------
def table_filename(td_ns: float, sigma_t_ns: float) -> str:
    """td075_sig2p0.bin.gz for t_d = 75 ns, sigma_t = 2 ns."""
    return f"td{int(round(td_ns)):03d}_sig{sigma_t_ns:.1f}".replace(".", "p") + ".bin.gz"


def n_bins_for(sigma_t_ns: float) -> int:
    """Stored timing bins: 1000 (0.1 ns) for the 0.2 ns pulse, 250 (0.4 ns) otherwise."""
    return 1000 if sigma_t_ns < 1.0 else 250


def payload_layout(nS: int, nB: int, n_bins: int) -> tuple[list[dict], int]:
    """The sections of an inflated table and its total size in bytes.

    Little-endian, C order, each section starting at a multiple of 8 bytes.
    """
    shapes = {"pmf": (nS, nB, n_bins), "pmf_max": (nS, nB), "mu": (nS, nB), "sigma2": (nS, nB)}
    out, off = [], 0
    for name, dt in SECTIONS:
        off = (off + 7) // 8 * 8
        out.append({"name": name, "dtype": DTYPE_NAMES[dt], "shape": list(shapes[name]), "offset": off})
        off += int(np.prod(shapes[name])) * np.dtype(dt).itemsize
    return out, off


def encode_pmf(pmf: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """float64 PMFs [..., n_bins] -> (uint16 codes, p_max [...]).

    x = 65535 * sqrt(p / p_max). The square root spends the 16 bits on the low
    bins, where a linear code would lose the background level. Each code is
    the floor or the ceiling of x, whichever keeps the running sum of the
    decoded values closest to the running sum of p along the bin axis. Plain
    rounding gives a flat background the same code in every bin, so its
    rounding error adds up (1.1e-4 of the sum on one 1000-bin table); this
    choice keeps the decoded sum within 2e-6 of 1. A bin whose x is a whole
    number (an empty bin, the peak) keeps it. Any code is within one step of
    x, so a decoded bin is within 3.1e-5 of the peak of p.
    """
    pmf = np.asarray(pmf, dtype=np.float64)
    if not np.all(np.isfinite(pmf)) or pmf.min() < 0:
        raise ValueError("encode_pmf needs finite, non-negative PMFs")
    p_max = pmf.max(axis=-1)
    x = U16_MAX * np.sqrt(pmf / p_max[..., None])
    lo = np.floor(x)
    hi = np.where(lo == x, lo, np.minimum(lo + 1.0, float(U16_MAX)))
    codes = np.empty(pmf.shape, dtype="<u2")
    carry = np.zeros(pmf.shape[:-1])                    # decoded minus true, summed over the bins so far
    for k in range(pmf.shape[-1]):
        d_lo = p_max * (lo[..., k] / U16_MAX) ** 2 - pmf[..., k]
        d_hi = p_max * (hi[..., k] / U16_MAX) ** 2 - pmf[..., k]
        up = np.abs(carry + d_hi) < np.abs(carry + d_lo)
        codes[..., k] = np.where(up, hi[..., k], lo[..., k])
        carry = carry + np.where(up, d_hi, d_lo)
    return codes, p_max


def decode_pmf(codes: np.ndarray, p_max: np.ndarray, *, normalise: bool = True) -> np.ndarray:
    """p = p_max * (code / 65535)^2, then divided by its sum (the page does both)."""
    p = np.asarray(p_max, dtype=np.float64)[..., None] * (codes.astype(np.float64) / U16_MAX) ** 2
    if normalise:
        p = p / p.sum(axis=-1, keepdims=True)
    return p


def encode_payload(pmf: np.ndarray, mu: np.ndarray, sigma2: np.ndarray) -> bytes:
    """The inflated bytes of one table from float64 arrays [nS, nB, n_bins], [nS, nB], [nS, nB]."""
    nS, nB, n_bins = pmf.shape
    layout, total = payload_layout(nS, nB, n_bins)
    codes, p_max = encode_pmf(pmf)
    arrays = {"pmf": codes, "pmf_max": p_max, "mu": mu, "sigma2": sigma2}
    buf = bytearray(total)
    for (name, dt), sec in zip(SECTIONS, layout):
        a = np.ascontiguousarray(np.asarray(arrays[name]).astype(dt))
        if list(a.shape) != sec["shape"]:
            raise ValueError(f"{name}: shape {a.shape}, expected {sec['shape']}")
        buf[sec["offset"]:sec["offset"] + a.nbytes] = a.tobytes()
    return bytes(buf)


def decode_payload(raw: bytes, nS: int, nB: int, n_bins: int) -> dict:
    """Inflated bytes -> {'codes', 'pmf_max', 'mu', 'sigma2'} (no normalisation here)."""
    layout, total = payload_layout(nS, nB, n_bins)
    if len(raw) != total:
        raise ValueError(f"payload is {len(raw)} bytes, the layout needs {total}")
    out = {}
    for (name, dt), sec in zip(SECTIONS, layout):
        n = int(np.prod(sec["shape"]))
        a = np.frombuffer(raw, dtype=dt, count=n, offset=sec["offset"]).reshape(sec["shape"])
        out["codes" if name == "pmf" else name] = a
    return out


def gzip_bytes(raw: bytes) -> bytes:
    """gzip level 9 with mtime 0, as tools/build_slicer_data.py writes its files."""
    return gzip.compress(raw, compresslevel=9, mtime=0)


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# --------------------------------------------------------------------------
# the lookup rule
# --------------------------------------------------------------------------
def cell(grid: np.ndarray, x: float) -> tuple[int, float]:
    """The cell grid[i] <= x <= grid[i + 1] and the fraction u of the way across it."""
    n = len(grid)
    i = int(np.searchsorted(grid, x, side="right")) - 1
    i = min(max(i, 0), n - 2)
    return i, (x - grid[i]) / (grid[i + 1] - grid[i])


def lagrange4(grid: np.ndarray, x: float, i: int) -> tuple[int, np.ndarray]:
    """First node a and the four Lagrange weights of the nodes a .. a + 3 around cell i.

    a = clamp(i - 1, 0, n - 4); w_k = prod over m != k of (x - g_m) / (g_k - g_m),
    m ascending.
    """
    n = len(grid)
    a = min(max(i - 1, 0), n - 4)
    w = np.empty(4)
    for k in range(4):
        v = 1.0
        for m in range(4):
            if m != k:
                v *= (x - grid[a + m]) / (grid[a + k] - grid[a + m])
        w[k] = v
    return a, w


class Table:
    """One sensor configuration (t_d, sigma_t): PMFs and count parameters on an (S, B) grid."""

    def __init__(self, td_ns, sigma_t_ns, S_grid, B_grid, pmf, mu, sigma2, *,
                 t_r_ns=T_R_NS, tau_ref_ns=TAU_REF_NS, delay_range_ns=None, model_bins=None):
        self.td_ns = float(td_ns)
        self.sigma_t_ns = float(sigma_t_ns)
        self.S = np.asarray(S_grid, dtype=np.float64)
        self.B = np.asarray(B_grid, dtype=np.float64)
        self.pmf = np.asarray(pmf, dtype=np.float64)        # [nS, nB, n_bins], each sums to 1
        self.mu = np.asarray(mu, dtype=np.float64)          # [nS, nB], ns
        self.sigma2 = np.asarray(sigma2, dtype=np.float64)  # [nS, nB], ns^2
        self.t_r_ns = float(t_r_ns)
        self.tau_ref_ns = float(tau_ref_ns)
        self.delay_range_ns = delay_range_ns
        self.model_bins = model_bins
        self.n_bins = self.pmf.shape[-1]
        self.bin_width = self.t_r_ns / self.n_bins
        self.bin_centers = (np.arange(self.n_bins) + 0.5) * self.bin_width
        if self.pmf.shape != (len(self.S), len(self.B), self.n_bins) \
                or self.mu.shape != self.pmf.shape[:2] or self.sigma2.shape != self.pmf.shape[:2]:
            raise ValueError("table arrays do not match the grids")
        # what the count statistics are interpolated in
        self.rate = 1.0 / self.mu                           # r = 1 / mu
        self.log_cv2 = np.log(self.sigma2 / self.mu ** 2)   # l = ln(sigma^2 / mu^2)

    @classmethod
    def from_payload(cls, raw: bytes, td_ns, sigma_t_ns, S_grid, B_grid, n_bins, **kw) -> "Table":
        d = decode_payload(raw, len(S_grid), len(B_grid), n_bins)
        return cls(td_ns, sigma_t_ns, S_grid, B_grid, decode_pmf(d["codes"], d["pmf_max"]),
                   d["mu"], d["sigma2"], **kw)

    def in_range(self, S: float, B: float) -> bool:
        return bool(self.S[0] <= S <= self.S[-1] and self.B[0] <= B <= self.B[-1])

    def lookup(self, S: float, B: float, *, clamp: bool = False) -> tuple[np.ndarray, float, float]:
        """(pmf, mu, sigma2) at the reference delay.

        The timing PMF is the mix of the cell's four corner PMFs with the
        bilinear weights, each multiplied by its corner's rate 1/mu, and
        normalised: bilinear in the registrations per bin and ns, pmf / mu.
        That quantity is close to linear in S and B (without dead time it is
        S * pulse + B / t_r exactly); the PMF itself is not, near S = B = 0.
        r = 1/mu and l = ln(sigma^2/mu^2) are each interpolated with the
        tensor product of 4-node Lagrange polynomials; then mu = 1/r and
        sigma^2 = e^l / r^2.

        Outside the grid the explorer offers nothing, so this raises
        ValueError. clamp=True takes the nearest edge instead (the Scene
        simulator's rule).
        """
        S, B = float(S), float(B)
        if not self.in_range(S, B):
            if not clamp:
                raise ValueError(f"(S, B) = ({S}, {B}) is outside the table "
                                 f"[{self.S[0]}, {self.S[-1]}] x [{self.B[0]}, {self.B[-1]}]")
            S = min(max(S, self.S[0]), self.S[-1])
            B = min(max(B, self.B[0]), self.B[-1])
        i, u = cell(self.S, S)
        j, v = cell(self.B, B)
        p, q = self.pmf, self.rate
        w00, w10 = ((1 - u) * (1 - v)) * q[i, j], (u * (1 - v)) * q[i + 1, j]
        w01, w11 = ((1 - u) * v) * q[i, j + 1], (u * v) * q[i + 1, j + 1]
        pmf = (w00 * p[i, j] + w10 * p[i + 1, j] + w01 * p[i, j + 1] + w11 * p[i + 1, j + 1]) \
            / (w00 + w10 + w01 + w11)
        a, wS = lagrange4(self.S, S, i)
        b, wB = lagrange4(self.B, B, j)
        r = float(wS @ self.rate[a:a + 4, b:b + 4] @ wB)
        ell = float(wS @ self.log_cv2[a:a + 4, b:b + 4] @ wB)
        return pmf, 1.0 / r, math.exp(ell) / (r * r)


def shift(pmf: np.ndarray, tau_ns: float, *, tau_ref_ns: float = TAU_REF_NS,
          t_r_ns: float = T_R_NS) -> np.ndarray:
    """The PMF at delay tau: the stored one rolled by rint((tau - 50) / bin_width) bins.

    A delay change never touches mu, sigma^2, the count mean or its variance.
    """
    n = pmf.shape[-1]
    return np.roll(pmf, shift_bins(tau_ns, n, tau_ref_ns=tau_ref_ns, t_r_ns=t_r_ns), axis=-1)


def shift_bins(tau_ns: float, n_bins: int, *, tau_ref_ns: float = TAU_REF_NS,
               t_r_ns: float = T_R_NS) -> int:
    return int(np.rint((tau_ns - tau_ref_ns) / (t_r_ns / n_bins)))


def count_stats(mu: float, sigma2: float, N: float, *, t_r_ns: float = T_R_NS) -> tuple[float, float]:
    """Mean and variance of the number of registrations in N laser cycles.

    mean = N t_r / mu, var = N t_r sigma^2 / mu^3 (the count law, T = N t_r).
    """
    T = N * t_r_ns
    return T / mu, T * sigma2 / mu ** 3


def poisson_stats(S: float, B: float, N: float) -> tuple[float, float]:
    """Without dead time every arriving photon is registered: mean = var = N (S + B)."""
    m = N * (S + B)
    return m, m


def arrival_density(t, sigma_t_ns: float, S: float, B: float, tau_ns: float, *,
                    t_r_ns: float = T_R_NS) -> np.ndarray:
    """Density (per ns) of the arrival time of a photon, without dead time.

    (S * Normal(t; tau, sigma_t) + B / t_r) / (S + B). The pulse is not
    wrapped around the period.
    """
    t = np.asarray(t, dtype=np.float64)
    z = (t - tau_ns) / sigma_t_ns
    gauss = np.exp(-0.5 * z * z) / (sigma_t_ns * math.sqrt(2.0 * math.pi))
    return (S * gauss + B / t_r_ns) / (S + B)


# --------------------------------------------------------------------------
# reading the shipped files
# --------------------------------------------------------------------------
def load_manifest(tables_dir: Path | str = TABLES_DIR) -> dict:
    return json.loads((Path(tables_dir) / MANIFEST_NAME).read_text(encoding="utf-8"))


def manifest_entry(manifest: dict, td_ns: float, sigma_t_ns: float) -> dict:
    for e in manifest["tables"]:
        if abs(e["td_ns"] - td_ns) < 1e-9 and abs(e["sigma_t_ns"] - sigma_t_ns) < 1e-9:
            return e
    raise KeyError(f"no table for t_d = {td_ns} ns, sigma_t = {sigma_t_ns} ns")


def delay_range(manifest: dict, sigma_t_ns: float) -> tuple[float, float]:
    lo, hi = manifest["delay"]["range_ns"][f"{sigma_t_ns:g}"]
    return float(lo), float(hi)


def load_table(td_ns: float, sigma_t_ns: float, tables_dir: Path | str = TABLES_DIR, *,
               manifest: dict | None = None, verify: bool = True) -> Table:
    """Read one table as the page does: fetch, inflate, decode, normalise.

    verify=True also checks the byte counts and sha256 the manifest records.
    """
    tables_dir = Path(tables_dir)
    manifest = manifest or load_manifest(tables_dir)
    e = manifest_entry(manifest, td_ns, sigma_t_ns)
    gz = (tables_dir / e["file"]).read_bytes()
    raw = gzip.decompress(gz)
    if verify:
        if len(gz) != e["bytes_gz"] or sha256(gz) != e["sha256_gz"]:
            raise ValueError(f"{e['file']}: gzip bytes do not match the manifest")
        if len(raw) != e["bytes_raw"] or sha256(raw) != e["sha256_raw"]:
            raise ValueError(f"{e['file']}: inflated payload does not match the manifest")
    g = manifest["grids"]
    return Table.from_payload(raw, e["td_ns"], e["sigma_t_ns"], g["S"], g["B"], e["n_bins"],
                              t_r_ns=manifest["model"]["t_r_ns"],
                              tau_ref_ns=manifest["model"]["tau_ref_ns"],
                              delay_range_ns=delay_range(manifest, e["sigma_t_ns"]),
                              model_bins=manifest["model"]["model_bins"])


_CACHE: dict = {}


def lookup(td_ns: float, sigma_t_ns: float, S: float, B: float, *,
           tables_dir: Path | str = TABLES_DIR) -> tuple[np.ndarray, float, float]:
    """(pmf, mu, sigma2) at the reference delay from the shipped table of (t_d, sigma_t)."""
    key = (str(tables_dir), float(td_ns), float(sigma_t_ns))
    if key not in _CACHE:
        _CACHE[key] = load_table(td_ns, sigma_t_ns, tables_dir)
    return _CACHE[key].lookup(S, B)


# --------------------------------------------------------------------------
# one explorer state, as the parity fixtures record it
# --------------------------------------------------------------------------
def curve_summary(density: np.ndarray, bin_centers: np.ndarray, bin_width: float) -> dict:
    """Four numbers that pin a drawn curve: its maximum, where it is, its energy, its centre.

    max           largest density (per ns)
    max_bin       index of the first bin that holds it
    max_unique    False when another bin is within 1e-9 (relative) of the
                  maximum; then max_bin is not a stable number to compare
    sum_sq        sum of the squared densities
    first_moment  sum of bin_centre * density * bin_width (ns)
    """
    k = int(np.argmax(density))
    top = float(density[k])
    others = np.delete(density, k)
    return {
        "max": top,
        "max_bin": k,
        "max_unique": bool(others.size == 0 or others.max() < top * (1.0 - 1e-9)),
        "sum_sq": float(np.sum(density * density)),
        "first_moment": float(np.sum(bin_centers * density) * bin_width),
    }


def explorer_state(table: Table, S: float, B: float, N: float, tau_ns: float) -> dict:
    """Everything the page shows for one setting, from one table."""
    pmf, mu, sigma2 = table.lookup(S, B)
    mean, var = count_stats(mu, sigma2, N, t_r_ns=table.t_r_ns)
    registered = shift(pmf, tau_ns, tau_ref_ns=table.tau_ref_ns, t_r_ns=table.t_r_ns) / table.bin_width
    arriving = arrival_density(table.bin_centers, table.sigma_t_ns, S, B, tau_ns, t_r_ns=table.t_r_ns)
    return {
        "mu": mu, "sigma2": sigma2, "mean": mean, "var": var,
        "poisson_mean": poisson_stats(S, B, N)[0],
        "shift_bins": shift_bins(tau_ns, table.n_bins, tau_ref_ns=table.tau_ref_ns, t_r_ns=table.t_r_ns),
        "registered": curve_summary(registered, table.bin_centers, table.bin_width),
        "arrival": curve_summary(arriving, table.bin_centers, table.bin_width),
    }


if __name__ == "__main__":
    m = load_manifest()
    print(f"{len(m['tables'])} tables, {m['model']['model_bins']} model states, "
          f"S {m['grids']['S'][0]}..{m['grids']['S'][-1]} ({len(m['grids']['S'])}), "
          f"B {m['grids']['B'][0]}..{m['grids']['B'][-1]} ({len(m['grids']['B'])})")
    tb = load_table(75, 2)
    for S, B in ((2.2, 8.2), (9.2, 0.2), (8.2, 8.2), (0.2, 0.2)):
        st = explorer_state(tb, S, B, 1000, 50.0)
        print(f"t_d 75, sigma_t 2, S {S}, B {B}, N 1000: mean {st['mean']:.2f}, var {st['var']:.3f}, "
              f"Poisson {st['poisson_mean']:.0f}")
