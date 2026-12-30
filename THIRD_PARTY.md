# Third-party licenses (MPL-2.0 compatibility)

**Audit date:** 2026-12-26 (desktop packages added 2026-12-30)  
**Project license:** [Mozilla Public License 2.0](./LICENSE)  
**Verdict:** All reviewed runtime and build dependencies, plus bundled fonts,
the CRPC1 print ICC profile, and the spellcheck dictionary shipped via Spylls,
use licenses that are compatible with distributing RubyQuill under MPL-2.0. No
GPL-only, AGPL, SSPL, BUSL, or proprietary dependencies were found.

This is a compatibility / attribution record for a public release, not legal
advice. Re-run the inventory below when adding dependencies.

## How MPL-2.0 interacts with dependencies

MPL-2.0 is weak file-level copyleft. Using libraries under permissive licenses
(MIT, BSD, Apache-2.0, ISC, 0BSD, PSF-2.0) or under MPL-2.0 itself does not
force RubyQuill’s own files out of MPL-2.0.

Dual-licensed packages are used under the permissive option named below.

## Backend (Python) — direct dependencies

From `backend/requirements.txt` (licenses from installed package metadata /
LICENSE files in the local venv used for this audit):

| Package | License | Notes |
|---------|---------|--------|
| fastapi | MIT | |
| uvicorn | BSD-3-Clause | |
| pydantic | MIT | |
| websockets | BSD-3-Clause | |
| httpx2 | BSD-3-Clause | Font download client; Starlette `TestClient` |
| tomli-w | MIT | |
| platformdirs | MIT | User documents, config, data, cache, and log directories |
| python-multipart | Apache-2.0 | |
| pytest | MIT | dev |
| pytest-asyncio | Apache-2.0 | dev |
| spylls | MPL-2.0 | metadata says UNKNOWN; LICENSE file is MPL-2.0 |
| dulwich | Apache-2.0 **OR** GPL-2.0-or-later | **We use Apache-2.0** |
| fonttools | MIT | Print TTF instancing from WOFF2 masters; emoji subsetting (`fontTools`) |
| minio | Apache-2.0 | S3-compatible cloud backup client |
| Pillow | MIT-CMU (PIL License) | Image decode / PNG optimize / palette / print CMYK via LittleCMS |
| blackrenderer | Apache-2.0 | EPUB emoji → SVG. Transitive `uharfbuzz` is Apache-2.0 |
| resvg_py | MIT | Print-path SVG → PNG rasterizer (`resvg_py`) |
| typst | Apache-2.0 | typst-py bindings; print PDF 1.4 compile (`import typst`) |
| python-docx-ng | MIT | DOCX writer (`import docx`). Do not install stock `python-docx` beside it; both provide the `docx` package. |
| lxml | BSD-3-Clause | Required by python-docx-ng. Bundled libxml2 / libxslt notices ship with the wheel. |
| segno | BSD-3-Clause | Print back-matter Links QR codes (`import segno`) |

Notable transitive licenses (also compatible): Starlette (BSD-3-Clause),
httpcore2 (BSD-3-Clause), truststore (MIT), certifi (MPL-2.0),
`typing_extensions` (PSF-2.0), packaging (Apache-2.0 OR BSD-2-Clause).

### Desktop window (optional)

From `backend/requirements-desktop.txt`. The container does not install these.

| Package | License | Notes |
|---------|---------|--------|
| pywebview | BSD-3-Clause | Native window |
| pythonnet | MIT | Windows only; used by pywebview |

Transitive: `clr_loader` (MIT), `proxy_tools` (MIT), `bottle` (MIT), `cffi`
(MIT-0), `pycparser` (BSD-3-Clause).

The pywebview wheel also contains Microsoft's WebView2 SDK libraries
(`Microsoft.Web.WebView2.*.dll`, `WebView2Loader.dll`) without their license
text. Add that notice before shipping a packaged app. The WebView2 Runtime is a
separate Microsoft component that RubyQuill does not include.

### Spellcheck dictionary (via Spylls)

RubyQuill loads Spylls’ bundled Hunspell `en_US` dictionary. That word list is
derived from [SCOWL](https://wordlist.aspell.net/) (Kevin Atkinson; permissive
“as-is” notice requiring copyright + permission notice in supporting
documentation). The affix file lineage includes Geoff Kuenning’s Ispell
BSD-style license. Include this file when redistributing the app or containers
that embed Spylls’ data.

## Frontend (npm) — direct dependencies

