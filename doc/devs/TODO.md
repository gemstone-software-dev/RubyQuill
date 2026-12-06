# RubyQuill — Future Features (Parked During Active Writing)

## High Value / Next Sprint
- [ ] **Scrivenings Mode (Multi-Scene Continuous View):** View/edit a full Chapter or Section as a continuous scrollable stream with visual dividers between scenes.
- [ ] **Milestone 4 Compiler & Export:** HTML book zip + EPUB (done in slice) → `.docx` later; blog HTML profile; image greyscale/bw variants; polished backup/restore UX.
- [ ] **EPUB color emoji (blackrenderer):** When `.epub` ships, render used emoji clusters from the COLRv1 Noto Color master to SVG/PNG via **blackrenderer** (Apache-2.0) and embed as images — e-readers cannot be trusted with COLRv1 fonts. Add `blackrenderer` to `backend/requirements.txt` then.
- [x] **Restore Points + Revision Compare (scene):** RP index on Save/Close/Compare; document-level del/ins decorations with linked one-click revert.
- [ ] **Project-wide / multi-scene restore & compare:** Roll back binder structure or compare across many scenes from one RP.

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
