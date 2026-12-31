"""Upload-time image size optimization (Pillow)."""

from __future__ import annotations

import io
import json
import logging
import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from app.compile.hub import publish_threadsafe
from app.config import Settings, get_settings
from app.fs import assets as assets_fs
from app.fs.atomic import atomic_write_text
from app.fs.paths import resolve_project
from app.uuid7 import uuid7_str

logger = logging.getLogger(__name__)

MAE_THRESHOLD = 1.0
MIN_SIZE_RATIO = 0.95  # keep candidate only if <= 95% of original
_MAX_CONCURRENT = 2

_SKIP_OPTIMIZE_EXT = {".svg", ".gif"}
_active_lock = threading.Lock()
_active_counts: dict[str, int] = {}
_threads: dict[str, threading.Thread] = {}

ProgressFn = Callable[[int, str], None]


class AssetOptimizeBusyError(RuntimeError):
    def __init__(self) -> None:
        super().__init__("Too many image optimize jobs running for this project")


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _jobs_dir(root: Path) -> Path:
    path = root / "_exports" / "asset_optimize" / "jobs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _job_path(root: Path, job_id: str) -> Path:
    return _jobs_dir(root) / f"{job_id}.json"


def _staging_dir(root: Path, job_id: str) -> Path:
    path = root / "_exports" / "asset_optimize" / job_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def _write_job(root: Path, job: dict[str, Any]) -> None:
    atomic_write_text(
        _job_path(root, job["id"]),
        json.dumps(job, indent=2, ensure_ascii=False) + "\n",
    )


def get_job(
    project_slug: str,
    job_id: str,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    root = resolve_project(project_slug, settings)
    path = _job_path(root, job_id)
    if not path.is_file():
        raise FileNotFoundError(f"Image optimize job not found: {job_id}")
    # #region agent log
    try:
        import json as _json, time as _time, threading as _threading
        _payload = {"sessionId": "3d4fbc", "runId": "pre-fix", "hypothesisId": "A", "location": "image_optimize.py:get_job", "message": "optimize job file open", "data": {"job_id": job_id, "thread": _threading.current_thread().name, "tid": _threading.get_ident()}, "timestamp": int(_time.time() * 1000)}
        with open(r"c:\Users\Clinton\Documents\git\RubyQuill\.cursor\debug-3d4fbc.log", "a", encoding="utf-8") as _fh:
            _fh.write(_json.dumps(_payload) + "\n")
    except Exception:
        pass
    # #endregion
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _update_job(root: Path, job: dict[str, Any], **patch: Any) -> dict[str, Any]:
    job.update(patch)
    job["updated_at"] = _now_iso()
    _write_job(root, job)
    return job


def _publish(
    project_slug: str,
    job: dict[str, Any],
    *,
    status: str | None = None,
) -> None:
    publish_threadsafe(
        project_slug,
        {
            "type": "asset_optimize_progress",
            "job_id": job["id"],
            "status": status or job.get("status"),
            "percent": job.get("percent") or 0,
            "message": job.get("message") or "",
            "name": job.get("name"),
            "bytes_in": job.get("bytes_in"),
            "bytes_out": job.get("bytes_out"),
            "strategy": job.get("strategy"),
            "image": job.get("image"),
            "error": job.get("error"),
        },
    )


def parse_optimize_flag(raw: str | bool | None) -> bool:
    """Default True when omitted; falsey strings disable."""
    if raw is None:
        return True
    if isinstance(raw, bool):
        return raw
    s = str(raw).strip().lower()
    if s in {"", "1", "true", "yes", "on"}:
        return True
    if s in {"0", "false", "no", "off"}:
        return False
    return True


def _encode_png(im: Any, **params: Any) -> bytes:
    # Pillow carries the ICC profile over by itself, but not DPI.
    if im.info.get("dpi"):
        params.setdefault("dpi", im.info["dpi"])
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True, **params)
    return buf.getvalue()


def _reencode_png(im: Any, data: bytes) -> bytes | None:
    """Lossless re-encode of PNG *data*, or None when Pillow would lose pixels.

    *im* is the image decoded from *data*. Text chunks are not kept.
    """
    if im.format != "PNG" or getattr(im, "is_animated", False):
        return None
    if data[24] == 16:  # IHDR bit depth; Pillow reduces 16-bit color to 8
        return None
    exif = im.info.get("exif")
    return _encode_png(im, exif=exif) if exif else _encode_png(im)


