ARG APP_IMAGE=tl-logbook:test
FROM ${APP_IMAGE}
USER root
COPY requirements-dev.txt /tests/requirements-dev.txt
RUN python -m ensurepip && python -m pip install --no-cache-dir -r /tests/requirements-dev.txt
COPY tests /tests
USER appuser
ENV PYTHONPATH=/app
ENV XDG_CACHE_HOME=/tmp/.cache
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "/tests"]
