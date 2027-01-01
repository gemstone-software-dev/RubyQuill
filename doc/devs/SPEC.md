# RubyQuill — On-Disk Layout & File Formats

**Publisher:** Gemstone Software (`gemstone.software`)  
**Backup archive:** `.zip` of a project directory with zip comment `RubyQuill-backup;v1` (legacy `.rquill` still restores). Each backup also includes a recovery kit at the archive root.

This document is the canonical reference for paths, file naming, and on-disk JSON/HTML shapes. Runtime behavior lives in [`ARCHITECTURE.md`](./ARCHITECTURE.md); HTTP/WebSocket contracts in [`API.md`](./API.md).

---

## 1. App-wide config (XDG)

| Path | Purpose |
|------|---------|
| `$XDG_CONFIG_HOME/RubyQuill/config.toml` | App config (fallback `~/.config/RubyQuill/config.toml`) |
| Platform data dir / `$XDG_DATA_HOME/RubyQuill/` | Default `projects_dir`: machine-local pointers, WAL, and git |
| Documents/`RubyQuill` | Default `manuscripts_dir` on a desktop. When `XDG_DATA_HOME` is set, `$XDG_DATA_HOME/RubyQuill/manuscripts` |
| `$XDG_CACHE_HOME/RubyQuill/fonts/` | Derived embed-font cache (fallback `~/.cache/RubyQuill/fonts/`) |
| `$XDG_DATA_HOME/RubyQuill/instance_id.json` | Stable per-data-dir instance id used to namespace the session cookie |
| `$XDG_DATA_HOME/RubyQuill/sessions/<session_id>.json` | App-wide session store files |
| `$XDG_DATA_HOME/RubyQuill/desktop.json` | Desktop app only: `{ "port", "token" }`. The port is reused between launches; the token is new each time |
| `$XDG_DATA_HOME/RubyQuill/desktop.lock` | Desktop app only: empty file, OS-locked while the app runs |
| `$XDG_DATA_HOME/RubyQuill/.webview/` | Desktop app only: browser profile (`localStorage`, cookies, cache) |
| Platform log dir / `$XDG_STATE_HOME/RubyQuill/log/rubyquill.log` | Desktop app only: server log, 1 MB with 3 older files |

### `config.toml` keys

Durations use a shared parser: bare seconds or `30m` / `12h` / `7d` / `2w` / `1y` (**max 1y = 365d**). First-run TOML comments defaults out.

| Key | Default | Meaning |
|-----|---------|---------|
| `projects_dir` | Platform data directory for RubyQuill | Machine-local root: pointers, `_wal/`, and local git |
| `manuscripts_dir` | Documents/`RubyQuill` | Default folder for manuscript trees. `XDG_DATA_HOME` keeps this under the data root |
| `layout_version` | `2` | `2` means the split layout. Missing or `1` triggers a one-time migration |
| `user_name` | OS username or `local_admin` | Local actor id (locks, RPs, git) |
| `machine_name` | hostname | Displayed in lock negotiation |
| `lock_stale` | `30m` | Edit lock abandoned without heartbeat |
| `session_cookie_max_age` | `30d` | Browser `rq_<instance_id>_session` cookie lifetime |
| `session_store_ttl` | `5w` | GC session JSON when `last_seen_at` older |
| `git_auto_commit` | `10m` | Periodic git auto-checkpoint interval |
| `wal_checkpoint_interval` | `30s` | Non-shared dirty-scene HTML flush interval |
| `wal_idle_flush` | `45s` | Shared: flush after typing stops |
| `wal_max_flush` | `3m` | Shared: max flush while continuously dirty |
| `lock_request_timeout` | `45s` | Shared: idle auto-yield countdown |
| `lock_sync_wait` | `90s` | Shared: wait before sync-warning force |
| `lock_heartbeat_disk` | `2m` | Shared: min interval to rewrite `.rq.lock` on disk |
| `keep_print_workdir` | `false` | Hidden: keep `_exports/{job_id}/print/` after PDF compile. Commented out on first run; App Config save preserves a hand-edited `true`. |
| `log_level` | `info` | Hidden: server log detail on stderr, and in the desktop app's log file (`debug` / `info` / `warning` / `error`). HTTP requests and uvicorn lifecycle messages appear only at `debug`. Read at startup. Commented out on first run; App Config save preserves a hand-edited value. |
| `font_cache_max` | `128m` | App-wide LRU cap for derived embed fonts (instanced/merged TTF and color-emoji subsets). Integer bytes or `128m` / `1g`. `0` disables. Commented out on first run. App Config Save preserves a hand-edited value. |

Nested `[cloud_backup]` table (offsite S3-compatible uploads of the same backup zip):

| Key | Default | Meaning |
|-----|---------|---------|
| `enabled` | `false` | When true, lock holder may upload (timer and/or on-demand) |
| `endpoint` | empty | Custom S3 endpoint; empty → AWS |
| `region` | `us-east-1` | Signing / SDK region |
| `bucket` | empty | Target bucket |
| `prefix` | `rubyquill/` | Object key prefix |
| `frequency` | `6h` | Upload interval while open as lock holder; `0` / `0s` = on-demand only |
| `keep` | `14` | Retain newest N objects per project |
| `credentials_file` | `$XDG_CONFIG_HOME/RubyQuill/cloud_backup.credentials.toml` | Advanced path override; UI writes the managed default via credentials API |
| `path_style` | `true` | Informational; SDK chooses URL style |

Duration values are stored as suffixed strings and round-trip that way on save. Legacy `*_seconds` integer keys are still accepted on read. Resolved integer seconds are exposed in the API/config dict alongside the display keys for runtime use.

`instance_id.json` is machine-managed JSON (not a TOML key). Shape:

```json
{
  "instance_id": "k7m2xq",
  "created_at": "<iso8601>"
}
```

### Session store payload

```json
{
  "session_id": "<uuid7>",
  "user_id": "local_admin",
  "created_at": "<iso8601>",
  "last_seen_at": "<iso8601>",
  "active_tab_id": "<uuid>",
  "open_project_slug": "My%20Novel"
}
```

`active_tab_id` and `open_project_slug` are optional.

---

## 2. Project addressing

Projects are addressed by a **URL-encoded slug** of the title (`urllib.parse.quote(title, safe="")`):

- `"My Novel"` → `My%20Novel`
- `"My_Novel"` → `My_Novel` (distinct from the above)

Each slug always has a **machine-local** directory under `projects_dir` and a **manuscript** directory. The local folder holds `.rq.custom.path.json` pointing at the manuscript:

```json
{ "target_path": "/path/to/Documents/RubyQuill/My Novel" }
```

- `project_local_dir` → `projects_dir/<slug>/` — `_wal/`, `.rq.custom.path.json`, and `.git/`
- `project_content_dir` → the pointer’s `target_path` — manuscript, config, locks, `_meta/` including `rq-git.bundle`

