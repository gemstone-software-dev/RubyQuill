.. _help_editor:

Editor
======

The center pane is a WYSIWYG rich-text canvas (TipTap). Scenes are stored as
clean HTML on disk — not Markdown. The toolbar sits above the page; a bubble
menu appears when you select text. The header **Scene** and **Chapter**
icons switch between one scene and manuscript **Chapter Edit**
(:ref:`help_chapter_edit`).

Toolbar tabs
------------

The fixed toolbar uses tabs:

**Project**
  New, Open, Close, Save, Backup, Cloud backup now, Restore, Compile,
  Revision Compare, Rename, Delete. **Cloud backup now** is always shown while
  you hold the edit lock; it stays disabled until **Enable offsite backups** is
  on in App Config (:ref:`help_backup`).
  **Save** and **Close** create a :ref:`Restore Point <help_restore_points>` (and Close
  releases the write lock). Opening another project closes the current one
  the same way. Compile opens the compile dialog (:ref:`help_compile`).
  Backup, archive restore, and offsite cloud backup are covered in
  :ref:`help_backup`.
  Revision Compare is described below.

**Home**
  Paragraph and character style pickers, paintbrush (opens Styles in project
  settings), inline marks (bold, italic, underline, and related), alignment,
  indent, and blockquote. **Typewriter** is a paragraph style for
  monospaced blocks; **Code** is a character style. Smart quotes and
  substitutions stay off inside those styles.

**Lists**
  Unordered and ordered list galleries, nest/unnest, restart or continue
  numbering.

**Table**
  Add table, set header, and delete table; then row commands, column
  commands, and merge/split cells, with separators between those groups.

**Insert**
  Scene break (splits the scene, or inserts a minor divider in Chapter Edit),
  major break (same split plus a binder major-break leaf, or a major divider
  in Chapter Edit), page break (stays in the scene as a dashed line; compile
  starts the following text on a new page), footnote, link, cross-reference,
  anchor, comment, image, and heading shortcuts. The binder context menu can
  still add a major break without splitting text (see :ref:`help_binder`).

.. _help_chapter_edit:

Chapter Edit
------------

**Chapter Edit** (Scrivenings) opens one manuscript chapter as a continuous
document. Scene files stay on disk until you write back. Front matter, back
matter, and sections stay single-scene.

**Open Chapter Edit**

* Header **Chapter** icon, with a manuscript scene or chapter already open
* Binder chapter context menu → **Edit Chapter**
* While Chapter Edit is already open, click another manuscript chapter in
  the binder

Entering records a Restore Point, then stitches the chapter’s scenes and
binder major-break leaves. Dividers between scenes show the minor or major
break. Footnotes appear in one chapter-end drawer.

**While the stitch is open**

* **Insert → Scene break** inserts a minor divider (write-back splits the
  scene). **Insert → Major break** inserts a major divider (write-back
  splits and places a binder major-break leaf). **Insert → Page break**
  stays inside the current scene
* The inspector tabs are **Scene**, **Chapter**, and **Story Bible**.
  **Scene** follows the caret. **Chapter** edits that folder’s title,
  subtitle, epigraph, and header image
* Idle and periodic flushes checkpoint the stitch buffer. Scene HTML on
  disk is unchanged until write-back
* If the app or browser closes while Chapter Edit is open, the next
  read-write open of that project returns to the stitch and replays
  unsaved chapter keystrokes

**Write back or discard**

* **Save & Exit** writes the stitch back to the binder and leaves Chapter
  Edit. If dividers were added or removed, RubyQuill asks you to confirm
  the scene splits or merges
* **Save** (toolbar or :kbd:`Ctrl+S` / :kbd:`Cmd+S`) also writes back,
  then records a Restore Point
* **Close**, **Compile**, **Backup**, **Revision Compare**, and switching
  to the header **Scene** icon write back the same way
* **Discard** drops the stitch. Scene files stay as they were when you
  entered Chapter Edit

Write-back keeps a scene id when that scene’s boundaries did not change.
A split, merge, or mixed rewrite creates new scene ids and parks the old
scenes in lineage (not Trash). A scene cannot be written back empty.

Selecting a chapter in the binder while **not** in Chapter Edit still
opens the exclusive **Chapter** inspector and a quiet center placeholder.

.. _help_cross_references:

Cross-references
----------------

