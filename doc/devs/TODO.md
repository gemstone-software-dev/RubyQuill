# RubyQuill — Future Features (Parked During Active Writing)

## High Value / Next Sprint
- [x] **Chapter Edit (manuscript):** Continuous edit of one manuscript chapter with scene dividers, lineage write-back, and Insert Break as a real split. Section and front/back matter stay single-scene.
- [x] **Insert major break and page break:** Major break splits at the caret and inserts a binder leaf (Chapter Edit: major divider). Page break stays in-scene (`hr data-rq-break="page"`); compile uses CSS `break-before: page`.
- [x] **Chrome polish:** Table tab groups Add table / Set header / Delete, then row, column, and merge/split, with separators. Header uses Scene and Chapter icons, a Light page on/off switch, and Match system / Light / Dark icons. Revision Compare uses the difference icon.
- [ ] **Milestone 4 Compiler & Export:** HTML book zip + EPUB + DOCX (done in slice); blog HTML profile; polished backup/restore UX. (Image greyscale/bw for EPUB deferred — leave conversion to the reading system until RS support improves; print image transforms live under **Print PDF** below.)
- [x] **EPUB color emoji (blackrenderer):** Used clusters render from the COLRv1 master to 1em SVGs. The image `alt` is the cluster.
- [x] **Restore Points + Revision Compare (scene):** RP index on Save/Close/Compare; document-level del/ins decorations with linked one-click revert.
- [ ] **Project-wide / multi-scene restore & compare:** Roll back binder structure or compare across many scenes from one RP.
- [ ] **Binder plate leaves (verso / illustration pages):** Break-like ordered nodes under section or chapter (`type: plate`) with an `assets/images/…` path and `placement: verso | auto | standalone`. Compile: HTML/EPUB emit an illustration page in spine order (no forced blanks); Typst PDF applies verso forcing and blank rectos so openers can land on the right. Distinct from chapter/section folder `header_image` and project `default_chapter_header_image`. **Section `header_image`** (opener chrome) lands with this work.

## Print PDF (Typst) — locked decisions for implementation

Product direction: own a print-ready interior PDF (fonts stay embedded) rather than treating RubyQuill as IDE-only and pushing authors to paid formatters. One PDF should upload to **both KDP and IngramSpark** (`pod_profile: kdp_ingramspark` = max of both margin rules). EPUB stays RGB masters as-is.

### Trim presets
- [x] **Typst PDF trim presets + dual POD margins:** Compile settings (`print.trim_id`, optional custom W×H, `bleed`, page-count tier for inside gutter). Emit `#set page(width, height, margin, binding: left)` (bleed on top/bottom/outside only — never bind edge).

| `trim_id` | Group | Label | Trim (in) | Bleed page* (in) | Notes |
|-----------|--------|--------|-----------|------------------|--------|
| `pocket` | US Standard | Pocket Paperback | 4.25 × 7 | 4.375 × 7.25 | IS PB; KDP custom PB |
| `compact` | US Standard | Compact PB / HC | 5 × 8 | 5.125 × 8.25 | IS PB+HC, KDP PB |
| `digest` | US Standard | Classic Book Club HC / Trade | 5.5 × 8.5 | 5.625 × 8.75 | Dual PB+HC |
| `trade` | US Standard | Modern Trade HC / Large PB | 6 × 9 | 6.125 × 9.25 | Default |
| `b_format` | UK / International | B-Format (129 × 198 mm) | 5.06 × 7.81 | 5.185 × 8.06 | PB only |
| `a5` | UK / International | A5 (148 × 210 mm) | 5.83 × 8.27 | 5.955 × 8.52 | IS PB+HC; US KDP custom PB |
| `royal` | UK / International | Royal (156 × 234 mm) | 6.14 × 9.21 | 6.265 × 9.46 | Dual PB+HC; KDP large trim |
| `custom` | Custom | width × height, in or mm | W × H | +0.125″ on 3 outer edges | 4–8.5 × 6–11.69 in |

Export UI stores these under `print`. Typst page setup uses these values. 7×10 large print uses `custom`.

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

Default for typical novels (&lt;500 pp): `inside: 0.625in`, `outside/y: 0.5in`. Estimate pages → pick tier → layout; if final count crosses a KDP band, bump inside and recompile once. `large_print` uses the same gutter table and outside margin; top and bottom rise to `0.75in`.

### Images & color (PDF path)
- [x] **Upload: optimize file size (default on):** UI checkbox **“Optimize file size”** (default checked; remember in `sessionStorage`). Form field `optimize` on `POST …/assets/images`.
  - `optimize=false` → sync **200**, store bytes unchanged (`save_image`).
  - `optimize=true` (default if omitted) → async job **202** `{ job_id, job }`; staging under `_exports/asset_optimize/<job_id>/`; poll `GET …/assets/images/jobs/{job_id}`; WS `asset_optimize_progress` (same fan-out as compile).
  - Pipeline: **Pillow** only (decode / lossless PNG re-encode / palette / MAE quality gate). The lossless step skips 16-bit and animated PNGs. Skip `.svg` / leave `.gif`. Masters replaced in place with the winning candidate (JPEG→PNG-8 allowed when gate passes). No unconditional 8-bit indexed — keep palette only if size drops and downscaled MAE ≤ 1.
