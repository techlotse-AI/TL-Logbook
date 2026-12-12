"""Exercise the hardened Nginx -> application path with synthetic data."""
import os
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

from test_parser import synthetic_pdf

base = os.environ["SMOKE_BASE_URL"]
with httpx.Client(base_url=base, timeout=15) as first, httpx.Client(base_url=base, timeout=15) as second:
    assert first.get("/healthz").text == "ok"
    assert not first.cookies
    home = first.get("/")
    assert home.status_code == 200
    assert home.headers["x-frame-options"] == "DENY"
    assert "no-store" in home.headers["cache-control"]
    assert first.get("/static/app.js").status_code == 200
    assert first.get("/legal").status_code == 200
    assert second.get("/api/dashboard").json()["meta"]["is_empty"]
    with tempfile.TemporaryDirectory() as folder:
        pdf = Path(folder) / "synthetic.pdf"
        synthetic_pdf(pdf)
        payload = pdf.read_bytes()

    def upload(client, filename):
        response = client.post("/api/upload", files={"file": (filename, payload, "application/pdf")})
        assert response.status_code == 200, response.text
        for _ in range(150):
            status = client.get("/api/status").json()
            if status["status"] in {"ready", "error"}:
                break
            time.sleep(0.1)
        assert status["status"] == "ready", status
        summary = client.get("/api/dashboard").json()
        assert summary["totals"]["total_minutes"] == 90, summary
        assert summary["meta"]["source_filename"] == filename, summary

    with httpx.Client(base_url=base, timeout=15) as third, ThreadPoolExecutor(max_workers=2) as pool:
        third.get("/").raise_for_status()
        one = pool.submit(upload, first, "first.pdf")
        two = pool.submit(upload, third, "third.pdf")
        one.result()
        two.result()
        assert first.post("/api/reset").status_code == 200
        assert third.get("/api/dashboard").json()["meta"]["source_filename"] == "third.pdf"
    assert second.get("/api/dashboard").json()["meta"]["is_empty"]
    assert first.get("/api/dashboard").json()["meta"]["is_empty"]
    response = first.post("/api/upload", files={"file": ("bad.pdf", b"bad" * 200, "application/pdf")})
    assert response.status_code == 400
    # Nginx rejects oversized bodies before application multipart parsing.
    response = first.post("/api/upload", content=b"x" * (82 * 1024 * 1024))
    assert response.status_code == 413
print("HTTP smoke passed: proxy, headers, assets, real PDF, isolation, reset, invalid/oversize upload")
