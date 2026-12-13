# GS01-01 production runbook

Prepared for operator execution. No production deployment, DNS modification,
Komodo setting change, or host backup verification is implied by this document.

## Target and traffic path

`Internet -> Cloudflare Tunnel -> NPM-ext 192.168.200.200 -> TLHPVSERV01 192.168.111.11:8082 -> web:8080 -> app:8000`

Public hostname: **logbook.techlotse.cloud**.
TLHPVSERV01: Ubuntu 24.04 LTS, VLAN 111 TL-Public-Applications.
NPM-ext/cloudflared remain in VLAN 200 TL-Public-Edge.
Keep the existing Sunrise WAN1 policy routing and Kill Switch. No WAN forwards.
The app container uses an internal Docker network without Internet access.

## Before merge and first deployment

1. Review the PR. Require `Validate (amd64)` and `Validate (arm64)` under
   branch protection; do not bypass failed scans. Resolve all HIGH/CRITICAL
   findings or obtain separately reviewed, narrowly scoped, expiring exceptions.
2. In repository Settings > Secrets and variables > Actions, configure
   `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN`. Limit token scope to publishing
   `techlotse/tl-logbook-dashboard`. No production access token is needed.
3. After an approved merge, wait for **Production CI / Publish validated images**.
   Download both security artifacts and the published-image-digest artifact.
   Record the successful run URL, commit and manifest digest. If publishing fails,
   stop; do not deploy a previous unvalidated `latest` tag.
4. Record the patched Nginx digest published by that run (`nginx-stable`).
   Its maintained upstream base namespace is
   `nginx/nginx-unprivileged`, not the historical `nginxinc` namespace.
5. Confirm sufficient disk for Docker images, logs and the session volume;
   monitor usage. MAX_SESSIONS is not a filesystem byte quota. Reserve at least
   3 GiB RAM for this stack plus host/agent overhead and test representative PDFs.
6. In UniFi, permit NPM-ext `192.168.200.200 -> 192.168.111.11 TCP 8082`
   and use existing trusted management relationships for Komodo Periphery.
   Test blocked access from unauthorized zones and from the agent sandbox.
   Do not rely on UFW alone to filter Docker-published ports. Keep application
   and edge egress on the existing WAN1 fail-closed routing policy.

## Git-backed Komodo stack

Use the existing trusted Infrastructure-side Komodo UI. Installed Komodo version
was not inspected; field labels below follow current upstream documentation.

1. Settings > Providers: use Git provider `github.com`. This repository is public;
   no clone token is needed. If made private, use a read-only token for this repo.
2. For registry authentication, add/select a `docker.io` account with a **read-only**
   Docker Hub token. Keep it in Komodo's provider store. Do not use the CI push
   token in the application or grant the agent production credentials.
   Anonymous pulls work for public images, subject to registry limits.
3. Create Stack `tl-logbook-dashboard`, select existing Server **TLHPVSERV01**.
   Select Git repository source:
   - repository: `techlotse-AI/TL-Logbook`
   - branch: `main` (only after the reviewed commit is merged)
   - run directory: repository root
   - file path: `docker-compose.yml`
   - project name: `tl-logbook-dashboard`
4. Enter the values from `.env.example` in the Stack environment. Initially use:
   `APP_IMAGE=techlotse/tl-logbook-dashboard@sha256:<validated-manifest-digest>`
   and `WEB_IMAGE=techlotse/tl-logbook-dashboard@sha256:<validated-nginx-digest>`.
   Keep `HOST_BIND_IP=192.168.111.11`, `HOST_PORT=8082`.
   Never select `compose.test.yml`. No application secret needs to be entered.
5. Set **Auto Update OFF**, **Poll for Updates OFF** for the pinned first deployment,
   alerts ON, and deployment webhooks OFF. Save and inspect the rendered Compose.
   Confirm only web publishes a host port; no Docker socket or host paths are
   mounted except the read-only Git-sourced Nginx configuration.
6. With deployment approval, Pull/Deploy the stack. All three services must become
   healthy. The named volume is `tl-logbook-dashboard_session-data`; Docker
   initializes it from the image's /data directory owned by UID/GID 10001.
   The parser uses the same APP_IMAGE digest, a private tmpfs and a separate
   parser-socket volume. Verify its network mode is none and its only named
   mount is /run/logbook. An API-only container restart reconnects via that socket.
   Never use `down --volumes` on production for routine updates.

## NPM-ext and Cloudflare (operator approval required)

1. In NPM-ext, create/edit Proxy Host **logbook.techlotse.cloud**:
   scheme `http`, forward host `192.168.111.11`, forward port `8082`.
   Disable asset caching. WebSockets are not required.
   Advanced configuration:
   ```nginx
   client_max_body_size 81m;
   proxy_read_timeout 150s;
   proxy_send_timeout 150s;
   ```
2. Reuse the existing Cloudflare Tunnel. Add/update its published application
   route for `logbook.techlotse.cloud` to `http://192.168.200.200:80`,
   with HTTP Host Header `logbook.techlotse.cloud`. Reuse the current tunnel;
   do not replace other ingress entries or its catch-all. Set Cloudflare edge
   HTTPS redirect and bypass caching for this hostname. This route can create
   or update a DNS record: do it only after explicit approval.
3. With that HTTP tunnel-to-NPM hop, leave NPM **Force SSL OFF** to avoid redirect
   loops. Browser TLS terminates at Cloudflare. If the existing edge standard
   requires TLS to NPM, use `https://192.168.200.200:443` instead, select a valid
   NPM certificate for the hostname, set origin server name to
   `logbook.techlotse.cloud`, and retain certificate verification. Do not enable
   `noTLSVerify`.
