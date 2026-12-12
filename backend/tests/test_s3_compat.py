"""SigV4 / S3-compat client unit tests (mocked httpx)."""

from __future__ import annotations

from unittest.mock import MagicMock

import httpx
import pytest

from app.fs.s3_compat import S3CompatClient, S3CompatError, _sha256_hex


def _mock_response(status: int = 200, text: str = "", headers: dict | None = None):
    req = httpx.Request("GET", "https://example.com/")
    return httpx.Response(status, text=text, headers=headers or {}, request=req)


def test_put_object_signs_and_sends():
    mock = MagicMock()
    mock.request.return_value = _mock_response(200)
    client = S3CompatClient(
        access_key_id="AKIAEXAMPLE",
        secret_access_key="secretsecretsecretsecretsecretse",
        region="us-east-1",
        endpoint="https://s3.example.com",
        path_style=True,
        client=mock,
    )
    client.put_object("mybucket", "rubyquill/a/a.zip", b"zipdata")
    assert mock.request.called
    method, url = mock.request.call_args.args[:2]
    assert method == "PUT"
    assert "mybucket" in url
    assert "rubyquill/a/a.zip" in url
    headers = mock.request.call_args.kwargs["headers"]
    assert "Authorization" in headers
    assert headers["Authorization"].startswith("AWS4-HMAC-SHA256")
    assert "x-amz-date" in {k.lower() for k in headers} or "x-amz-date" in headers
    client.close()


def test_list_objects_parses_namespaced_xml():
    xml = """<?xml version="1.0"?>
    <ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">
      <Contents>
        <Key>rubyquill/demo/demo-20260101-000000Z.zip</Key>
        <LastModified>2026-01-01T00:00:00.000Z</LastModified>
        <Size>12</Size>
        <ETag>"abc"</ETag>
      </Contents>
      <IsTruncated>false</IsTruncated>
    </ListBucketResult>
    """
    mock = MagicMock()
    mock.request.return_value = _mock_response(200, text=xml)
    client = S3CompatClient(
        access_key_id="AKIA",
        secret_access_key="secret",
        endpoint="https://s3.example.com",
        client=mock,
    )
    objs, token = client.list_objects_v2("b", prefix="rubyquill/demo/")
    assert token is None
    assert len(objs) == 1
    assert objs[0].key.endswith(".zip")
    assert objs[0].size == 12
    client.close()


def test_head_bucket_raises_on_404():
    mock = MagicMock()
    mock.request.return_value = _mock_response(404, text="NoSuchBucket")
    client = S3CompatClient(
        access_key_id="AKIA",
        secret_access_key="secret",
        endpoint="https://s3.example.com",
        client=mock,
    )
    with pytest.raises(S3CompatError) as ei:
        client.head_bucket("missing")
    assert ei.value.status_code == 404
    client.close()


def test_sha256_hex_empty():
    assert _sha256_hex(b"") == (
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    )
