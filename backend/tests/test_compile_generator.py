"""Shared compile generator string."""

from app import __version__
from app.compile.generator import compile_generator, ensure_html_generator_meta


def test_compile_generator_includes_app_version() -> None:
    assert compile_generator() == (
        f"RubyQuill {__version__} by Gemstone Software (rubyquill.org)"
    )


def test_ensure_html_generator_meta_inserts_once() -> None:
    source = "<html><head>\n  <title>Book</title>\n</head><body></body></html>"
    stamped = ensure_html_generator_meta(source)
    assert f'content="{compile_generator()}"' in stamped
    assert stamped.count('name="generator"') == 1
    assert ensure_html_generator_meta(stamped) == stamped