**Insert → Cross-ref** (or right-click **Insert Cross-reference**) cites a
chapter, scene, or named anchor. The pill shows the current label
(“Chapter 3”, the scene title, or the anchor name) and stays tied to that
target if you rename or reorder. Click the pill to jump there.

A reference to a scene that was later split follows the first new scene
(the text before the caret). Combine points both old scenes at the new one.
Undo of that structure points the citation back the other way.

**Insert → Anchor** drops a named marker at the caret. The name is unique in
the project and uses letters, numbers, ``_``, or ``-``. Anchors in the open
scene are listed in the inspector. HTML and EPUB compile turn citations
into links. Print PDF prints the citation label followed by the target
page (``Chapter 3, page 12``). Front-matter targets use roman numerals
when front-matter page numbers are roman. A missing target keeps its
last label and is reported with the compile warnings.

.. _help_links:

Links
-----

**Insert → Link** (or right-click **Insert Link…**, the selection bubble
**Link** control, or :kbd:`Ctrl+K` / :kbd:`Cmd+K`) opens a dialog for an
external destination. Select text first to wrap that wording, or leave the
caret empty and type both the display text and the URL.

Allowed destinations are ``http``, ``https``, ``mailto``, ``tel``, and
``sms``. A bare host such as ``example.com`` becomes ``https://example.com``.
A bare email becomes a ``mailto:`` link.

Place the caret in a link and choose **Edit Link…** (the same Insert
control) to change the URL or display text. **Unlink** in the dialog, or
right-click **Remove Link**, drops the destination and keeps the words.
Click places the caret in the link. :kbd:`Ctrl+click` / :kbd:`Cmd+click`
opens the destination.

Pasting HTML that already contains a link, pasting a URL onto a selection,
or typing a URL and then a space still creates a link. Use
:ref:`help_cross_references` for chapter, scene, and anchor citations.

.. _help_restore_points:

Restore Points and Revision Compare
-----------------------------------

While you write, RubyQuill continuously protects your work (keystroke journal
and periodic HTML flushes). Those durability writes are **not** the same as
**Restore Points** — the intentional revision markers you use to ask “what
changed?” and to roll a scene back.

**When Restore Points are created**

* **Save** (toolbar or :kbd:`Ctrl+S` / :kbd:`Cmd+S`)
* **Close** (including leaving the project to open or create another)
* Entering **Chapter Edit**, and writing Chapter Edit back to the binder
* The first read-write open that migrates leftover in-scene scene breaks
  (:ref:`help_scene_break_migration`)
* Entering **Revision Compare** (a tip point is created first so compare has
  a stable “now”)
* After **Restore scene to base** from the compare bar

Each point records who created it and when. Times are stored in UTC and shown
in your local timezone in the UI.

**Revision Compare**

1. Open a scene, then choose **Revision Compare** on the Project ribbon
   (history icon).
2. RubyQuill creates a tip Restore Point, then compares the open scene to an
   earlier point (pick another base from the bar if you like).
3. Differences appear in the canvas:

   * **Removed** text — red with strikethrough
   * **Added** text — green with a wavy underline
   * A replacement is one linked change: click either half to revert both

4. **Restore scene to base** replaces the live scene with the selected older
   snapshot (and records a new Restore Point).
5. **Done** leaves compare mode. Your tip document (including any one-click
   reverts you already applied) stays in the editor; use Save if you want
   another named boundary.

Compare is **scene-scoped** in this release (the scene you have open). It does
not roll back the whole binder or project layout. Diff marks are display-only;
they are never written into the scene HTML on disk.

.. _help_styles_in_editor:

Named styles and color
----------------------

Paragraph and character styles come from the project’s style set
(:ref:`help_settings_styles`). Pick a style from the Home tab rather than
hand-tuning fonts for every paragraph.

Ad-hoc text color uses named theme tokens (red, green, blue, …) or a custom
hex color. Colors adapt to light and dark editor pages; compile emits a
print-oriented palette for HTML export.

Fonts
-----

