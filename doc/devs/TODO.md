# RubyQuill — Future Features (Parked During Active Writing)

## High Value / Next Sprint
- [x] **Chapter Edit (manuscript):** Continuous edit of one manuscript chapter with scene dividers, lineage write-back, and Insert Break as a real split. Section and front/back matter stay single-scene.
- [x] **Insert major break and page break:** Major break splits at the caret and inserts a binder leaf (Chapter Edit: major divider). Page break stays in-scene (`hr data-rq-break="page"`); compile uses CSS `break-before: page`.
- [x] **Chrome polish:** Table tab groups Add table / Set header / Delete, then row, column, and merge/split, with separators. Header uses Scene and Chapter icons, a Light page on/off switch, and Match system / Light / Dark icons. Revision Compare uses the difference icon.
- [ ] **Scrivenings Mode (Section / matter continuous view):** Extend continuous edit beyond one manuscript chapter.
- [ ] **Milestone 4 Compiler & Export:** HTML book zip + EPUB (done in slice) → `.docx` later; blog HTML profile; polished backup/restore UX. (Image greyscale/bw for EPUB deferred — leave conversion to the reading system until RS support improves; print image transforms live under **Print PDF** below.)
- [x] **EPUB color emoji (blackrenderer):** Used clusters render from the COLRv1 master to 1em SVGs. The image `alt` is the cluster.
- [x] **Restore Points + Revision Compare (scene):** RP index on Save/Close/Compare; document-level del/ins decorations with linked one-click revert.
- [ ] **Project-wide / multi-scene restore & compare:** Roll back binder structure or compare across many scenes from one RP.
- [ ] **Binder plate leaves (verso / illustration pages):** Break-like ordered nodes under section or chapter (`type: plate`) with an `assets/images/…` path and `placement: verso | auto | standalone`. Compile: HTML/EPUB emit an illustration page in spine order (no forced blanks); Typst PDF applies verso forcing and blank rectos so openers can land on the right. Distinct from chapter/section folder `header_image` and project `default_chapter_header_image`. **Section `header_image`** (opener chrome) lands with this work.

## Print PDF (Typst) — locked decisions for implementation

Product direction: own a print-ready interior PDF (fonts stay embedded) rather than treating RubyQuill as IDE-only and pushing authors to paid formatters. One PDF should upload to **both KDP and IngramSpark** (`pod_profile: kdp_ingramspark` = max of both margin rules). EPUB stays RGB masters as-is.

### Trim presets
- [ ] **Typst PDF trim presets + dual POD margins:** Compile settings (`print.trim_id`, optional custom W×H, `bleed`, page-count tier for inside gutter). Emit `#set page(width, height, margin, binding: left)` (bleed on top/bottom/outside only — never bind edge).

| `trim_id` | Label | Trim (in) | Trim (mm) | Bleed page* (in) | Notes |
|-----------|--------|-----------|-----------|------------------|--------|
| `mass_market` | Mass market | 4.25 × 7 | 108 × 178 | 4.375 × 7.25 | Pocket / MM paperback |
| `digest` | Digest | 5 × 8 | 127 × 203 | 5.125 × 8.25 | Common indie digest |
| `b_format` | B-format (UK) | 5.06 × 7.81 | 129 × 198 | 5.185 × 8.06 | IngramSpark / UK trade |
| `a5` | A5 | 5.83 × 8.27 | 148 × 210 | 5.955 × 8.52 | ISO; Typst `paper: "a5"` ok |
| `trade` | Trade | 6 × 9 | 152 × 229 | 6.125 × 9.25 | Default US trade PB/HC |
| `royal` | Royal / large HC | 6.14 × 9.21 | 156 × 234 | 6.265 × 9.46 | Royal 8vo; jacketed HC on IS |
| `large_print` | Large print | 7 × 10 | 178 × 254 | 7.125 × 10.25 | Pair with ~16 pt body / generous leading |
| `custom` | Custom | W × H | — | +0.125″ on 3 outer edges | Must be accepted by both printers |

\*Bleed = +0.125″ on top, bottom, and **outside** only. Non-bleed interiors use trim as PDF page size.

### Dual-upload margins (no-bleed text; max of KDP + IngramSpark)

| Side | Value |
|------|--------|
| Outside, top, bottom | **0.5″ (13 mm)** (IngramSpark floor; beats KDP’s 0.25″) |
| Inside (bind) | **max(0.625″ IS practical, KDP page-count gutter)** |

| Page count | KDP inside | IS practical (0.5″ + 0.125″ strip) | **Dual PDF inside** |
|------------|------------|-------------------------------------|---------------------|
| 24–150 | 0.375″ | 0.625″ | **0.625″** |
| 151–300 | 0.500″ | 0.625″ | **0.625″** |
| 301–500 | 0.625″ | 0.625″ | **0.625″** |
| 501–700 | 0.750″ | 0.625″ | **0.750″** |
| 701–828 | 0.875″ | 0.625″ | **0.875″** |

