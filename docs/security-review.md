# GS01-01 security and validation review

## v1.4.0 isolation and release

Compose runs the native parser in its own PID and network namespaces with networking
disabled, a read-only root, dropped capabilities and separate CPU, memory and PID
limits. The API mounts the parser socket read-only. Only the API mounts session data.
File paths, signing keys and original filenames stay in the API container. The worker
starts a disposable process for each job, bounds its input and lifetime and uses
anonymous tmpfs files. A compromised worker could disrupt parsing or affect jobs
submitted to that worker. Recreate it from the validated image after suspected compromise.
Public access, edge TLS, backups and host acceptance remain deployment decisions.

The release uses the app image for both API and parser and the paired Nginx image.
Both native validations include concurrent uploads through the real worker and a
check of its effective mounts, user, read-only root and network mode. A version
change on main releases the published manifests after both native jobs pass.

## R1 container remediation, 2026-12-12

Both native jobs in the [baseline run](https://github.com/techlotse-AI/TL-Logbook/actions/runs/48637842127) passed application and Compose tests and failed the application image scan. Both security archives were checksum-verified. Each app had 47 HIGH findings, 0 CRITICAL, 55 MEDIUM, 68 LOW and 18 UNKNOWN. The two architectures shared 11 unique HIGH CVEs. Each proxy had zero findings. The application build manifests recorded 120,760,268 compressed layer bytes on amd64 and 119,981,432 on arm64.

### Runtime decision

| Option | Compatibility and operational trade-off |
| --- | --- |
| Upgrade or prune Python slim | The baseline already upgraded Debian. Removing essential login, mount and Perl packages in place would leave a fragile package-managed system. |
| Copy a virtual environment into another slim image | Keeps the wheel ABI and omits build tools, but retains the base OS packages responsible for the gate failure. |
| Python on Alpine | Smaller OS with Trivy apk coverage. PyMuPDF documents the lack of arm64 musl wheels and known source-build failures. Maintaining a second PDF toolchain adds risk. [Wheel support](https://pymupdf.readthedocs.io/en/latest/installation.html) |
| Standard distroless Python | The inspected Debian 13 image supplies Python 3.13.5 and still includes SQLite, ncurses and libuuid. |
| Maintained hardened Python | Docker Hardened Images provide a glibc runtime but the registry required authentication during evaluation. Chainguard's public latest tag supported both architectures but would introduce a new distribution and interpreter lifecycle. [Docker's Python guide](https://hub.docker.com/hardened-images/catalog/dhi/python/guides) |
| **Selected** | Install the application wheels with official CPython 3.14 on Debian 13. Ship the interpreter and its installed distributions on the maintained distroless Debian 13 C++ base. Add three whole Debian runtime libraries for bzip2, ctypes and lzma with their original package records. Both architectures use the same recipe. [Distroless](https://github.com/GoogleContainerTools/distroless) |

The final image runs as UID/GID 10001 with the same session volume permissions. It has no shell or package manager. Installations use binary wheels only. The inventory check loads every retained CPython shared extension and checks every installed Python distribution/version and Debian package name against the full scan and CycloneDX SBOM. Trivy identified 17 Debian packages and 31 Python distributions on local amd64. The prior slim image had 87 and 31 respectively. An OS/PyPI inventory cannot certify every library compiled into CPython or a binary wheel. Track interpreter patch releases and the upstream MuPDF, PDFium and Pillow wheels.

The R1 local amd64 application scan on 2026-12-12 returned 0 CRITICAL, 0 HIGH, 27 MEDIUM, 12 LOW and 6 UNKNOWN. The local test image passed 16 pytest cases including a successful pdfplumber fallback. Both JavaScript tests and the two-upload Compose smoke passed. Each upload produced its own named result, a third session stayed empty, and resetting one session preserved the other. Docker inspection confirmed the configured UID, read-only root, dropped capabilities, no-new-privileges, memory, CPU and PID limits on both healthy services. Use the latest PR head's two native jobs for the deployable build decision.

### Disposition of the baseline HIGH findings

Each row below names the vulnerable facility and its application use. Debian trixie supplied no fixed version for any of the 11 findings at review time. Each affected binary package listed in the historical table below is excluded from the assembled runtime, including the optional CPython bindings where applicable. No reachability judgment bypasses the gate.

| Advisory | Runtime requirement and reachability | Vendor status |
| --- | --- | --- |
| CVE-2025-69720 | The application never invokes infocmp or opens a terminal UI. Omit ncurses and the curses/readline extensions. | [Debian ncurses](https://security-tracker.debian.org/tracker/CVE-2025-69720) |
| CVE-2026-119373, CVE-2026-119374 | SQLite FTS5 query/index processing. Sessions use files and in-memory state. No database or FTS input path. Omit SQLite and its binding. | [Debian sqlite3](https://security-tracker.debian.org/tracker/source-package/sqlite3) |
| CVE-2026-119379 | SQLite changeset processing. Neither parser nor session handler consumes SQLite changesets. Same removal. | [Debian sqlite3](https://security-tracker.debian.org/tracker/source-package/sqlite3) |
| CVE-2026-16742 | systemd-homed manages local logins. Uvicorn starts directly under the Compose init process. No homed service or device-management dependency. | [Debian systemd](https://security-tracker.debian.org/tracker/CVE-2026-16742) |
| CVE-2026-54369 | libacl pathname ACL functions. The service uses ordinary file ownership and mode bits and never edits POSIX ACLs. | [Debian acl](https://security-tracker.debian.org/tracker/CVE-2026-54369) |
| CVE-2026-76642, CVE-2026-78409, CVE-2026-78410 | Mount helper hooks, subdirectory mounts and bind-mount operations. Docker establishes the service mounts outside the application. Neither service invokes these operations. | [Debian util-linux](https://security-tracker.debian.org/tracker/source-package/util-linux) |
| CVE-2026-78408 | Namespace/cgroup operations in nsenter. No request or parser path launches nsenter. All nine util-linux binaries/libraries are omitted for these four CVEs. Python retains random UUID support without libuuid. | [Debian util-linux](https://security-tracker.debian.org/tracker/source-package/util-linux) |
| CVE-2026-9538 | Perl Archive::Tar. Uploads go to Python PDF parsers. Neither Perl nor tar extraction is required. Debian deferred a stable fix. | [Debian Perl](https://security-tracker.debian.org/tracker/CVE-2026-9538) |

### Isolation and maintenance

The native parser still shares UID 10001, the session signing secret and the session volume with the server. A subprocess timeout, dropped capabilities, a read-only root and container-wide limits bound some failure modes. They cannot isolate one session's files after native code compromise. A separate worker with private per-job input/output, no session volume and independent resource limits would provide that boundary. It adds an IPC protocol, cancellation, cleanup and recovery. Adding only a second container with the same volume would leave the core exposure. Retain the current model for an owner-reviewed limited audience. Reassess the worker before anonymous public intake.

The Monday 03:23 UTC rebuild pulls fresh base tags and reinstalls dependencies without the application build cache. Review failures and Dependabot updates for the two Dockerfiles and Python requirements. Check both native artifacts after every build. The publish job checks the two image archive checksums from each run, loads the saved images and assembles both manifests after the full matrix succeeds on main. Pin the resulting pair of manifest digests in production.

## Historical review, 2026-12-10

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
