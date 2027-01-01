# Unreleased

- **Figure caption numbers** — **Number figure captions** is off by default.
  Print PDFs no longer add Typst’s ``Figure n:`` labels unless you turn that
  setting on. When it is on, HTML, EPUB, Word, and print use the same
  ``Figure 1:``, ``Figure 2:`` prefixes. Manuscript captions stay the
  author’s text.
- **Windows installer** — `RubyQuill-Setup.exe` installs the one-folder desktop app for the current user, adds Start Menu shortcuts, and installs the WebView2 Runtime when it is missing. Uninstall leaves manuscripts and other user data. The installer is unsigned; signing comes later.
- **Release downloads** — publishing a GitHub Release attaches the Windows installer, the one-folder zip, a versioned `RubyQuill-<version>-docs.zip` manual, and `SHA256SUM.txt` for those three files. Pre-release installer and zip names include the version.
- **Windows desktop build** — a PyInstaller one-folder `RubyQuill.exe` bundles the UI, user manual, and license texts. The app icon is generated from the existing logo.
- **Save and Import labels** — Compile, Backup, and Rights now say **Save**
  instead of Download. Images and fonts now say **Import** instead of Upload.
  The same labels are used in the browser and in the desktop window.
- **Paragraph separation** — Styles → Normal has a preset for
  **Indented, no gap** or **Gap, not indented**. New projects start
  indented with no gap; existing projects keep their spacing.
- **Drop caps** — Chapter Template can add a two- or three-line opening
  letter at chapters, major scene breaks, or all scene breaks, in its own
  font if you like. HTML, EPUB, and PDF only.
- **Flush openings** — the first paragraph after a minor or major scene
  break is no longer indented, matching chapter openings. This also
  applies to existing books.
- **Custom styles based on Normal** — these now use Normal's indent and
  paragraph spacing in exports unless they set their own, which can shift
  pages in an existing PDF.
- **Rights & Permissions folder** — a new binder region keeps license
  and permission records with the book: font EULAs and receipts,
  commissioned-art agreements, quotation permissions, and supporting
  emails or screenshots. Files live under `rights/` in the project
  folder, each with an optional note, and go to Trash like images.
  Storage only: RubyQuill never reads them and compile never exports
  them. Backups and Restore Points include them. An imported HTML page
  is stored as a zip so it is not opened in the browser.
- **Print PDF headings** — headings and centered chapter subtitles that
  wrap now split into lines of similar length instead of leaving one
  word on the last line. Wrapped titles are no longer justified, which
  could open a wide gap between words.
- **Python 3.15 container** — the image now runs on **Python 3.15-slim**.
  Running from source still supports 3.12+.
- **Image optimization** — **Optimize file size** now uses Pillow alone;
  the `pyoxipng` dependency is gone. Optimized PNGs come out slightly
  larger than before (about 3–9% in our samples), and a recompressed PNG
  no longer keeps embedded text notes. Pillow moves to 13.x, which
  includes image-decoder security fixes.
- **Leading apostrophes** — typing `'25`, `'90s`, `'em`, or `'tis` now
  gives an apostrophe instead of an opening single quote. Backspace right
  after the change puts the opening quote back.
- **Quieter server log** — the back end now prints one startup line, then
  only warnings and errors, each with a timestamp. HTTP requests and
  uvicorn's own messages, including its "running on" address, no longer
  appear by default. Set `log_level = "debug"` in `config.toml` and restart
  to see them. Failed compiles are logged with the job and project.
- **Desktop window (from source)** — `python desktop.py` opens RubyQuill
  in its own window, tested on Windows. Closing the window saves and
  closes the project first, and asks before closing if the save fails.
  Starting it again brings the running window forward. It writes a log
  file. See `INSTALL.md`.
- **Live connection fix** — the server dropped a project's live
  connection right after opening it. Edit-lock heartbeats, lock requests
  from other computers, and crash-recovery data for Chapter Edit were
  lost; single-scene edits used a fallback. The connection now stays
  open.
- **WebSocket origin check** — the live connection now refuses web pages
  that RubyQuill did not serve. If you use a reverse proxy, it must pass
  the original `Host` header or set `X-Forwarded-Host`.
- **Third-party licenses** — the container now includes the full license
  texts of the software it ships. Open them from the About dialog or at
  `/licenses/`. It no longer includes two spelling dictionaries, Russian
  and Swedish, that RubyQuill never used.
- **Desktop save and folder dialogs** — in the desktop window, Backup,
  compile **Save**, and Rights **Save** ask where to save the file.
  **Browse** picks a folder for a new project, for linking a project, and
  for the folders in App Config. A browser is unchanged.

