.. _help_settings:

Project settings
================

Open settings from the binder gear or from the Home tab paintbrush (Styles).
The dialog uses a sidebar of tabs. Changes on each tab are saved with that
tab’s **Save** control unless noted otherwise.

.. _help_settings_general:

General
-------

* **Project title** — shown read-only here. Use **Rename** on the Project
  ribbon to change the title (that also renames the project folder on disk).
  Rename (and delete / restore-overwrite) is limited to the project
  **owner**.
* **Owner** — shown read-only. Set when the project is created (from your
  App Config user name). Ownership transfer is not available in the UI yet.
* **Author** — export / byline metadata used in compile templates and imprint
  fields. Independent of who currently holds the edit lock.
* **Custom / cloud path** — when the project was created or linked with a
  folder outside the default project dir, that path is shown
  read-only here.
* **Shared (between computers or collaborators e.g. through cloud drive)** —
  Off by default. Requires a custom project path. Enables lock request/yield
  and syncing revision history for multi-machine or multi-person *handoff*.
  It does **not** allow two people to edit the same project at once.
  Walkthrough: :ref:`help_cloud_shared`.

.. _help_settings_export:

Export
------

Configure book export metadata used by HTML and EPUB compile:

* **Book title** — export title; leave blank to use the project title
* **Cover image** — optional project image used as the EPUB cover
* **Default chapter header image** — used at compile when a chapter has no
  header image of its own
* **Major break ornament** — optional project image for binder major breaks
  at compile (default: stock triple-quill SVG). See :ref:`help_binder`.
* **Content note** — HTML index and EPUB centered page
* **Dedication** — EPUB dedication page (HTML index does not use this)
* **Copyright holder** — holder name only; templates add © and year
* **Imprint name** and optional **imprint logo**
* **Include font colors in docx / epub** — HTML always includes color CSS
* **Compile targets** — preferred defaults (HTML / DOCX / EPUB); the
  Compile dialog still lets you choose HTML and EPUB per run
* **Trim size** — print interior size. US Standard, UK / International, and
  Custom groups. Custom asks for width, height, and inches or millimetres
* **Interior bleed** — add 0.125 in on the top, bottom, and outside edges
  when the print PDF is laid out
* **Interior color** — black & white (8-bit grey, Noto Emoji) or color
  (CMYK images, plus a subset of Noto Color Emoji). Black & white is the
  default.

Print PDF download is not available yet. Trim, bleed, and interior color
are saved for that compile. When the print PDF is built, real external
links (web, mail, phone, SMS) will print the destination in angle
brackets after the link text, unless the text already is that
destination. Footnotes and cross-references stay as labels. HTML and
EPUB keep the original color images and clickable links.

These values feed the packages described in :ref:`help_compile`. Compile
options can override the metadata fields for a single job without saving
here.

.. _help_settings_styles:

Styles
------

Manage named **paragraph** and **character** styles: font family (core or
project fonts), size, spacing, first-line indent, and color tokens. Styles
map to export CSS; keep a small, consistent set rather than one-off
formatting in every scene.

The editor Home tab picks from this library.

.. _help_settings_fonts:

Fonts
-----

* Review bundled **core** faces available to every project.
* Add **project fonts** from Google Fonts (stored as WOFF2 under the
  project). New faces appear in the style picker alongside core fonts.

App chrome uses bundled Plex Sans and Source Serif; those are separate from
manuscript style faces.

.. _help_settings_emoji:

Emoji
-----

Choose mono and color emoji font preferences and how emoji should export
(``auto``, ``color``, or ``mono``). The editor always keeps a usable emoji
fallback stack. HTML compile can subset color emoji. EPUB paints each used
cluster as a 1em SVG; the image alt text is the cluster.

.. _help_settings_footnotes:

Footnotes
---------

* **Marker style** — ``ordinal`` (1, 2, 3…), ``symbol``, or ``id`` (use the
  footnote’s id as the marker text).
* **Placement** — project preference for where notes gather at compile
  (for example end of chapter). Editor storage keeps note bodies with the
  scene; compile applies placement.

See also :ref:`help_footnotes` for inserting notes while writing.

.. _help_settings_substitutions:

Substitutions
-------------

Typography helpers such as smart quotes, em dashes, and ellipses, plus any
**custom** trigger → replacement pairs you define. Built-in substitutions
can be toggled; custom ones need a non-empty trigger.