New manuscripts default to `manuscripts_dir/<title>`. A custom path remains an override. After every commit, RubyQuill publishes a full git bundle, then an incremental bundle whose prerequisite is the previously published tip. Opening a project imports that bundle.

**Shared** is `shared: true` in `rq.project_config.json`. It turns on automatically when the manuscript folder is inside a detected sync root, unless the writer set Shared by hand (`shared_manual`). UI label: *Shared (between computers or collaborators e.g. through cloud drive)*.

API routes use the slug. An internal UUIDv7 `id` is stored in `rq.project_config.json`.

---

## 3. Project directory tree

Local folder and manuscript folder:

```text
<projects_dir>/My%20Novel/
├── .rq.custom.path.json            # Pointer to the manuscript folder
├── .git/                           # Local history; core.worktree is the manuscript
└── _wal/                           # Always machine-local
    ├── 0195f8a2-7c4b-7...ndjson    # Append-only ProseMirror Step WAL per scene
    ├── active_chapter_edit.json    # Open Chapter Edit session sidecar
    └── chapter_<id>.html/.ndjson   # Stitched chapter buffer + WAL

<manuscripts_dir>/My Novel/
├── .rq.lock                        # Active tab lock file
├── .rq.lock.req                    # Shared: lock request semaphore
├── rq.project_config.json          # Project settings, styles, fonts, compile targets
├── _meta/
│   ├── restore_points.json         # Intentional revision timeline (Save/Close/Compare)
│   ├── rq-git.bundle               # Full Dulwich git bundle
│   ├── rq-git.inc.bundle           # Incremental bundle after the first publish
│   └── rq-git.json                 # { git_sha, base_sha, incremental, ... }
├── _trash/                         # Soft-deleted scenes and lore cards (never hard-unlink)
│   └── _folder.json
├── _lineage/                       # Combine/split/rewrite id maps + parked scene payloads (not trash)
├── _spell/
│   └── project.dic                 # Hunspell-style custom word list (one word per line)
├── manuscript/                     # Section → Chapter → Scene
│   ├── _folder.json                # Root ordering of Sections
│   └── 0195f8a1-.../               # Section folder
│       ├── _folder.json
│       └── 0195f8a2-.../           # Chapter folder
│           ├── _folder.json
│           ├── 0195f8a3-....html   # Scene HTML (UUIDv7 named)
│           ├── 0195f8a3-....json   # Scene sidecar metadata
│           └── 0195f8a3-....annotations/  # One JSON file per annotation
│               └── 0195f8d0-....json
├── story_bible/
│   ├── characters/                 # <uuid7>.json (+ optional .html notes)
│   ├── locations/
│   └── lore/
├── front_matter/
│   ├── default/                    # `_folder.json` + flat scene `.html`/`.json`
│   └── variations/
│       ├── default/                # Always-present role scenes (`meta.epub_role`)
│       ├── html/                   # Optional HTML override (created on demand)
│       ├── epub/                   # Optional EPUB override (created on demand)
│       └── print/                  # Optional Print override (created on demand)
├── back_matter/
│   ├── default/                    # `_folder.json` + flat scene `.html`/`.json`
│   └── variations/
├── assets/
│   ├── images/
│   └── fonts/                      # Project-added Google Fonts (WOFF2)
├── export/
│   └── templates/
│       └── book/                   # Editable HTML book pack (seeded from stock)
└── _exports/                       # Compile jobs + zip artifacts (gitignored; newest 3 finished jobs kept)
```

---

## 4. File format rules

1. **UUIDv7 naming:** Every scene, folder, lore card, and WAL checkpoint id uses time-ordered UUIDv7 (`0195…`). Renaming a scene or moving it across chapters never renames the underlying file. Project folders use URL-encoded title slugs (not UUIDs).
2. **Scene HTML header & pretty printing:** Every scene `.html` starts with:
   ```html
   <!-- rq:scene id="0195f8a3-..." title="The Burnt Ledger" meta="0195f8a3-....json" -->
   ```
   Block elements (`<p>`, `<blockquote>`, `<hr>`, `<aside>`, footnotes `<div>`) **must** be serialized one per line on save so `git diff` operates cleanly at the paragraph level. Inside `<div data-rq-footnotes>`, each `<aside>` is one line.
3. **Named styles in HTML:** `<p data-rq-style="normal">…</p>`, `<span data-rq-char-style="emphasis">…</span>`. Code uses `<code data-rq-char-style="code">`; Typewriter uses `<pre data-rq-style="typewriter">`.
4. **Ad-hoc font color:** color-only classes on spans — no inline `style`, no `data-rq-color`:
   - Named (theme-remapped in the editor): `<span class="theme_red">…</span>` (`red|green|blue|yellow|orange|purple|brown|grey`).
   - Custom hex: `<span class="custom_color_a1b2c3">…</span>` (six lowercase hex digits, no `#`).
5. **Lists:** `data-rq-list-style` on `<ul>` / `<ol>` (`disc|circle|square|dash|none` or ordered variants).
6. **Scene breaks:** In-scene TipTap spacers are `<hr data-rq-break="spacer">`. Page breaks are `<hr data-rq-break="page">` and stay inside the scene (not a binder split). Legacy `none` is accepted on parse and rewritten to `spacer`. Authors do not insert in-scene `minor`/`major` pills; **Insert scene break** splits the scene (or inserts a Chapter Edit minor divider). **Insert major break** does the same split and places a binder major-break leaf between the two new scenes (Chapter Edit inserts a major divider). Binder **major breaks** are separate leaf nodes (`type: "break"`) — JSON sidecar only (`{id}.json`, no HTML) listed in a chapter/matter `_folder.json` `order`. Compile emits `<hr data-rq-break="major">` for binder breaks (with project ornament), `<hr data-rq-break="minor">` between adjacent scenes, and keeps in-scene page breaks. Compile CSS uses `break-before: page` / `page-break-before: always` for page breaks. Compile CSS still matches leftover `none` in unmigrated HTML.
7. **Footnotes:** Inline ref `<sup data-rq-fn-ref="<id>"><a href="#fn-<id>" role="doc-noteref">[<id>]</a></sup>` plus an optional scene-end container (omitted when empty):
   ```html
   <div class="rq-footnotes" data-rq-footnotes="true">
   <aside id="fn-1" data-rq-fn-id="1" role="doc-footnote"><p>…</p></aside>
   </div>
   ```
   Ids are user-assignable slugs matching `[A-Za-z0-9_-]+` (default next integer). Multiple refs may share one id. Deleting the last ref removes its aside (no orphans).
