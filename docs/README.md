# RubyQuill user manual (Sphinx)

End-user HTML manual built with [Sphinx](https://www.sphinx-doc.org/) and
[Furo](https://pradyunsg.me/furo/). Generated output is gitignored
(`docs/_build/`). In the container image the build is copied to
`/app/static/help` and served at **`/help/`**.

End-user install and app settings live in this tree (`install.rst`,
`app_settings.rst`). Public site: [docs.rubyquill.org](https://docs.rubyquill.org).
From-source / contributor setup stays in repository `INSTALL.md` and
`doc/devs/`.

## Local build

Requires **Python 3.12+** (Sphinx 8).

```bash
cd docs
make venv                   # creates .venv + installs requirements (Python 3.12+)
make html                   # → _build/html/index.html
```

Override the interpreter with `make venv PYTHON=python3.13` if needed.
Activate with `source .venv/bin/activate` only if you want an interactive shell.

Live reload while editing:

```bash
make livehtml
```

Open `_build/html/index.html` in a browser, or serve the folder with any
static file server.

With the backend running (Vite proxies `/help`), a successful `make html`
also makes the manual available at http://127.0.0.1:5173/help/ — the API
serves `docs/_build/html` in local/API-only mode, or `/app/static/help` in
the container. Override with `RUBYQUILL_HELP_DIR` if needed.

Do **not** install these requirements into the backend venv.
