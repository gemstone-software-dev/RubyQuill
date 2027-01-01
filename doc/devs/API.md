# RubyQuill — HTTP & WebSocket API

Interactive OpenAPI UI when the backend is running: http://127.0.0.1:8000/docs  

On-disk paths and schemas: [`SPEC.md`](./SPEC.md). Design overview: [`ARCHITECTURE.md`](./ARCHITECTURE.md).

Base URL (dev): `http://127.0.0.1:8000`. Vite proxies `/api` and `/ws` from the frontend origin.

Auth today: `get_current_user()` returns `{ id: user_name, machine: machine_name, role }` from `config.toml` (`role` is `owner`/`editor` per project `owner`). Cookie `rq_<instance_id>_session` identifies the browser session store.

---

## Health & identity

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/health` | Liveness |
| GET | `/api/me` | Current user stub |
| POST | `/api/desktop/show` | Bring the desktop window to the front. Needs the `X-RubyQuill-Desktop-Token` header (**403** if wrong); **404** when not running as the desktop app |
| POST | `/api/desktop/save` | Write the request body to the path chosen in the desktop Save dialog. **404** when not running as the desktop app; **409** when no path is waiting. The path can be used once |

---

## App config

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/config` | Read app TOML settings (includes nested `cloud_backup` with `credentials_configured`; never secrets or credentials path) |
| PUT | `/api/config` | Update settings (`projects_dir`, `manuscripts_dir`, `user_name`, `machine_name`, `lock_stale`, flush/lock timeouts, `font_cache_max`, `cloud_backup`, …) |
| POST | `/api/config/cloud-backup/test` | HeadBucket probe with current `cloud_backup` settings → `{ ok, detail? }` (never returns secrets) |
| PUT | `/api/config/cloud-backup/credentials` | Body `{ access_key_id, secret_access_key }` → write managed credentials file (`0600`) → `{ ok, credentials_configured }` |
| DELETE | `/api/config/cloud-backup/credentials` | Remove managed credentials file → `{ ok, credentials_configured, cleared }` |
| POST | `/api/config/instance-id/regenerate` | Rotate app `instance_id` (in data dir) and session cookie namespace |

---

## Session

Prefix: `/api/session`. Cookie name: `rq_<instance_id>_session` (legacy `rq_session` is migrated once).

| Method | Path | Purpose |
|--------|------|---------|
| GET/POST | `/api/session` | Ensure cookie + XDG session store; lazy GC of stale store files |
| PATCH | `/api/session` | Refresh `last_seen_at`; optional `active_tab_id` / `open_project_slug` |

---

## Projects