8. **Cross-references and anchors:** An inline atom stores the target, not the words:

   ```html
   <a data-rq-xref="chapter|scene|anchor" data-rq-target="…" data-rq-format="number|title|both|label">Chapter 3</a>
   <span data-rq-anchor="wal" id="rq-wal"></span>
   ```

   `data-rq-target` is a chapter or scene UUIDv7, or an anchor slug (`[A-Za-z0-9_-]+`, unique in the project). The element text is the last resolved label. Compile rewrites `href` (chapter file, `#rq-scene-{id}`, or `#rq-{slug}`) and numbers chapters from the include set. A scene reference follows `_lineage` (active combine/split/rewrite → `outputs[0]`, so a split lands on the before-half). An undone record maps outputs back to `inputs[0]`. Named anchors do not follow that chain; they travel inside the scene HTML.
9. **Annotations (comments):** Not embedded in scene HTML. Each note is
   `<scene_id>.annotations/<uuid7>.json` beside the scene (see §12a). Legacy
   `<mark data-rq-comment="…">` marks are migrated out of HTML on scene load.
10. **Manuscript hyperlinks:** External destinations are ordinary marks:
    `<a href="https://example.com">style guide</a>`. Allowed schemes are
    `http`, `https`, `mailto`, `tel`, and `sms`. Scene HTML stores `href`
    only (no `target` / `rel`). Cross-references remain `a[data-rq-xref]`
    atoms; footnote markers remain `sup[data-rq-fn-ref]`.

---

## 5. `_folder.json`

```json
{
  "id": "0195f8a2-...",
  "type": "chapter",
  "title": "Smoke on the Ridge",
  "subtitle": "A Watcher’s Vigil",
  "number_display": "both",
  "header_image": "assets/images/cinder_crest.png",
  "epigraph_quote": "Do not mistake the great wyrm for a hound of the hills.",
  "epigraph_attribution": "— Annals of the Peak Wardens",
  "drop_cap": "fancy-font",
  "order": [
    "0195f8a3-...",
    "0195f8a4-..."
  ]
}
```

Section folders seed `title`, `subtitle`, `epigraph_quote`, `epigraph_attribution`, and `order` (no `header_image` yet). Chapter `header_image` may be `null` to inherit project `default_chapter_header_image` at compile. Chapter `number_display` is retained on disk; compile uses project `chapter_heading_format` instead.

Manuscript root uses `"id": "manuscript-root"` and `type`/`order` for sections. Section and chapter folders follow the same pattern with nested `order` arrays of child UUIDv7s.

---

## 6. Scene sidecar (`<scene_id>.json`)

Typical fields written alongside the scene HTML (status, POV, setting, notes, summary, and related metadata). The HTML header’s `meta=` attribute points at this filename.

### Combine / split scenes

Structural ops (API `POST …/scenes/combine` and `…/scenes/split`) create **new** UUIDv7 scene(s) and park inputs under `_lineage/` (not trash):

- **Combine** adjacent scenes A then B (same parent `order`, no node between): body is A+B concatenated (no break); title = A’s; sidecar merged (A wins `status`/`pov`/`setting` when set; `notes`/`summary` concatenated); B footnote ids renamed on clash; annotations remapped with an offset.
- **Split** at caret: before → B (A’s title), after → C (`"{title} (cont)"`); sidecar duplicated; footnotes follow refs (aside duplicated if both sides still reference); spanning annotations duplicated with clipped anchors. `major_break: true` also inserts a binder major-break leaf between B and C. Lineage `output_order` lists scenes and that break so undo/redo removes and restores the leaf with the scenes.

Each op writes `_lineage/<op_id>.json` (`op`, `parent_relpath`, `order_index`, `inputs`, `outputs`, `cut_pos`, `undone`, `stale`, `undoable`) and one payload per parked scene (`<op_id>/<scene_id>.json`: html, sidecar, annotations). `op` is `combine`, `split`, or `rewrite` (N inputs, M outputs). Outputs stay live. Undo snapshots the live outputs into that folder, restores inputs at `order_index`, and sets `undone`. Redo requires those restored inputs to still match the snapshot hash; an edit or a deleted output marks the record `stale`. Ctrl+Z / Ctrl+Shift+Z run after TipTap history is empty and skip records with `undoable: false` (open-time break migration). Empty Trash does not remove `_lineage/`.

### Chapter Edit

Manuscript Chapter Edit stitches one chapter’s scenes (and binder major-break leaves) into a machine-local buffer. Front/back matter stay single-scene.

- Enter creates a Restore Point, writes `_wal/active_chapter_edit.json` and `_wal/chapter_<id>.html`, and returns stitched HTML. Scene files stay untouched until write-back.
- Between scenes the buffer contains a `SceneDivider` (`div.rq-scene-divider`) whose visible child is the existing minor or major `hr`. Attributes carry prev/next scene IDs, next title, `break_kind` (`normal`|`major`), and major-break id.
- Footnotes merge into one chapter-end drawer; colliding ids are renamed and stored in `footnote_id_map`. Annotations project into stitched coordinates and reattach by quote/prefix/suffix when offsets drift.
- Checkpoints persist chapter HTML and ProseMirror steps under `_wal/chapter_<id>.*`. Crash resume re-enters Chapter Edit from the sidecar and trailing chapter WAL steps. Per-scene WAL replay is skipped for scenes in the active chapter.
- Commit slices on divider nodes, rejects empty slices, and classifies clusters: in-place overwrite keeps the scene UUID; split, merge, or mixed rewrite mint new UUIDv7s and park inputs in `_lineage/` as `op: "rewrite"`. A major divider writes a binder major-break leaf between the adjacent scenes (reusing the existing leaf id when it is still on disk). Rewrite lineage `output_order` includes those new leaves so undo/redo removes and restores them with the scenes. Removed major-break leaves go to Trash. Discard drops the buffer and leaves scenes unchanged.
- Inspector tabs are **Scene | Chapter | Story Bible**. Scene stays caret-driven (the scene under the caret). Chapter shows the open chapter folder’s `_folder.json` metadata (title, subtitle, epigraph, header image) so authors can edit it without leaving the stitch. Default tab is Scene. Selecting a chapter in the binder outside Chapter Edit still shows the exclusive Chapter inspector.

### Open-time break migration

When `scene_breaks_as_scenes` is not true, a read-write open promotes leftover in-scene pills: top-level `minor` breaks become scene splits; legacy in-scene `major` breaks become a split plus a binder major-break leaf; `none` is rewritten to `spacer` and stays in-scene. Leading, trailing, and doubled structural breaks are stripped. Each rewritten scene gets one non-undoable lineage `split` record. Restored backups omit the flag so the next open migrates.

---

## 7. `rq.project_config.json`

Default seed on project create:

