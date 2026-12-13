"""Offline PDF worker. Each accepted Unix connection gets a disposable interpreter."""
import ctypes
import json
import os
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SOCKET_PATH = "/run/logbook/parser.sock"
MAX_UPLOAD = int(os.getenv("MAX_UPLOAD_BYTES", 80 * 1024 * 1024))
MAX_JOBS = max(1, int(os.getenv("MAX_CONCURRENT_PARSES", 2)))
TIMEOUT = int(os.getenv("PARSE_TIMEOUT_SECONDS", 120))


def parse_one(reply):
    # No session filenames or paths cross the socket. Keep the input anonymous.
    # Keep anonymous input descriptors and process memory private to this job.
    if ctypes.CDLL(None, use_errno=True).prctl(4, 0, 0, 0, 0) != 0:  # PR_SET_DUMPABLE
        raise OSError(ctypes.get_errno(), "Cannot protect parser process")

    stream = sys.stdin.buffer
    size, = struct.unpack("!Q", stream.read(8))
    if not 0 < size <= MAX_UPLOAD:
        raise ValueError("Invalid input size")
    with tempfile.TemporaryFile() as pdf:
        while size:
            chunk = stream.read(min(size, 65536))
            if not chunk:
                raise EOFError("Incomplete PDF")
            pdf.write(chunk)
            size -= len(chunk)
        pdf.seek(0)
        from logbook_parser import parse_pdf_to_summary

        def progress(page, total):
            reply.write(f"PROGRESS {page} {total}\n".encode("ascii"))

        summary = parse_pdf_to_summary(Path(f"/proc/self/fd/{pdf.fileno()}"), "upload.pdf", progress)
    result = json.dumps(summary, ensure_ascii=False).encode()
    reply.write(f"RESULT {len(result)}\n".encode("ascii"))
    reply.write(result)


def serve():
    jobs = {}
    Path(SOCKET_PATH).unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(SOCKET_PATH)
        os.chmod(SOCKET_PATH, 0o600)
        listener.listen(MAX_JOBS + 8)
        listener.settimeout(0.25)
        while True:
            for proc, deadline in list(jobs.items()):
                if proc.poll() is not None:
                    del jobs[proc]
                elif time.monotonic() >= deadline:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    proc.wait()
                    del jobs[proc]
            try:
                conn, _ = listener.accept()
            except TimeoutError:
                continue
            with conn:
                conn.settimeout(1)
                try:
                    op = conn.recv(1)
                    if op == b"H":
                        conn.sendall(b"OK")
                    elif op == b"P" and len(jobs) < MAX_JOBS:
                        conn.sendall(b"OK")
                        conn.setblocking(True)
                        proc = subprocess.Popen(
                            [sys.executable, __file__, "job"], stdin=conn, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=True,
                        )
                        jobs[proc] = time.monotonic() + TIMEOUT
                    elif op == b"P":
                        conn.sendall(b"BS")
                except OSError:
                    continue


if __name__ == "__main__":
    if sys.argv[1:] == ["job"]:
        # Use a dedicated response descriptor. Native libraries can write to stdout.
        with os.fdopen(os.dup(0), "wb", buffering=0) as reply:
            try:
                parse_one(reply)
            except (ValueError, EOFError, struct.error):
                reply.write(b"REJECT\n")
    elif sys.argv[1:] == ["health"]:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(2)
            sock.connect(SOCKET_PATH)
            sock.sendall(b"H")
            sys.exit(0 if sock.makefile("rb").read(2) == b"OK" else 1)
    else:
        serve()
