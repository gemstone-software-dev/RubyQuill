.. _help_app_settings:

App settings
============

**App Config** (home screen or project header) stores machine-wide defaults in
``$XDG_CONFIG_HOME/RubyQuill/config.toml`` (fallback
``~/.config/RubyQuill/config.toml``). These settings are not per-project —
for binder/export/styles and similar, see :ref:`help_settings`.

Identity
--------

===========  ===============================================================
Field        Role
===========  ===============================================================
User name    Local actor id on locks, Restore Points, and revision history
Machine name Shown in lock negotiation so you can tell which computer holds
             the write lock
===========  ===============================================================

Set a distinct **machine name** on each computer when using Shared / cloud
projects (:ref:`help_cloud_shared`).

.. _help_app_settings_projects_dir:

Default project dir
-------------------

**Default project dir** is where new projects are created unless you choose a
**custom / cloud folder path**. It defaults to ``$XDG_DATA_HOME/RubyQuill``
(fallback ``~/.local/share/RubyQuill/``).

Custom-path projects still use space under this directory for crash
protection (``_wal/``) and local revision history — see
:ref:`help_cloud_shared`.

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
   # user_name = "you"
   # machine_name = "laptop"
   # lock_stale = "30m"
   # wal_max_flush = "3m"
   # lock_request_timeout = "45s"

Legacy ``*_seconds`` integer keys are still read, then rewritten as human
duration keys on the next save.

Install and data volumes (container)
------------------------------------

Where the config and default project dir land in a container, and how to
mount a Dropbox (or other cloud) folder, is covered under :ref:`help_install`.
