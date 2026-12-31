.. _help_app_settings:

App settings
============

**App Config** (home screen or project header) stores machine-wide defaults in
``$XDG_CONFIG_HOME/RubyQuill/config.toml`` (fallback
``~/.config/RubyQuill/config.toml``). These settings are not per-project —
for binder/export/styles and similar, see :ref:`help_settings`.

Identity
--------

=============  =============================================================
Field          Role
=============  =============================================================
User name      Local actor id on locks, Restore Points, and revision history
Machine name   Shown in lock negotiation so you can tell which computer
               holds the write lock
=============  =============================================================

Set a distinct **machine name** on each computer when using Shared / cloud
projects (:ref:`help_cloud_shared`).

Instance ID
-----------

App Config shows a stable **Instance ID** (and the session cookie name derived
from it). Multiple RubyQuill instances on one machine use different ids so
cookies do not collide. **Regenerate** only if you intentionally want a new
cookie namespace (existing browser sessions for the old id stop matching).

.. _help_app_settings_projects_dir:

Default project dir
-------------------

**Manuscript folder** is where new manuscripts are created unless you choose a
custom path. On a desktop it defaults to ``Documents/RubyQuill``. When
``XDG_DATA_HOME`` is set, it stays under that data root.

**Local project data** (``projects_dir``) holds the path pointer, crash
protection (``_wal/``), and local revision history for every project. See
:ref:`help_cloud_shared`.

In the desktop window, **Browse** beside either folder opens a folder dialog.

Durations
---------

Flush and lock timing fields accept human durations: bare seconds, or
suffixes ``s`` / ``m`` / ``h`` / ``d`` / ``w`` / ``y`` (maximum ``1y`` =
365 days). Examples: ``45s``, ``3m``, ``12h``, ``7d``.

Values are saved back to ``config.toml`` in that same suffixed form (for
example ``wal_max_flush = "3m"``, not ``180``).

Typical knobs in App Config:

=========================  ========  =======================================
Setting                    Default   Meaning
=========================  ========  =======================================
WAL flush (non-shared)     ``30s``   How often a dirty scene is flushed to
                                     HTML on ordinary projects
Shared idle flush          ``45s``   Shared: flush after typing stops
Shared max flush           ``3m``    Shared: longest wait while continuously
                                     dirty
Lock request timeout       ``45s``   Shared: idle auto-yield countdown
Lock sync wait             ``90s``   Shared: wait before sync-warning force
=========================  ========  =======================================

Other duration keys (lock stale, git auto-commit, session cookie / store
TTL) live in ``config.toml`` with the same syntax; defaults are commented
out on first run. Change them in the file or via the config API if you need
to.

Editing ``config.toml``
-----------------------

You can edit the TOML directly while the app is stopped, or use App Config
and **Save**. Prefer the suffixed duration keys:

.. code-block:: toml

   projects_dir = "/home/you/.local/share/RubyQuill"
   manuscripts_dir = "/home/you/Documents/RubyQuill"
   # user_name = "you"
   # machine_name = "laptop"
   # lock_stale = "30m"
   # wal_max_flush = "3m"
   # lock_request_timeout = "45s"
   # keep_print_workdir = false
   # log_level = "info"
   # font_cache_max = "128m"

Legacy ``*_seconds`` integer keys are still read, then rewritten as human
duration keys on the next save.

``keep_print_workdir`` is a hidden debugging flag. Leave it commented or
``false`` so print PDF compile deletes the Typst workdir after the
downloadable PDF is written. Set it to ``true`` in ``config.toml`` to keep
``_exports/{job_id}/print/`` for retained jobs. App Config does not show
this key; **Save** preserves a hand-edited ``true``.

``log_level`` sets how much the server writes to its log (the terminal or
container output). The default ``info`` prints one startup line, then only
warnings and errors. ``debug`` adds every HTTP request and is useful when
reporting a problem; ``warning`` and ``error`` are quieter. Restart RubyQuill
after changing it. App Config does not show this key; **Save** preserves a
hand-edited value.

``font_cache_max`` caps the application-wide cache of derived embed fonts
(instanced print/DOCX TTFs and color-emoji subsets) under
``$XDG_CACHE_HOME/RubyQuill/fonts/`` (fallback ``~/.cache/RubyQuill/fonts/``).
The default is ``128m``. Use integer bytes or a size such as ``128m`` /
``1g``. Set ``0`` to disable the cache. App Config does not show this key;
**Save** preserves a hand-edited value. Change it in ``config.toml`` or via
``PUT /api/config``.

Cloud backup
------------

Optional S3-compatible offsite backups of the same project zip used by local
**Backup**. Full behavior: :ref:`help_backup`.

In App Config:

* **Enable offsite backups** — master switch for scheduled and on-demand uploads
* **Cloud backup settings…** — opens the S3 settings dialog:

  * **Endpoint** (empty for AWS; set for MinIO / B2 / custom)
  * **Region**, **Bucket**, **Key prefix**
  * **Frequency** — duration while open as lock holder (e.g. ``6h``).
    ``0`` or ``0s`` means **on-demand only** (no automatic timer)
  * **Keep count** — newest N objects retained per project
  * **Set credentials…** — access key ID + secret (password field); RubyQuill
    stores them in an app-managed file (not in ``config.toml``). Clear removes
    them. Desktop builds may use the system keychain later.
  * **Test connection** — HeadBucket probe without exposing secrets

Use **Cloud backup now** on the Project ribbon for an immediate upload. The
control is always visible while you hold the edit lock; it stays disabled until
offsite backups are enabled.

Install and data volumes (container)
------------------------------------

Where the config and default project dir land in a container, and how to
mount a Dropbox (or other cloud) folder, is covered under :ref:`help_install`.