All direct `dependencies` / `devDependencies` in `frontend/package.json` are
**MIT** or **Apache-2.0** (`class-variance-authority`, `typescript`).

Transitive license mix in `frontend/package-lock.json` at audit time (approx.):

| License | Role |
|---------|------|
| MIT, ISC, Apache-2.0, BSD-3-Clause, 0BSD | Permissive; compatible |
| MPL-2.0 | `lightningcss` (Vite CSS toolchain); compatible |
| CC-BY-4.0 | `caniuse-lite` (browserslist data); attribution via this notice |

No copyleft-strong npm packages were present in the lockfile.

## Bundled fonts

Core manuscript/UI fonts and emoji fallbacks under `frontend/public/fonts/core/`
are **SIL Open Font License 1.1**. See that directory’s `NOTICE` and
`OFL-1.1.txt`. Manuscript families are full roman/italic masters from
google/fonts, including **Literata**, **Courier Prime**, **Atkinson
Hyperlegible Next**, and **Atkinson Hyperlegible Mono** (named in
`NOTICE`). Includes monochrome **Noto Emoji** and COLRv1 **Noto Color
Emoji** (from googlefonts/noto-emoji). Project fonts from Google Fonts or
bring-your-own upload may be **OFL-1.1**, **Apache-2.0**, or **UFL-1.0**
(recorded on each `project_fonts` entry). Canonical texts for those three
licenses live once under `fonts/core/` (`OFL-1.1.txt`, `Apache-2.0.txt`,
`UFL-1.0.txt`). HTML and EPUB exports include each needed license file once
with the font package.

EPUB emoji SVGs are rendered with **blackrenderer** (Apache-2.0), which is
compatible with MPL-2.0.

EPUB packages are hand-rolled (stdlib `zipfile`). Do **not** add **EbookLib**
(AGPL-3.0+). CI downloads **EPUBCheck** (BSD-3-Clause, w3c/epubcheck) as a
validation JAR only — not shipped in the app runtime image.

## Bundled print ICC profile

`backend/app/compile/icc/CGATS21_CRPC1.icc` is the Idealliance / X-Rite
CGATS.21-2 CRPC1 separator (240% TAC). It is shipped **unaltered**. The license
lives in the profile’s ICC `cprt` tag; see `backend/app/compile/icc/NOTICE`.

> Copyright X-Rite, Inc. This profile is made available by IDEAlliance, with
> permission of X-Rite, Inc., and may be used, embedded, exchanged, included in
> commercial software and shared without restriction. It may not be altered
> without written permission of IDEAlliance except for single site use.

Registry: https://registry.color.org/profile-registry/CGATS21_CRPC1

## Bundled UI icons

Most toolbar, binder, and chrome icons under `frontend/src/icons/` are SVG
derivatives of **Material Symbols Outlined** (Google), licensed under
**Apache-2.0**. See `frontend/src/icons/NOTICE`. The source variable font is
not shipped with the app. `light_page.svg` and `dark_page.svg` are
first-party RubyQuill icons and follow the project’s MPL-2.0 terms.

## First-party assets

App logos under `logo/` and `frontend/public/logo/` are Gemstone Software /
RubyQuill assets and follow the project’s MPL-2.0 terms unless a separate notice
is added.

## Hygiene done during this audit

- Removed stale `@fontsource/*` entries from `frontend/package-lock.json` that
  were no longer listed in `package.json` (fonts are vendored as WOFF2 under
  `frontend/public/fonts/core/` instead).
- Expanded the core-fonts `NOTICE` and added `OFL-1.1.txt` for OFL bundling
  requirements.

## Re-audit checklist

```bash
# Frontend license tally from the lockfile
python3 -c "import json,collections; d=json.load(open('frontend/package-lock.json')); c=collections.Counter((v.get('license') if not isinstance(v.get('license'), list) else ' OR '.join(v.get('license'))) or '(missing)' for k,v in d.get('packages',{}).items() if k); print('\n'.join(f'{n:4d}  {l}' for l,n in c.most_common()))"

# Backend (active venv)
cd backend && source .venv/bin/activate && python -c "import importlib.metadata as m
for d in sorted(m.distributions(), key=lambda x: x.metadata['Name'].lower()):
    print(d.metadata['Name'], d.version, d.metadata.get('License-Expression') or d.metadata.get('License') or '?')"
```

Flag anything AGPL, GPL-only (no permissive dual option), SSPL, BUSL, Commons
Clause, or “UNLICENSED” / missing before merging.
