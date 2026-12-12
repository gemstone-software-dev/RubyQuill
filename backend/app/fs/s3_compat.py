"""Minimal S3-compatible client (SigV4 over httpx). No boto3."""

from __future__ import annotations

import hashlib
import hmac
import logging
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import quote, urlparse

import httpx

logger = logging.getLogger(__name__)

_S3_XML_NS = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}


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


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hmac_sha256(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _signing_key(secret: str, datestamp: str, region: str, service: str) -> bytes:
    k_date = _hmac_sha256(("AWS4" + secret).encode("utf-8"), datestamp)
    k_region = hmac.new(k_date, region.encode("utf-8"), hashlib.sha256).digest()
    k_service = hmac.new(k_region, service.encode("utf-8"), hashlib.sha256).digest()
    return hmac.new(k_service, b"aws4_request", hashlib.sha256).digest()


def _uri_encode(value: str, *, encode_slash: bool = True) -> str:
    safe = "-_.~" if encode_slash else "-_.~/"
    return quote(value, safe=safe)


def _canonical_query(params: dict[str, str]) -> str:
    items = sorted(
        (_uri_encode(k), _uri_encode(v)) for k, v in params.items()
    )
    return "&".join(f"{k}={v}" for k, v in items)


class S3CompatClient:
    """Thin Put/List/Delete/HeadBucket client for AWS S3 and compatible stores."""

    def __init__(
        self,
        *,
        access_key_id: str,
        secret_access_key: str,
        region: str = "us-east-1",
        endpoint: str = "",
        path_style: bool = True,
        timeout: float = 120.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.access_key_id = access_key_id
        self.secret_access_key = secret_access_key
        self.region = region or "us-east-1"
        self.endpoint = (endpoint or "").rstrip("/")
        self.path_style = bool(path_style)
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=timeout)

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> S3CompatClient:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def _host_and_url(
        self, bucket: str, key: str = "", *, query: str = ""
    ) -> tuple[str, str]:
        key = key.lstrip("/")
        if self.endpoint:
            parsed = urlparse(
                self.endpoint
                if "://" in self.endpoint
                else f"https://{self.endpoint}"
            )
            scheme = parsed.scheme or "https"
            base_host = parsed.netloc or parsed.path
            if self.path_style:
                host = base_host
                path = f"/{bucket}"
                if key:
                    path = f"{path}/{key}"
            else:
                host = f"{bucket}.{base_host}"
                path = f"/{key}" if key else "/"
            url = f"{scheme}://{host}{path}"
        else:
            # AWS default endpoint
            if self.region == "us-east-1":
                base_host = "s3.amazonaws.com"
            else:
                base_host = f"s3.{self.region}.amazonaws.com"
            if self.path_style:
                host = base_host
                path = f"/{bucket}"
                if key:
                    path = f"{path}/{key}"
            else:
                if self.region == "us-east-1":
                    host = f"{bucket}.s3.amazonaws.com"
                else:
                    host = f"{bucket}.s3.{self.region}.amazonaws.com"
                path = f"/{key}" if key else "/"
            url = f"https://{host}{path}"
        if query:
            url = f"{url}?{query}"
        return host, url

    def _sign_and_send(
        self,
        method: str,
        bucket: str,
        key: str = "",
        *,
        query_params: Optional[dict[str, str]] = None,
        headers: Optional[dict[str, str]] = None,
        body: bytes = b"",
    ) -> httpx.Response:
        query_params = dict(query_params or {})
        canonical_query = _canonical_query(query_params)
        host, url = self._host_and_url(bucket, key, query=canonical_query)

        now = datetime.now(timezone.utc)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        datestamp = now.strftime("%Y%m%d")
        payload_hash = _sha256_hex(body)

        hdrs: dict[str, str] = {
            "host": host,
            "x-amz-content-sha256": payload_hash,
            "x-amz-date": amz_date,
        }
        if headers:
            for k, v in headers.items():
                hdrs[k.lower()] = v

        # Canonical URI: path only (no query)
        parsed = urlparse(url)
        canonical_uri = parsed.path or "/"
        # Encode path segments but keep slashes
        parts = canonical_uri.split("/")
        canonical_uri = "/".join(_uri_encode(p, encode_slash=True) for p in parts)
        if not canonical_uri.startswith("/"):
            canonical_uri = "/" + canonical_uri

        signed_header_keys = sorted(hdrs.keys())
        signed_headers = ";".join(signed_header_keys)
        canonical_headers = "".join(f"{k}:{hdrs[k].strip()}\n" for k in signed_header_keys)

        canonical_request = "\n".join(
            [
                method.upper(),
                canonical_uri,
                canonical_query,
                canonical_headers,
                signed_headers,
                payload_hash,
            ]
        )
        credential_scope = f"{datestamp}/{self.region}/s3/aws4_request"
        string_to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                amz_date,
                credential_scope,
                _sha256_hex(canonical_request.encode("utf-8")),
            ]
        )
        sig_key = _signing_key(
            self.secret_access_key, datestamp, self.region, "s3"
        )
        signature = hmac.new(
            sig_key, string_to_sign.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        authorization = (
            f"AWS4-HMAC-SHA256 Credential={self.access_key_id}/{credential_scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )
        send_headers = {k: v for k, v in hdrs.items() if k != "host"}
        send_headers["Authorization"] = authorization

        try:
            resp = self._client.request(
                method.upper(),
                url,
                headers=send_headers,
                content=body if body else None,
            )
        except httpx.HTTPError as exc:
            raise S3CompatError(f"S3 request failed: {exc}") from exc

        return resp

    def _raise_for_status(self, resp: httpx.Response, action: str) -> None:
        if resp.is_success:
            return
        detail = (resp.text or "").strip()
        if len(detail) > 400:
            detail = detail[:400] + "…"
        msg = f"{action} failed ({resp.status_code})"
        if detail:
            msg = f"{msg}: {detail}"
        raise S3CompatError(msg, status_code=resp.status_code)

    def head_bucket(self, bucket: str) -> None:
        resp = self._sign_and_send("HEAD", bucket)
        # Some MinIO setups return 404 for missing; 403 for bad creds
        if resp.status_code == 404:
            raise S3CompatError(
                f"Bucket not found: {bucket}", status_code=404
            )
        self._raise_for_status(resp, "HeadBucket")

    def put_object(
        self,
        bucket: str,
        key: str,
        body: bytes,
        *,
        content_type: str = "application/zip",
    ) -> None:
        resp = self._sign_and_send(
            "PUT",
            bucket,
            key,
            headers={"content-type": content_type},
            body=body,
        )
        self._raise_for_status(resp, "PutObject")

    def delete_object(self, bucket: str, key: str) -> None:
        resp = self._sign_and_send("DELETE", bucket, key)
        # 204/200 ok; treat 404 as success for prune
        if resp.status_code == 404:
            return
        self._raise_for_status(resp, "DeleteObject")

    def list_objects_v2(
        self,
        bucket: str,
        *,
        prefix: str = "",
        max_keys: int = 1000,
        continuation_token: str | None = None,
    ) -> tuple[list[S3ObjectInfo], str | None]:
        params: dict[str, str] = {
            "list-type": "2",
            "max-keys": str(max_keys),
        }
        if prefix:
            params["prefix"] = prefix
        if continuation_token:
            params["continuation-token"] = continuation_token

        resp = self._sign_and_send("GET", bucket, query_params=params)
        self._raise_for_status(resp, "ListObjectsV2")

        try:
            root = ET.fromstring(resp.text)
        except ET.ParseError as exc:
            raise S3CompatError("ListObjectsV2 returned invalid XML") from exc

        objects: list[S3ObjectInfo] = []
        for contents in root.findall("s3:Contents", _S3_XML_NS):
            key_el = contents.find("s3:Key", _S3_XML_NS)
            if key_el is None or not key_el.text:
                continue
            lm = contents.findtext("s3:LastModified", default="", namespaces=_S3_XML_NS)
            size_text = contents.findtext("s3:Size", default="0", namespaces=_S3_XML_NS)
            etag = contents.findtext("s3:ETag", default="", namespaces=_S3_XML_NS) or ""
            try:
                size = int(size_text or 0)
            except ValueError:
                size = 0
            objects.append(
                S3ObjectInfo(
                    key=key_el.text,
                    last_modified=lm or "",
                    size=size,
                    etag=etag.strip('"'),
                )
            )

        # Also accept un-namespaced XML (some servers)
        if not objects:
            for contents in root.findall("Contents"):
                key_el = contents.find("Key")
                if key_el is None or not key_el.text:
                    continue
                lm = contents.findtext("LastModified") or ""
                size_text = contents.findtext("Size") or "0"
                etag = contents.findtext("ETag") or ""
                try:
                    size = int(size_text)
                except ValueError:
                    size = 0
                objects.append(
                    S3ObjectInfo(
                        key=key_el.text,
                        last_modified=lm,
                        size=size,
                        etag=etag.strip('"'),
                    )
                )

        token = root.findtext(
            "s3:NextContinuationToken", default=None, namespaces=_S3_XML_NS
        )
        if token is None:
            token = root.findtext("NextContinuationToken")
        is_truncated = root.findtext(
            "s3:IsTruncated", default="false", namespaces=_S3_XML_NS
        )
        if is_truncated is None:
            is_truncated = root.findtext("IsTruncated") or "false"
        if str(is_truncated).lower() != "true":
            token = None
        return objects, token

    def list_all_objects(
        self, bucket: str, *, prefix: str = ""
    ) -> list[S3ObjectInfo]:
        out: list[S3ObjectInfo] = []
        token: str | None = None
        while True:
            batch, token = self.list_objects_v2(
                bucket, prefix=prefix, continuation_token=token
            )
            out.extend(batch)
            if not token:
                break
        return out