```json
{
  "id": "0195...",
  "title": "My Novel",
  "slug": "My%20Novel",
  "owner": "Clinton",
  "author": "C. Bunch",
  "shared": false,
  "created_at": "<iso8601>",
  "updated_at": "<iso8601>",
  "footnote_placement": "bottom-of-page",
  "footnote_marker_style": "ordinal",
  "chapter_heading_format": "chapter-number-title",
  "drop_caps": { "scope": "none", "lines": 3, "font_family": null },
  "compile_targets": ["html", "docx", "epub"],
  "export_font_colors": false,
  "figure_caption_numbers": false,
  "docx_mode": "manuscript",
  "docx_manuscript_font": "times",
  "docx_scene_break": "vellum",
  "docx_embed_fonts": false,
  "html_profile": "book",
  "emoji_font_mono": "Noto Emoji",
  "emoji_font_color": "Noto Color Emoji",
  "emoji_export": "auto",
  "content_note": "",
  "dedication": "",
  "copyright": "",
  "imprint_name": "",
  "isbn": "",
  "isbns": [],
  "epub_id": null,
  "edition": "",
  "printer_line": "",
  "imprint_logo": null,
  "cover_image": null,
  "major_break_ornament": null,
  "default_chapter_header_image": null,
  "custom_styles": { },
  "project_fonts": [],
  "lore_bfs": { "max_depth": 2, "max_token_budget": 4000 },
  "scene_breaks_as_scenes": true,
  "print": {
    "trim_id": "trade",
    "custom_width": 6.0,
    "custom_height": 9.0,
    "custom_unit": "in",
    "bleed": false,
    "interior": "mono",
    "front_matter_folios": "none",
    "folio_placement": "bottom-center",
    "running_headers": true,
    "chapter_recto": true,
    "even_page_count": true,
    "scale_type_for_trim": true
  }
}
```

| Field | Notes |
|-------|--------|
| `owner` | Project controller (rename/delete/overwrite). Seeded at create from `user_name`. Ownership transfer is future work. |
| `author` | Export byline (`<$author>`). Independent of lock actor. |
| `shared` | Default `false`. Enables lock negotiation. Auto-enabled inside a detected sync root unless `shared_manual` is set. Git bundles are published for every project. |
| `shared_manual` | Set when the writer toggles Shared, so a later open does not override that choice. |

Existing projects migrate missing `owner` from `author`/`user_name`, `shared: false`, `odt` out of `compile_targets`, missing `docx_mode` / `docx_manuscript_font` / `docx_scene_break` / `docx_embed_fonts` defaults, missing manuscript contact fields as empty strings, and drop `export.odt_style` from `custom_styles` on open.

### Export metadata

| Field | Notes |
|-------|--------|
| `html_profile` | `"book"` (default). Reserved: `"blog"`. |
| `docx_mode` | `"manuscript"` (default) or `"book_import"`. Manuscript is a submission/commenting Word file. Book import is a Heading 1 file for Vellum, Atticus, and IngramSpark Book Builder. |
| `docx_manuscript_font` | `"times"` (Times New Roman, default) or `"courier"` (Courier New). Used when `docx_mode` is `manuscript`. |
| `docx_scene_break` | `"vellum"` (centered `***`, default) or `"atticus"` (left-aligned `***`). Used when `docx_mode` is `book_import`. |
| `docx_embed_fonts` | Default `false`. When true, DOCX compile subsets and embeds named style fonts. Manuscript Times New Roman and Courier New stay named only. |
| `manuscript_legal_name` | Legal name for the Manuscript title-page contact block. Empty omits the line. |
| `manuscript_address` | Contact address. Each non-empty line becomes its own title-page line. |
| `manuscript_phone` | Contact phone. Empty omits the line. |
| `manuscript_email` | Contact email. Empty omits the line. |
| `manuscript_pronouns` | Optional pronouns under the legal name. Empty omits the line. |
| `manuscript_affiliations` | Optional professional affiliations. Empty omits the line. |
| `book_title` | Export title; empty → project `title`. |
| `book_subtitle` | Optional title-page subtitle (`<$subtitle>`). Empty omits the line on HTML, EPUB, and print title pages. Running headers, document `<title>`, and the PDF filename stay on the main title. |
| `content_note` | Plain text with paragraph breaks (HTML index + EPUB centered page + print). Blank lines start a new paragraph; a single newline is a line break. |
| `dedication` | Plain text with paragraph breaks for EPUB and print dedication pages (HTML ignores). Blank lines start a new paragraph; a single newline is a line break. |
| `copyright` | Copyright **holder** only; template adds `©` and year. |
| `imprint_name` | Imprint / publisher label. |
| `isbn` | Compatibility alias: first ISBN number. Prefer `isbns`. |
| `isbns` | Ordered copyright-page ISBN rows: `{ "description": "", "isbn": "" }`. Description is freeform (`Paperback`, `Large print`, …). Empty-ISBN rows are dropped. Compile prefixes `ISBN ` unless the value already starts with it, then appends ` (description)` when present. `<$isbn>` expands to every row, joined with `<br />`. Legacy `isbn` migrates to one blank-description row on open. Filled ISBN-10 and ISBN-13 values must pass checksum validation on save and compile. |
| `epub_id` | Internal EPUB unique identifier. `null` until the first EPUB compile, then a UUID reused as `urn:uuid:{epub_id}` in `dc:identifier`. PATCH ignores this field. |
| `edition` | Optional edition line for copyright pages. |
| `printer_line` | Optional printer / manufacturing line for copyright pages. |
| `imprint_logo` | Project-relative image path (`assets/images/…`) or `null`. |
| `cover_image` | Project-relative image path for EPUB cover (`assets/images/…`) or `null`. |
| `major_break_ornament` | Project-relative image for binder major breaks (`assets/images/…`), or `null` for the stock triple-quill SVG (`frontend/public/ornaments/major_scene_break.svg` / compile stock). |
| `default_chapter_header_image` | Project-relative image used when a chapter’s `header_image` is null (`assets/images/…`), or `null` for none. |
| `scene_breaks_as_scenes` | `true` after leftover in-scene minor/major pills have been promoted to binder scenes. New projects seed `true`. Missing/false triggers open-time migration. |
| `print` | Print interior settings. Missing keys fill on open. See below. |
| `chapter_heading_format` | Project-wide chapter heading: `bare-number` (`1`), `chapter-number` (`Chapter 1`), `title`, or `chapter-number-title` (`Chapter 1: title`, default). Compile ignores per-chapter `number_display`. |
| `figure_caption_numbers` | Default `false`. When true, compile prefixes captioned inserted figures with `Figure 1: `, `Figure 2: `, … in HTML, EPUB, DOCX, and print. Numbering walks included binder front matter, chapters, and back matter. Uncaptioned figures, chapter headers, cover, imprint, ornaments, and title/copyright/dedication/content-note role scenes stay unnumbered. The manuscript caption stays the author’s text. |
| `drop_caps` | `{ scope, lines, font_family }`. `scope`: `none` (default), `chapters`, `major` (chapters and major breaks), or `all` (chapters, major and minor breaks). `lines`: `2` or `3` (default). `font_family`: a core or project family, or `null` for the body font. Missing or invalid values are repaired on open. The per-chapter `drop_cap` field is not read. |
| `footnote_placement` | `bottom-of-page` (new-project default) or `end-of-chapter`. Print PDF honors this value. HTML and EPUB still gather notes with the chapter. |

