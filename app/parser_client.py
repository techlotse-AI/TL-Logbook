"""Relay one upload to the offline parser and return progress to the API."""
import json
import os
import shutil
import socket
import struct
import sys
import time
from pathlib import Path

from parser_worker import SOCKET_PATH


def connect():
    timeout = int(os.getenv("PARSE_TIMEOUT_SECONDS", 120))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.settimeout(timeout)
            sock.connect(SOCKET_PATH)
            sock.sendall(b"P")
            with sock.makefile("rb", buffering=0) as ack:
                status = ack.read(1) + ack.read(1)
            if status == b"OK":
                return sock
            if status != b"BS":
                raise RuntimeError("Parser unavailable")
        except BaseException:
            sock.close()
            raise
        sock.close()
        time.sleep(0.1)
    raise TimeoutError("Parser busy")


def parse(pdf, output, filename):
    with connect() as sock, pdf.open("rb") as src:
        with sock.makefile("rb") as response, sock.makefile("wb") as request:
            request.write(struct.pack("!Q", os.fstat(src.fileno()).st_size))
            shutil.copyfileobj(src, request)
            request.flush()
            while True:
                line = response.readline(128)
                fields = line.split()
                if fields == [b"REJECT"]:
                    return 3
                if len(fields) == 3 and fields[0] == b"PROGRESS" and all(f.isdigit() for f in fields[1:]):
                    print(line.decode("ascii").strip(), flush=True)
                    continue
                if len(fields) != 2 or fields[0] != b"RESULT" or not fields[1].isdigit():
                    raise ValueError("Invalid parser response")
                size = int(fields[1])
                if not 0 < size <= 64 * 1024 * 1024:
                    raise ValueError("Invalid result size")
                data = response.read(size)
                if len(data) != size:
                    raise EOFError("Incomplete parser response")
                summary = json.loads(data)
                summary["meta"]["source_filename"] = filename
                output.write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")
                return 0


if __name__ == "__main__":
    sys.exit(parse(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]))