# RubyQuill 0.8.0a1 — Feature alpha

**Date:** 2026-12-27  
**Channel:** GitHub **pre-release** → GHCR `devel` + `0.8.0a1` (not `:latest`)

Unstable alpha for authors willing to test DOCX export and the print
Links page after **0.7.0b1**. Prefer a project backup before upgrading.
The next milestone is **0.9.0**, the desktop app.

Container: `ghcr.io/gemstone-software-dev/rubyquill:0.8.0a1` or `:devel`  
Preflight: Actions → **CI** → Run workflow (*build edge* on) before tagging.  
Image runtime: **Python 3.13-slim** (pyoxipng has no cp314 wheels).

### Highlights since 0.7.0b1

- **DOCX export** — Compile can write a Word file. **Manuscript** mode
  is Letter submission layout for agents, editors, and commenting betas,
  with an optional contact block (legal name, pronouns, address, phone,
  email, affiliations). **Book import** is a Heading 1 file for Vellum,
  Atticus, and IngramSpark Book Builder. Footnotes keep custom styles and
  repeated citations; cross-references become Word links with page
  fields in manuscript mode; ordered lists keep their start numbers.
  Fonts are named by default. **Embed fonts in DOCX** subsets and embeds
  named style fonts. The Compile and Project settings dialogs gain an
  **MS Word** tab.
- **Print Links QR codes** — optional 20 mm SVG codes on the print
  back-matter **Links** page, on the outer edge of each destination
  (right on a recto, left on a verso). Chapter-end notes stay a text
  list. Compile **Large print** turns the codes on for that job.
- **Export generator metadata** — HTML, EPUB, PDF, and DOCX compiles
  record `RubyQuill <version> by Gemstone Software (rubyquill.org)` in
  hidden file metadata.
- **Binder image replace** — dropping an image whose name already exists
  asks **Replace** (chapter headers and scene figures keep using it),
  **Keep both**, or **Cancel**
- **Derived-font cache** — instanced print fonts, emoji subsets, and DOCX
  embed subsets are cached app-wide under `$XDG_CACHE_HOME/RubyQuill/fonts/`,
  capped by `font_cache_max` (default `128m`)
- **Header** — Light page and Dark page icons replace the light/dark
  switches
- **Demo** — Ashes of the Cinder Crown now covers cross-references and a
  named anchor, numbered lists, Typewriter text, a major break, a chapter
  header image, subtitles and epigraphs, scene summaries, a comment, a
  linked back-matter page, and a DOCX contact block. Restore the dated
  zip under `demos/` from Project Home

### Upgrade notes

Back up the project before the first open. Projects from **0.7.0b1**
open without a format migration. The container sets
`XDG_CACHE_HOME=/data/cache`, so the font cache persists with `/data`.
From-source installs use **python-docx-ng**; do not install stock
`python-docx` beside it (both provide the `docx` package).

### Still deferred

- Project-wide restore/compare, PDF/X, illustration plates, DOCX color
  emoji
- Cover wrap remains a separate file from the print interior
- EPUB images stay RGB; greyscale/CMYK conversion is print-only
- Desktop app and Windows installer are the **0.9.0** milestone

---

# RubyQuill 0.7.0b1 — Feature beta

**Date:** 2026-12-26  
**Channel:** GitHub **pre-release** → GHCR `devel` + `0.7.0b1` (not `:latest`)

Beta for authors testing print interiors after **0.7.0a1**. Prefer a
project backup before upgrading.

Container: `ghcr.io/gemstone-software-dev/rubyquill:0.7.0b1` or `:devel`  
Preflight: Actions → **CI** → Run workflow on `v0.7.0` (*build edge* off)
before tagging.  
Image runtime: **Python 3.13-slim** (pyoxipng has no cp314 wheels).

### Highlights since 0.7.0a1

- **Large print** — Compile → Print overlay for one PDF job. Body 18 pt
  Atkinson Hyperlegible Next, notes 18 pt, no hyphenation, no first-line
  indent, no small caps, trim type scaling off, small trims raised toward
  6×9 / royal, URL notes on a back-matter Links page, footnotes at
  chapter end. Project settings, HTML, and EPUB stay unchanged
- **Atkinson Hyperlegible Next and Mono** — bundled core roman/italic
  families for manuscript and large-print use
- **Print cross-references** — print PDF cites the target page
  (`label, page N`)
- **Contents** — ordered chapter numbers align in a right-hand column
- **Front matter** — content notes and dedications keep blank-line
  paragraphs and single line breaks in HTML, EPUB, and print

