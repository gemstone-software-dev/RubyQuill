"""scripts/collect_licenses.py and the /licenses route. No network access."""

from __future__ import annotations

import hashlib
import importlib.metadata
import importlib.util
import io
import json
import sys
import tarfile
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import _mount_licenses, _resolve_licenses_dir

REPO = Path(__file__).resolve().parents[2]


def _load_script():
    spec = importlib.util.spec_from_file_location(
        "collect_licenses", REPO / "scripts" / "collect_licenses.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["collect_licenses"] = module
    spec.loader.exec_module(module)
    return module


cl = _load_script()


def _write(path: Path, content: str | bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)


def _targz(files: dict[str, str], root: str = "pkg-1.0") -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name, text in files.items():
            data = text.encode("utf-8")
            info = tarfile.TarInfo(f"{root}/{name}")
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


class Env:
    """A small repo, site-packages, node_modules, and set of downloads."""

    def __init__(self, root: Path) -> None:
        self.repo = root / "repo"
        self.site = root / "site"
        self.node_modules = root / "node_modules"
        self.npm = root / "license.json"
        self.downloads: dict[str, bytes] = {}
        self.site.mkdir(parents=True)
        fonts = self.repo / "frontend/public/fonts/core"
        for name in ("NOTICE", "OFL-1.1.txt", "Apache-2.0.txt", "UFL-1.0.txt"):
            _write(fonts / name, f"font {name}")
        _write(self.repo / "frontend/src/icons/NOTICE", "icon notice")
        _write(self.repo / "backend/app/compile/icc/NOTICE", "icc notice")
        _write(self.repo / "LICENSE", "MPL")
        _write(self.repo / "THIRD_PARTY.md", "# Third party")
        _write(self.repo / "licenses/standard/MIT.txt", "standard MIT text")
        self.manifest("")
        self.npm_package("left", "1.0.0", {"LICENSE": "left license"})

    def manifest(self, text: str) -> None:
        _write(self.repo / "licenses/manifest.toml", text)

    def dist(self, name: str, files: dict[str, str | bytes], version: str = "1.0") -> None:
        info = f"{name}-{version}.dist-info"
        files = {
            f"{info}/METADATA": f"Metadata-Version: 2.4\nName: {name}\nVersion: {version}\n"
            "License-Expression: MIT\n",
            **{k.replace("INFO", info): v for k, v in files.items()},
        }
        for path, content in files.items():
            _write(self.site / path, content)
        _write(self.site / info / "RECORD", "".join(f"{p},,\n" for p in files))

    def npm_package(self, name: str, version: str, files: dict[str, str]) -> None:
        folder = self.node_modules / name
        _write(folder / "package.json", json.dumps({"name": name, "version": version}))
        for path, content in files.items():
            _write(folder / path, content)
        listed = json.loads(self.npm.read_text()) if self.npm.is_file() else []
        listed.append({"name": name, "version": version, "identifier": "MIT"})
        self.npm.write_text(json.dumps(listed))

    def crate(self, name: str, version: str, files: dict[str, str]) -> None:
        url = f"https://static.crates.io/crates/{name}/{name}-{version}.crate"
        self.downloads[url] = _targz(files, f"{name}-{version}")

    def fetch(self, url: str, sha256: str | None = None) -> bytes:
        if url not in self.downloads:
            raise cl.CollectError(f"{url}: not available")
        return self.downloads[url]

    def collect(self):
        return cl.collect(
            repo=self.repo,
            npm=self.npm,
            node_modules=self.node_modules,
            fetch=self.fetch,
            dists=list(importlib.metadata.distributions(path=[str(self.site)])),
        )


@pytest.fixture
def env(tmp_path: Path) -> Env:
    return Env(tmp_path)


def _entry(result, name: str):
    return next(e for e in result.entries if e.name == name)


def _sbom(*crates: tuple[str, str, str]) -> str:
    return json.dumps(
        {
            "components": [
                {
                    "name": name,
                    "version": version,
                    "purl": f"pkg:cargo/{name}@{version}",
                    "author": "A. Author",
                    "licenses": [{"expression": license_id}],
                }
                for name, version, license_id in crates
            ]
        }
    )


# --- Python ---


def test_python_package_texts_are_collected(env: Env) -> None:
    env.dist(
        "good",
        {
            "INFO/licenses/LICENSE": "good license",
            "INFO/licenses/NOTICE": "good notice",
            "INFO/licenses/vendor/thing/LICENSE": "vendored license",
            "good/license.py": "not a license",
        },
    )
    result = env.collect()
    assert result.problems == []
    files = _entry(result, "good").files
    assert files["LICENSE.txt"] == "good license\n"
    assert files["NOTICE.txt"] == "good notice\n"
    assert "vendored license\n" in files.values()
    assert "not a license\n" not in files.values()
    assert _entry(result, "Python").files


@pytest.mark.parametrize("files", [{}, {"INFO/NOTICE": "n"}, {"INFO/AUTHORS": "a"}])
def test_python_package_without_license_fails(env: Env, files: dict[str, str]) -> None:
    env.dist("bare", files)
    assert env.collect().problems == ["Python package bare has no license text"]


def test_manifest_text_covers_a_package_without_one(env: Env) -> None:
    env.dist("bare_pkg", {})
    env.manifest(
        '[[component]]\nname = "bare"\nfolder = "bare"\nlicense = "MIT"\n'
        'version = "1"\nsource = "https://example.org"\ncovers = "python:bare-pkg"\n'
    )
    _write(env.repo / "licenses/bare/LICENSE.txt", "bare license")
    result = env.collect()
    assert result.problems == []
    assert _entry(result, "bare_pkg").files == {"LICENSE.txt": "bare license\n"}
    assert not [e for e in result.entries if e.group == "bundled"]


def test_unused_dictionaries_fail(env: Env) -> None:
    files = {
        "INFO/LICENSE": "x",
        "spylls/hunspell/data/en/en_US.dic": "1",
        "spylls/hunspell/data/__init__.py": "",
    }
    env.dist("spylls", files)
    _write(env.site / "spylls/hunspell/data/__pycache__/x.pyc", b"")
    assert env.collect().problems == []
    _write(env.site / "spylls/hunspell/data/sv/sv_SE.dic", "1")
    (problem,) = env.collect().problems
    assert "(sv)" in problem


def test_unreviewed_compiled_package_fails(env: Env) -> None:
    env.dist("native", {"INFO/LICENSE": "x", "native/core.pyd": b"\0binary"})
    (problem,) = env.collect().problems
    assert "native has not been checked" in problem


def test_bundled_component_follows_its_package(env: Env) -> None:
    env.manifest(
        '[[component]]\nname = "Inner"\nfolder = "inner"\nlicense = "MIT"\n'
        'version = "3"\nsource = "https://example.org"\ninside = "python:outer"\n'
        'reviewed = "1.0"\n'
    )
    _write(env.repo / "licenses/inner/LICENSE.txt", "inner license")
    assert not [e for e in env.collect().entries if e.name == "Inner"]
    env.dist("outer", {"INFO/LICENSE": "x"}, version="2.0")
    result = env.collect()
    assert _entry(result, "Inner").note == "Inside outer"
    assert "2.0 is installed" in result.warnings[0]


# --- npm ---


def test_npm_notice_files_are_copied(env: Env) -> None:
    env.npm_package("@scope/pkg", "2.0.0", {"LICENSE.md": "lic", "NOTICE": "attribution"})
    entry = _entry(env.collect(), "@scope/pkg")
    assert entry.files == {"LICENSE.md.txt": "lic\n", "NOTICE.txt": "attribution\n"}
    assert entry.path() == "npm/@scope__pkg-2.0.0"


def test_npm_package_without_license_or_install_fails(env: Env) -> None:
    env.npm_package("bare", "1.0.0", {"README.md": "hi"})
    env.npm.write_text(
        json.dumps([*json.loads(env.npm.read_text()), {"name": "gone", "version": "9"}])
    )
    problems = env.collect().problems
    assert "npm package bare 1.0.0 has no license text" in problems
    assert any(p.startswith("npm package gone 9 is not in") for p in problems)


def test_missing_npm_list_fails(env: Env) -> None:
    env.npm.unlink()
    with pytest.raises(cl.CollectError, match="npm run build"):
        env.collect()


# --- Rust ---


def _rust_env(env: Env, files: dict[str, str | bytes]) -> None:
    env.manifest('compiled_reviewed = ["rusty"]\n')
    env.dist("rusty", {"INFO/LICENSE": "x", "rusty/core.pyd": b"..../rustc/abc", **files})


def test_rust_texts_and_standard_fallback(env: Env) -> None:
    _rust_env(
        env,
        {"INFO/sboms/r.json": _sbom(("full", "1.0.0", "MIT"), ("bare", "2.0.0", "MIT OR X"))},
    )
    env.crate("full", "1.0.0", {"Cargo.toml": "", "LICENSE-MIT": "full license"})
    env.crate("bare", "2.0.0", {"Cargo.toml": "", "src/lib.rs": ""})
    result = env.collect()
    assert result.problems == []
    assert _entry(result, "full").files == {"LICENSE-MIT.txt": "full license\n"}
    bare = _entry(result, "bare")
    assert "standard MIT text" in bare.files["LICENSE.txt"]
    assert "A. Author" in bare.files["LICENSE.txt"]
    assert "standard license text" in bare.note


def test_rust_failures_are_reported(env: Env) -> None:
    _rust_env(
        env,
        {"INFO/sboms/r.json": _sbom(("odd", "1.0.0", "Odd-1.0"), ("gone", "1.0.0", "MIT"))},
    )
    env.crate("odd", "1.0.0", {"Cargo.toml": ""})
    problems = env.collect().problems
    assert any("odd 1.0.0 has no license text" in p for p in problems)
    assert any("gone-1.0.0.crate: not available" in p for p in problems)


def test_rust_without_component_list_uses_cargo_lock(env: Env) -> None:
    _rust_env(env, {})
    lock = (
        '[[package]]\nname = "rusty"\nversion = "1.0"\n\n'
        '[[package]]\nname = "dep"\nversion = "3.0.0"\nchecksum = "ab"\n'
        'source = "registry+https://github.com/rust-lang/crates.io-index"\n'
    )
    env.downloads["https://pypi.org/pypi/rusty/1.0/json"] = json.dumps(
        {
            "urls": [
                {
                    "packagetype": "sdist",
                    "url": "https://files.example/rusty.tar.gz",
                    "digests": {"sha256": "00"},
                }
            ]
        }
    ).encode()
    env.downloads["https://files.example/rusty.tar.gz"] = _targz({"Cargo.lock": lock})
    env.crate(
        "dep", "3.0.0", {"Cargo.toml": '[package]\nlicense = "MIT"\n', "LICENSE": "dep license"}
    )
    result = env.collect()
    assert result.problems == []
    assert _entry(result, "dep").license == "MIT"
    assert _entry(result, "dep").note == "Used by rusty"


def test_rust_without_any_list_fails(env: Env) -> None:
    _rust_env(env, {})
    env.downloads["https://pypi.org/pypi/rusty/1.0/json"] = b'{"urls": []}'
    assert env.collect().problems == [
        "rusty contains Rust code but does not list its packages"
    ]


def test_rust_package_from_git_fails(env: Env) -> None:
    sbom = {
        "components": [
            {"name": "forked", "version": "1", "purl": "pkg:cargo/forked@1?vcs_url=git"},
            {"name": "own", "version": "1", "purl": "pkg:cargo/own@1?download_url=file://."},
            {"name": "ok", "version": "1", "purl": "pkg:cargo/ok@1"},
        ]
    }
    _rust_env(env, {"INFO/sboms/r.json": json.dumps(sbom)})
    env.crate("ok", "1", {"LICENSE": "ok"})
    (problem,) = env.collect().problems
    assert "forked 1, which is not from crates.io" in problem


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("MIT", ["MIT"]),
        ("X OR MIT", ["MIT"]),
        ("MIT/Apache-2.0", ["MIT"]),
        ("(X OR MIT) AND Zlib", ["MIT", "Zlib"]),
        ("Apache-2.0 WITH LLVM-exception", ["Apache-2.0", "LLVM-exception"]),
        ("MIT AND X", None),
        ("(MIT", None),
        ("MIT Zlib", None),
        ("", None),
    ],
)
def test_satisfy(expression: str, expected: list[str] | None) -> None:
    known = {"MIT", "Zlib", "Apache-2.0", "LLVM-exception"}
    assert cl.satisfy(expression, known.__contains__) == expected


