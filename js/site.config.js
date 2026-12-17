/* MaRS project site — every external / asset URL in one place.
 *
 * WHY THIS FILE EXISTS
 * --------------------
 * The launch-blocking open questions (arXiv ID, code release + licence, video
 * hosting, whether the paper PDF is cleared for public posting) are all just
 * URLs. Keeping them here means stage 06 resolves them by editing ONE file
 * instead of hunting through markup.
 *
 * THE NULL RULE — this is a non-negotiable, not a convenience
 * -----------------------------------------------------------
 * A `null` URL renders a NON-CLICKABLE, muted, outlined pill with ` · soon`
 * appended to its label. It never renders `href="#"` and never renders a link
 * to a missing file. `tools/audit_claims.py` greps for `href="#"` and fails if
 * it finds any.
 *
 * Status of each field is recorded below. Update the status comment when you
 * change a value, so the next session can tell decided-null from not-yet-asked.
 *
 * THE STUB GATE (added stage 1.5)
 * ------------------------------
 * `sections` is the ordered registry of the six content bands that stage 02
 * fills. `sectionsLive` is the subset that is FINISHED and therefore rendered.
 * A section not in `sectionsLive` has BOTH its band and its nav anchor removed
 * from the DOM by js/mars-sections.js — it is never merely display:none'd with
 * a heading left floating, and it never leaves a nav link scrolling to nothing.
 *
 * TO TURN A SECTION ON (this is the whole procedure):
 *   1. write the section's content into its <section> in index.html;
 *   2. add its id to `sectionsLive` below.
 * Nothing else. The nav anchor comes back on its own.
 */
