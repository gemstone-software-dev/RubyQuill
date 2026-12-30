"""Cloud backup orchestration + config + API tests."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.app_config import (
    DEFAULT_CLOUD_BACKUP_FREQUENCY_SECONDS,
    load_app_config,
    resolve_app_config,
    save_app_config,
    update_app_config,
)
from app.config import CloudBackupSettings, Settings
from app.fs.cloud_backup import (
    _object_key,
    clear_credentials,
    credentials_configured,
    load_credentials,
    normalize_object_prefix,
    run_cloud_backup,
    s3_project_segment,
    save_credentials,
)
from app.fs.s3_compat import S3CompatError, S3ObjectInfo
from app.main import app


def _patch_settings(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    import app.api.config_routes as config_api
    import app.api.projects as projects_api
    import app.fs.backup_restore as backup_mod
    import app.fs.cloud_backup as cloud_mod
    import app.fs.lock as lock_mod
    import app.fs.paths as paths_mod
    import app.fs.project as project_mod

    def _get() -> Settings:
        return settings

    for mod in (
        paths_mod,
        project_mod,
        lock_mod,
        backup_mod,
        cloud_mod,
        projects_api,
        config_api,
    ):
        if hasattr(mod, "get_settings"):
            monkeypatch.setattr(mod, "get_settings", _get)
    monkeypatch.setattr("app.config.get_settings", _get)


def test_resolve_cloud_backup_defaults():
    resolved = resolve_app_config({"projects_dir": "/tmp/rq"})
    cb = resolved["cloud_backup"]
    assert cb["enabled"] is False
    assert cb["keep"] == 14
    assert cb["frequency_seconds"] == DEFAULT_CLOUD_BACKUP_FREQUENCY_SECONDS
    assert cb["prefix"] == "rubyquill/"
    assert cb["path_style"] is True


def test_resolve_cloud_backup_normalizes_messy_prefix():
    resolved = resolve_app_config(
        {
            "projects_dir": "/tmp/rq",
            "cloud_backup": {"prefix": "//rubyquill///backups"},
        }
    )
    assert resolved["cloud_backup"]["prefix"] == "rubyquill/backups/"

    empty = resolve_app_config(
        {"projects_dir": "/tmp/rq", "cloud_backup": {"prefix": "///"}}
    )
    assert empty["cloud_backup"]["prefix"] == ""


def test_normalize_object_prefix():
    assert normalize_object_prefix("rubyquill/") == "rubyquill/"
    assert normalize_object_prefix("/rubyquill") == "rubyquill/"
    assert normalize_object_prefix("//a///b//") == "a/b/"
    assert normalize_object_prefix("") == ""
    assert normalize_object_prefix("   ") == ""
    assert normalize_object_prefix("\\rubyquill\\") == "rubyquill/"


def test_s3_project_segment_decodes_slug():
    assert s3_project_segment("Ashes%20of%20the%20Cinder%20Crown") == (
        "Ashes of the Cinder Crown"
    )
    assert s3_project_segment("Plain") == "Plain"
    # Decoded separators must not become extra key components
    assert s3_project_segment("A%2FB") == "A_B"


def test_object_key_uses_decoded_title_not_percent_slug():
    key = _object_key("rubyquill/", "Ashes%20of%20the%20Cinder%20Crown")
    assert key.startswith("rubyquill/Ashes of the Cinder Crown/")
    assert "%20" not in key
    assert "%2520" not in key
    assert key.endswith(".zip")

    # No leading slash when prefix is empty/messy
    key2 = _object_key("", "My%20Novel")
    assert not key2.startswith("/")
    assert key2.startswith("My Novel/")

    key3 = _object_key("//rubyquill//", "My%20Novel")
    assert key3.startswith("rubyquill/My Novel/")
    assert "//" not in key3


def test_cloud_backup_survives_save_round_trip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    xdg_config = tmp_path / "config"
    xdg_data = tmp_path / "data"
    xdg_config.mkdir()
    xdg_data.mkdir()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg_config))
    monkeypatch.setenv("XDG_DATA_HOME", str(xdg_data))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()

    save_app_config(
        {
            "projects_dir": str(tmp_path / "projects"),
            "cloud_backup": {
                "enabled": True,
                "bucket": "rq-backups",
                "frequency": "12h",
                "keep": 7,
                "endpoint": "https://minio.local",
            },
        }
    )
    # Unrelated update must not strip cloud_backup
    update_app_config({"user_name": "alice"})
    cfg = load_app_config(create_if_missing=False)
    cb = cfg["cloud_backup"]
    assert cb["enabled"] is True
    assert cb["bucket"] == "rq-backups"
    assert cb["keep"] == 7
    assert cb["frequency_seconds"] == 12 * 3600
    assert cb["endpoint"] == "https://minio.local"


def test_load_credentials(tmp_path: Path):
    path = tmp_path / "creds.toml"
    path.write_text(
        'access_key_id = "AKIATEST"\nsecret_access_key = "sekrit"\n',
        encoding="utf-8",
    )
    creds = load_credentials(path)
    assert creds.access_key_id == "AKIATEST"
    assert creds.secret_access_key == "sekrit"


def test_run_disabled(settings: Settings, project: dict):
    settings.cloud_backup = CloudBackupSettings(enabled=False)
    result = run_cloud_backup(project["slug"], settings=settings)
    assert result.status == "disabled"


def test_run_upload_skip_prune(
    settings: Settings, project: dict, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    creds = tmp_path / "creds.toml"
    creds.write_text(
        'access_key_id = "AKIATEST"\nsecret_access_key = "sekrit"\n',
        encoding="utf-8",
    )
    settings.cloud_backup = CloudBackupSettings(
        enabled=True,
        bucket="backups",
        prefix="rubyquill/",
        keep=2,
        credentials_file=str(creds),
        endpoint="https://s3.example.com",
    )

    stored: list[S3ObjectInfo] = []

    class FakeClient:
        def put_object(self, bucket, key, body, *, content_type="application/zip"):
            assert bucket == "backups"
            # Decoded title segment — never the %20 filesystem slug
            assert key.startswith("rubyquill/Test Manuscript/")
            assert "%20" not in key
            assert body
            # Upsert by key (mirrors S3 overwrite semantics)
            stored[:] = [o for o in stored if o.key != key]
            stored.append(
                S3ObjectInfo(
                    key=key,
                    last_modified=f"2026-01-01T00:00:{len(stored):02d}.000Z",
                    size=len(body),
                )
            )

        def list_all_objects(self, bucket, *, prefix=""):
            return list(stored)

        def delete_object(self, bucket, key):
            stored[:] = [o for o in stored if o.key != key]

        def close(self):
            pass

    fake = FakeClient()
    r1 = run_cloud_backup(project["slug"], force=True, settings=settings, client=fake)
    assert r1.status == "uploaded"
    assert r1.key
    assert len(stored) == 1

    # Unchanged watermark → skip
    r2 = run_cloud_backup(project["slug"], force=False, settings=settings, client=fake)
    assert r2.status == "skipped"

    # Force more uploads to exercise prune
    r3 = run_cloud_backup(project["slug"], force=True, settings=settings, client=fake)
    assert r3.status == "uploaded"
    r4 = run_cloud_backup(project["slug"], force=True, settings=settings, client=fake)
    assert r4.status == "uploaded"
    assert len(stored) == 2  # keep=2


def test_run_s3_error_soft(
    settings: Settings, project: dict, tmp_path: Path
):
    creds = tmp_path / "creds.toml"
    creds.write_text(
        'access_key_id = "AKIATEST"\nsecret_access_key = "sekrit"\n',
        encoding="utf-8",
    )
    settings.cloud_backup = CloudBackupSettings(
        enabled=True,
        bucket="backups",
        credentials_file=str(creds),
    )

    class BoomClient:
        def put_object(self, *a, **k):
            raise S3CompatError("boom", status_code=500)

        def close(self):
            pass

    result = run_cloud_backup(
        project["slug"], force=True, settings=settings, client=BoomClient()
    )
    assert result.status == "error"
    assert "boom" in result.detail


def test_api_cloud_backup_requires_lock(
    project: dict, settings: Settings, monkeypatch: pytest.MonkeyPatch
):
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)
    res = client.post(
        f"/api/projects/{project['slug']}/cloud-backup",
        json={"tab_id": "tab-nobody", "force": True},
    )
    assert res.status_code == 403


def test_api_cloud_backup_lock_holder(
    project: dict, settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _patch_settings(settings, monkeypatch)
    creds = tmp_path / "creds.toml"
    creds.write_text(
        'access_key_id = "AKIATEST"\nsecret_access_key = "sekrit"\n',
        encoding="utf-8",
    )
    settings.cloud_backup = CloudBackupSettings(
        enabled=True,
        bucket="backups",
        credentials_file=str(creds),
        keep=5,
    )

    client = TestClient(app)
    opened = client.post(
        f"/api/projects/{project['slug']}/open",
        json={"session_id": "sess-1", "tab_id": "tab-1"},
    )
    assert opened.status_code == 200
    assert opened.json()["mode"] == "read_write"

    class FakeClient:
        def put_object(self, *a, **k):
            pass

        def list_all_objects(self, *a, **k):
            return []

        def delete_object(self, *a, **k):
            pass

        def close(self):
            pass

    import app.fs.cloud_backup as cb_mod

    with patch.object(cb_mod, "_make_client", lambda *a, **k: FakeClient()):
        res = client.post(
            f"/api/projects/{project['slug']}/cloud-backup",
            json={"tab_id": "tab-1", "force": True},
        )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "uploaded"
    assert body.get("key")


def test_api_cloud_backup_test_endpoint(
    settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _patch_settings(settings, monkeypatch)
    settings.cloud_backup = CloudBackupSettings(
        enabled=True,
        bucket="backups",
        credentials_file=str(tmp_path / "missing.toml"),
    )
    client = TestClient(app)
    res = client.post("/api/config/cloud-backup/test")
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is False
    assert "not found" in body["detail"].lower() or "Credentials" in body["detail"]


def test_frequency_zero_resolves_on_demand():
    resolved = resolve_app_config(
        {
            "projects_dir": "/tmp/rq",
            "cloud_backup": {"frequency": "0s"},
        }
    )
    assert resolved["cloud_backup"]["frequency_seconds"] == 0
    assert resolved["cloud_backup"]["frequency"] in ("0s", "0")


def test_save_clear_credentials(
    settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    cred_path = tmp_path / "managed.credentials.toml"
    settings.cloud_backup = CloudBackupSettings(credentials_file=str(cred_path))
    _patch_settings(settings, monkeypatch)

    assert credentials_configured(settings) is False
    path = save_credentials("AKIATEST", "sekrit", settings=settings)
    assert path == cred_path
    assert path.is_file()
    if os.name != "nt":
        assert (path.stat().st_mode & 0o777) == 0o600
    assert credentials_configured(settings) is True
    loaded = load_credentials(path)
    assert loaded.access_key_id == "AKIATEST"
    assert loaded.secret_access_key == "sekrit"
    assert clear_credentials(settings=settings) is True
    assert credentials_configured(settings) is False


def test_api_credentials_put_delete_and_get_flag(
    settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    cred_path = tmp_path / "api.credentials.toml"
    settings.cloud_backup = CloudBackupSettings(credentials_file=str(cred_path))
    _patch_settings(settings, monkeypatch)
    client = TestClient(app)

    got = client.get("/api/config")
    assert got.status_code == 200
    cb = got.json()["config"]["cloud_backup"]
    assert cb["credentials_configured"] is False
    assert "credentials_file" not in cb

    put = client.put(
        "/api/config/cloud-backup/credentials",
        json={"access_key_id": "AKIATEST", "secret_access_key": "topsecret"},
    )
    assert put.status_code == 200
    assert put.json()["credentials_configured"] is True
    assert cred_path.is_file()

    got2 = client.get("/api/config")
    assert got2.json()["config"]["cloud_backup"]["credentials_configured"] is True
    blob = got2.text
    assert "topsecret" not in blob
    assert "AKIATEST" not in blob

    delete = client.delete("/api/config/cloud-backup/credentials")
    assert delete.status_code == 200
    assert delete.json()["credentials_configured"] is False
    assert not cred_path.is_file()
