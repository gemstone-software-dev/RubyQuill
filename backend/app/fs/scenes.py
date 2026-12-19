"""Scene HTML + sidecar metadata load / checkpoint save."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app.config import Settings, get_settings
from app.fs import annotations as ann_fs
from app.fs.atomic import atomic_write_text, pretty_print_scene_html
from app.fs.gitops import auto_commit
from app.fs.metrics import compute_metrics
from app.fs.tree import find_scene_paths
from app.fs.wal import WalService
from app.uuid7 import uuid7_str


_HEADER_RE = re.compile(
    r'<!--\s*rq:scene\s+id="([^"]+)"\s+title="([^"]*)"\s+meta="([^"]+)"\s*-->',
    re.I,
)


@dataclass
class SceneDocument:
    id: str
    title: str
    html: str
    body_html: str
    meta: dict[str, Any]
    html_path: str
    meta_path: str
    recovery_steps: list[dict[str, Any]]
    last_checkpoint_id: Optional[str]


class SceneService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.wal = WalService(self.settings)

    def load(self, user_id: str, project_slug: str, scene_id: str) -> SceneDocument:
        del user_id  # reserved for auth-scoped reads in v0.5
        paths = find_scene_paths(project_slug, scene_id)
        if paths is None:
            raise FileNotFoundError(f"Scene not found: {scene_id}")
        html_path, meta_path = paths

        raw = html_path.read_text(encoding="utf-8")
        title, body = _split_scene(raw, scene_id)
        meta = _read_json(meta_path)
        title = meta.get("title", title)

        # Migrate legacy <mark data-rq-comment> into <scene_id>.annotations/ once.
        if "data-rq-comment" in body:
            cleaned_body, _created = ann_fs.migrate_marks_from_html(
                project_slug,
                scene_id,
                body,
                settings=self.settings,
            )
            if cleaned_body != body:
                body = cleaned_body
                meta_name = meta_path.name
                formatted = pretty_print_scene_html(
                    scene_id=scene_id,
                    title=title,
                    meta_filename=meta_name,
                    body_html=body,
                )
                atomic_write_text(html_path, formatted)
                raw = formatted
                meta["updated_at"] = _now_iso()
                atomic_write_text(
                    meta_path,
                    json.dumps(meta, indent=2, ensure_ascii=False) + "\n",
                )

        recovery = self.wal.recovery_payload(
            project_slug,
            scene_id,
            scene_checkpoint_id=meta.get("checkpoint_id"),
        )
        pending_steps = recovery.pending_steps
        try:
            from app.fs.paths import wal_dir

            session_path = wal_dir(project_slug, self.settings) / "active_chapter_edit.json"
            if session_path.is_file():
                session = json.loads(session_path.read_text(encoding="utf-8"))
                chapter_ids = {
                    str(scene.get("id"))
                    for scene in (session.get("scenes") or [])
                    if isinstance(scene, dict) and scene.get("id")
                }
                if scene_id in chapter_ids:
                    pending_steps = []
        except (OSError, ValueError, json.JSONDecodeError, TypeError):
            pending_steps = recovery.pending_steps

        return SceneDocument(
            id=scene_id,
            title=title,
            html=raw,
            body_html=body,
            meta=meta,
            html_path=str(html_path),
            meta_path=str(meta_path),
            recovery_steps=pending_steps,
            last_checkpoint_id=recovery.last_checkpoint_id or meta.get("checkpoint_id"),
        )

    def checkpoint(
        self,
        user_id: str,
        project_slug: str,
        scene_id: str,
        body_html: str,
        title: Optional[str] = None,
        *,
        git_commit: bool = False,
        summary: str = "manual checkpoint",
    ) -> dict[str, Any]:
        """Atomically persist scene HTML, update sidecar, append WAL checkpoint."""
        paths = find_scene_paths(project_slug, scene_id)
        if paths is None:
            raise FileNotFoundError(f"Scene not found: {scene_id}")
        html_path, meta_path = paths

        meta = _read_json(meta_path)
        scene_title = title if title is not None else meta.get("title", scene_id)
        checkpoint_id = uuid7_str()
        meta_name = meta_path.name

        formatted = pretty_print_scene_html(
            scene_id=scene_id,
            title=scene_title,
            meta_filename=meta_name,
            body_html=body_html,
        )
        atomic_write_text(html_path, formatted)

        metrics = compute_metrics(body_html)
        meta["title"] = scene_title
        meta["checkpoint_id"] = checkpoint_id
        meta["updated_at"] = _now_iso()
        meta["word_count"] = metrics["words"]
        meta["character_count"] = metrics["characters"]
        meta["token_count"] = metrics["tokens"]
        atomic_write_text(
            meta_path,
            json.dumps(meta, indent=2, ensure_ascii=False) + "\n",
        )

        wal_entry = self.wal.append_checkpoint(
            user_id, project_slug, scene_id, checkpoint_id=checkpoint_id
        )

        commit_info = None
        if git_commit:
            result = auto_commit(
                user_id,
                project_slug,
                summary=summary,
                settings=self.settings,
            )
            commit_info = {
                "committed": result.committed,
                "message": result.message,
                "sha": result.sha,
            }

        return {
            "scene_id": scene_id,
            "checkpoint_id": checkpoint_id,
            "title": scene_title,
            "html_path": str(html_path),
            "word_count": metrics["words"],
            "character_count": metrics["characters"],
            "token_count": metrics["tokens"],
            "wal": wal_entry,
            "git": commit_info,
        }

    def append_steps(
        self,
        user_id: str,
        project_slug: str,
        scene_id: str,
        steps: list[dict[str, Any]],
        parent_checkpoint: Optional[str] = None,
    ) -> dict[str, Any]:
        return self.wal.append_steps(
            user_id,
            project_slug,
            scene_id,
            steps=steps,
            parent_checkpoint=parent_checkpoint,
        )

    def update_meta(
        self,
        project_slug: str,
        scene_id: str,
        patch: dict[str, Any],
    ) -> dict[str, Any]:
        """Atomically update scene sidecar JSON fields (not HTML body)."""
        paths = find_scene_paths(project_slug, scene_id)
        if paths is None:
            raise FileNotFoundError(f"Scene not found: {scene_id}")
        _html_path, meta_path = paths
        meta = _read_json(meta_path)
        allowed = {"title", "status", "pov", "setting", "notes", "summary"}
        for key, value in patch.items():
            if key in allowed:
                meta[key] = value
        meta["updated_at"] = _now_iso()
        atomic_write_text(
            meta_path,
            json.dumps(meta, indent=2, ensure_ascii=False) + "\n",
        )

        # Keep HTML comment header title in sync when title changes.
        if "title" in patch and _html_path.is_file():
            raw = _html_path.read_text(encoding="utf-8")
            _old_title, body = _split_scene(raw, scene_id)
            formatted = pretty_print_scene_html(
                scene_id=scene_id,
                title=str(meta.get("title", scene_id)),
                meta_filename=meta_path.name,
                body_html=body,
            )
            atomic_write_text(_html_path, formatted)

        return meta



def _split_scene(raw: str, scene_id: str) -> tuple[str, str]:
    match = _HEADER_RE.search(raw)
    if match:
        title = match.group(2)
        body = raw[match.end() :].lstrip("\n")
        return title, body
    return scene_id, raw


def _read_json(path: Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
