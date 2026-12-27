"""Subset, obfuscate, and embed named DOCX style fonts."""

from __future__ import annotations

import tempfile
import uuid
import zipfile
from pathlib import Path
from typing import Any

from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont
from lxml import etree

from app.compile.fonts_export import resolve_core_fonts_root
from app.compile.print_fonts import (
    _core_family_dir,
    _prepare_family_faces,
    _project_family_dir,
    _ttf_is_italic,
)

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
FONT_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/font"
ODTTF_TYPE = "application/vnd.openxmlformats-officedocument.obfuscatedFont"

_SYSTEM_FACES = frozenset({"Times New Roman", "Courier New"})
_FACE_SLOTS = (
    (400, "normal", "embedRegular"),
    (700, "normal", "embedBold"),
    (400, "italic", "embedItalic"),
    (700, "italic", "embedBoldItalic"),
)
_SCAN_PREFIXES = ("word/document.xml", "word/styles.xml", "word/footnotes.xml")
_SCAN_GLOBS = ("word/header", "word/footer")


def guid_key_bytes(font_key: str) -> bytes:
    """Word GUID byte order: reverse the first three hyphen groups."""
    hex_digits = font_key.strip().strip("{}").replace("-", "")
    raw = bytes.fromhex(hex_digits)
    if len(raw) != 16:
        raise ValueError("fontKey must be a 16-byte GUID")
    return raw[3::-1] + raw[5:3:-1] + raw[7:5:-1] + raw[8:]


def obfuscate_font(data: bytes, font_key: str) -> bytes:
    """XOR the first 32 bytes with the GUID key. The operation is its own inverse."""
    key = guid_key_bytes(font_key)
    out = bytearray(data)
    for i in range(min(32, len(out))):
        out[i] ^= key[i % 16]
    return bytes(out)


def embed_allowed_fs_type(fs_type: int) -> bool:
    """Installable (0) and Editable (8) faces may be embedded."""
    bits = fs_type & 0x000F
    if bits & 0x0002 or bits & 0x0004:
        return False
    return bits in {0, 0x0008}


def _qn(ns: str, tag: str) -> str:
    return f"{{{ns}}}{tag}"


def _parse(data: bytes) -> etree._Element:
    return etree.fromstring(data)


def _dump(root: etree._Element) -> bytes:
    return etree.tostring(
        root, encoding="UTF-8", xml_declaration=True, standalone=True
    )


