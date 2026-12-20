.. _help_compile:

Compile and export
==================

Compile builds a downloadable **HTML site zip**, **EPUB 3** book, and/or
print interior **PDF** from the current manuscript using the **book**
profile. DOCX is planned but not enabled yet. HTML and EPUB keep clickable
links. Print PDF spells out external web, mail, phone, and SMS destinations
after the link text so a paper reader can still see them.

Open Compile
------------

From the Project ribbon, choose **Compile**.

* Check **HTML site zip**, **EPUB**, and/or **Print PDF**. Default runs
  keep HTML and EPUB; Print PDF is opt-in.
* While the dialog is open, the binder shows **include checkboxes** on
  sections, chapters, scenes, and front/back matter. Everything starts
  selected; uncheck items to omit them from this run.
* **Compile options…** prefills fields from project Export settings
  (title, content note, dedication, copyright, imprint, cover/logo paths).
  Edits here apply to **this compile only** and are not written back to
  project settings unless you save them under Export.
* **Reset EPUB front matter templates** restores the binder EPUB role
  scenes under Front Matter → EPUB (and the cover template) from stock
  (after confirm).

Start the job; progress updates until it finishes, then download the
artifact. One target downloads that file (HTML zip, ``.epub``, or
``.pdf``); mixed targets download a wrapper zip.

What the HTML zip contains
--------------------------

* A generated ``index.html`` (title, author, content note, front matter,
  table of contents, copyright/imprint)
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
  **Front Matter → EPUB** role scenes (Export fields fill ``<$…>``
  placeholders; empty dedication/content note omit those pages)
* Freeform binder front-matter scenes under Front Matter (one document each;
  HTML compile uses these too, and ignores the EPUB folder)
* Table of contents (``nav.xhtml``)
* Chapters, then back-matter scenes

Fonts and images used in the book are embedded. Scene figures compile at the
size and alignment stored on the figure (default centered, 90% of the text
width). EPUB paints each used emoji cluster as a 1em SVG; the image alt text
is the cluster. HTML export can subset color emoji when configured. Text
color CSS in EPUB follows the **Include font colors in docx / epub** Export
setting (HTML always includes color CSS).

Open the ``.epub`` in an e-reader or library app (Apple Books, Calibre,
Thorium, Kindle after conversion, and similar).

What the print PDF contains
---------------------------

Print PDF is a first interior for dual KDP / IngramSpark upload. It uses
the project **trim size**, **interior bleed**, and **interior color**
settings. Pages follow a print spine: title, copyright/imprint when
present, dedication and content note when present, binder front matter,
table of contents, chapters, and back matter. The cover wrap is a
separate file.

Images are prepared for print (greyscale PNG, or CMYK JPEG for color
interiors). Fonts used in the book are embedded as TTF. External links
print the destination in angle brackets after the link text unless the
text already is that destination. Footnotes sit at the bottom of the
page by default, or at the end of the chapter when Project settings →
Footnotes is set that way. Page numbers appear at the bottom of the page. Running headers,
PDF/X, and illustration plates are not in this compile yet.

Comments and placeholders
-------------------------

Comments are stripped. Closed ``<$…>`` placeholders and template variables
are expanded. Glossary placeholders can inject Story Bible glossaries when
cards are marked for inclusion.

Templates
---------

* **HTML:** editable pack under ``export/templates/book/``
* **EPUB:** chrome under ``export/templates/epub/`` (page shell, CSS, cover
  XHTML). Title / copyright / dedication / content note bodies are TipTap
  scenes under binder **Front Matter → EPUB**.

Advanced template editing is optional; stock defaults are enough for a
first compile. Use Compile options → **Reset EPUB front matter templates**
to restore the EPUB role scenes (and cover template) after experiments.

After download
--------------

Compiled packages are **reader-facing** artifacts. They are not a
substitute for keeping your RubyQuill project backups
(:ref:`help_backup`).