def _has_meaningful_alpha(im: Any) -> bool:
    if im.mode not in {"RGBA", "LA", "PA"}:
        return False
    alpha = im.getchannel("A") if "A" in im.getbands() else None
    if alpha is None:
        return False
    extrema = alpha.getextrema()
    return extrema[0] < 255


def _to_rgb_for_gate(im: Any) -> Any:
    from PIL import Image

    if im.mode == "RGB":
        return im
    if im.mode == "RGBA":
        bg = Image.new("RGB", im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[-1])
        return bg
    return im.convert("RGB")


def _downscale(im: Any, max_edge: int = 512) -> Any:
    w, h = im.size
    edge = max(w, h)
    if edge <= max_edge:
        return im
    scale = max_edge / edge
    return im.resize(
        (max(1, int(w * scale)), max(1, int(h * scale))),
        resample=1,  # BILINEAR
    )


def _mae(a: Any, b: Any) -> float:
    from PIL import ImageChops, ImageStat

    a2 = _downscale(_to_rgb_for_gate(a))
    b2 = _downscale(_to_rgb_for_gate(b))
    if a2.size != b2.size:
        b2 = b2.resize(a2.size, resample=1)
    diff = ImageChops.difference(a2, b2)
    stats = ImageStat.Stat(diff)
    means = stats.mean
    if not means:
        return 0.0
    return sum(means) / len(means)


def optimize_image_bytes(
    data: bytes,
    filename: str,
    *,
    progress: ProgressFn | None = None,
) -> tuple[bytes, str, str]:
    """Return (out_bytes, out_filename, strategy)."""
    from PIL import Image

    def prog(pct: int, msg: str) -> None:
        if progress:
            progress(pct, msg)

    safe = assets_fs.sanitize_filename(filename)
    suffix = Path(safe).suffix.lower()
    if suffix in _SKIP_OPTIMIZE_EXT:
        prog(100, "Skipped (format)")
        return data, safe, "raw_skip"

    prog(10, "Decoding…")
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception:
        prog(100, "Decode failed — storing original")
        return data, safe, "unchanged"

    work = im.copy()
    best_data = data
    best_name = safe
    best_strategy = "unchanged"
    bytes_in = len(data)

    def consider(candidate: bytes, name: str, strategy: str) -> None:
        nonlocal best_data, best_name, best_strategy
        if len(candidate) >= len(best_data):
            return
        if strategy == "palette_png":
            size_limit = int(bytes_in * MIN_SIZE_RATIO)
            if len(candidate) > size_limit:
                return
            try:
                cand_im = Image.open(io.BytesIO(candidate))
                cand_im.load()
                if _mae(work, cand_im) > MAE_THRESHOLD:
                    return
            except Exception:
                return
        best_data = candidate
        best_name = name
        best_strategy = strategy

    prog(40, "Lossless PNG…")
    try:
        lossless: bytes | None
        if suffix == ".png":
            lossless = _reencode_png(im, data)
        elif suffix in {".jpg", ".jpeg"}:
            # Do not force JPEG→PNG-24 (almost always larger).
            lossless = None
        else:
            if work.mode == "P":
                enc = work.convert(
                    "RGBA" if _has_meaningful_alpha(work) else "RGB"
                )
            elif work.mode not in {"RGB", "RGBA"}:
                enc = work.convert(
                    "RGBA" if "A" in work.getbands() else "RGB"
                )
            else:
                enc = work
            lossless = _encode_png(enc)

        if lossless is not None:
            consider(lossless, Path(safe).with_suffix(".png").name, "lossless_png")
    except Exception as exc:
        logger.debug("lossless PNG stage failed: %s", exc)

    prog(70, "Trying palette…")
    try:
        if _has_meaningful_alpha(work):
            base = work.convert("RGBA")
        else:
            base = _to_rgb_for_gate(work)
        method = getattr(Image, "Quantize", None)
        qmethod = method.MEDIANCUT if method is not None else Image.MEDIANCUT
        quantized = base.quantize(colors=256, method=qmethod)
        consider(_encode_png(quantized), f"{Path(safe).stem}.png", "palette_png")
    except Exception as exc:
        logger.debug("palette stage failed: %s", exc)

    prog(100, "Done")
    return best_data, best_name, best_strategy