### `print`

| Field | Default | Notes |
|-------|---------|--------|
| `trim_id` | `"trade"` | `pocket` 4.25×7, `compact` 5×8, `digest` 5.5×8.5, `trade` 6×9, `b_format` 5.06×7.81, `a5` 5.83×8.27, `royal` 6.14×9.21, or `custom`. |
| `custom_width` / `custom_height` | `6` / `9` | Author’s unit. Used when `trim_id` is `custom`. Width 4–8.5 in, height 6–11.69 in. |
| `custom_unit` | `"in"` | `"in"` or `"mm"`. |
| `bleed` | `false` | When true, print PDF layout adds 0.125″ on top, bottom, and outside only. |
| `interior` | `"mono"` | `"mono"` → 8-bit grey PNG and Noto Emoji. `"color"` → CMYK JPEG via vendored `CGATS21_CRPC1.icc` (240% TAC), plus a COLRv1 subset of Noto Color Emoji for used clusters. Masters stay untouched. |
| `front_matter_folios` | `"none"` | `"none"` or `"roman"`. Roman folios appear on every front-matter page except blanks, including Contents. Front matter has no running headers. Arabic `1` starts on the first chapter. |
| `folio_placement` | `"bottom-center"` | `"bottom-center"`, `"bottom-outer"`, or `"upper-outer"`. Outer folios follow the displayed page: odd pages are recto, even pages are verso. |
| `running_headers` | `true` | Book title on verso, author on recto. Side follows the displayed page counter. |
| `chapter_recto` | `true` | Chapters, sections, and TOC start on a recto; blank verso inserted when needed. Dedication and content note always start on a recto. |
| `even_page_count` | `true` | Append a blank verso when the last page is odd. |
| `scale_type_for_trim` | `true` | Scale print type from current sizes and retarget Normal line height `1.75`. Pocket `0.80` / `1.30`; compact and B-format `0.85` / `1.35`; digest and A5 `0.88` / `1.38`; trade and Royal `0.90` / `1.40`. Custom uses the nearest named trim by width. |
| `large_print` | compile-only | Not stored on the project. Compile Print may send `print.large_print: true` for one PDF job. Overlay: Atkinson Hyperlegible Next; body 18pt; subheads 20pt; headings 22pt; Code/Typewriter Atkinson Hyperlegible Mono 18pt; Normal line height 1.25; running headers 14pt; folios 18pt bold; footnotes 18pt; top and bottom margins `0.75in`; `header-ascent` and `footer-descent` `50%`; hyphenation off; first-line indent 0, with a 0.85em paragraph gap when Normal has none; no drop caps; small caps off; italic paragraph styles in roman; inline emphasis as solid underline; force `scale_type_for_trim` off. The Compile dialog also selects back-matter URL notes, Links-page QR codes when URL display is notes, chapter-end footnotes, and bottom-outer page numbers for that job; the author can still change any of them. PDF compile honors the job URL placement, QR flag, footnote placement, and folio placement and does not force those values again. HTML and EPUB ignore the flag. PATCH drops it. |
| `url_mode` | `notes` | Print URL display: `notes`, `markdown` (link text only), or `inline` (replace text with the destination). |
| `url_marker_style` | `alpha` | URL-note markers: `alpha` (`a, b, c`) or `roman` (`i, ii, iii`). Used when `url_mode` is `notes`. |
| `url_placement` | `end-of-chapter` | URL-note collection: `end-of-chapter` or `back-matter`. Used when `url_mode` is `notes`. |
| `url_qr` | `false` | When true with `url_mode` `notes` and `url_placement` `back-matter`, the generated Links page prints a 20 mm SVG QR code on the outer edge of each destination: right on a recto, left on a verso. Chapter-end notes ignore the flag. The stored value is kept when placement returns to `end-of-chapter`. |
| `toc_tracking` | `"auto"` | `"auto"`, `"leaders"`, `"bands"`, or `"none"`. `auto` prints leader dots on black-and-white interiors and alternate-row bands on color interiors. `leaders` fills the gap between a Contents title and its page number with dots (`0.25em` gap; large print uses `0.5em`). `bands` shades every other linked Contents row: APH pastel yellow on color, light gray on black and white. `none` keeps a blank gap. Section headings stay unshaded. |

Compile writes hidden generator metadata `RubyQuill <version> by Gemstone Software (rubyquill.org)` using `app.__version__`. HTML pages and EPUB XHTML/OPF use `meta name="generator"`. Print PDF sets Typst `document.description` (PDF Subject). DOCX sets `docProps/app.xml` `Application`. Title, author, imprint, ISBN copyright rows, and the EPUB UUID identifier stay book metadata.

DOCX compile deep-copies the IR, expands placeholders, runs semantic mono, and rewrites cross-references to in-document bookmarks (`mode="docx"`). Named-anchor citations use the chapter label. Manuscript citations also append a `PAGEREF` field. Each ordered list restarts at 1 unless the HTML `start` attribute sets another first number. Manuscript mode writes US Letter, 1 inch margins, 12 pt Times New Roman or Courier New, double spacing, a title page with optional Shunn contact lines, word count, a running header, `#` scene breaks, and real Word footnotes. A later citation of the same note writes a `NOTEREF` field to a bookmark on that footnote’s reference mark, with the displayed number cached in the field. Contact lines are left-aligned and single-spaced; blank fields are omitted. Book import writes Heading 1 chapter and section titles, page breaks before those titles, `***` scene breaks, dedication and binder front/back scenes, and omits generated title, copyright, and TOC pages. Built-in styles map through `export.docx_style`. User styles become custom Word styles. Default compile names fonts and does not write a `word/fonts` part. When `docx_embed_fonts` is true, compile instances named style faces to TTF, subsets used glyphs, obfuscates them as `word/fonts/*.odttf`, and writes `fontTable` embeds. Manuscript Times New Roman and Courier New stay named only. Color emoji stays Unicode.

