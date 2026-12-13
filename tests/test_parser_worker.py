import multiprocessing
import socket
import time

import parser_worker as worker


def test_worker_reaps_stalled_upload_and_releases_capacity(tmp_path, monkeypatch):
    path = str(tmp_path / "parser.sock")
    monkeypatch.setattr(worker, "SOCKET_PATH", path)
    monkeypatch.setattr(worker, "MAX_JOBS", 1)
    monkeypatch.setattr(worker, "TIMEOUT", 1)
    service = multiprocessing.get_context("fork").Process(target=worker.serve)
    service.start()
    try:
        with socket.socket(socket.AF_UNIX) as stalled:
            stalled.settimeout(5)
            for _ in range(100):
                try:
                    stalled.connect(path)
                    break
                except FileNotFoundError:
                    time.sleep(0.02)
            stalled.sendall(b"P")
            assert stalled.recv(2) == b"OK"
            with socket.socket(socket.AF_UNIX) as busy:
                busy.settimeout(3)
                busy.connect(path)
                busy.sendall(b"P")
                assert busy.recv(2) == b"BS"
            assert stalled.recv(1) == b""
        with socket.socket(socket.AF_UNIX) as next_job:
            next_job.settimeout(5)
            next_job.connect(path)
            next_job.sendall(b"P")
            assert next_job.recv(2) == b"OK"
            next_job.sendall(bytes(8))
            assert next_job.makefile("rb").readline() == b"REJECT\n"
    finally:
        service.terminate()
        service.join(5)
