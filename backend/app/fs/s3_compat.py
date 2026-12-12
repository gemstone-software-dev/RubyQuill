"""Thin S3-compatible client adapter over the MinIO Python SDK.

Keeps a small RubyQuill-facing API (put/list/delete/head) so cloud_backup
orchestration does not depend on MinIO types directly. Protocol/signing
maintenance stays upstream (no hand-rolled SigV4, no boto3).

``path_style`` from app config is intentionally unused: MinIO uses
virtual-hosted style for AWS endpoints and path-style for custom endpoints.
"""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from minio import Minio
from minio.error import S3Error

logger = logging.getLogger(__name__)


class S3CompatError(Exception):
    """Raised when an S3-compatible request fails."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class S3ObjectInfo:
    key: str
    last_modified: str
    size: int
    etag: str = ""


def _parse_endpoint(endpoint: str, region: str) -> tuple[str, bool]:
    """Return (host[:port], secure) for Minio().

    Empty endpoint → AWS default host for region.
    """
    raw = (endpoint or "").strip()
    if not raw:
        if (region or "us-east-1") == "us-east-1":
            return "s3.amazonaws.com", True
        return f"s3.{region}.amazonaws.com", True

    if "://" not in raw:
        # No scheme: assume HTTPS
        return raw.rstrip("/"), True

    parsed = urlparse(raw)
    host = parsed.netloc or parsed.path
    host = host.rstrip("/")
    secure = parsed.scheme != "http"
    if not host:
        raise S3CompatError(f"Invalid cloud_backup.endpoint: {endpoint!r}")
    return host, secure


def _wrap_s3_error(exc: S3Error, action: str) -> S3CompatError:
    status = None
    try:
        status = int(getattr(exc.response, "status", None) or 0) or None
    except (TypeError, ValueError):
        status = None
    code = getattr(exc, "code", None) or ""
    message = getattr(exc, "message", None) or str(exc)
    detail = f"{action} failed"
    if code:
        detail = f"{detail} ({code})"
    if message:
        detail = f"{detail}: {message}"
    return S3CompatError(detail, status_code=status)


class S3CompatClient:
    """Thin Put/List/Delete/HeadBucket wrapper around ``minio.Minio``."""

    def __init__(
        self,
        *,
        access_key_id: str,
        secret_access_key: str,
        region: str = "us-east-1",
        endpoint: str = "",
        path_style: bool = True,
        timeout: float = 120.0,
        client: Minio | None = None,
    ) -> None:
        # path_style kept for call-site compatibility; MinIO chooses URL style.
        _ = path_style
        _ = timeout
        self.region = region or "us-east-1"
        self._owns_client = client is None
        if client is not None:
            self._client = client
        else:
            host, secure = _parse_endpoint(endpoint, self.region)
            self._client = Minio(
                host,
                access_key=access_key_id,
                secret_key=secret_access_key,
                secure=secure,
                region=self.region,
            )

    def close(self) -> None:
        # Minio holds a urllib3 pool; no explicit close API in 7.x.
        return None

    def __enter__(self) -> S3CompatClient:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def head_bucket(self, bucket: str) -> None:
        try:
            exists = self._client.bucket_exists(bucket)
        except S3Error as exc:
            raise _wrap_s3_error(exc, "HeadBucket") from exc
        except Exception as exc:  # noqa: BLE001
            raise S3CompatError(f"HeadBucket failed: {exc}") from exc
        if not exists:
            raise S3CompatError(f"Bucket not found: {bucket}", status_code=404)

    def put_object(
        self,
        bucket: str,
        key: str,
        body: bytes,
        *,
        content_type: str = "application/zip",
    ) -> None:
        try:
            self._client.put_object(
                bucket,
                key,
                io.BytesIO(body),
                length=len(body),
                content_type=content_type,
            )
        except S3Error as exc:
            raise _wrap_s3_error(exc, "PutObject") from exc
        except Exception as exc:  # noqa: BLE001
            raise S3CompatError(f"PutObject failed: {exc}") from exc

    def delete_object(self, bucket: str, key: str) -> None:
        try:
            self._client.remove_object(bucket, key)
        except S3Error as exc:
            status = None
            try:
                status = int(getattr(exc.response, "status", None) or 0) or None
            except (TypeError, ValueError):
                status = None
            if status == 404 or (getattr(exc, "code", None) or "") in (
                "NoSuchKey",
                "NoSuchBucket",
            ):
                return
            raise _wrap_s3_error(exc, "DeleteObject") from exc
        except Exception as exc:  # noqa: BLE001
            raise S3CompatError(f"DeleteObject failed: {exc}") from exc

    def list_objects_v2(
        self,
        bucket: str,
        *,
        prefix: str = "",
        max_keys: int = 1000,
        continuation_token: str | None = None,
    ) -> tuple[list[S3ObjectInfo], str | None]:
        # MinIO list_objects is an iterator; we materialize up to max_keys.
        # continuation_token is unused (list_all_objects paginates via iterator).
        _ = continuation_token
        objects: list[S3ObjectInfo] = []
        try:
            for obj in self._client.list_objects(
                bucket, prefix=prefix or None, recursive=True
            ):
                if obj.is_dir:
                    continue
                key = obj.object_name or ""
                if not key:
                    continue
                lm = ""
                if obj.last_modified is not None:
                    lm = obj.last_modified.isoformat()
                size = int(obj.size or 0)
                etag = (obj.etag or "").strip('"')
                objects.append(
                    S3ObjectInfo(key=key, last_modified=lm, size=size, etag=etag)
                )
                if len(objects) >= max_keys:
                    break
        except S3Error as exc:
            raise _wrap_s3_error(exc, "ListObjectsV2") from exc
        except Exception as exc:  # noqa: BLE001
            raise S3CompatError(f"ListObjectsV2 failed: {exc}") from exc
        return objects, None

    def list_all_objects(
        self, bucket: str, *, prefix: str = ""
    ) -> list[S3ObjectInfo]:
        objects: list[S3ObjectInfo] = []
        try:
            for obj in self._client.list_objects(
                bucket, prefix=prefix or None, recursive=True
            ):
                if getattr(obj, "is_dir", False):
                    continue
                key = obj.object_name or ""
                if not key:
                    continue
                lm = ""
                if obj.last_modified is not None:
                    lm = obj.last_modified.isoformat()
                size = int(obj.size or 0)
                etag = (obj.etag or "").strip('"')
                objects.append(
                    S3ObjectInfo(key=key, last_modified=lm, size=size, etag=etag)
                )
        except S3Error as exc:
            raise _wrap_s3_error(exc, "ListObjectsV2") from exc
        except Exception as exc:  # noqa: BLE001
            raise S3CompatError(f"ListObjectsV2 failed: {exc}") from exc
        return objects
