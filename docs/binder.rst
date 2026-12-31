.. _help_binder:

Binder
======

The binder is the left pane: your manuscript outline, front and back matter,
project images, Story Bible lore, and trash. Drag manuscript items to
reorder; structural edits are saved with the rest of the project.

Tree structure
--------------

A typical manuscript tree contains:

* **Sections** — groups of chapters (folder icon); subtitle and epigraph
  (with attribution) edit in the inspector; multi-section books get a
  section opener page at compile
* **Chapters** — containers for scenes (stacked-documents icon); subtitle,
  epigraph, attribution, and header image edit in the inspector (binder
  context menu can still set/clear the header). Null header inherits the
  project **default chapter header image**
* **Scenes** — editable HTML documents you open in the editor
* **Major breaks** — structural separators between scenes (white quill
  on blue). They have no scene body; compile renders the project’s major
  break ornament (default: triple quill). Add from the binder context menu,
  or with **Insert major break** at the caret (that also splits the scene).
* **Front matter / back matter** — special scenes compiled around the
  main chapters (prefaces, afterwords, and similar binder material).
  Front Matter also contains a fixed **Default** folder with Title,
  Copyright, Dedication, and Content Note templates. HTML, EPUB, and
  print compile use Default unless you add a format folder from the
  Front Matter context menu (**Add HTML / EPUB / Print front matter**).
  Role scenes are edited in place and are not created or deleted by you.
  Optional format folders can be removed; compile then falls back to
  Default
* **Images** — project files under ``assets/images/`` (sibling of Lore).
  **Import image** from the Images region (or its context menu). The Import
  control includes **Optimize file size** (on by default) and a progress bar
  when optimizing. If the imported filename is already in the library, choose
  **Replace** (same file; chapter headers and scene figures keep using it),
  **Keep both** (new ``_1`` copy), or **Cancel**. **Replace…** on an Images
  row or preview overwrites that file in place so headings and figures do
  not need to be reset. Click a row to select it; **drag** into the open
  scene (or use the row context menu **Insert into scene**) to place a
  figure. Double-click (or **Preview…** on the menu) opens a preview with
  insert, replace, and trash actions. **Move to Trash** (menu, preview, or
  :kbd:`Delete` / :kbd:`Backspace` when the image is selected) soft-deletes
  into binder Trash like other items. See :ref:`help_editor`.
* **Rights & Permissions** — license and permission records kept under
  ``rights/``: font EULAs and receipts, commissioned-art agreements,
  quotation or epigraph permissions, and the emails or screenshots that
  back them up. Use **Add file…** in the region (or its context menu);
  accepted types are PDF, PNG/JPG/WebP/GIF/HEIC, TXT/MD/RTF, DOC/DOCX/ODT,
  EML/MSG, ZIP, and HTML/HTM/XHTML, up to 50 MB each. An HTML page is
  stored as a zip of that file (``license.html`` becomes ``license.zip``)
  so it is not opened in the browser; unzip it to read the original. A
  saved page that came with a folder of images should be zipped together
  and imported as that zip. A newly imported file opens its details so you
  can add a short **note** (what it covers, who granted it, and where it
  applies).
  Double-click a row (or **Edit note…**) to change the note;
  **Open** shows PDFs, images, and text in a new tab, and other types
  save a copy. **Save** writes a copy; in the desktop window a Save dialog
  asks where to put it. Files you copy into the ``rights/`` folder by hand
  also appear,
  except HTML pages, which are kept only when imported through the app.
  These files are **storage only**: RubyQuill does not read or verify them,
  and compile never includes them in any export. They are part of project
  backups and Restore Points.
* **Lore** — Characters, Locations, and Lore cards (Story Bible)

Select a scene to load it in the editor. Selecting a section or chapter
shows a quiet center placeholder and opens folder metadata in the
inspector (scene editing resumes when you pick a scene). The chapter
placeholder points at **Chapter Edit** (:ref:`help_chapter_edit`): header
**Chapter** icon, or binder **Edit Chapter**. In Chapter Edit, clicking a
chapter opens that chapter’s stitch; the inspector keeps **Scene** (caret)
and adds a **Chapter** tab for that folder’s metadata.

When **Compile** is open, checkboxes appear on binder rows so you can
include or exclude sections, chapters, scenes, and matter for that run.
Everything starts selected. See :ref:`help_compile`.

Creating and organizing
-----------------------

Use the binder context menus and toolbar actions to:

* Add sections, chapters, scenes, and major breaks
* Rename items
* Drag-and-drop to reorder siblings or move scenes/breaks between chapters
* Soft-delete items into **Trash** (restorable until permanently removed)
* **Edit Chapter** on a manuscript chapter (opens :ref:`help_chapter_edit`)
* **Combine with Next Scene** (adjacent scenes only) and **Split at Caret**
  (open scene with a non-empty caret split). These create new scene ids and
  park the old scene(s) in a lineage record (not Trash). Ctrl+Z undoes the
  combine or split when the editor has nothing left to undo; Ctrl+Shift+Z
  redoes it until you edit the restored text. Chapter Edit is the usual
  surface for splitting and merging scenes inside one chapter.

Trash
-----

Deleted binder items (scenes, breaks, lore cards, project images, and
Rights & Permissions files, with their notes) move
to trash rather than disappearing immediately. Labels show a friendly
deleted time (today ``HH:mm``, recent weekday + time, else month/day) so
same-titled items are distinguishable. Groups and items are ordered with the
most recently deleted first.

Click a **trashed scene** to open it **read-only** in the center editor
(with a Trash banner and **Restore**). Restore from the context menu or
banner when you change your mind; **Empty Trash…** permanently removes those
on-disk files (including trashed image and rights files).

Project settings entry
----------------------

Open **project settings** from the binder gear (or from the Home toolbar
paintbrush → Styles). Settings cover author metadata, export imprint,
named styles, fonts, emoji, footnotes, and substitutions —
see :ref:`help_settings`.
