"""Restore Points index — intentional revision timeline over Git snapshots."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Optional

from app.config import Settings, get_settings
from app.fs.atomic import atomic_write_text, pretty_print_scene_html
from app.fs.gitops import (
    auto_commit,
    find_named_blob_at_commit,
    head_sha,
    publish_git_bundle,
)
from app.fs.metrics import compute_metrics
from app.fs.paths import is_project_shared, resolve_project
from app.fs.scenes import SceneService
from app.fs.tree import find_scene_paths
from app.uuid7 import uuid7_str

RestoreReason = Literal["save", "close", "compare", "restore", "yield"]
VALID_REASONS = frozenset({"save", "close", "compare", "restore", "yield"})

_INDEX_NAME = "restore_points.json"
_HEADER_RE = re.compile(
    r'<!--\s*rq:scene\s+id="([^"]+)"\s+title="([^"]*)"\s+meta="([^"]+)"\s*-->',
    re.I,
)


def _utc_now_z() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


def _meta_dir(root: Path) -> Path:
    return root / "_meta"


def _index_path(root: Path) -> Path:
    return _meta_dir(root) / _INDEX_NAME


def empty_index() -> dict[str, Any]:
    return {"version": 1, "points": []}


def ensure_restore_points_file(root: Path) -> Path:
    """Create `_meta/restore_points.json` if missing. Returns the path."""
    path = _index_path(root)
    if not path.is_file():
        _meta_dir(root).mkdir(parents=True, exist_ok=True)
        atomic_write_text(
            path, json.dumps(empty_index(), indent=2, ensure_ascii=False) + "\n"
        )
    return path


def _read_index(root: Path) -> dict[str, Any]:
    path = ensure_restore_points_file(root)
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        return empty_index()
    points = data.get("points")
    if not isinstance(points, list):
        points = []
    return {"version": int(data.get("version") or 1), "points": points}


def _write_index(root: Path, data: dict[str, Any]) -> None:
    ensure_restore_points_file(root)
    atomic_write_text(
        _index_path(root),
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
    )


def _split_scene(raw: str, scene_id: str) -> tuple[str, str]:
    match = _HEADER_RE.search(raw)
    if match:
        title = match.group(2)
        body = raw[match.end() :].lstrip("\n")
        return title, body
    return scene_id, raw


class RestorePointService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.scenes = SceneService(self.settings)

    def list_points(self, project_slug: str) -> list[dict[str, Any]]:
        root = resolve_project(project_slug, self.settings)
        points = list(_read_index(root)["points"])
        points.reverse()  # newest-first
        return points

    def get_point(self, project_slug: str, rp_id: str) -> dict[str, Any]:
        root = resolve_project(project_slug, self.settings)
        for point in _read_index(root)["points"]:
            if point.get("id") == rp_id:
                return point
        raise FileNotFoundError(f"Restore point not found: {rp_id}")

    def create(
        self,
        user_id: str,
        project_slug: str,
        reason: RestoreReason,
        *,
        scene_id: Optional[str] = None,
        body_html: Optional[str] = None,
        title: Optional[str] = None,
        label: Optional[str] = None,
    ) -> dict[str, Any]:
        if reason not in VALID_REASONS:
            raise ValueError(f"Invalid restore point reason: {reason}")

        root = resolve_project(project_slug, self.settings)
        ensure_restore_points_file(root)

        summary = f"restore point: {reason}"
        checkpoint_id: Optional[str] = None
        word_count: Optional[int] = None
        character_count: Optional[int] = None
        token_count: Optional[int] = None
        if scene_id is not None and body_html is not None:
            ck = self.scenes.checkpoint(
                user_id,
                project_slug,
                scene_id,
                body_html=body_html,
                title=title,
                git_commit=True,
                summary=summary,
            )
            checkpoint_id = ck.get("checkpoint_id")
            word_count = ck.get("word_count")
            character_count = ck.get("character_count")
            token_count = ck.get("token_count")
        else:
            auto_commit(
                user_id,
                project_slug,
                summary=summary,
                settings=self.settings,
            )

        sha = head_sha(project_slug, self.settings)
        if not sha:
            raise RuntimeError("Project has no Git HEAD for restore point")

        # git_sha is the manuscript snapshot. The index append is committed
        # afterward for durability; listing always reads the live index file.
        point = {
            "id": uuid7_str(),
            "created_at": _utc_now_z(),
            "created_by": user_id,
            "reason": reason,
            "git_sha": sha,
            "label": label,
        }
        index = _read_index(root)
        index["points"].append(point)
        _write_index(root, index)
        auto_commit(
            user_id,
            project_slug,
            summary=f"restore point index: {reason}",
            settings=self.settings,
        )
        if is_project_shared(project_slug, self.settings):
            settings = self.settings
            publish_git_bundle(
                project_slug,
                user_name=user_id,
                machine_name=settings.machine_name,
                reason=reason,
                settings=settings,
            )
        return {
            **point,
            "checkpoint_id": checkpoint_id,
            "word_count": word_count,
            "character_count": character_count,
            "token_count": token_count,
        }

    def scene_at_point(
        self,
        project_slug: str,
        rp_id: str,
        scene_id: str,
    ) -> dict[str, Any]:
        point = self.get_point(project_slug, rp_id)
        sha = point["git_sha"]

        html_bytes = find_named_blob_at_commit(
            project_slug, sha, f"{scene_id}.html", self.settings
        )
        if html_bytes is None:
            raise FileNotFoundError(
                f"Scene {scene_id} not found at restore point {rp_id}"
            )
        raw = html_bytes.decode("utf-8")
        title, body = _split_scene(raw, scene_id)

        meta: dict[str, Any] = {"id": scene_id, "title": title}
        meta_bytes = find_named_blob_at_commit(
            project_slug, sha, f"{scene_id}.json", self.settings
        )
        if meta_bytes is not None:
            try:
                loaded = json.loads(meta_bytes.decode("utf-8"))
                if isinstance(loaded, dict):
                    meta = loaded
                    title = str(meta.get("title", title))
            except json.JSONDecodeError:
                pass

        return {
            "restore_point": point,
            "id": scene_id,
            "title": title,
            "html": raw,
            "body_html": body,
            "meta": meta,
        }

    def restore_scene(
        self,
        user_id: str,
        project_slug: str,
        rp_id: str,
        scene_id: str,
    ) -> dict[str, Any]:
        snapshot = self.scene_at_point(project_slug, rp_id, scene_id)
        body_html = snapshot["body_html"]
        title = snapshot["title"]

        paths = find_scene_paths(project_slug, scene_id)
        if paths is None:
            raise FileNotFoundError(f"Scene not found in live project: {scene_id}")
        html_path, meta_path = paths

        # Write historical body into live location, then create restore RP.
        result = self.scenes.checkpoint(
            user_id,
            project_slug,
            scene_id,
            body_html=body_html,
            title=title,
            git_commit=False,
            summary="scene restore preparatory",
        )
        # Prefer historical meta fields where present (status/notes etc.) without
        # clobbering the new checkpoint_id / metrics from checkpoint().
        hist_meta = snapshot.get("meta") or {}
        with open(meta_path, encoding="utf-8") as fh:
            live_meta = json.load(fh)
        for key in ("status", "pov", "setting", "notes", "summary"):
            if key in hist_meta:
                live_meta[key] = hist_meta[key]
        live_meta["title"] = title
        atomic_write_text(
            meta_path,
            json.dumps(live_meta, indent=2, ensure_ascii=False) + "\n",
        )
        # Keep header title in sync
        formatted = pretty_print_scene_html(
            scene_id=scene_id,
            title=title,
            meta_filename=meta_path.name,
            body_html=body_html,
        )
        atomic_write_text(html_path, formatted)
        metrics = compute_metrics(body_html)
        live_meta["word_count"] = metrics["words"]
        live_meta["character_count"] = metrics["characters"]
        live_meta["token_count"] = metrics["tokens"]
        atomic_write_text(
            meta_path,
            json.dumps(live_meta, indent=2, ensure_ascii=False) + "\n",
        )

        point = self.create(
            user_id,
            project_slug,
            "restore",
            scene_id=scene_id,
            body_html=body_html,
            title=title,
        )
        return {
            "restore_point": point,
            "scene_id": scene_id,
            "title": title,
            "body_html": body_html,
            "checkpoint_id": result["checkpoint_id"],
            "word_count": metrics["words"],
            "character_count": metrics["characters"],
            "token_count": metrics["tokens"],
            "source_restore_point_id": rp_id,
        }
