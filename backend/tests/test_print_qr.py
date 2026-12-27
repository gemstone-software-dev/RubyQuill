"""Print-path SVG QR codes for back-matter URL notes."""

from __future__ import annotations

from pathlib import Path

import segno

from app.compile.print_links import UrlNote
from app.compile.print_qr import qr_filename, qr_payload, write_url_qr_svg, write_url_qr_svgs


def test_qr_filename_uses_note_marker() -> None:
    assert qr_filename("a") == "qr-a.svg"
    assert qr_filename("aa") == "qr-aa.svg"
    assert qr_filename("iv") == "qr-iv.svg"


def test_qr_payload_keeps_uri_scheme() -> None:
    assert qr_payload("mailto:editor@example.com") == "mailto:editor@example.com"
    assert qr_payload("tel:+1-555-123-4567") == "tel:+1-555-123-4567"
    assert qr_payload(" https://example.com/guide ") == "https://example.com/guide"


def test_write_url_qr_svg_is_standard_qr_with_quiet_zone(tmp_path: Path) -> None:
    dest = tmp_path / "qr-a.svg"
    href = "https://example.com/guide"
    written = write_url_qr_svg(href, dest)
    assert written == dest
    svg = dest.read_text(encoding="utf-8")
    assert "<svg" in svg
    assert "viewBox" in svg

    qr = segno.make_qr(href, error="L")
    assert qr.is_micro is False
    width, height = qr.symbol_size(scale=1, border=4)
    assert width == height
    assert f'viewBox="0 0 {width} {height}"' in svg or (
        f"viewBox='0 0 {width} {height}'" in svg
    )


def test_write_url_qr_svgs_encodes_href_not_display(tmp_path: Path) -> None:
    notes = [
        UrlNote(
            marker="a",
            destination="editor@example.com",
            href="mailto:editor@example.com",
        ),
        UrlNote(
            marker="b",
            destination="+1-555-123-4567",
            href="tel:+1-555-123-4567",
        ),
    ]
    hrefs = write_url_qr_svgs(notes, tmp_path)
    assert hrefs == {"a": "images/qr-a.svg", "b": "images/qr-b.svg"}

    mail_svg = (tmp_path / "qr-a.svg").read_text(encoding="utf-8")
    tel_svg = (tmp_path / "qr-b.svg").read_text(encoding="utf-8")
    expected_mail = tmp_path / "expected-mail.svg"
    expected_tel = tmp_path / "expected-tel.svg"
    write_url_qr_svg("mailto:editor@example.com", expected_mail)
    write_url_qr_svg("tel:+1-555-123-4567", expected_tel)
    assert mail_svg == expected_mail.read_text(encoding="utf-8")
    assert tel_svg == expected_tel.read_text(encoding="utf-8")

    display_mail = tmp_path / "display-mail.svg"
    write_url_qr_svg("editor@example.com", display_mail)
    assert mail_svg != display_mail.read_text(encoding="utf-8")


def test_write_url_qr_svg_skips_empty_href(tmp_path: Path) -> None:
    dest = tmp_path / "qr-a.svg"
    assert write_url_qr_svg("  ", dest) is None
    assert not dest.exists()
