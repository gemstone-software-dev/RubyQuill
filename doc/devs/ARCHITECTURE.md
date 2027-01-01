# RubyQuill — System Architecture

**Publisher:** Gemstone Software (`gemstone.software`) · Site: [rubyquill.org](https://rubyquill.org)

On-disk layouts and schemas: [`SPEC.md`](./SPEC.md). HTTP/WebSocket contracts: [`API.md`](./API.md). End-user install: [docs.rubyquill.org/install.html](https://docs.rubyquill.org/install.html) (sources: [`../../docs/install.rst`](../../docs/install.rst); also `/help/` in a running instance). From-source setup: [`../../INSTALL.md`](../../INSTALL.md).

---

## 1. Core philosophy & non-goals

1. **Pure structured HTML ground truth (no Markdown editing):** Authors write in a WYSIWYG rich-text canvas (TipTap/ProseMirror). Scenes persist as clean, human-readable, paragraph-formatted `.html` files. Markdown is never the primary editing format (only as an input converter for pasted AI text in v2).
2. **Crash-proof local filesystem first:** Zero opaque binary databases. Flat HTML and JSON with UUIDv7 identifiers, append-only WAL, atomic renames, session locking, and automated Git commits.
3. **Story IDE vs. final print typesetter:** RubyQuill drafts, organizes, and worldbuilds. It compiles a static **HTML site zip**, **EPUB 3**, a print interior **PDF 1.4**, and **DOCX** (manuscript or Vellum/Atticus/IngramSpark Book Builder import) with `<$placeholder>` templates.

---

## 2. System components

| Layer | Stack | Owns |
|-------|--------|------|
| **Frontend SPA** | React 18 + TypeScript + Vite 8 + Tailwind; TipTap 3; shadcn/ui (Radix); `react-resizable-panels`; DnD binder | Editor UI, binder, inspector, metrics, WS/HTTP clients |
| **Backend** | Python 3.12+ / FastAPI / WebSockets; Dulwich for Git checkpoints | All filesystem I/O, WAL, locks, Git, spellcheck, assets/fonts, (future) compile |
| **Desktop launcher** (optional) | `backend/desktop.py`; pywebview (WebView2 on Windows) | Native window, single instance, port, clean shutdown |
| **Storage** | Manuscripts under `manuscripts_dir` (default Documents/`RubyQuill`); local pointers, WAL, and git under `projects_dir` | Canonical manuscript + Story Bible |

**Desktop launcher:** one process. uvicorn runs on a background thread with a socket the launcher already bound on `127.0.0.1`, and the window loads that address.

- **Order matters.** Importing `app.main` loads settings and can migrate the library. So the launcher first takes the instance lock and sets `RUBYQUILL_LOG_FILE` and `RUBYQUILL_STATIC_DIR`, and it reports import errors in a native dialog.
- **Packaged Windows app.** `scripts/build_windows.py` freezes the launcher with PyInstaller in one-folder mode. The frozen process sets `RUBYQUILL_STATIC_DIR` to the bundled `static` folder, which also holds `help/` and `licenses/`. One-folder mode keeps `lxml`'s extension modules as separate files. See [`INSTALL.md`](../../INSTALL.md).
- **Windows installer.** `scripts/build_windows_installer.py` wraps that folder in a per-user Inno Setup installer. Setup installs the WebView2 Runtime with Microsoft's Evergreen Bootstrapper when the runtime is missing. Uninstall leaves manuscripts and other user data. The installer is unsigned.
- **Release artifacts.** Publishing a GitHub Release runs **Release artifacts**, which rebuilds the Windows zip and installer, zips the Sphinx manual as `RubyQuill-<version>-docs.zip`, and attaches those files plus `SHA256SUM.txt`. Pre-release installer and zip names include the version. Local and CI checksums still cover only the generic zip and installer.
- **Second launch:** it reads `desktop.json`, calls `POST /api/desktop/show` with the token, and exits.
- **Local access:** only the launcher adds `TrustedHostMiddleware` (`127.0.0.1`, `localhost`). Every deployment checks the WebSocket `Origin`; see [`API.md`](./API.md#websocket).
- **Log file:** only the launcher sets one, because Windows cannot rotate a file that a second process has open.
- **Dialogs:** the page calls `window.pywebview.api` to show a Save or folder dialog. A save writes only to the path that dialog just returned, through `POST /api/desktop/save`.

**License texts:** `scripts/collect_licenses.py` runs at build time against the exact Python environment and npm bundle being shipped, and writes a static folder with an index. Texts it cannot find are in `licenses/`, listed in `licenses/manifest.toml`. The backend serves the folder at `/licenses/` from `static/licenses`, or from `build/licenses` in a source checkout. The build fails if a component has no text. See [`THIRD_PARTY.md`](../../THIRD_PARTY.md).

**IDE layout:** Binder (~22%) | Editor (~50%) | Story Bible Inspector (~28%, collapsible via toolbar or `Ctrl+\`).

---

## 3. Session & exclusive tab lock

- Browser cookie `rq_<instance_id>_session` (HttpOnly, SameSite=Lax) identifies the browser; `instance_id` is a stable app-data id stored in `instance_id.json` so multiple localhost instances do not collide. Each tab keeps a distinct `tab_id` in `sessionStorage`. Cookie lifetime is independent of lock stale.
- App-wide session store under XDG (see SPEC). `GET`/`POST` `/api/session` ensures cookie + store; lazy GC by `session_store_ttl`; `PATCH` refreshes `last_seen_at` and optional tab/project fields.
- Local identity: `config.toml` `user_name` / `machine_name`. Project **`owner`** gates rename/delete/overwrite; edit lock does not transfer ownership (transfer is future work).
- On project open, backend verifies `.rq.lock`. **One writer only** — ownership by `tab_id`. Same-tab reload resumes write; a second tab opens **read-only**.
- **`shared: false`:** “Force Acquire Lock.”
- **`shared: true`:** Request/Yield/Deny via `.rq.lock.req`; force only after sync-warning or stale; `lock_id` fencing. History is published to `_meta/rq-git.bundle` after every commit.
- Heartbeat / WS send `{ session_id, tab_id, active? }`. Shared mode rewrites disk `heartbeat_at` only when active (throttled). Lock is **stale** after `lock_stale` (default 30m).
- **Close / switch:** checkpoint (git on explicit Save/Close), `POST .../lock/release`, tear down WS, clear app session project. `beforeunload` best-effort beacon flush when holding the lock.
- **Desktop close:** `IdeShell` sets `window.rubyquillPrepareClose` while a project is open. It runs the normal close in strict mode, where a failed save throws before the lock is released, and returns `closed`, `cancelled`, or `busy`. The launcher cancels the window's `closing` event and calls the function from a worker thread, because calling the page on the GUI thread deadlocks. There is no timeout, since the page may be showing a prompt; a second click on close offers to close without waiting.

Lock file shape: [`SPEC.md`](./SPEC.md#8-lock-files-rqlock--rqlockreq).

---

## 4. WAL, checkpoints, crash recovery & Git

1. **Keystroke streaming:** On TipTap `onTransaction` where `docChanged`, serialize ProseMirror steps and stream over WebSocket (or REST) into `_wal/<scene_uuid7>.ndjson`. Chapter Edit streams `chapter_wal_steps` into `_wal/chapter_<id>.ndjson`.
2. **Atomic HTML checkpoints:** Every ~30s if dirty, on scene switch, or explicit Save — write `*.html.tmp`, fsync, atomic rename; append a checkpoint marker to the WAL.
3. **Crash recovery (scenes):** On scene load, if trailing `"steps"` entries exist after the last checkpoint, replay via `Step.fromJSON` so keystrokes (and undo history) are not lost. If `_wal/active_chapter_edit.json` exists, the client re-enters Chapter Edit and replays chapter WAL steps; per-scene replay is skipped for scenes in that chapter.
4. **Ops WAL (structure):** Multi-step binder/trash/lore mutations append `intent`/`confirm` (or `abort`) lines to `_wal/ops.ndjson`. No duplicated trash metadata — FS is authoritative. On project open, incomplete intents are finished idempotently.
5. **Git auto-commit (Dulwich):** Every `git_auto_commit` interval of active editing, on manual checkpoint, or clean project close: stage all and commit as `local_admin <local@rubyquill.org>` (no system `git` binary required).
6. **Restore Points:** Intentional revision boundaries written to `_meta/restore_points.json` on Save, Close (including Open-of-another-project via close-current), entering Revision Compare, and after whole-scene restore. Dirty → HTML checkpoint + Git commit (`restore point: <reason>`); clean → RP points at current HEAD. Periodic WAL flushes are not RPs. `created_at` is UTC `Z`; UI shows locale local time. `created_by` carries `user_id` for multi-author.
7. **Revision Compare (open scene):** Entering compare creates an RP tip, loads an older RP’s scene HTML from Git, runs a document-level (block → inline) diff, and paints ephemeral TipTap decorations — `del` red+strikethrough, `ins` green+wavy underline, linked by `change_id` for one-click revert of a replacement pair. Marks are never persisted into scene HTML.
8. **Cloud backup (optional):** Lock-holder IdeShell timer (skipped when `frequency` is `0`) calls `POST …/cloud-backup`, which builds the same `RubyQuill-backup;v1` zip and uploads via the MinIO Python SDK. Secrets are written through a credentials API into an app-managed file (UI never asks for a path; desktop may use OS keychain later).

WAL line formats: [`SPEC.md`](./SPEC.md#10-wal). Restore Points: [`SPEC.md`](./SPEC.md#9-restore-points-_meta_restore_pointsjson).

---

## 5. Editor

### Chrome

- Fixed toolbar (tabs: **Project | Home | Lists | Table | Insert**) plus TipTap **BubbleMenu** on non-empty selection.
- **Project** (icon ribbon): New / Open / Close (flush+release), Save (checkpoint+git), Backup (`.zip` + `RubyQuill-backup;v1` comment + recovery kit), Cloud backup now (visible when editing; disabled until offsite backups enabled), Restore (overwrite or restore-as; legacy `.rquill` ok), Compile, Revision Compare (`difference` icon), Rename, Delete.
- Header Scene (`description`) and Chapter (`stacks`) icon buttons, then a separator. Color scheme is three mutually exclusive icons: Match system (`brightness_auto`), Light (`light_mode`), Dark (`dark_mode`). On editor chrome, a **Light page** control shows `light_page` or `dark_page`, then a separator. On dark chrome it toggles the cream editor page; on light chrome it stays visible, greyed, and disabled with `light_page`.
- **Project settings** (binder gear or Home typography icon → Styles): Thunderbird-style sidebar dialog — General, Export, Chapter Template, Styles, Fonts, Emoji, Footnotes, Substitutions (`lore_bfs` deferred).
- Home: style pickers + typography icon (opens Styles settings), inline marks, align/indent/blockquote. Insert: Scene Break (splits the open scene, or inserts a Chapter Edit minor divider), Major Break (same split plus a binder major-break leaf, or a Chapter Edit major divider), Page Break (in-scene `<hr data-rq-break="page">`, 90% dashed line in the editor), Footnote, Link, Cross-reference, Anchor, Comment, Image, heading shortcuts. In-scene spacers remain `<hr data-rq-break="spacer">`. Major breaks are binder leaves (quill icon); ornament from Export settings (`major_break_ornament` or stock triple-quill SVG). Compile page breaks use CSS `break-before: page`. Binder can **combine** adjacent scenes or **split** the open scene at the caret (new UUIDs; inputs parked in `_lineage/`, not trash). The Chapter icon and Binder **Edit Chapter** open manuscript Chapter Edit. Ctrl+Z / Ctrl+Shift+Z undo and redo that stack after TipTap history is empty. Ctrl+K / Cmd+K opens the manuscript link dialog.

### Named styles & fonts

- Paragraph/character styles in `custom_styles` (SPEC). Milestone 4 consumes `export` maps — no second style model. Compile chrome (section/chapter title, subtitle, epigraph, book title/subtitle/author) are hidden builtins edited in Styles and Chapter Template; their `css_class` overrides template header CSS. Toolbar builtins include Typewriter (`<pre>`) and character Code (`<code>`). Chapter headings use project `chapter_heading_format`. Styles and Chapter Template show a live specimen; Save keeps the selected style.
- **Ad-hoc font color** is not a second style model: spans use `theme_<name>` / `custom_color_<6hex>` classes only. The editor remaps named tokens via `--rq-fg-*`; compile uses the light/print hex table in SPEC.
- **Core fonts (bundled WOFF2 masters, 13):** Source Serif 4, Libre Baskerville, EB Garamond, Crimson Pro, Literata, Source Sans 3, IBM Plex Sans, Open Sans, Atkinson Hyperlegible Next, Source Code Pro, IBM Plex Mono, Courier Prime, Atkinson Hyperlegible Mono. Variable families ship one roman and one italic master; IBM Plex Mono ships static 400/500 roman and italic; Courier Prime ships static 400/700 roman and italic. Default Normal: **Source Serif 4**. Code and Typewriter default to Courier Prime. No OS/system fonts in the style picker. Print compile instances those masters to TTF. Derived TTFs and color-emoji subsets are stored in an application-scoped LRU cache (`font_cache_max`, default 128 MiB) so repeated PDF exports skip fontTools work. HTML color-emoji WOFF2 subsets use the same cache. DOCX names fonts by default. Optional embed instances those faces with the same TTF helpers, subsets them, and writes obfuscated `word/fonts` parts.
- **Emoji fonts (fallback only, not style faces):** Mono **Noto Emoji** + color **Noto Color Emoji** (COLRv1 WOFF2). Project settings choose mono/color families and `emoji_export` (`auto`|`color`|`mono`). Editor stacks always append the color emoji face (plus system color names and mono). HTML embed subsets COLRv1 to used emoji clusters; mono is the B&W/print fallback. Color print interiors also subset COLRv1 to a TTF for used clusters; B&W/greyscale print stays the default and uses Noto Emoji. EPUB paints each used cluster to a 1em SVG with blackrenderer and keeps the cluster as the image alt text.
- **Project fonts:** Google Fonts or BYO upload → WOFF2 under `assets/fonts/` + `project_fonts` entries (`license` OFL/Apache/UFL/unknown; roman/italic when available). HTML/EPUB bundle each needed canonical license text once from `fonts/core/`. Older projects may still have discrete `{weight}.woff2` files. Style picker = core ∪ project-added. App chrome uses bundled Plex Sans + Source Serif (no CDN).

### Lists, tables, images

- Lists: unordered / ordered style galleries; nest/unnest; restart/continue numbering.
- Tables: Add table, Set header, Delete table; then row commands, column commands, and merge/split, with separators between those groups.
- Shared **AssetPicker** for `assets/images/` (scene Insert Image + chapter `header_image` / project `default_chapter_header_image`). Upload adds a file; **Replace…** (or upload of an existing name) overwrites bytes in place so chapter headers and scene figures keep the same path. Inserted figures default to centered 90% width; double-click or **Image properties…** edits size, alignment, and alt text. Compile can prefix captions with `Figure n:` when `figure_caption_numbers` is on; the manuscript caption stays unnumbered. Color master in editor; greyscale/bw at compile (Milestone 4). Clipboard paste deferred.
- Selecting a **section/chapter** clears the scene editor (placeholder center pane) and shows folder metadata in the Inspector (subtitle, epigraph + attribution; chapter header preview/set). Multi-section compile emits section opener pages; chapter header falls back to the project default.
- **Chapter Edit** keeps the stitch in the center pane. Inspector tabs are **Scene | Chapter | Story Bible**: Scene follows the caret; Chapter edits the open chapter folder without leaving Chapter Edit. Default tab is Scene. Binder chapter selection outside Chapter Edit still uses the exclusive Chapter inspector.

### Custom nodes & marks

Typography (smart quotes, em-dashes, ellipses); scene markers; footnotes (inline `data-rq-fn-ref` + scene-end `data-rq-footnotes` asides with rich text; marker style `ordinal|symbol|id`); manuscript hyperlinks (`a href` for `http`/`https`/`mailto`/`tel`/`sms`; Insert / bubble / context / Ctrl+K dialog; click places the caret, Ctrl/Cmd+click opens); cross-references (`a data-rq-xref` to a chapter, scene, or named anchor) and in-scene anchors (`span data-rq-anchor`); annotations/comments stored as `<scene_id>.annotations/*.json` beside each scene (editor decorations; never inlined into scene HTML; compile ignores them); underline; text align; template pills (`span data-rq-var`, displayed as `<$…>`); context menu with spellcheck, Add to Dictionary, Create Lore Card, insert helpers.

### Live metrics

Single-pass counter (strip tags/comments/annotations, unescape entities, em-dashes as word boundaries):

- Whitespace words + pages for **scene / chapter / manuscript**, each with a **project-session** Δ (baselines frozen at project open; scene switches do not reset)
- Manuscript totals exclude front/back matter; chapter row is hidden for matter scenes
- Publishing page estimate: `(chars including spaces / 6) / 250` (sum characters per scope, then convert)
- Token estimate: `~chars / 4` shown for the open scene only; `word_count` / `character_count` / `token_count` cached on scene sidecars (and lore cards for tokens)

---

## 6. Story Bible & lore graph

- CRUD for Characters / Locations / Lore under `story_bible/` (card schema in SPEC).
- TipTap decoration plugin highlights whole-word name/alias matches (including possessives); HoverCard on hover.
- Lore cards form a directed graph. BFS context for a scene uses `lore_bfs.max_depth` and `max_token_budget` from project config (Depth 0 = mentioned in scene; deeper = referenced by shallower cards).
- Auto-glossaries at compile from `include_in_glossary` cards (`<$glossary.characters>`, etc.).

---

## 7. Compiler & export (Milestone 4)

### HTML book zip + EPUB + print PDF + DOCX (shipped)

1. Job API (`POST /api/projects/{slug}/compile`) builds a profile-agnostic **page IR** off the event loop (thread); status under `_exports/jobs/`. Optional `include_ids` (binder selection) and per-job `overrides` for compile-relevant project settings (export metadata, print, footnotes, emoji, chapter heading format). The Compile dialog uses the same sidebar tabs as Project settings. After a job finishes, and when the project is opened, RubyQuill keeps the newest 3 finished compile jobs and deletes older `_exports/{job_id}/` trees.
2. Walk manuscript sections → chapters → children; concatenate scenes per chapter (no scene titles by default); insert minor breaks between adjacent scenes and major ornaments for binder `break` nodes. Each included scene gets an invisible `rq-scene-{id}` anchor. Cross-references resolve through `_lineage` (a split scene points at the first new scene) and become fragment links; a missing target keeps its label and adds a compile warning. Chapter headings carry `id="rq-chapter-{id}"`.
3. Strip any legacy comment marks; expand closed `<$…>` / `data-rq-var` placeholders (`<$subtitle>` is the book subtitle); inject glossaries. Scene-adjacent `.annotations/` files are never part of scene HTML. Compile rewrites Code / Typewriter to `<code>` / `<pre>`. When `figure_caption_numbers` is true, compile numbers captioned inserted figures once in the IR so every format shows the same `Figure n:` label.
4. **HTML book profile:** generated `index.html` from editable `export/templates/book/` — title, optional subtitle, author, content note, **inlined binder front_matter**, TOC, copyright/imprint. Chrome strings come from **Front Matter → HTML** when that folder exists, otherwise **Default**. The site index keeps its landing-page layout. One HTML file per chapter; **back_matter scenes as pages after chapters**.
5. **EPUB 3 profile (hand-rolled, no EbookLib):** editable `export/templates/epub/` with paper-book pages (cover, title, copyright/colophon, dedication, content note — vertically + horizontally centered where appropriate). Role bodies come from **Front Matter → EPUB** when present, otherwise **Default**. `nav.xhtml` + OPF spine; emoji as 1em SVGs; color CSS only when `export_font_colors`.
6. **Print PDF profile:** deepcopy IR, prepare TTF fonts (from the app font cache when possible) and grey/CMYK images under `_exports/{job_id}/print/`, convert HTML to Typst, compile PDF 1.4 with typst-py. Title, copyright, dedication, and content-note pages come from **Front Matter → Print** when present, otherwise **Default**, while keeping paper-book geometry. Dual-upload margins, optional bleed, folios (`bottom-center`, `bottom-outer`, or `upper-outer`), running headers, recto openers for dedication, content note, TOC, chapters, and sections, TOC page numbers, Contents tracking, hyphenation, even-page padding, and trim type scaling come from `print` settings. Large-print jobs use 18 pt bold folios, 14 pt running headers, and 0.75 in top and bottom margins. Headings are not hyphenated. Chapter-end footnotes are unindented and do not split across pages. External links print in body text color with a dotted underline (`0.18em` dot gap; large print `0.15em`); `print.url_mode` defaults to alpha URL notes at chapter end, with markdown text, inline URL replacement, roman markers, and a back-matter Links page as options. Optional `print.url_qr` adds 20 mm Segno SVG codes on that back-matter Links page, on the outer edge of each row. Default compile targets stay HTML/EPUB; PDF is opt-in. After the PDF artifact is copied, `print/` is removed unless hidden `keep_print_workdir` is true.
7. **DOCX profile:** deepcopy IR, expand placeholders, semantic mono, rewrite xrefs to bookmarks, then write a python-docx-ng document. **Manuscript** is Letter submission layout for agents, editors, and commenting betas. **Book import** uses Heading 1 chapters for Vellum, Atticus, and IngramSpark Book Builder. Fonts are named by default; optional embed writes obfuscated style fonts. Color emoji stays Unicode.
8. Package assets into HTML site zip, `.docx`, `.epub`, and/or `.pdf` (mixed targets → wrapper zip). EPUBCheck runs in CI on a fixture compile, not at runtime.
9. Compile stamps hidden generator metadata `RubyQuill <version> by Gemstone Software (rubyquill.org)` from `app.__version__`: HTML/EPUB `meta name="generator"` (EPUB also in OPF), PDF Typst `document.description`, DOCX `docProps/app.xml` `Application`. Book title, author, publisher, and EPUB UUID stay unchanged.

TOC: section headings only when more than one section; `<ol>` when chapters have real titles, plain `<ul>` when labels are generic “Chapter N”.

### Later targets

- Image greyscale/bw variants deferred.
- PDF/X stamp and binder plates with verso forcing.

### Font colors at compile

- Scan used `theme_*` / `custom_color_*` classes (and named-style `attrs.color`).
- **HTML (always):** emit color-only CSS — `.theme_red { color: #b42318; }`, `.custom_color_a1b2c3 { color: #a1b2c3; }` (print palette from SPEC).
- **epub / docx:** include color only when `export_font_colors` is `true`.
- **print PDF:** color interiors still follow `print.interior` and print manuscript font colors. Links use body text color and a dotted underline (`0.18em` dot gap; large print `0.15em`).

---

## 8. Future hooks

- **Auth:** Routes inject `get_current_user()` (today `{"id": "local_admin", "role": "owner"}`). Paths and WAL already carry `user_id`.
- **v2 AI assistant:** Multi-provider LLM client; Full Story Bible vs BFS lore context; parameter drawer; Markdown→HTML sanitization for LLM paste.

---

## 9. Implementation milestones

| Milestone | Status | Scope |
|-----------|--------|--------|
| **1** | Done | Scaffolding, filesystem engine, UUIDv7, `_folder.json` tree, `.rq.lock`, atomic checkpoint + WAL, Git auto-commit, XDG config, backup/restore |
| **2** | Done | 3-pane IDE, DnD binder, live metrics, custom nodes (breaks, footnotes, comments) |
| **2.5** | Done | Toolbar + bubble menu; named styles + export maps; core + Google fonts; lists; tables; asset picker; figure+caption |
| **3** | Done | Story Bible CRUD, lore highlighting + HoverCards, BFS context, Hunspell (`spylls`) + project dictionary |
| **4** | Partial | HTML book zip + EPUB + print PDF 1.4 + DOCX compile shipped (IR, `<$placeholders>`, jobs, book/epub template packs, Typst print workdir, compile options + binder include, export metadata UI, manuscript and book-import Word files, optional DOCX font embed). **1.0:** Windows installer; glossaries polish; image greyscale/bw variants |