### Upgrade notes

Back up the project before the first open. Projects from **0.7.0a1**
open without a format migration.

### Still deferred

- Project-wide restore/compare, DOCX, PDF/X, illustration plates,
  Windows installer
- Cover wrap remains a separate file from the print interior
- EPUB images stay RGB; greyscale/CMYK conversion is print-only

---

# RubyQuill 0.7.0a1 — Feature alpha

**Date:** 2026-12-23  
**Channel:** GitHub **pre-release** → GHCR `devel` + `0.7.0a1` (not `:latest`)

Unstable alpha for authors willing to test print interiors and the
export/font work landed after **0.6.0rc1**. Prefer a project backup before
upgrading from 0.6.0rc1.

Container: `ghcr.io/gemstone-software-dev/rubyquill:0.7.0a1` or `:devel`  
Preflight: Actions → **CI** → Run workflow (*build edge* on) before tagging.  
Image runtime: **Python 3.13-slim** (pyoxipng has no cp314 wheels).

### Highlights since 0.6.0rc1

- **Print PDF** — opt-in Typst interior (PDF 1.4). Named trim presets
  (Pocket through Royal, plus custom), optional 0.125 in bleed on top /
  bottom / outside, and dual KDP / IngramSpark margins. Black & white
  interiors convert images to 8-bit grey; color interiors convert to CMYK
  JPEG via the vendored CRPC1 profile. Folios, running headers, recto
  openers, TOC page numbers, hyphenation, even-page padding, and trim
  type scaling follow print settings. External links print in body color
  with a dotted underline and default to chapter-end URL notes
- **Compile dialog** — Targets / Export / Print / Footnotes / Emoji /
  Chapter tabs. Overrides apply to one job. Export and emoji pickers
  choose cover, imprint, chapter header, major-break ornament, and fonts
  from the project library
- **Export metadata** — optional book subtitle; multi-ISBN copyright rows
  with freeform descriptions; ISBN-10 / ISBN-13 checksums on save and
  compile. EPUB `dc:identifier` is a stable UUID minted on the first EPUB
  compile and stays independent of ISBN
- **Front matter** — Default role scenes, plus optional HTML, EPUB, and
  Print override folders
- **Fonts** — core and project families ship full roman/italic masters
  (true italic in editor and print). Bundled Literata and Courier Prime
  (Typewriter / Code). Google Fonts license recording and bring-your-own
  upload with a redistribution acknowledgment
- **Figures** — size, alignment, and alt text via Image properties;
  print PDF keeps those settings
- **Compile jobs** — each project keeps the newest three finished
  packages. Hidden `keep_print_workdir` retains the Typst workdir

### Upgrade notes

Back up the project before the first open. Opening a 0.6.x project
fills missing print, ISBN, and subtitle fields. Stock HTML and EPUB
template packs refresh when their `.stock-version` is behind.

### Still deferred

- Project-wide restore/compare, PDF/X, illustration plates,
  Windows installer
- Cover wrap remains a separate file from the print interior
- EPUB images stay RGB; greyscale/CMYK conversion is print-only

---

# RubyQuill 0.6.0rc1 — Release candidate

**Date:** 2026-12-19  
**Channel:** GitHub **pre-release** → GHCR `devel` + `0.6.0rc1` (not `:latest`)

Release candidate for **0.6.0**. The headline is **Chapter Edit / Scrivenings**:
continuous edit of one manuscript chapter. Prefer a project backup before
upgrading from 0.5.x.

Container: `ghcr.io/gemstone-software-dev/rubyquill:0.6.0rc1` or `:devel`  
Preflight: Actions → **CI** → Run workflow (*build edge* on) before tagging.  
Image runtime: **Python 3.13-slim** (pyoxipng has no cp314 wheels).

### Highlights since 0.5.6a1

- **Chapter Edit / Scrivenings** — stitch one manuscript chapter, edit across
  scene dividers, then **Save & Exit** to write back. Binder **Edit Chapter**
  and the header **Chapter** icon open the stitch. **Discard** drops the buffer.
  Front/back matter and sections stay single-scene
- **Major and page breaks** — Insert major break splits at the caret and adds a
  binder major-break leaf (Chapter Edit: major divider). Page break stays in
  the scene; compile starts the following text on a new page
- **Open-time break migration** — first read-write open promotes leftover
  in-scene minor/major pills to binder scenes. A Restore Point is recorded
  first. Restored backups migrate again on the next open
- **Inspector** — Chapter Edit keeps **Scene** (caret) and adds a **Chapter**
  tab for the open folder
