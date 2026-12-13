FROM python:3.14-slim-trixie AS build
WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --no-compile --only-binary=:all: -r requirements.txt \
    && pip uninstall -y pip

# The C++ base already provides glibc, OpenSSL, zlib, zstd and libstdc++.
# Install whole Debian library payloads together with their matching control
# records for Trivy's distroless dpkg scanner.
RUN apt-get update \
    && apt-get install -y --no-install-recommends --download-only --reinstall libbz2-1.0 libffi8 liblzma5 \
    && mkdir -p /runtime/var/lib/dpkg/status.d \
    && cd /var/cache/apt/archives \
    && for deb in libbz2-1.0_*.deb libffi8_*.deb liblzma5_*.deb; do \
         pkg="$(dpkg-deb -f "$deb" Package)" && \
         dpkg-deb -x "$deb" /runtime && \
         dpkg-deb -f "$deb" > "/runtime/var/lib/dpkg/status.d/$pkg" || exit 1; \
       done \
    && install -d -m 0700 -o 10001 -g 10001 /runtime/data /runtime/run/logbook

# Omit optional interactive terminal and database extensions and the pip
# bootstrap wheel. uuid.uuid4 uses the stdlib OS randomness implementation.
RUN cd /usr/local/lib/python3.14 \
    && rm -rf ensurepip \
    && rm -f lib-dynload/_curses*.so lib-dynload/readline*.so \
             lib-dynload/_sqlite3*.so lib-dynload/_dbm*.so \
             lib-dynload/_gdbm*.so lib-dynload/_uuid*.so lib-dynload/_tkinter*.so

FROM gcr.io/distroless/cc-debian13:nonroot
LABEL org.opencontainers.image.title="TL-Logbook-Dashboard" \
      org.opencontainers.image.description="Session-isolated FOCA logbook analytics dashboard" \
      org.opencontainers.image.source="https://github.com/techlotse-AI/TL-Logbook" \
      org.opencontainers.image.licenses="Personal-Use-Only"

ENV PATH=/usr/local/bin:/usr/bin:/bin \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/data
COPY --from=build /runtime/ /
COPY --from=build /usr/local/bin/python3.14 /usr/local/bin/python
COPY --from=build /usr/local/lib/libpython3.14.so.1.0 /usr/local/lib/
COPY --from=build /usr/local/lib/python3.14 /usr/local/lib/python3.14
WORKDIR /app
COPY server.py logbook_parser.py parser_client.py parser_worker.py ./
COPY static/ ./static/
EXPOSE 8000
USER 10001:10001
ENTRYPOINT []
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).read()"]
CMD ["python", "-m", "uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-proxy-headers", "--limit-concurrency", "32"]