Prefix: `/api/projects`. Slugs are URL-encoded project titles (see SPEC).

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/projects` | List projects |
| POST | `/api/projects` | Create (`{ "title", "custom_path?", "shared?" }`); **409** if slug exists. Default manuscript folder is `manuscripts_dir/<title>` |
| POST | `/api/projects/folder-for-title` | Unused folder under a chosen parent (`{ "parent", "title" }`) → `{ "path" }`. Same names as a new manuscript folder |
| POST | `/api/projects/link` | Link existing folder (`{ "path" }`); writes local `.rq.custom.path.json` |
| GET | `/api/projects/{slug}` | Project summary + config (`owner`, `shared`, `custom_path`, …) |
| PATCH | `/api/projects/{slug}` | Rename (owner-only); body `{ "title", "tab_id?" }` |
| DELETE | `/api/projects/{slug}?confirm=true` | Delete (owner-only); requires `confirm=true` |
| POST | `/api/projects/restore` | Multipart: `file` (`.zip` or legacy `.rquill`), form `confirm_overwrite`, optional `new_title`. Requires `rq.project_config.json`; zip comment must be `RubyQuill-backup;…` or empty (legacy). Wrong comment / missing config → validation error; existing slug without confirm → **409** |
| GET | `/api/projects/{slug}/backup` | Download `{title}-YYYY-MM-DD.zip` (excludes locks/WAL/pointer; comment `RubyQuill-backup;v1`; includes recovery kit) |
| POST | `/api/projects/{slug}/cloud-backup` | Lock-holder only. Body `{ "tab_id", "force?", "lock_id?" }`. Uploads backup zip to configured S3-compatible storage. Returns `{ status: uploaded\|skipped\|disabled\|error, detail?, key? }` (soft-fail for remote errors) |
| GET/PATCH | `/api/projects/{slug}/config` | Read / patch project config (`author`, `shared`, `custom_styles`, `project_fonts`, `print`, `chapter_heading_format`, `drop_caps`, …). `shared` is allowed on every project. `print` is `{ trim_id, custom_width, custom_height, custom_unit, bleed, interior, front_matter_folios, folio_placement, running_headers, chapter_recto, even_page_count, scale_type_for_trim, toc_tracking }`. `toc_tracking` is `auto`, `leaders`, `bands`, or `none`. Compile overrides may also send job-only `print.large_print`; PATCH does not store it. Export metadata also includes `book_title`, `book_subtitle`, `isbn`, `isbns`, `edition`, and `printer_line`. `isbns` is `[{ description, isbn }, …]`; `isbn` remains a compatibility alias for the first number. Filled ISBN-10/ISBN-13 values must pass checksum validation (**400**). GET may include `epub_id`; PATCH ignores it. `chapter_heading_format` is `bare-number`, `chapter-number`, `title`, or `chapter-number-title`. `figure_caption_numbers` is a boolean, default `false`. `drop_caps` is `{ scope, lines, font_family }`: `scope` is `none`\|`chapters`\|`major`\|`all`, `lines` is `2` or `3`, and `font_family` is a string or `null`. PATCH replaces the whole object, omitted keys return to their defaults, and invalid values return **400**. DOCX defaults: `docx_mode` (`manuscript`\|`book_import`), `docx_manuscript_font` (`times`\|`courier`), `docx_scene_break` (`vellum`\|`atticus`) |
| POST | `/api/projects/{slug}/git/commit` | Manual git checkpoint (`{ "summary" }`) |
| POST | `/api/projects/{slug}/compile` | Start compile job. Body: `{ "targets": ["html"\|"docx"\|"epub"\|"pdf", …], "profile?": "book", "include_ids?": ["…"], "overrides?": { book_title, book_subtitle, content_note, dedication, copyright, imprint_name, isbn, isbns, edition, printer_line, imprint_logo, cover_image, html_profile, export_font_colors, docx_mode, docx_manuscript_font, docx_scene_break, major_break_ornament, default_chapter_header_image, print, footnote_placement, footnote_marker_style, emoji_export, emoji_font_mono, emoji_font_color, chapter_heading_format, figure_caption_numbers } }` → **202** `{ job_id, job }` (**409** if busy). Overrides apply to that job only. Unknown `docx_mode` / `docx_manuscript_font` / `docx_scene_break` values return **400**. `print.large_print` restyles that PDF only (Atkinson Hyperlegible Next/Mono, 18/20/22 pt, italic paragraph styles in roman, inline emphasis as underline, 18 pt bold folios, 0.75 in top and bottom margins) and is ignored by HTML, EPUB, and DOCX. Invalid stored or override ISBN checksums return **400** before the job starts. Single target → that artifact (`{title}.docx` / `{title}.pdf`); mixed targets → wrapper zip |
| POST | `/api/projects/{slug}/compile/reset-front-matter` | Restore Default front-matter role scenes, recopy any HTML / EPUB / Print overrides from Default, and restore the EPUB cover template. `/compile/reset-epub-front-matter` remains an alias |
| POST | `/api/projects/{slug}/front-matter/formats/{html\|epub\|print}` | Create an optional format folder by copying current Default role scenes |
| DELETE | `/api/projects/{slug}/front-matter/formats/{html\|epub\|print}` | Remove an optional format folder so compile falls back to Default |
| GET | `/api/projects/{slug}/compile/{job_id}` | Job status (`queued` / `running` / `done` / `error`) |
| GET | `/api/projects/{slug}/compile/{job_id}/download` | Download HTML zip, `.docx`, `.epub`, `.pdf`, or multi-target wrapper zip when `done` |

### Restore Points

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/projects/{slug}/restore-points` | List RPs newest-first (`created_at` UTC `Z`) |
| POST | `/api/projects/{slug}/restore-points` | Create RP. Body: `{ "reason": "save\|close\|compare\|restore\|yield", "scene_id?", "body_html?", "title?", "label?" }`. Shared projects also publish `_meta/rq-git.bundle` |
| GET | `/api/projects/{slug}/restore-points/{rp_id}/scenes/{scene_id}` | Scene HTML + meta at that RP’s `git_sha` |
| POST | `/api/projects/{slug}/restore-points/{rp_id}/scenes/{scene_id}/restore` | Rewrite live scene from RP snapshot, checkpoint, create new RP (`reason=restore`) |

