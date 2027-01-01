.. _help_compile:

Compile and export
==================

Compile builds an **HTML site zip**, **DOCX** Word file,
**EPUB 3** book, and/or print interior **PDF** from the current manuscript
using the **book** profile. HTML, DOCX, and EPUB keep clickable links.
Print PDF keeps body text plain and can collect external web, mail, phone,
and SMS destinations as URL notes. Print interiors stay on the PDF path.
Each compile writes hidden generator metadata naming RubyQuill, the app
version, Gemstone Software, and ``rubyquill.org``.

Open Compile
------------

From the Project ribbon, choose **Compile**.

* The Compile dialog uses the same sidebar tabs as Project settings:
  **Targets**, **Export**, **MS Word**, **Print**, **Footnotes**,
  **Emoji**, and **Chapter**.
* Check **HTML site zip**, **DOCX**, **EPUB**, and/or **Print PDF**.
  The dialog prefills from the project **Compile targets**. Print PDF
  stays opt-in unless that preference already includes PDF.
* While the dialog is open, the binder shows **include checkboxes** on
  sections, chapters, scenes, and front/back matter. Everything starts
  selected; uncheck items to omit them from this run.
* Each tab prefills from project settings. Edits apply to **this compile
  only** and are not written back unless you save them in Project
  settings. Overrides cover export metadata (including book subtitle and
  the ISBN list), print trim/bleed/interior and layout, footnote
  placement and markers, emoji fonts and export, chapter heading
  format, figure caption numbers, and MS Word mode / fonts / scene-break
  import style. Each
  ISBN row can carry a freeform description such as
  Paperback or Hardcover; every filled row prints on the copyright page.
  ISBN-10 and ISBN-13 check digits are validated before the job starts.
  On **Export**, choose cover, imprint logo,
  default chapter header, and major-break ornament from the project
  image library, the same **Choose…** controls as Project settings. On
  **Emoji**, pick color and mono fonts from the bundled and project
  faces. On **Print**, **Large print** restyles that PDF job only.
* **Reset front matter templates** on the Export tab restores the
  binder role scenes under Front Matter → Default, recopies those
  bodies into any HTML / EPUB / Print override folders, and restores
  the cover template (after confirm).

Start the job; progress updates until it finishes, then choose
**Save zip**, **Save EPUB**, **Save DOCX**, or **Save PDF**.
One target saves that file (HTML zip, ``.docx``, ``.epub``, or
``.pdf``); mixed targets save a wrapper zip.
In the desktop window, a Save dialog asks where to put that file.
RubyQuill keeps the newest three finished compile packages for the
project and deletes older ones.

What the DOCX contains
----------------------

DOCX compile writes a Word file. Choose the mode on Compile → **MS Word**
or Project settings → **MS Word**.

* **Manuscript** is for agents, editors, and commenting betas. It uses
  US Letter, 1 inch margins, 12 pt Times New Roman or Courier New,
  double spacing, and a 0.5 inch first-line indent. The file opens with
  a title page. Optional Shunn contact lines (legal name, pronouns,
  address, phone, email, affiliations) sit upper left, single-spaced.
  Title, optional subtitle, author byline, and word count stay centered.
  Then dedication and binder front/back scenes. Chapters start on a new page.
  Scene and major breaks become a centered ``#``. In-scene page breaks
  stay page breaks. The running header is author surname / short title /
  page number. Generated copyright, ISBN, and TOC pages are omitted.
* **Book import** is for Vellum, Atticus, and IngramSpark Book Builder.
  Those tools split on **Heading 1** and generate title, copyright, and
  TOC, so this file omits those generated pages. Chapter and section
  titles use Heading 1. Sections become ``Part N`` or ``Part N: Title``
  unless the section title already starts with Part. Each chapter and
  section starts on a new page. Scene and major breaks become a ``***``
  paragraph: centered for Vellum (default) or left-aligned for Atticus.
  Dedication and binder front/back scenes stay, each titled with
  Heading 1. Italic, bold, underline, and small caps are direct run
  formatting. Word footnotes stay. Images stay; Atticus often prefers
  images added after import.

Both modes keep lists, tables, figures, and links, map built-in styles
through each style’s Word name, and turn user styles into custom Word
styles. Each ordered list restarts at 1 unless the list sets a start
number. The first citation of a footnote is a Word footnote. A later
citation of the same note is a Word ``NOTEREF`` cross-reference to that
footnote mark, so Word keeps one note body. Named-anchor citations use
the chapter label and stay linked to the bookmark. Manuscript citations
also include a Word page-reference field. By default this compile
**names** fonts. **Embed fonts in DOCX** subsets and embeds named style
fonts, including constructed scripts. Manuscript Times New Roman and
Courier New stay named only. Color emoji stay as Unicode. Include font
colors follows the same project flag as EPUB. Print interiors stay on
the PDF path.

.. _help_compile_large_print:

Large print
-----------

**Large print** on the Compile **Print** tab is a one-off overlay for the
print PDF. It does not change project settings, HTML, or EPUB. Opening
Compile always starts with the box unchecked.

When it is checked, that PDF job:

* Sets body text to 18 pt Atkinson Hyperlegible Next, subheads to 20 pt,
  and headings to 22 pt
* Sets Code and Typewriter to Atkinson Hyperlegible Mono at 18 pt
* Sets Normal line height to 1.25
* Sets running headers to 14 pt
* Sets page numbers to 18 pt bold
* Sets footnotes to 18 pt
* Raises the top and bottom margins to 0.75 in and opens the header and
  footer bands so the larger type sits off the first and last lines
* Turns **Scale type for trim size** off so the 18 pt body is not reduced
* Turns hyphenation off
* Drops first-line paragraph indent and separates paragraphs with space,
  adding it when Normal has none
* Leaves out drop caps
* Turns small caps off so titles stay mixed case
* Sets italic paragraph styles, including chapter subtitles, epigraphs,
  and block quotes, in upright roman
* Prints inline emphasis as underline. Print links stay dotted underline
* Raises a too-small trim: US pocket, compact, and digest become 6×9;
  UK B-Format and A5 become royal. A custom size already at least 6×9
  stays. If the trim moved, Compile notes the change. You can still pick
  another trim.
* Collects URL notes on a back-matter **Links** page, even if the project
  uses chapter-end notes. Compile notes the change. You can still pick
  chapter-end notes for that job.
* Turns on **QR codes on Links page** when URL display is notes. Compile
  notes the change. You can still uncheck QR codes for that job.
* Places footnotes at the end of the chapter, even if the project uses
  bottom-of-page notes. Compile notes the change. You can still pick
  bottom of page for that job.
* Moves page numbers to the bottom outer corners. Compile notes the
  change. You can still pick another placement for that job.

Outside and inside dual-upload margins stay as in the normal print
compile. An author whose book is large print from the start sets
Atkinson, 18 pt, and trim in project Styles and Export instead.

What the HTML zip contains
--------------------------

* A generated ``index.html`` (title, optional subtitle, author, content
  note, front matter, table of contents, copyright/imprint). Title,
  content-note, and copyright chrome come from **Front Matter → HTML**
  when that folder exists, otherwise **Default**. The landing page
  keeps the site layout
* One HTML file per chapter (scenes concatenated; scene titles omitted by
  default; minor breaks between scenes; binder major breaks use the Export
  ornament, default triple-quill ~20px; in-scene page breaks force a new
  page when printed or read in a paginated EPUB)
* Back-matter scenes as pages after the chapters
* CSS, the WOFF2 fonts actually used, and referenced images

Unzip the archive and open ``index.html`` in a browser, or host the folder
as a static site.

What the EPUB contains
----------------------

EPUB front matter is laid out more like a print book than the HTML index
page. Typical spine (empty pages are omitted):

* Cover (from the project **cover image**, when set)
* Title, copyright, dedication, and content-note pages from the binder
  **Front Matter → EPUB** role scenes when that folder exists, otherwise
  **Front Matter → Default** (Export fields fill ``<$…>``
  placeholders; empty subtitle, dedication, and content note omit those
  lines or pages)
* Freeform binder front-matter scenes under Front Matter (one document each;
  HTML compile uses these too)
* Table of contents (``nav.xhtml``)
* Chapters, then back-matter scenes

Fonts and images used in the book are embedded. Scene figures compile at the
size and alignment stored on the figure (default centered, 90% of the text
width). Captions print as written unless **Number figure captions** is on.
EPUB paints each used emoji cluster as a 1em SVG; the image alt text
is the cluster. HTML export can subset color emoji when configured. Text
color CSS in EPUB follows the **Include font colors in docx / epub** Export
setting (HTML always includes color CSS).

Open the ``.epub`` in an e-reader or library app (Apple Books, Calibre,
Thorium, Kindle after conversion, and similar).

What the print PDF contains
---------------------------

Print PDF is a first interior for dual KDP / IngramSpark upload. It uses
the project **trim size**, **interior bleed**, **interior color**, and
print layout settings. Pages follow a print spine: title on a right-hand
page, copyright/imprint when present, dedication and content note when
present, binder front matter, table of contents, chapters, and back
matter. Title, copyright, dedication, and content-note bodies come from
**Front Matter → Print** when that folder exists, otherwise **Default**. Dedication, content note, contents, chapters, and sections start
on a right-hand page, with a blank left-hand page inserted when needed.
The cover wrap is a separate file.

