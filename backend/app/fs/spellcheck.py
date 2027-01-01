"""Hunspell-compatible spellcheck via spylls + project dictionary overlay."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import Settings, get_settings
from app.fs.atomic import atomic_write_text
from app.fs.lore import list_cards
from app.fs.paths import resolve_project

_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'\u2019-]*")


def _ascii_apostrophe(word: str) -> str:
    return word.replace("\u2019", "'")


@lru_cache(maxsize=4)
def _load_base_dictionary(dict_path: str):
    from spylls.hunspell import Dictionary

    return Dictionary.from_files(dict_path)


def _dict_path(settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    configured = getattr(settings, "spellcheck_dict", None)
    if configured:
        return str(configured)
    # Spylls ships en_US; path-less name resolves to bundled data.
    return "en_US"


def project_dictionary_path(project_slug: str, settings: Settings | None = None) -> Path:
    root = resolve_project(project_slug, settings)
    path = root / "_spell" / "project.dic"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file():
        atomic_write_text(path, "# RubyQuill project dictionary\n")
    return path


def _read_project_words(path: Path) -> set[str]:
    words: set[str] = set()
    if not path.is_file():
        return words
    for line in path.read_text(encoding="utf-8").splitlines():
        w = _ascii_apostrophe(line.strip())
        if not w or w.startswith("#"):
            continue
        words.add(w)
        words.add(w.lower())
    return words


def _lore_words(project_slug: str, settings: Settings | None = None) -> set[str]:
    words: set[str] = set()
    try:
        cards = list_cards(project_slug, settings=settings)
    except FileNotFoundError:
        return words
    for card in cards:
        for term in [card.get("name"), *(card.get("aliases") or [])]:
            if not term:
                continue
            for match in _WORD_RE.findall(str(term)):
                normalized = _ascii_apostrophe(match)
                words.add(normalized)
                words.add(normalized.lower())
    return words


def add_project_word(
    project_slug: str,
    word: str,
    *,
    settings: Settings | None = None,
) -> str:
    cleaned = _ascii_apostrophe(word.strip())
    if not cleaned or not _WORD_RE.fullmatch(cleaned):
        raise ValueError("Invalid dictionary word")
    path = project_dictionary_path(project_slug, settings)
    existing = _read_project_words(path)
    if cleaned.lower() in existing or cleaned in existing:
        return cleaned
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(cleaned + "\n")
    return cleaned


def check_words(
    project_slug: str,
    words: list[str],
    *,
    settings: Settings | None = None,
    max_suggestions: int = 5,
) -> dict[str, Any]:
    settings = settings or get_settings()
    dic = _load_base_dictionary(_dict_path(settings))
    custom = _read_project_words(project_dictionary_path(project_slug, settings))
    custom |= _lore_words(project_slug, settings)

    misspelled: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in words:
        word = _ascii_apostrophe(str(raw).strip())
        if not word or word in seen:
            continue
        seen.add(word)
        if word in custom or word.lower() in custom:
            continue
        # Skip all-caps acronyms / short tokens
        if len(word) <= 1:
            continue
        try:
            ok = bool(dic.lookup(word))
        except Exception:
            ok = True
        if ok:
            continue
        suggestions: list[str] = []
        try:
            suggestions = [str(s) for s in dic.suggest(word)][:max_suggestions]
        except Exception:
            suggestions = []
        misspelled.append({"word": word, "suggestions": suggestions})
    return {"misspelled": misspelled}


def extract_words(text: str) -> list[str]:
    return _WORD_RE.findall(text or "")
