# Sphinx configuration for the RubyQuill user manual.
# Built HTML is served at /help/ in the container (not /docs — FastAPI OpenAPI).

from __future__ import annotations

project = "RubyQuill"
copyright = "Gemstone Software"
author = "Gemstone Software"
release = "0.6.0rc1"

extensions: list[str] = []

templates_path = ["_templates"]
exclude_patterns = ["_build", "Thumbs.db", ".DS_Store", ".venv", "README.md"]

html_theme = "furo"
html_title = "RubyQuill Manual"
html_short_title = "RubyQuill"
html_logo = "_static/RubyQuill_still_life.jpg"
html_show_sourcelink = False
html_favicon = None
html_static_path = ["_static"]
html_css_files = ["custom.css"]

# Relative so /help/ and file:// preview both resolve assets.
html_baseurl = ""

html_theme_options = {
    "sidebar_hide_name": True,
    "light_css_variables": {
        "color-brand-primary": "#b42318",
        "color-brand-content": "#b42318",
        "color-background-primary": "#faf8f5",
        "color-highlight-on-target": "transparent",
        "color-sidebar-background": "#c62828",
        "color-sidebar-background-border": "#a61f1f",
        "color-sidebar-brand-text": "#ffffff",
        "color-sidebar-caption-text": "#fce8e8",
        "color-sidebar-link-text": "#fce8e8",
        "color-sidebar-link-text--top-level": "#ffffff",
        "color-sidebar-item-background--hover": "#a61f1f",
        "color-sidebar-item-background--current": "#9a1b1b",
        "color-sidebar-search-background": "#a61f1f",
        "color-sidebar-search-background--focus": "#8f1818",
        "color-sidebar-search-foreground": "#ffffff",
        "color-sidebar-search-border": "#8f1818",
        "color-sidebar-search-icon": "#fce8e8",
    },
    "dark_css_variables": {
        "color-brand-primary": "#f97066",
        "color-brand-content": "#f97066",
        "color-highlight-on-target": "transparent",
        "color-sidebar-background": "#7a1212",
        "color-sidebar-background-border": "#5c0e0e",
        "color-sidebar-brand-text": "#ffffff",
        "color-sidebar-caption-text": "#f5d0d0",
        "color-sidebar-link-text": "#f5d0d0",
        "color-sidebar-link-text--top-level": "#ffffff",
        "color-sidebar-item-background--hover": "#5c0e0e",
        "color-sidebar-item-background--current": "#4a0b0b",
        "color-sidebar-search-background": "#5c0e0e",
        "color-sidebar-search-background--focus": "#4a0b0b",
        "color-sidebar-search-foreground": "#ffffff",
        "color-sidebar-search-border": "#4a0b0b",
        "color-sidebar-search-icon": "#f5d0d0",
    },
}