Print PDF compile writes a job workdir at `_exports/{job_id}/print/` with prepared TTF fonts instanced from the WOFF2 masters, grey PNG or CMYK JPEG images, `book.typ`, and `book.pdf`. Instanced faces, merged Noto Emoji, and color-emoji subsets are copied from the application font cache under `$XDG_CACHE_HOME/RubyQuill/fonts/` when a matching entry exists; cache size follows `font_cache_max`. The DOCX writer names fonts with `w:rFonts`. Optional `docx_embed_fonts` reuses the same TTF helpers and cache, then obfuscates subset faces into the Word package. After the downloadable PDF is copied out, compile deletes `print/` unless `keep_print_workdir` is true in `config.toml`. Each project keeps the newest 3 finished compile jobs (`done` / `error`); older job JSON and `_exports/{job_id}/` trees are pruned after a compile finishes and when the project is opened. Typst-py compiles PDF 1.4. Page size follows `print.trim_id` (or custom size). Dual-upload margins are outside/top/bottom `0.5in` and inside `max(0.625in, KDP gutter for page count)`. Large-print jobs keep the outside and inside margins and raise top and bottom to `0.75in`. Bleed grows the page on top, bottom, and outside only. Compile lays out once with the default inside margin, then recompiles once if the page count needs a larger gutter. The interior spine is title (recto), copyright/imprint (verso when present), dedication, content note, binder front matter, TOC, chapters, and back matter. Dedication and content note start on a recto. When `chapter_recto` is on, TOC, chapters, and sections do too. `rq-open-recto` marks an even page blank and uses `pagebreak(to: "odd")` so the verso is actually inserted. Cover wrap is a separate file. Front-matter folios follow `print.front_matter_folios`; arabic numbering starts at the first chapter. Folios, running headers, recto openers, TOC page numbers, Contents tracking, English hyphenation, even-page padding, and trim type scaling follow the `print` layout fields. Headings set `hyphenate: false`. When `scale_type_for_trim` is on, compile deep-copies `custom_styles` for the job, scales every `font_size_pt`, and replaces screen line height `1.75` with the trim target. Title-page type, folios, running headers, and footnotes scale with the same factor; notes and folios stay at least 8pt when possible. When compile `print.large_print` is true, PDF compile instead applies the Atkinson large-print overlay, forces trim scaling off, turns hyphenation off, drops first-line indent, drops small caps, sets italic paragraph styles in roman, prints inline emphasis as solid underline, sets running headers to 14pt and folios to 18pt bold, raises top and bottom margins to `0.75in`, sets `header-ascent` and `footer-descent` to `50%`, and still leaves stored styles, HTML, and EPUB unchanged. Print links stay dotted underline, with a `0.15em` dot gap. Front matter has no running headers. When `front_matter_folios` is `roman`, every front-matter page except blanks shows a roman folio, including Contents. Body headers and arabic folios start with the chapters. Blank versos and chapter/section openers omit headers and folios. After xref rewrite (`mode="print"` labels), `rewrite_print_links` applies `print.url_mode`. Default `notes` keeps the link text, adds an alpha or roman superscript glued to the last word, and lists destinations under a Heading 3 **Links** heading (0.9em) at chapter end, with the 30% rule above **Links** only when **Links** is not at the top of the page, or on a generated recto back-matter **Links** page (Heading 2, centered rule below, Heading 2 TOC entry). When `print.url_qr` is true, that Links page writes a Segno SVG QR for each note `href` into the print workdir (standard QR, error floor `L` with Segno boost, 4-module quiet zone, black on white) and places it at 20 mm on the outer edge of the destination text: right on a recto, left on a verso, so the code stays off the gutter. Codes skip greyscale/CMYK image prep and stay vector. Chapter-end notes stay a text list. `markdown` keeps the link text only. `inline` replaces the link text with the destination. Destinations already shown as the link text get no marker. `mailto:` prints the address; `tel:` / `sms:` print the number (visual separators kept; `ext` and a `+` `phone-context` included). Footnotes, cross-references, and internal hrefs stay unchanged. Print links use body text color and a dotted underline with an em gap (`0.18em`; large print `0.15em`), and drop link-local font color and the manuscript solid underline. Color interiors still print manuscript font colors outside links. HTML and EPUB keep clickable links. The rewrite runs on print-path copies only and does not mutate shared IR. Print headings and chapter chrome use `custom_styles` (`heading_1/2/3`, `chapter_title`, `chapter_subtitle`, epigraph), including `font_family` and `small_caps`. Print footnotes follow `footnote_placement`: Typst page-bottom notes by default, or styled notes at chapter end when set to `end-of-chapter`. Chapter-end notes have no first-line indent, and each note stays on one page. Scene figures print as blocks outside paragraph markup, at the stored size and alignment (default centered, 90% of the text width). Typst figure numbering is off; captions print the compile HTML text, including `Figure n:` only when `figure_caption_numbers` is true. PDF/X and plates are later work.

### `export_font_colors`

Default `false`. Controls whether **docx / epub** include font colors at compile. **HTML always includes** color-only CSS for used `theme_*` / `custom_color_*` classes and for `attrs.color` on named styles. Print PDF links use body text color and a dotted underline with an em gap (`0.18em`; large print `0.15em`) regardless of this flag. Color interiors still print manuscript font colors.

### Emoji fonts

Emoji are content glyphs, not manuscript styles. Style `font_family` pickers exclude emoji faces; every style stack appends the project emoji fallbacks.

| Field | Default | Notes |
|-------|---------|--------|
| `emoji_font_mono` | `"Noto Emoji"` | B&W / print fallback (bundled OFL). |
| `emoji_font_color` | `"Noto Color Emoji"` | Editor always uses this; COLRv1 WOFF2 master. |
| `emoji_export` | `"auto"` | `"auto"` → color for HTML; `"color"` / `"mono"` force the HTML face. HTML embed subsets COLRv1 to used emoji clusters; skip color (and mono if unused) when the book has no emoji. EPUB replaces every used cluster with a 1em SVG (alt text is the cluster) regardless of this setting. |

`export_font_colors` controls **text** color marks for docx/epub. It does not change print PDF link styling. It does not select emoji fonts; use `emoji_export` / `emoji_font_*` for that.

Print / export palette for named tokens (light paper; same as editor light theme):

| Token | Hex |
|-------|-----|
| red | `#b42318` |
| green | `#166534` |
| blue | `#1d4ed8` |
| yellow | `#a16207` |
| orange | `#c2410c` |
| purple | `#6d28d9` |
| brown | `#78350f` |
| grey | `#4b5563` |

### `custom_styles`

Word-like paragraph and character styles. Built-ins are editable but not deletable.

**Built-in paragraph (toolbar):** `Normal`, `Heading 1`, `Heading 2`, `Heading 3`, `Block Quote`, `Typewriter`.  
**Built-in paragraph (hidden / compile chrome):** `Section Title`, `Chapter Title`, `Subtitle`, `Epigraph`, `Epigraph Author`, `Book Title`, `Book Subtitle`, `Book Author` — `hidden: true`; appear in the Style editor only; `export.css_class` matches compile header classes (`rq-section-title`, `rq-chapter-title`, `rq-chapter-subtitle`, `rq-chapter-epigraph`, `rq-chapter-epigraph-author`, `rq-book-title`, `rq-book-subtitle`, `rq-book-author`). Title-page type on HTML, EPUB, and print reads Book Title / Book Subtitle / Book Author.  
**Built-in character:** `Emphasis`, `Strong Emphasis`, `Code`.