- **Chrome** — Material Symbols icons; table toolbar groups; header Scene /
  Chapter, Light page, and Match system / Light / Dark controls
- **Editor fixes** — manuscript figures resolve in the prose editor; loading
  content from outside the editor no longer pollutes undo history

### Upgrade notes

Back up the project before the first open. A read-write open of a 0.5.x
project may split scenes at leftover in-scene minor/major breaks. Use the
Restore Point created at that open if you need the pre-migration tree.

### Still deferred

- Project-wide restore/compare, DOCX, print PDF, Windows installer
  (see known limitations under 0.5.0 below)

---

# RubyQuill 0.5.6a1 — Feature alpha

**Date:** 2026-12-18  
**Channel:** GitHub **pre-release** → GHCR `devel` + `0.5.6a1` (not `:latest`)

Unstable alpha for authors willing to test new manuscript tooling before
**0.6.0** (Chapter Edit / Scrivenings). Prefer a project backup before upgrading
from 0.5.5a1.

Container: `ghcr.io/gemstone-software-dev/rubyquill:0.5.6a1` or `:devel`  
Preflight: Actions → **CI** → Run workflow (*build edge* on) before tagging.  
Image runtime: **Python 3.13-slim** (pyoxipng has no cp314 wheels).

### Highlights since 0.5.5a1

- **Cross-references** — Insert cross-ref / named anchor; compile emits links;
  combine/split/undo keep citations pointed at the right scene
- **Binder images** — preview, soft-delete to Trash, restore / Empty Trash
- **Folder chrome** — section/chapter subtitle and epigraph; default chapter
  header image; section opener pages; small-caps style attribute
- **Cloud backup** — managed credentials UI; persistent error banner with
  technical details; S3 prefix / slug encoding fixes
- **Trash** — read-only scene preview and sorting
- **Restore** — project ownership reassigned to the current user
- **EPUB emoji** — used clusters render as 1em SVGs (alt text is the cluster)
  for Kindle; void-tag regex allows slashes in attribute values
- **Image optimize** — palette MAE gate tightened to 1.0
- **Demo** — Ashes of the Cinder Crown backup includes emoji and the Scorched
  Ford crest; restore the dated zip under `demos/` from Project Home

### Still deferred

- Chapter Edit / Scrivenings, project-wide restore/compare, DOCX, print PDF,
  Windows installer (see known limitations under 0.5.0 below)

---

# RubyQuill 0.5.5a1 — Feature alpha

**Date:** 2026-12-12  
**Channel:** GitHub **pre-release** → GHCR `devel` + `0.5.5a1` (not `:latest`)

Unstable alpha for authors willing to test new manuscript tooling before
**0.6.0** (Chapter Edit / Scrivenings). Prefer a project backup before upgrading
from 0.5.0 / 0.5.1.

Container: `ghcr.io/gemstone-software-dev/rubyquill:0.5.5a1` or `:devel`  
Preflight: Actions → **CI** → Run workflow (*build edge* on) before tagging.  
Image runtime: **Python 3.13-slim** (pyoxipng has no cp314 wheels).

### Highlights since 0.5.1

- **Annotations** — comments live in `<scene_id>.annotations/` sidecars (not in
  scene HTML); hover notes and Remove Comment improved
- **Binder major breaks** — quill leaf nodes + Export **major break ornament**
  (stock triple-quill or project image)
- **Combine / split scenes** — adjacent combine and caret split with structural
  undo (Chapter Edit remains the primary surface later)
- **Cloud backup** — optional S3-compatible offsite zips (MinIO SDK); App Config
  + **Cloud backup now** on the Project ribbon
- **Image optimize** — optional lossless / palette pipeline on upload (default on)
- **Scene Summary** — Inspector Meta / Summary for scene sidecar text
- **Sessions / config** — instance-specific cookies + regenerate Instance ID;
  human duration strings (`30s`, `3m`, …) in App Config
- **Demo / CI** — Ashes of the Cinder Crown seeds multi-footnote + multi-ref for
  EPUBCheck; CI can push `:edge` after backend + frontend checks on manual run

### Still deferred

- Chapter Edit / Scrivenings, project-wide restore/compare, DOCX, print PDF,
  Windows installer (see known limitations under 0.5.0 below)

---

# RubyQuill 0.5.1 - Fix Github Workflow
**Date:** 2026-12-05

# RubyQuill 0.5.0 — Initial public release

