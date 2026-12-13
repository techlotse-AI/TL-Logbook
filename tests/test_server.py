import json
import os
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import server


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA_DIR", tmp_path)
    monkeypatch.setattr(server, "SESSION_ROOT", tmp_path / "sessions")
    monkeypatch.setattr(server, "COOKIE_SECURE", "true")
    monkeypatch.setattr(server, "_parse_slots", threading.BoundedSemaphore(2))
    server._sessions.clear()
    server.session_secret.cache_clear()
    with TestClient(server.app, base_url="https://testserver") as c:
        yield c
    server._sessions.clear()
    server.session_secret.cache_clear()


def session(client):
    client.get("/")
    sid = server.session_id_from_cookie(client.cookies.get(server.COOKIE_NAME))
    return server.get_or_create_session(sid)


def persist(state, owner="First pilot"):
    path = server.summary_path(state.session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    summary = server.empty_dashboard_summary()
    summary["meta"]["owner"] = owner
    summary["meta"]["is_empty"] = False
    path.write_text(json.dumps(summary))
    state.summary = summary
    state.status = "ready"
    return path


def test_health_does_not_create_cookie_or_session(client):
    for _ in range(5):
        response = client.get("/health")
        assert response.text == "ok"
        assert "set-cookie" not in response.headers
    assert server._sessions == {}


def test_signed_cookie_and_security_headers(client):
    response = client.get("/")
    cookie = response.headers["set-cookie"]
    assert "Secure" in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-frame-options"] == "DENY"
    sid = server.session_id_from_cookie(client.cookies.get(server.COOKIE_NAME))
    assert sid
    assert server.session_id_from_cookie(sid + "." + "0" * 32) is None
    assert server.session_id_from_cookie(sid + ".é") is None
    assert server.session_id_from_cookie("../bad." + "0" * 32) is None


def test_isolation_persistence_and_reset(client):
    state = session(client)
    path = persist(state)
    assert client.get("/api/dashboard").json()["meta"]["owner"] == "First pilot"
    server._sessions.clear()
    assert client.get("/api/dashboard").json()["meta"]["owner"] == "First pilot"
    with TestClient(server.app, base_url="https://testserver") as other:
        assert other.get("/api/dashboard").json()["meta"]["is_empty"] is True
        assert other.post("/api/reset").status_code == 200
    assert path.exists()
    assert client.post("/api/reset").status_code == 200
    assert not path.exists()
    assert client.get("/api/dashboard").json()["meta"]["is_empty"] is True


@pytest.mark.parametrize("status", ["uploading", "processing"])
def test_busy_session_rejects_upload_and_reset(client, status):
    state = session(client)
    state.status = status
    assert client.post("/api/reset").status_code == 409
    assert client.post("/api/upload", files={"file": ("x.pdf", b"%PDF-" + b"x" * 600)}).status_code == 409


def test_invalid_and_oversize_uploads_release_capacity(client, monkeypatch):
    state = session(client)
    for _ in range(4):
        response = client.post("/api/upload", files={"file": ("bad.pdf", b"x" * 600)})
        assert response.status_code == 400
        assert state.status == "error"
        assert not server.session_dir(state.session_id).exists()
    monkeypatch.setattr(server, "MAX_UPLOAD_BYTES", 512)
    assert client.post("/api/upload", files={"file": ("big.pdf", b"%PDF-" + b"x" * 600)}).status_code == 413
    assert not server.session_dir(state.session_id).exists()


def test_global_parser_capacity(client):
    assert server._parse_slots.acquire(False)
    assert server._parse_slots.acquire(False)
    try:
        assert client.post("/api/upload", files={"file": ("x.pdf", b"%PDF-" + b"x" * 600)}).status_code == 429
    finally:
        server._parse_slots.release()
        server._parse_slots.release()


def test_expiry_enforced_before_hourly_cleanup(client):
    state = session(client)
    path = persist(state)
    old = time.time() - server.SESSION_TTL_SECONDS - 10
    os.utime(path, (old, old))
    assert client.get("/api/dashboard").json()["meta"]["is_empty"] is True
    server._sessions.clear()
    assert client.get("/api/dashboard").json()["meta"]["is_empty"] is True
    server.cleanup_expired_sessions()
    assert not path.parent.exists()


def test_cleanup_preserves_active_upload(client):
    state = session(client)
    path = persist(state)
    state.status = "processing"
    old = time.time() - server.SESSION_TTL_SECONDS - 10
    os.utime(path, (old, old))
    server.cleanup_expired_sessions()
    assert path.exists()


def test_successful_processing_removes_pdf_and_releases_slot(client, monkeypatch):
    state = session(client)
    state.job_token = "job"
    folder = server.session_dir(state.session_id)
    folder.mkdir()
    pdf = folder / "input.pdf"
    pdf.write_bytes(b"%PDF-" + b"x" * 600)

    def parser(_state, _pdf, output, filename):
        output.write_text(json.dumps({"meta": {"owner": "Synthetic", "source_filename": filename}}))

    monkeypatch.setattr(server, "run_parser_subprocess", parser)
    assert server._parse_slots.acquire(False)
    server.process_upload(state.session_id, "job", pdf, "test.pdf")
    assert state.status == "ready"
    assert not pdf.exists()
    assert server.summary_path(state.session_id).exists()
    assert server._parse_slots.acquire(False)
    assert server._parse_slots.acquire(False)
    server._parse_slots.release()
    server._parse_slots.release()


def test_parser_failure_is_generic_and_cleans_up(client, monkeypatch):
    state = session(client)
    state.job_token = "job"
    folder = server.session_dir(state.session_id)
    folder.mkdir()
    pdf = folder / "input.pdf"
    pdf.write_bytes(b"%PDF-" + b"x" * 600)

    def parser(*args):
        raise RuntimeError("private parser details")

    monkeypatch.setattr(server, "run_parser_subprocess", parser)
    assert server._parse_slots.acquire(False)
    server.process_upload(state.session_id, "job", pdf, "test.pdf")
    assert state.message == server.GENERIC_PARSE_ERROR
    assert not folder.exists()


def test_subprocess_timeout(client, tmp_path, monkeypatch):
    script = tmp_path / "logbook_parser.py"
    script.write_text("import time; time.sleep(30)")
    monkeypatch.setattr(server, "APP_DIR", tmp_path)
    monkeypatch.setattr(server, "PARSE_TIMEOUT_SECONDS", 0.1)
    with pytest.raises(server.ParseError, match="too long"):
        server.run_parser_subprocess(session(client), tmp_path / "x.pdf", tmp_path / "out.json", "test.pdf")
