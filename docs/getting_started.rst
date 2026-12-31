.. _help_getting_started:

Getting started
===============

This page assumes RubyQuill is already running. To install the Windows
app, the prebuilt container, or mount a cloud folder, see :ref:`help_install`.

Home screen
-----------

When you open the app you land on the **home** screen:

* Enter a title and create a **new project** (optionally store it in a
  **custom / cloud folder path**), or
* Open an existing project from the list, or
* **Link existing folder** to attach a project that already lives on disk or
  in a cloud-synced directory (typical second-computer setup), or
* Restore a backup archive (see :ref:`help_backup`). The repository ships a
  demo manuscript, ``demos/Ashes of the Cinder Crown-YYYY-MM-DD.zip``;
  restore that zip from Project Home to explore binder structure, footnotes,
  cross-references, numbered lists, Typewriter text, a major break, a
  figure and chapter header image, subtitles and epigraphs, emoji, scene
  summaries, a comment, Story Bible lore, a book subtitle, sample ISBNs,
  Print front matter, a linked back-matter page (URL notes and QR codes),
  and a DOCX manuscript contact block.

In the desktop window, **Browse** beside the new-project and link path fields
opens a folder dialog. For a new project, pick the parent folder; RubyQuill
fills in a new folder named from the title. A typed path still works.

Use **App Config** to set your **user name**, **machine name**, **default
project dir**, and related intervals (:ref:`help_app_settings`). Header icons
choose **Match system**, **Light**, or **Dark** chrome. The **Light page**
control stays in the editor header. On dark chrome it turns a cream editor
page on or off. On light chrome the page is already light, so the control
is shown greyed out and disabled.

Projects can live in a cloud-synced folder so you can move between computers
or hand off to a collaborator. Turn on **Shared** only for those projects
(Project Settings → General). RubyQuill still allows only **one active
writer at a time**. Local data under your XDG projects directory is still
used for crash protection and revision history — even when the manuscript
itself is on a cloud drive. Full walkthrough: :ref:`help_cloud_shared`.

.. _help_ide_layout:

IDE layout
----------

Once a project is open, the workspace is three panes:

=========  ========  ===============================================
Pane       Width     Role
=========  ========  ===============================================
Binder     ~22%      Manuscript tree, front/back matter, trash
Editor     ~50%      TipTap canvas for the selected scene or chapter stitch
Inspector  ~28%      Story Bible, metrics, and related tools
=========  ========  ===============================================

Collapse or expand the inspector from the toolbar, or with
:kbd:`Ctrl+\\` / :kbd:`Cmd+\\` (see :ref:`help_shortcuts`).

Typical first session
---------------------

1. Create or open a project from home (or link a cloud folder on another
   machine).
2. Select a scene in the :ref:`help_binder` (or create one). To draft a
   whole manuscript chapter at once, open :ref:`help_chapter_edit`.
3. Draft in the :ref:`help_editor`. Your work is protected continuously as
   you type; switching scenes also flushes promptly. Use **Save** when you
   want a Restore Point you can compare or return to later
   (:ref:`help_restore_points`).
4. Open the Story Bible inspector to add characters, locations, or lore
   (see :ref:`help_story_bible`). Names and aliases highlight in the
   editor.
5. When you want a reader-facing package, use **Compile** for an HTML
   site zip, DOCX, EPUB, and/or print PDF (:ref:`help_compile`). Set cover,
   dedication, imprint, and ISBNs under Project Settings → Export, and
   trim size under Print, first if you need them.
6. Close the project cleanly when you are done so the write lock is
   released, a Restore Point is recorded, and your latest work is saved.

.. _help_scene_break_migration:

Opening a 0.5.x project
-----------------------

The first **read-write** open of a project from 0.5.x promotes leftover
in-scene minor and major scene-break pills to binder scenes. RubyQuill
records a Restore Point first. Legacy ``none`` spacers stay in the scene
and are rewritten to the current spacer marker. After that open, the
project is marked migrated.

A restored backup omits that mark, so the next read-write open migrates
again. Prefer a zip backup before upgrading. See :ref:`help_backup`.

Read-only warning
-----------------

Only one browser tab holds the **write lock** for a project. A second tab
opens read-only until you take the lock or the lock goes stale.

* Ordinary projects: **Force Acquire Lock**.
* Shared custom-path projects: **Request Edit Lock** (yield / deny / sync
  warning). See :ref:`help_sessions` and :ref:`help_cloud_shared`.