**Date:** 2026-12-05  
**Publisher:** [Gemstone Software](https://gemstone.software) · [rubyquill.org](https://rubyquill.org)  
**License:** [MPL-2.0](./LICENSE) (see [THIRD_PARTY.md](./THIRD_PARTY.md) for dependency attribution)

RubyQuill is a local, filesystem-first story IDE for drafting, worldbuilding,
and manuscript export. This is the first public release aimed at authors who
want a Scrivener-like binder workflow with plain HTML on disk, crash-safe
editing, and compile to a static HTML book site and/or EPUB 3.

Container images: `ghcr.io/gemstone-software-dev/rubyquill:0.5.0` and `:latest`  
(end users: [docs.rubyquill.org/install.html](https://docs.rubyquill.org/install.html); from-source: [INSTALL.md](./INSTALL.md)).

---

## Highlights

### Manuscript IDE
- Three-pane layout: binder, TipTap rich-text editor, Story Bible inspector
  (inspector toggles via toolbar or `Ctrl+\` / `Cmd+\`)
- Drag-and-drop binder with sections, chapters, scenes, front/back matter,
  and trash; chapters use a stacked-documents icon
- Binder **Images** region (project ``assets/images/``): upload, click, or
  drag into the open scene to insert figures
- Project ribbon: New / Open / Close / Save / Backup / Restore / Compile /
  Rename / Delete, plus Revision Compare
- Live word / page / token metrics for scene, chapter, and manuscript
  (with session deltas)

### Crash-safe local storage
- Scenes stored as readable `.html`; project metadata as JSON (no opaque DB)
- Keystroke WAL with periodic atomic HTML checkpoints
- Embedded Git checkpoints via Dulwich (no system `git` required)
- Restore Points on Save / Close / Compare; scene Revision Compare with
  linked insert/delete decorations and one-click revert
- Exclusive write lock per project (second tab is read-only); shared
  custom-path projects support request / yield / deny

### Writing chrome
- Named paragraph and character styles with export maps
- Lists, tables, figures with captions, footnotes, comments, scene breaks
- Template placeholders (`<$…>`) for compile-time fields
- Bundled core fonts (OFL) plus optional Google Fonts as project assets
- Typography preferences / substitutions; emoji font options for editor
  and export
- Context menu: spellcheck (Hunspell via Spylls), project dictionary,
  Create Lore Card

### Story Bible
- Characters, Locations, and Lore cards with name/alias highlighting and
  hover cards in the editor
- Lore graph with BFS context budget (for future AI / compile glossaries)

### Compile & export
- **HTML book site zip** — index, per-chapter HTML, TOC, front/back matter,
  fonts, and images
- **EPUB 3** — cover, title, copyright/colophon, dedication, content note,
  nav, chapters, embedded fonts/images
- Per-compile binder include checkboxes and one-shot export overrides
- Editable stock template packs under `export/templates/`

### Backup, docs, and packaging
- Project backup / restore as `.zip` (legacy `.rquill` still accepted)
- Sphinx user manual at [docs.rubyquill.org](https://docs.rubyquill.org); also served at `/help/` (F1 and in-app Help)
- Multi-stage container image; optional custom / cloud-synced project paths

---

## Requirements

- **Source run:** Python 3.12+, Node 20.19+ or 22.12+
- **Container:** [docs.rubyquill.org/install.html](https://docs.rubyquill.org/install.html) (prebuilt GHCR + optional `-v "$HOME/DropBox/RubyQuill:/shared:Z"`); from-source [INSTALL.md](./INSTALL.md)
- Default data: `$XDG_DATA_HOME/RubyQuill`  
  Config: `$XDG_CONFIG_HOME/RubyQuill/config.toml`

---

## Known limitations

- No native desktop / Windows installer yet (browser or container only)
- DOCX font embed is optional and off by default; manuscript Times New
  Roman and Courier New stay named only
- Table cell merge/split, clipboard image paste, and image greyscale/B&W
  compile variants are deferred
- EPUB emoji are 1em SVGs (the character is the image alt text). DOCX color emoji is still deferred
- Project-wide multi-scene restore/compare and Scrivenings (multi-scene
  continuous view) are deferred
- Auth / multi-user identity beyond local lock + ownership is future work

---

## Toward 1.0

**1.0** is reserved for a local Windows installer (desktop wrapper). The
**0.9.x** line is the desktop-wrapper work. Until then, treat 0.x releases as
usable public betas with a stable on-disk project format and HTML/EPUB/DOCX/PDF
compile.

---

## Upgrade notes

This is the first public tag. There is no prior stable upgrade path.

If you used development builds, keep a backup before switching images or
tags. Prefer **Close** (or Save) before upgrading so Restore Points and
locks are clean.