Default for typical novels (&lt;500 pp): `inside: 0.625in`, `outside/y: 0.5in`. Estimate pages → pick tier → layout; if final count crosses a KDP band, bump inside and recompile once. `large_print` uses the same gutter table (type size is a style override, not a different margin pack).

### Images & color (PDF path)
- [x] **Upload: optimize file size (default on):** UI checkbox **“Optimize file size”** (default checked; remember in `sessionStorage`). Form field `optimize` on `POST …/assets/images`.
  - `optimize=false` → sync **200**, store bytes unchanged (`save_image`).
  - `optimize=true` (default if omitted) → async job **202** `{ job_id, job }`; staging under `_exports/asset_optimize/<job_id>/`; poll `GET …/assets/images/jobs/{job_id}`; WS `asset_optimize_progress` (same fan-out as compile).
  - Pipeline: **Pillow** (decode / palette / MAE quality gate) + **pyoxipng** (`oxipng.optimize_from_memory`, level=2). Skip `.svg` / leave `.gif`. Masters replaced in place with the winning candidate (JPEG→PNG-8 allowed when gate passes). No unconditional 8-bit indexed — keep palette only if size drops and downscaled MAE ≤ 1.
- [x] **Binder Images UX + soft-delete:** Click selects; insert via DnD or context menu; double-click preview (~25vw) with Insert / Trash; `DELETE …/assets/images/{name}` moves binary to `_trash/assets/images/` + `{id}.image.json`; restore/empty via unified trash.
- [ ] **CMYK conversion for print PDF (Pillow + ICC):** At compile, convert referenced rasters for the PDF workdir; do not rewrite masters. Greyscale books → 8-bit grey; color print → RGB→CMYK via LittleCMS (`PIL.ImageCms.profileToProfile`). Typst `cmyk()` for fills/text where ink values matter; Typst does **not** yet own a full ICC output-intent pipeline — RubyQuill owns image separation.

  **ICC / 240% TAC notes (implementation reference):**
  - Target default: **~240% total area coverage** (newsprint / CRPC1-class), not SWOP/GRACoL coated (~300%+).
  - **Do not** ship [saucecontrol Compact-ICC](https://github.com/saucecontrol/Compact-ICC-Profiles) `CGATS001Compat-v2-micro.icc` as the separator — it is CC0 but **CMYK→display only** (no B2A / cannot convert *to* CMYK).
  - Pillow `ImageCms.createProfile()` only builds sRGB/Lab/XYZ; always `getOpenProfile(path)` for print CMYK.
  - Prefer a **CC0-friendly** separator built from public ISO/CGATS data (e.g. [amethyst-cmyk-icc-profiles](https://github.com/pmjdebruijn/amethyst-cmyk-icc-profiles) / Argyll `colprof` with GRACoL 2013 Newspaper / CRPC1 at **240% TAC**), vendored or built in release — verify the artifact’s copyright tag.
  - Adobe / Idealliance profiles (US Web Uncoated, SWOP, GRACoL, FOGRA) are usable under their bundling/share terms but are **not** CC0; optional secondary presets later if license paperwork is acceptable.
  - Export setting: named preset (default 240% newspaper/CRPC1) and/or path to a user ICC; embed/convert in job workdir only.
- [ ] **EPUB images:** no greyscale/bw/CMYK variants; no `<picture>`/`(monochrome)` imagesets (RS support too weak for e-ink targeting). Ship RGB; leave panel conversion to the reader until software improves.

## Recovery Kit Enhancements
- [ ] Format Story Bible cards (Characters, Locations, Lore) into an appendix in the emergency recovery HTML output.
- [ ] Rewrite relative `assets/images/` paths in the recovery HTML output so images render inline when opened locally.

## Packaging & v1.0 Prep
**1.0 gate:** DOCX export + local Windows installer (desktop wrapper). HTML/EPUB and container/browser distribution ship in 0.5.x.
- [ ] `.docx` writer (Milestone 4 remainder; no ODT).
- [x] Single-container image (`Containerfile`) + FastAPI static `frontend/dist` mount.
- [ ] Tauri (or equivalent) desktop wrapper — Windows installer required for 1.0; macOS nice-to-have.
- [ ] Code audit & cleanup pass (simplify vibe-coded route handlers, path-traversal assertions).

## v1.5 / v2.0
- [ ] OIDC Authentication (Google, Microsoft, Discord, generic OIDC discovery URL) + Reverse Proxy header mode.
- [ ] AI Assistant Integration (OpenAI / Gemini / Claude / local Ollama) with BFS Lorebook context & Markdown paste sanitizer.
