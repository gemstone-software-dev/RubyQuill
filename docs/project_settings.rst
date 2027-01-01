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
* **Manuscript folder** — the folder that holds the manuscript. Shown
  read-only here.
* **Shared (between computers or collaborators e.g. through cloud drive)** —
  Off by default. Turns on automatically when the manuscript folder is inside
  a detected sync folder, unless you set it yourself. Enables lock
  request/yield for multi-machine or multi-person *handoff*.
  It does **not** allow two people to edit the same project at once.
  Walkthrough: :ref:`help_cloud_shared`.

.. _help_settings_export:

Export
------

Configure book export metadata used by HTML, DOCX, EPUB, and print PDF compile:

* **Book title** — export title; leave blank to use the project title
* **Book subtitle** — optional title-page line; leave blank to omit it.
  Running headers and the PDF filename still use the main title
* **Cover image** — optional project image used as the EPUB cover
* **Default chapter header image** — used at compile when a chapter has no
  header image of its own
* **Major break ornament** — optional project image for binder major breaks
  at compile (default: stock triple-quill SVG). See :ref:`help_binder`.
* **Content note** — HTML index, EPUB centered page, and print content-note
  page. Blank lines start a new paragraph; a single line break stays
  inside the paragraph
* **Dedication** — EPUB, print, and DOCX dedication pages (HTML index does
  not use this). Blank lines start a new paragraph; a single line break
  stays inside the paragraph
* **Copyright holder** — holder name only; templates add © and year
* **Imprint name** and optional **imprint logo**
* **ISBNs** — optional copyright-page rows for HTML, EPUB, and print PDF.
  Each row has a freeform description (Paperback, Hardcover, Ebook, Large
  print, Library edition) and an ISBN. Every filled ISBN prints, so one
  interior can list paperback and hardcover numbers together. ISBN-10 and
  ISBN-13 check digits are validated on save. EPUB package metadata uses
  a stable unique identifier minted on the first EPUB compile; that
  identifier stays independent of the ISBN list.
* **Edition** and **Printer line** — optional copyright-page lines
* **Include font colors in docx / epub** — HTML always includes color CSS.
  Print PDF links use body text color and a dotted underline; color
  interiors still print manuscript font colors outside links
* **Number figure captions** — off by default. When on, HTML, EPUB, Word,
  and print prefix captioned figures with ``Figure 1:``, ``Figure 2:``,
  and so on. Captions in the manuscript stay the author’s text.
* **Compile targets** — preferred defaults (HTML / DOCX / EPUB / PDF); the
  Compile dialog still lets you choose HTML, DOCX, EPUB, and Print PDF
  per run
* **Trim size** — print interior size. Named sizes: Pocket 4.25×7,
  Compact 5×8, Digest 5.5×8.5, Trade 6×9 (default), B-Format 5.06×7.81,
  A5 5.83×8.27, Royal 6.14×9.21. Custom asks for width, height, and
  inches or millimetres
* **Interior bleed** — add 0.125 in on the top, bottom, and outside edges
  when the print PDF is laid out
* **Interior color** — black & white (8-bit grey, Noto Emoji) or color
  (CMYK images, plus a subset of Noto Color Emoji). Black & white is the
  default.
* **Contents tracking** — **Auto** (default), **Leader dots**, **Alternate
  row bands**, or **None**. Auto uses leader dots on black & white and
  pastel row bands on color. Leader dots fill the gap between a Contents
  title and its page number. Alternate row bands shade every other
  Contents row; on black & white they print as a light gray stripe.
  None keeps a blank gap.
* **Front-matter page numbers** — **None** (default) or **Lowercase
  roman**. Roman numbers appear on every front-matter page except blanks,
  including Contents. Arabic 1 starts on the first chapter.
* **Page number placement** — **Bottom center** (default), **Bottom
  outer corners**, or **Upper outer corners**
* **Running headers** — title on left-hand body pages, author on
  right-hand body pages (on by default). Front matter has no running
  headers.
* **Start chapters, sections, and contents on a right-hand page** — on
  by default; inserts a blank left-hand page when needed
* **Pad to an even page count** — on by default
* **Scale type for trim size** — on by default. Print PDF scales the
  current type sizes and retargets screen-like body line height for the
  trim. Pocket uses 80% and line height 1.30. Compact and B-Format use
  85% and 1.35. Digest and A5 use 88% and 1.38. Trade and Royal use 90%
  and 1.40. Custom uses the nearest named trim by width. HTML, EPUB, and
  the editor keep the project styles.
* **Print URL display** — **URL notes** (default), **Link text only**,
  or **Replace text with the URL**. URL notes use letter markers by
  default, or lowercase roman, and collect at the end of the chapter or
  on a back-matter **Links** page. **QR codes on Links page** is
  available when notes use the back-matter **Links** page; it prints a
  20 mm code on the outer edge of each destination, right on a recto
  and left on a verso.

Trim, bleed, interior color, and print layout feed the print PDF compile.
Dual KDP / IngramSpark margins are 0.5 in on the outside, top, and bottom.
The inside (bind) margin is the larger of 0.625 in and the KDP gutter for
the page count. Print links use body text color and a dotted underline.
Headings are not hyphenated. Footnotes stay as labels. Print
cross-references keep the citation text and add the target page.
HTML and EPUB keep the original color images and clickable links.

These values feed the packages described in :ref:`help_compile`. Compile
tabs can override these fields for a single job without saving here.
**Large print** is a Compile Print overlay only; it is not stored in
project settings. See :ref:`help_compile_large_print`.

