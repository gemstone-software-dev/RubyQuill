.. _help_install:

Install
=======

This page is for running RubyQuill as a writer. For building from source,
contributing, or local Vite/uvicorn development, see ``INSTALL.md`` in the
repository (developer guide).

Recommended: Windows installer
------------------------------

Download the installer from the GitHub Release for the version you want.
A stable release uses ``RubyQuill-Setup.exe``. A pre-release puts the
version in the filename.

This **0.9.0a1** pre-release:

* Release page: `v0.9.0a1 <https://github.com/gemstone-software-dev/RubyQuill/releases/tag/v0.9.0a1>`_
* Installer: `RubyQuill-0.9.0a1-Setup.exe <https://github.com/gemstone-software-dev/RubyQuill/releases/download/v0.9.0a1/RubyQuill-0.9.0a1-Setup.exe>`_
* One-folder zip: `RubyQuill-0.9.0a1-windows.zip <https://github.com/gemstone-software-dev/RubyQuill/releases/download/v0.9.0a1/RubyQuill-0.9.0a1-windows.zip>`_
* Manual: `RubyQuill-0.9.0a1-docs.zip <https://github.com/gemstone-software-dev/RubyQuill/releases/download/v0.9.0a1/RubyQuill-0.9.0a1-docs.zip>`_
* Checksums: `SHA256SUM.txt <https://github.com/gemstone-software-dev/RubyQuill/releases/download/v0.9.0a1/SHA256SUM.txt>`_

Those files appear after the GitHub Release is published.

On Windows, run that installer. It is per-user and does
not need administrator rights. It puts the program under
``%LOCALAPPDATA%\Programs\RubyQuill`` and adds a Start Menu shortcut.

Windows 11 already includes the Microsoft Edge WebView2 Runtime. On Windows
10, setup installs that runtime if it is missing; that step needs an
internet connection.

This build is unsigned. Windows SmartScreen may show **Windows protected
your PC**. Choose **More info**, then **Run anyway**, only if you trust the
download.

Check the download against ``SHA256SUM.txt`` from the same GitHub Release.
On Windows, hash the installer file you downloaded:

.. code-block:: bat

   CertUtil -hashfile RubyQuill-0.9.0a1-Setup.exe SHA256

Use ``RubyQuill-Setup.exe`` instead when that is the stable filename you
downloaded.

The hash should match the installer line in ``SHA256SUM.txt``.
The same file also lists the one-folder zip (``RubyQuill-windows.zip``, or
``RubyQuill-<version>-windows.zip`` on a pre-release) for people who do not
want the installer, and the versioned manual zip
``RubyQuill-<version>-docs.zip``.

Uninstalling RubyQuill removes the program files. Manuscripts under
``Documents\RubyQuill`` and other user data stay in place.

Container: prebuilt image
-------------------------

Examples below use **Docker**. **Podman** works the same way — substitute
``podman`` for ``docker`` if that is what you use.

Images are published to ``ghcr.io/gemstone-software-dev/rubyquill``:

=======  ========================================================
Tag      When
=======  ========================================================
latest   Stable GitHub release
devel    Pre-release
edge     CI preflight (or standalone container-edge)
=======  ========================================================

Bind the published port to **localhost only**
(``-p 127.0.0.1:8000:8000``). Volume ``:Z`` labels are for SELinux hosts
(harmless elsewhere).

.. code-block:: bash

   docker pull ghcr.io/gemstone-software-dev/rubyquill:latest
   docker run --rm -p 127.0.0.1:8000:8000 \
     -v rubyquill-data:/data:Z \
     ghcr.io/gemstone-software-dev/rubyquill:latest

* App: http://127.0.0.1:8000
* User manual: http://127.0.0.1:8000/help/
* Persist ``/data`` for projects (``$XDG_DATA_HOME``), config
  (``$XDG_CONFIG_HOME``), and the derived-font cache
  (``$XDG_CACHE_HOME=/data/cache``)

Cloud / Dropbox folder (optional)
---------------------------------

Manuscripts on a cloud-synced host folder need a **second** volume so that
path is visible inside the container. Example mounting a Dropbox tree at
``/shared``:

.. code-block:: bash

   docker run --rm -p 127.0.0.1:8000:8000 \
     -v rubyquill-data:/data:Z \
     -v "$HOME/Dropbox/RubyQuill:/shared:Z" \
     ghcr.io/gemstone-software-dev/rubyquill:latest

Then create or **Link** a project whose manuscript folder is under
``/shared/…``. **Shared** turns on automatically when that path is inside
a detected sync root; otherwise enable it in Project Settings → General.
The ``/data`` volume is still required: crash protection and local git
stay under the default projects directory even when the manuscript lives
on ``/shared``. Full walkthrough:
:ref:`help_cloud_shared`.

Omit the ``/shared`` mount if you are not using a host cloud folder.

After first launch
------------------

1. Open the app and set **User name** / **Machine name** under **App Config**
   (:ref:`help_app_settings`).
2. Create a project, or link an existing folder on a cloud volume.
3. See :ref:`help_getting_started` for the home screen and IDE layout.

Opening to the local network (Here Be Dragons)
----------------------------------------------

.. warning::

   Publishing the port on all interfaces
   (``-p 8000:8000``) exposes RubyQuill to every machine that can reach
   yours on the LAN. There is no authentication wall in front of your
   manuscripts. **If you don't know why this is dangerous to your
   manuscript, just don't.**

Prefer the localhost bind above unless you deliberately understand the
risk. The hazardous form looks like:

.. code-block:: bash

   docker run --rm -p 8000:8000 \
     -v rubyquill-data:/data:Z \
     -v "$HOME/Dropbox/RubyQuill:/shared:Z" \
     ghcr.io/gemstone-software-dev/rubyquill:latest

Building the image yourself (optional)
--------------------------------------

If you prefer to build locally instead of pulling from GHCR:

.. code-block:: bash

   docker build -t rubyquill -f Containerfile .
   docker run --rm -p 127.0.0.1:8000:8000 \
     -v rubyquill-data:/data:Z \
     rubyquill

From-source and contributor setup remains in repository ``INSTALL.md``.
