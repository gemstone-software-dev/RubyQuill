.. _help_backup:

Backup and restore
==================

Projects live as ordinary folders on disk. Backup packages that folder into
a zip you can archive or move between machines.

This page is about **project archive** backup/restore. For comparing or
rolling back a scene to an earlier Save/Close marker inside an open project,
see :ref:`help_restore_points` (Revision Compare). For keeping a live project
in a cloud folder across computers, see :ref:`help_cloud_shared` (link the
folder rather than relying only on zip backup).

Backup
------

From the Project ribbon (or home-screen project actions), choose **Backup**.
RubyQuill downloads a zip named like ``{project title}-YYYY-MM-DD.zip``
(the human title, not the URL-encoded folder slug).

The archive:

* Includes the **content** project directory (manuscript, config, Story Bible,
  ``_meta/``, and so on)
* Excludes live lock files (``.rq.lock``, ``.rq.lock.req``), the machine-local
  WAL (``_wal/``), and the custom-path pointer
* Carries a ``RubyQuill-backup;`` zip comment on new backups
* Embeds recovery scripts at the archive root for offline rescue if the app
  is unavailable

Restore
-------

Choose **Restore…** and pick a ``.zip`` (or legacy ``.rquill``) archive.
Archives must contain ``rq.project_config.json``.

Restored projects land as **local** projects under your projects directory
(Shared is turned off; re-link a custom path afterward if you need cloud
handoff again).

If the project slug already exists, RubyQuill asks how to proceed:

* **Overwrite** the existing project (confirm when prompted) — only the
  project **owner** may overwrite, or
* **Restore as** a new project with a new title

After a successful restore, open the project from the home screen.

Cloud backup (S3-compatible)
----------------------------

Optional **offsite** retention uploads the same ``RubyQuill-backup`` zip to an
S3-compatible bucket (AWS S3, Backblaze B2, MinIO server, and similar) using the
MinIO Python SDK.

Configure under **App Config → Cloud backup**, or the ``[cloud_backup]`` table
in ``config.toml``. Access keys live in a separate credentials file pointed to
by ``credentials_file`` (never inside a project folder).

While a project is open as the **lock holder**, RubyQuill uploads on the
configured ``frequency`` (default ``6h``), keeps the newest ``keep`` objects
per project, and skips unchanged content. Failures are soft (banner notice);
editing continues. Use **Cloud backup now** on the Project ribbon to force an
upload, and **Test connection** in App Config to verify credentials.

Restore remains the local zip **Restore…** flow. Download an object from your
bucket manually if you need to recover from offsite storage.

Offline recovery
----------------

If you cannot run RubyQuill, unzip the backup and follow
``Recover_my_manuscript.txt`` inside the archive (``recover_manuscript.py`` /
``recover_manuscript.ps1``).

Those scripts are meant to do little more than **rescue your words** into
readable files. Styles, Story Bible cards, and other project structure still
exist inside the backup archive, but the recovery scripts do not reconstruct
them into an easy-to-use project. Prefer restoring through RubyQuill when you
can.
