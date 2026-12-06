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

- DOCX export is not shipped
- No native desktop / Windows installer yet (browser or container only)
- Table cell merge/split, clipboard image paste, and image greyscale/B&W
  compile variants are deferred
- EPUB color emoji as embedded images is deferred (mono emoji in EPUB today)
- Project-wide multi-scene restore/compare and Scrivenings (multi-scene
  continuous view) are deferred
- Auth / multi-user identity beyond local lock + ownership is future work

---

## Toward 1.0

**1.0** is reserved for DOCX export plus a local Windows installer (desktop
wrapper). Until then, treat 0.x releases as usable public betas with a stable
on-disk project format and HTML/EPUB compile.

---

## Upgrade notes

This is the first public tag. There is no prior stable upgrade path.

If you used development builds, keep a backup before switching images or
tags. Prefer **Close** (or Save) before upgrading so Restore Points and
locks are clean.