### Open & lock

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/projects/{slug}/open` | Acquire/resume `.rq.lock` by `tab_id`; returns mode + binder tree (+ `shared`, `git_conflict?`, `chapter_edit?`, `history_missing?`). Imports `_meta/rq-git.bundle` when present. A manuscript with no local git and no bundle opens read-only until history is confirmed. Read-write open migrates leftover scene-break pills when `scene_breaks_as_scenes` is unset. Body: `{ "session_id?", "tab_id?" }` |
| POST | `/api/projects/{slug}/history/confirm` | Start a new local history when the manuscript has no bundle (`{ "confirm": true }`) |
| POST | `/api/projects/{slug}/lock/heartbeat` | Keep lock alive (`session_id`, `tab_id?`, `active?`) |
| POST | `/api/projects/{slug}/lock/request` | Shared: create `.rq.lock.req` |
| GET | `/api/projects/{slug}/lock/request/{req_id}` | Shared: `pending` \| `yielded` \| `denied` \| `timed_out` |
| POST | `/api/projects/{slug}/lock/respond` | Shared: holder `{ req_id, action: yield\|deny, tab_id, scene? }` |
| POST | `/api/projects/{slug}/lock/complete` | Shared: requester finishes after yield (+ bundle fetch) |
| POST | `/api/projects/{slug}/lock/force` | Force-acquire (`confirmed` required when shared) |
| POST | `/api/projects/{slug}/lock/release` | Release when this tab holds the lock |

### Binder tree

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/projects/{slug}/tree` | Manuscript tree + `front_matter` / `back_matter` nodes |
| PUT | `/api/projects/{slug}/tree/reorder` | `{ "folder_relpath", "order": ["uuid", ...] }` |
| PATCH | `/api/projects/{slug}/tree/folder` | Folder meta: `{ "folder_relpath", "title?", "subtitle?", "clear_subtitle?", "epigraph_quote?", "clear_epigraph_quote?", "epigraph_attribution?", "clear_epigraph_attribution?", "header_image?", "clear_header_image?" }` (`header_image` chapter-only) |
| POST | `/api/projects/{slug}/tree/nodes` | Create section/chapter/scene/break: `{ "kind", "parent_relpath", "after_id?", "title?" }` → `{ "node", "parent_order" }` |
| PATCH | `/api/projects/{slug}/tree/breaks/{id}` | Rename binder major break: `{ "title" }` → `{ "meta" }` |
| POST | `/api/projects/{slug}/tree/move` | Move node: `{ "kind", "id", "from_parent_relpath", "to_parent_relpath", "after_id?" }` |
| POST | `/api/projects/{slug}/tree/delete` | Soft-delete to trash: `{ "kind": "section\|chapter\|scene\|break", "id", "section_id?" }` (folders cascade scenes/breaks) |
| GET | `/api/projects/{slug}/trash` | List flat trash items (`scene` / `break` / `lore_card` / `image`) |
| GET | `/api/projects/{slug}/trash/{id}` | Preview trashed scene (`body_html`) or break; lore/image → **404** |
| POST | `/api/projects/{slug}/trash/{id}/restore` | Restore item; recreates missing parents by title; images return to `assets/images/` |
| DELETE | `/api/projects/{slug}/trash?confirm=true` | Hard-empty trash (also removes `_trash/assets/`) |

---

## Scenes