window.MARS_CONFIG = {
  /* paperPdf — WIRED UP 2026-09-07 (stage 1.5). `paper/main.pdf` arrived at
     25.26 MB, which is far too heavy for the hero's primary button on
     conference wifi, so it gets the same two-copy treatment as the poster:
     a 2.97 MB web copy (300 dpi, lossless — see build_web_assets.py for why
     not JPEG) as the primary target, and the untouched original behind a
     secondary full-resolution link. Setting this non-null is also what makes
     the Paper button the hero's filled AGED primary again. */
  paperPdf: "assets/docs/mars_paper.pdf",
  paperPdfFull: "assets/docs/mars_paper_full.pdf",
  paperPdfFullLabel: "paper (25 MB)",

  /* arxivUrl — E4 RESOLVED 2026-09-14. The author supplied 2512.04924 and it
     was verified against arxiv.org before being wired up here, because the
     ID arrived hedged ("I think this is the arxiv id") and a hero button
     pointing at the wrong paper is worse than one that says `· soon`:
     arxiv.org/abs/2512.04924 returns the title "Markov-Renewal Single-Photon
     LiDAR Simulator" and all five authors in order, eess.SP. Public posting
     is therefore cleared by the arXiv record itself.

     `citation_pdf_url` deliberately still points at this site's own
     assets/docs/mars_paper.pdf rather than at arXiv — Google Scholar wants
     the host copy — and the arXiv link is carried in the JSON-LD as
     `sameAs` plus an `identifier` PropertyValue, and in a
     `citation_arxiv_id` meta tag. */
  arxivUrl: "https://arxiv.org/abs/2512.04924",

  /* codeUrl — open question E5, STILL OPEN at launch and knowingly deferred.
     Null until the release and the licence are decided, so the hero renders
     `Code · soon` as a non-clickable pill. PROJECT_BRIEF.md §7.7.2 is
     explicit that this is the right failure mode: the old placeholder page
     promised code, and "coming soon" beats linking to nothing. When it
     lands, set this AND add the licence line to the BibTeX/footer band. */
  codeUrl: null,

  /* Poster: web copy is the primary target (3.0 MB, 150 dpi raster); the
     full-resolution original is offered as a secondary link. Both size
     labels are DECIMAL MB from the files' real sizes (stage 10b; this one
     read "15 MB", which was MiB): paper 25,259,826 B -> 25 MB, poster
     16,059,248 B -> 16 MB. Re-check them if either file changes. */
  posterPdf: "assets/docs/mars_poster_web.pdf",
  posterPdfFull: "assets/docs/mars_poster_full.pdf",
  posterPdfFullLabel: "poster (16 MB)",

  /* Video: open question E3. "self" serves the 24 MB local copy in a lightbox;
     switching to "youtube" is a two-field change (videoMode + videoYoutubeId)
     and needs no markup edit. */
  videoMode: "self",                               // "self" | "youtube"
  videoSelfUrl: "assets/docs/mars_5min.mp4",
  videoYoutubeId: null,
  videoSrtUrl: "assets/docs/mars_5min.srt",

  /* videoVttUrl — ADDED 2026-09-12 (stage 04 task 0). Same cues as the .srt,
     in the one subtitle format a browser can actually render. `videoSrtUrl`
     stays: it is the sidecar people download. This one is wired into the
     player as <track kind="captions">, so the CC button in the video controls
     works. Keep the two in step — tools/retime_srt.py writes both. */
  videoVttUrl: "assets/docs/mars_5min.vtt",

  /* ---- stub gate (stage 1.5) — see the note above ---- */

  /* The six gate-able content bands, in document order. Each has a matching
     `data-mars-section="<id>"` on its <section> in index.html AND on its <li>
     in the nav. This registry exists so the head-time style that hides the
     gated bands can be written before the DOM is parsed — that is what stops
     an unfinished band from flashing on screen during load. */
  sections: ["motivation", "approach", "contributions",
             "theory", "simulator", "utility"],

  /* Finished and rendered. Empty at the 2026-09-07 conference launch: stage 01
     built these six as shells and stage 02 writes their content.

     PUBLISHED 2026-09-13 (stage 05 task 0c), on the author's decision recorded
     in WEBSITE_BUILD_STATUS.md §2. Five of the six go live. `motivation` stays
     out because its animation slot is 576 px tall and is essentially the whole
     band — it waits for anim_motivation_scaling, and stage 06 turns it on.
     Note `contributions` cannot go live without `theory`: its card links
     "Read the derivation" into it, and the gate would otherwise leave an
     orphan anchor.

     PUBLISHED IN FULL 2026-09-14 (stage 06 task 0). All six bands are live.
     `motivation` is FIRST in document order, so turning it on is what a
     visitor now meets immediately below the hero band; its animation landed
     with stage 05, which is what the hold was waiting for. */
  sectionsLive: ["motivation", "approach", "contributions", "theory",
                 "simulator", "utility"],

  /* ---- media gate (stage 1.5) ----
     The same idea one level down, and it exists for one concrete reason: a
     <video poster="..."> pointing at a file that is not there yet is fetched
     by the browser's preload scanner during parsing — before any script can
     intervene — and 404s. Five empty slots meant five 404s on every page load.

     So index.html carries the poster and source URLs as `data-poster` and
     `data-src`, and js/mars-media.js promotes them to real attributes only for
     the basenames listed here. A slot that is not listed keeps its labelled
     16:9 placeholder and requests nothing at all.

     STAGES 04 AND 05: drop your files into assets/media/ AND add the basename
     here. Both, or the slot stays a placeholder. The five contract basenames
     are anim_motivation_scaling, anim_theory_countlaw, anim_theory_covariance,
     anim_sim_pipeline and anim_sim_lut.

     The two Theory loops landed 2026-09-13 (stage 05 task 0c), re-rendered at
     §3.2's raised meaning-bearing type floor. ALL FIVE are live as of
     2026-09-14 (stage 06 task 0) — the contract is complete and this list
     should not shrink again. Note that as of stage 06 a listed basename no
     longer costs anything at page load: js/mars-media.js defers promotion and
     video.load() to the first IntersectionObserver hit (Q14), so a cold load
     fetches zero bytes of media and a closed switch panel fetches nothing
     until it is opened. */
  mediaAvailable: ["anim_motivation_scaling", "anim_theory_countlaw",
                   "anim_theory_covariance", "anim_sim_pipeline",
                   "anim_sim_lut"],

  projectPage: "https://mars-splidar.github.io/",
  /* demoLabUrl — the demo lab. Unlinked from v2 (stage 07) until stage
     03-B, when `/` began linking to it in three places (guide 0.10: the nav
     pill, the Accuracy module's line, Go deeper), each written as a plain
     href="demos/"; /details/ does not link to it. Kept so any future link
     has one place to read it from. */
  demoLabUrl: "demos/",
  contactEmail: "zhan5056@purdue.edu"
};

/* SUBDIRECTORY SAFETY — added stage 07, when /details/ arrived.
 *
 * Every relative URL above was written for ONE page at the site root, and the
 * scripts that consume them (mars-nav.js's hero buttons, its closing-band
 * "Read the paper" link, its data-mars-config-href rewrites) assign them to
 * an `href` as-is. Assigned from /details/, "assets/docs/mars_paper.pdf"
 * resolves to /details/assets/docs/mars_paper.pdf — a 404 that no gate sees,
 * because tools/check_links.py resolves config URLs against the site base,
 * not against the page that renders them.
 *
 * So resolve them here, ONCE, against the location of this very file, which
 * always sits in <site root>/js/. Every page — `/`, `/details/`, `/demos/` —
 * then receives absolute URLs and nothing downstream has to know which
 * directory it is in. Values stay written as relative paths above so the
 * file reads the same and the link checker's regex still finds them.
 * Null stays null (the null rule is untouched); absolute URLs pass through. */
(function (cfg) {
  "use strict";
  var me = document.currentScript;
  if (!me || !me.src || typeof URL !== "function") return;
  var root = new URL("../", me.src);
  ["paperPdf", "paperPdfFull", "posterPdf", "posterPdfFull", "videoSelfUrl",
   "videoSrtUrl", "videoVttUrl", "demoLabUrl"].forEach(function (key) {
    if (cfg[key]) cfg[key] = new URL(cfg[key], root).href;
  });
})(window.MARS_CONFIG);
