# TL-Logbook

[![Production CI](https://github.com/techlotse-AI/TL-Logbook/actions/workflows/ci.yml/badge.svg)](https://github.com/techlotse-AI/TL-Logbook/actions/workflows/ci.yml)

A FastAPI dashboard for FOCA PDF logbook exports: flight-time totals, aircraft,
PIC, dual and XC analysis, airport maps, routes and recent flights. One signed
browser-session cookie selects each user's server-side summary. There are no
accounts or shared logbooks.

This is a personal analytics tool, never an operational aviation, licensing,
currency, legal-record or safety decision tool. Compare results with the original.

## Deployment

The production target is TLHPVSERV01, Ubuntu 24.04, at
`192.168.111.11:8082`. The public hostname is
`logbook.techlotse.cloud`, through the existing Cloudflare Tunnel and
NPM-ext (`192.168.200.200`). No inbound WAN forwards.

Use the Git-backed Komodo procedure in [the production runbook](docs/production.md).
The production file is [docker-compose.yml](docker-compose.yml).
It pulls validated images; it does not build on the production host.
Production cookies require HTTPS. Do not use a plain HTTP browser session for
production uploads.

The unprivileged Nginx frontend is intentional: it bounds multipart request size
before FastAPI spools files, limits upload rate/connections, supplies a proxy
health endpoint, and resolves the application after replacement. The application
has no published port and an internal Docker network. The separate parser service
runs the same validated application image with networking disabled. Each job receives
only PDF bytes over a private Unix socket and reads its input from an anonymous
temporary file. The API alone mounts session data and holds the signing key.

## Local validation

Requires Docker Engine/Desktop with Linux containers and Docker Compose v2.
From a POSIX shell in this checkout:

```sh
docker build --pull -t tl-logbook:test app
docker build -f tests/Dockerfile -t tl-logbook:tests .
docker build --pull --no-cache -t tl-logbook:web nginx
docker run --rm --network none --read-only --tmpfs /tmp:rw,noexec,nosuid,nodev,mode=1777 tl-logbook:tests
export APP_IMAGE=tl-logbook:test WEB_IMAGE=tl-logbook:web HOST_BIND_IP=127.0.0.1 HOST_PORT=18082 COMPOSE_PROJECT_NAME=gs01-local
docker compose -f docker-compose.yml -f compose.test.yml up -d --wait app web
docker compose -f docker-compose.yml -f compose.test.yml run --rm smoke
# Removes only this disposable test project's synthetic session data:
docker compose -f docker-compose.yml -f compose.test.yml down --volumes
```

`compose.test.yml` explicitly disables Secure cookies for loopback HTTP testing.
Never select it in a production Komodo stack. The tests construct synthetic PDFs;
no actual pilot records are stored in the repository.

## Usage and retention

Upload an Electronic FOCA paper-logbook PDF, wait for processing, then inspect
totals, aircraft tables and the map. Other PDF layouts and scanned images without
extractable text may be rejected. The dashboard is approximate analytics.
Use **Clear session** to delete the derived data when finished.
The [usage draft](docs/ghost-blog-post-tl-logbook-dashboard-v1.md) describes the UI.

Raw PDFs are deleted when parsing finishes or fails. Summaries expire after
24 hours from processing by default, including after application restart.
Expired summaries are not served; physical cleanup is hourly and at startup.
A stopped server cannot run cleanup. Session data and the cookie signing key
live in the `session-data` volume. Keep one Uvicorn worker and one replica:
state and concurrency coordination are in memory.

Leaflet is loaded from unpkg with SRI; map tiles are requested by the visitor's
browser from CARTO. See `/legal`. No application Internet egress is required.

## Configuration

Copy [.env.example](.env.example) for the available Compose settings.

| Variable | Default | Meaning |
| --- | --- | --- |
| HOST_BIND_IP / HOST_PORT | 192.168.111.11 / 8082 | Nginx host listener |
| APP_IMAGE | techlotse/tl-logbook-dashboard:stable | Validated application release; digest recommended initially |
| WEB_IMAGE | techlotse/tl-logbook-dashboard:nginx-stable | Patched, validated unprivileged Nginx; pin digest initially |
| SESSION_TTL_SECONDS | 86400 | Summary retention after processing |
| CLEANUP_INTERVAL_SECONDS | 3600 | Physical deletion interval |
| MAX_UPLOAD_BYTES | 83886080 | 80 MiB PDF; Nginx request limit is 81 MiB including framing |
| PARSE_TIMEOUT_SECONDS | 120 | Parser process timeout |
| MAX_CONCURRENT_PARSES | 2 | Global parser and upload intake limits, per process |
| MAX_SESSIONS | 500 | In-memory/persisted session capacity guard |

Keep positive numeric limits. Raising the upload limit requires coordinated
Nginx/NPM limits and tmpfs/memory sizing. Lowering it needs no Nginx change.
`COOKIE_SECURE=true` is enforced in production Compose.
`SESSION_SECRET` is optional for direct application use; normally a random key
is generated in `/data/.session_secret` with mode 0600. Do not put it in Git.

## CI and publishing

[Production CI](.github/workflows/ci.yml) runs on every PR, every main push,
manual dispatch and Monday at **03:23 UTC** (04:23 CET / 05:23 CEST).
Native amd64 and arm64 jobs build both images with refreshed base images; scheduled and
manual builds also disable the build cache.

Each architecture runs regression tests, an HTTP Compose smoke test, Bandit
source scanning, pip-audit, repository secret/dependency scanning, production
Dockerfile checks, and Trivy application/Nginx image scans. HIGH/CRITICAL image
findings block publishing, including findings without a vendor fix.
Full application/Nginx vulnerability reports and CycloneDX SBOMs are retained for
30 days. No blanket vulnerability allowlist is present.

Publishing runs only for successful main-branch validation, after both
architectures succeed. It loads the saved validated images rather than rebuilding.
Docker Hub tags are:
- `sha-<full-commit>-run-<run-id>-<attempt>-amd64` / `-arm64`
- `sha-<full-commit>-run-<run-id>-<attempt>` (multi-platform)
- `stable` and compatibility alias `latest` for the application
- `sha-<full-commit>-run-<run-id>-<attempt>-nginx` and `nginx-stable` for Nginx, with `-amd64` / `-arm64` variants

Unique tags are never reused by this workflow; administrators must still prevent
manual overwrites. The published manifest digest is recorded in the run summary
and a 90-day artifact. PRs cannot publish or use registry credentials.

Required GitHub Actions secrets: `DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN`.
Use a token limited to pushing this image. No production credentials belong in CI.
Dependabot checks app/test Python requirements, Docker base images and action
pins weekly. When a merge advances VERSION, successful main publication automatically
promotes the validated manifests to the version tag and its `-nginx` counterpart.
The matching GitHub release records the immutable digest pair, release notes and CI
run. A weekly rebuild refreshes stable tags. Versioned releases keep their digests.

## Security and operations

See [security review](docs/security-review.md) for findings and residual risks,
and [production runbook](docs/production.md) for backup, updates and rollback.
A successful build is not proof of deployment or a completed security sign-off.
No production deployment is performed by the workflows.

## License

Personal use only; see [LICENSE](LICENSE). Hosting/publishing is restricted to
the owner or separately authorized operators. Preserve the operational disclaimer.