.. _help_settings_msword:

MS Word
-------

DOCX options live on this tab. Compile → **MS Word** can override them
for one run.

* **Mode** — **Manuscript** (default) is for people who comment or
  submit. **Book import** is for Vellum, Atticus, and IngramSpark Book
  Builder. See :ref:`help_compile`.
* **Manuscript font** — Times New Roman or Courier New. Unused and
  greyed when the mode is Book import.
* **Manuscript details** — legal name, address, phone, email, and
  optional pronouns or affiliations for the Manuscript title page.
  Unused and greyed when the mode is Book import. Compile → **MS Word**
  can override these values for one run.
* **Scene-break import style** — Vellum centered ``***`` or Atticus
  left-aligned ``***``. Unused and greyed when the mode is Manuscript.
* **Include font colors in DOCX** — the same project flag as the Export
  EPUB checkbox.
* **Embed fonts in DOCX** — off by default. When on, compile subsets and
  embeds named style fonts. Manuscript Times New Roman and Courier New
  stay named only. Use this for meaning fonts such as constructed
  scripts.

Print interiors stay on the PDF path.

.. _help_settings_chapter:

Chapter Template
----------------

* **Chapter heading** — **Bare number** (``1``), **Chapter and number**
  (``Chapter 1``), **Chapter title**, or **Chapter number and title**
  (``Chapter 1: title``, the default). Every chapter uses this format.
* **Title page and chapter opener styles** — Book Title, Book Subtitle,
  Book Author, Chapter Title, Subtitle, Epigraph, and Epigraph Author.
  The same styles remain available under Styles. A live preview sits
  above the selected style. Save keeps that selection.
* **Drop caps** — a large opening letter at **Chapter openings**,
  **Chapters and major scene breaks**, or **Chapters and all scene
  breaks**. The default is **None**. Choose a height of two or three
  lines, and a font: the body font, a core font, or a project font.
  **Add fonts…** saves your changes and opens the Fonts tab. See
  :ref:`help_compile_drop_caps` for where drop caps appear.

.. _help_settings_styles:

Styles
------

Manage named **paragraph** and **character** styles: font family (core or
project fonts), size, spacing, first-line indent, and color tokens. Styles
map to export CSS; keep a small, consistent set rather than one-off
formatting in every scene.

Built-in paragraph styles include **Typewriter** (monospace blocks).
Built-in character styles include **Code**. Both default to Courier Prime.
HTML and EPUB export those styles as ``<pre>`` and ``<code>``.

**Paragraph separation** on the Normal style sets how paragraphs are told
apart:

* **Indented, no gap** — a 1.5 em first-line indent and no space between
  paragraphs. New projects start with this.
* **Gap, not indented** — no indent, and space after each paragraph.

It fills in the indent and spacing fields below it. Any other combination
shows as **Custom**. Existing projects keep the spacing they have.

The first paragraph of a chapter, and the first after a minor or major
scene break, is never indented. A custom style based on Normal uses
Normal's indent and spacing unless it sets its own.

A live preview of the selected style sits at the top of the editor.
**Save** keeps the current paragraph or character selection.

The editor Home tab picks from this library.

.. _help_settings_fonts:

Fonts
-----

* Review bundled **core** faces available to every project. Each
  manuscript family includes roman and italic masters so style **Italic**
  and italic marks print with a real italic face. Variable families
  cover the family's weight axis. Core families are Source Serif 4,
  Libre Baskerville, EB Garamond, Crimson Pro, Literata, Source Sans 3,
  IBM Plex Sans, Open Sans, Atkinson Hyperlegible Next, Source Code Pro,
  IBM Plex Mono, Courier Prime, and Atkinson Hyperlegible Mono. Courier
  Prime is the default typewriter face, with roman, italic, bold, and
  bold italic.
* Add **project fonts** from Google Fonts (stored as full WOFF2 masters
  under the project, including italic when the family has it). New faces
  appear in the style picker alongside core fonts. RubyQuill records whether
  the family is OFL, Apache-2.0, or UFL; HTML and EPUB exports include each
  needed license text once.
* **Import font** is an advanced escape hatch. You must acknowledge that you
  have rights to embed and redistribute the face for ebook, print, and web.
  Prefer Google Fonts or other clearly redistributable OFL / Apache-2 / UFL
  families. Imported fonts cannot reuse a bundled core or emoji family name.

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
* **Placement** — **Bottom of page** or **End of chapter**. New projects
  default to the bottom of the page. Print PDF honors this setting.
  Chapter-end notes are not indented, and each note stays on one page.
  HTML and EPUB still gather notes with the chapter. Editor storage
  keeps note bodies with the scene. DOCX compile uses Word’s own
  footnote numbering. A second citation of the same note is a
  ``NOTEREF`` field pointing at the first mark.

See also :ref:`help_footnotes` for inserting notes while writing.

.. _help_settings_substitutions:

Substitutions
-------------

Typography helpers such as smart quotes, em dashes, and ellipses, plus any
**custom** trigger → replacement pairs you define. Built-in substitutions
can be toggled; custom ones need a non-empty trigger.

A leading apostrophe starts as an opening quote and is corrected as you keep
typing: after the second digit in ``'25`` or ``'90s``, and after the word in
``'em``, ``'til``, ``'tis``, ``'twas``, and similar. If a real quotation starts
with a two-digit number, press Backspace right after the second digit to get the
opening quote back. This needs both single-quote substitutions turned on.