def run_optimize_job(
    project_slug: str,
    job_id: str,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    root = resolve_project(project_slug, settings)
    job = get_job(project_slug, job_id, settings=settings)
    staging = _staging_dir(root, job_id)
    incoming = staging / "incoming.bin"
    meta_name = staging / "filename.txt"

    def progress(percent: int, message: str) -> None:
        _update_job(root, job, status="running", percent=percent, message=message)
        _publish(project_slug, job, status="running")

    try:
        _update_job(root, job, status="running", percent=1, message="Starting")
        _publish(project_slug, job, status="running")

        if not incoming.is_file():
            raise FileNotFoundError("Missing staged upload")
        data = incoming.read_bytes()
        filename = (
            meta_name.read_text(encoding="utf-8").strip()
            if meta_name.is_file()
            else "image.png"
        )
        job["name"] = assets_fs.sanitize_filename(filename)
        job["bytes_in"] = len(data)
        _write_job(root, job)

        out_data, out_name, strategy = optimize_image_bytes(
            data, filename, progress=progress
        )
        replace_as_path = staging / "replace_as.txt"
        replace_as = (
            replace_as_path.read_text(encoding="utf-8").strip()
            if replace_as_path.is_file()
            else ""
        )
        if replace_as:
            stored = assets_fs.sanitize_filename(replace_as)
            if not assets_fs.image_suffixes_compatible(out_name, stored):
                # Keep stored type (e.g. do not write palette PNG into a .jpg name).
                out_data = data
                strategy = "unchanged"
            item = assets_fs.replace_image(
                project_slug,
                stored,
                out_data,
                incoming_filename=filename,
                settings=settings,
            )
        else:
            item = assets_fs.save_image(
                project_slug, out_name, out_data, settings=settings
            )
        _update_job(
            root,
            job,
            status="done",
            percent=100,
            message="Done",
            name=item["name"],
            bytes_out=item["size"],
            strategy=strategy,
            image=item,
            error=None,
        )
        _publish(project_slug, job, status="done")
        return job
    except Exception as exc:
        logger.exception("image optimize failed for %s", job_id)
        _update_job(
            root,
            job,
            status="error",
            message=str(exc),
            error=str(exc),
        )
        _publish(project_slug, job, status="error")
        raise
    finally:
        try:
            shutil.rmtree(staging, ignore_errors=True)
        except Exception:
            pass
        with _active_lock:
            n = _active_counts.get(project_slug, 0) - 1
            if n <= 0:
                _active_counts.pop(project_slug, None)
            else:
                _active_counts[project_slug] = n
            _threads.pop(job_id, None)


def start_optimize(
    project_slug: str,
    filename: str,
    data: bytes,
    *,
    replace_name: str | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    if not data:
        raise ValueError("Empty file")
    settings = settings or get_settings()
    root = resolve_project(project_slug, settings)
    # Validate extension early (same rules as save_image)
    safe = assets_fs.sanitize_filename(filename)
    suffix = Path(safe).suffix.lower()
    if suffix not in assets_fs.IMAGE_EXT:
        raise ValueError(f"Unsupported image type: {suffix}")
    stored: str | None = None
    if replace_name:
        stored = assets_fs.sanitize_filename(replace_name)
        assets_fs.resolve_image_file(project_slug, stored, settings=settings)
        if not assets_fs.image_suffixes_compatible(safe, stored):
            stored_suffix = Path(stored).suffix.lower()
            raise ValueError(
                f"Replacement type {suffix} does not match stored {stored_suffix}"
            )

    with _active_lock:
        if _active_counts.get(project_slug, 0) >= _MAX_CONCURRENT:
            raise AssetOptimizeBusyError()
        job_id = uuid7_str()
        staging = _staging_dir(root, job_id)
        (staging / "incoming.bin").write_bytes(data)
        (staging / "filename.txt").write_text(safe, encoding="utf-8")
        if stored:
            (staging / "replace_as.txt").write_text(stored, encoding="utf-8")
        job = {
            "id": job_id,
            "project_slug": project_slug,
            "status": "queued",
            "percent": 0,
            "message": "Queued",
            "name": stored or safe,
            "bytes_in": len(data),
            "bytes_out": None,
            "strategy": None,
            "image": None,
            "error": None,
            "created_at": _now_iso(),
            "updated_at": _now_iso(),
        }
        _write_job(root, job)
        _active_counts[project_slug] = _active_counts.get(project_slug, 0) + 1
        thread = threading.Thread(
            target=run_optimize_job,
            args=(project_slug, job_id),
            kwargs={"settings": settings},
            name=f"asset-optimize-{job_id}",
            daemon=True,
        )
        _threads[job_id] = thread
        thread.start()
    return job
