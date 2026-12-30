# mars-splidar.github.io

Project page for **MaRS — Markov-Renewal Single-Photon LiDAR Simulator**
(ECCV 2026, Malmö, Sweden).

Weijian Zhang · Prateek Chennuri · Hashan K. Weerasooriya · Bole Ma ·
Stanley H. Chan — Elmore Family School of Electrical and Computer Engineering,
Purdue University.

## What this is and where it deploys

A static, dependency-free site: plain HTML, one CSS file, a handful of small
vanilla-JS modules. No build step, no framework, no bundler.

- **Deploys to:** GitHub Pages at <https://mars-splidar.github.io/>, from the
  `main` branch of `git@github.com:mars-splidar/mars-splidar.github.io.git`.
- `.nojekyll` is present so Pages skips Jekyll — that both speeds up deploys
  and stops it silently dropping any path beginning with `_`.
- No `CNAME`: the site lives on the default `github.io` domain. Do not add one.

Three pages (v2, `v2.0`, 2026-10-23; one 960 px column since `v2.1`, 2026-10-27;
demo first since `v2.2`, 2026-10-29; the results at SBR 0.6 and SBR 1.0
since `v2.3`, 2026-10-30; independent sliders and the Ablation's originals and
zoom rows since `v2.4`, 2026-10-31; the demo lab, linked from `/`, since
`v3.0`, 2026-12-17; its phone hotfix `v3.0.1`, 2026-12-23; the Scene
simulator since `v3.1`, 2026-12-29; depth from one image in it since `v3.2`,
2026-12-30):

| Path | What it is |
|---|---|
| `index.html` | The lean main page, demo first (v2.2, v2.3, v2.4): the compact hero with the teaser, the cube slicer with preset notes, *In short* with the paper's Fig. 1 top half and its caption, then Accuracy, Efficiency (an animated schematic), Downstream (Poisson- vs MaRS-trained, SBR 0.6 and SBR 1.0, two independent sliders) and the count-model ablation (two-panel chart, then per SBR a row of originals and a row of 2× zooms), the film inline, Go deeper, BibTeX |
| `details/index.html` | Method and full results: v1's seven technical bands, moved verbatim |
| `demos/index.html` | The demo lab (stage 03-B; live since `v3.0`): the *Single-pixel explorer*, live on the exported lookup tables, and the *Scene simulator* (stage SS-B; since `v3.1`), which samples the histogram cube of an uploaded or example scene in the browser. `/` links to it in three places (nav pill, the Accuracy module's line, Go deeper); `/details/` does not |

**v2.3 in one paragraph (live 2026-10-30, tag `v2.3`).** The teaser keeps
only its guide (two lines at ≥ 900 px). The slicer presets carry hints (*Try
a pixel* / *or a moment*), set Pool to 3 × 3, and show one note per preset
whose claims `build_slicer_data.py --check` tests on the data. *In short* is
now the Fig. 1 card with a new caption, then the paragraph. The paper's
results appear at SBR 0.6 and SBR 1.0, the two SBRs of its main results
table (the supplement adds reflectivity at SBR 5.0 and 10.0, not shown):
`tools/build_result_tiles.py` builds
20 native 200 px tiles from the paper's own sources (depth from the `.npz`
maps with one viridis mapping per scene, reflectivity cropped losslessly from
the Fig. 7 image) with a provenance file, and its `--check` is the tenth
gate. Downstream shows SBR 0.6 (library) and SBR 1.0 (kitchen) with linked
sliders (independent since v2.4-A). The Ablation has a new lead, *The MaRS count model gives the best
results on gold-standard data at both SBR levels*, which `audit_claims.py`
checks on all four test numbers, a two-panel chart and InvProp-style zoom
rows (a draggable window on the ground truth, three panes at 2×). Budgets:
609/609 prose words, 8/9 media.

