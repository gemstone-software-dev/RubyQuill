.. _help_install:

Install
=======

This page is for running RubyQuill as a writer. For building from source,
contributing, or local Vite/uvicorn development, see ``INSTALL.md`` in the
repository (developer guide).

Recommended: prebuilt container
-------------------------------

Images are published to ``ghcr.io/gemstone-software-dev/rubyquill``:

=======  ========================================================
Tag      When
=======  ========================================================
latest   Stable GitHub release
devel    Pre-release
edge     Manual container-edge workflow
=======  ========================================================

Pull and run (Podman or Docker):

.. code-block:: bash

   podman pull ghcr.io/gemstone-software-dev/rubyquill:latest
   podman run --rm -p 8000:8000 \
     -v rubyquill-data:/data \
     ghcr.io/gemstone-software-dev/rubyquill:latest

* App: http://127.0.0.1:8000
* User manual: http://127.0.0.1:8000/help/
* Persist ``/data`` for projects (``$XDG_DATA_HOME``) and config
  (``$XDG_CONFIG_HOME``)

Cloud / Dropbox folder (optional)
---------------------------------

Manuscripts on a cloud-synced host folder need a **second** volume so that
path is visible inside the container. Example mounting a host Dropbox tree
at ``/shared``:

.. code-block:: bash

   podman run --rm -p 8000:8000 \
     -v rubyquill-data:/data \
     -v '/mnt/dropbox:/shared' \
     ghcr.io/gemstone-software-dev/rubyquill:latest

Then create or **Link** a project with a custom path under ``/shared/…``
and enable **Shared** in Project Settings → General when you want
multi-machine handoff. The ``/data`` volume is still required: crash
protection and revision history stay under the default projects directory
even when the manuscript lives on ``/shared``. Full walkthrough:
:ref:`help_cloud_shared`.

After first launch
------------------

1. Open the app and set **User name** / **Machine name** under **App Config**
   (:ref:`help_app_settings`).
2. Create a project, or link an existing folder on a cloud volume.
3. See :ref:`help_getting_started` for the home screen and IDE layout.

Building the image yourself (optional)
--------------------------------------

If you prefer to build locally instead of pulling from GHCR:

.. code-block:: bash

   podman build -t rubyquill -f Containerfile .
   podman run --rm -p 8000:8000 -v rubyquill-data:/data rubyquill

From-source and contributor setup remains in repository ``INSTALL.md``.