Prefix: `/api/projects/{slug}/scenes`

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/projects/{slug}/scenes/{scene_id}` | Load HTML + meta + WAL recovery steps |
| GET | `/api/projects/{slug}/scenes/lineage/undo-state` | `{ can_undo, can_redo, records[] }` for combine/split lineage (no scene payloads) |
| POST | `/api/projects/{slug}/scenes/lineage/undo` | Undo the newest active lineage op. `409` when stale |
| POST | `/api/projects/{slug}/scenes/lineage/redo` | Redo the most recently undone op. `409` when inputs changed |
| GET | `/api/projects/{slug}/scenes/xrefs/anchors` | `{ anchors: [{ slug, scene_id, scene_title }] }` |
| POST | `/api/projects/{slug}/scenes/combine` | Combine adjacent scenes: `{ "scene_a_id", "scene_b_id" }` → new scene; park A+B in `_lineage/` |
| POST | `/api/projects/{slug}/scenes/split` | Split scene: `{ "scene_id", "before_html", "after_html", "cut_pos", "major_break?" }` → two scenes; optional binder major-break leaf between them; park the original in `_lineage/` |
| POST | `/api/projects/{slug}/scenes/{scene_id}/wal/steps` | Append ProseMirror steps to WAL |
| POST | `/api/projects/{slug}/scenes/{scene_id}/checkpoint` | Atomic HTML checkpoint |
| PATCH | `/api/projects/{slug}/scenes/{scene_id}/meta` | Update scene sidecar metadata |

## Chapter Edit

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/projects/{slug}/chapters/{chapter_id}/edit/enter` | Stitch the chapter into a WAL buffer; returns HTML, annotations, original order, recovery steps |
| POST | `/api/projects/{slug}/chapters/{chapter_id}/edit/checkpoint` | Persist chapter HTML `{ "body_html" }` |
| POST | `/api/projects/{slug}/chapters/{chapter_id}/edit/commit` | Write back slices `{ "body_html", "annotations" }`; returns updated binder `tree` |
| POST | `/api/projects/{slug}/chapters/{chapter_id}/edit/discard` | Drop the chapter buffer; scene files unchanged |

---

## Story Bible (lore)

Prefix: `/api/projects/{slug}/lore`

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/projects/{slug}/lore` | List cards; optional `category` query |
| POST | `/api/projects/{slug}/lore` | Create card |
| GET | `/api/projects/{slug}/lore/context?scene_id=` | BFS lore context for a scene |
| GET | `/api/projects/{slug}/lore/{id}` | Get card |
| PATCH | `/api/projects/{slug}/lore/{id}` | Update card |
| DELETE | `/api/projects/{slug}/lore/{id}` | Soft-delete to `_trash/` |
| POST | `/api/projects/{slug}/lore/{id}/restore` | Restore from trash |

---

## Assets & fonts

| Method | Path | Purpose |
|--------|------|---------|
| GET/POST | `/api/projects/{slug}/assets/images` | List / upload images (`optimize` form field; see below). List items include `mtime` (unix seconds) |
| GET | `/api/projects/{slug}/assets/images/jobs/{job_id}` | Image optimize job status (`queued` / `running` / `done` / `error`) |
| GET | `/api/projects/{slug}/assets/images/{name}` | Serve image |
| PUT | `/api/projects/{slug}/assets/images/{name}` | Replace image bytes in place; stored filename stays `{name}` (`optimize` form field; same 200/202 shape as upload) |
| DELETE | `/api/projects/{slug}/assets/images/{name}` | Soft-delete image into `_trash/` (binary under `_trash/assets/images/` + `{id}.image.json`) |
| GET | `/api/projects/{slug}/assets/fonts/{path}` | Serve project font file |
| GET | `/api/projects/{slug}/fonts` | Core + project font catalog |
| POST | `/api/projects/{slug}/fonts/google` | Download Google Font into `assets/fonts/` (records `license`) |
| POST | `/api/projects/{slug}/fonts/upload` | Multipart BYO font upload (`family`, `license_ack`, `files`, optional `license_file`) |
| DELETE | `/api/projects/{slug}/fonts/{font_id}` | Remove project font |
| GET | `/api/fonts/core` | Bundled manuscript core font list (no emoji) |
| GET | `/api/fonts/emoji` | Bundled emoji fallback fonts (mono + color) |
| GET | `/api/fonts/google/search?q=` | Search Google Fonts catalog (`limit` 1–100) |

### Image upload (`POST …/assets/images`)

Multipart form: `file` (required), `optimize` (optional; default **true** if omitted — UI always sends it).

| `optimize` | Response |
|------------|----------|
| `false` / `0` / `no` | **200** `{ "image": { name, path, size, mtime, url } }` — bytes stored as uploaded |
| `true` (default) | **202** `{ "job_id", "job" }` — async optimize; progress via WS + job GET |

POST never overwrites: a colliding filename becomes `{stem}_1{suffix}`. **PUT** `…/assets/images/{name}` replaces that file in place (incoming type must match; `.jpg` and `.jpeg` are equivalent). Missing target → **404**. Type mismatch or empty body → **400**. Optimize on replace keeps the stored name even if a candidate would change extension.

Job fields include `status`, `percent`, `message`, `name`, `bytes_in`, `bytes_out`, `strategy` (`raw_skip` \| `lossless_png` \| `palette_png` \| `unchanged`), `image` (on `done`), `error`.

---

## Spellcheck

Prefix: `/api/projects/{slug}/spellcheck`

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/projects/{slug}/spellcheck` | Check words against Hunspell + project/lore dictionary |
| POST | `/api/projects/{slug}/spellcheck/dictionary` | Add word to `_spell/project.dic` |