- [x] **Binder Images UX + soft-delete:** Click selects; insert via DnD or context menu; double-click preview (~25vw) with Insert / Trash; `DELETE …/assets/images/{name}` moves binary to `_trash/assets/images/` + `{id}.image.json`; restore/empty via unified trash.
- [x] **CMYK conversion for print PDF (Pillow + ICC):** Workdir prep converts referenced rasters; masters stay untouched. Greyscale books → 8-bit grey PNG; color print → RGB→CMYK JPEG via LittleCMS (`PIL.ImageCms.profileToProfile`) and vendored `CGATS21_CRPC1.icc`. SVG rasterizes with `resvg_py`. Core and project WOFF2 masters are instanced to TTF for Typst. Color interiors also subset Noto Color Emoji to used clusters; B&W stays the default and uses Noto Emoji. Print HTML rewrite shows external `http(s)`, `mailto`, `tel`, and `sms` destinations as URL notes by default (alpha markers at chapter end under a Links heading), with markdown text, inline URL replacement, and a back-matter Links page as options; optional 20 mm QR codes on that Links page; footnotes and xrefs stay unchanged. Typst `cmyk()` for fills/text where ink values matter; Typst does **not** yet own a full ICC output-intent pipeline — RubyQuill owns image separation.
- [x] **Typst layout / PDF 1.4 compile:** Job workdir `_exports/{job_id}/print/` holds prepared fonts and images. HTML IR converts to Typst; `typst-py` writes a downloadable interior PDF. Compile dialog **Print PDF** is opt-in. Default compile targets stay HTML/EPUB.
- [ ] **PDF/X stamp:** Optional later. Typst emits PDF 1.4; Ghostscript is not the default container path.
- [x] **Print layout polish:** Front-matter folios (`none` / `roman`), folio placement, running headers, recto chapter/section/TOC starts, TOC page numbers, hyphenation, even page count, and optional ISBN / edition / printer line.
- [x] **Print type scaling:** Default-on `print.scale_type_for_trim` scales the PDF type ramp and retargets Normal line height `1.75` from the trim. HTML, EPUB, and stored styles stay unchanged.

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
**1.0 gate:** local Windows installer (desktop wrapper). HTML/EPUB and container/browser distribution ship in 0.5.x; print PDF in 0.7.x; DOCX in 0.8.x.
- [x] `.docx` writer (Milestone 4 remainder; no ODT). Names fonts by default; optional `docx_embed_fonts` subsets and embeds them.
- [x] Single-container image (`Containerfile`) + FastAPI static `frontend/dist` mount.
- [ ] **0.9.0 milestone:** desktop app with pywebview and PyInstaller — Windows installer required for 1.0; then macOS, then Linux. **0.9.0a1** is the first public Windows desktop alpha (unsigned installer; GitHub Release downloads).
  - [x] Launcher (`backend/desktop.py`): native window, single instance, stable port, clean shutdown.
  - [x] Save the server log to a size-capped file, and skip the console handler when there is no stderr (windowed Windows builds).
  - [x] Collect third-party license texts at build time (`scripts/collect_licenses.py`), served at `/licenses/`.
  - [x] Native save and folder dialogs.
  - [x] PyInstaller build, app icon, and a packaged-app smoke test. Include `build/licenses` as `static/licenses`, leave out Spylls' `ru` and `sv` dictionaries, and use one-folder mode (see libiconv in `THIRD_PARTY.md`).
  - [x] Windows installer with WebView2 setup. Uninstall leaves manuscripts. Local `SHA256SUM.txt` covers the zip and installer; a GitHub Release checksum file also lists the versioned docs zip.
  - [ ] Sign the Windows installer.
  - [ ] macOS, then Linux.
- [ ] Code audit & cleanup pass (simplify vibe-coded route handlers, path-traversal assertions).

## v1.5 / v2.0
- [ ] OIDC Authentication (Google, Microsoft, Discord, generic OIDC discovery URL) + Reverse Proxy header mode.
- [ ] AI Assistant Integration (OpenAI / Gemini / Claude / local Ollama) with BFS Lorebook context & Markdown paste sanitizer.
- [ ] **International Support:** UI localization; manuscript language for spellcheck dictionaries, word/character metrics, lore matching, revision compare, typography defaults, chapter labels, and HTML/EPUB `lang` / `dc:language`; CJK-capable fonts with unicode-range download and embed; RTL layout. Until then, non-English manuscripts are not recommended.
