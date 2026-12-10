# GS01-01 security and validation review

Review date: 2026-12-10. Baseline commit: `26ae70c23ec82ce1b679e0a37e01877ef72962d3`.
Repository: `techlotse-AI/TL-Logbook` (confirmed owner/name; the old local remote redirects here).
Project `sources/AGENT.md` was read as reference and left unchanged. No repository
AGENT.md/AGENTS.md was present at baseline. No production credentials were used.

## Remediated findings

| Finding | Change and evidence |
| --- | --- |
| Publishing rebuilt after scanning and published untested arm64 | Native amd64/arm64 validation; publication loads the exact saved images after both jobs pass |
| Monthly rebuild; no application regression suite or SBOM | Monday 03:23 UTC rebuild, PR/main/manual validation, synthetic parser/API/JS and proxy tests, CycloneDX artifacts |
| Only fixable CRITICAL blocked old CI | HIGH/CRITICAL now block, including unfixed; no suppressions or silent success |
| Overlapping upload/reset; unlimited parser processes | Per-session busy guard; parser and pre-multipart intake semaphores; one process/replica documented |
| Failed uploads retained directories and capacity | Cleanup and slot release on invalid, oversized, interrupted or parser-failed uploads |
| Non-atomic persisted summary writes | Atomic replace after job-token check |
| Expired summaries reloaded before periodic cleanup | Expiry checked before serving/reloading; cleanup protects active jobs |
| Malformed non-ASCII cookie signature could raise | Strict signature validation before constant-time comparison |
| HTTPS forwarding lost Secure cookie flag; raw forwarding trust | Force Secure in production; app does not trust proxy headers; Nginx trusts only NPM-ext |
| Broad private and Cloudflare client-IP trust | Restricted to 192.168.200.200/32; operator must verify sanitized tunnel/NPM chain |
| Shared caching and browser error handling | no-store personalized responses; clone before attempting JSON error parsing |
| Frontend lacked health/resource/security controls | Both services read-only, non-root, dropped caps, no-new-privileges, bounded tmpfs/memory/PIDs/logs and healthchecks |
| Stale Nginx namespace and fixable vulnerabilities | Maintained upstream namespace plus apk security refresh in a separately validated/published Nginx image |
| Runtime package manager and misleading vendored setuptools SBOM finding | pip removed from production image; test tools restored only in the disposable test image |
| Misleading subprocess isolation/privacy claims | Documentation explicitly describes shared UID/filesystem and raw-PDF deletion/summary retention |

## Local verification

Linux amd64 on Docker Desktop; production Ubuntu host was not contacted.
Python 3.14.11 in the image. 15 pytest tests and 2 Node tests pass.
Full Compose smoke passes with a real synthetic FOCA PDF: healthy app/proxy,
static/legal routes, headers, parsing/totals, two-session isolation, reset,
invalid PDF and oversized-body rejection. Both final images build successfully.

Bandit 1.9.4: 0 medium/high findings, 6 low findings, no skipped files.
pip-audit 2.10.1: no known vulnerabilities in the installed test/runtime environment.
Trivy repository dependency/secret scan: no findings. Both production Dockerfiles
pass HIGH/CRITICAL configuration scanning. Actionlint and git diff whitespace checks pass.
A CycloneDX application SBOM was generated locally.

Trivy 0.77-series scanner image:
`aquasec/trivy@sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36`.
Database snapshot: 2026-12-10. Results change as advisories and images change.

Final application scan: **47 HIGH, 0 CRITICAL**, all 47 HIGH entries have no
vendor fix in this Debian release. Also 55 MEDIUM, 68 LOW, 18 UNKNOWN package
findings. These are package/advisory pairs, not 47 distinct CVEs.
Patched Nginx scan: **0 vulnerabilities at all severities**.
The original nginxinc image had 26 HIGH and 1 CRITICAL; the maintained upstream
image still needed three BusyBox HIGH entries patched.

## Blocking findings

The application HIGH findings below **remain open**. No risk exceptions were
accepted on the owner's behalf. CI is expected to fail its application-image
gate and skip publishing until resolved. The same CVE may be attributed by
Debian to several binary packages built from one source package.

| Advisory | Affected installed packages | Status |
| --- | --- | --- |
| CVE-2025-69720 | libncursesw6, libtinfo6, ncurses-base, ncurses-bin | Unfixed; blocked |
| CVE-2026-119373 | libsqlite3-0 | Unfixed; blocked |
| CVE-2026-119374 | libsqlite3-0 | Unfixed; blocked |
| CVE-2026-119379 | libsqlite3-0 | Unfixed; blocked |
| CVE-2026-16742 | libsystemd0, libudev1 | Unfixed; blocked |
| CVE-2026-54369 | libacl1 | Unfixed; blocked |
| CVE-2026-76642 | bsdutils, libblkid1, liblastlog2-2, libmount1, libsmartcols1, libuuid1, login, mount, util-linux | Unfixed; blocked |
| CVE-2026-78408 | bsdutils, libblkid1, liblastlog2-2, libmount1, libsmartcols1, libuuid1, login, mount, util-linux | Unfixed; blocked |
| CVE-2026-78409 | bsdutils, libblkid1, liblastlog2-2, libmount1, libsmartcols1, libuuid1, login, mount, util-linux | Unfixed; blocked |
| CVE-2026-78410 | bsdutils, libblkid1, liblastlog2-2, libmount1, libsmartcols1, libuuid1, login, mount, util-linux | Unfixed; blocked |
| CVE-2026-9538 | perl-base | Unfixed; blocked |


Keep the current gate. Rebuild when fixed vendor packages arrive, or perform
a separate documented reachability review and obtain explicit risk acceptance
before adding any narrowly scoped exception with an expiry. Switching runtime
distributions or redesigning parser isolation was not done just to obtain a
green scanner result.

## Residual operational risks and unexecuted checks

- A parser subprocess shares the application UID and session volume. Container
  limits and the internal network reduce impact but do not sandbox one user's
  PDF from another user's files after a native parser compromise.
- One worker/replica is required. This is a small homelab service, not a horizontally
  scaled service. Restarts can interrupt uploads; users retry.
- Session count is not a byte quota; monitor volume capacity and rate limiting.
- NPM, Tunnel, TLS, client-IP sanitization, firewall paths, Cloudflare Access policy,
  public browser checks, monitoring, reboot, backup exclusion and restore remain
  operator validation tasks.
- Existing host backups may retain personal session data beyond application TTL.
  The runbook specifies exclusion or explicit backup retention/restore treatment.
- The application has no authentication. Browser session isolation does not
  authorize access to the public service; decide the Access policy before launch.
- Third-party Leaflet/CARTO requests remain in the browser and are disclosed in
  the legal page. SRI and CSP remain in place.
- Bandit low findings cover explicit subprocess use, cleanup/fallback exception
  handling and assertions. They are not hidden by blanket exclusions.
- Source secret detection covers the current checkout; a full Git-history secret
  audit and an interactive browser accessibility/visual review were not performed.
- Local architecture validation is amd64. Actual PR Actions results determine
  arm64 and hosted-runner status; do not infer success from local results.
- No registry credentials, production/DNS access, deployment, rollback execution,
  merge, branch-protection changes or Komodo Auto Update enablement occurred.

Recommended production sign-off: **NOT READY** pending the blocking scan findings
and the operator acceptance steps in [production.md](production.md).