def test_downloads_are_verified_and_cached(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []

    def download(url: str) -> bytes:
        calls.append(url)
        return b"data"

    monkeypatch.setattr(cl.Downloader, "_download", staticmethod(download))
    downloader = cl.Downloader(tmp_path / "cache")
    with pytest.raises(cl.CollectError, match="checksum mismatch"):
        downloader.fetch("https://example.org/a", "00")
    good = hashlib.sha256(b"data").hexdigest()
    assert downloader.fetch("https://example.org/a", good) == b"data"
    assert downloader.fetch("https://example.org/a", good) == b"data"
    assert len(calls) == 2


# --- Output ---


def test_output_is_escaped_and_complete(env: Env, tmp_path: Path) -> None:
    env.npm_package("evil", "1.0.0", {"LICENSE": "<script>alert(1)</script>"})
    result = env.collect()
    _entry(result, "evil").license = "<b>MIT</b>"
    _entry(result, "evil").source = "javascript:alert(1)"
    out = tmp_path / "out"
    cl.write_output(out, result.entries, env.repo)
    index = (out / "index.html").read_text(encoding="utf-8")
    assert "<b>MIT" not in index and "&lt;b&gt;MIT" in index
    assert "javascript:" not in index
    assert (out / "LICENSE.txt").read_text() == "MPL\n"
    assert (out / "THIRD_PARTY.txt").is_file()
    assert (out / "assets/icons/Apache-2.0.txt").is_file()
    for entry in result.entries:
        for name in entry.files:
            assert (out / entry.path() / name).is_file()
            assert f'href="{entry.path()}/{name}"' in index
    # Running again replaces the folder.
    _write(out / "stale.txt", "old")
    cl.write_output(out, result.entries, env.repo)
    assert not (out / "stale.txt").exists()


def test_output_refuses_to_replace_other_folders(env: Env, tmp_path: Path) -> None:
    _write(tmp_path / "mine/keep.txt", "mine")
    with pytest.raises(cl.CollectError, match="not made by this script"):
        cl.write_output(tmp_path / "mine", [], env.repo)
    assert (tmp_path / "mine/keep.txt").is_file()


def test_repo_manifest_is_complete() -> None:
    manifest = cl.Manifest.load(REPO / "licenses")
    for item in manifest.components:
        assert manifest.texts(item["folder"])
        assert item["source"].startswith("https://")
        assert item["license"] and item["version"] and item["name"]
        assert ("reviewed" in item) == ("inside" in item)
    used = {c["folder"] for c in manifest.components} | {"standard"}
    assert {p.name for p in (REPO / "licenses").iterdir() if p.is_dir()} == used
    result = cl.Result()
    cl.collect_assets(REPO, result)
    assert result.problems == [] and len(result.entries) == 3


# --- /licenses ---


def test_licenses_route_serves_the_folder(tmp_path: Path) -> None:
    _write(tmp_path / "static/licenses/index.html", "<h1>All licenses</h1>")
    _write(tmp_path / "static/licenses/npm/a/LICENSE.txt", "text ©")
    found = _resolve_licenses_dir(tmp_path / "static")
    assert found == tmp_path / "static" / "licenses"
    app = FastAPI()
    _mount_licenses(app, found)
    client = TestClient(app)
    assert "All licenses" in client.get("/licenses/").text
    response = client.get("/licenses/npm/a/LICENSE.txt")
    assert response.headers["content-type"] == "text/plain; charset=utf-8"
    assert response.text == "text ©"


@pytest.mark.parametrize("path", ["/licenses", "/licenses/"])
def test_licenses_route_explains_a_missing_folder(path: str) -> None:
    app = FastAPI()
    _mount_licenses(app, None)
    response = TestClient(app).get(path)
    assert response.status_code == 404
    assert "THIRD_PARTY.md" in response.text
