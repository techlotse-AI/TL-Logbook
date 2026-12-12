ARG APP_IMAGE=tl-logbook:test
FROM ${APP_IMAGE} AS production
FROM python:3.14-slim-trixie AS tools
COPY --from=production /usr/local/lib/python3.14/site-packages/ /usr/local/lib/python3.14/site-packages/
COPY requirements-dev.txt /tests/requirements-dev.txt
RUN python -m pip install --no-cache-dir --prefix=/test-tools -r /tests/requirements-dev.txt \
    && cp -r /usr/local/lib/python3.14/site-packages/pip /usr/local/lib/python3.14/site-packages/pip-*.dist-info /test-tools/lib/python3.14/site-packages/

FROM production
COPY --from=tools /test-tools/ /usr/local/
COPY tests /tests
ENV PYTHONPATH=/app \
    XDG_CACHE_HOME=/tmp/.cache
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "/tests"]
