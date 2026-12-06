"""Story Bible lore card CRUD, matching helpers, and BFS context."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Optional

from app.config import Settings, get_settings
from app.fs.atomic import atomic_write_text
from app.fs.ops_wal import run_ops_tx
from app.fs.paths import PROJECT_CONFIG_NAME, resolve_project
from app.fs.tree import find_scene_paths
from app.uuid7 import uuid7_str

LoreCategory = Literal["character", "location", "lore"]

CATEGORY_DIRS: dict[LoreCategory, str] = {
    "character": "characters",
    "location": "locations",
    "lore": "lore",
}

_TAG_RE = re.compile(r"<[^>]+>")
_ENTITY_RE = re.compile(r"&(#x?[0-9a-f]+|[a-z]+);", re.I)
_WORD_BOUNDARY = r"(?<![A-Za-z0-9_])"
_WORD_END = r"(?:['’]s)?(?![A-Za-z0-9_])"


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _slugify(name: str) -> str:
    cleaned = re.sub(r"[^\w\s-]", "", name.strip().lower())
    cleaned = re.sub(r"[\s_-]+", "-", cleaned).strip("-")
    return cleaned or "card"


def strip_html_to_text(html: str) -> str:
    text = _TAG_RE.sub(" ", html or "")
    text = _ENTITY_RE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def estimate_token_count(*parts: str) -> int:
    text = strip_html_to_text(" ".join(p for p in parts if p))
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def card_match_terms(card: dict[str, Any]) -> list[str]:
    terms: list[str] = []
    name = str(card.get("name") or "").strip()
    if name:
        terms.append(name)
    for alias in card.get("aliases") or []:
        a = str(alias).strip()
        if a:
            terms.append(a)
    # Longest first so "Kaelen Vance" wins over "Kaelen"
    return sorted(set(terms), key=len, reverse=True)


def build_term_pattern(terms: list[str]) -> Optional[re.Pattern[str]]:
    if not terms:
        return None
    alts = "|".join(re.escape(t) for t in terms)
    return re.compile(rf"{_WORD_BOUNDARY}(?:{alts}){_WORD_END}", re.IGNORECASE)


def text_mentions_card(text: str, card: dict[str, Any]) -> bool:
    pattern = build_term_pattern(card_match_terms(card))
    if not pattern:
        return False
    return pattern.search(text) is not None


def _category_dir(root: Path, category: LoreCategory) -> Path:
    return root / "story_bible" / CATEGORY_DIRS[category]


def _card_path(root: Path, category: LoreCategory, card_id: str) -> Path:
    return _category_dir(root, category) / f"{card_id}.json"


def _trash_path(root: Path, card_id: str) -> Path:
    return root / "_trash" / f"{card_id}.lore.json"


def _write_card(path: Path, card: dict[str, Any]) -> None:
    atomic_write_text(path, json.dumps(card, indent=2, ensure_ascii=False) + "\n")


def _read_json(path: Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid JSON object: {path}")
    return data


def _load_project_config(root: Path) -> dict[str, Any]:
    return _read_json(root / PROJECT_CONFIG_NAME)


def _normalize_card(card: dict[str, Any]) -> dict[str, Any]:
    category = card.get("category", "lore")
    if category not in CATEGORY_DIRS:
        raise ValueError(f"Invalid category: {category}")
    name = str(card.get("name") or "").strip()
    if not name:
        raise ValueError("name is required")
    aliases = [str(a).strip() for a in (card.get("aliases") or []) if str(a).strip()]
    relationships = []
    for rel in card.get("relationships") or []:
        if not isinstance(rel, dict):
            continue
        target_id = str(rel.get("target_id") or "").strip()
        relation = str(rel.get("relation") or "").strip()
        if target_id:
            relationships.append({"target_id": target_id, "relation": relation or "related to"})
    attributes = card.get("attributes") or {}
    if not isinstance(attributes, dict):
        attributes = {}
    description = str(card.get("description") or "")
    backstory = str(card.get("backstory") or "")
    blurb = str(card.get("glossary_blurb") or "")
    out = {
        "id": str(card["id"]),
        "category": category,
        "slug": str(card.get("slug") or _slugify(name)),
        "name": name,
        "aliases": aliases,
        "role": str(card.get("role") or ""),
        "include_in_glossary": bool(card.get("include_in_glossary", True)),
        "glossary_blurb": blurb,
        "attributes": {str(k): str(v) for k, v in attributes.items()},
        "relationships": relationships,
        "description": description,
        "backstory": backstory,
        "timeline_overrides": list(card.get("timeline_overrides") or []),
        "token_count": estimate_token_count(name, blurb, description, backstory, " ".join(aliases)),
    }
    return out


def _index_all_cards(root: Path) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for category in CATEGORY_DIRS:
        folder = _category_dir(root, category)
        if not folder.is_dir():
            continue
        for path in folder.glob("*.json"):
            try:
                card = _normalize_card(_read_json(path))
            except (OSError, ValueError, json.JSONDecodeError, KeyError):
                continue
            index[card["id"]] = card
    return index


def list_cards(
    project_slug: str,
    category: Optional[LoreCategory] = None,
    *,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    root = resolve_project(project_slug, settings)
    cards = list(_index_all_cards(root).values())
    if category:
        cards = [c for c in cards if c["category"] == category]
    cards.sort(key=lambda c: (c["category"], c["name"].lower()))
    return cards


def list_trashed_cards(
    project_slug: str,
    *,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    root = resolve_project(project_slug, settings)
    trash = root / "_trash"
    out: list[dict[str, Any]] = []
    if not trash.is_dir():
        return out
    for path in trash.glob("*.lore.json"):
        try:
            payload = _read_json(path)
            card = _normalize_card(payload["card"])
            out.append(
                {
                    **card,
                    "trashed": True,
                    "deleted_at": payload.get("deleted_at"),
                    "original_relpath": payload.get("original_relpath"),
                }
            )
        except (OSError, ValueError, json.JSONDecodeError, KeyError):
            continue
    out.sort(key=lambda c: str(c.get("deleted_at") or ""), reverse=True)
    return out


def get_card(
    project_slug: str,
    card_id: str,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    root = resolve_project(project_slug, settings)
    for category in CATEGORY_DIRS:
        path = _card_path(root, category, card_id)
        if path.is_file():
            return _normalize_card(_read_json(path))
    raise FileNotFoundError(f"Lore card not found: {card_id}")


def create_card(
    project_slug: str,
    data: dict[str, Any],
    *,
    settings: Settings | None = None,
    _ops: bool = True,
) -> dict[str, Any]:
    settings = settings or get_settings()
    category: LoreCategory = data.get("category") or "character"
    if category not in CATEGORY_DIRS:
        raise ValueError(f"Invalid category: {category}")
    card_id = str(data.get("id") or uuid7_str())
    name = str(data.get("name") or "").strip()
    if not name:
        raise ValueError("name is required")
    payload = {**data, "id": card_id, "category": category, "name": name}

    def _work() -> dict[str, Any]:
        root = resolve_project(project_slug, settings)
        card = _normalize_card(
            {
                **payload,
                "slug": payload.get("slug") or _slugify(name),
            }
        )
        _validate_relationships(root, card["relationships"], exclude_id=None)
        path = _card_path(root, category, card_id)
        if path.exists():
            return card  # idempotent resume
        _write_card(path, card)
        return card

    if not _ops:
        return _work()
    return run_ops_tx(
        project_slug,
        "lore_create",
        {"card_id": card_id, "category": category, "name": name},
        _work,
        settings=settings,
    )


def update_card(
    project_slug: str,
    card_id: str,
    patch: dict[str, Any],
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    root = resolve_project(project_slug, settings)
    existing = get_card(project_slug, card_id, settings=settings)
    old_category: LoreCategory = existing["category"]
    merged = {**existing, **{k: v for k, v in patch.items() if v is not None}}
    if "name" in patch and patch["name"] is not None and "slug" not in patch:
        merged["slug"] = _slugify(str(patch["name"]))
    merged["id"] = card_id
    card = _normalize_card(merged)
    new_category: LoreCategory = card["category"]
    _validate_relationships(root, card["relationships"], exclude_id=card_id)
    new_path = _card_path(root, new_category, card_id)
    old_path = _card_path(root, old_category, card_id)
    _write_card(new_path, card)
    if old_path != new_path and old_path.is_file():
        old_path.unlink()
    return card


def soft_delete_card(
    project_slug: str,
    card_id: str,
    *,
    settings: Settings | None = None,
    _ops: bool = True,
) -> dict[str, Any]:
    settings = settings or get_settings()

    def _work() -> dict[str, Any]:
        return _soft_delete_card_body(project_slug, card_id, settings=settings)

    if not _ops:
        return _work()
    return run_ops_tx(
        project_slug,
        "lore_soft_delete",
        {"card_id": card_id},
        _work,
        settings=settings,
    )


def _soft_delete_card_body(
    project_slug: str,
    card_id: str,
    *,
    settings: Settings,
) -> dict[str, Any]:
    root = resolve_project(project_slug, settings)
    trash = _trash_path(root, card_id)
    if trash.is_file():
        payload = _read_json(trash)
        card = payload.get("card") or {}
        return {**card, "trashed": True, "deleted_at": payload.get("deleted_at")}
    card = get_card(project_slug, card_id, settings=settings)
    category: LoreCategory = card["category"]
    src = _card_path(root, category, card_id)
    original_relpath = f"story_bible/{CATEGORY_DIRS[category]}/{card_id}.json"
    trash_payload = {
        "trash_type": "lore_card",
        "original_relpath": original_relpath,
        "original_parent_title": {
            "character": "Characters",
            "location": "Locations",
            "lore": "Lore",
        }.get(category, "Lore"),
        "deleted_at": _now_iso(),
        "card": card,
    }
    trash = _trash_path(root, card_id)
    atomic_write_text(
        trash, json.dumps(trash_payload, indent=2, ensure_ascii=False) + "\n"
    )
    src.unlink(missing_ok=True)
    # Keep trash order list loosely updated
    trash_meta_path = root / "_trash" / "_folder.json"
    if trash_meta_path.is_file():
        try:
            meta = _read_json(trash_meta_path)
            order = list(meta.get("order") or [])
            if card_id not in order:
                order.append(card_id)
                meta["order"] = order
                atomic_write_text(
                    trash_meta_path,
                    json.dumps(meta, indent=2, ensure_ascii=False) + "\n",
                )
        except (OSError, ValueError, json.JSONDecodeError):
            pass
    return {**card, "trashed": True, "deleted_at": trash_payload["deleted_at"]}


def restore_card(
    project_slug: str,
    card_id: str,
    *,
    settings: Settings | None = None,
    _ops: bool = True,
) -> dict[str, Any]:
    settings = settings or get_settings()

    def _work() -> dict[str, Any]:
        return _restore_card_body(project_slug, card_id, settings=settings)

    if not _ops:
        return _work()
    return run_ops_tx(
        project_slug,
        "lore_restore",
        {"card_id": card_id},
        _work,
        settings=settings,
    )


def _restore_card_body(
    project_slug: str,
    card_id: str,
    *,
    settings: Settings,
) -> dict[str, Any]:
    root = resolve_project(project_slug, settings)
    trash = _trash_path(root, card_id)
    if not trash.is_file():
        # Already restored?
        return get_card(project_slug, card_id, settings=settings)
    payload = _read_json(trash)
    card = _normalize_card(payload["card"])
    category: LoreCategory = card["category"]
    dest = _card_path(root, category, card_id)
    if not dest.exists():
        _write_card(dest, card)
    trash.unlink(missing_ok=True)
    trash_meta_path = root / "_trash" / "_folder.json"
    if trash_meta_path.is_file():
        try:
            meta = _read_json(trash_meta_path)
            order = [x for x in (meta.get("order") or []) if x != card_id]
            meta["order"] = order
            atomic_write_text(
                trash_meta_path,
                json.dumps(meta, indent=2, ensure_ascii=False) + "\n",
            )
        except (OSError, ValueError, json.JSONDecodeError):
            pass
    return card


def _validate_relationships(
    root: Path,
    relationships: list[dict[str, str]],
    *,
    exclude_id: Optional[str],
) -> None:
    if not relationships:
        return
    index = _index_all_cards(root)
    bad: list[str] = []
    for rel in relationships:
        tid = rel["target_id"]
        if tid == exclude_id:
            continue
        if tid not in index:
            bad.append(tid)
    if bad:
        raise ValueError(f"Unknown relationship target_id(s): {', '.join(bad)}")


def lore_bfs_context(
    project_slug: str,
    scene_id: str,
    *,
    scene_html: Optional[str] = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Return depth-ordered lore cards mentioned by a scene, then via relationships."""
    settings = settings or get_settings()
    root = resolve_project(project_slug, settings)
    cfg = _load_project_config(root)
    bfs_cfg = cfg.get("lore_bfs") or {}
    max_depth = int(bfs_cfg.get("max_depth", 2))
    max_token_budget = int(bfs_cfg.get("max_token_budget", 4000))

    if scene_html is None:
        paths = find_scene_paths(project_slug, scene_id)
        if not paths:
            raise FileNotFoundError(f"Scene not found: {scene_id}")
        html_path, _meta_path = paths
        scene_html = html_path.read_text(encoding="utf-8")

    plain = strip_html_to_text(scene_html)
    cards = _index_all_cards(root)
    by_id = cards

    # Depth 0: mentioned in scene text
    depth0: list[str] = []
    for card_id, card in by_id.items():
        if text_mentions_card(plain, card):
            depth0.append(card_id)

    visited: dict[str, int] = {}
    queue: list[tuple[str, int]] = []
    for cid in depth0:
        visited[cid] = 0
        queue.append((cid, 0))

    hits: list[dict[str, Any]] = []
    tokens_used = 0

    i = 0
    while i < len(queue):
        card_id, depth = queue[i]
        i += 1
        card = by_id.get(card_id)
        if not card:
            continue
        tokens = int(card.get("token_count") or 0)
        if tokens_used + tokens > max_token_budget and hits:
            break
        hits.append({"card": card, "depth": depth, "tokens": tokens})
        tokens_used += tokens
        if depth >= max_depth:
            continue
        for rel in card.get("relationships") or []:
            tid = rel.get("target_id")
            if not tid or tid in visited:
                continue
            if tid not in by_id:
                continue
            visited[tid] = depth + 1
            queue.append((tid, depth + 1))

    return {
        "scene_id": scene_id,
        "max_depth": max_depth,
        "max_token_budget": max_token_budget,
        "tokens_used": tokens_used,
        "hits": hits,
    }