`Typewriter` defaults to Courier Prime, no first-line indent, and `export.html_tag` `pre` (`rq-typewriter`). `Code` defaults to Courier Prime and `export.html_tag` `code` (`rq-char-code`). HTML and EPUB compile keep or rewrite those styles to `<pre>` and `<code>` so Kindle still sees monospace when publisher fonts are off. CSS stacks for those faces end in `monospace`. Scene pretty-print preserves whitespace inside `<pre>`.

`attrs` is a sparse patch — only explicitly set keys are applied; omitted keys inherit. Do **not** store `font_weight: 400` or `italic: false` unless forcing those values. Optional boolean attrs: `italic`, `underline`, `small_caps` (store only when `true`).

```json
{
  "name": "Normal",
  "builtin": true,
  "based_on": null,
  "next_style": "normal",
  "attrs": {
    "font_family": "Source Serif 4",
    "font_size_pt": 12,
    "line_height": 1.75,
    "first_line_indent_em": 1.5,
    "space_before_em": 0,
    "space_after_em": 0,
    "align": "left"
  },
  "export": {
    "docx_style": "Normal",
    "css_class": "rq-normal",
    "html_tag": "p"
  }
}
```

New character styles default `export.html_tag` to `span`; paragraph styles default to `p`.

**Paragraph separation.** The Styles preset writes `first_line_indent_em`, `space_before_em`, and `space_after_em` on Normal; it is not stored as its own setting. "Indented, no gap" is `1.5 / 0 / 0` (the new-project default) and "Gap, not indented" is `0 / 0 / 0.85`. Migration never changes stored values. A custom style based on Normal inherits these three attrs in the editor, HTML, EPUB, and print unless it sets them.

**Openings.** `mark_openings` in `app/compile/openings.py` adds `data-rq-opening` to the first Normal paragraph of a chapter (`chapter`), after a minor or major break (`minor`, `major`), and of a back-matter page (`matter`). In-scene spacers and page breaks do not count, and an opening that starts with another kind of block gets no marker. Marked paragraphs are flush left in HTML, EPUB, and print.

**Drop caps.** `app/compile/drop_caps.py` wraps the opening letter, with any opening quotation mark, in `span.rq-drop-cap` at render time, on chapter pages only; the shared IR is not changed. HTML and EPUB float the span, sized from the font's cap height. Print passes the paragraph to a Typst helper, `rq-drop-cap`, which measures how much text fits beside the letter and lets following Normal paragraphs use leftover room. DOCX and large print skip drop caps. The cap font is bundled and license-checked like a style font. A missing font or letter falls back to the body font and adds a compile warning.

### `project_fonts`

```json
[
  {
    "id": "0195...",
    "family": "Literata",
    "source": "google",
    "license": "OFL-1.1",
    "weights": [400, 700],
    "files": ["assets/fonts/Literata/roman.woff2", "assets/fonts/Literata/italic.woff2"],
    "variable": true,
    "faces": [
      {"file": "assets/fonts/Literata/roman.woff2", "style": "normal", "weight": "200 900", "variable": true},
      {"file": "assets/fonts/Literata/italic.woff2", "style": "italic", "weight": "200 900", "variable": true}
    ]
  }
]
```

`license` is `OFL-1.1`, `Apache-2.0`, `UFL-1.0`, or `unknown`. Uploads also set `source: "upload"` and `license_ack: true`. Canonical license texts live once under the app `fonts/core/` tree; HTML/EPUB copy each needed file once into the export `fonts/` root.

WOFF2 files live under `assets/fonts/<family>/`. New downloads store full masters (`roman.woff2` / `italic.woff2` for variable families). Older projects may still list discrete `{weight}.woff2` files.

Bundled core families live under the app’s `fonts/core/` tree as the same kind of masters: one roman and one italic WOFF2 for each variable family, and static roman and italic files for IBM Plex Mono (400/500) and Courier Prime (400/700). Core families are Source Serif 4, Libre Baskerville, EB Garamond, Crimson Pro, Literata, Source Sans 3, IBM Plex Sans, Open Sans, Atkinson Hyperlegible Next, Source Code Pro, IBM Plex Mono, Courier Prime, and Atkinson Hyperlegible Mono. HTML and EPUB copy those masters. Print compile instances them to TTF for the weights and styles the manuscript uses. Small-caps layout is detected per face (`smcp`); faces without that feature synthesize small caps. Courier Prime is not treated as a native small-caps face.

---

## 8. Lock files (`.rq.lock` / `.rq.lock.req`)

```json
{
  "lock_id": "<uuid7>",
  "user_id": "Clinton",
  "machine_name": "workstation",
  "session_id": "<uuid7>",
  "tab_id": "<uuid>",
  "acquired_at": "<iso8601>",
  "heartbeat_at": "<iso8601>",
  "yielded_to_req_id": null,
  "denied_req_id": null,
  "yield_git_sha": null
}
```

Shared request semaphore (`.rq.lock.req`), written only by the requester:

```json
{
  "req_id": "<uuid7>",
  "requester_user": "Clinton",
  "requester_machine": "travel-laptop",
  "requester_session_id": "<uuid7>",
  "requester_tab_id": "<uuid>",
  "requested_at": "<iso8601>"
}
```

When `shared: true`, holders yield via restore point + `_meta/rq-git.bundle`; requesters must fetch the bundle tip before completing acquisition. `lock_id` fences every content write. Excluded from backups: `.rq.lock`, `.rq.lock.req`, `_wal/`, `.rq.custom.path.json`.

---

## 9. Restore Points (`_meta/restore_points.json`)

Intentional revision timeline. Periodic HTML WAL flushes and durability-only Git commits are **not** Restore Points.

Created on **Save**, **Close** (including leaving a project to Open another), entering **Revision Compare**, and after a whole-scene **restore** from an older point.

```json
{
  "version": 1,
  "points": [
    {
      "id": "0195f8c0-…",
      "created_at": "2026-12-05T16:02:00Z",
      "created_by": "local_admin",
      "reason": "save",
      "git_sha": "abc123…",
      "label": null
    }
  ]
}
```

| Field | Notes |
|-------|--------|
| `id` | UUIDv7 |
| `created_at` | UTC ISO-8601 with `Z` only (never a local offset on disk/API). UI displays in the browser’s locale timezone |
| `created_by` | `get_current_user()["id"]` (multi-author ready) |
| `reason` | `save` \| `close` \| `compare` \| `restore` |
| `git_sha` | Dulwich commit SHA of the project snapshot (existing HEAD when the tree is clean) |
| `label` | Optional user label; `null` by default |

Git remains the snapshot store; this index is the authoritative filter for the revision UI. Document-level compare (TipTap decorations) uses scene HTML at two SHAs — not raw `git diff` of HTML source.

---

## 10. WAL

### Chapter Edit WAL (`_wal/chapter_<chapter_uuid7>.ndjson`)

