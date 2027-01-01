# <img src="logo/RubyQuill_logo.svg" alt="RubyQuill" width="40" height="40" /> RubyQuill

Local filesystem-first story IDE for drafting, worldbuilding, and manuscript
export (HTML site zip, EPUB 3, DOCX, and print PDF).

## Language support

RubyQuill’s interface and manuscript tools are English-only. A manuscript can
be written in another language and saved as Unicode text, but many features
will not work properly — including spellcheck, word counts, lore matching,
revision compare, chapter labels, EPUB language metadata, and CJK font
embedding. Non-English manuscripts are not recommended at this time.

## Stack

- **Backend:** Python **3.12+** / FastAPI / WebSockets  
  (stdlib `uuid.uuid7()` arrives in 3.14 — a thin `app.uuid7` helper is used until then)
- **Frontend:** React 18 + TypeScript + Vite 8 + TipTap 3 + Tailwind
- **Checkpoints:** [Dulwich](https://www.dulwich.io/) (embedded Git; no system `git` required to run)
- **Storage:** Manuscripts default to `Documents/RubyQuill`. Local pointers, WAL, and git live under the platform data directory (`projects_dir`).
- **App config:** `$XDG_CONFIG_HOME/RubyQuill/config.toml`
- **Spellcheck:** [`spylls`](https://github.com/zverok/spylls) (bundled `en_US` Hunspell dictionary) + per-project `_spell/project.dic`
- **Container:** multi-stage [`Containerfile`](./Containerfile) (`node:26-slim` build → `python:3.15-slim` runtime)

## Quick start

**Writers (recommended):** download the Windows installer from the
**0.9.0a1** GitHub pre-release. Details, checksums, and the container
alternative are at
**[docs.rubyquill.org/install.html](https://docs.rubyquill.org/install.html)**
(sources: [`docs/install.rst`](./docs/install.rst)).

- Installer: [RubyQuill-0.9.0a1-Setup.exe](https://github.com/gemstone-software-dev/RubyQuill/releases/download/v0.9.0a1/RubyQuill-0.9.0a1-Setup.exe)
- One-folder zip: [RubyQuill-0.9.0a1-windows.zip](https://github.com/gemstone-software-dev/RubyQuill/releases/download/v0.9.0a1/RubyQuill-0.9.0a1-windows.zip)
- Manual: [RubyQuill-0.9.0a1-docs.zip](https://github.com/gemstone-software-dev/RubyQuill/releases/download/v0.9.0a1/RubyQuill-0.9.0a1-docs.zip)
- Checksums: [SHA256SUM.txt](https://github.com/gemstone-software-dev/RubyQuill/releases/download/v0.9.0a1/SHA256SUM.txt)
- Release page: [v0.9.0a1](https://github.com/gemstone-software-dev/RubyQuill/releases/tag/v0.9.0a1)

Those files appear after the GitHub Release is published. The installer is
unsigned; Windows SmartScreen may warn on first run.

Container image for this pre-release: `ghcr.io/gemstone-software-dev/rubyquill:0.9.0a1`
or `:devel`. Prefer `-p 127.0.0.1:8000:8000` (localhost only); see
[docs.rubyquill.org/install.html](https://docs.rubyquill.org/install.html)
before binding `-p 8000:8000` to the LAN.

```bash
docker pull ghcr.io/gemstone-software-dev/rubyquill:0.9.0a1
docker run --rm -p 127.0.0.1:8000:8000 \
  -v rubyquill-data:/data:Z \
  -v "$HOME/DropBox/RubyQuill:/shared:Z" \
  ghcr.io/gemstone-software-dev/rubyquill:0.9.0a1
```

(Podman works the same — use `podman` instead of `docker`.) Omit the
`/shared` mount if you are not using a host cloud folder. App:
http://127.0.0.1:8000 — once running, the same manual is also at
http://127.0.0.1:8000/help/

**From source / developers:** full prerequisites, Vite/uvicorn, tests, and
troubleshooting in **[`INSTALL.md`](./INSTALL.md)**.

```bash
# Backend (terminal 1)
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --app-dir .

# Frontend (terminal 2) — Node 20.19+ or 22.12+
cd frontend
npm install && npm run dev
```

- App: http://127.0.0.1:5173 (proxies `/api` and `/ws` to the backend)
- API docs: http://127.0.0.1:8000/docs
- IDE layout: Binder (~22%) | Editor (~50%) | Story Bible Inspector (~28%, collapsible via toolbar or `Ctrl+\`)

```bash
cd backend && source .venv/bin/activate && pytest -q
```

## Docs

- **User manual** — public: [docs.rubyquill.org](https://docs.rubyquill.org); sources in [`docs/`](./docs/) (see [`docs/README.md`](./docs/README.md)). Running instances also serve it at **`/help/`**.
- [`RELEASE_NOTES.md`](./RELEASE_NOTES.md) — public release notes (latest tag: **0.8.0a1**; `main`: **0.9.0a1**)
- [`INSTALL.md`](./INSTALL.md) — from-source / contributor install and troubleshooting
- [`doc/devs/ARCHITECTURE.md`](./doc/devs/ARCHITECTURE.md) — design, pipelines, milestones
- [`doc/devs/SPEC.md`](./doc/devs/SPEC.md) — on-disk layout and file formats
- [`doc/devs/API.md`](./doc/devs/API.md) — HTTP & WebSocket routes

## License

RubyQuill is [MPL-2.0](./LICENSE). Third-party dependency compatibility and
attribution: [`THIRD_PARTY.md`](./THIRD_PARTY.md). Core fonts: OFL-1.1 under
[`frontend/public/fonts/core/`](./frontend/public/fonts/core/).

Publisher: [Gemstone Software](https://gemstone.software) · Site: [rubyquill.org](https://rubyquill.org)
