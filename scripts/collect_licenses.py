#!/usr/bin/env python3
"""Collect the license texts of everything RubyQuill ships into one folder.

Run it with the Python environment that will be shipped, after building the
frontend (which writes the npm list):

  python scripts/collect_licenses.py --out build/licenses

It gathers texts from:

  - every Python package in the running environment, and Python itself
  - the npm packages in the JavaScript bundle (Vite's ``build.license`` list)
  - Rust packages compiled into Python packages, downloaded from crates.io
  - ``licenses/`` in this repo, for what cannot be found automatically
  - the font, icon and ICC notices already in the source tree

Nothing is written unless every component has a license text. Standard library
only. Downloads are checked against their published SHA-256 and cached.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import importlib.metadata
import io
import json
import re
import shutil
import sys
import tarfile
import time
import tomllib
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

REPO = Path(__file__).resolve().parents[1]
USER_AGENT = "RubyQuill-license-collector (https://rubyquill.org)"
OUTPUT_MARKER = "<!-- rubyquill-licenses -->"

# File names that hold license terms or attribution. AUTHORS and NOTICE files
# are copied too, but do not count as a license text on their own.
_LEGAL_NAME = re.compile(
    r"licen[cs]e|^(copying|copyright|notice|authors|third[-_. ]?party)", re.IGNORECASE
)
_ATTRIBUTION_ONLY = re.compile(
    r"^(notice|authors|copyright|third[-_. ]?party)", re.IGNORECASE
)
_NOT_TEXT = {
    ".c", ".cc", ".cpp", ".css", ".dll", ".gz", ".h", ".html", ".js", ".json",
    ".map", ".mjs", ".pl", ".pm", ".png", ".py", ".pyc", ".pyd", ".pyi", ".rs",
    ".sh", ".so", ".svg", ".toml", ".ts", ".xml", ".yaml", ".yml", ".zip",
}  # fmt: skip
_COMPILED = re.compile(r"\.(pyd|dll|dylib|so(\.\d+)*)$", re.IGNORECASE)

GROUPS = {
    "python": "Python and its packages",
    "npm": "JavaScript packages",
    "rust": "Rust packages inside compiled Python packages",
    "bundled": "Other bundled components",
    "assets": "Fonts, icons and color profile",
}


class CollectError(Exception):
    """A component has no usable license text, or an input is unusable."""


@dataclass
class Entry:
    group: str
    name: str
    version: str
    license: str
    files: dict[str, str]  # file name -> text
    source: str = ""
    note: str = ""
    folder: str = ""

    def path(self) -> str:
        return f"{self.group}/{self.folder or safe_name(f'{self.name}-{self.version}')}"


@dataclass
class Result:
    entries: list[Entry] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# --- Helpers ---


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def safe_name(name: str) -> str:
    """A single folder or file name that is valid on every platform."""
    cleaned = re.sub(r"[^A-Za-z0-9@._+-]+", "_", name.replace("/", "__")).strip("._ ")
    return cleaned or "unnamed"


def text_name(name: str) -> str:
    """Give every text a .txt name so browsers show it instead of saving it."""
    name = safe_name(name)
    return name if name.lower().endswith(".txt") else f"{name}.txt"


def decode(data: bytes) -> str:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n").strip("\n") + "\n"


def is_legal_file(path: str) -> bool:
    pure = PurePosixPath(path)
    return bool(_LEGAL_NAME.search(pure.name)) and pure.suffix.lower() not in _NOT_TEXT


def has_license(paths: Iterable[str]) -> bool:
    return any(not _ATTRIBUTION_ONLY.match(PurePosixPath(p).name) for p in paths)


def named_texts(found: Iterable[tuple[str, bytes]]) -> dict[str, str]:
    """Name each distinct text by its file name, adding folders when they clash."""
    files: dict[str, str] = {}
    for path, data in found:
        text = decode(data)
        if not text.strip() or text in files.values():
            continue
        name = text_name(PurePosixPath(path).name)
        if name in files:
            name = text_name(path)
        files[name] = text
    return files


# --- Downloads ---


class Downloader:
    def __init__(self, cache: Path) -> None:
        self.cache = cache

    def fetch(self, url: str, sha256: str | None = None) -> bytes:
        cached = self.cache / hashlib.sha256(url.encode()).hexdigest()
        if cached.is_file():
            data = cached.read_bytes()
            if sha256 is None or hashlib.sha256(data).hexdigest() == sha256:
                return data
        data = self._download(url)
        if sha256 is not None and hashlib.sha256(data).hexdigest() != sha256:
            raise CollectError(f"checksum mismatch for {url}")
        self.cache.mkdir(parents=True, exist_ok=True)
        partial = cached.with_suffix(".part")
        partial.write_bytes(data)
        partial.replace(cached)
        return data

    @staticmethod
    def _download(url: str) -> bytes:
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    return response.read()
            except urllib.error.HTTPError as exc:
                if exc.code not in (429, 500, 502, 503, 504) or attempt == 3:
                    raise CollectError(f"{url}: HTTP {exc.code}") from exc
            except OSError as exc:
                if attempt == 3:
                    raise CollectError(f"{url}: {exc}") from exc
            time.sleep(2**attempt)
        raise AssertionError("unreachable")


Fetch = Callable[[str, "str | None"], bytes]


def read_archive(data: bytes, wanted: Callable[[str], bool]) -> dict[str, bytes]:
    """Read matching files from a .tar.gz in memory. Nothing is unpacked to disk."""
    found: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for member in archive:
            path = member.name.partition("/")[2]
            if member.isfile() and path and wanted(path):
                handle = archive.extractfile(member)
                if handle is not None:
                    found[path] = handle.read()
    return found


# --- Manifest (licenses/) ---


@dataclass
class Manifest:
    root: Path
    components: list[dict[str, Any]]
    compiled_reviewed: set[str]

    @classmethod
    def load(cls, root: Path) -> Manifest:
        data = tomllib.loads((root / "manifest.toml").read_text(encoding="utf-8"))
        return cls(
            root=root,
            components=data.get("component", []),
            compiled_reviewed={canonical(n) for n in data.get("compiled_reviewed", [])},
        )

    def texts(self, folder: str) -> dict[str, str]:
        files = named_texts(
            (p.name, p.read_bytes()) for p in sorted((self.root / folder).glob("*"))
            if p.is_file()
        )
        if not files:
            raise CollectError(f"licenses/{folder} has no text")
        return files

    def covering(self, key: str) -> dict[str, Any] | None:
        return next((c for c in self.components if c.get("covers") == key), None)

    def standard(self, license_id: str) -> str | None:
        path = self.root / "standard" / f"{license_id}.txt"
        return path.read_text(encoding="utf-8") if path.is_file() else None


# --- Python ---


def python_license_text() -> tuple[str, bytes]:
    base = Path(sys.base_prefix)
    version = f"python{sys.version_info.major}.{sys.version_info.minor}"
    for path in (
        base / "LICENSE.txt",
        base / "lib" / version / "LICENSE.txt",
        base / "LICENSE",
    ):
        if path.is_file():
            return path.name, path.read_bytes()
    raise CollectError(f"Python's own LICENSE.txt was not found under {base}")


def dist_license(dist: importlib.metadata.Distribution) -> str:
    meta = dist.metadata
    expression = meta.get("License-Expression")
    if expression:
        return expression
    declared = (meta.get("License") or "").strip().splitlines()
    if declared and declared[0].upper() != "UNKNOWN":
        return declared[0][:80]
    classifiers = [
        c.rsplit("::", 1)[-1].strip()
        for c in meta.get_all("Classifier") or []
        if c.startswith("License ::")
    ]
    return ", ".join(classifiers) or "See text"


def collect_python(
    dists: Iterable[importlib.metadata.Distribution],
    manifest: Manifest,
    result: Result,
) -> dict[str, importlib.metadata.Distribution]:
    installed: dict[str, importlib.metadata.Distribution] = {}
    for dist in sorted(dists, key=lambda d: canonical(d.metadata["Name"])):
        name = dist.metadata["Name"]
        key = canonical(name)
        if key in installed:
            continue
        installed[key] = dist
        paths = [f for f in dist.files or [] if is_legal_file(f.as_posix())]
        found = []
        for path in paths:
            located = Path(str(dist.locate_file(path)))
            if located.is_file():
                found.append((path.as_posix(), located.read_bytes()))
        files = named_texts(found)
        source = ""
        if not has_license(p for p, _ in found):
            cover = manifest.covering(f"python:{key}")
            if cover is None:
                result.problems.append(f"Python package {name} has no license text")
                continue
            files |= manifest.texts(cover["folder"])
            source = cover["source"]
        result.entries.append(
            Entry("python", name, dist.version, dist_license(dist), files, source)
        )
    return installed


def compiled_files(dist: importlib.metadata.Distribution) -> list[Path]:
    paths = (
        Path(str(dist.locate_file(f)))
        for f in dist.files or []
        if _COMPILED.search(f.name)
    )
    return [p for p in paths if p.is_file()]


def check_dictionaries(
    dist: importlib.metadata.Distribution | None, result: Result
) -> None:
    """Spylls installs Russian and Swedish dictionaries that must not ship."""
    if dist is None:
        return
    data = Path(str(dist.locate_file("spylls/hunspell/data")))
    extra = sorted({p.parent.name for p in data.glob("*/*.dic")} - {"en"})
    if extra:
        result.problems.append(
            f"unused spelling dictionaries are installed ({', '.join(extra)}); "
            f"delete them from {data}"
        )


# --- npm ---


def find_npm_package(node_modules: Path, name: str, version: str) -> Path | None:
    candidates = [node_modules / name]
    candidates += [p.parent for p in node_modules.glob(f"**/node_modules/{name}/package.json")]
    for folder in candidates:
        try:
            data = json.loads((folder / "package.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if data.get("version") == version:
            return folder
    return None


def collect_npm(
    listing: Path, node_modules: Path, manifest: Manifest, result: Result
) -> None:
    if not listing.is_file():
        raise CollectError(f"{listing} not found; run `npm run build` in frontend first")
    packages = json.loads(listing.read_text(encoding="utf-8"))
    if not packages:
        raise CollectError(f"{listing} lists no packages")
    for package in packages:
        name, version = package["name"], package["version"]
        folder = find_npm_package(node_modules, name, version)
        if folder is None:
            result.problems.append(f"npm package {name} {version} is not in {node_modules}")
            continue
        found = [
            (p.name, p.read_bytes())
            for p in sorted(folder.iterdir())
            if p.is_file() and is_legal_file(p.name)
        ]
        files = named_texts(found)
        source = ""
        if not has_license(p for p, _ in found):
            cover = manifest.covering(f"npm:{name}")
            if cover is None:
                result.problems.append(f"npm package {name} {version} has no license text")
                continue
            files |= manifest.texts(cover["folder"])
            source = cover["source"]
        result.entries.append(
            Entry("npm", name, version, package.get("identifier") or "See text", files, source)
        )


# --- Rust ---


@dataclass
class Crate:
    name: str
    version: str
    license: str = ""
    authors: str = ""
    sha256: str | None = None
    used_by: set[str] = field(default_factory=set)


def crates_from_sbom(data: dict[str, Any]) -> tuple[list[Crate], list[str]]:
    """Return the crates.io packages in a CycloneDX list, and any others."""
    crates: list[Crate] = []
    other: list[str] = []
    for item in data.get("components", []):
        purl = item.get("purl") or ""
        if not purl.startswith("pkg:cargo/"):
            continue
        reference = item.get("bom-ref") or ""
        if "download_url=file:" in purl or reference.startswith("path+file:"):
            continue  # part of the Python package itself
        if "?" in purl or reference.startswith("git+"):
            other.append(f"{item['name']} {item.get('version', '')}")
            continue
        licenses = [
            entry.get("expression")
            or entry.get("license", {}).get("id")
            or entry.get("license", {}).get("name")
            or ""
            for entry in item.get("licenses", [])
        ]
        authors = item.get("author") or ", ".join(
            a.get("name", "") for a in item.get("authors", [])
        )
        checksum = next(
            (h["content"] for h in item.get("hashes", []) if h.get("alg") == "SHA-256"),
            None,
        )
        crates.append(
            Crate(
                item["name"],
                item["version"],
                " AND ".join(x for x in licenses if x),
                authors,
                checksum,
            )
        )
    return crates, other


def crates_from_lock(text: str) -> tuple[list[Crate], list[str]]:
    crates: list[Crate] = []
    other: list[str] = []
    for package in tomllib.loads(text).get("package", []):
        source = package.get("source")
        if source is None:
            continue  # part of the Python package itself
        if "crates.io" not in source:
            other.append(f"{package['name']} {package['version']}")
            continue
        crates.append(
            Crate(package["name"], package["version"], sha256=package.get("checksum"))
        )
    return crates, other


def lock_files_from_pypi(name: str, version: str, fetch: Fetch) -> list[str]:
    """Read Cargo.lock from the source package of the installed version."""
    info = json.loads(fetch(f"https://pypi.org/pypi/{name}/{version}/json", None))
    for url in info["urls"]:
        if url["packagetype"] == "sdist" and url["url"].endswith(".tar.gz"):
            data = fetch(url["url"], url["digests"]["sha256"])
            locks = read_archive(data, lambda p: PurePosixPath(p).name == "Cargo.lock")
            return [text.decode("utf-8") for text in locks.values()]
    return []


def satisfy(expression: str, available: Callable[[str], bool]) -> list[str] | None:
    """Pick license ids that satisfy an SPDX expression, or None if impossible."""
    tokens = re.findall(r"[()]|[^\s()]+", expression.replace("/", " OR "))
    position = 0

    def peek() -> str:
        return tokens[position].upper() if position < len(tokens) else ""

    def take() -> str:
        nonlocal position
        if position >= len(tokens):
            raise ValueError("unexpected end")
        position += 1
        return tokens[position - 1]

    def atom() -> list[str] | None:
        token = take()
        if token == "(":
            inner = either()
            if take() != ")":
                raise ValueError("missing )")
            return inner
        ids = [token]
        if peek() == "WITH":
            take()
            ids.append(take())
        return ids if all(available(i) for i in ids) else None

    def both() -> list[str] | None:
        chosen = atom()
        while peek() == "AND":
            take()
            other = atom()
            chosen = None if chosen is None or other is None else chosen + other
        return chosen

    def either() -> list[str] | None:
        chosen = both()
        while peek() == "OR":
            take()
            other = both()
            chosen = chosen if chosen is not None else other
        return chosen

    try:
        chosen = either()
    except ValueError:
        return None
    if position != len(tokens) or chosen is None:
        return None
    return list(dict.fromkeys(chosen))


def crate_entry(crate: Crate, manifest: Manifest, fetch: Fetch) -> Entry:
    label = f"Rust package {crate.name} {crate.version}"
    data = fetch(
        f"https://static.crates.io/crates/{crate.name}/{crate.name}-{crate.version}.crate",
        crate.sha256,
    )
    found = read_archive(data, lambda p: is_legal_file(p) or p == "Cargo.toml")
    package = tomllib.loads(found.pop("Cargo.toml", b"").decode("utf-8")).get("package", {})
    license_name = crate.license or package.get("license") or "See text"
    authors = crate.authors or ", ".join(package.get("authors") or [])
    note = f"Used by {', '.join(sorted(crate.used_by))}"
    source = f"https://crates.io/crates/{crate.name}/{crate.version}"
    files = named_texts(sorted(found.items(), key=lambda kv: (kv[0].count("/"), kv[0])))
    if not has_license(found):
        cover = manifest.covering(f"rust:{crate.name}")
        if cover is not None:
            files |= manifest.texts(cover["folder"])
        else:
            ids = satisfy(license_name, lambda i: manifest.standard(i) is not None)
            if ids is None:
                raise CollectError(
                    f"{label} has no license text, and none is available for "
                    f"{license_name!r}"
                )
            files["LICENSE.txt"] = "\n".join(
                [
                    f"{crate.name} {crate.version} does not include a license text.",
                    f"It declares: {license_name}",
                    f"Authors: {authors or 'not stated'}",
                    f"Source: {source}",
                    "",
                    "The standard text for " + " and ".join(ids) + " follows.",
                    "",
                    *(f"{'=' * 72}\n\n{manifest.standard(i)}" for i in ids),
                ]
            )
            note += "; standard license text"
    return Entry("rust", crate.name, crate.version, license_name, files, source, note)


def collect_rust(
    installed: dict[str, importlib.metadata.Distribution],
    manifest: Manifest,
    fetch: Fetch,
    result: Result,
) -> None:
    crates: dict[tuple[str, str], Crate] = {}
    for key, dist in installed.items():
        compiled = compiled_files(dist)
        if not compiled:
            continue
        name = dist.metadata["Name"]
        if key not in manifest.compiled_reviewed:
            result.problems.append(
                f"compiled Python package {name} has not been checked for bundled "
                "libraries; see licenses/manifest.toml"
            )
        listed: list[Crate] = []
        other: list[str] = []
        for path in dist.files or []:
            if path.parent.name == "sboms" and path.suffix == ".json":
                sbom = json.loads(Path(str(dist.locate_file(path))).read_text("utf-8"))
                found, unknown = crates_from_sbom(sbom)
                listed += found
                other += unknown
        if not listed and any(b"/rustc/" in p.read_bytes() for p in compiled):
            try:
                locks = lock_files_from_pypi(name, dist.version, fetch)
            except CollectError as exc:
                result.problems.append(str(exc))
                continue
            for lock in locks:
                found, unknown = crates_from_lock(lock)
                listed += found
                other += unknown
            if not listed:
                result.problems.append(
                    f"{name} contains Rust code but does not list its packages"
                )
        result.problems += [
            f"{name} contains Rust package {item}, which is not from crates.io"
            for item in other
        ]
        for crate in listed:
            known = crates.setdefault((crate.name, crate.version), crate)
            known.used_by.add(name)

    def build(crate: Crate) -> Entry | str:
        try:
            return crate_entry(crate, manifest, fetch)
        except (CollectError, tarfile.TarError, ValueError) as exc:
            return str(exc)

    ordered = [crates[k] for k in sorted(crates)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        for outcome in pool.map(build, ordered):
            if isinstance(outcome, Entry):
                result.entries.append(outcome)
            else:
                result.problems.append(outcome)


# --- Repo texts ---


def collect_bundled(
    manifest: Manifest,
    installed: dict[str, importlib.metadata.Distribution],
    result: Result,
) -> None:
    for item in manifest.components:
        if "covers" in item or item.get("platform", sys.platform) != sys.platform:
            continue
        note = ""
        inside = item.get("inside", "").removeprefix("python:")
        if inside:
            dist = installed.get(canonical(inside))
            if dist is None:
                continue
            note = f"Inside {dist.metadata['Name']}"
            if item.get("reviewed") != dist.version:
                result.warnings.append(
                    f"{item['name']} was checked against {inside} "
                    f"{item.get('reviewed')}, but {dist.version} is installed"
                )
        result.entries.append(
            Entry(
                "bundled",
                item["name"],
                item["version"],
                item["license"],
                manifest.texts(item["folder"]),
                item["source"],
                note,
                safe_name(item["folder"]),
            )
        )


def collect_assets(repo: Path, result: Result) -> None:
    fonts = repo / "frontend" / "public" / "fonts" / "core"
    apache = fonts / "Apache-2.0.txt"
    sets = [
        ("Fonts", "OFL-1.1", "fonts", [
            fonts / "NOTICE", fonts / "OFL-1.1.txt", apache, fonts / "UFL-1.0.txt",
        ]),
        ("Material Symbols icons", "Apache-2.0", "icons", [
            repo / "frontend" / "src" / "icons" / "NOTICE", apache,
        ]),
        ("CGATS21_CRPC1 color profile", "See text", "icc", [
            repo / "backend" / "app" / "compile" / "icc" / "NOTICE",
        ]),
    ]  # fmt: skip
    for name, license_name, folder, paths in sets:
        missing = [p for p in paths if not p.is_file()]
        if missing:
            result.problems += [f"{p} is missing" for p in missing]
            continue
        files = named_texts((p.name, p.read_bytes()) for p in paths)
        result.entries.append(Entry("assets", name, "", license_name, files, folder=folder))


# --- Output ---

_STYLE = """
:root { color-scheme: light; background: #faf8f5; color: #22252b; --link: #b42318; }
@media (prefers-color-scheme: dark) {
  :root { color-scheme: dark; background: #17181c; color: #e6e8ec; --link: #f97066; }
}
a { color: var(--link); }
body { font: 16px/1.5 system-ui, sans-serif; max-width: 70rem; margin: 2rem auto; padding: 0 1rem; }
table { border-collapse: collapse; width: 100%; font-size: 0.9rem; }
th, td { text-align: left; vertical-align: top; padding: 0.35rem 0.75rem 0.35rem 0; border-bottom: 1px solid #8884; }
td { overflow-wrap: anywhere; }
.note { opacity: 0.75; font-size: 0.85em; }
"""


def _link(href: str, label: str) -> str:
    return f'<a href="{html.escape(href, quote=True)}">{html.escape(label)}</a>'


def render_index(entries: list[Entry]) -> str:
    parts = [
        "<!doctype html>",
        OUTPUT_MARKER,
        '<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>RubyQuill licenses</title><style>{_STYLE}</style></head><body>",
        "<h1>RubyQuill licenses</h1>",
        f"<p>RubyQuill is licensed under the {_link('LICENSE.txt', 'Mozilla Public License 2.0')}. "
        "It includes the third-party components below. "
        f"See the {_link('THIRD_PARTY.txt', 'summary')} for background.</p>",
        "<ul>",
    ]
    grouped = {g: [e for e in entries if e.group == g] for g in GROUPS}
    for group, items in grouped.items():
        if items:
            parts.append(f"<li>{_link(f'#{group}', GROUPS[group])} ({len(items)})</li>")
    parts.append("</ul>")
    for group, items in grouped.items():
        if not items:
            continue
        parts.append(f'<h2 id="{group}">{html.escape(GROUPS[group])}</h2>')
        # The exact version inside a compiled package is not always published.
        version = "Text from version" if group == "bundled" else "Version"
        parts.append(
            f"<table><thead><tr><th>Name</th><th>{version}</th><th>License</th>"
            "<th>Texts</th></tr></thead><tbody>"
        )
        for entry in items:
            name = html.escape(entry.name)
            if entry.source.startswith("https://"):
                name = _link(entry.source, entry.name)
            if entry.note:
                name += f'<br><span class="note">{html.escape(entry.note)}</span>'
            texts = "<br>".join(_link(f"{entry.path()}/{f}", f) for f in entry.files)
            parts.append(
                f"<tr><td>{name}</td><td>{html.escape(entry.version)}</td>"
                f"<td>{html.escape(entry.license)}</td><td>{texts}</td></tr>"
            )
        parts.append("</tbody></table>")
    parts.append("</body></html>\n")
    return "\n".join(parts)


def write_output(out: Path, entries: list[Entry], repo: Path) -> None:
    """Replace `out`, refusing to delete a folder this script did not create."""
    index = out / "index.html"
    if out.exists() and any(out.iterdir()):
        if not index.is_file() or OUTPUT_MARKER not in index.read_text("utf-8"):
            raise CollectError(f"{out} is not empty and was not made by this script")
    staging = out.with_name(out.name + ".new")
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)

    def write(relative: str, text: str) -> None:
        path = staging / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    for source in ("LICENSE", "THIRD_PARTY.md"):
        write(f"{Path(source).stem}.txt", decode((repo / source).read_bytes()))
    for entry in entries:
        for name, text in entry.files.items():
            write(f"{entry.path()}/{name}", text)
    write("index.html", render_index(entries))
    if out.exists():
        shutil.rmtree(out)
    staging.replace(out)


# --- Entry point ---


def collect(
    *,
    repo: Path,
    npm: Path,
    node_modules: Path,
    fetch: Fetch,
    dists: Iterable[importlib.metadata.Distribution] | None = None,
) -> Result:
    result = Result()
    manifest = Manifest.load(repo / "licenses")
    name, data = python_license_text()
    result.entries.append(
        Entry(
            "python",
            "Python",
            sys.version.split()[0],
            "PSF-2.0",
            named_texts([(name, data)]),
            "https://www.python.org/",
        )
    )
    installed = collect_python(
        importlib.metadata.distributions() if dists is None else dists, manifest, result
    )
    check_dictionaries(installed.get("spylls"), result)
    collect_npm(npm, node_modules, manifest, result)
    collect_rust(installed, manifest, fetch, result)
    collect_bundled(manifest, installed, result)
    collect_assets(repo, result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--out", type=Path, default=REPO / "build" / "licenses")
    parser.add_argument(
        "--npm",
        type=Path,
        default=REPO / "frontend" / "dist" / ".vite" / "license.json",
        help="package list written by the frontend build",
    )
    parser.add_argument(
        "--node-modules", type=Path, default=REPO / "frontend" / "node_modules"
    )
    parser.add_argument("--cache", type=Path, default=REPO / "build" / "license-cache")
    args = parser.parse_args(argv)
    try:
        result = collect(
            repo=REPO,
            npm=args.npm,
            node_modules=args.node_modules,
            fetch=Downloader(args.cache).fetch,
        )
        for warning in result.warnings:
            print(f"warning: {warning}", file=sys.stderr)
        if result.problems:
            for problem in result.problems:
                print(f"error: {problem}", file=sys.stderr)
            print(f"{len(result.problems)} problem(s); nothing written", file=sys.stderr)
            return 1
        write_output(args.out, result.entries, REPO)
    except CollectError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for group, label in GROUPS.items():
        print(f"{sum(e.group == group for e in result.entries):5d}  {label}")
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