Same step/checkpoint line shapes as the scene WAL, keyed by `chapter_<id>`. The stitched HTML checkpoint is `_wal/chapter_<id>.html`. `active_chapter_edit.json` records the open session (`chapter_id`, `original_order`, footnote map, scene sidecars).

### Scene WAL (`_wal/<scene_uuid7>.ndjson`)

Append-only NDJSON. Step lines:

```json
{"ts": 1743950001, "user_id": "local_admin", "type": "steps", "parent_checkpoint": "0195f8b0-...", "steps": [...]}
```

Checkpoint markers:

```json
{"ts": 1743950030, "user_id": "local_admin", "type": "checkpoint", "checkpoint_id": "0195f8b9-..."}
```

HTML checkpoints write via `*.html.tmp` → `fsync` → atomic rename to `<scene_uuid7>.html`.

### Ops WAL (`_wal/ops.ndjson`)

Thin project-level journal for **structural** mutations (create/move/trash/restore/lore). Filesystem remains the source of truth; ops lines carry only intent ids/relpaths (no trash payloads).

```json
{"ts":1743950001,"user_id":"local_admin","op_id":"0195…","type":"intent","op":"soft_delete_section","args":{"section_id":"…"}}
{"ts":1743950002,"user_id":"local_admin","op_id":"0195…","type":"confirm"}
```

Incomplete intents (no matching `confirm`/`abort`) are recovered idempotently on project open.

---

## 11. Story Bible cards

Path: `story_bible/{characters|locations|lore}/<uuid7>.json`

```json
{
  "id": "0195f8c0-...",
  "category": "character",
  "slug": "kaelen-vance",
  "name": "Kaelen Vance",
  "aliases": ["Kaelen"],
  "role": "Protagonist",
  "include_in_glossary": true,
  "glossary_blurb": "Scarred hunter hired to end the Ember Tithe.",
  "attributes": {
    "affiliation": "Oakhaven",
    "weapon": "Cold-iron spear"
  },
  "relationships": [
    {"target_id": "0195f8c1-...", "relation": "Hunts"}
  ],
  "description": "<p>A veteran of the border wars who still keeps a tarnished silver sovereign turning between scarred knuckles...</p>",
  "backstory": "<p>Once chased ghosts for coin; now chases the only kind that breathes fire.</p>",
  "timeline_overrides": [
    {
      "valid_from_scene_id": "0195f8a9-...",
      "glossary_blurb": "Hunter who ended Vaelith atop Mount Pyre."
    }
  ],
  "token_count": 312
}
```

Soft-deleted cards move under `_trash/` (never hard-unlinked).

---

## 12. Spell dictionary

`_spell/project.dic` — comment header plus one word per line. Lore card names/aliases are accepted at runtime without being written here.

---

## 12a. Annotations (`<scene_id>.annotations/<uuid7>.json`)

One file per annotation, stored next to the scene HTML/JSON as
``manuscript/<section>/<chapter>/<scene_id>.annotations/<anno_id>.json``
(same sibling layout under front/back matter). Live author notes use
`review_id: null`. A future Review RP flow may set `review_id` without
changing this shape.

```json
{
  "version": 1,
  "id": "0195f8d0-…",
  "review_id": null,
  "scene_id": "0195f8a3-…",
  "kind": "comment",
  "author_id": "local_admin",
  "author_display": "local_admin",
  "created_at": "2026-12-08T02:00:00Z",
  "updated_at": "2026-12-08T02:00:00Z",
  "body": "Is the mule still limping here?",
  "resolved": false,
  "resolved_at": null,
  "resolved_by": null,
  "parent_id": null,
  "anchor": {
    "from": 580,
    "to": 603,
    "quote": "vast silhouette blotted",
    "prefix": "the ",
    "suffix": " out the"
  }
}
```

| Field | Notes |
|-------|--------|
| `id` | UUIDv7; filename stem |
| `review_id` | `null` for live notes; reserved for future review snapshots |
| `scene_id` | Scene UUIDv7 |
| `kind` | `comment` (room for later kinds) |
| `author_id` / `author_display` | From `get_current_user()` |
| `created_at` / `updated_at` | UTC ISO-8601 with `Z` |
| `anchor.from` / `to` | ProseMirror positions at create/last sync |
| `anchor.quote` + `prefix` / `suffix` | Reattach after edits |

Annotations move with the scene (binder move / trash restore pack the
``.annotations`` directory). They are included in project backups and never
written into scene HTML. Compile ignores the annotation store. Legacy
`<mark data-rq-comment>` HTML is migrated into this store on scene load.

---

## 13. Backup / restore (`.zip`)

- **Backup:** zip of the project content directory (excludes lock files, `_wal/`, custom-path pointer). Archive comment is `RubyQuill-backup;v1`. Suggested download name `{title}-YYYY-MM-DD.zip` (UTC date; human title, not slug).
- **Recovery kit** (injected at archive root, not stored in the live project tree): `Recover_my_manuscript.txt`, `recover_manuscript.py`, `recover_manuscript.ps1`. Scripts walk `_folder.json` order, emit H1/H2/H3 + `section-break` / `chapter-break` / `scene-break` separators, accept an output filepath, and leave `assets/images/` for manual recovery.
- **Restore:** valid zip; must contain `rq.project_config.json`. Zip comment must start with `RubyQuill-backup;` **or** be empty/absent (legacy). Wrong non-empty comment → reject. Recovery kit files are stripped before writing into `projects_dir`. Restore writes the manuscript under `manuscripts_dir` and creates the local pointer, WAL, and git. If the archive contains `_meta/rq-git.bundle`, that history is imported. Existing slug → **409** unless `confirm_overwrite=true` (delete-and-replace). `new_title` restores as a new project (new slug) without deleting the source. Legacy `.rquill` uploads remain accepted.
- **Cloud backup (optional):** Same zip uploaded via the MinIO Python SDK to S3-compatible storage (thin adapter in `app.fs.s3_compat`). Only the open lock holder uploads. Object key `{prefix}{title}/{title}-YYYYMMDD-HHMMSSffffffZ.zip` where `{title}` is the URL-decoded project slug (filesystem `My%20Novel` → `My Novel`; `/`/`\` replaced with `_`). Prefix is normalized (no leading slash, collapsed `//`, trailing `/`). Do **not** embed the percent-encoded slug — MinIO encodes once for HTTP; double-encoding (`%2520`) breaks RustFS/MinIO consoles. Skips when content mtime ≤ last successful watermark (`$XDG_DATA_HOME/RubyQuill/cloud_backup_state.json`). After put, prune oldest beyond `keep`. Soft-fail (status `error`); no restore-from-bucket UI (download object + local restore). Credentials are app-managed (`PUT/DELETE /api/config/cloud-backup/credentials`); GET config exposes `credentials_configured` only. `frequency` `0` disables the IdeShell timer (on-demand ribbon only).