Style faces are limited to **bundled core fonts** plus any **project fonts**
you add under Fonts settings. Core families include Source Serif 4, Libre
Baskerville, EB Garamond, Crimson Pro, Literata, Source Sans 3, IBM Plex
Sans, Open Sans, Atkinson Hyperlegible Next, Source Code Pro, IBM Plex
Mono, Courier Prime, and Atkinson Hyperlegible Mono. Each
manuscript family ships roman and italic masters, so a style with **Italic**
checked uses a true italic face in the editor and in print. Variable
families expose the family's weight axis.
Operating-system fonts are not listed in the style picker: many system faces
have restricted licenses that make them a poor fit for published
manuscripts. Project fonts usually come from Google Fonts (OFL, Apache-2.0,
or UFL). You may also import a face after acknowledging redistribution rights;
compile warns when an imported or unknown-license family is used. Default
Normal style uses Source Serif 4.

Emoji rendering (mono vs color, export preference) is configured under
:ref:`help_settings_emoji`. HTML compile can subset color emoji; EPUB
paints each used cluster as a 1em SVG whose alt text is the cluster.

.. _help_footnotes:

Footnotes
---------

Insert a footnote from the Insert tab. Markers appear inline; note bodies
live at the end of the scene as rich text. Marker style
(``ordinal``, ``symbol``, or ``id``) and placement preference are project
settings — see :ref:`help_settings_footnotes`. DOCX compile writes Word
footnotes. Citing the same note again in that file uses a ``NOTEREF``
cross-reference so Word keeps a single note.

Comments
--------

Select text in the scene, then use **Insert → Comment** (or right-click
**Mark as Comment**) and enter a note. Highlighted text shows a yellow mark;
hover it to read the note. Place the caret in a comment (or select any part of
it) and choose **Remove Comment** to delete that annotation. Comments are
stored beside each scene as ``<scene_id>.annotations/`` files (not in scene
HTML) and do not appear in compile output (HTML zip, DOCX, EPUB, or print PDF).

Images
------

**Insert → Image** opens the asset picker for files under the project’s
``assets/images/`` library. Chapter header images and Export cover/logo
pickers use the same library. The binder **Images** folder lists those
assets. To place one in the open scene: **drag** it onto the editor (drop
position) or use the binder row context menu **Insert into scene** (caret).
A single click only selects the asset; double-click opens a preview where
you can insert, replace, or move the file to trash. **Replace…** overwrites
the library file and leaves chapter header images and scene figures pointed
at the same name. Soft-deleted images appear under binder **Trash** and can
be restored. See :ref:`help_binder`.

Inserted figures default to centered at 90% of the text width. Double-click
the image, or right-click it and choose **Image properties…**, to change
size, alignment (left, center, or right), and alt text. The caption stays
editable under the image. HTML, EPUB, Word, and print PDF compile keep those
figure settings. **Number figure captions** in Export settings can prefix
those captions with ``Figure 1:``, ``Figure 2:``, and so on; the manuscript
caption stays the author’s text. Chapter header images still span the
chapter opener width.

When you import, **Optimize file size** is checked by default (remembered
for the browser session). Leave it on to shrink PNGs and suitable flat
art; uncheck it to store the file exactly as chosen. If that filename is
already in the library, you can replace the existing file or keep both.
While optimizing, a progress bar shows status (and a size summary when the
file got smaller).
Masters stay in color in the editor and in EPUB compile. Print PDF
compile converts those masters to greyscale PNG or CMYK JPEG in the job
workdir and leaves the library files unchanged.

.. note::
   :collapsible: closed

   **What “Optimize file size” does**

   * **Off** — the file is saved as imported (no decode or recompress).
   * **On** — RubyQuill may losslessly recompress PNGs and, for
     flat or cartoon-like images (including many AI JPEGs), try an indexed
     PNG when a quality check says the picture would not change much.
     Soft photos usually stay JPEG. A recompressed PNG keeps its color
     profile and resolution but not embedded text notes.
   * SVG and GIF imports are not run through this pipeline.

Scene metadata and summary
--------------------------

With a scene open, the inspector **Scene** panel has **Meta** (status, POV,
setting, notes, and related fields) and **Summary** (freeform synopsis text
stored on the scene sidecar). Neither appears in compile output.

In manuscript **Chapter Edit**, the inspector tabs are **Scene**, **Chapter**,
and **Story Bible**. See :ref:`help_chapter_edit`.

Live metrics
------------

The inspector reports word and page estimates for the open scene, its
chapter, and the manuscript (front/back matter excluded from manuscript
totals). Session deltas are measured from when you opened the project.
A rough token estimate is shown for the open scene.