Front matter can omit page numbers or use lowercase roman numerals.
When roman numbers are on, they appear on every front-matter page except
blank versos, including title, copyright, dedication, content note, binder
front matter, and every Contents page. Front matter has no running
headers. Arabic **1** starts on the first chapter. Page numbers sit at the bottom
center or in the upper outer corners. Outer page numbers follow the
printed page: odd pages are right-hand pages, even pages are left-hand
pages. Running headers, when enabled, appear on body pages and put the
book title on left-hand pages and the author on right-hand pages.
Blank versos and chapter or section openers omit headers and page numbers.
Dedication, content note, chapters, sections, and the table of contents
can start on a right-hand page, which inserts a blank left-hand page when
needed. The chapter
setting controls chapters, sections, and contents. The contents list shows each chapter’s
page number. **Contents tracking** defaults to **Auto**: leader dots on
black & white interiors, and pastel alternate-row bands on color
interiors. You can override that to leader dots, bands, or a blank gap.
Wrapped titles put the leaders and page number on the last line. When chapter headings are title-only, Contents numbers sit
in a right-aligned column so ``1.`` and ``10.`` share a left edge. Body text is justified with English hyphenation. Headings
are not hyphenated, and headings and centered chapter subtitles that wrap
are split into lines of similar length. Content-note and dedication pages keep blank-line
paragraphs and single line breaks. The PDF can pad to an even page count. **Scale type
for trim size** is on by default and applies only to the print PDF:
current type sizes scale with the trim, and Normal line height 1.75
becomes the trim target. Pocket uses 80% and line height 1.30. Compact
and B-Format use 85% and 1.35. Digest and A5 use 88% and 1.38. Trade
and Royal use 90% and 1.40. Custom uses the nearest named trim by
width. Dual KDP / IngramSpark margins are 0.5 in on the outside, top,
and bottom; the inside margin is the larger of 0.625 in and the KDP
gutter for the page count. The copyright page prints the holder, year,
imprint, and any ISBNs, edition, or printer line. Each ISBN row can
carry a freeform description such as Paperback or Hardcover. EPUB
package metadata keeps a stable unique identifier minted on the first
EPUB compile. That identifier is independent of the ISBN list.

Images are prepared for print (greyscale PNG, or CMYK JPEG for color
interiors). Scene figures print as blocks at the size and alignment
stored on the figure (default centered, 90% of the text width). Captions
print as written unless **Number figure captions** is on. Fonts
used in the book are embedded as TTF. External links
print in body text color with a dotted underline in both black-and-white
and color interiors. Color interiors still print manuscript font colors
outside links. **Print URL display** defaults
to **URL notes**: letter markers after the link, with the destinations
listed under a **Links** heading at the end of the chapter. The
chapter-end **Links** rule appears only when **Links** is not at the
top of the page. Authors can
switch to lowercase roman markers, collect the notes on a back-matter
**Links** page, keep the link text only, or replace the link text with
the URL. When notes collect on the back-matter **Links** page, **QR
codes on Links page** can add a 20 mm code on the outer edge of each
destination: right on a recto and left on a verso.
The printed URL stays as a fallback. Chapter-end notes stay a text
list. If the visible text already is the destination, no marker is
added. Footnotes sit at the bottom of the page when Footnotes placement
is **Bottom of page**, or at the end of the chapter when placement is
**End of chapter**. Chapter-end notes are not indented, and each note
stays on one page. Cross-references print the citation label and the
target page. PDF/X and illustration plates are not in this
compile yet.

Comments and placeholders
-------------------------

Comments are stripped. Closed ``<$…>`` placeholders and template variables
are expanded. Glossary placeholders can inject Story Bible glossaries when
cards are marked for inclusion.

Templates
---------

* **HTML:** editable pack under ``export/templates/book/``. Title /
  copyright / dedication / content note bodies come from binder
  **Front Matter → HTML** when that folder exists, otherwise **Default**.
* **EPUB:** chrome under ``export/templates/epub/`` (page shell, CSS, cover
  XHTML). Title / copyright / dedication / content note bodies are TipTap
  scenes under binder **Front Matter → Default**, or **Front Matter → EPUB**
  when that override folder exists.
* **Print:** title / copyright / dedication / content note bodies come
  from binder **Front Matter → Print** when that folder exists, otherwise
  **Default**.

Advanced template editing is optional; stock defaults are enough for a
first compile. Use Compile → Export → **Reset front matter templates**
to restore the Default role scenes, recopy any format overrides, and
restore the cover template after experiments.

Chapter headings
----------------

Project settings → **Chapter Template** chooses the heading used for every
chapter and table of contents entry:

* **Bare number** — ``1``
* **Chapter and number** — ``Chapter 1``
* **Chapter title** — the chapter title
* **Chapter number and title** — ``Chapter 1: title`` (default)

The same tab edits Chapter Title, Subtitle, Epigraph, and Epigraph Author
styles. Compile → **Chapter** can override the heading format for one run.

.. _help_compile_drop_caps:

Drop caps
---------

Project settings → **Chapter Template** → **Drop caps** adds a large
opening letter to chapters, and to scenes if you choose, in HTML, EPUB,
and PDF. Word documents, large print PDFs, and front and back matter never
have drop caps.

* An opening quotation mark is enlarged with its letter.
* When the opening paragraph is too short to fill the space beside the
  letter, the next paragraph continues there with its usual indent or gap.
  Anything else, such as a list, a figure, or a scene break, starts below
  the letter.
* A paragraph that opens with a number, a dash, or an image, or that is
  centered or right-aligned, has no drop cap. Neither does a chapter that
  opens with a heading or a style other than Normal.
* If the chosen font is missing, or has no such letter, the body font is
  used and Compile shows a warning.

The writing editor does not show drop caps.

After save
----------

Compiled packages are **reader-facing** artifacts. They are not a
substitute for keeping your RubyQuill project backups
(:ref:`help_backup`).