---

## Annotations

Comments live under `<scene_id>.annotations/<uuid7>.json` beside the scene
(not in scene HTML).

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/projects/{slug}/scenes/{scene_id}/annotations` | List annotations for a scene |
| POST | `/api/projects/{slug}/scenes/{scene_id}/annotations` | Create (`body`, `from`, `to`, optional `quote`/`prefix`/`suffix`) |
| PATCH | `/api/projects/{slug}/annotations/{id}` | Update body, resolved, and/or anchor |
| DELETE | `/api/projects/{slug}/annotations/{id}` | Delete annotation file |

Scene `GET` migrates any legacy `data-rq-comment` marks into this store and
rewrites cleaned HTML.

---

## WebSocket

`WS /ws/projects/{slug}`

A browser `Origin` must match `Host`, `X-Forwarded-Host`, or `cors_origins`; otherwise the connection is refused (**403**). Clients that send no `Origin` are accepted. A reverse proxy must pass one of those two host headers.

JSON messages:

**Client → server**

```json
{"type": "hello", "session_id": "...", "tab_id": "..."}
{"type": "heartbeat", "session_id": "...", "tab_id": "..."}
{"type": "wal_steps", "scene_id": "...", "steps": [...], "parent_checkpoint": "..."}
{"type": "checkpoint", "scene_id": "...", "body_html": "...", "title": "..."}
{"type": "chapter_wal_steps", "chapter_id": "...", "steps": [...]}
{"type": "chapter_checkpoint", "chapter_id": "...", "body_html": "..."}
```

**Server → client**

```json
{"type": "hello_ack", "mode": "read_write|read_only", "owned_by_caller": true, "lock": {...}, ...}
{"type": "heartbeat_ack", ...}
{"type": "wal_ack", ...}
{"type": "checkpoint_ack", ...}
{"type": "compile_progress", "job_id": "...", "status": "running|done|error", "percent": 0, "message": "..."}
{"type": "asset_optimize_progress", "job_id": "...", "status": "running|done|error", "percent": 0, "message": "...", "name": "cover.jpg", "bytes_in": 0, "bytes_out": null, "strategy": null, "image": null}
{"type": "error", "message": "..."}
```

Prefer WS for live editing; REST scene WAL/checkpoint endpoints remain available for non-streaming clients and recovery paths. Compile UI may poll `GET …/compile/{job_id}` as a fallback. Image optimize UI may poll `GET …/assets/images/jobs/{job_id}` the same way.
