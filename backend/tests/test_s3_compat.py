"""MinIO-backed S3-compat adapter unit tests (mocked Minio client)."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from minio.error import S3Error

from app.fs.s3_compat import (
    S3CompatClient,
    S3CompatError,
    _parse_endpoint,
)


def _s3_error(*, status: int = 500, code: str = "InternalError", message: str = "boom"):
    response = SimpleNamespace(status=status)
    return S3Error(
        response,
        code,
        message,
        "/bucket",
        "req",
        "host",
        bucket_name="bucket",
    )


def test_parse_endpoint_aws_defaults():
    host, secure = _parse_endpoint("", "us-east-1")
    assert host == "s3.amazonaws.com"
    assert secure is True
    host2, secure2 = _parse_endpoint("", "eu-west-1")
    assert host2 == "s3.eu-west-1.amazonaws.com"
    assert secure2 is True


def test_parse_endpoint_custom_scheme():
    host, secure = _parse_endpoint("https://minio.local:9000", "us-east-1")
    assert host == "minio.local:9000"
    assert secure is True
    host2, secure2 = _parse_endpoint("http://minio.local:9000", "us-east-1")
    assert host2 == "minio.local:9000"
    assert secure2 is False
    host3, secure3 = _parse_endpoint("minio.local", "us-east-1")
    assert host3 == "minio.local"
    assert secure3 is True


def test_put_object_uses_minio():
    mock = MagicMock()
    client = S3CompatClient(
        access_key_id="AKIA",
        secret_access_key="secret",
        client=mock,
    )
    client.put_object("mybucket", "rubyquill/a/a.zip", b"zipdata")
    assert mock.put_object.called
    args, kwargs = mock.put_object.call_args
    assert args[0] == "mybucket"
    assert args[1] == "rubyquill/a/a.zip"
    assert kwargs["length"] == len(b"zipdata")
    assert kwargs["content_type"] == "application/zip"
    client.close()


def test_list_all_objects_maps_minio_objects():
    mock = MagicMock()
    mock.list_objects.return_value = [
        SimpleNamespace(
            object_name="rubyquill/demo/demo-1.zip",
            last_modified=datetime(2026, 1, 1, tzinfo=timezone.utc),
            size=12,
            etag='"abc"',
            is_dir=False,
        ),
        SimpleNamespace(
            object_name="rubyquill/demo/",
            last_modified=None,
            size=0,
            etag="",
            is_dir=True,
        ),
    ]
    client = S3CompatClient(
        access_key_id="AKIA",
        secret_access_key="secret",
        client=mock,
    )
    objs = client.list_all_objects("b", prefix="rubyquill/demo/")
    assert len(objs) == 1
    assert objs[0].key.endswith(".zip")
    assert objs[0].size == 12
    assert objs[0].etag == "abc"
    client.close()


def test_head_bucket_missing():
    mock = MagicMock()
    mock.bucket_exists.return_value = False
    client = S3CompatClient(
        access_key_id="AKIA",
        secret_access_key="secret",
        client=mock,
    )
    with pytest.raises(S3CompatError) as ei:
        client.head_bucket("missing")
    assert ei.value.status_code == 404
    client.close()


def test_put_object_maps_s3_error():
    mock = MagicMock()
    mock.put_object.side_effect = _s3_error(
        status=403, code="AccessDenied", message="nope"
    )
    client = S3CompatClient(
        access_key_id="AKIA",
        secret_access_key="secret",
        client=mock,
    )
    with pytest.raises(S3CompatError) as ei:
        client.put_object("b", "k", b"x")
    assert ei.value.status_code == 403
    assert "AccessDenied" in str(ei.value)
    client.close()


def test_delete_object_ignores_missing():
    mock = MagicMock()
    mock.remove_object.side_effect = _s3_error(
        status=404, code="NoSuchKey", message="gone"
    )
    client = S3CompatClient(
        access_key_id="AKIA",
        secret_access_key="secret",
        client=mock,
    )
    client.delete_object("b", "missing.zip")  # should not raise
    client.close()
