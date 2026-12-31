.. _help_troubleshooting:

Troubleshooting
===============

User-facing fixes for common problems while running the app. For the Windows
installer, container install, and cloud volume mounts, see :ref:`help_install`.
From-source / developer troubleshooting is in repository ``INSTALL.md``.

===============================  ===========================================
Symptom                          What to try
===============================  ===========================================
API / network errors in the UI   Confirm the backend is running and healthy
                                 (``/api/health``). Restart uvicorn if needed.
Blank UI in the container        Rebuild the image; confirm static assets
                                 exist. Open ``/help/`` to verify the manual
                                 was baked in.
SmartScreen on the installer     This build is unsigned. If you trust the
                                 download, choose **More info**, then
                                 **Run anyway**. Check ``SHA256SUM.txt``.
WebView2 missing                 Setup installs the runtime when needed.
                                 That step needs the internet. See
                                 :ref:`help_install`.
Stuck read-only (ordinary)       Use **Force Acquire Lock**, wait for a stale
                                 lock, or ensure no other tab is writing.
                                 See :ref:`help_sessions`.
Stuck read-only (Shared)         Use **Request Edit Lock**. If the other
                                 machine does not answer, verify cloud sync,
                                 then use the sync-warning **Take Over Lock**
                                 only when you are sure. See
                                 :ref:`help_cloud_shared`.
Lock request times out           Other computer asleep, or cloud client
                                 paused/disconnected. Resume sync; retry
                                 yield from the holder if possible.
Revision history conflict        After a force takeover or divergent edits,
                                 use **Revision Compare**. See
                                 :ref:`help_restore_points`.
Spellcheck empty or errors       Reinstall backend dependencies so ``spylls``
                                 is present; confirm API reachability.
Proper names flagged             Add a Story Bible card (name/aliases) or
                                 **Add to Dictionary**. See
                                 :ref:`help_spellcheck`.
Compile fails                    Check the compile dialog error text; fix
                                 template/metadata issues and retry.
                                 See :ref:`help_compile`.
Invalid ISBN checksum            Correct the ISBN-10 or ISBN-13 check digit
                                 on save or compile. See
                                 :ref:`help_settings_export`.
Print PDF compile fails          Read the compile error. Confirm trim and
                                 print settings, then retry Print PDF.
                                 See :ref:`help_compile`.
Backup/restore conflict          Choose overwrite vs restore-as when the slug
                                 already exists. Overwrite requires owner.
                                 See :ref:`help_backup`.
Cloud backup banner / soft fail  Persistent red banner until you dismiss it or
                                 a backup succeeds; expand **Technical details**
                                 for the raw message. Check endpoint, bucket,
                                 **Set credentials…**, and **Test connection**
                                 under Cloud backup settings. See
                                 :ref:`help_backup`.
Cloud backup button disabled     Enable **Enable offsite backups** in App
                                 Config, then save. Frequency ``0`` is
                                 on-demand only (button works; no timer).
Image import stuck optimizing    Wait for the progress bar; uncheck
                                 **Optimize file size** and import again
                                 to store bytes unchanged. See
                                 :ref:`help_editor`.
Chapter Edit still open          A previous Chapter Edit session is still
                                 active. **Save & Exit** writes the stitch
                                 back; **Discard** drops it. See
                                 :ref:`help_chapter_edit`.
Scenes split on first open       A 0.5.x project migrated leftover in-scene
                                 minor/major breaks. Use the Restore Point
                                 from that open, or restore a backup. See
                                 :ref:`help_scene_break_migration`.
Unexpected project location      Check **Manuscript folder** and **Local
                                 project data** in App Config, or
                                 ``manuscripts_dir`` / ``projects_dir`` in
                                 ``config.toml`` (:ref:`help_app_settings`).
                                 WAL and git stay in local project data —
                                 see :ref:`help_cloud_shared`.
Shared stayed off                Shared turns on automatically only for
                                 detected sync folders. Enable it in General
                                 settings for Syncthing, a network share, or
                                 another folder the detector misses.
===============================  ===========================================

Still stuck?
------------

* Confirm the desktop app, container, or backend is reachable and ``/help/``
  loads (:ref:`help_install`).
* Check the terminal or container output for warnings and errors. For more
  detail, set ``log_level = "debug"`` in ``config.toml`` and restart
  (:ref:`help_app_settings`).
* Developer-oriented design notes and from-source troubleshooting live under
  ``INSTALL.md`` / ``doc/devs/`` in the repository (not required for normal
  writing).