**v2.4 in one paragraph (2026-10-31, tag `v2.4`; built by v2.4-A, reviewed
and merged by v2.4-B).** Guide §0.9, the author's final changes. The two Downstream sliders move independently, and
the note *Values are test-set averages.* sits under the module. The
Ablation's image captions are names only (the chart keeps the values), and
its footnote ends with the same sentence. Each SBR block of the Ablation is a
row of the four originals (only the ground truth carries the draggable
window), the label *2× zoom of the box*, then a row of the four 2× zooms (the
ground truth's included) under them; on phones each method is one row,
original | zoom. Each tile is fetched once. Budgets: 605/605 prose words,
8/9 media.

**v3.0 in one paragraph (2026-12-17, tag `v3.0`; built by 03-A and 03-B,
reviewed and merged by 03-C).** Guide §0.10: the demo lab is live. `/demos/`
holds the *Single-pixel explorer*, which draws the registered timing
distribution and the count distribution of one SPAD pixel from 21 lookup
tables (one per dead time and pulse width, fetched one at a time), and the
*Scene simulator*, coming soon. `/` links to it from the nav, the Accuracy
module and *Go deeper*; `/details/` is unchanged. Twelve gates.

**v3.0.1 in one paragraph (2026-12-23, tag `v3.0.1`; stage 03-D).** Two
fixes to `/demos/` on phones, no number changed. (R9) Where the control dock
will be, the five control blocks are no longer shown in the page before
`explorer.js` has moved them into the dock (`demos/css/explorer.css`, under
the dock's own media query and `scripting: enabled`), and the two segment
rows keep their height until the script fills them: the page no longer jumps
330 px when the script arrives after the first paint. With scripts off the
page is as in `v3.0`. (R1) When the dashed *Poisson: … →* box would sit over
the MaRS count curve, the count plot's top is raised just enough that the
curve stays 4 px below the box (`drawCount` in `demos/js/explorer.js`);
elsewhere the top stays at 1.12 × the peak, and at 1280 px nothing changes.

**v3.1 in one paragraph (2026-12-29, tag `v3.1`; built by SS-A and SS-B,
reviewed and merged by SS-C).** Guide §0.10: the *Scene simulator* is live as
`#demo-1` of `/demos/`. A visitor uploads an image and its depth map, or picks
one of four Middlebury examples, sets the sensor, and looks into the histogram
cube MaRS samples in Web Workers: a time slice that sweeps through the laser
period and the histogram of a chosen pixel. The same tables as the explorer's;
an upload is sent nowhere. SS-C changed three things: an example that does not
load says *name did not load. Reload the page to try again.*; the read-out for
screen readers (`#ss-live-read`) is empty while a table loads or after one has
failed; and below 360 px the examples' names are 12 px, so that *Reindeer*
stays inside its button. The explorer, `/` and `/details/` are as in `v3.0.1`.
Fourteen gates.

**v3.2 in one paragraph (2026-12-30, tag `v3.2`; built by SS-D2 and SS-D3,
reviewed and merged by SS-D4).** Guide §0.10, *`v3.2`, stage SS-D*: *depth
from one image*. In the Scene simulator a visitor with an image and no depth
map can press *Estimate depth from the image*. Depth Anything V2 Small, a
model that is not part of MaRS, runs in the browser, and its estimate gives
the scene its depth. Until an image comes without a depth map, `/demos/`
requests what it requested in `v3.1`. SS-D4 changed four things: on phones the
folded row of step 1 gives an estimate's name a row of its own; the depth
picture's `figcaption` is the last child of its `figure` again; the head of
`depth.js` says who loads it; and the drop area's text says that an image
alone is enough (the author's text). The explorer, `/` and `/details/` are as
in `v3.1`. Fifteen gates.

**v2.2 in one paragraph (live 2026-10-29, tag `v2.2`).** `/` now leads with
the demos: a compact hero whose teaser and labels fit the first 1280 x 800
screen, the cube slicer, and a mint *In short* band with the paper's Fig. 1
top half (its question removed from the vector PDF). Three result modules
follow: Accuracy (*The first analytic photon-count distribution under dead
time*, with Demo 2), Efficiency (`js/mars-efficiency.js`: the gold standard's
per-photon loop beside MaRS's lookup, shift and sample; no clock and no
runtime number), and Downstream (slider and ground truth at one size, test-set
chips, *Hold to see ground truth* on phones) with the count-model ablation
(`js/mars-ablation.js`). The four gains strip is gone. `/` has no em dash,
en dash or semicolon outside code. Budgets: 598/598 prose words, 8/9 media.

## Source assets live outside this repo and are never modified

Everything in `assets/` is **generated** from the project folder:

```
/home/weijianz399/OneDrive/MaRS_presentations/
```

That folder is **read-only input**. `tools/build_web_assets.py` only ever reads
from it.

- Canonical poster-graphic directory: `poster&slides/assets/`.
- **`poster&slides/MaRS_poster_v2_bundle/` is a stale duplicate. Never read
  from it.** It is missing several files and three of its graphics are older
  than the live ones.

## How to regenerate the web assets

```bash
python tools/build_web_assets.py
```

Prints a source → output table (source px, output px, output bytes) and exits
non-zero if a source asset is missing. Idempotent — a second run reuses
everything that is already current.

Useful flags while iterating:

```bash
python tools/build_web_assets.py --skip-pdf --skip-video
```

`--skip-pdf` reuses the existing downsampled poster (the ghostscript pass is
the slow step); `--skip-video` reuses the existing copy of the 24 MB overview
video; `--force` rebuilds everything.

Requires **Pillow**, and **ghostscript** (`gs`) for the poster downsample. If
`gs` is missing, the script says so and writes no `mars_poster_web.pdf` — point
the Poster button at `mars_poster_full.pdf` and label its size in the button
rather than shipping a 16 MB file behind an unlabelled link.

## How to run the claim audit

```bash
python tools/audit_claims.py
```

Standard library only. Walks every `.html` file and mechanises the project's
claim-hygiene non-negotiables (`WEBSITE_BUILD_STATUS.md` §4 items 1–5 and 11)
plus a canonical-number check against `PROJECT_BRIEF.md` §3.4. Reports every
failure as `file:line` and exits non-zero if there are any.

Two escape hatches, both documented at the top of the script:

- `SANCTIONED_ROUNDINGS` — rounded forms of canonical numbers that approved
  copy genuinely uses (for example the demo lab's "MaRS 1.01 s vs. gold
  standard 40.8 s"). Add to it only for copy that has actually been approved,
  and record why.
- `TITLE_CONTEXTS` — strings containing "Simulator" that must not count as the
  "simulat" half of the 85 ns / 75 ns conflation check, since the paper's own
  title ends in "Simulator".

`--quiet` skips the coverage report and prints failures only.

Since stage 07 the site has **two public pages**, `/` and `/details/`, and the
audit says so: both must exist, neither may link to `/demos/`, 85 ns and
75 ns may not share a band on `/details/`, the gain order is read from the
gains strip on `/`, and "exactly one `.mars-eq`" counts across both.

Since v2.2-D non-negotiable #1's phrase must be **contiguous** on `/`: every
"one table per sensor configuration" is followed at once by ", reused for
every pixel and depth", in visible text and in alt / aria / meta strings, and
the Efficiency module carries it in both schematics and in its screen-reader
note. The old split form ("… configuration is 105 MB instead of 108 GB,
reused for …") fails.

### The two v2 gates (stage 07)

```bash
python tools/page_budget.py          # the main page's budgets, guide 0.1 / 0.6 / 0.7
python tools/details_move_diff.py    # /details/ vs v1.0-launch, band by band
```

`page_budget.py` measures `/` against `MARS_WEBSITE_BUILD_GUIDE.md` §0.1, with
§0.7's limits since v2.2-A — visible words ≤ 605 since v2.4-A, re-pinned at
the measured total after guide §0.9 (the two "Values are test-set averages."
notes +8, the six Ablation caption values −12; the label "2× zoom of the box"
is `.mars-ui`); 609 from v2.3-C, re-pinned at
the measured total after guide §0.8's Ablation with SBR 1.0 and the zoom rows
(the footnote's last sentence −9, the old tile captions −23, two zoom-row
headers +4, two "Ground truth drag the box" captions +10 and six count-model
captions +28; the lead swapped one 15-word sentence for another); 599 from
v2.3-B, re-pinned at the measured total after guide §0.8's two-scene Downstream (the note under the
module −17, the old image chips −8, the two SBR headers, two "Ground truth"
captions and four slider captions +20); 604 from v2.3-A, re-pinned at
the measured total after guide §0.8's copy (the teaser tagline removed −8, the
new Fig. 1 caption +14); 598 from v2.2-D, re-pinned after the author's copy
changes (the slicer eyebrow +3, the BibTeX "Provisional entry" note removed
−5); 600 from v2.2-P, re-pinned when
Demo 2's 12 chart words became schematic text (612 from v2.2-C, pinned at that stage's measured total by the author; 520 from
v2.2-A, 420 from v2.1-A, 350 before), at most nine media slots above BibTeX (six from v2.1-A, exactly four
before), zero switch bars, zero
display equations, and each demo's title and single sentence — and exits
non-zero on a breach. Its docstring defines exactly what counts as a word and
as a media item. Since v2.1-C it counts PROSE only: text inside a `.mars-ui`
element (control labels, legends, axis text) is reported
separately as "UI words" and is not held against the 420; it also checks the
cube slicer's title, guiding text and media slot. Since v2.2-B text inside a
`.mars-schematic` element (the Efficiency diagram's SVG labels) is reported
the same way, once per SVG, and `#demo-efficiency` may hold its three-sentence,
38-word lead (the limit is pinned at that approved length). Since v2.2-C
`#demo-downstream` may hold three sentences and `#demo-ablation` two (the
stage doc's verbatim leads). Since v2.2-P Demo 2's two charts sit in
`.mars-schematic` wrappers too, so their words are reported, not counted. `details_move_diff.py` extracts each of the seven bands,
banner comment included, from `git show v1.0-launch:index.html` and from
`details/index.html`, undoes the `../` path prefix and diffs them; the only
allowed difference is the Simulator card's demo-lab link.

### The Demo 2 graphic (stage 09)

```bash
python tools/build_demo_count.py            # needs the Dead_time env
python tools/build_demo_count.py --check    # writes nothing; the gate form
```

Regenerates `assets/img/demo_count.svg` from the repo's stored count results
(through `video/data.py::count_distributions()`, at S = B = 8.2,
t_d = 75 ns) and splices the same SVG into `index.html` between the
`demo_count:start` / `demo_count:end` markers, so never edit it by hand.
It prints the operating point, the realization count and every model's
stored vs plotted mean and variance, asserts that no `<text>` node or the
`aria-label` carries a digit, and exits non-zero on any mismatch or, with
`--check`, on drift between the script, the file and the inline copy.
Since v2.2-P it also draws the phone chart (`assets/img/demo_count_phone.svg`,
340 x 240 units, spliced between the `demo_count_phone:` markers, shown at
≤ 600 px) from the same arrays and runs the same text checks on it; the
desktop SVG is unchanged, byte for byte.

### The cube slicer (stage v2.1-C)

```bash
python3 tools/build_slicer_data.py            # numpy only; writes assets/data/slicer/
python3 tools/build_slicer_data.py --check    # writes nothing; the gate form
python3 tools/build_slicer_placeholder.py     # Playwright + Chrome; the four stills
```

`build_slicer_data.py` exports the paper's Fig. 1 cubes from the project folder's
`video/web/hero/out/cubes.npz` (read only, sha256-pinned) to
`assets/data/slicer/`: three gzip cubes, the delay map and `meta.json`
(brightness constant from the gold cube, the four data-picked presets, provenance).
It fails if the bright preset does not show gold and MaRS 2-3 ns earlier than
Poisson, and splices the default readout into `index.html`
(`slicer_readout` markers); `--check` fails on any drift, including that text.
Since v2.3-A it also holds the four preset notes (guide §0.8; `NOTES`, the only
place they are written): it writes them to `meta.json` for `js/mars-slicer.js`,
splices the default (bright) note and four aria-hidden height-reserving copies
into `index.html` (`slicer_note` markers), and turns every claim in a note into
a rule on the data (photons over 3 × 3 pixels × 3 bins around the preset):
`--check` fails if a rule no longer holds at 3 × 3, or if the shipped block
drifts. The same rules are reported, not gated, at 1 × 1 and 5 × 5.
`build_slicer_placeholder.py` re-captures the placeholder stills
(`assets/img/slicer_ph_*.webp`) from the live module; re-run it after any
change to the module's drawing, the data or the fonts. Never edit either output
by hand. `js/mars-slicer.js` is fetched by `js/mars-main.js` only when the
reader scrolls near the block (never on a cold load).

### The result tiles (stage v2.3-B)

```bash
python3 tools/build_result_tiles.py            # numpy + Pillow; writes assets/img/res/
python3 tools/build_result_tiles.py --check    # writes nothing; the gate form
```

Builds every Downstream and Ablation tile, both test scenes (SBR 0.6, library 00357; SBR
1.0, kitchen 00767) and both maps, into `assets/img/res/`:
`{refl,depth}_{sbr06,sbr10}_{gt,poisson,renewal,zhang,mars}.webp` (20 files,
200 × 200, lossless) and `provenance.json`. Sources are read only, outside the
repo, in `~/OneDrive/MaRS/Figs/main/`: depth from the networks' native 200 × 200
`.npz` maps (one viridis mapping per scene, the GT's min to max, the same for
every method), reflectivity cropped at native size from
`mars_cvpr2026-Page-1.drawio.png`, the lossless image the paper's Fig. 7
embeds (tile boxes found by script from the alpha channel and printed; never
`Fig6_*`). No resampling and no sharpening; `--check` rebuilds everything,
compares bytes and `provenance.json`, and decodes every tile against its
source pixels. Byte equality needs the same encoder: run it with the base
`python3` (Pillow 10.4.0, libwebp 1.3.2, both recorded in the provenance).
The old `assets/img/res_*` tiles stay for `/details/` only (the main page no
longer uses them since v2.3-C; stage 11 decides).

### The explorer tables (stage 03-A)

```bash
MARS=/path/to/the/package/checkout    # the model, `mars_lidar`; read only, not in this repo
PY=/path/to/the/python/that/has/it    # on the author's workstation: the `mars` conda env

$PY tools/export_explorer_tables.py --calibrate --mars-repo $MARS   # measurements M1 to M6
$PY tools/export_explorer_tables.py --mars-repo $MARS               # build: demos/data/tables/
python3 tools/export_explorer_tables.py --fixtures                  # tools/fixtures/explorer_parity.json
$PY tools/export_explorer_tables.py --verify --mars-repo $MARS      # verify: M7, M8, from the shipped files
python3 tools/export_explorer_tables.py --check                     # writes nothing; the gate form
```

The lookup tables of the demo lab's Single-pixel explorer; `/demos/` fetches
them one at a time (stage 03-B), and nothing else requests them. One file per sensor
configuration `(t_d, σ_t)`: dead times 15, 30, 45, 60, 75, 90, 105 ns × pulse
widths 0.2, 2, 5 ns = 21 files in `demos/data/tables/`, 10.03 MB after gzip,
plus `manifest.json`. Each holds, on a 27 × 28 grid of signal `S` (0 to 10.2)
and background `B` (0.05 to 10.2) photons per laser cycle, the
registration-time PMF (250 bins; 1000 for 0.2 ns), `μ` and `σ²`, computed with
4000 model states. The exposure `N` and the delay are not in the tables: mean
and variance scale with `N`, and the delay rolls the PMF by whole bins.

`tools/explorer_model.py` (numpy only) is the one definition of the file
format and of the lookup rule; the page's JavaScript must mirror it and
reproduce the 371 cases of `tools/fixtures/explorer_parity.json` to 1e-9
relative. The contract is `WEBSITE_BUILD_STATUS.md` §3.8.

The four modes with `$PY` import the model and need its checkout, which this
script only reads (no bytecode, no git lock) and never copies. They stop if
the checkout's `src/` is not the git tree the stage was run on. All
computation is cached in a work directory outside OneDrive (`--work`); a cold
run is about 16,000 model evaluations, one hour with two workers (the model is
memory-bound: more workers do not help). Run the modes in the order above, on
a committed tree: the manifest records the site commit and the package commit.

**The package commit in the manifest.** `package_commit` is `a3acf6e`, the
checkout's HEAD when stage 03-A exported the tables. The package is not
released and its HEAD has moved since (`ca3ab6e` at stage 03-B, `368259c` at
stage 03-C), each time with the same `src/`: its git tree was **`90558e9`** at
export time and at every later check (03-A's acceptance, 03-B, 03-C). The
tables are computed from `src/` alone. The manifest is refreshed, by running
the export again, when the package is released (the day `codeUrl` changes);
until then it keeps `a3acf6e` (the author's decision of 2026-12-09).

`--check` is the **eleventh gate**. It needs numpy only and writes nothing. It
fails on: a missing, extra, truncated or changed file (byte count and sha256 of
the gzip bytes and of the inflated payload); a layout, grid, dead-time,
pulse-width, model, lookup or delay block that is not this script's; a PMF
that is negative or does not sum to 1 within 1e-4 before the page's
renormalisation; `μ` or `σ²` not finite and positive or outside its physical
range; a required validation result that is missing or outside tolerance T; a
fixture that `explorer_model.py` no longer reproduces; a code-host URL in the
manifest; `codeUrl` not `null`. The delay roll is held to the bound the
author restated on 2026-12-09 (stage 03-B): a PMF rolled by whole bins equals
a recomputation at that delay within the model's eigen-solver tolerance, 1e-8
of the peak (measured: up to 3.9e-11), and `μ` within 1e-12. The gate fails if
a recorded roll number passes 1e-8, if `μ` passes 1e-12, if a record carries
other limits or a failed verdict, or if the roll is not the package's.
`--restate-m6` is how stage 03-B wrote those limits into the manifest's three
`M6.roll_exact` records, once and without re-measuring; it refuses to change
any other line.

### The demo lab's fonts (stage 03-B)

`/demos/` sets IBM Plex Sans and, for the variables, STIX Two Text Italic
(guide 0.10). They are declared in `demos/css/explorer.css`, which only
`/demos/` loads, so `/` and `/details/` never request them; the demo lab in
turn uses no Poppins or Inter. Five files, 59,868 bytes in all (budget
120 kB), each with its OFL text beside it (`OFL-IBM-Plex-Sans.txt`,
`OFL-STIX-Two-Text.txt`, the packages' own licence files, unchanged):

| File | Bytes | sha256 |
|---|---|---|
| `ibm-plex-sans-400-latin.woff2` | 18,132 | `8465d2d07182ecb3b1f638648df5d17623d6843dbefb41e2e4a5a565ab5e3609` |
| `ibm-plex-sans-500-latin.woff2` | 19,176 | `54240255c4c5abd4a622894520ae6fdc34b6fe719e79e3fb2637fc6fd71e9d77` |
| `ibm-plex-sans-600-latin.woff2` | 19,536 | `6f78e7c4d5a0dc97c46b9b1354558334ab0c076aef2105b080622f4b185c74d4` |
| `stix-two-text-400-italic.woff2` | 1,536 | `91156a5c1e12ff9d9cc51a101862bd634577ae87454da92901f103d5ef23fe9e` |
| `stix-two-text-600-italic.woff2` | 1,488 | `dce642705a88af470f965f225aa0760db437949b2c79cd6eef5bd7029aed1a5f` |

Sources (npm registry tarballs):
- **IBM Plex Sans**: `@ibm/plex-sans` 2.0.0, `fonts/complete/woff2/`
  `IBMPlexSans-{Regular,Medium,SemiBold}.woff2`.
- **STIX Two Text Italic**: `@fontsource/stix-two-text` 5.3.1, `files/`
  `stix-two-text-{latin,greek}-{400,600}-italic.woff2`.

Full sha256 of the sources:

```
78efbe80177406a1b80d5925e706e3366290bf0d5309d7b0bd2d7f0d607f3c4c  IBMPlexSans-Regular.woff2
0497fab52b9c10f9efbec00be509b16d449a1e277098f03af929ef1e7cbddb54  IBMPlexSans-Medium.woff2
0fe2655c3c88b0b4c578b0046333fde7fb60d18419b9d07b4a1e115ac893e7f6  IBMPlexSans-SemiBold.woff2
3d76ab92269582b8e11f3d969eaf93bb9609f1e08d5433fd18633e78e7900638  stix-two-text-latin-400-italic.woff2
57a8dc1f9c87ef6da140b88efb167827844a143088a43dd4abf5d11d7834da90  stix-two-text-latin-600-italic.woff2
3aa23c0216f6627144e74feab57bb68edff09f6e987dda84e7c83a0123fd7d81  stix-two-text-greek-400-italic.woff2
b490043a0356ea40e4c08b5f41fe570a41e2d0d2579b353473f9250c026d1fa5  stix-two-text-greek-600-italic.woff2
```

Subset with fontTools 4.60.1 (`pyftsubset`), outside this repo, then copied
in and checked by sha256:

```
U="U+0020-007E,U+00A0-00FF,U+0131,U+0152-0153,U+2013-2014,U+2018-201E,U+2022,U+2026,U+2032-2033,U+2190-2193,U+2212,U+2215,U+FEFF,U+FFFD"
pyftsubset IBMPlexSans-Regular.woff2  --unicodes="$U" --layout-features+=tnum --flavor=woff2 --output-file=ibm-plex-sans-400-latin.woff2
pyftsubset IBMPlexSans-Medium.woff2   --unicodes="$U" --layout-features+=tnum --flavor=woff2 --output-file=ibm-plex-sans-500-latin.woff2
pyftsubset IBMPlexSans-SemiBold.woff2 --unicodes="$U" --layout-features+=tnum --flavor=woff2 --output-file=ibm-plex-sans-600-latin.woff2
# STIX: only the glyphs the page sets in italic (S, B, t, N, tau, mu, sigma),
# Latin and Greek subsets merged into one face per weight (fontTools.merge)
pyftsubset stix-two-text-latin-400-italic.woff2 --text="SBtN " --layout-features='*' --flavor=woff2 --output-file=l400.woff2
pyftsubset stix-two-text-greek-400-italic.woff2 --text="τμσ "  --layout-features='*' --flavor=woff2 --output-file=g400.woff2
python -c "from fontTools.merge import Merger; ..."   # l400 + g400 -> stix-two-text-400-italic.woff2; the same for 600
```

The merge saves each subset as TrueType, runs `fontTools.merge.Merger().merge`
on the pair and writes the result as woff2. The `@font-face` rules carry the
matching `unicode-range`, so a character outside a subset falls back to the
next font in the stack, never to a missing glyph.

### The Single-pixel explorer and the twelfth gate (stage 03-B)

`/demos/` holds two demos: the **Single-pixel explorer** and the **Scene
simulator** (next section). The explorer is four files:

| File | What it is |
|---|---|
| `demos/js/explorer-model.js` | The lookup rule of status §3.8 in JavaScript, and nothing else: inflate and decode a version-2 table, the lookup, the delay roll, count and Poisson statistics, the arriving density, the timing sentence, and the displayed-precision rule (`fmt`). A classic script with no DOM access: the page gets `window.MarsExplorerModel`, Node gets it from `require()`. **The only copy of the rule** |
| `demos/js/explorer.js` | The page: controls, the four examples, the canvas plots, the read-outs, the phone dock, the sweep. It fetches a table only when its `(t_d, σ_t)` is chosen, one request per table per visit, and shows a loading state; if a table fails, it draws nothing (no other table stands in) |
| `demos/css/explorer.css` | The demo lab's styles and its `@font-face` rules (above) |
| `demos/index.html` | The page; the copy is guide §0.10's |

The page formats every read-out through `MarsExplorerModel.fmt`: mean and `μ`
three significant digits, variance and `σ²` two, shares in whole percent (one
decimal below 10 %). Below 641 px (and at least 560 px tall) the five controls
move into a dock at the bottom of the screen; each control exists once in the
DOM at every width.

```bash
node tools/check_explorer_parity.js      # Node >= 18; writes nothing
```

The **twelfth gate**. It loads `demos/js/explorer-model.js`, the file the page
loads, and through that file's own inflate and decoder reads the 21 tables
(byte counts and sha256 against the manifest). It fails unless
`tools/fixtures/explorer_parity.json` holds exactly 371 cases built from these
tables, and every case is reproduced: `μ`, `σ²`, mean, variance, Poisson mean
and each curve's maximum, sum of squares and first moment within 1e-9
relative, the roll's whole bins exactly, the peak bin exactly where it is
unique. It also checks the displayed precision: since stage 03-C every format
rule of `fmt` (mean, variance, `μ`, `σ²`, Poisson, the two shares, the peak
shift at each pulse width with its *at the same time* and *later* cases, `S`
and `B`, the delay, `N`; 48 cases), and the sentence under the timing plots
for the four examples at 0.2, 2 and 5 ns: built with the page's own calls and
its template (`timingSentence`, which 03-C moved, unchanged, from
`explorer.js` into the model file) and compared with the twelve texts of stage
03-C's document. It prints the largest difference per field and exits 1 on any
failure. The seven mutations that 03-B's acceptance found it blind to
(`build_instructions/review/03B/acceptance/mymut.py`, B1 to B7) now make it
exit 1.

### The Scene simulator and the thirteenth and fourteenth gates (stages SS-A, SS-B)

The page is `#demo-1` of `/demos/` (stage SS-B); its rules are status §3.9 and
its copy guide §0.10.

| File | What it is |
|---|---|
| `demos/js/scene.js` | The page: files and examples, scheduling, drawing, the phone dock. It holds no copy of a rule |
| `demos/js/scene-worker.js` | The sampling Worker: loads the two model files, fills eight rows per message |
| `demos/css/scene.css` | The simulator's styles, on top of `explorer.css`'s control classes |

- **Until the panel is first shown it fetches nothing** but `scene.css`,
  `scene-model.js` and `scene.js`. The example pictures carry `data-src` until
  then. Workers start with the first scene.
- **A sampling is one frozen job** (table, `B`, `N`, seed, maps). Do not read a
  control's value while handing out rows, and send a Worker the table whenever
  its last one had another key: otherwise a cube mixes two settings.
- **An upload is sent nowhere.** No request may carry any part of a file.
- **The phone layout hangs on the media query**, not on a class the script
  sets, so that nothing moves when `scene.js` arrives after the first paint.
- `audit_claims.py` checks the panel and its scripts, the depth engine's three
  included, for what must and must not be said (`check_scene_simulator`).

*Depth from one image*, on the page (stage SS-D3). Strings and states: guide
§0.10, *`v3.2`, stage SS-D*. Rules: status §3.10, *The page*. The engine is
described in its own section below.

- **What the button does.** It stands in the notice of an uploaded image
  without a depth map, if the browser can run the model and `inputSize()` is
  not `null`. Pressed, the page decodes the kept `File` again and calls
  `MarsDepth.estimate()`. The scene stays flat, and every control works, until
  the estimate is there. An example never gets the button.
- **When the scripts load.** `scene.js` adds `depth-model.js` and `depth.js`
  (`data-depth` on `#scene-root`) the first time an image comes without a
  depth map, once per visit. If one does not load there is no button. Nothing
  of `demos/depth/`, and not the Worker's script, is requested before the
  press.
- **An estimate is not a depth map.** The scene holds it as `rho` (1 is the
  nearest), never as `depth`. Its delays come from `MarsDepthModel.place()`,
  not from `delayMap()`, and *Bright means near* does not apply.
- **An estimate belongs to its scene.** `giveUp()` is called by whatever
  replaces the scene or gives it a depth map. `job.result` never settles after
  that, so nothing may wait for it: `est` says whether one is under way.
- **The second forms** of the caption, the label and the mapping sentence are
  in the markup, hidden, where the auditor reads them.

The engine, from stage SS-A:

| File | What it is |
|---|---|
| `tools/scene_model.py` | **The definition**: image and depth map → signal map and delay map; a reader (and a small writer) for grey PNG with 8 or 16 bits; the sampler, from the maps, a table, `B`, `N` and a seed to a histogram cube. numpy only |
| `demos/js/scene-model.js` | The same rules in JavaScript, no DOM access. A page and a Worker load it after `explorer-model.js` and get `MarsSceneModel`; Node gets it from `require()`. Its header shows the Worker calls |
| `tools/fixtures/scene_parity.json`, `tools/fixtures/scene/*.png` | Fixtures written by `scene_model.py` |
| `demos/data/scenes/` | Four example scenes from the Middlebury stereo datasets, and `scenes.json`: sources with sha256, crop, depth formula, terms of use, credit lines |
| `tools/build_scene_examples.py` | Builds that folder |

```bash
node tools/check_scene_sampler.js                  # Node >= 18; writes nothing
python3 tools/build_scene_examples.py --check      # writes nothing, needs no sources
```

The **thirteenth gate** (`check_scene_sampler.js`) makes `scene-model.js`
reproduce the fixtures **bit for bit**: random streams, alias tables, pixel
scalars, 44 small cubes, the same cubes from other row splits (as Workers
sample them), every shipped scene from its files to the whole cube, 24 PNG
files (six must be refused) and 44 scene-rule cases, eleven of them on the
range of a depth map (0.5th to 99.5th percentile, §3.9, scene rule, step 5).
It also samples 20,000 pixels at each of ten settings. The mean and the
variance of the counts must lie within four standard errors of those of the
**rounded draw** `max(0, rint(mean + sd·Z))`, which is what the sampler draws,
and the timing within a total-variation distance of 0.006 of the table where
the pooled histogram holds at least 8,000 registrations per time bin. The
distance of the sampled mean from the **table's** mean is printed (`z(table)`)
and not bounded: at `S` 9.2, `B` 0.2 the count's standard deviation is 0.3,
and rounding a draw to an integer moves its mean by 0.03 counts, about ten
standard errors. Until SS-B the gate bounded that distance and reported this
one point as failed.

Two things to know before editing either model file:

- **The order of the floating-point operations is part of the rule.** A sum
  taken in another order fails the gate.
- **`log`, `exp` and `cos` are written out** (after fdlibm) in both files,
  because the libraries of Python and of the browsers differ in the last bit
  for 2 to 10 % of the arguments. Do not replace them with `Math.log` or
  `math.log`. With them the cube is the same in Python, Node, Chrome, Firefox
  and WebKit.

The **fourteenth gate** (`build_scene_examples.py --check`) checks every file
of `scenes.json` (bytes, sha256, size, bit depth, value range), the credit
lines and source URLs, the byte budgets, and that nothing else is in the
folder.

An example's depth file keeps the whole range of its values, 1 the nearest and
65535 the farthest. Whoever reads it applies step 5, as for an uploaded depth
map.

To change the example set, rebuild the scenes and then the fixtures, because
the thirteenth gate knows each shipped scene's cube. The downloads are kept
outside this repo:

```bash
python3 tools/build_scene_examples.py --sources ../../build_instructions/review/SSA/sources/middlebury --only reindeer art moebius teddy
python3 tools/scene_model.py --fixtures
```

Remove the files of a dropped scene by hand; `--check` names them. If the
number of scenes changes, change `scenes` in the gate's `COUNTS` too.

### Depth from one image and the fifteenth gate (stage SS-D2)

The engine of *depth from one image* (`v3.2`): a visitor of the Scene
simulator with an image and no depth map presses a button, and a
depth-estimation model runs in the browser. The page's side of it is in the
section above (stage SS-D3). The rules are status §3.10. The model, Depth
Anything V2 Small, is not part of MaRS.

| File | What it is |
|---|---|
| `demos/depth/model_v16s.onnx` | Depth Anything V2 Small (Apache 2.0) as `V16S`: the ONNX export of `onnx-community/depth-anything-v2-small` with its weights stored as float16, arithmetic in float32. 49.7 MB, a modified file |
| `demos/depth/ort.wasm.min.mjs`, `ort-wasm-simd-threaded.mjs`, `ort-wasm-simd-threaded.wasm` | The CPU-only build of `onnxruntime-web` 1.31.1 (MIT), unchanged from the npm package. 14.9 MB |
| `demos/depth/manifest.json` | Bytes and sha256 of every file, where each comes from, what was changed, the constants of the rule. The loader and the gate read it |
| `demos/depth/NOTICE.md`, `demos/depth/licences/` | Whose the files are and what was changed; the three licence texts. They stay with the files |
| `tools/build_depth_model.py` | Rebuilds the model file, and writes the manifest. Not a gate |
| `tools/depth_model.py` | **The definition**: image → the model's input; the model's output → `rho`, depth and delay. It imports `scene_model.py` |
| `demos/js/depth-model.js` | The same rule in JavaScript, no DOM access: `MarsDepthModel` |
| `demos/js/depth.js` | What a page calls: `MarsDepth.supported()` and `MarsDepth.estimate()`. **Its head documents the stages, the two failures and giving up** |
| `demos/js/depth-worker.mjs` | The module Worker: fetches, checks, keeps, runs once |
| `tools/fixtures/depth_parity.json`, `tools/fixtures/depth/` | Fixtures: two Middlebury views as raw RGB, the model's outputs for them, and the float32 model's. `SOURCES.json` has the citations |

```bash
node tools/check_depth.js        # Node >= 20; writes nothing; about 2 s
```

The **fifteenth gate** (`check_depth.js`) checks the files against the manifest
and against pinned hashes; the constants in Python, JavaScript and the
manifest; the size of the input, the input tensor and the step from the
output to the delay map **bit for bit** against Python; and it runs the
committed model with the committed runtime, through the function the Worker
uses. The output's sha256 must be the pinned one (on x64; on another
architecture the bounds decide), and the result must lie within the bounds of
status §3.10 from the float32 model. It needs no browser, no Python and no
package.

Things to know before editing:

- **One WebAssembly thread, no WebGPU.** That is why every browser and Node
  give the same bytes.
- **Nothing runs from an unchecked file.** The runtime's two scripts are
  imported from the checked bytes (Blob addresses), not by path. An `import()`
  by path would fetch them again, unchecked.
- **A content security policy**, if the site ever gets one, must therefore
  allow scripts from `blob:` addresses in the Worker (`script-src`), and
  WebAssembly (`'wasm-unsafe-eval'`).
- **The Worker is ended after every estimate.** Only that gives the memory back.
- **The files are kept in Cache Storage** (`mars-depth-v1`) under their sha256.
  A file with a new sha256 is fetched, and the old one is dropped, without a
  new cache name. The page holds the cache open, because WebKit's private
  windows drop it when the last handle closes. There a reload fetches again.
- **No estimate below an input of 210 × 98 pixels**, and nothing is enlarged
  (`input_size`). Below that the model often puts near and far in the wrong
  order.

**If the model or the runtime is ever replaced.** The old bytes stay in the
history for good, so do it only for a reason, and in one commit.

1. Put the new files into `demos/depth/`. For the runtime take them from the npm
   tarball, and both licence texts from the Git tag (the npm package has none).
   For the model:
   ```bash
   python3 tools/build_depth_model.py MODEL.onnx --out demos/depth/model_v16s.onnx     # needs onnx
   ```
   A model whose output has another shape or meaning needs a new rule first.
2. Correct `SOURCE`, `RUNTIME`, `FETCHED` and the texts in
   `build_depth_model.py`, and `NOTICE.md`. Then:
   ```bash
   python3 tools/build_depth_model.py --manifest
   ```
3. Remake the outputs and the fixtures, in this order. The float32 reference is
   needed only for a new model:
   ```bash
   python3 tools/depth_model.py --reference MODEL.onnx      # needs onnxruntime
   node tools/check_depth.js --write-outputs
   python3 tools/depth_model.py --fixtures
   ```
4. Change `PINS` and the two `output` hashes in `check_depth.js` by hand, on
   purpose, after the new outputs were seen to be the same in Chrome, Firefox,
   WebKit and Node.
5. Run the browser checks again
   (`build_instructions/review/SSD2/scripts/engines.sh`), and correct the size
   a page states.

`model.onnx` (99 MB) is not in this repository. The manifest has its address
and sha256. `--check` shows that the shipped file is made from it:

```bash
python3 tools/build_depth_model.py --check MODEL.onnx       # needs onnx (1.24.0 gives the shipped bytes)
```

### The hero teaser (stages 08, 09b)

`assets/media/anim_hero_cubes{,_960}.{webm,mp4,jpg}` are built **outside this
repo**, in the project folder's `video/web/hero/`, from the paper's own Fig. 1
cubes. To rebuild them, run this in the `Dead_time` env (about 2-3 min):

```bash
cd /home/weijianz399/OneDrive/MaRS_presentations/video/web/hero
python final.py
```

That writes `out/anim_hero_cubes{,_960}.*` and `out/provenance.json`, and runs
every `WEBSITE_BUILD_STATUS.md` §3.7 check. Then copy the six files into
`assets/media/` byte for byte, and confirm the copy with md5 against
`provenance.json`. `video/web/hero/README.md` is the full reference. No
`mediaAvailable` entry is needed: the teaser is not a `.mars-media` slot.

### The other three checks

```bash
python tools/check_links.py https://mars-splidar.github.io
```

**The base URL is a required argument** — run bare, `check_links.py` tracebacks
rather than printing usage. Stages 04, 05 and 06 each hit that; it is recorded
here so the next session does not. It resolves every `href`, `src` and
`srcset` on both pages plus the URLs `js/site.config.js` injects, and reports
external links without following them. With no page arguments it checks `/`
and `/details/` and, since stage 03-B, `/demos/`, where it also reads the
explorer's manifest and HEAD-checks it and the 21 tables it lists (the page
fetches them from JavaScript); since stage 07 it also HEAD-checks every `data-src` /
`data-poster` whose basename is declared in `mediaAvailable`, resolved against
the page that carries it — the by-path sweep stage 06 asked for, because a
missing animation file otherwise renders as a blank frame that nothing
reports. Point it at `http://localhost:8731`
to check a working tree before pushing.

```bash
python ../../build_instructions/reference/w6_table_diff.py    # run from HERE, the repo root
python ../../video/web/provenance.py                          # needs the Dead_time env
```

`w6_table_diff.py` parses the expected values straight out of
`PROJECT_BRIEF.md` §3.4/§3.5/§3.6 and diffs them against the rendered cells of
all four HTML tables plus the runtime caption's stage breakdown; an empty diff
is the pass. It reads `index.html` and `details/index.html` from the current
directory (all four tables live on `/details/` since stage 07, and each must
appear exactly once across the two), so run it from the repo root, not from
`build_instructions/`. `provenance.py` recomputes every
number burned into all five animation frames and exits non-zero on drift —
neither script can see numbers burned into the twelve static poster graphics,
which is why stage 06's handoff carries a hand-built provenance table for
those.

## How to preview locally

```bash
python -m http.server 8731 --bind 127.0.0.1
```

then open <http://127.0.0.1:8731/index.html>. Serve it rather than opening the
file directly — `file://` breaks the clipboard API and relative asset paths.

## Repository layout

```
index.html              main page — the lean v2 pitch (stage 07)
details/index.html      the seven v1 technical bands, moved verbatim (stage 07)
demos/index.html        demo lab — the Single-pixel explorer (stage 03-B) and
                        the Scene simulator (stage SS-B);
                        linked from / in three places, not from /details/
css/mars.css            design tokens + every component
js/site.config.js       EVERY external URL, in one object (resolved against
                        the site root, so it works from /details/ too)
js/mars-redirect.js     old /#<band> anchors -> /details/#<band> (stage 07)
js/mars-nav.js          sticky nav, hamburger, hero button row
js/mars-main.js         main page only: teaser, video poster, BibTeX copy
js/mars-compare.js      main page only: Downstream before/after slider (stage 09),
                        hold to see ground truth on phones (v2.2-C), several
                        sliders in one figure (v2.3-B), independent (v2.4-A)
js/mars-ablation.js     main page only: the count-model ablation (v2.2-C): the
                        two-panel chart and the zoom rows (v2.3-C), originals
                        row + zoom row per SBR (v2.4-A)
js/mars-slicer.js       main page only: the cube slicer, loaded on demand (v2.1-C)
js/mars-efficiency.js   main page only: the Efficiency schematic's animation (v2.2-B)
js/mars-sections.js     the stub gate (now loaded by /details/ only)
js/mars-switchbar.js    the switch-bar (tab) pattern (/details/)
js/mars-media.js        scroll-triggered animation slots (/details/)
assets/img/             generated *.webp + *.png, + video_poster.jpg
assets/media/           the five section animations (stages 04, 05) + the
                        hero teaser anim_hero_cubes (stage 08, landed 09)
assets/docs/            poster PDFs, paper PDF, overview video + captions
tools/build_web_assets.py
tools/audit_claims.py   claim hygiene, both public pages
tools/check_links.py    every reference, both public pages
tools/page_budget.py    the main page's guide-0.1/0.6 budgets (stage 07, v2.1-A)
tools/build_fig1_context.py  Fig. 1's top half without the question, + the two
                        tight phone crops, from the paper PDF; --dry-run compares
                        by md5 (v2.2-A; build_fig1_question.py retired in v2.2-D)
tools/measure_edges.py  visible edges vs the column, both pages; not a gate (v2.1-A)
tools/build_demo_count.py  Demo 2's SVG from video/data.py, + provenance (stage 09)
tools/build_slicer_data.py  the slicer's data + default readout, --check gate (v2.1-C)
tools/build_slicer_placeholder.py  the slicer's placeholder stills (v2.1-C)
assets/data/slicer/     the slicer's cubes, delay map and meta.json (v2.1-C)
tools/build_result_tiles.py  the 20 result tiles (Downstream, Ablation) + provenance, --check gate (v2.3-B)
assets/img/res/         the result tiles, both SBRs, both maps (v2.3-B)
tools/details_move_diff.py  proves /details/ is v1's bands verbatim (stage 07)
tools/explorer_model.py  the explorer's table format and lookup rule, numpy only (03-A)
tools/export_explorer_tables.py  calibrate / export / --fixtures / --verify / --check gate (03-A)
tools/fixtures/explorer_parity.json  371 cases the explorer's JavaScript must reproduce (03-A)
demos/data/tables/      the explorer's 21 lookup tables + manifest.json (03-A)
demos/js/explorer-model.js  the lookup rule in JavaScript, page and gate (03-B)
demos/js/explorer.js    the Single-pixel explorer page (03-B)
demos/css/explorer.css  the demo lab's styles + @font-face (03-B)
assets/fonts/           webfonts with their OFL texts: Poppins, Inter (10b);
                        IBM Plex Sans, STIX Two Text Italic, /demos/ only (03-B)
tools/check_explorer_parity.js  the twelfth gate: the page's JS against the fixtures (03-B)
tools/scene_model.py    the Scene simulator's rules and fixtures: the definition (SS-A)
demos/js/scene-model.js  the same rules for the page, a Worker and Node (SS-A)
demos/js/scene.js, demos/js/scene-worker.js, demos/css/scene.css  the Scene simulator's page (SS-B)
tools/check_scene_sampler.js  the thirteenth gate: the JS against the fixtures (SS-A)
tools/fixtures/scene_parity.json, tools/fixtures/scene/  those fixtures (SS-A)
tools/build_scene_examples.py  the example scenes, --check is the fourteenth gate (SS-A)
demos/data/scenes/      four example scenes + scenes.json with their provenance (SS-A)
demos/depth/            the depth-estimation model and its runtime, made by others: manifest,
                        NOTICE.md and licence texts beside them; fetched when a visitor asks for an estimate (SS-D2)
tools/depth_model.py, demos/js/depth-model.js  depth from one image, the rule before and after the model (SS-D2)
demos/js/depth.js, demos/js/depth-worker.mjs  its loader and its Worker (SS-D2); scene.js adds the loader (SS-D3)
tools/check_depth.js    the fifteenth gate: files, rule, and the model run in Node (SS-D2)
tools/fixtures/depth_parity.json, tools/fixtures/depth/  its fixtures (SS-D2)
tools/build_depth_model.py  rebuilds the model file, writes demos/depth/manifest.json; not a gate (SS-D2)
```

## Editing rules that are not obvious from the code

- **`js/site.config.js` is the only place a URL belongs.** A `null` URL renders
  nothing clickable: since v2.2-A, plain grey text "<Label> coming soon" after
  the hero buttons (it was a `· soon` pill). Never `href="#"`, never a link to
  a missing file — the audit greps for it.
- **Eyebrows on `/` are sentence case** (v2.2-A): `body.mars-home` drops the
  uppercase transform and the tracking, so write the label as it should read.
  `/details/` keeps its uppercase eyebrows until stage 11.
- **`--gold` (#CFB991) is ONLY EVER A FILL** — background, pill, bar,
  underline, border. Never a text colour, at any size; the "display numeral ≥
  2rem" exemption was removed in stage 1.5 because gold on mint measures
  1.73:1, failing even the large-text bar. Gold-coloured *text* on a light
  surface uses `var(--aged-fg)`, which resolves to `--aged` on paper (4.51:1)
  and `--aged-text` #806438 on any mint surface (5.00:1). Gold text on **ink**
  is legitimate at 9.36:1 and has its own token, `--ink-accent`.
  `tools/audit_claims.py` fails on any `--gold` used as a `color:`, and checks
  every other pair at 4.5:1.
- **Unfinished sections are gated, not stubbed.** `sectionsLive` in
  `js/site.config.js` lists the content bands that are finished; anything not
  listed has its band *and* its nav anchor removed from the DOM. Same idea for
  animations: `mediaAvailable` lists the media basenames that actually exist,
  and a slot not listed requests nothing (a `<video poster>` pointing at a
  missing file is fetched by the preload scanner and 404s).
- **`--ink` appears in exactly two places on the main page:** the sticky nav
  strip and the closing BibTeX/footer band. The demo lab's dark sidebar is the
  third, sanctioned use, and it is deliberate — do not "fix" it.
- **Exactly one display equation on the whole site**, the CLT count law, in a
  `.mars-eq` container. The audit fails on a second one.
- **The BibTeX entry is final** (author, 2026-10-29: the ECCV camera-ready is
  settled), so `/` no longer carries a "Provisional entry" note under it. It
  has no page numbers or volume. Do not invent them.
- **The hero title's gold letters are `MaRS`, `Ma`, `R`, and the `S` of
  *Simulator*** — not the `S` of *Single-Photon*. `MaRS` = **Ma**rkov-**R**enewal
  **S**imulator.
- **The hero title fills the column exactly** (v2.1-A): one line above 600 px;
  at 600 px and below (v2.1-D) two lines of one size, *MaRS: Markov-Renewal* /
  *Single-Photon LiDAR Simulator*, the second filling the column. All sized in
  `cqi` from a measured INK width (`--title-em`, `--line2-em` and the side
  bearings in `css/mars.css`). Re-measure with `tools/measure_edges.py` if you change the
  font, a weight, the tracking, the wording or `--column`.
- **One column** (v2.1-A): `--column` 960 px and `--gutter` 16 px. A box that
  carries the column is `max-width: calc(var(--column) + 2 * var(--gutter))`
  with the gutter as padding. Do not add prose caps (`ch` max-widths).

Full context: `PROJECT_BRIEF.md` (facts and claim hygiene),
`MARS_WEBSITE_BUILD_GUIDE.md` (structure, copy, design) and
`WEBSITE_BUILD_STATUS.md` (contracts, filenames, stage scope) in the project
folder.

## Stage log

Each build stage appends one line here.

- **Stage 01 — foundation (2026-09-07).** Replaced the placeholder page. Site
  tree, `css/mars.css` design system, `js/site.config.js`, the four JS modules,
  `tools/build_web_assets.py` (31 outputs), `tools/audit_claims.py`, a finished
  `index.html` shell (nav, hero, four gains, Limitations, BibTeX/footer band,
  six stubbed content bands, five empty animation slots) and the
  `demos/index.html` shell. 27 of 28 verification checks pass; the 28th (V22)
  is expected to fail on the `mars-todo` stubs until stage 02.
- **Stage 1.5 — conference launch (2026-09-07).** First push to production, for
  the ECCV poster's QR code. Made `--gold` fill-only and re-treated the four
  gains as dark numerals on gold plates (8.64:1); added `--aged-text` #806438
  and the `--aged-fg` per-surface indirection; added a contrast pass to
  `tools/audit_claims.py`, which now exits 0 for the first time. Added the
  `sectionsLive` stub gate (`js/mars-sections.js`) and the `mediaAvailable`
  media gate, removing the six unfinished bands, their nav anchors and all
  five missing-poster 404s. Added the three-cube hook figure, an inline SVG
  favicon, and the paper as a 2.97 MB web copy (300 dpi, lossless) plus the
  25.3 MB original. Added `tools/check_links.py`, which resolves every
  reference a page actually makes — including the URLs injected at
  runtime from `site.config.js` — against a live URL; that is what caught
  the poster 404s. All 17 W-checks pass. FCP on Slow 3G is 6.2 s against
  the guide's 1.5 s budget; stage 06 owns it, the diagnosis is in the
  stage 1.5 handoff.
- **Stage 02 — main-page content (2026-09-08).** Wrote the six content bands —
  Motivation, Approach, Contributions, Theory, Simulator, Utility — with final
  copy, twelve static figures, four real HTML tables (count accuracy,
  cube runtime, capability matrix, val→test transfer, all cell-checked against
  `PROJECT_BRIEF.md`), five working switch bars over twelve panels, the ten
  SBR 0.6 result tiles, and the site's single display equation as marked-up
  text rather than an image. The five animation slots moved into their Method
  panels unchanged. **`sectionsLive` is deliberately still empty: the bands are
  written but not published, and turning them on is the author's call.**
  Pushed separately and first, on its own: the render-blocking-font fix — the
  Tabler stylesheet is now `media="print"` with an `onload` flip, which took
  FCP on Slow 3G from 6.17 s to 4.94 s. It did **not** shrink total load; the
  801 KB Tabler webfont is still fetched and is 20.5 s of the 26.6 s load, so
  inlining the 16 glyphs as SVG is the remaining win. `audit_claims.py` still
  exits 0, with `CANONICAL` completed from the brief's §3.5 table and the
  stage-01 placeholder grep narrowed so it stops matching the phrase
  "high flux". All 17 W-checks pass.
- **Stage 04 — web-loop harness + Theory animations (2026-09-12).** Pushed, on
  its own and first: the Video button now serves the author-narrated
  `v3_voice_0.9x` cut (24.70 MB, 4:30.9) in place of the v1 one, with captions
  scaled from the un-slowed v3-voice `.srt` by exactly 10/9 — a ratio that is
  exact by construction, since both files decode to the same 7316 frames at
  30 fps and 27 fps, and was checked against frame alignment and 77 detected
  speech onsets before it was trusted. `tools/retime_srt.py` is the script.
  The `.srt` is now accompanied by a `.vtt` wired into the lightbox as
  `<track kind="captions">`, because SRT is not a format any browser renders
  and the player had no CC button at all. Committed but **not** published: the
  two Theory animations, `anim_theory_countlaw` (6.5 s) and
  `anim_theory_covariance` (6.0 s), built from the film's `s06_clt` and
  `s07_covariance` by the new harness in `video/web/` — `mediaAvailable` is
  still empty, so nothing on the rendered page requests them yet. Every number
  in them recomputes from `video/data.py`; the count-law animation contains no
  equation, by construction rather than by inspection.
- **Stage 05 — simulator + motivation animations (2026-09-13).** Pushed, first
  and on its own: **the site's first real content.** `sectionsLive` now carries
  `approach`, `contributions`, `theory`, `simulator` and `utility`, and
  `mediaAvailable` the two Theory animations — so the page grew from a hero,
  four gains and a citation to five bands, seven nav anchors and two playing
  loops. Before publishing, the §3.2 type floor was split in two — meaning-
  bearing text (title, callout) to 5.5% of frame height, plot furniture
  unchanged at 2.5% — because the media frame is only 343 CSS px wide on a
  375 px phone; both Theory animations were re-rendered against it, which moved
  their callouts from 32/37 px to 47 px and cost `anim_theory_countlaw`'s two
  words. Each slot's `<figcaption>` now repeats its animation's title as **real
  text**, since text burned into a video cannot be selected, translated or read
  by a screen reader. Committed but **not** published: the last three
  animations — `anim_motivation_scaling` (6.0 s, both measured runtime curves
  from `runtime_scaling_num_pixels.npz`), `anim_sim_pipeline` (6.0 s, the three
  vectorized stages with their measured costs and their `our_sim.py` entry
  points) and `anim_sim_lut` (7.0 s, the delay axis leaving the table,
  108 GB → 105 MB). None compresses time, so none carries a badge.
  `motivation` stays gated until they go live, because its slot is the whole
  band. `audit_claims.py` exits 0 and `check_links.py` reports zero broken
  against the live URL — note it takes that URL as an argument:
  `python tools/check_links.py https://mars-splidar.github.io`.
- **Stage 06 — integration, claim audit, performance, accessibility, launch
  (2026-09-14). THE SITE IS COMPLETE.** Deliberately a different session from
  every build stage, so that one independent pass checked every headline
  number and interactive claim before publishing. Six commits.
  **Published the rest:** `sectionsLive` is all six bands (`motivation`, the
  first one, was the last hold-out) and `mediaAvailable` is all five
  animations. **Q14:** `js/mars-media.js` no longer promotes `data-poster` /
  `data-src` or calls `video.load()` at init — that cost a measured 1.52 MB
  at `scrollY === 0`, five posters and five *entire* `.webm` files, including
  for a slot in a `hidden` tab panel. Promotion moved to a second
  IntersectionObserver at threshold 0 with a 300 px `rootMargin`, so a cold
  load now fetches **zero bytes** of media and the 35 % play/pause rule is
  untouched. **Q10:** the Tabler icon webfont is gone — 801 KB in one request,
  20.5 s of a 26.6 s Slow-3G load, for **nine** glyphs in **eleven** elements,
  now inline `<svg class="mars-ico">` with `stroke="currentColor"`. Every doc
  predicted a class-wide rename; it was three files and one CSS rule.
  **Q16:** the demo lab was advertising the dead-time playground as **Live**,
  over an empty div whose body read "Stage 03 supplies
  `demos/js/playground.js`" — a false capability claim plus a leaked build
  note on a page public since stage 1.5. All four panels now read "Coming
  soon" and the playground panel describes what it will do.
  **Q11:** `sim_lut.png`'s burned-in headline was "A depth change only shifts
  the registered histogram", the unqualified form the brief rejects;
  regenerated to "At fixed signal and background, a delay change only shifts
  the histogram". The **printed** poster still carries the old line.
  **The runtime axis:** the resolution sweep and the 40.831 s cube are
  different benchmarks, and both the Motivation animation's figcaption and
  `sim_pixels.png`'s caption now say so. **Accessibility:** the hero had no
  `<h1>` in the accessibility tree below 380 px (the fallback used
  `display:none` and its visible replacement is `aria-hidden`), and the
  fallback's breakpoint was 10 px narrower than an iPhone, so the title
  rendered at 13.3 px on a 390 px phone. Both fixed. **E4 resolved** — arXiv
  2512.04924, verified against arxiv.org before wiring. **E5 deferred** —
  `Code · soon` is the one hero button still a pill. Gates: `audit_claims.py`
  exits 0, `check_links.py` zero broken, `w6_table_diff.py` empty,
  `video/web/provenance.py` exits 0, no body overflow at 320 px with every
  tab open, `prefers-reduced-motion` suppresses all five loops.
  **One method note that matters for anyone verifying this site in a headless
  or non-compositing browser:** `requestAnimationFrame` never fires there, so
  the nav's *measured* tightening silently does not apply and a width sweep
  will report a phantom 59–136 px overflow at 741–919 px. Shim rAF to
  `setTimeout` before trusting any layout measurement. Same root cause as the
  `IntersectionObserver` failure that cost three earlier sessions.
  Also fixed: `tools/build_web_assets.py` was **unrunnable** — it resolved the
  v1 video filenames that stage 04 superseded, through a check that fired
  before `--skip-video` could spare it, so the whole script exited 1.
  **One consequence of the media deferral to know before adding a sixth
  animation:** `.has-media` is now set at init for every basename in
  `mediaAvailable`, so a *missing* file no longer falls back to the labelled
  placeholder — it renders as an empty white 16:9 frame, permanently, and
  nothing catches it. A cold load requests nothing from `assets/media/` by
  design, and `check_links.py` cannot see those URLs because they ship as
  `data-poster` / `data-src`. **Verify `assets/media/` by path.** All 15 files
  were confirmed 200 with byte-exact sizes against production at launch.
- **Stage 07 — v2 restructure: a lean `/` and a `/details/` page
  (2026-10-23).** On branch `v2-redesign`, not pushed. The seven technical
  bands moved **verbatim** to `details/index.html` (`tools/details_move_diff.py`
  proves it: six bands identical, one allowed edit — the Simulator card's
  demo-lab link now reads *See the simulator ↓*). `/` was rebuilt to guide §0.3
  with interim media: hero + teaser slot (`hook_tradeoff` as the LCP image;
  stage 09 drops in `anim_hero_cubes` with no other edit, and a missing file
  leaves the raster showing rather than a blank box), *In short* + the four
  gains, two result demos (`theory_count`; a Poisson-/MaRS-trained two-up),
  the film inline with a deferred title-card poster and `.vtt` captions, *Go
  deeper*, BibTeX. 343 visible words against v1's ≈2,440 — counted in
  the final state, with the teaser's label row that stage 09 un-hides (303 as
  rendered today); `tools/page_budget.py` gates it at 350. Old `/#theory`-style
  anchors redirect to `/details/` (`js/mars-redirect.js`). `site.config.js`
  now resolves its URLs against the site root, which is what makes "Read the
  paper" work from `/details/`. Fixed a v1 defect stage 06 could not see: the
  tables' visually-hidden `<caption>` leaked 206 px of body overflow at 320 px
  in real Chrome. New gate `tools/page_budget.py`; `audit_claims.py`,
  `check_links.py` and `w6_table_diff.py` now cover both pages. All
  measurements came from real headless Google Chrome 154 via Playwright, with
  no rAF shim; they are in `build_instructions/review/stage07/`.
- **Stage 07h — live hotfix, mobile horizontal overflow (2026-10-23),
  `v1.0.1`.** Every phone had the whole page scrolling sideways — 206 px of
  overflow at 320 px, 151 at 375, 136 at 390, 96 at 430 — because each table's
  visually-hidden `<caption>` is `position: absolute` and its scroll wrapper
  `.mars-table-wrap` was not its containing block, so the caption's box leaked
  to the page (the default Utility panel, the capability matrix, triggered it
  with no tab opened). One declaration, `position: relative` on
  `.mars-table-wrap`; 0 overflow at all eight widths from 320 to 1440 with
  every panel open, tables still scroll inside their wrappers, captions still
  visually hidden. Stage 06 had measured 0 here through iframe probes in a
  non-compositing pane; stage 07 found it in real Chrome. The same line is on
  `v2-redesign`.
- **Stage 09 — v2 core demos (2026-10-23).** On `v2-redesign`, not pushed;
  `main` (07h) merged in first. `/` is now content-complete: the hero shows
  stage 08's `anim_hero_cubes` over its own poster (the LCP; the video is
  started by `js/mars-main.js`, never under reduced motion or Save-Data, and
  a missing file leaves the poster and the HTML label row on screen); Demo 2
  is a generated, inlined count-distribution SVG with no number inside it
  (`tools/build_demo_count.py`, which reads `video/data.py` and checks its
  own provenance); Demo 3 is a keyboard-operable before/after slider
  (`js/mars-compare.js`) with the test-set numbers on each side.
  `js/mars-lightbox.js` deleted; the head descriptions attach the 128×128×1024
  workload to the 40×. 348/350 words. All gates exit 0; review pack in
  `build_instructions/review/stage09/`.
- **Stage 09b — polish (2026-10-23).** Demo 2 now leads with the reference:
  gold-standard bars as the anchor, MaRS the strongest line on top, the two
  prior models lighter and thinner (Zhang et al. dashed). The teaser is
  cropped to 1920 × 448 from the unchanged render, so the label row ends on
  the first 1280 × 800 screen (773 px), and phones load
  `anim_hero_cubes_960.*` (a 390-px cold load fell from 1.75 MB to 660 KB).
  348/350 words; all gates exit 0; review pack in
  `build_instructions/review/stage09b/`.
- **Stage 10 — independent review, merge and launch (2026-10-23), `v2.0`.**
  A session that built none of v2 re-measured it:
  - every gate, on both pages;
  - the twelve non-negotiables, page by page;
  - a number-provenance table for `/`;
  - the teaser stepped frame by frame, and Demo 2's SVG grepped;
  - real headless Chrome and Firefox, at eight widths;
  - Lighthouse, mobile and desktop.

  It found no rule violation. One fix: the hero button row now reserves its
  space while it is empty, so `js/mars-nav.js` filling it no longer pushes the
  teaser down; mobile CLS on `/` fell from 0.11-0.27 to 0.05-0.20.
  `v2-redesign` was merged into `main` and tagged `v2.0`. The review pack and
  the author's phone checklist are in `build_instructions/review/stage10/`.
- **Stage 10b — post-launch polish (2026-10-26), `v2.0.1`.** Six of stage
  10's non-blocking items, each in its own commit:
  - **Share card.** `tools/build_og_card.py` builds it from the teaser's
    frame 0, with no timing or speed number. `build_web_assets.py` no longer
    builds a card.
  - **Fonts.** Self-hosted in `assets/fonts/` (latin Poppins + Inter, OFL),
    preloaded, with metric-matched fallbacks. There are now zero third-party
    requests, and `audit_claims.py` checks that. Lighthouse mobile CLS on `/`
    is 0.000 in 5 of 5 runs.
  - **Demo 3 on touch.** The slider moves only once a sideways drag is
    recognised.
  - **`/details/`** honours Save-Data, with 0 video bytes.
  - **Poster size label** is now decimal: 16 MB.
  - **Film poster** is the Four gains card.

  Review pack: `build_instructions/review/stage10b/`.
- **Stage v2.1-A — one column and the question (2026-10-26).** On branch
  `v2.1`, not pushed. Every block on `/` and `/details/` now shares one
  960 px column (viewport − 32 px below), judged by visible edges
  (`tools/measure_edges.py`); the title's ink meets both column edges at every
  width, the narrow fallback's two lines too. The top half of the paper's
  Fig. 1 sits between the buttons and the teaser (two stacked crops on
  phones, `tools/build_fig1_question.py`). `/details/` fetches no video under
  reduced motion. Budgets 420 words / 6 media. Review pack:
  `build_instructions/review/v21A/`.
- **Stage v2.1-C — the cube slicer (2026-10-26).** On branch `v2.1`, not
  pushed. Directly under the teaser, in its own band (`#slicer`): three linked
  time slices of the Fig. 1 cubes (one brightness mapping, fixed from the gold
  cube) over one raw-count histogram, four data-picked presets, pooling and
  range. Nothing of it loads until the reader scrolls near it; a pixel-exact
  still stands in until then; Save-Data gets a button. `page_budget.py` now
  reports `.mars-ui` control text separately (prose 420/420, media 6/6);
  `build_slicer_data.py --check` joins the gates. Review pack:
  `build_instructions/review/v21C/`.
- **Stage v2.1-D — land the teaser, guiding sentence, layout fixes
  (2026-10-26).** On branch `v2.1`, not pushed. v2.1-B's re-cut teaser
  (1920 x 484 / 960 x 242; the cubes reach the column edges, the label row is
  centred under them; the share card rebuilt from its frame 0, `?v=3`); the
  teaser's guiding sentence; a balanced two-line title at <= 600 px; Demo 3 as
  a 400 px slider beside a side panel (toggle, test-set numbers, ground truth);
  Demo 2's chart about 376 px tall. In short and the BibTeX note trimmed: prose
  419/420. Review pack: `build_instructions/review/v21D/`.
- **Stage v2.1-E — independent review, merge and launch (2026-10-27),
  `v2.1`.** A session that built none of v2.1 re-measured it: the twelve
  non-negotiables per page (Fig. 1's burned-in text, the teaser labels, both
  guiding sentences, the slicer, the trimmed In short, the share card); a
  number-provenance table for `/`; the slicer's readouts recomputed from
  `assets/data/slicer/` with independent code (four presets, three pools, and
  six further pixels incl. border and corners: all match); the teaser stepped
  every 0.5 s in all four encodes; all nine gates; Chrome and Firefox at
  twelve widths on both pages; Lighthouse mobile and desktop. No rule
  violation and no defect needing a fix. `v2.1` was merged into `main`
  (`--no-ff`) and tagged `v2.1`. Review pack and the author's v2.1 phone
  checklist: `build_instructions/review/v21E/`.
- **Stage v2.2-A — compact hero, demo-first order, the In short band
  (2026-10-28).** On branch `v2.2-dev`, not pushed. The hero is the approved
  "Compact" mock (smaller buttons with icons, "Code coming soon" as plain
  text), so the teaser's label row ends at 653 px at 1280 x 800. Order: hero,
  teaser, slicer, then a mint In short band holding the 63-word paragraph and
  the paper's Fig. 1 top half without its question (removed from the vector
  PDF by `tools/build_fig1_context.py`: 0 px changed outside that region),
  lazy by script. The four gains strip is gone (`audit_claims.py` retires its
  order check for `/`). New copy from guide §0.7. Prose 458/520, media 6/9.
  Review pack: `build_instructions/review/v22A/`.
- **Stage v2.2-B — the Efficiency module (2026-10-28).** On branch
  `v2.2-dev`, not pushed. `article#demo-efficiency` sits between Accuracy and
  Downstream: the approved concept as two inline SVGs (wide, and a stacked
  phone layout at ≤ 600 px), animated by `js/mars-efficiency.js` only while on
  screen and the tab is visible; reduced motion draws the end state once. Its
  note carries 105 MB / 108 GB, the "one table per sensor configuration"
  phrase and "At fixed S and B", all checked by `audit_claims.py`. Smallest
  text 12.5 px at the 960 px column, 12.5 px at 375. CLS 0. Prose 502/520,
  media 7/9. Review pack: `build_instructions/review/v22B/`.
- **Stage v2.2-C — Downstream and the count-model ablation (2026-10-28).**
  On branch `v2.2-dev`, not pushed. `#demo-downstream` is now *Ignoring dead
  time biases downstream networks*: the Poisson-trained vs MaRS-trained slider
  and the ground truth as two equal squares, the test-set numbers as chips on
  the image corners, and on phones a *Hold to see ground truth* button
  (pointer, touch, Space / Enter; a screen reader's click toggles it). New
  `#demo-ablation`, *Why an accurate count model matters*: a dumbbell chart
  (val vs test for the Renewal, Zhang et al. and MaRS count models, drawn by
  `js/mars-ablation.js` from a visually hidden table) and four tiles, with
  the footnote that there is no separate Renewal or Zhang et al. simulator.
  `audit_claims.py` checks the table, captions and chips against
  PROJECT_BRIEF §3.5 and requires the footnote. Prose 612/612 (limit pinned
  by the author), media 8/9. CLS 0. Review pack:
  `build_instructions/review/v22C/`.
- **Stage v2.2-P — the phone pass (2026-10-28).** On branch `v2.2-dev`, not
  pushed. `/` at ≤ 600 px takes the approved phone mock's scale: leads and In
  short 16 px, smaller hero and module buttons, 1.6rem bands, teaser labels as
  name + time (descriptors visually hidden, still read and counted), the Fig. 1
  inference crop re-cut tight (`fig1_context_infer_tight*`, no arrow, no blank
  band) at 68 % of the card. Efficiency: the stacked SVG up to 971 px (the wide
  one's text reaches 12 px only from there), 914 units tall (was 1116), 30
  drawn frames/s. Demo 2: a phone chart (`demo_count_phone.svg`, ≥ 200 px) and
  its words now schematic, so the word limit is re-pinned at 600. Ablation:
  each val ring drawn above its test dot. No copy changed; desktop pixel-
  identical outside the dumbbell. Page at 390 px 8149 → 7182 px. Review pack:
  `build_instructions/review/v22P/`.
- **Stage v2.2-D — copy pass and cleanup (2026-10-29).** On branch
  `v2.2-dev`, not pushed. The author's copy: the Accuracy title loses its full
  stop, the slicer eyebrow is *Cube slicer · Visualize dead-time effects*, the
  Efficiency note reads *So one table per sensor configuration, reused for
  every pixel and depth, is 105 MB instead of 108 GB.* (`audit_claims.py` now
  requires #1's phrase contiguous on `/`), and the BibTeX note is gone (the
  entry is final). Every "—", "–" and ";" outside code on `/` (title, meta,
  alt, aria, the slicer's load-failure text, the Accuracy caption and the
  limitations line) became a full stop or comma. Word limit re-pinned
  at 598. Removed: the unused `.mars-btn.is-soon` / `.mars-btn__soon` and
  `.mars-closing__note` CSS, `fig1_question*`, v2.2-A's `fig1_context_acq*` and
  `fig1_context_infer*`, `tools/build_fig1_question.py`. The phone acquisition
  crop is re-cut before the arrow (`fig1_context_acq_tight*`). Review pack:
  `build_instructions/review/v22D/`.
- **Stage v2.2-E — independent review, merge and launch (2026-10-29),
  `v2.2`.** A session that built none of v2.2 re-measured it: the twelve
  non-negotiables on `/` with the Accuracy title's "first analytic",
  Downstream's "fails / works" and the ablation's "closer to the truth"
  traced to paper lines; a number-provenance table; the slicer readouts
  recomputed from the shipped data (exact); the Efficiency schematic stepped
  every 0.5 s under a fake clock in both layouts (no number, no clock, steps
  in order); all nine gates; Chrome and Firefox at twelve widths on both
  pages; keyboard, touch and the hold button; cold-load bytes; Lighthouse.
  Two commits: the page title with a colon (author-approved) and a visible
  focus ring on the film player (`.mars-video__player:focus-visible`, the
  frame's `overflow: hidden` had clipped it). Merged into `main` (`--no-ff`)
  and tagged `v2.2`. Review pack and the author's v2.2 phone checklist:
  `build_instructions/review/v22E/`.
- **Stage v2.3-A — teaser caption, slicer preset hints and notes, In short
  reordered (2026-10-30).** On branch `v2.3-dev`, not pushed. Guide §0.8's
  copy: the teaser tagline is gone and its guide is the whole caption (two
  lines at ≥ 900 px, one sentence each); the slicer presets read *Try a pixel*
  [Bright surface] [Dim surface] *or a moment* [Just after the peak] [Before
  the peak], with one aria-live note under them that follows the selected
  preset and empties, keeping its height, on a manual pick
  (`build_slicer_data.py` holds the four sentences and checks each claim on
  the data); *In short* is heading → Fig. 1 card with its new three-sentence
  caption → the paragraph. Word limit re-pinned at 604 (tagline −8, caption
  +14). Review pack: `build_instructions/review/v23A/`.
- **Stage v2.3-B — result tiles pipeline, Downstream with SBR 1.0, the slicer
  pool fix (2026-10-30).** On branch `v2.3-dev`, not pushed. A slicer preset
  now also sets Pool to 3 × 3 (the view its note was checked at), and a real
  pool change empties the note. `tools/build_result_tiles.py` builds all 20
  result tiles (both SBRs, both maps) from the paper's own sources into
  `assets/img/res/` with a provenance file; its `--check` is the tenth gate.
  Downstream shows SBR 0.6 and SBR 1.0 side by side (guide §0.8): each a
  header with a dark rule, a ground-truth square and a Poisson | MaRS slider
  with its test-set numbers as captions; the two sliders are linked; phones
  show the two sliders side by side with one *Hold to see ground truth*. The
  note under the module and the image chips are gone. `audit_claims.py` parses
  both PROJECT_BRIEF §3.5 tables and checks all eight caption values. Word
  limit re-pinned at 599. Review pack: `build_instructions/review/v23B/`.
- **Stage v2.3-C — the Ablation with SBR 1.0 and the zoom rows (2026-10-30).**
  On branch `v2.3-dev`, not pushed. Guide §0.8: the new lead (*The MaRS count
  model gives the best results on gold-standard data at both SBR levels.*),
  which `audit_claims.py` checks as a rule on all four test numbers; a
  two-panel dumbbell (SBR 0.6 | SBR 1.0, stacked on phones) drawn from two
  visually hidden tables; one zoom row per SBR in the style of InvProp's
  "Baseline Comparisons": the ground truth holds a draggable window of ¼ of
  its area (mouse, touch and keyboard) and the Renewal, Zhang et al. and MaRS
  count panes show that window at 2× from `assets/img/res/`, with their test
  values. Phones show one zoom row at a time behind an SBR toggle, 2 × 2. The
  footnote loses its last sentence; the old tiles and their CSS are gone from
  `/`. Word limit re-pinned at 609. Review pack:
  `build_instructions/review/v23C/`.
- **Stage v2.3-D — independent review, merge and launch (2026-10-30),
  `v2.3`.** A session that built none of v2.3 re-measured it: the twelve
  non-negotiables on `/`, with the Ablation lead (all four test numbers) and
  Downstream's "fails / works" at both SBRs traced to paper lines; the four
  slicer notes' counts recomputed from the shipped data with independent code
  (814 / 282 / 293, 355 / 158 / 160, 69 / 0 / 0, 4 / 4 / 5: exact); every
  SBR 1.0 value read off the rendered page in both modes; the 20 result tiles
  checked independently against the read-only sources (reflectivity equal to
  the figure's pixels, depth equal to matplotlib's viridis with one GT range
  per scene) and the zoom panes pixel-sampled; a number-provenance table; all
  ten gates; Chrome and Firefox at twelve widths on both pages; keyboard,
  touch and the hold button; cold-load bytes; Lighthouse. No rule violation
  and no defect to fix. Merged into `main` (`--no-ff`) and tagged `v2.3`.
  Review pack and the author's v2.3 phone checklist:
  `build_instructions/review/v23D/`.
- **Stage v2.4-A — independent sliders, averages notes, Ablation originals and
  zoom rows (2026-10-31).** On branch `v2.4-dev`, not pushed. Guide §0.9: the
  Downstream sliders are unlinked (mouse, touch and keyboard each move one);
  *Values are test-set averages.* under Downstream and at the end of the
  Ablation footnote; the Ablation captions are names only, and
  `audit_claims.py` now fails on a number in any image caption; each SBR block
  is a row of the four originals (the window on the ground truth only), the
  `.mars-ui` label *2× zoom of the box*, and a row of four 2× zooms in the same
  columns; phones pair each original with its zoom (CSS grid `order`). The
  README's SBR wording now names SBR 0.6 and SBR 1.0. Word limit re-pinned at
  605. Review pack: `build_instructions/review/v24A/`.
- **Stage v2.4-B — independent review, merge and launch (2026-10-31),
  `v2.4`.** A session that built none of v2.4 re-measured it: the twelve
  non-negotiables on `/`, with both *Values are test-set averages.* notes
  traced to the paper (the supplement's 14-scene test set; 7 of the 8 pictured
  depth maps' own RMSEs differ from the values shown) and the unchanged Ablation lead
  re-checked on the four test numbers; no digit under any Ablation image, both
  modes; the rendered text of `/` diffed against `v2.3` (only the §0.9
  changes); the zoom panes pixel-sampled with independent code (10 window
  positions per block, 1280 and 390, every pane closest to its own method's
  window region); sliders, hold, window, swipes, phone pairs and toggle by
  mouse, touch and keyboard; the accessibility tree after `display: contents`
  (the originals stay a list of four); one request per tile, 0 on a cold
  load; all ten gates; Chrome and Firefox at thirteen widths on both pages;
  Lighthouse. Merged into `main` (`--no-ff`) and tagged `v2.4`. Review pack
  and the author's v2.4 phone checklist: `build_instructions/review/v24B/`.
- **Stage 03-A — lookup tables for the Single-pixel explorer (2026-12-09).**
  On branch `demo-lab-dev`, not pushed. No page changes: `/demos/` still says
  coming soon and nothing requests the new files. Calibrated on the author's
  workstation against the paper's stored predictions (700 points, all inside
  tolerance T at 4000 model states), the paper's atlas, the package's
  reference simulator and a 2×-finer model; exported 21 tables (10.03 MB) and
  their manifest into `demos/data/tables/`; wrote the lookup rule once in
  numpy (`tools/explorer_model.py`) and 371 parity fixtures for 03-B's
  JavaScript. Three changes to the plan, each measured and approved by the
  author: the timing PMF is mixed with the bilinear weights times each
  corner's `1/μ` (plain bilinear was up to 16.5 % of the peak off near
  `S` = 0); grid lines 0.95 on `S` and `B` and `B` = 0.07, 0.14 were added;
  the encoder keeps the decoded sum (plain rounding left one table 1.1e-4
  from 1). The 5 ns pulse's delay range is 20.8 to 79.2 ns. New gate
  `tools/export_explorer_tables.py --check`, the eleventh; it prints one
  reported failure outside T (the 1e-12 roll bound). Review pack:
  `build_instructions/review/03A/`.
- **Stage 03-B — the Single-pixel explorer (2026-12-09).** On branch
  `demo-lab-dev`, not pushed. `/demos/` now holds two demos: the *Single-pixel
  explorer*, live on 03-A's tables, and the *Scene simulator*, coming soon;
  the three old placeholders and the caveat line are gone. The lookup rule
  is written once more, in JavaScript (`demos/js/explorer-model.js`), the
  one file the page and the new twelfth gate (`tools/check_explorer_parity.js`)
  both load; the gate reproduces all 371 fixtures. Every read-out shows the
  stage's displayed precision. Phones get a control dock at the bottom of the
  screen. The demo lab self-hosts IBM Plex Sans and STIX Two Text Italic
  (59,868 bytes), loaded by `/demos/` only. `/` links to `/demos/` in three
  places (a nav pill, a line in the Accuracy module, the first *Go deeper*
  item); the auditor checks those three and the demo lab's copy, and the
  prose limit is re-pinned at 621. 03-A's `--check` no longer prints a
  reported failure: the author restated M6's roll bound as the eigen-solver's
  tolerance, 1e-8. Review pack: `build_instructions/review/03B/`.
- **Stage 03-C — independent review, merge and launch (2026-12-17), `v3.0`.**
  A session that built none of the demo lab re-measured it. Fixed: the
  *Around the delay* axis title, cut at widths from 641 to 1151 px and on a
  phone held sideways (the detail plot is now at least 204 px wide), the
  count plot's last tick label past the canvas, overlapping count tick labels at six- and seven-digit counts, and
  the Poisson box over the y-axis labels at 320 px; the twelfth gate now
  also tests every format rule and the timing sentence. Checked with code of
  its own: the 12 example states against the package directly, 50 off-grid
  settings against `tools/explorer_model.py`, delay invariance at 30
  settings over their whole delay range (5,490 steps), the copy against guide §0.10, all twelve gates and
  eight mutations of its own, Chrome, Firefox and WebKit (the phone dock and
  the table loading included), `/` against `v2.4` (only the three links) and
  `/details/` pixel-identical. Merged into `main` (`--no-ff`) and tagged
  `v3.0`. Review pack and the author's phone checklist:
  `build_instructions/review/03C/`.
- **Stage 03-D — hotfix `v3.0.1` (2026-12-23).** Two defects 03-C found on
  phones, fixed in one commit each (`demos/css/explorer.css`,
  `demos/js/explorer.js`): the first-load jump (R9; with `explorer.js` held
  after the first paint the *Registration time* card moved 330 px, CLS 0.156
  to 0.166; now 0 px at the six phone sizes in Chrome, Firefox and WebKit,
  and CLS 0 in Chrome at all ten sizes measured)
  and the Poisson box over the count curve (R1; 242 of 988 states with a
  box, now 0; the plot's top is raised only where the curve met the box).
  Measured with 03-C's scripts before and after: the canvas text check 0 in
  three engines, the 62 states' read-outs byte-identical, 1280 px
  pixel-identical in the 67 states, rotation, resizing and the Scene
  simulator as in `v3.0`, all twelve gates. Merged into `main` (`--no-ff`)
  and tagged `v3.0.1`. Review pack: `build_instructions/review/03D/`.
- **Stage SS-A — the Scene simulator's engine (2026-12-28), no page change.**
  The scene rule, a grey-PNG reader for 8 and 16 bits and the sampler, defined
  in `tools/scene_model.py` and mirrored in `demos/js/scene-model.js`; four
  example scenes from the Middlebury stereo datasets; the thirteenth gate
  (bit equality with the Python fixtures) and the fourteenth (the example
  scenes). The same cube comes out of Python, Node, Chrome, Firefox and
  WebKit. Branch `scene-sim-dev`, not pushed. Measurements and review pack:
  `build_instructions/review/SSA/`.
- **Stage SS-B — the Scene simulator's page (2026-12-28).** `#demo-1` of
  `/demos/`: a visitor uploads an image and its depth map or picks an example,
  sets the sensor, and looks into the histogram cube MaRS samples in Web
  Workers. First, SS-A's leftovers: the thirteenth gate bounds the sampled
  mean against the rounded draw, the range of a depth map runs from its 0.5th
  to its 99.5th percentile in both model files, and *Moebius* replaces *Cones*.
  The auditor checks the new panel and its scripts. Two lines of `explorer.js`
  changed: its focus handler no longer acts while the simulator is shown, and
  its plots are drawn when it is shown after the page was opened at `#demo-1`.
  The explorer's read-outs, `/` and `/details/` are unchanged. Branch
  `scene-sim-dev`, not pushed. Review pack: `build_instructions/review/SSB/`.
- **Stage SS-C — independent review, merge and launch, `v3.1` (2026-12-29).**
  The two changes carried from SS-B's acceptance (the sentence for an example
  that does not load, the hidden read-out emptied while its table is not
  there) and one defect found in review (the examples' names and pictures ran
  up to 8.7 px past their buttons below 360 px). The numbers, the copy, the
  requests of a visit with uploads, the phone dock and the regression against
  `v3.0.1` were measured again in Chrome, Firefox and WebKit. Merged into
  `main` (`--no-ff`) and tagged `v3.1`. Review pack:
  `build_instructions/review/SSC/`.
- **Stage SS-D2 — depth from one image: the engine (2026-12-29), no page
  change.** `demos/depth/` with Depth Anything V2 Small (`V16S`) and the
  CPU-only `onnxruntime-web` 1.31.1, their licence texts, a notice and a
  manifest; the rule before and after the model in `tools/depth_model.py` and
  `demos/js/depth-model.js`; the loader and the Worker; the fifteenth gate,
  which runs the committed model in Node. The output's bytes and the delay map
  are the same in Node, Chrome, Firefox and WebKit. No estimate below an input
  of 210 × 98 pixels. Branch `depth-dev`, not pushed. Review pack:
  `build_instructions/review/SSD2/`.
- **Stage SS-D3 — depth from one image: the page (2026-12-29).** The button in
  the notice of an image without a depth map, the percentage of the download,
  the estimate in the scene, the two refusals, giving up, a depth map uploaded
  afterwards, and the credit line in the panel's foot. The engine is unchanged.
  The page's cube for an estimated scene is the Python reference's, bit for
  bit, in Chrome, Firefox and WebKit. The auditor checks the new strings.
  Branch `depth-dev`, not pushed. Review pack:
  `build_instructions/review/SSD3/`.
- **Stage SS-D4 — depth from one image: independent review, merge and launch,
  `v3.2` (2026-12-30).** The four changes named in the `v3.2` paragraph above,
  each its own commit. The claims, the copy, the numbers, the requests, the
  faults, the phone layout and the regression against `v3.1` were measured
  again in Chrome, Firefox and WebKit. Merged into `main` (`--no-ff`) and
  tagged `v3.2`. Review pack: `build_instructions/review/SSD4/`.
