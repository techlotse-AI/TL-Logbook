FROM nginx/nginx-unprivileged:1-alpine

# Refresh security fixes between upstream image rebuilds, then return to the
# upstream unprivileged UID. This image is scanned and published with the app.
USER root
RUN apk upgrade --no-cache
USER 101:101

HEALTHCHECK --interval=15s --timeout=3s --start-period=15s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1