4. Restrict NPM ingress to the existing cloudflared peer(s). At NPM, restore the
   client address from `CF-Connecting-IP` **only from those exact trusted peer
   addresses**, then forward a sanitized X-Forwarded-For chain. The cloudflared
   address is installation-specific and must be read from the existing setup.
   The app's Nginx trusts only `192.168.200.200/32`; it trusts no whole RFC1918
   range or public Cloudflare range.
5. Validate client-IP handling from two clients. Forged incoming X-Forwarded-For
   must not evade throttling. If not verified, disable real-IP rewriting in the
   app's Nginx and retain the more restrictive shared per-proxy limit.
6. Set a Cloudflare Access policy for named users if this is intended for
   personal/private use. The application itself has no login. Decide the intended
   public-access policy before opening the route.
7. Test a near-limit upload through Cloudflare; account upload limits, WAF and
   request timeouts may impose lower effective limits. Parsing is asynchronous,
   so the upload request does not wait for the entire parse.

## Acceptance checks

Run from the trusted operator context, then from an outside browser:

```sh
docker compose -p tl-logbook-dashboard -f docker-compose.yml ps
docker compose -p tl-logbook-dashboard -f docker-compose.yml logs --tail 100
curl --fail http://192.168.111.11:8082/healthz
curl --fail https://logbook.techlotse.cloud/healthz
curl -sSI https://logbook.techlotse.cloud/
```

The last HEAD request may return 405; inspect headers or use GET with
`curl -sS -D - -o /dev/null https://logbook.techlotse.cloud/`.
Confirm HTTP-only, Secure, SameSite=Lax cookie; no-store; frame denial; CSP.

Upload a synthetic/non-sensitive sample in browser A; totals and map must work.
Browser B must remain empty. Clear A and verify removal. Test rejected invalid
and oversized uploads and throttling. Recreate the app container and confirm
Nginx recovers without manual configuration changes. Perform a host reboot
test in an approved window. Confirm disk, memory and CPU stay acceptable.
Record deployed app and Nginx digests and screenshots/logs of the acceptance
checks in the private master tracking record.

## Backup and recovery

Existing host backups and Patchmon are reported as configured, but their contents,
retention and restore behavior have not been inspected here.

The app has **no database and no durable user records**. Its volume contains
temporary derived personal data plus `.session_secret`.
Recommended policy: exclude `tl-logbook-dashboard_session-data` from file-level
backups; back up Git/Komodo configuration and registry digest records instead.
A fresh empty volume is a valid recovery; users re-upload their original PDFs.

If VM/image-level backups necessarily include the volume, set and document
encrypted restricted storage, backup retention and deletion handling. Restore
into an isolated network with public ingress disabled; remove restored session
directories before enabling access. Restore tests must not resurrect expired
pilot data or silently extend the privacy notice's retention promise.

Recovery: restore Docker/Komodo configuration, check out the last reviewed
Compose revision, select the last known-good application **and Nginx** digests,
and deploy with an empty named volume. Validate health and two-browser isolation.
The random signing secret is regenerated; existing browser sessions expire.
No existing cloud data requires migration for this fresh deployment.

## Updates and rollback

Weekly CI refreshes both Debian runtime inputs, Python wheels and the Nginx base, then runs all gates on each architecture. Review the scan reports, inventory check and image sizes in the two security artifacts before promoting a new digest pair. A failed scheduled job needs investigation even when the older stable tags still serve traffic. Do not add Watchtower.
Initially keep Auto Update OFF. After successful deployment and recovery tests:
- To follow validated app releases, set APP_IMAGE to `:stable`, keep Nginx pinned
  to a tested digest, and enable Poll for Updates.
- After explicit operator approval, enable Auto Update and verify the installed
  Global Auto Update Procedure and its schedule. Coordinate it after backups
  and outside active uploads. Do not assume the upstream default procedure
  exists or runs in a particular timezone on this installation.
- To also update Nginx automatically, select the validated `nginx-stable` tag
  from the same Docker Hub repository. Both images pass CI together before
  publication; use matching immutable build tags/digests for coordinated manual
  rollouts. Do not follow the upstream Nginx tag directly in production.
- Monitor `/healthz` and the public HTTPS route using existing monitoring;
  healthchecks report failure but Docker does not restart a container merely
  because it is unhealthy. Alert and investigate.
- Rollback: disable Auto Update, restore the previous Git revision and both
  recorded image digests, redeploy, and repeat acceptance checks. Temporary
  in-flight uploads can be lost during a restart; users can retry.

Do not attach a Git push webhook that deploys new code before image validation.
CI has no production tokens; operators deploy through the trusted control plane.

## Upstream references checked 2026-12-10

- [Docker: test before push](https://docs.docker.com/build/ci/github-actions/test-before-push/)
- [Compose readiness and dependency restart](https://docs.docker.com/compose/how-tos/startup-order/)
- [Unprivileged Nginx image and registry migration](https://github.com/nginx/docker-nginx-unprivileged)
- [Komodo Git-backed Compose stacks](https://komo.do/docs/deploy/compose)
- [Komodo providers](https://komo.do/docs/configuration/providers)
- [Komodo automatic updates](https://komo.do/docs/deploy/auto-update)
- [NPM advanced configuration](https://nginxproxymanager.com/advanced-config/)
- [Cloudflare Tunnel routing](https://developers.cloudflare.com/tunnel/concepts/routing/)
- [Cloudflare origin parameters](https://developers.cloudflare.com/tunnel/reference/origin-parameters/)
- [Dependabot options](https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference)
- [Starlette multipart limits](https://starlette.dev/requests/)
