# Muse × OpenMotion Fusion

Date: 2026-11-29

Upstream projects:
- OpenMotion: https://github.com/nexu-io/openmotion
- HyperFrames: https://github.com/heygen-com/hyperframes

## Architecture decision

Integrate OpenMotion as an optional native motion-design project export. Do not
replace Muse's video factory, OpenFilm adapter, Remotion renderer, FFmpeg/FFprobe
quality checks, VideoProductBuilder, Commander, TaskQueue, or publication gate.

The formats are distinct. Muse's existing OpenFilm project uses film.html and
OpenFilm's frame contract. OpenMotion expects a native HyperFrames composition
whose entry point is index.html. Renaming film.html would not produce a valid
HyperFrames project.

## Implemented in this phase

- src/muse/openmotion_adapter.py writes a native index.html composition with
  timed footage, caption and audio clips.
- Media is copied into relative assets/ paths and inventoried with SHA-256.
  The manifest records source basenames, not absolute local paths.
- Motion.md records the canvas, shot timing, captions and audio timing.
- The verified-product exporter accepts engine="openmotion" and the existing
  CLI accepts --engine openmotion. The default remains OpenFilm.
- The export is an editable handoff only. It does not render, publish, grant
  publication approval, or launch an OpenMotion runtime.

## Usage

PowerShell:

muse-video-editable-export --products-root data/products --initiative-id ID --version VERSION --output-dir data/editable/PROJECT --engine openmotion

The ZIP contains index.html, assets/, Motion.md and
muse-openmotion-manifest.json. Import it into OpenMotion Studio using
All projects → Import projects. OpenMotion's importer adds default
hyperframes.json paths when the valid native project has no marker file.

## Phase 2 — implemented: native multi-shot restoration

- OpenMotion export now reads the verified product's `storyboard.json` scene order
  and `manifest.json` `scene_assets` records, then restores each archived
  `scenes/<name>.mp4` as a distinct footage clip.
- Each source member is checked against its recorded byte length and SHA-256
  while extracting. Unsafe archive paths, mismatched scene order/source names,
  invalid durations, over-limit media and incomplete multi-scene provenance fail
  closed. The existing product verifier remains the first integrity gate.
- Products with `motion.scene_timeline.scene_timings` use its exact
  `timeline_start_seconds`, `timeline_end_seconds`, transition in/out values
  and source order. Overlapping shots are assigned to separate lowest-free
  HyperFrames lanes; CSS paint order remains source shot order.
- A multi-scene product without the matching source clips is rejected instead
  of silently exporting the flattened master. A legacy single-scene product
  without archived scene footage still uses the verified final MP4 fallback.
- `hyperframes.json` is now included with the upstream schema URL and local
  `assets/` path configuration. `Motion.md` and the Muse manifest retain
  per-shot timing, source transition labels and track assignments.
- Pinned HyperFrames v0.9.7 Studio reads `data-transition-label` as a timeline
  label (`packages/studio/src/player/lib/timelineDOM.ts`); the label alone does
  not create a visual transition. Muse keeps overlap seconds in its manifest /
  Motion.md, emits no unknown `data-muse-transition-in/out` attributes, and
  explicitly retains `transition_visuals_applied=false` until a visual effect is
  manually created and verified in Studio.

## Reconnaissance: current responsibility split

| Layer | Existing evidence in Muse | OpenMotion integration decision | State |
|---|---|---|---|
| Reference analysis | `src/muse/scene_analysis.py` estimates local visual saliency, composition and motion heuristics; it does not perform semantic recognition | Feed only observed measurements and user-approved notes into a per-shot brief; keep guesses/unknown intervals labeled | 规划中 |
| Shot sources | `VideoProductBuilder.package_generated_clip` stores Wan source MP4s in `scenes/`, with storyboard order and SHA-256 provenance | Restore originals as separate native clips; reject missing multi-shot source records | 已验证（Muse tests） |
| Motion/timeline | `src/muse/remotion_motion.py` emits scene start/end, duration and transition in/out metadata | Preserve overlapping time windows and source labels; do not imply overlap metadata renders the transition | 已验证（Muse tests）；视觉转场已实现待验收 |
| Muse QA/product | `src/muse/video_qa.py` provides FFprobe, full FFmpeg decode, warnings and shot mapping; `src/muse/openmotion_render_qa.py` binds QA to source product, project tree and render hashes | Inspect Studio-returned MP4, map findings to shots and keep publication approval false | 已验证（真实 FFmpeg 测试片）；Studio 回流成片本身已实现待验收 |

## Phase 2 verification boundary

The QA bridge has a real-media integration test: it creates a short H.264 MP4
with the locally installed FFmpeg and passes it through Muse FFprobe plus complete
FFmpeg decode. Synthetic fixture bytes are used only for failure-path unit tests;
they are not counted as decode evidence. The Studio-returned production file still
requires the manual import/render checklist and a separate QA run.

No OpenMotion Studio importer, playback or render has been exercised in this
environment. A returned MP4 is not accepted merely because it exists: the bridge
binds the Muse source product, project-tree identity and rendered file SHA-256,
then maps warnings to shots. Technical QA does not include human visual/audio or
rights acceptance and never grants publication approval.
## B399 source and operator artifacts

- Four-column upstream source report (commit, paths, line numbers, blob SHA and unknowns): `reports/OPENMOTION_SOURCE_RECON_B399.md`.
- Pinned manual setup script (not run by Muse): `scripts/openmotion/Install-OpenMotionStudio.ps1`.
- Studio import/playback/export checklist and expected observations: `docs/OPENMOTION_STUDIO_IMPORT_CHECKLIST.md`.
- B399 delivery state: `docs/PROGRESS_B399_OPENMOTION_STUDIO_RENDER_QA.md`.

## Boundaries

- No OpenMotion Cloud MCP, OAuth, hosted generation API, paid provider or
  account token is needed to create the ZIP.
- No OpenMotion server, PostgreSQL, Redis, S3 service, Docker stack, npm
  dependency or Node installation is started by Muse.
- Muse Commander remains the sole scheduler and approval authority.
  OpenMotion is an optional editing destination, not another task queue.
- Muse's verified MP4 remains the source product. Editing the exported copy
  does not silently alter the verified source product.
- The initial composition contains deterministic native timed clips and
  captions. Additional transitions and kinetic typography can be authored
  in OpenMotion Studio; Muse does not claim to render them in this phase.
- The format target is pinned to HyperFrames 0.9.7, matching the version
  declared by the inspected OpenMotion dependency manifest.

## Acceptance still outstanding

Unit tests can prove the exporter's structure, timing, asset inventory,
source provenance and ZIP integrity. They cannot prove acceptance by a live
OpenMotion Studio importer or successful HyperFrames rendering. A real Studio
import, playback inspection and MP4 render/decode comparison remain separate
acceptance checks. This phase does not claim those external checks passed.