def _read_zip(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as zf:
        return {name: zf.read(name) for name in zf.namelist()}


def _write_zip(path: Path, parts: dict[str, bytes]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in parts.items():
            zf.writestr(name, data)
    tmp.replace(path)


def _scan_parts(parts: dict[str, bytes]) -> list[str]:
    names = [name for name in parts if name in _SCAN_PREFIXES]
    names.extend(
        name
        for name in parts
        if name.endswith(".xml")
        and any(name.startswith(prefix) for prefix in _SCAN_GLOBS)
    )
    return names


def collect_named_families(parts: dict[str, bytes]) -> set[str]:
    families: set[str] = set()
    for name in _scan_parts(parts):
        root = _parse(parts[name])
        for node in root.findall(f".//{_qn(W_NS, 'rFonts')}"):
            for attr in ("ascii", "hAnsi", "cs", "eastAsia"):
                value = node.get(_qn(W_NS, attr))
                if value and value.strip():
                    families.add(value.strip())
    return families


def collect_used_text(parts: dict[str, bytes]) -> str:
    chars: set[str] = set(" ")
    for name in _scan_parts(parts):
        if name == "word/styles.xml":
            continue
        root = _parse(parts[name])
        for node in root.findall(f".//{_qn(W_NS, 't')}"):
            if node.text:
                chars.update(node.text)
            if node.tail:
                chars.update(node.tail)
    return "".join(sorted(chars))


def _families_to_embed(named: set[str], mode: str) -> set[str]:
    if mode == "manuscript":
        return {family for family in named if family not in _SYSTEM_FACES}
    return set(named)


def _project_fonts_by_family(
    project_fonts: list[dict[str, Any]] | None,
) -> dict[str, dict[str, Any]]:
    return {
        str(entry.get("family") or "").strip().lower(): entry
        for entry in (project_fonts or [])
        if isinstance(entry, dict)
    }


def _resolve_family_dir(
    family: str,
    *,
    project_root: Path,
    project_fonts: list[dict[str, Any]] | None,
) -> Path | None:
    entry = _project_fonts_by_family(project_fonts).get(family.lower())
    if entry:
        found = _project_family_dir(project_root, entry)
        if found is not None:
            return found
    return _core_family_dir(resolve_core_fonts_root(), family)


def _has_truetype_outlines(path: Path) -> bool:
    font = TTFont(str(path))
    try:
        return "glyf" in font
    finally:
        font.close()


def _fs_type(path: Path) -> int:
    font = TTFont(str(path))
    try:
        return int(font["OS/2"].fsType)
    finally:
        font.close()


def _subset_ttf(src: Path, dest: Path, text: str) -> Path:
    options = Options()
    options.layout_features = ["*"]
    options.name_IDs = ["*"]
    options.name_legacy = True
    options.name_languages = ["*"]
    options.glyph_names = True
    options.notdef_outline = True
    options.ignore_missing_glyphs = True
    options.ignore_missing_unicodes = True
    font = TTFont(str(src))
    subsetter = Subsetter(options=options)
    subsetter.populate(text=text or " ")
    subsetter.subset(font)
    dest.parent.mkdir(parents=True, exist_ok=True)
    font.flavor = None
    font.save(str(dest))
    font.close()
    return dest


def _face_weight(path: Path) -> int:
    font = TTFont(str(path))
    try:
        return int(font["OS/2"].usWeightClass) or 400
    finally:
        font.close()


def _pick_face(
    files: list[Path], *, weight: int, style: str
) -> Path | None:
    italic = style == "italic"
    candidates = [
        path
        for path in files
        if path.is_file() and _ttf_is_italic(path) == italic
    ]
    if not candidates and italic:
        candidates = [path for path in files if path.is_file()]
    if not candidates:
        return None
    candidates.sort(key=lambda path: (abs(_face_weight(path) - weight), _face_weight(path)))
    return candidates[0]


def _next_rel_id(rels_root: etree._Element) -> str:
    used = {
        rel.get("Id") or ""
        for rel in rels_root.findall(_qn(REL_NS, "Relationship"))
    }
    index = 1
    while f"rId{index}" in used:
        index += 1
    return f"rId{index}"


def _ensure_content_type(parts: dict[str, bytes]) -> None:
    root = _parse(parts["[Content_Types].xml"])
    for node in root.findall(_qn(CT_NS, "Default")):
        if (node.get("Extension") or "").lower() == "odttf":
            parts["[Content_Types].xml"] = _dump(root)
            return
    default = etree.SubElement(root, _qn(CT_NS, "Default"))
    default.set("Extension", "odttf")
    default.set("ContentType", ODTTF_TYPE)
    parts["[Content_Types].xml"] = _dump(root)


def _ensure_settings(parts: dict[str, bytes]) -> None:
    name = "word/settings.xml"
    if name not in parts:
        return
    root = _parse(parts[name])
    for tag in ("embedTrueTypeFonts", "saveSubsetFonts"):
        if root.find(_qn(W_NS, tag)) is None:
            root.append(etree.Element(_qn(W_NS, tag)))
    parts[name] = _dump(root)


def _font_entry(table: etree._Element, family: str) -> etree._Element:
    for node in table.findall(_qn(W_NS, "font")):
        if (node.get(_qn(W_NS, "name")) or "") == family:
            return node
    node = etree.SubElement(table, _qn(W_NS, "font"))
    node.set(_qn(W_NS, "name"), family)
    return node


def embed_docx_fonts(
    path: Path,
    *,
    mode: str,
    project_root: Path,
    project_fonts: list[dict[str, Any]] | None = None,
    warnings: list[str] | None = None,
) -> list[str]:
    """Embed named style fonts into an existing DOCX. Returns new warnings."""
    notes = warnings if warnings is not None else []
    added: list[str] = []

    def warn(message: str) -> None:
        if message not in notes:
            notes.append(message)
        if message not in added:
            added.append(message)

    parts = _read_zip(path)
    families = _families_to_embed(collect_named_families(parts), mode)
    if not families:
        return added

    used_text = collect_used_text(parts)
    table_name = "word/fontTable.xml"
    rels_name = "word/_rels/fontTable.xml.rels"
    if table_name not in parts:
        warn("DOCX font embed skipped: word/fontTable.xml is missing")
        return added
    table = _parse(parts[table_name])
    if rels_name in parts:
        rels = _parse(parts[rels_name])
    else:
        rels = etree.Element(_qn(REL_NS, "Relationships"), nsmap={None: REL_NS})

    embedded_any = False
    font_index = 1
    with tempfile.TemporaryDirectory(prefix="rq-docx-fonts-") as tmp:
        work_root = Path(tmp)
        dest_dir = work_root / "ttf"
        slice_dir = work_root / "slices"
        dest_dir.mkdir()
        slice_dir.mkdir()
        for family in sorted(families):
            family_dir = _resolve_family_dir(
                family,
                project_root=project_root,
                project_fonts=project_fonts,
            )
            if family_dir is None:
                warn(f"DOCX font embed skipped '{family}': master files are missing")
                continue
            written = _prepare_family_faces(
                family=family,
                family_dir=family_dir,
                needed={(weight, style) for weight, style, _slot in _FACE_SLOTS},
                dest_dir=dest_dir,
                work=slice_dir,
            )
            if not written:
                warn(f"DOCX font embed skipped '{family}': no TrueType faces")
                continue
            entry = _font_entry(table, family)
            family_embedded = False
            for weight, style, slot in _FACE_SLOTS:
                src = _pick_face(written, weight=weight, style=style)
                if src is None:
                    continue
                if not _has_truetype_outlines(src):
                    warn(
                        f"DOCX font embed skipped '{family}' {style}: "
                        "Word needs TrueType outlines"
                    )
                    continue
                fs_type = _fs_type(src)
                if not embed_allowed_fs_type(fs_type):
                    warn(
                        f"DOCX font embed skipped '{family}' {style}: "
                        f"fsType {fs_type} does not allow editable embedding"
                    )
                    continue
                subset_path = dest_dir / f"{family}-{weight}-{style}-subset.ttf"
                try:
                    _subset_ttf(src, subset_path, used_text)
                except Exception:
                    warn(f"DOCX font embed skipped '{family}' {style}: subset failed")
                    continue
                font_key = "{" + str(uuid.uuid4()).upper() + "}"
                odttf_name = f"word/fonts/font{font_index}.odttf"
                font_index += 1
                parts[odttf_name] = obfuscate_font(subset_path.read_bytes(), font_key)
                rel_id = _next_rel_id(rels)
                rel = etree.SubElement(rels, _qn(REL_NS, "Relationship"))
                rel.set("Id", rel_id)
                rel.set("Type", FONT_REL)
                rel.set("Target", odttf_name.split("/", 1)[1])
                embed = entry.find(_qn(W_NS, slot))
                if embed is None:
                    embed = etree.SubElement(entry, _qn(W_NS, slot))
                embed.set(_qn(R_NS, "id"), rel_id)
                embed.set(_qn(W_NS, "fontKey"), font_key)
                family_embedded = True
                embedded_any = True
            if not family_embedded:
                warn(f"DOCX font embed skipped '{family}': no embeddable faces")

    if not embedded_any:
        return added

    parts[table_name] = _dump(table)
    parts[rels_name] = _dump(rels)
    _ensure_content_type(parts)
    _ensure_settings(parts)
    _write_zip(path, parts)
    return added
