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
(the human title, not the URL-encoded folder slug). In the desktop window,
a Save dialog asks where to put that zip.

The archive:

* Includes the **content** project directory (manuscript, config, Story Bible,
  Rights & Permissions files under ``rights/``, ``_meta/``, and so on)
* Excludes live lock files (``.rq.lock``, ``.rq.lock.req``), the machine-local
  WAL (``_wal/``), and the custom-path pointer
* Carries a ``RubyQuill-backup;`` zip comment on new backups
* Embeds recovery scripts at the archive root for offline rescue if the app
  is unavailable

Restore
-------

Choose **Restore…** and pick a ``.zip`` (or legacy ``.rquill``) archive.
Archives must contain ``rq.project_config.json``.

Restored projects land in the manuscript folder, with local project data
created beside them. Shared is turned off.

If the project slug already exists, RubyQuill asks how to proceed:

* **Overwrite** the existing project (confirm when prompted) — only the
  project **owner** may overwrite, or
* **Restore as** a new project with a new title

After a successful restore, open the project from the home screen.
Restored 0.5.x archives migrate leftover in-scene scene breaks on that
first read-write open (:ref:`help_scene_break_migration`).

The repository includes a restoreable demo backup,
``demos/Ashes of the Cinder Crown-YYYY-MM-DD.zip``. Restore it from Project
Home the same way as any other project archive.

Cloud backup (S3-compatible)
----------------------------

Optional **offsite** retention uploads the same ``RubyQuill-backup`` zip to an
S3-compatible bucket (AWS S3, Backblaze B2, MinIO server, and similar) using the
MinIO Python SDK.

**Setup (UI)**

1. Open **App Config**.
2. Check **Enable offsite backups**.
3. Open **Cloud backup settings…** — set endpoint (empty for AWS), region,
   bucket, prefix, frequency, and keep count.
4. Choose **Set credentials…** and enter access key ID + secret access key.
   RubyQuill writes an app-managed credentials file (never into a project
   folder or ``config.toml``).
5. Use **Test connection** to verify the bucket.

**Frequency**

* Default ``6h`` — while the project is open as the **lock holder**, RubyQuill
  uploads on that interval (skipping when content is unchanged).
* ``0`` or ``0s`` — **on-demand only**: no automatic timer; use **Cloud backup
  now** on the Project ribbon.

Failures are soft: a persistent red banner stays until you dismiss it or a
backup succeeds (expand **Technical details** for the raw message); editing
continues. The ribbon control is always visible for the lock holder and stays
disabled until offsite backups are enabled.

**Managed credentials file (advanced)**

The UI owns the credentials file. Power users who edit it by hand will find it
at ``$XDG_CONFIG_HOME/RubyQuill/cloud_backup.credentials.toml`` (typically
``~/.config/RubyQuill/…``), mode ``0600``::

   access_key_id = "YOUR_KEY"
   secret_access_key = "YOUR_SECRET"

An optional ``credentials_file`` path in ``config.toml`` can override the
default location; the App Config UI does not expose that path.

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
