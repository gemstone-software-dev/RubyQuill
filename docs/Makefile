# Minimal Sphinx makefile for the RubyQuill user manual.

SPHINXOPTS    ?=
SOURCEDIR     = .
BUILDDIR      = _build
VENV          = .venv
PYTHON        ?= python3.12

# Prefer the local docs venv when present.
ifeq ($(wildcard $(VENV)/bin/sphinx-build),)
SPHINXBUILD   ?= sphinx-build
AUTOBUILD     ?= sphinx-autobuild
else
SPHINXBUILD   ?= $(VENV)/bin/sphinx-build
AUTOBUILD     ?= $(VENV)/bin/sphinx-autobuild
endif

.PHONY: help venv html clean livehtml

help:
	@echo "targets: venv html livehtml clean"
	@$(SPHINXBUILD) -M help "$(SOURCEDIR)" "$(BUILDDIR)" $(SPHINXOPTS) 2>/dev/null || true

venv:
	$(PYTHON) -m venv "$(VENV)"
	"$(VENV)/bin/pip" install -U pip
	"$(VENV)/bin/pip" install -r requirements.txt

html: $(VENV)/bin/sphinx-build
	@$(SPHINXBUILD) -b html "$(SOURCEDIR)" "$(BUILDDIR)/html" $(SPHINXOPTS)

clean:
	rm -rf "$(BUILDDIR)"

livehtml: $(VENV)/bin/sphinx-autobuild
	$(AUTOBUILD) "$(SOURCEDIR)" "$(BUILDDIR)/html" $(SPHINXOPTS)

$(VENV)/bin/sphinx-build $(VENV)/bin/sphinx-autobuild:
	@echo "Docs venv missing or incomplete. Run: make venv"
	@exit 1
