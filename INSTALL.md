# Install & Quick Start (developers)

**End users:** prefer the Windows installer — see **[docs.rubyquill.org/install.html](https://docs.rubyquill.org/install.html)** (Sphinx sources: [`docs/install.rst`](./docs/install.rst)). This **0.9.0a1** pre-release publishes [RubyQuill-0.9.0a1-Setup.exe](https://github.com/gemstone-software-dev/RubyQuill/releases/download/v0.9.0a1/RubyQuill-0.9.0a1-Setup.exe), [RubyQuill-0.9.0a1-windows.zip](https://github.com/gemstone-software-dev/RubyQuill/releases/download/v0.9.0a1/RubyQuill-0.9.0a1-windows.zip), [RubyQuill-0.9.0a1-docs.zip](https://github.com/gemstone-software-dev/RubyQuill/releases/download/v0.9.0a1/RubyQuill-0.9.0a1-docs.zip), and [SHA256SUM.txt](https://github.com/gemstone-software-dev/RubyQuill/releases/download/v0.9.0a1/SHA256SUM.txt) on the [v0.9.0a1 release](https://github.com/gemstone-software-dev/RubyQuill/releases/tag/v0.9.0a1). The container remains available, including the Dropbox/cloud volume example (`-v "$HOME/Dropbox/RubyQuill:/shared:Z"`). App-wide settings: [docs.rubyquill.org/app_settings.html](https://docs.rubyquill.org/app_settings.html). Once the app is running, the same manual is also at `/help/`.

This file is the **from-source / contributor** guide: local venv, Vite, tests, and building the image yourself.

RubyQuill is a local story IDE: a Python FastAPI backend owns the filesystem, and a Vite/React frontend talks to it over HTTP and WebSockets.

## Prerequisites

| Tool | Version | Notes |
|------|---------|--------|
| **Python** | 3.12+ | CI tests 3.12 and 3.15; the container runs 3.15 |
| **Node.js** | 20.19+ or 22.12+ (26 OK) | Required by Vite 8 for local frontend (`frontend/package.json` `engines`) |
| **npm** | (comes with Node) | Used for the frontend |

Optional:

- **Git** (CLI) — not required to run RubyQuill; checkpoints use embedded [Dulwich](https://www.dulwich.io/). Install only if you want to inspect project repos from a shell.
- **Cloud / shared folders** — manuscripts default to `Documents/RubyQuill`. Shared turns on when that folder is inside a detected sync root, and stays available in Project Settings → General for other synced folders. Handoff is still one writer at a time; history syncs via `_meta/rq-git.bundle`. Each machine still needs local space under `projects_dir` for `_wal/` and git. User manual: [Cloud drives and shared projects](https://docs.rubyquill.org/cloud_shared.html).
- **Docker** (or Podman) — single-container deploy via [`Containerfile`](./Containerfile)

HTML manuscript export, EPUB 3 compile, print PDF compile, and DOCX compile are built into the backend (no Pandoc, no EbookLib). DOCX uses python-docx-ng (`import docx`); do not install stock `python-docx` beside it. CI validates fixture EPUBs with EPUBCheck (BSD-3-Clause; not a runtime dependency).

**Spellcheck (Milestone 3):** the backend uses [`spylls`](https://github.com/zverok/spylls) with its bundled `en_US` Hunspell dictionary (no system Hunspell install required). Project-specific words live in `_spell/project.dic`; character/location/lore names and aliases are accepted automatically.

Clone the repo first:

```bash
git clone <repo-url> RubyQuill
cd RubyQuill
```

---

## 1. Backend

```bash
cd backend
python3.12 -m venv .venv   # or: python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Start the API (from `backend/`, with the venv active):

```bash
uvicorn app.main:app --reload --app-dir .
```

- API base: http://127.0.0.1:8000  
- OpenAPI docs: http://127.0.0.1:8000/docs  
- Health check: http://127.0.0.1:8000/api/health  

On first launch the backend writes default config if missing (see [Configuration](#3-configuration)).

### Tests

```bash
cd backend
source .venv/bin/activate
pytest -q
```

### Regenerating Noto Color Emoji (optional)

Color emoji for the editor / HTML subset master is vendored as
`frontend/public/fonts/core/NotoColorEmoji/NotoColorEmoji.woff2` (OFL COLRv1).
To refresh from upstream:

```bash
cd backend && source .venv/bin/activate
pip install -r requirements.txt   # includes fonttools[woff]
python ../scripts/vendor_noto_color_emoji.py
```

The raw `Noto-COLRv1.ttf` download is gitignored; only the WOFF2 is committed.

### Regenerating core manuscript fonts (optional)

Core families are vendored as full WOFF2 masters under
`frontend/public/fonts/core/`. To refresh from google/fonts:

```bash
cd backend && source .venv/bin/activate
pip install -r requirements.txt   # includes fonttools[woff]
python ../scripts/vendor_core_fonts.py
```

Raw TTF downloads are cached under `frontend/.cache/core-fonts/` and gitignored.

---

## 2. Frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

- App: http://127.0.0.1:5173  
- Vite proxies `/api` and `/ws` to `http://127.0.0.1:8000`

Keep the backend running while you use the UI. The committed [`frontend/vite.config.ts`](./frontend/vite.config.ts) binds to **localhost only**.

### LAN / remote browser access (optional)

To open the UI from another machine on your internal network, leave the backend on loopback and expose only the Vite dev server.

**One-shot (no config change):**

```bash
cd frontend
npm run dev -- --host
```

Vite listens on `0.0.0.0:5173`. On the server, note the printed **Network** URL (or use `http://<server-hostname-or-ip>:5173` from another host). `/api` and `/ws` still proxy to `http://127.0.0.1:8000` on the server, so same-origin works without widening backend CORS.

**Local config override** (if you prefer not to pass flags). In `frontend/vite.config.ts`, under `server`, add `host: true` — do **not** commit that change unless your team wants LAN as the default:

```ts
server: {
  host: true, // listen on LAN (0.0.0.0)
  port: 5173,
  proxy: {
    "/api": "http://127.0.0.1:8000",
    "/ws": {
      target: "ws://127.0.0.1:8000",
      ws: true,
    },
  },
},
```

If hot-reload / module loads fail from a remote browser, pin HMR to the address clients use:

```ts
server: {
  host: true,
  port: 5173,
  hmr: {
    host: "<server-hostname-or-ip>",
    clientPort: 5173,
  },
  // …proxy unchanged…
},
```

Notes:

- Keep uvicorn on `127.0.0.1:8000` (default). Do not bind the API to the LAN unless you intend to expose it.
- Allow inbound **TCP 5173** on the host firewall if needed.
- Prefer the LAN hostname/IP in the browser; SSH port-forwarding is unnecessary when the network can reach the host directly.

### Production-style build (optional)

```bash
cd frontend
npm run build
```

Serve the SPA from FastAPI (same origin as `/api` and `/ws`):

```bash
# from repo root, with backend venv active
cp -a frontend/dist backend/app/static
cd backend && uvicorn app.main:app --host 127.0.0.1 --port 8000 --app-dir .
```

Or set `RUBYQUILL_STATIC_DIR` to any directory that contains `index.html` (Vite `dist/`). Without a static tree, the API runs alone and you use Vite as below.

```bash
npm run preview   # serves dist on :4173; still needs the backend on :8000
```

CORS already allows `localhost` / `127.0.0.1` on ports **5173** and **4173**. LAN use through the Vite proxy does not need extra CORS origins. Same-origin static serving needs no CORS.

---

## 2a. Desktop window (optional)

`backend/desktop.py` runs the server and shows the built UI in its own window. Windows is the tested platform so far, and it needs the [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/), which Windows 11 includes.

```bash
cd frontend && npm ci && npm run build
cd ../backend                                # with the backend venv active
pip install -r requirements-desktop.txt
python desktop.py
```

- Closing the window saves and closes the open project first. If the save fails, RubyQuill asks before closing.
- Starting it again brings the running window to the front.
- It uses the same config and projects as the server. To try it on separate data, set `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `XDG_CACHE_HOME`, and `XDG_STATE_HOME` to a test folder.
- The log is `rubyquill.log` in the platform log folder (Windows: `%LOCALAPPDATA%\RubyQuill\Logs`), or `$XDG_STATE_HOME/RubyQuill/log`.
- The local port, saved in `desktop.json`, stays the same between launches because theme and layout are stored per address.
- Backup, compile **Save**, and Rights **Save** open a Save dialog. **Browse** chooses a folder for a new project, for linking a project, and for the manuscript and local-data folders in App Config. A browser still types those paths.

### Windows one-folder build

Python 3.15 is required for the packaged Windows app. From the repo root, with a 3.15 environment that has Node available:

```bash
pip install -r backend/requirements-packaging.txt
python scripts/build_windows.py
python scripts/smoke_packaged.py
```

The build writes `dist/RubyQuill/RubyQuill.exe` and `dist/RubyQuill-windows.zip`. It is a one-folder PyInstaller tree: keep the whole `dist/RubyQuill` folder together. The UI, user manual, and license texts are inside that folder (`static/`, `static/help/`, `static/licenses/`). Spylls' unused Russian and Swedish dictionaries are left out. `lxml`'s modules stay separate files so the LGPL libiconv inside those wheels can be replaced; see `THIRD_PARTY.md`.

### Windows installer

Inno Setup 6 is required to compile the installer. From the repo root, after the one-folder build:

```bash
python scripts/build_windows_installer.py
python scripts/write_sha256sums.py
python scripts/smoke_installer.py
```

The installer build writes `dist/RubyQuill-Setup.exe`. Local `SHA256SUM.txt` lists the SHA-256 of that file and of `RubyQuill-windows.zip`. On Windows, compare a download with `CertUtil -hashfile` and the installer filename.

The installer is per-user and does not need administrator rights. It installs under `%LOCALAPPDATA%\Programs\RubyQuill`. If the Microsoft Edge WebView2 Runtime is missing, setup runs Microsoft's Evergreen Bootstrapper, which needs an internet connection. Uninstall removes the program folder and shortcuts, and leaves manuscripts and other user data.

This installer is unsigned. Windows SmartScreen may warn on first download until signing is added later.

---

## 2b. Docker / container (optional)

Multi-stage build: `node:26-slim` compiles the frontend; a Sphinx stage builds the user manual; final `python:3.15-slim` installs backend deps and runs uvicorn + Dulwich, serving the SPA (and manual) on port **8000**. Running from source still supports 3.12+. Examples use **Docker**; **Podman** is fine — substitute `podman` for `docker`. Prefer `-p 127.0.0.1:8000:8000` (localhost only). Volume `:Z` is for SELinux hosts.

```bash
docker build -t rubyquill -f Containerfile .
docker run --rm -p 127.0.0.1:8000:8000 \
  -v rubyquill-data:/data:Z \
  rubyquill
```

- App: http://127.0.0.1:8000  
- User manual: http://127.0.0.1:8000/help/  
- API docs (OpenAPI): http://127.0.0.1:8000/docs  
- Persist `/data` for projects (`$XDG_DATA_HOME`), config (`$XDG_CONFIG_HOME`), and the derived-font cache (`$XDG_CACHE_HOME=/data/cache`)

Mount a host cloud folder when testing Shared / custom paths (example Dropbox):

```bash
docker run --rm -p 127.0.0.1:8000:8000 \
  -v rubyquill-data:/data:Z \
  -v "$HOME/Dropbox/RubyQuill:/shared:Z" \
  rubyquill
```

Local manual builds (separate docs venv, not the backend): see [`docs/README.md`](./docs/README.md).

### Prebuilt images (GHCR)

**Writers:** start with the Windows installer on [docs.rubyquill.org/install.html](https://docs.rubyquill.org/install.html). Container images are published to `ghcr.io/gemstone-software-dev/rubyquill`:

| Tag | When |
|-----|------|
| `edge` | **CI** Run workflow with *build edge* (default on), after checks pass; or standalone **Container edge** |
| `devel` + `VERSION` | GitHub **prerelease** (tag `v0.9.0a1` → image `0.9.0a1`) |
| `latest` + `VERSION` | GitHub **release** (same version tagging) |

```bash
docker pull ghcr.io/gemstone-software-dev/rubyquill:latest
docker run --rm -p 127.0.0.1:8000:8000 \
  -v rubyquill-data:/data:Z \
  -v "$HOME/Dropbox/RubyQuill:/shared:Z" \
  ghcr.io/gemstone-software-dev/rubyquill:latest
```

Omit the `/shared` mount if you are not using a host cloud folder. Custom project paths inside the container should then use `/shared/…`.

**Here Be Dragons — LAN bind:** `-p 8000:8000` (no `127.0.0.1`) exposes the app on the local network with no auth in front of your manuscripts. **If you don't know why this is dangerous to your manuscript, just don't.** See [docs.rubyquill.org/install.html](https://docs.rubyquill.org/install.html).

- **Pre-release check / edge:** Actions → **CI** → Run workflow (*build edge* defaults on). Runs backend pytest (incl. EPUBCheck), frontend build, then pushes `:edge` if those jobs succeed. Use **Container edge** alone only when you want a rebuild without re-running checks.
- **Release:** create a GitHub Release (check *Set as a pre-release* for `devel`). **Container release** publishes the image. **Release artifacts** rebuilds and smoke-tests the Windows zip and installer, zips the Sphinx manual as `RubyQuill-<version>-docs.zip`, writes `SHA256SUM.txt` for those three files, and attaches them to the release. Pre-release installer and zip names include the version (`RubyQuill-<version>-Setup.exe`, `RubyQuill-<version>-windows.zip`); a stable release keeps `RubyQuill-Setup.exe` and `RubyQuill-windows.zip`.  


After the first push, set the GHCR package visibility to public (or grant pull access) under the repo’s **Packages** settings if anonymous pulls fail.

---

## 3. Configuration

App-wide settings live in TOML (created automatically on first backend start):

| Path | Purpose |
|------|---------|
| `$XDG_CONFIG_HOME/RubyQuill/config.toml` | App config (fallback `~/.config/RubyQuill/config.toml`) |
| Platform data directory, or `$XDG_DATA_HOME/RubyQuill/` | Default `projects_dir` for local pointers, WAL, and git |
| Documents/`RubyQuill` | Default manuscript folder. With `XDG_DATA_HOME` set, `$XDG_DATA_HOME/RubyQuill/manuscripts` |
| `$XDG_CACHE_HOME/RubyQuill/fonts/` | Derived embed-font cache (fallback `~/.cache/RubyQuill/fonts/`) |

Example first-run `config.toml` (duration defaults are commented out — uncomment to override):

```toml
projects_dir = "/home/you/.local/share/RubyQuill"
manuscripts_dir = "/home/you/Documents/RubyQuill"
layout_version = 2
# user_name = "you"
# machine_name = "workstation"

# Durations: seconds, or 30m / 12h / 7d / 2w / 1y (max 1y = 365d)
# lock_stale = "30m"
# session_cookie_max_age = "30d"
# session_store_ttl = "5w"
# git_auto_commit = "10m"

# wal_checkpoint_interval = "30s"
# wal_idle_flush = "45s"
# wal_max_flush = "3m"
# lock_request_timeout = "45s"
# lock_sync_wait = "90s"
# lock_heartbeat_disk = "2m"

# Offsite S3-compatible backups (prefer App Config UI for credentials)
# [cloud_backup]
# enabled = false
# endpoint = ""
# region = "us-east-1"
# bucket = ""
# prefix = "rubyquill/"
# frequency = "6h"   # or "0s" for on-demand only
# keep = 14
# path_style = true
# credentials_file = "…"  # advanced override; UI uses the default managed path

# Keep Typst print workdirs after PDF compile (debugging)
# keep_print_workdir = false

# Server log detail: debug (adds HTTP requests), info, warning, error
# log_level = "info"

# App-wide derived-font cache (0 disables). Suffixes: 128m / 1g
# font_cache_max = "128m"
```

Credentials are set in **App Config → Cloud backup settings… → Set credentials…**. The app writes `$XDG_CONFIG_HOME/RubyQuill/cloud_backup.credentials.toml` (`chmod 600`):

```toml
access_key_id = "YOUR_KEY"
secret_access_key = "YOUR_SECRET"
```

| Key | Default | Meaning |
|-----|---------|---------|
| `projects_dir` | Platform data directory for RubyQuill | Machine-local root: pointers, `_wal/`, and git |
| `manuscripts_dir` | Documents/`RubyQuill` | Default manuscript folder. A custom path on create still overrides this |
| `user_name` | OS username or `local_admin` | Local actor id (locks, Restore Points, git) |
| `machine_name` | hostname | Shown in lock negotiation dialogs |
| `lock_stale` | `30m` | When a project edit lock is considered abandoned |
| `session_cookie_max_age` | `30d` | Browser `rq_<instance_id>_session` cookie lifetime (independent of lock) |
| `session_store_ttl` | `5w` | Delete idle XDG session store files |
| `git_auto_commit` | `10m` | Periodic git auto-checkpoint interval |
| `wal_checkpoint_interval` | `30s` | Non-shared dirty-scene HTML flush interval |
| `wal_idle_flush` | `45s` | Shared: flush after typing stops |
| `wal_max_flush` | `3m` | Shared: max flush while continuously dirty |
| `lock_request_timeout` | `45s` | Shared: idle auto-yield countdown |
| `lock_sync_wait` | `90s` | Shared: wait before sync-warning force |
| `lock_heartbeat_disk` | `2m` | Shared: min interval to rewrite `.rq.lock` on disk |
| `cloud_backup.enabled` | `false` | Allow offsite uploads (scheduled and/or on-demand) while the lock holder has the project open |
| `cloud_backup.endpoint` | empty | Custom endpoint (MinIO / B2 / etc.); empty uses AWS |
| `cloud_backup.region` | `us-east-1` | Signing region |
| `cloud_backup.bucket` | empty | Target bucket (required when enabled) |
| `cloud_backup.prefix` | `rubyquill/` | Object key prefix |
| `cloud_backup.frequency` | `6h` | Upload interval while open as lock holder; `0` / `0s` = on-demand only |
| `cloud_backup.keep` | `14` | Retain newest N objects per project under the prefix |
| `cloud_backup.credentials_file` | managed default | Advanced path override; UI does not expose this — use Set credentials |
| `cloud_backup.path_style` | `true` | Retained for compatibility; MinIO SDK uses virtual-hosted for AWS and path-style for custom endpoints |
| `keep_print_workdir` | `false` | Keep the Typst print workdir under `_exports/{job_id}/print/` after PDF compile (debugging) |
| `log_level` | `info` | Server log detail on stderr, and in the desktop app's log file: `debug`, `info`, `warning`, or `error`. `info` prints one startup line plus warnings and errors; `debug` adds HTTP requests and uvicorn lifecycle messages. Overrides uvicorn's `--log-level`. Restart to apply |
| `font_cache_max` | `128m` | App-wide LRU cap for derived embed fonts. Integer bytes or `128m` / `1g`. `0` disables |

Durations accept bare seconds or `s` / `m` / `h` / `d` / `w` / `1y` (365d max) and are **round-tripped** to TOML in that suffixed form. Legacy `*_seconds` integer keys are still read, then rewritten as human keys on save. Change via **App Config** in the UI or `GET` / `PUT` `/api/config`. End-user prose: [docs.rubyquill.org/app_settings.html](https://docs.rubyquill.org/app_settings.html).

Projects are addressed by a **URL-encoded slug** of the title (e.g. `My Novel` → `My%20Novel`). The manuscript lives in `manuscripts_dir/<title>` by default, or at a custom path. `projects_dir/<slug>/` holds `_wal/`, the path pointer, and local git — **local `projects_dir` disk space is always required** on each machine that opens the project.

**Shared** projects (`shared: true`) use lock request/yield for handoff between computers or collaborators. Still **one writer at a time**. Shared turns on automatically when the manuscript folder is inside a detected sync root. See the user manual *Cloud drives and shared projects*.

---

## 4. First session

1. Start **backend**, then **frontend** (sections above).
2. Open http://127.0.0.1:5173.
3. Optionally open **App Config** and set `user_name` / `machine_name`. Enter a title and create a project (optional custom/cloud path), **Link existing folder**, or open one from the list.
4. Use the IDE: **Binder** (~22%) | **Editor** (~50%) | **Story Bible Inspector** (~28%).  
   Toggle the inspector with the toolbar or `Ctrl+\`.
5. Edit in the TipTap canvas — steps stream to the local WAL; checkpoints write HTML on an interval (or on save / scene switch). Shared projects use a slower idle/max flush so cloud sync is not flooded.
6. Open the **Story Bible** inspector tab to add Characters / Locations / Lore. Names and aliases highlight in the editor (hover for a summary). Right-click the editor for spellcheck suggestions, **Add to Dictionary**, or **Create Lore Card from Selection**.
7. Closing cleanly (or waiting for the git interval) creates auto-checkpoint commits in that project’s git store.
8. **Compile** (Project ribbon) builds an HTML site zip, EPUB 3 ebook, and/or print interior PDF. Export metadata and cover live under Project Settings → Export; print trim and layout live under Project Settings → Print. Details: [Compile and export](https://docs.rubyquill.org/compile_export.html).

Session locking: the first tab that opens a project holds `.rq.lock`. A second tab opens **read-only** until you force-acquire (non-shared) or **Request Edit Lock** (Shared), or the lock goes stale. Session cookie names are namespaced per app data dir (`rq_<instance_id>_session`) so multiple localhost instances can run without cookie collisions. Shared handoff is still one writer at a time — see [Cloud drives and shared projects](https://docs.rubyquill.org/cloud_shared.html).

---

## 5. Backup & restore

- **Backup:** `GET /api/projects/{slug}/backup` → download `{title}-YYYY-MM-DD.zip` (content dir without locks/WAL/pointer, zip comment `RubyQuill-backup;v1`, plus recovery scripts at the archive root).
- **Restore:** `POST /api/projects/restore` with the archive (`.zip` or legacy `.rquill`). If the slug already exists you get **409** unless `confirm_overwrite=true`.

Archives must contain `rq.project_config.json`. New backups carry a `RubyQuill-backup;` zip comment; empty-comment legacy archives still restore. Offline rescue without the app: unzip and run `recover_manuscript.py` / `recover_manuscript.ps1` (see `Recover_my_manuscript.txt` inside the zip).

---

## 6. Troubleshooting

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| Frontend shows API / network errors | Backend not running or wrong port | Start uvicorn on `:8000`; confirm http://127.0.0.1:8000/api/health |
| Blank page / failed dynamic import from another machine | Vite still localhost-only, or HMR host mismatch | Use `npm run dev -- --host`; open `http://<server-ip>:5173`; set `server.hmr.host` if needed (see [LAN access](#lan--remote-browser-access-optional)) |
| Cannot reach :5173 from LAN | Firewall or wrong interface | Allow TCP 5173; confirm Vite printed a Network URL |
| Project create / checkpoint fails with Dulwich error | Corrupt or non-git project dir | Delete the bad project folder under `projects_dir`, or inspect `.git` with a system Git install |
| Port 5173 or 8000 in use | Another process bound | Stop the other process, or change Vite/uvicorn ports (update CORS if you change frontend origin) |
| Container UI blank / only API works | Static assets missing from image | Rebuild with `Containerfile`; confirm `/app/static/index.html` exists in the image |
| `/help/` missing in container | Docs stage failed or image outdated | Rebuild with `Containerfile`; confirm `/app/static/help/index.html` exists in the image |
| Stuck read-only | Another session holds the lock | Non-shared: **Force Acquire Lock** or wait for stale. Shared: **Request Edit Lock**; verify cloud sync before force. Do not delete `.rq.lock` unless you know no other writer is active |
| Shared stayed off | Sync folder was not detected | Enable Shared in Project Settings → General |
| Lock request never answers | Remote asleep or cloud paused | Resume sync; use sync-warning takeover only after verifying |
| Config / projects in unexpected places | `XDG_*` env vars | Check `XDG_CONFIG_HOME` and `XDG_DATA_HOME`, or set `projects_dir` and `manuscripts_dir` in `config.toml`. Every project uses local `projects_dir/<slug>/` for WAL and git |
| Live updates fail behind a reverse proxy; log says `Rejected WebSocket from origin` | The proxy replaces the `Host` header | Pass the original `Host`, or set `X-Forwarded-Host` |
| Desktop app does not start | See the error window | Details are in `rubyquill.log` (see [Desktop window](#2a-desktop-window-optional)) |
| Desktop theme and layout reset | Another program was using the saved port | None needed; RubyQuill saved a new port. Set them again |
| Spellcheck always empty / errors | `spylls` not installed | Re-run `pip install -r requirements.txt` in the backend venv |
| Proper names flagged as misspelled | Not in lore cards or project dict | Add a Story Bible card (name/aliases) or right-click **Add to Dictionary** |

---

## Related docs

- [`README.md`](./README.md) — overview and quick start  
- [`docs/`](./docs/) — user manual (Sphinx); public at [docs.rubyquill.org](https://docs.rubyquill.org); also served at `/help/` in the container
- [`doc/devs/ARCHITECTURE.md`](./doc/devs/ARCHITECTURE.md) — design, pipelines, milestones  
- [`doc/devs/SPEC.md`](./doc/devs/SPEC.md) — on-disk layout and file formats  
- [`doc/devs/API.md`](./doc/devs/API.md) — HTTP & WebSocket routes  

Publisher: [Gemstone Software](https://gemstone.software) · Site: [rubyquill.org](https://rubyquill.org)
