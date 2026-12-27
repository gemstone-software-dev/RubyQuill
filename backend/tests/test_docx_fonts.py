"""DOCX font obfuscation and embedding permission helpers."""

from app.compile.docx_fonts import embed_allowed_fs_type, obfuscate_font


def test_obfuscate_font_round_trip():
    key = "{00112233-4455-6677-8899-AABBCCDDEEFF}"
    data = bytes(range(64))
    scrambled = obfuscate_font(data, key)
    assert scrambled != data
    assert scrambled[32:] == data[32:]
    assert obfuscate_font(scrambled, key) == data


def test_embed_allowed_fs_type():
    assert embed_allowed_fs_type(0)
    assert embed_allowed_fs_type(8)
    assert not embed_allowed_fs_type(2)
    assert not embed_allowed_fs_type(4)
    assert not embed_allowed_fs_type(0x0008 | 0x0004)
