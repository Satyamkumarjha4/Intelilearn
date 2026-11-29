# D1 — Deployment readiness and infrastructure security

## 1. Header

- **Stage:** D1, whole-system deployment readiness and infrastructure security. Target A: one VPS with Docker Compose and nginx. Target B: Vercel (Next.js) plus Render (Django, Celery worker, beat, Postgres, Key Value).
- **Agent:** `audit-deployment`, run as a general-purpose agent following `.claude/agents/audit-deployment.md`; Opus, effort high.
- **Baseline:** tag `audit-baseline-2026-11-21`, commit `c56dc680c3c238d948894a63bb2b21cc09182bcb`. `git diff --stat audit-baseline-2026-11-21 -- backend frontend sandbox docker-compose*.yml Makefile .github` is empty; the only differences in the working tree are `docs/audit/` and `prompt`.
- **Date:** 2026-11-29. **Mode:** none. I did not start Docker or a browser (X2 owns the stack). I took read-only `docker stats` samples of X2's running `socra-x2-*` containers (never the user's `lessoncrafter-*` ones) to ground the memory budget. No live calls; **live tokens and spend: 0 / $0.00.** No tracing variable was set.
- **Web research:** WebSearch and WebFetch with generic queries only (provider pricing and limits pages); no project or personal data was sent. Prices are as the providers' pages showed them on 2026-11-29 and are cited in §8.
- **Evidence files:** `docs/audit/2026-11-21/D1/` (`x2_stats_snapshot.txt`, `x2_stats_series.tsv`).

## 2. Summary

Socra has a careful application and no production shape. Nothing in the repo is a production edge, image, process definition, backup or alert, and the roadmap says so ("deployment is out of scope"). This report turns the backend's findings (B4), the security slices (B3a-g), F3, X1 and L1a into one launch plan.

1. **A single VPS with Docker Compose and nginx is the right first home** (go, once the blockers below are closed). It keeps the one-origin contract the code depends on (X1 §5.1), streams a lesson build for as long as it takes, runs the Chromium render check with no network at all, and costs a quarter to a half of the platform pair. A 4 vCPU / 8 GB machine in or near India is the comfortable size; 2 vCPU / 4 GB with swap is the floor (§5).
2. **Vercel plus Render is a no-go as the code stands** (D1-008, D1-009, D1-010): the browser-to-Django contract needs one origin, so Vercel must proxy `/api` through a function (300 s on Hobby, 800 s on Pro) that cuts every build stream and every long request; Render's public backend URL lets anyone skip the proxy and choose the address the limits count; media files cannot be shared between Render services without object storage; Render has no Indian region; and beat and the worker have no free tier (the free tier cannot host Socra at all). At launch scale it is about US$106 to 190 a month against about US$29 to 58 for a VPS (§7.8).
3. **The edge has to do work the app assumes someone else does** (D1-001): TLS and HSTS, the HTTP-to-HTTPS redirect, overwriting `X-Forwarded-For`, body caps, the SSE settings, per-address connection caps (B3d-004, B3e's 100-connection exhaustion), and closing `/admin/`, `/api/docs`, `/api/schema`, `/api/redoc` and the detailed health route.
4. **Staff surfaces need a gate at the edge before launch** (D1-002; B3f-001, B3a-007, B3a-017), and the obvious gate, HTTP Basic auth, breaks the console unless nginx strips the `Authorization` header: `CookieJWTAuthentication` ignores the cookie whenever any `Authorization` header is present.
5. **Containers can reach anything** (D1-003): Docker's published ports bypass ufw, and every container has egress to the internet, the host and the cloud metadata address. With B3g-001's confirmed popup and WebRTC escape from the render check, the network shape is part of the fix.
6. **Logs grow for ever and hold secrets** (D1-004): Docker's default log driver never rotates, and the logs carry OAuth codes, signed media URLs and the GIPHY key, against a Privacy page that promises 90 days.
7. **There is no release pipeline** (D1-005), so a rollback has nothing to roll back to; the frontend's public variables are baked in at build with localhost defaults (D1-006).

| Severity | Count | IDs |
|---|---|---|
| Critical | 0 | |
| High | 3 | D1-001, D1-002 (both targets), D1-009 (Target B only) |
| Medium | 6 | D1-003, D1-004, D1-005, D1-011 (both targets); D1-008, D1-010 (Target B only) |
| Low | 3 | D1-006, D1-007, D1-012 |
| Info | 2 | D1-013, D1-014 |

Deployment blockers are marked **[BLOCKER]** in the finding titles. The ordered VPS runbook is §6 (R1 to R31, merged with B4's 17 steps), the comparison and go/no-go are §7.9 and §7.10, and the full launch-blocker list (every report plus the roadmap) is §9. The nginx and compose texts in §6 are drafts that were not run (`nginx -t` and `docker compose config` are steps R13 and R15).

---

## 3. Findings

### D1-001 — [BLOCKER] There is no production edge: no TLS, HSTS, header, body-cap, forwarded-address, SSE or path-blocking configuration exists, and the app relies on one for each
- Severity: High (planned work: roadmap "Later: deployment"; it blocks launch)
- Confidence: Confirmed (searched the repo; read the proxy, the settings and compose)
- Category: deploy / security
- Where: repo-wide (no `nginx*`, Caddyfile or edge file: `find . -name 'nginx*' -not -path '*/node_modules/*'` is empty); `docker-compose.yml:115-158` (frontend 3000 and backend 8000 published, nothing in front); `frontend/app/api/[...path]/route.ts:13-16,36-45`; `backend/config/settings.py:308` (`NUM_PROXIES`), `:383-386` (cookie `Secure` from `AUTH_COOKIE_SECURE`), no `SECURE_*`; `backend/config/urls.py:13-24` (`/admin/`, `/api/schema`, `/api/docs`, `/api/redoc` always mounted)
- Evidence:
  ```
  // route.ts: "In production, a reverse proxy in front of Next must overwrite X-Forwarded-For with the real client
  // address, or append it to what the client sent ... With no proxy in front, a client that sends a single
  // X-Forwarded-For chooses its own address"
  const client = ClientAddress.of(request.headers.get("x-forwarded-for"), HOPS);   // Nth entry from the right
  body: hasBody ? await request.arrayBuffer() : undefined,                         // whole body in memory, no cap
  ```
  Django sets no HSTS, no SSL redirect and no proxy SSL header (B4-018); the Next app sends no security header (F3-002); the event stream sends `X-Accel-Buffering: no` and `Cache-Control: no-cache` (`lessons/views.py:762-764`) for an nginx that does not exist yet.
- Impact: every per-address limit (sign-up farming brake, code sends, login, webhook throttle) is only as good as the edge's `X-Forwarded-For` (B3a-001, B3a-012, B3c-007); without TLS the cookies cannot be `Secure` and `crypto.randomUUID()` is missing on the page, so staff money actions fail (X1 §5.3); without a body cap one visitor can make the Next process buffer tens of MB per request (F3-006); without path rules `/admin/` (no rate limit, B3a-007) and the full API map (B3a-014) are public the moment Django is reachable; without SSE settings an nginx default (`proxy_buffering on`, 60 s read timeout) either holds back the progress stream or cuts it.
- Recommended fix: the nginx configuration in §6.5, deployed with the production compose of §6.4, verified by the commands in each runbook step (`make probe-proxy` from inside the production backend container, `curl -sI` for headers and blocked paths, a 300 KB body answered 413). Keep it in the repo as `deploy/nginx/` with a CI step `nginx -t` in a throwaway container, and a small `tests/deploy/` script that runs the header and path checks against the e2e stack behind nginx. No app change is needed for the edge itself; the app-side companions are B4-002 (refuse insecure settings), F3-002 (headers from Next too), F3-006 (cap in the proxy too).
- Fix size: M
- Related: B4-018, F3-002, F3-006, F3-008, B3a-001, B3a-012, B3a-014, B3d-004, B3c-007, X1-012, X1 §5; roadmap launch checklist (`TRUSTED_PROXY_COUNT` and `make probe-proxy`)

### D1-002 — [BLOCKER] Staff surfaces need an edge gate before launch, and HTTP Basic auth in front of the console silently signs staff out unless nginx strips `Authorization`
- Severity: High (deployment half of B3f-001; the roadmap's staff two-factor is not built)
- Confidence: Likely (code read; the nginx behaviour is standard; not run, no stack)
- Category: security / deploy
- Where: `backend/accounts/authentication.py:20-32` (`CookieJWTAuthentication.authenticate`); `backend/config/urls.py:13` (`/admin/` on Django's port only; the Next proxy forwards only `/api/*`); `frontend/app/console/**` (pages) and `/api/console/*`; roadmap "Staff two-factor"
- Evidence:
  ```python
  def authenticate(self, request):
      header = self.get_header(request)
      if header is not None:
          return super().authenticate(request)   # simplejwt: a non-"Bearer" header gives None: anonymous
      raw_token = request.COOKIES.get(AuthCookies.ACCESS)   # never reached when any Authorization header exists
  ```
  A browser that passed an nginx `auth_basic` prompt sends `Authorization: Basic …` on every same-origin request, the Next proxy forwards every header (F3-014), so each `/api/console/*` call arrives anonymous and the console answers 404 (its contract for non-staff).
- Impact: today one stolen or reset staff password (an emailed code resets it, B3a-017) or a forged token (B3a-002) opens every learner's data and the irreversible erasure (B3f-001), the wallet adjust (B3c-004) and the model registry whose `base_url` can aim a key anywhere (B3f-003). The admin login has no throttle (B3a-007). The cheapest edge gates are an IP allow-list (impractical on a mobile or home connection whose address changes) and Basic auth, and Basic auth breaks the console as shown unless the header is removed.
- Recommended fix (ordered by what a solo founder can run):
  1. `/admin/` is never routed publicly. Reach it through an SSH tunnel (`ssh -L 8001:127.0.0.1:8000 deploy@host`, then `http://localhost:8001/admin/`). Keep `localhost` in the production `DJANGO_ALLOWED_HOSTS` for that (the port is ignored), and build with `NEXT_PUBLIC_DJANGO_ADMIN_URL` set to the tunnel URL so the console link never advertises a public admin (D1-006). Browsers treat `localhost` as a secure context, so the `Secure` admin cookies still work over the tunnel.
  2. `/console` and `/api/console/` behind nginx `auth_basic` with a long random password (bcrypt `htpasswd -B`), **plus `proxy_set_header Authorization "";`** in both locations (and the server's other `proxy_set_header` lines repeated there, because nginx drops inherited ones as soon as a location sets any), plus a fail2ban jail on nginx 401s. Same for `/api/docs`, `/api/schema`, `/api/redoc` if they stay mounted (better: mount them only when `DEBUG`, B3a-014). This is a second password, not two-factor.
  3. Better, when the founder is ready: a private network (Tailscale or WireGuard) and nginx `allow` for its range only on those locations, or Cloudflare Access if Cloudflare fronts the site.
  4. Staff two-factor in the app (roadmap) before a second staff account exists; one staff account until then (B4 step 8).
  - Tests: a `tests/accounts/test_authentication.py` case pinning the current rule ("a non-Bearer Authorization header means no cookie auth") so a change is deliberate, and a deploy smoke check: with the Basic password, `GET /api/console/overview` as staff is 200 (fails without the `Authorization ""` line).
- Fix size: S (edge) + L (two-factor, planned)
- Related: B3f-001, B3a-007, B3a-014, B3a-017, B3a-002, B3c-004, B3f-003, F3-011, F3-014, F3 §5 item 5; roadmap launch checklist "Staff two-factor"

### D1-009 — [BLOCKER for Target B] On Vercel plus Render the backend is a public URL, so anyone can skip the Next proxy, choose the address every limit counts, and reach the admin and API docs directly
- Severity: High (Target B only; Target A keeps Django private)
- Confidence: Likely (from the proxy code and how both platforms forward; not deployed)
- Category: security / deploy
- Where: `frontend/app/api/[...path]/route.ts` (`ClientAddress`, `EDGE_PROXY_HOPS`); `backend/config/settings.py:308` (`NUM_PROXIES` = `TRUSTED_PROXY_COUNT`); `backend/config/urls.py`
- Evidence: on Render a web service that Vercel can reach is reachable by everyone (a private service has no public address, and Vercel is outside Render's private network). Render's proxy appends the connecting address to `X-Forwarded-For`. A call from Vercel arrives as `<client>, <vercel egress>`; to count the client, `TRUSTED_PROXY_COUNT` must be 2. A direct call from an attacker with `X-Forwarded-For: <anything>` arrives as `<anything>, <attacker>`, and with `NUM_PROXIES=2` Django counts `<anything>`. With `TRUSTED_PROXY_COUNT=1` instead, every learner shares a handful of Vercel egress addresses and the per-address limits lock real people out.
- Impact: either the sign-up, code and login limits are bypassable at will (B3a-001's farming becomes free without IPv6 tricks), or everyone shares a bucket; and `/admin/` (no throttle), `/api/docs`, `/api/schema` and the detailed `/api/health` are public on the `onrender.com` host whatever the Vercel side does.
- Recommended fix (code, needed only for Target B): a `ProxyGate` middleware in `core/` that refuses any request without `X-Socra-Proxy: <PROXY_SHARED_SECRET>` (constant-time compare) except `/api/payments/webhooks/*` and `/api/health/live`, with the route handler adding the header; then `TRUSTED_PROXY_COUNT=2` and `EDGE_PROXY_HOPS=1` (Vercel's own `x-forwarded-for` holds the client); `/admin/` and the docs off when `DEBUG` is false. Tests: a request without the header gets 404; with it, the address counted is the one the proxy set; fail-without: remove the middleware. Or choose Target A.
- Fix size: M
- Related: B3a-001, B3a-012, B3c-007, B3a-007, B3a-014, B3e-005, X1 §5.1

### D1-003 — Containers can reach everything: Docker's published ports bypass ufw, and every container has egress to the internet, the host's ports and the cloud metadata address
- Severity: Medium (High while B3g-001 is open: the render check's popup and WebRTC egress are confirmed)
- Confidence: Likely (Docker's documented iptables behaviour; compose read; not run on a VPS)
- Category: security / deploy
- Where: `docker-compose.yml` (one default bridge network for all services, `ports:` on db, redis, backend and frontend bound to `${BIND_ADDRESS:-127.0.0.1}`); `graph/sandbox.py:79-86`; `sandbox/scripts/render-check.mjs`; B3g-001 probe P1
- Evidence:
  - Docker writes its own `nat`/`FORWARD` rules for every published port, ahead of ufw's `INPUT` chain, so a port published on `0.0.0.0` is reachable from the internet even with `ufw default deny incoming` (Docker's "Packet filtering and firewalls" page; the `DOCKER-USER` chain is the documented place for host rules). The dev default `BIND_ADDRESS=127.0.0.1` saves the dev stack; the comment invites `0.0.0.0`.
  - All services share one network, so the frontend container can open Postgres and Redis directly, and the worker, which runs the Chromium render check, has unrestricted egress. B3g-001's probe showed a scan-passing popup reaching an HTTP listener and WebRTC sending UDP from the worker's browser with the render check reporting `ok`.
  - On DigitalOcean, Hetzner Cloud, Vultr and Lightsail the instance metadata service answers on `169.254.169.254` to any process on the machine, containers included (a `GET` is enough on the first three; Lightsail and AWS need an IMDSv2 token only if v1 is switched off).
- Impact: one mistaken `BIND_ADDRESS=0.0.0.0` publishes an unauthenticated Redis (code execution through the pickle cache, B4-009) and Postgres to the internet behind a firewall that looks closed. From the render check, a request reaches the metadata service (user data, which a founder may have filled with secrets by cloud-init) and any service on the host or the compose network.
- Recommended fix (the compose of §6.4 and runbook step R10 do all of it):
  1. Publish only nginx (`80`, `443`). No `ports:` on db, redis, backend, frontend; reach the admin through an SSH tunnel to the backend's loopback port only if needed (`127.0.0.1:8000:8000` on the backend is acceptable; never `0.0.0.0`).
  2. Three networks: `edge` (nginx, frontend), `app` (frontend, backend, worker, beat), `data` with `internal: true` (backend, worker, beat, db, redis). The frontend is not on `data`.
  3. A `DOCKER-USER` rule set (persisted by a systemd unit or `iptables-persistent`): drop traffic from Docker bridges to `169.254.169.254`, to the host's own addresses except the published ports, and to RFC 1918 ranges outside the compose networks.
  4. Move the render check into its own container with `network_mode: none`, no secrets, read-only `sandbox/dist`, `mem_limit`, `pids_limit`, run as non-root (B3g-001 fix 1, B4-007 fix 1); the lessons worker hands it the code over a file or stdin through a tiny local queue, or (simplest interim) `SandboxRunner._run` runs the subprocess under `unshare -n` with a scrubbed `env=`.
  - Verification: from the host, `nmap -p 5432,6379,8000,3000 <public IP>` shows them closed; `docker compose exec frontend sh -c 'nc -zv db 5432'` fails; `docker compose exec worker curl -m 3 http://169.254.169.254/` fails; the render container `ip link` shows only `lo`.
- Fix size: M
- Related: B3g-001, B4-007, B4-009, B3f §"For B4/D1" item 5, B3f-003

### D1-004 — Logs are never rotated or expired, and they hold OAuth codes, signed media URLs and the GIPHY key; the Privacy page promises 90 days
- Severity: Medium
- Confidence: Likely (Docker's default `json-file` driver has no `max-size`; compose sets no `logging:`; log content from B4-014 and B3g-005)
- Category: deploy / privacy
- Where: `docker-compose.yml` (no `logging:` on any service); `backend/config/settings.py:422-427` (`LOGGING`); uvicorn access log (on by default); `httpx` INFO request lines (B3g-005); `frontend/content/legal/privacy.md:100` ("Server logs and AI request logs: kept for up to 90 days")
- Evidence: the json-file driver keeps one file per container that grows until the disk is full unless `max-size`/`max-file` are set in `daemon.json` or per service. Uvicorn's access line contains the full path and query (`/api/auth/oauth/google/callback?code=…&state=…`, `/api/media/{id}?exp=…&sig=…`); httpx logs each media-search URL with the GIPHY key in it (B3g-005, probe-confirmed). A future nginx access log in the default `combined` format records the same query strings.
- Impact: on a 40 to 80 GB VPS disk the logs of a busy worker fill the disk in weeks to months, and a full disk stops Postgres (it cannot write WAL) and Redis (AOF), which is an outage and a risk to the ledger. The logs keep bearer secrets (a signed media URL works for 6 hours; an OAuth code for minutes) and a third-party key for as long as the file lives, against a published 90-day promise.
- Recommended fix:
  1. `/etc/docker/daemon.json`: `{"log-driver": "local", "log-opts": {"max-size": "20m", "max-file": "5"}}` (the `local` driver compresses and rotates), then restart Docker; or a `logging:` anchor on every service in the production compose. That bounds each container to about 100 MB.
  2. nginx: a `log_format` that writes `$uri` (no query string) for every location, no request bodies anywhere, `access_log off` on `/api/payments/webhooks/` bodies (B3c §"For B4/D1": a captured Razorpay dispute body can be replayed) and logrotate at 14 days (`/etc/logrotate.d/nginx`, `rotate 14`, `daily`, `compress`).
  3. App: `uvicorn --no-access-log` (nginx has the access log), `logging.getLogger("httpx").setLevel("WARNING")` (B4-014 item 3), and the formatter of B4-014.
  4. A disk alert at 80% (§6.10) and `journald` capped (`SystemMaxUse=500M`).
  - Verification: `docker inspect -f '{{.HostConfig.LogConfig}}' <container>` shows the driver and options; `grep -c 'sig=\|code=' /var/log/nginx/access.log` is 0 after a sign-in and a lesson view.
- Fix size: S
- Related: B4-014, B3g-005, B3g-008, F2f-002, B3c §"For B4/D1"

### D1-005 — No release pipeline: CI builds only the development image for tests, so no versioned production image exists to deploy, scan or roll back to
- Severity: Medium
- Confidence: Confirmed (read `.github/workflows/ci.yml`)
- Category: deploy
- Where: `.github/workflows/ci.yml` (jobs `lint`, `test`, `on-failure`, `on-success`; `docker compose build backend` builds the dev image and discards it); no registry, no tag trigger, no deploy job
- Evidence: the only image build is `docker compose build backend` before the test run. Nothing builds the frontend image, tags an image with a commit, pushes it, scans it or records which commit is live.
- Impact: building on the VPS competes with the running app for memory (`next build` of this app needed more than 1.5 GB in F1's runs, the backend image installs Chromium); a failed build on the server leaves a half-updated stack; "roll back to the previous image tag" (B4 step 17) is impossible because images exist only as `<project>-backend:latest`; no image is ever scanned (B4-017).
- Recommended fix: a `release.yml` workflow on tags `v*` (and manual dispatch): build the `prod` targets of B4-001 for backend, frontend, the render-check image and the sandbox static bundle; tag each `ghcr.io/<owner>/socra-<svc>:<git sha>` and `:<version>`; run `trivy image --exit-code 1 --severity CRITICAL,HIGH --ignore-unfixed` and `uvx pip-audit` / `bun audit`; push to GHCR (free for the repo's own packages within GitHub's limits); write the digests into the release notes. The server's `.env.deploy` names the tag (`SOCRA_TAG=<sha>`); a deploy is `docker compose pull && …` (§6.8) and a rollback is the previous tag. The frontend build needs the public variables at build time (D1-006), so the workflow takes them from GitHub environment variables (not secrets: they are public by nature).
- Fix size: M
- Related: B4-001, B4-017, B4-012, D1-006

### D1-011 — The lesson harness cannot get a real CSP header from the edge: it is a `srcdoc` document whose policy lists the app's own origin, so the edge cannot tighten it and any path of the app loads into it as a script
- Severity: Medium (deployment side of F3-002 and F3-004; P2 `scriptsrc` confirmed in a browser by B3g's probe)
- Confidence: Confirmed (probe P2 by B3g/B3f; component and harness read)
- Category: security / deploy
- Where: `frontend/components/lessons/lesson-sandbox.tsx:36,51,99-100` (`HarnessBuilder(window.location.origin)`, `sandbox="allow-scripts"`, `srcDoc`); `sandbox/src/harness.html:7` (meta CSP `script-src __ASSETS__ 'unsafe-eval'`)
- Evidence: `__ASSETS__` is filled with the app's origin, so the harness allows a script from any path of the app (P2: "another path of the app origin loads as a script", `frameShows: "Probe\nSCRIPT-LOADED"`). A `srcdoc` frame also inherits the parent's CSP, so a strict app CSP at nginx (`script-src` without `'unsafe-eval'`) would break every lesson (F3-002's trap).
- Impact: the edge cannot give the app the CSP F3-002 asks for without breaking lessons, and cannot narrow the harness either; generated code that passed the scan can load app paths as scripts.
- Recommended fix: serve the harness and the runtime from their own origin, `sandbox.<domain>` (a separate registrable domain such as `<name>-usercontent.<tld>` is stronger and costs one more domain), as static files from nginx with this header on that server block only: `Content-Security-Policy: default-src 'none'; script-src 'self' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src https://<app domain>/api/media/ data:; font-src data:; connect-src 'none'; frame-src 'none'; form-action 'none'; base-uri 'none'; frame-ancestors https://<app domain>`; the app embeds `<iframe sandbox="allow-scripts" src="https://sandbox.<domain>/harness.html">` and talks to it by `postMessage` with an origin check. Then the app's own CSP at nginx or in `next.config.ts` can be strict (`frame-src https://sandbox.<domain>`, `frame-ancestors 'none'`). A code change in `LessonSandbox` and `HarnessBuilder` (F3-002's fix), plus one more DNS name and certificate (§6.2). Test: an e2e that a lesson renders under the enforced policy; a header test on the sandbox host.
- Fix size: M
- Related: F3-002, F3-004, B3g-002, B3g probe P2

### D1-008 — On Render the worker and the web service cannot share a disk, so every lesson image would be a 404 there without object storage
- Severity: Medium (Target B only; on the VPS one named volume solves it, B4-016)
- Confidence: Likely (Render's disk documentation read 2026-11-29; the media path read in B4-016 / B1g-033)
- Category: deploy
- Where: `backend/lessons/models.py:225` (`MediaAsset.file`, default storage), `config/settings.py:134` (`MEDIA_ROOT`), `lessons/views.py` `MediaView`
- Evidence: Render's disk page: "A persistent disk is accessible by only a single service instance", "You can't access a service's disk from any other service", "Adding a disk to a service prevents zero-downtime deploys", "You can't scale a service to multiple instances if it has a disk attached." The worker downloads and saves the file; the web process serves it.
- Impact: on Render, the web service never sees the worker's files (every lesson image 404, the row exists); a disk on the web service would also make every deploy a short outage.
- Recommended fix: `django-storages` with an S3-compatible bucket (Cloudflare R2 has a 10 GB free tier and no egress charge; Backblaze B2 is about US$7 per TB-month), `MediaView` checks the HMAC as now and answers a 302 to a short-lived presigned URL; the bucket private. A `STORAGES["default"]` switch from the environment keeps the VPS on the local volume. Tests: `MediaView` with an in-memory storage returns 302 to the storage URL for a valid signature and 403 otherwise.
- Fix size: M
- Related: B4-016, B1g-033

### D1-010 — On Vercel the `/api` proxy is a function: the build's event stream and long requests are cut at the function's maximum duration, bodies are capped at 4.5 MB, and every open stream is billed as a running function
- Severity: Medium (Target B only)
- Confidence: Likely (Vercel's limits page read 2026-11-29; the proxy code read; not deployed)
- Category: deploy / correctness
- Where: `frontend/app/api/[...path]/route.ts` (`export const dynamic = "force-dynamic"`, streams `upstream.body`); `backend/lessons/events.py` (one stream per build, 15 s heartbeat); `frontend/lib/run-events.ts` (EventSource)
- Evidence: Vercel's limits page: maximum duration with fluid compute "Hobby: 300s default and maximum. Pro and Enterprise: 300s default, 800s maximum", and "For request handlers, this includes time spent processing the request and sending the response, including streamed responses"; request bodies 4.5 MB; billing "provisioned memory time" for as long as the instance runs. A lesson build runs for minutes (B4-006, L1a timings), and the EventSource reconnects after a cut; after 30 minutes the access cookie is gone and the reconnect gets 401 (X1-012).
- Impact: the build screen's live steps stop at 5 minutes (Hobby) or 13 minutes (Pro) and fall back to the 4 s poll; each viewer of a build holds a function instance for the whole build; the Hobby plan is for "personal, non-commercial use", which a paid product is not, so Pro (US$20 a month per deploying seat) is the floor.
- Recommended fix: if Target B is chosen, set `maxDuration = 800` on the route handler (Pro), make the build screen tolerate a cut (it already polls), send `no-transform` on the stream (X1-012), and keep the console's 20 s model probe under the limit. Or serve `/api/runs/*/events` straight from the backend's host on a subdomain (needs CORS and cookie-domain changes, §7.2).
- Fix size: S (settings) to M (subdomain stream)
- Related: X1-012, B3d-004, F2b-008

### D1-006 — The frontend's public variables are baked into the bundle at build time, and their defaults point at localhost
- Severity: Low
- Confidence: Confirmed (read `next.config.ts`)
- Category: deploy
- Where: `frontend/next.config.ts:9-13`
- Evidence:
  ```ts
  process.env.NEXT_PUBLIC_BACKEND_URL ??= `http://localhost:${process.env.BACKEND_PORT ?? "8000"}`;
  process.env.NEXT_PUBLIC_DJANGO_ADMIN_URL ??= `${process.env.NEXT_PUBLIC_BACKEND_URL}/admin`;
  ```
  `NEXT_PUBLIC_*` values are inlined into the client bundle when `next build` runs; setting them on the running container changes nothing.
- Impact: an image built without them links the console's "open in admin" to `http://localhost:8000/admin` (harmless but broken), and an image built with the real value advertises the admin URL to every visitor (F3-016). One image cannot serve staging and production.
- Recommended fix: build with `NEXT_PUBLIC_DJANGO_ADMIN_URL` set to the tunnel address (`http://localhost:8001/admin/`, D1-002) or empty, and have the console hide the link when it is empty; pass both as build args in the release workflow; document them as build-time in `.env.example`. Test: a bun test that the console's admin link is absent when the variable is empty.
- Fix size: S
- Related: D1-002, D1-005, F3-016, B4 §5.2

### D1-007 — The VPS memory budget is not written anywhere and no service has a limit; on a small host the kernel, not the operator, decides what dies
- Severity: Low (it becomes Medium on a 4 GB host without the limits of §5)
- Confidence: Confirmed for the idle numbers (sampled from X2's running stack); Likely for the peaks (estimated from B4 and the audit compose's own limits)
- Category: deploy / performance
- Where: `docker-compose.yml` (no `mem_limit`, `cpus` or `pids_limit`); `docker-compose.audit.yml:43-65` (the only limits in the repo: backend 1 GB, worker 1 GB at concurrency 2, beat 256 MB, db 512 MB, redis 128 MB)
- Evidence (idle, X2's mock stack, dev images with `watchfiles`, `docker stats`, 2026-11-29; `D1/x2_stats_snapshot.txt`): backend (one uvicorn) 196 MiB; worker (concurrency 2) 413 MiB with 93 processes; beat 143 MiB; Postgres 96-100 MiB; Redis 4 MiB; `next start` (host process) 207 MB. Over 300 rounds (`D1/x2_stats_series.tsv`) the backend peaked at 287 MiB; no lesson build fell in the window, so the build and Chromium peaks are estimates (§5.1).
- Impact: with four uvicorn workers, a lessons worker at concurrency 3 and a Chromium per render check, a 4 GB host is at its limit; without limits the OOM killer picks the largest process, which can be Postgres (crash recovery and an outage) rather than the render check that caused it.
- Recommended fix: the budget and limits in §5 and §6.4 (`mem_limit` per service, `oom_score_adj` lower for db and redis, swap file sized to RAM/2, `vm.swappiness=10`), and `CELERY_WORKER_MAX_MEMORY_PER_CHILD` (B4-006).
- Fix size: S
- Related: B4-006, B4-004, F3-006

### D1-012 — The repo-root `token` file is readable by every user of the machine
- Severity: Low
- Confidence: Confirmed (`ls -la`; contents not read)
- Category: security
- Where: `/token` at the repo root (git-ignored), mode `0644`; `.env` and `.env.bak` are `0600`
- Evidence: `ls -la .env .env.bak token` prints `-rw-------` for both env files and `-rw-r--r--` for `token`.
- Impact: on a shared or multi-user workstation (or if the repo is ever copied to a server for a build) any local account can read the token. The `.env` files are already private.
- Recommended fix: `chmod 600 token`; on the server never clone with it; if it is a GitHub token, give it the narrowest scope and an expiry, and include it in the rotation list (§6.6).
- Fix size: S
- Related: §6.6

### D1-013 — Info: what already suits a production deployment (do not break)
- Severity: Info
- Confidence: Confirmed
- Category: deploy
- Evidence and notes:
  1. **Loopback by default.** Every published port binds to `BIND_ADDRESS` (default `127.0.0.1`), so the dev stack is not on the LAN.
  2. **Redis healthcheck and password wiring** already handle an optional `REDIS_PASSWORD` (`--requirepass` only when set; `REDISCLI_AUTH` in the probe) and AOF is on.
  3. **One origin.** The browser talks only to the Next origin; cookies are host-only, `HttpOnly`, `SameSite=Lax`, refresh scoped to `/api/auth`; no CORS exists to misconfigure (X1 §5.1, F3-017).
  4. **The event stream is proxy-aware**: `X-Accel-Buffering: no` and a 15 s heartbeat, so nginx needs only a long read timeout.
  5. **The forwarded-address design is right for an overwriting edge**: Next forwards exactly one entry, Django counts the last (`NUM_PROXIES=1`), and `probe_forwarded_header` exists (fix B1e-001 first so it can fail).
  6. **Secrets stay out of images**: the root `.env` is outside both build contexts; `.gitignore` covers `.env`, `.env.*`, `*.bak` and `token`.
  7. **Every fake refuses a `DEBUG=false` start** (B4-020).
- Fix size: n/a

### D1-014 — Info: time and time zone need nothing special
- Severity: Info
- Confidence: Confirmed (settings read)
- Category: deploy
- Evidence: `TIME_ZONE = "UTC"`, `USE_TZ = True`, `CELERY_TIMEZONE = TIME_ZONE`; learner days are computed in the learner's zone (`Profile.timezone`, default Asia/Kolkata) at activity time; nothing on beat fires at an IST boundary (B4-013, B4-020 item 3).
- Impact: none. Keep the host on UTC (`timedatectl set-timezone UTC`) with NTP on (`timedatectl set-ntp true`; `systemd-timesyncd` or `chrony`), so container clocks, logs and the Stripe signature window (±5 minutes, PL-08) agree. A host clock that drifts five minutes makes every Stripe webhook fail its timestamp check.
- Fix size: n/a

---

## 4. What's good (a deployment must not break these)

D1-013 lists them: loopback-only publishing, the optional Redis password wiring with AOF, the one-origin cookie design, the proxy-aware event stream (`X-Accel-Buffering: no`, 15 s heartbeat), the single-entry forwarded address, secrets outside both build contexts, and the fakes that refuse a `DEBUG=false` start. B4-020 lists the backend's (idempotent first-deploy commands, `credits_audit` as a restore check, timeouts on every outbound call, JSON-only Celery).

---

## 5. Sizing and the memory budget

### 5.1 What was measured

I could not run a load myself (no Docker for this stage). X2's mock stack was running, so I sampled it read-only with `docker stats --no-stream`, 300 rounds from 20:13 to 20:23 UTC (`D1/x2_stats_series.tsv`). These are **development images** (`watchfiles` parents, `uvicorn --reload`), so a production process is a little smaller.

| Container (X2 mock stack) | Idle RSS | Highest seen | Notes |
|---|---|---|---|
| backend (one uvicorn + reloader) | 196 MiB | 287 MiB, one core at 100% for a moment | a request burst from X2's journeys |
| worker (`--concurrency 2` + watchfiles) | 413 MiB, 93 processes | 414 MiB | no lesson build fell in the window, so no Chromium peak was captured |
| beat | 143 MiB | 143 MiB | loads all of Django to queue three tasks |
| db (Postgres 17) | 96 MiB | 100 MiB | tiny data set |
| redis | 4 MiB | 6 MiB | |
| `next start` (host process, production build) | 207 MB | — | from `ps` |

Not measured, and estimated from B4-006 and the audit compose limits: a Celery child during a lesson build (LangGraph state, prompts, parsed pages) at 250 to 400 MB, and a Chromium render check at 300 to 500 MB for up to `SANDBOX_RENDER_TIMEOUT_S` (180 s). Runbook step R24 measures it on the production box before launch.

### 5.2 What really limits concurrency

Not the CPU. One Quick check takes about 6,000 of Groq's 8,000 tokens per minute for gpt-oss-120b, per organisation (L1a-015), and the default chain falls to Gemini after that. Until the paid tiers and the registry's `rpm_limit` values are raised, more than two or three builds at once only wait on the provider's window. So start with **two lesson slots** and raise them when the provider limits rise.

### 5.3 Recommended sizes

| | Minimum (launch, up to a few dozen learners at once) | Comfortable (room for a spike and a deploy) |
|---|---|---|
| VPS | 2 vCPU, 4 GB RAM, 80 GB SSD | 4 vCPU, 8 GB RAM, 160 GB SSD |
| Swap | 4 GB file, `vm.swappiness=10` | 4 GB file, `vm.swappiness=10` |
| Web | uvicorn `--workers 3` (each serves one sync request at a time, B4-004), `mem_limit 900m` | `--workers 5`, `mem_limit 1.5g` |
| Worker, default queue (mail, payments, credits, purge) | `-Q celery -c 2`, `mem_limit 512m` | same |
| Worker, lessons queue | `-Q lessons -c 2 --max-tasks-per-child 50 --max-memory-per-child 800000 --time-limit 1500 --soft-time-limit 1200`, `mem_limit 1800m` (two children plus one Chromium) | `-c 3`, `mem_limit 3g` |
| Render check (after B3g-001's split) | `mem_limit 768m`, `pids_limit 256`, one at a time | `mem_limit 1g`, two at a time |
| Beat | `mem_limit 256m` | same |
| Postgres | `mem_limit 1g`; `shared_buffers=256MB`, `effective_cache_size=768MB`, `work_mem=8MB`, `maintenance_work_mem=64MB`, `max_connections=60` | `mem_limit 2g`; `shared_buffers=512MB`, `effective_cache_size=1536MB`, `work_mem=16MB`, `maintenance_work_mem=128MB`, `max_connections=100` |
| Postgres, both sizes | `random_page_cost=1.1`, `checkpoint_completion_target=0.9`, `wal_compression=on`, `idle_in_transaction_session_timeout=60s`, `log_min_duration_statement=500ms`, `shm_size: 256m` on the container | |
| Redis | `maxmemory 200mb`, `maxmemory-policy noeviction`, `appendfsync everysec`, `mem_limit 256m` | `maxmemory 400mb` |
| Next | `mem_limit 512m` (F3-006's body cap matters here) | `mem_limit 768m` |
| nginx | `mem_limit 64m` | same |
| Total | the limits add to about 6 GB of ceilings against 4 GB RAM plus 4 GB swap; the expected working set is about 2.8 to 3.3 GB | about 9.5 GB of ceilings, about 4.5 GB expected, against 8 GB |

Connections: 3 web processes, 4 Celery children, one checkpointer connection per running lesson, beat and the release job come to about 15 at the minimum size (B4-020 item 5), well inside 60. B3e's burst that exhausted 100 connections is cut at the edge by `limit_conn` (§6.5) and by fixing B3e-001. A pooler (pgbouncer) is not needed at this size.

On the minimum size, `oom_score_adj: -500` on db and redis makes the kernel kill a Chromium or a Celery child first. Raise the box before raising the lesson slots.

---

## 6. VPS launch runbook (draft)

This merges B4's 17-step backend checklist (B4 §7; "B4 step n" below) with the host, edge and operations steps. It assumes the code blockers of §9 part A have landed (production images, the deploy checks, the queue split, the render-check isolation, the health routes). Each step ends with how to know it worked. Never print an env file; check variables by name. `$C` means `docker compose -f /srv/socra/compose.prod.yml --env-file /srv/socra/.env.deploy`. `<domain>` is the bought domain; `$OWNER_EMAIL` is the owner's contact address (the `CONTACT_EMAIL` value), typed by the owner.

### 6.1 Provider, region and size (R1)

- Pick a provider with a region in India (DigitalOcean Bangalore, Vultr Mumbai/Bangalore/Delhi, AWS Lightsail Mumbai, Akamai/Linode Mumbai or Chennai) or, second best, Singapore. Size from §5.3. DigitalOcean lists a 2 vCPU / 4 GB Basic droplet at US$24 a month and 4 vCPU / 8 GB at US$48 (pricing page, 2026-11-29; the page does not say whether Bangalore is priced differently). Hetzner has no Indian region, and its Singapore prices rose in June 2026 (reported for CPX32, 4 vCPU / 8 GB: from 32.49 to 48.99 a month).
- Ubuntu 24.04 LTS, the provider's SSH-key option only (no root password), IPv4 and IPv6 on, and the provider's own firewall in front if it has one (same rules as ufw).
- Verify: from an Indian home or mobile connection, `mtr -rwc 20 <ip>` shows under about 50 ms to an Indian region (under about 90 ms to Singapore).

### 6.2 Domain, DNS and email (R2 to R4, owner; roadmap launch checklist)

- **R2 Domain.** Buy it (blocks launch, D3); DNS at the registrar or Cloudflare. Records: `A`/`AAAA` for the apex and `www` (nginx redirects `www` to the apex); `A`/`AAAA` for `sandbox.<domain>` (D1-011); `CAA 0 issue "letsencrypt.org"`. If Cloudflare proxies the site (orange cloud), see §6.5 "Cloudflare in front"; DNS-only is simpler at launch.
  - Verify: `dig +short <domain> A`, `AAAA` and `CAA` show the records from two resolvers (`@1.1.1.1`, `@8.8.8.8`).
- **R3 Brevo sender domain**, exactly as the roadmap lists: copy the records from Brevo (domain-ownership TXT, DKIM at `…_domainkey`, one SPF TXT at the root with Brevo's `include:` ending `~all`, DMARC `v=DMARC1; p=none; rua=mailto:<a mailbox you read>`), wait for "authenticated", then set `MAIL_BACKEND=brevo` and `MAIL_FROM=Socra <no-reply@<domain>>`. Move DMARC to `p=quarantine` after two to four weeks of clean reports.
  - Verify: a code sent to a Gmail, an Outlook and an `.ac.in` address arrives in the inbox; the headers show `spf=pass`, `dkim=pass`, `dmarc=pass` (roadmap U12); the mail-log row ends `sent`.
- **R4 Google OAuth client** (roadmap): consent screen In production with the owner's contact address, a Web client with the redirect URI exactly `https://<domain>/api/auth/oauth/google/callback` and the JavaScript origin `https://<domain>`; `AUTH_PROVIDERS_ENABLED=google`, `AUTH_PUBLIC_BASE_URL=https://<domain>`.
  - Verify: a real sign-in completes; PKCE is accepted; no "unverified app" screen; a school Workspace account works.

### 6.3 Host hardening (R5 to R12)

- **R5 Deploy user and SSH.**
  ```
  adduser --disabled-password --gecos "" deploy && usermod -aG sudo deploy
  install -d -m 700 -o deploy -g deploy /home/deploy/.ssh
  install -m 600 -o deploy -g deploy /root/.ssh/authorized_keys /home/deploy/.ssh/authorized_keys
  cat >/etc/ssh/sshd_config.d/10-socra.conf <<'EOF'
  PermitRootLogin no
  PasswordAuthentication no
  KbdInteractiveAuthentication no
  PubkeyAuthentication yes
  AllowUsers deploy
  MaxAuthTries 3
  X11Forwarding no
  EOF
  sshd -t && systemctl reload ssh
  ```
  Use an SSH key with a passphrase (or a hardware key, `ed25519-sk`); keep a second key in the password manager. Give `deploy` a sudo password.
  - Verify: from another terminal `ssh deploy@host` works before the root session is closed; `ssh root@host` and `ssh -o PubkeyAuthentication=no deploy@host` are refused; `sshd -T | grep -E '^(permitrootlogin|passwordauthentication) '` prints `no` twice.
- **R6 Firewall.**
  ```
  ufw default deny incoming && ufw default allow outgoing
  ufw limit 22/tcp && ufw allow 80/tcp && ufw allow 443/tcp && ufw enable
  ```
  ufw does not see Docker's published ports (D1-003), so the compose publishes only nginx, and R10 adds the `DOCKER-USER` rules.
  - Verify: `ufw status verbose`; from outside, `nmap -Pn -p- <ip>` lists only 22, 80 and 443 (again after R23).
- **R7 fail2ban.** `apt install fail2ban`; `/etc/fail2ban/jail.d/socra.conf` with `[sshd] enabled = true`, `[nginx-limit-req] enabled = true` (it reads nginx's error log for "limiting requests") and `[nginx-http-auth] enabled = true` for the Basic-auth locations. nginx's logs must be on the host (bind-mount `/var/log/nginx`).
  - Verify: `fail2ban-client status` lists the three jails; five wrong Basic-auth tries from a test address get it banned (`fail2ban-client status nginx-http-auth`).
- **R8 Security updates.** `apt install unattended-upgrades needrestart`; `dpkg-reconfigure -plow unattended-upgrades`; in `/etc/apt/apt.conf.d/52socra`: `Unattended-Upgrade::Automatic-Reboot "true"; Unattended-Upgrade::Automatic-Reboot-Time "21:30";` (03:00 IST; a reboot stalls running lessons for about ten minutes, B4-006, so pick the quietest hour). Hold Docker's own packages out of the unattended run (`Unattended-Upgrade::Package-Blacklist { "docker-ce"; "containerd.io"; };`) and update them by hand weekly, so the daemon never restarts under a running build.
  - Verify: `unattended-upgrade --dry-run -d 2>&1 | tail` shows the security origin; `/var/log/unattended-upgrades/` fills daily.
- **R9 Time, swap and kernel.**
  ```
  timedatectl set-timezone UTC && timedatectl set-ntp true
  fallocate -l 4G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
  printf 'vm.swappiness=10\nvm.overcommit_memory=1\n' > /etc/sysctl.d/90-socra.conf && sysctl --system
  ```
  (`vm.overcommit_memory=1` is what Redis asks for so its background save does not fail.)
  - Verify: `timedatectl` shows `System clock synchronized: yes` and `UTC`; `swapon --show`; `sysctl vm.swappiness`.
- **R10 Docker.** Docker Engine and the compose plugin from Docker's apt repository (not the distro's `docker.io`). `/etc/docker/daemon.json`:
  ```json
  {"log-driver": "local", "log-opts": {"max-size": "20m", "max-file": "5"},
   "live-restore": true, "userland-proxy": false, "no-new-privileges": true}
  ```
  **Docker group risk:** membership of `docker` is root on the host (any member can mount `/` into a container). Only `deploy` is in it and nobody else ever is; no container gets `/var/run/docker.sock` (so no Watchtower, Portainer or nginx-proxy that needs it); `deploy`'s key has a passphrase. Rootless Docker is safer but needs `net.ipv4.ip_unprivileged_port_start=80` and complicates the rules below; not worth it for a first launch.
  `DOCKER-USER` rules (D1-003), in a small systemd unit ordered after `docker.service`:
  ```
  iptables  -I DOCKER-USER -d 169.254.169.254 -j DROP                 # cloud metadata
  iptables  -I DOCKER-USER -i br-+ -d <host public IPv4> -j DROP     # containers to the host's own public address
  ip6tables -I DOCKER-USER -d fd00:ec2::254 -j DROP                  # AWS IPv6 metadata, if on Lightsail
  ```
  - Verify: `docker info --format '{{.LoggingDriver}} {{.LiveRestoreEnabled}}'` prints `local true`; `getent group docker` lists only `deploy`; after R23, `$C exec worker-lessons python -c "import urllib.request;urllib.request.urlopen('http://169.254.169.254/',timeout=3)"` fails.
- **R11 Layout and secrets on disk.**
  ```
  /srv/socra/                 deploy:deploy 750
    compose.prod.yml          (from the repo's deploy/ folder at the release tag)
    .env.deploy               SOCRA_TAG=<sha>, sizes; no secrets                                  640
    env/web.env worker.env beat.env release.env frontend.env db.env redis.env                    600 deploy:deploy
    nginx/  certbot/www/  backups/ (700)  bin/
  ```
  Each env file holds only what its service needs (B4 §5 marks W K B R F; beat needs no provider, mail or payment key; the frontend needs no secret at all; the render container gets none). Secrets never go into an image, a build argument, the repo, the output of `docker compose config` pasted anywhere (it prints resolved values), or shell history (`read -s VAR`, then write it with `printf`).
  - Verify: `stat -c '%a %U %n' /srv/socra/env/*.env` shows `600 deploy` on each; `docker history --no-trunc <image> | grep -ci 'secret\|password\|api_key'` is 0 (B4 step 1); `$C exec beat env | grep -c '_API_KEY\|STRIPE\|RAZORPAY\|BREVO'` is 0.
- **R12 Off-server backup target.** A bucket at a different provider (Cloudflare R2: 10 GB free, no egress charge; Backblaze B2: about US$7 per TB-month, with Object Lock), a key scoped to that one bucket, and an `age` key pair whose private half lives only in the password manager.
  - Verify: `rclone lsd socra-backup:` works with the scoped key, and the key cannot list another bucket.

### 6.4 Compose for production (R13)

A sketch for `deploy/compose.prod.yml` (the shape, not a file to copy blindly; digests are placeholders the release workflow fills):

```yaml
x-app: &app
  restart: unless-stopped
  security_opt: ["no-new-privileges:true"]
  cap_drop: [ALL]
  logging: {driver: local, options: {max-size: 20m, max-file: "5"}}
  image: ghcr.io/<owner>/socra-backend:${SOCRA_TAG}

networks:
  edge: {}
  app: {}
  data: {internal: true}          # no route out; db and redis live only here

volumes: {pgdata: {}, redisdata: {}, media: {}, beatdata: {}}

services:
  nginx:
    image: nginx:<stable>-alpine@sha256:<digest>
    restart: unless-stopped
    ports: ["80:80", "443:443"]           # the ONLY published ports
    volumes: [./nginx:/etc/nginx/conf.d:ro, ./certbot/www:/var/www/certbot:ro,
              /etc/letsencrypt:/etc/letsencrypt:ro, /var/log/nginx:/var/log/nginx]
    networks: [edge]
    depends_on: [frontend]
    mem_limit: 64m
    healthcheck: {test: ["CMD", "wget", "-qO-", "http://127.0.0.1/nginx-health"], interval: 30s}

  frontend:
    image: ghcr.io/<owner>/socra-frontend:${SOCRA_TAG}
    restart: unless-stopped
    user: "1000:1000"
    read_only: true
    tmpfs: [/tmp]
    env_file: [env/frontend.env]          # DJANGO_API_ORIGIN=http://backend:8000, EDGE_PROXY_HOPS=1; no secrets
    networks: [edge, app]
    mem_limit: 512m
    healthcheck: {test: ["CMD", "bun", "-e", "fetch('http://127.0.0.1:3000/api/session').then(r=>process.exit(r.ok?0:1))"], interval: 30s}

  release:                                 # one-shot: check, migrate as the owner role, seed the registry
    <<: *app
    restart: "no"
    profiles: [release]
    env_file: [env/release.env]
    command: sh -c "python manage.py check --deploy --fail-level ERROR && python manage.py bootstrap && exec python manage.py seed_registry"
    networks: [data, app]

  backend:
    <<: *app
    env_file: [env/web.env]
    command: sh -c "python manage.py check --deploy --fail-level ERROR && exec uvicorn config.asgi:application --host 0.0.0.0 --port 8000 --workers ${WEB_CONCURRENCY:-3} --lifespan off --no-access-log --timeout-graceful-shutdown 30 --timeout-keep-alive 75"
    ports: ["127.0.0.1:8000:8000"]         # loopback only, for the SSH-tunnel admin (D1-002)
    volumes: [media:/srv/media]
    networks: [app, data]
    stop_grace_period: 60s
    mem_limit: 900m
    healthcheck: {test: ["CMD", "python", "-c", "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health/live',timeout=3)"], interval: 30s, timeout: 5s}

  worker-default:
    <<: *app
    env_file: [env/worker.env]
    command: celery -A config worker -Q celery -c 2 -n default@%h --max-tasks-per-child 200 -l info
    networks: [app, data]
    stop_grace_period: 60s
    mem_limit: 512m
    healthcheck: {test: ["CMD-SHELL", "celery -A config inspect ping -d default@$$HOSTNAME -t 5"], interval: 60s, timeout: 15s}

  worker-lessons:
    <<: *app
    env_file: [env/worker.env]
    command: celery -A config worker -Q lessons -c ${LESSONS_CONCURRENCY:-2} -n lessons@%h --max-tasks-per-child 50 --max-memory-per-child 800000 --time-limit 1500 --soft-time-limit 1200 -l info
    volumes: [media:/srv/media]
    networks: [app, data]                  # app gives egress: model APIs, media search
    stop_grace_period: 120s
    mem_limit: 1800m
    healthcheck: {test: ["CMD-SHELL", "celery -A config inspect ping -d lessons@$$HOSTNAME -t 5"], interval: 60s, timeout: 15s}

  render:                                  # after the B3g-001 / B4-007 split: no network, no secrets
    image: ghcr.io/<owner>/socra-render:${SOCRA_TAG}
    restart: unless-stopped
    network_mode: none
    read_only: true
    tmpfs: [/tmp]
    user: "10001:10001"
    cap_drop: [ALL]
    pids_limit: 256
    mem_limit: 768m

  beat:
    <<: *app
    env_file: [env/beat.env]               # no provider, mail or payment keys
    command: celery -A config beat -l info --schedule /var/lib/beat/celerybeat-schedule
    volumes: [beatdata:/var/lib/beat]
    networks: [data]                       # beat only talks to Redis
    mem_limit: 256m                        # EXACTLY ONE: never `--scale beat=`, no replicas key

  db:
    image: postgres:17.<minor>-alpine@sha256:<digest>
    restart: unless-stopped
    env_file: [env/db.env]
    command: ["postgres", "-c", "shared_buffers=256MB", "-c", "effective_cache_size=768MB", "-c", "work_mem=8MB",
              "-c", "maintenance_work_mem=64MB", "-c", "max_connections=60", "-c", "random_page_cost=1.1",
              "-c", "wal_compression=on", "-c", "checkpoint_completion_target=0.9",
              "-c", "idle_in_transaction_session_timeout=60s", "-c", "log_min_duration_statement=500ms"]
    volumes: [pgdata:/var/lib/postgresql/data]
    networks: [data]
    shm_size: 256m
    mem_limit: 1g
    oom_score_adj: -500
    healthcheck: {test: ["CMD-SHELL", "pg_isready -U $$POSTGRES_USER -d $$POSTGRES_DB"], interval: 10s}

  redis:
    image: redis:7.4.<patch>-alpine@sha256:<digest>
    restart: unless-stopped
    env_file: [env/redis.env]
    command: ["sh", "-c", "exec redis-server --appendonly yes --appendfsync everysec --requirepass \"$$REDIS_PASSWORD\" --maxmemory 200mb --maxmemory-policy noeviction"]
    volumes: [redisdata:/data]
    networks: [data]
    mem_limit: 256m
    oom_score_adj: -500
    healthcheck: {test: ["CMD-SHELL", "REDISCLI_AUTH=$$REDIS_PASSWORD redis-cli ping | grep -q PONG"], interval: 10s}
```

Notes: `/api/health/live` and the `lessons` queue route are code from B4-014 and B4-006 (until they land, the healthcheck can call `/api/auth/providers`, and one worker serves the default queue with `-c 3`); `MEDIA_ROOT=/srv/media` in `web.env` and `worker.env` (B4-016); the frontend is not on `data` (D1-003). The dev compose's `sandbox-build` service disappears: the runtime is baked into the images (B4-001). nginx publishes IPv6 too when Docker's IPv6 is on; otherwise run nginx with `network_mode: host`.

- Verify: `$C config --quiet` exits 0 (never run it without `--quiet` where others can see); `$C ps` shows every service `healthy`; `$C ps -q beat | wc -l` is `1`; `docker network inspect socra_data -f '{{.Internal}}'` is `true`; `$C exec frontend sh -c 'nc -zw2 db 5432'` fails.

### 6.5 nginx (R14, R15)

**R14 TLS with certbot and renewal.** Certbot on the host (`apt install certbot`), webroot mode into the bind-mounted `/srv/socra/certbot/www`, first with only the port-80 server block loaded:
```
certbot certonly --webroot -w /srv/socra/certbot/www -d <domain> -d www.<domain> -d sandbox.<domain> \
  --email "$OWNER_EMAIL" --agree-tos --no-eff-email
printf '#!/bin/sh\ndocker compose -f /srv/socra/compose.prod.yml exec -T nginx nginx -s reload\n' \
  > /etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh && chmod 755 /etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh
```
The distro package installs a `certbot.timer` that tries a renewal twice a day.
- Verify: `certbot renew --dry-run` succeeds; `systemctl list-timers certbot.timer`; `echo | openssl s_client -connect <domain>:443 -servername <domain> 2>/dev/null | openssl x509 -noout -enddate`.

**R15 The server blocks** (`/srv/socra/nginx/socra.conf`, a draft):

```nginx
# Key for the limits: the IPv4 address, or the first four groups of an IPv6 address (the /64 a home or phone gets;
# B3a-001). The regex misses an address whose prefix is itself compressed with "::"; that one keys on itself.
map $remote_addr $client_key {
    "~^(?<p64>[0-9a-f]+:[0-9a-f]+:[0-9a-f]+:[0-9a-f]+):" $p64;
    default $remote_addr;
}
# Generous per-address numbers: school labs and Indian mobile carriers put many learners behind one address (CGNAT).
limit_req_zone  $client_key zone=api:20m  rate=20r/s;
limit_req_zone  $client_key zone=auth:10m rate=30r/m;    # login, verify, reset, refresh, oauth (Django: 20/min)
limit_req_zone  $client_key zone=code:10m rate=10r/m;    # sends a code: register, resend, forgot
limit_req_zone  $client_key zone=hook:10m rate=10r/s;    # webhooks; the provider retries a 429
limit_conn_zone $client_key zone=perip:10m;
limit_conn_zone $client_key zone=sse:10m;
limit_req_status 429;  limit_conn_status 429;

# Access log without query strings: no OAuth code, no signed media URL, no key (D1-004).
log_format socra '$remote_addr - [$time_iso8601] "$request_method $uri $server_protocol" $status $body_bytes_sent '
                 '$request_time "$http_user_agent"';

upstream next { server frontend:3000; keepalive 32; }

server {                                   # port 80: ACME and the redirect only
    listen 80; listen [::]:80;
    server_name <domain> www.<domain> sandbox.<domain>;
    location /.well-known/acme-challenge/ { root /var/www/certbot; }
    location = /nginx-health { access_log off; return 200 "ok\n"; }
    location / { return 301 https://$host$request_uri; }
}

server {                                   # www -> apex
    listen 443 ssl; listen [::]:443 ssl; http2 on;
    server_name www.<domain>;
    ssl_certificate /etc/letsencrypt/live/<domain>/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/<domain>/privkey.pem;
    return 301 https://<domain>$request_uri;
}

server {
    listen 443 ssl; listen [::]:443 ssl; http2 on;
    server_name <domain>;
    ssl_certificate     /etc/letsencrypt/live/<domain>/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/<domain>/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_session_cache shared:TLS:10m; ssl_session_timeout 1d; ssl_session_tickets off;
    server_tokens off;

    access_log /var/log/nginx/access.log socra;
    client_header_timeout 15s; client_body_timeout 15s; send_timeout 30s; keepalive_timeout 65s;
    client_max_body_size 1m;   # the largest real body: a 30-answer quiz submit with long Hindi answers (about 0.9 MB)

    # Headers (F3 §5). Until D1-011 moves the lesson harness to its own origin the CSP stays Report-Only, because the
    # srcdoc harness inherits this page's policy and needs 'unsafe-eval' (F3-002's trap).
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;
    add_header Permissions-Policy "camera=(), microphone=(), geolocation=(), payment=(self \"https://checkout.razorpay.com\")" always;
    add_header X-Frame-Options "DENY" always;
    add_header Content-Security-Policy-Report-Only "default-src 'self'; script-src 'self' 'unsafe-inline' https://challenges.cloudflare.com https://checkout.razorpay.com; frame-src 'self' https://sandbox.<domain> https://challenges.cloudflare.com https://api.razorpay.com; connect-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; font-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'" always;
    proxy_hide_header X-Powered-By;

    gzip on; gzip_comp_level 5; gzip_min_length 1024; gzip_vary on; gzip_proxied any;
    gzip_types text/css application/javascript application/json image/svg+xml text/plain;    # never text/event-stream

    proxy_http_version 1.1;
    proxy_set_header Connection "";
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $remote_addr;      # OVERWRITE: one entry, the real client (EDGE_PROXY_HOPS=1)
    proxy_set_header X-Forwarded-Proto https;
    proxy_connect_timeout 5s; proxy_send_timeout 30s; proxy_read_timeout 60s;
    limit_conn perip 60;

    # Staff surfaces (D1-002): never public, or behind a second password with the header stripped.
    location ^~ /admin/        { return 404; }           # the admin goes through the SSH tunnel only
    location ~ ^/api/(docs|schema|redoc)$ { return 404; }
    location = /api/health     { return 404; }           # the detailed one stays internal (B3e-005)
    location ^~ /console {
        auth_basic "Staff"; auth_basic_user_file /etc/nginx/conf.d/staff.htpasswd;
        proxy_set_header Authorization "";               # or CookieJWTAuthentication ignores the cookie
        proxy_pass http://next;
    }
    location ^~ /api/console/ {
        auth_basic "Staff"; auth_basic_user_file /etc/nginx/conf.d/staff.htpasswd;
        proxy_set_header Authorization "";
        limit_req zone=api burst=40 nodelay;
        proxy_pass http://next;
    }

    # Sign-in and codes.
    location ~ ^/api/auth/(register|verify/resend|password/forgot)$ {
        limit_req zone=code burst=5 nodelay; client_max_body_size 16k; proxy_pass http://next;
    }
    location ~ ^/api/auth/(login|verify|password/reset|refresh|oauth/) {
        limit_req zone=auth burst=20 nodelay; client_max_body_size 16k; proxy_pass http://next;
    }

    # Payment webhooks: raw body untouched, no auth, no body logging, the app's own 256 KB cap (B3c).
    location ^~ /api/payments/webhooks/ {
        limit_req zone=hook burst=50 nodelay;
        client_max_body_size 256k;
        access_log /var/log/nginx/webhooks.log socra;    # path and status only, never the body
        proxy_pass http://next;
    }

    # The build's event stream: no buffering, no gzip, a long read timeout, a per-address cap (B3d-004).
    location ~ ^/api/runs/[^/]+/events$ {
        limit_conn sse 12;
        proxy_buffering off; proxy_cache off; gzip off;
        proxy_read_timeout 1h; proxy_send_timeout 1h;
        proxy_pass http://next;
    }

    location ^~ /api/media/ { limit_req zone=api burst=100 nodelay; proxy_pass http://next; }
    location /api/          { limit_req zone=api burst=60 nodelay; proxy_pass http://next; }   # NOT ^~ (see below)
    location / { proxy_pass http://next; }
}

server {                                   # the lesson harness on its own origin (D1-011): static runtime only
    listen 443 ssl; listen [::]:443 ssl; http2 on;
    server_name sandbox.<domain>;
    ssl_certificate     /etc/letsencrypt/live/<domain>/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/<domain>/privkey.pem;
    server_tokens off;
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header Content-Security-Policy "default-src 'none'; script-src 'self' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src https://<domain> data:; font-src data:; connect-src 'none'; frame-src 'none'; form-action 'none'; base-uri 'none'; frame-ancestors https://<domain>" always;
    location ^~ /sandbox/ { proxy_pass http://next; proxy_set_header Host <domain>; }
    location / { return 404; }
}
```

Location matching: the generic `location /api/` must stay a plain prefix. With `^~` it would be the longest matching prefix for `/api/auth/login` or `/api/runs/<id>/events`, and nginx would then skip every regex location, so the sign-in limits, the stream settings and the docs block would silently not apply. The `^~` locations above are only the ones that must win outright.

An `add_header` inside a `location` replaces the server's whole set in nginx; the locations above add none, so the server's headers apply everywhere. Keep it so, or repeat the set (a classic nginx trap). `proxy_set_header` has the same inheritance rule: the `Authorization ""` lines in the two staff locations replace the server-level `proxy_set_header` set there, so those two locations must repeat `Host`, `X-Forwarded-For`, `X-Forwarded-Proto` and `Connection ""` (put the five lines in an `include` file and include it in the server and in both locations).

Settings that go with it (env files, R11): `TRUSTED_PROXY_COUNT=1` (Django counts the one entry Next forwards), `EDGE_PROXY_HOPS=1` (one proxy, nginx, in front of Next, and it overwrites), `DJANGO_ALLOWED_HOSTS=backend,localhost,127.0.0.1,<domain>`, `DJANGO_CSRF_TRUSTED_ORIGINS=https://<domain>`, `AUTH_COOKIE_SECURE=true`, `AUTH_PUBLIC_BASE_URL=https://<domain>`, `PAYMENT_RETURN_BASE_URL=https://<domain>`; and in `next.config.ts` `compress: false` (nginx compresses; Next's own gzip may hold back the event stream, X1-012; Next's `compress` page suggests exactly this when nginx compresses) and `poweredByHeader: false`.

**Cloudflare in front (optional).** If the DNS record is proxied: `set_real_ip_from` for each published Cloudflare range and `real_ip_header CF-Connecting-IP;` in the `http` block (then `$remote_addr` is the visitor again and nothing else changes), 80/443 open in ufw only to those ranges, and remember Cloudflare's 100-second limit for an origin to start answering (a slow synchronous request becomes a 524). Turnstile works either way.

**Option for later:** route `/api/` (except Next's own `/api/session`) from nginx straight to `backend:8000`. It removes a hop, the Next proxy's whole-body buffering (F3-006) and the compression question (X1-012), and Django still counts the one entry nginx wrote. It leaves the tested path (every e2e spec runs through the Next proxy), so do it only with an e2e run behind nginx.

- Verify (after R23):
  - `curl -sI http://<domain>/` is `301` to `https://`; `curl -sI https://<domain>/` shows `strict-transport-security`, `x-content-type-options`, `referrer-policy`, `x-frame-options`, no `x-powered-by`, and `server: nginx` with no version.
  - `curl -s -o /dev/null -w '%{http_code}\n' https://<domain>/admin/` and the same for `/api/docs`, `/api/schema`, `/api/redoc` and `/api/health` print `404`; `/console` prints `401`.
  - With the staff Basic password and a staff session in a browser, `/console` loads and its overview fills (proves the `Authorization ""` line).
  - `head -c 1100000 /dev/zero | curl -s -o /dev/null -w '%{http_code}\n' -X POST --data-binary @- https://<domain>/api/lessons` prints `413`.
  - `for i in $(seq 40); do curl -s -o /dev/null -w '%{http_code} ' -X POST https://<domain>/api/auth/password/forgot; done` shows `429`s after the burst.
  - Event stream: start a lesson as a test learner, then `curl -sN --cookie "lc_access=$TOKEN" https://<domain>/api/runs/<id>/events | head` prints `event: snapshot` at once and a `: ping` every 15 s, not everything at the end.
  - Forwarded address (B4 step 11, after B1e-001 is fixed so the probe can fail): `$C exec backend python manage.py probe_forwarded_header --url https://<domain>` prints "The forged address was not counted." (`make probe-proxy` targets the dev compose, so run the command itself.)
  - `https://sandbox.<domain>/sandbox/harness.html` carries the strict CSP; `https://sandbox.<domain>/` is 404.
  - `testssl.sh <domain>` (or SSL Labs): no TLS 1.0 or 1.1, no weak ciphers, HSTS seen.

### 6.6 Secrets on the server (R16)

- **Where:** only in `/srv/socra/env/*.env` (`600 deploy`), split per service, and in the password manager. Never in an image, a build argument, the repo, CI logs, a ticket or a chat. GitHub Actions holds only the registry login and the public build variables; the server pulls images, and CI never sends secrets to it.
- **Generate** without showing it: `python3 -c "import secrets; print('DJANGO_SECRET_KEY=' + secrets.token_urlsafe(64))" >> env/web.env`, then copy the line into the worker, beat and release files with an editor, not through the screen.
- **Rotation, one secret at a time** (write the date in the runbook each time):

| Secret | Where | Effect | Steps and check |
|---|---|---|---|
| `DJANGO_SECRET_KEY` | generate | everyone is signed out (it signs the JWTs); live sign-in codes, sign-up tickets and signed media URLs stop working | quiet hour; write to web, worker, beat, release; `$C up -d backend worker-default worker-lessons beat`; a sign-in works |
| Stripe secret key (**including the one that once appeared in a chat: roll it now, test or live**) | Dashboard, Developers, API keys, "Roll key" (give the old one a short expiry) | none if done in order | write, restart backend and workers, a test-mode order; then check the old key is refused: `read -s K; curl -s -o /dev/null -w '%{http_code}\n' -u "$K:" https://api.stripe.com/v1/balance` prints `401` |
| `STRIPE_WEBHOOK_SECRET` | the endpoint's "Roll secret" | old-secret events fail after the overlap | write, restart, send a test event from the dashboard |
| Razorpay key secret, `RAZORPAY_WEBHOOK_SECRET` | Dashboard API keys "Regenerate"; webhook edit | the old key stops at once | write, restart, a test-mode payment and a test webhook |
| `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENAI_API_KEY` | the provider console: create the new, then delete the old | none | write to web and worker, restart, one Quick check on a synthetic topic |
| `BREVO_API_KEY` | Brevo, SMTP and API, API keys | none | write to worker, restart, send yourself a code |
| `GOOGLE_OAUTH_CLIENT_SECRET` | Google Cloud credentials: add a secret, then disable the old | none | write, restart backend, a real Google sign-in |
| Postgres app and owner passwords | `ALTER ROLE … PASSWORD` in `psql` | old connections fail | write, `$C up -d` the app services |
| `REDIS_PASSWORD` | redis env | a short outage while everything reconnects | write to redis, web, worker and beat; `$C up -d redis backend worker-default worker-lessons beat` |
| Basic-auth staff password, `TURNSTILE_SECRET_KEY`, `GIPHY_API_KEY`, the GitHub token in `token` (D1-012) | `htpasswd -B`, their consoles | none | write, reload or restart |

  Rotate everything after a suspected leak (a lost laptop, a key in a log, a key pasted in a chat), once a year otherwise, and when anyone with access leaves.
- **The `PAYMENTS_LIVE_MODE` switch** (after R25 passes in test mode, the Stripe India and RBI re-check and the default-gateway decision, roadmap D20, and with GST and the lawyer review settled, §9):
  1. In each provider's live dashboard, create the webhook endpoint `https://<domain>/api/payments/webhooks/stripe` (or `/razorpay`) with the events the code handles (`docs/reference/api.md`), and copy the live webhook secret.
  2. In `env/web.env` and `env/worker.env`, in one edit: the live keys, the live webhook secrets, `PAYMENTS_LIVE_MODE=true`, `PAYMENT_GATEWAYS_ENABLED=<gateways>`, `PAYMENT_DEFAULT_GATEWAY=<choice>`.
  3. `$C --profile release run --rm release python manage.py check --deploy --fail-level ERROR` shows no `payments.E005`.
  4. `$C up -d backend worker-default worker-lessons`.
  5. One real ₹20 (10-credit) purchase with your own card or UPI: credits granted once, the provider shows the webhook delivered `200`; refund it from the console; credits taken back when the refund event arrives; `credits_audit` clean.
  6. To close buying in a hurry, empty `PAYMENT_GATEWAYS_ENABLED` and restart. Do **not** turn `PAYMENTS_LIVE_MODE` off while live keys are still set (`payments.E005` would stop the next start).

### 6.7 First deploy (R17 to R27; B4 steps 1 to 14)

- **R17 Images** (B4 step 1). The release workflow (D1-005) has built and pushed the tag; `SOCRA_TAG=<sha>` in `.env.deploy`; `$C pull`.
  - Verify: B4 step 1's checks (non-root user, `/sandbox/scripts/check.mjs` and `/sandbox/dist/runtime.js` present, no pytest, no secrets in the history); `trivy image` shows no fixable Critical or High.
- **R18 Postgres and its roles** (B4 steps 2 and 6): `$C up -d db redis`; create the owner and app roles and the grants of B4-010 (the app role cannot update, delete or truncate `credits_credittransaction`).
  - Verify: B4 step 6 (an `UPDATE` as the app role is "permission denied"); `$C port db 5432` prints nothing.
- **R19 Redis** (B4 step 3): password, AOF, `maxmemory`, private network (§6.4).
  - Verify: `$C exec redis redis-cli ping` answers `NOAUTH`; with `REDISCLI_AUTH` set it is `PONG`; `CONFIG GET appendonly` is `yes`; `CONFIG GET maxmemory-policy` is `noeviction`.
- **R20 Environment** (B4 step 4): fill the env files from B4 §5 with the settings of §6.5.
  - Verify: B4 step 4's `check --deploy` and its truthiness print (`False True True False` and the real hosts).
- **R21 Release job** (B4 steps 5 and 7): `$C --profile release run --rm release` (check, `bootstrap` as the owner, `seed_registry`). With Supabase, `SYNC_LOCAL_TO_SUPABASE=false` first (B4-011). Never run `bootstrap` from two places.
  - Verify: B4 step 5 (no `[ ]` in `showmigrations`; the ledger trigger and the checkpoint tables exist) and B4 step 7 (no `llm_registry.W00x`, a price for each enabled model, no fake provider).
- **R22 Staff user** (B4 step 8): `createsuperuser --noinput` with the password passed through the environment of a one-off `run` from the password manager, never on the command line; one staff account until two-factor exists. Basic-auth file: `htpasswd -B -c /srv/socra/nginx/staff.htpasswd <name>`.
  - Verify: `/console` with the Basic password and a staff session is 200; a learner gets 404 behind the same prompt.
- **R23 Start in order** (B4 step 10): `$C up -d worker-default worker-lessons render`, then `backend`, then `beat` (exactly one), then `frontend nginx`.
  - Verify: B4 step 10 (`celery inspect ping` answers once per worker, `active_queues` puts `celery` and `lessons` on the right workers, one beat, "Sending due task payments.reconcile" within five minutes, `curl -fsS https://<domain>/api/health/live`) and every §6.5 check.
- **R24 Measure on the real box:** start one lesson build as a test learner and run `docker stats --no-stream` every 5 s until it is ready.
  - Verify: the lessons worker and the render container peak at least 25% under their `mem_limit`; write the peak here; if it is closer, lower `LESSONS_CONCURRENCY` or take the bigger box.
- **R25 Integrations in test mode** (B4 step 13): Brevo, Google, then Stripe and Razorpay test mode with webhooks on the public address (the roadmap's "first real webhook on a public address").
  - Verify: B4 step 13; each provider's dashboard shows the test webhook delivered `200`; `GET /api/payments/orders/{id}` is `fulfilled`.
- **R26 Provider spend caps** (B4 step 12, B4-008): a hard monthly limit and alerts at 50, 80 and 100% at Groq, on the Google Cloud project that owns the Gemini key (a budget and a quota cap; a paid-tier key, never the free tier with real learners), and at OpenAI or Anthropic if bound; raise the registry's `rpm_limit` values to the paid tiers (B3e §8 item 7).
  - Verify: a screenshot of each limit page in the runbook; a test budget alert received.
- **R27 One real lesson** (B4 step 14) on a synthetic topic from a new account.
  - Verify: B4 step 14 (ready; `ModelCall` costs filled; images load through the signed URL; `credits_audit` says the books balance; `stranded_threads` finds none).

### 6.8 Deploy and rollback, every later release (R28; B4 step 17)

- **Build in CI, not on the server** (D1-005): the server only pulls. A build on a 4 GB box competes with the app (`next build`, the Chromium layer) and leaves no previous image to fall back to.
- **Release:**
  ```
  cd /srv/socra && sed -i "s/^SOCRA_TAG=.*/SOCRA_TAG=<new sha>/" .env.deploy && $C pull
  $C --profile release run --rm release                                    # check --deploy, migrate (expand only), seed
  $C exec worker-lessons celery -A config control cancel_consumer lessons  # drain: take no new builds
  # wait until `$C exec worker-lessons celery -A config inspect active` lists nothing (or 15 minutes)
  $C up -d --no-deps backend worker-default worker-lessons render beat frontend
  /srv/socra/bin/smoke.sh
  ```
- **Minimal downtime:** `up -d` recreates each service in seconds; nginx answers 502 for that moment, so give it a friendly page (`error_page 502 503 504 /maintenance.html`) and release at a quiet hour. Draining the lessons worker avoids B4-006's ten-minute stall of a running build. True zero downtime (two backend containers and `proxy_next_upstream`, or the `docker rollout` plugin) is not worth it at launch.
- **Migrations:** expand first, contract one release later (B4-012): a release adds columns and tables, and never drops or renames what the previous release still reads. That is what makes the rollback below safe.
- **Rollback:** put the previous `SOCRA_TAG` back and `$C up -d --no-deps backend worker-default worker-lessons render beat frontend`; no migration runs backwards. If a release contracted the schema the rollback is a restore (§6.9), so contract steps ship alone, right after a backup.
- **Smoke checks** (`bin/smoke.sh`, stops at the first failure): the §6.5 header and blocked-path checks; `curl -fsS https://<domain>/` and `/api/public/pricing` are 200; `$C ps` all healthy; one beat; `celery inspect ping`; `$C exec backend python manage.py check --deploy --fail-level ERROR`; `credits_audit`; `stranded_threads`; the uptime monitor green.
  - Verify: the previous tag is still in `docker images` (keep the last three; prune only with `--filter until=`), and one rehearsal rollback was done before launch.

### 6.9 Backups and recovery (R29; B4 step 15)

- **Database dumps** (a systemd timer every 6 hours running `bin/backup.sh`):
  ```
  set -euo pipefail
  ts=$(date -u +%Y%m%dT%H%MZ)
  $C exec -T db pg_dump -U "$OWNER" -Fc -Z 6 "$DB" | age -r "$AGE_PUBLIC_KEY" > /srv/socra/backups/socra-$ts.dump.age
  rclone copy /srv/socra/backups/socra-$ts.dump.age socra-backup:socra-db/
  find /srv/socra/backups -name 'socra-*.dump.age' -mtime +2 -delete
  curl -fsS -m 10 "$BACKUP_PING_URL" > /dev/null          # dead-man's switch (a cron-monitor check)
  ```
  The dump holds the ledger, orders, lessons and the LangGraph checkpoint tables (one database). The data-loss window is at most 6 hours; payments in that window can be rebuilt from the providers' records, ledger rows cannot, so do not stretch it.
- **Media files** (`media` volume, B4-016): a daily `rclone sync` of the volume's directory to `socra-backup:socra-media/` (incremental).
- **Retention:** 14 days of dumps plus 4 weekly ones in the bucket (a lifecycle rule), and nothing older than 30 days, because the Privacy page promises "Backups are overwritten on a rolling basis within 30 days of deletion" (`privacy.md` section 5). Turn on Object Lock or the bucket's retention lock where it exists, so a stolen server key cannot delete the history. The provider's machine snapshots (DigitalOcean lists them at 20% of the droplet price weekly or 30% daily) are a second, faster way back for the whole disk, not a substitute.
- **Restore drill**, before launch and then every three months:
  ```
  rclone copy socra-backup:socra-db/<latest> /tmp/ && age -d -i <key file from the password manager> /tmp/<latest> > /tmp/r.dump
  docker run -d --name restore-pg --network none -e POSTGRES_PASSWORD=<throwaway> postgres:17-alpine
  docker cp /tmp/r.dump restore-pg:/r.dump && docker exec restore-pg createdb -U postgres socra
  docker exec restore-pg pg_restore -U postgres -d socra --no-owner /r.dump
  # then a one-off backend container on a throwaway network pointed at restore-pg:
  #   python manage.py migrate --check && python manage.py credits_audit && python manage.py stranded_threads
  docker rm -f restore-pg && shred -u /tmp/r.dump
  ```
  - Verify: `credits_audit` exits 0 on the restored copy; write the date, the dump's age and the minutes taken into the runbook (B4-005).
- **What is lost if Redis is lost** (AOF makes it rare; a deleted or corrupt volume makes it possible):
  - queued and in-flight Celery messages: their `GraphRun`s stay `QUEUED` or `RUNNING` and their holds stay `HELD`, because `HoldReconciler` leaves those states alone (B4-009). Recovery: find them on the console's runs page or with `stranded_threads`, Stop each one (cancel releases the hold) and tell the learner to press Retry;
  - throttle and abuse counters (limits restart from zero), idempotency answers (24 h of replays), run locks, the cached registry (rebuilt on demand) and the model rate windows (a short burst to the providers is possible);
  - open event streams drop; the build screens fall back to polling.
  - Nothing in Redis is the only copy of money: the ledger, orders and lessons are in Postgres.

### 6.10 Monitoring and alerts (R30; B4 step 16)

| What | How (the cheapest that works) | Alert when |
|---|---|---|
| Site up | an external uptime checker on `https://<domain>/`, `/api/health/live` and `https://sandbox.<domain>/sandbox/harness.html` every 1 to 5 minutes | two failures in a row |
| Certificate | the uptime checker's certificate check, plus certbot's own mail | under 14 days left |
| Errors | an error tracker in Django, Celery and Next with `send_default_pii=False` and no request bodies (B4-014) | any new issue; a `credits.tick` "ledger break"; `lessons.start_flow` failures above a few an hour; the 5xx rate |
| Disk, memory, swap | the provider's monitoring agent with alert policies, or a 15-minute cron script that checks `df`, `free` and `docker system df` and pings a cron monitor only when all are fine | disk over 80%; swap over 50% for 15 minutes; available memory under 10% |
| Workers | the container healthchecks (`celery inspect ping`), watched by the same script | a worker unhealthy for 5 minutes |
| Beat | until B4-013's dead-man exists: a 10-minute cron `$C logs --since 10m beat \| grep -q 'payments.reconcile'` that pings a cron monitor | no ping for 15 minutes |
| Queue depth | the script: `redis-cli llen lessons` and `llen celery` | over 20 for 10 minutes |
| Backups | the ping at the end of `backup.sh` | none for 7 hours |
| Ledger | a daily `credits_audit` that pings on success | none for 26 hours |
| Model spend | each provider's budget alerts (R26) and the console overview; B4-008's daily in-app check when built | 50, 80 and 100% of the cap |
| Payments | Stripe's and Razorpay's failing-webhook e-mails, sent to the owner's mailbox | any |
| Mail | Brevo's bounce and complaint figures and the console's mail log | bounces above a few percent |
| Staff actions | B3f item 6: a burst of `learner.erase`, `credits.adjust` or `model.probe` in the change log (a small task, or a daily look) | any burst |

- Verify (B4 step 16): stop the lessons worker for 6 minutes in a rehearsal and receive the alert; raise a test exception in a request and in a task and see both in the tracker; `$C logs 2>&1 | grep -ciE 'api_key|authorization|[?&](code|sig)='` is 0.

### 6.11 External setup and paperwork (R31, owner)

- Domain and DNS (R2), Brevo SPF, DKIM and DMARC (R3), the production Google OAuth client (R4): above.
- **Razorpay live:** webhook URL `https://<domain>/api/payments/webhooks/razorpay`, a new strong webhook secret (never the test one), the events the code handles, KYC and settlement done. **Stripe:** the India onboarding and RBI re-check (roadmap D20); if Stripe is not available, Razorpay only (a configuration change). Decide the default gateway.
- **Privacy Policy update** (roadmap launch checklist; F2f-001, F2f-002, F3-010, B3e-006): name Brevo, Google sign-in, Cloudflare Turnstile if used, the hosting provider **and its region** (replace "This may be Supabase or the hosting service in use at the time" with the provider and city), the backup store and its region, each model provider's retention (the roadmap's text), the 30-day sign-up records, the 14-day refused outputs, the backup retention (30 days at most, §6.9), the log retention (90 days at most, D1-004), the full cookie list (F3-010), testimonials (B3e-006); replace "we share personal data with no one else"; correct the sandbox sentence (F3-004); bump the version. Keep the existing contact address.
- **GST registration and invoicing** (roadmap D17, open): prices are shown as tax-inclusive while no GST registration exists (F2f-010). The owner and an accountant decide before money is taken; until then keep buying closed (`PAYMENT_GATEWAYS_ENABLED` empty) or reword the price note.
- **Lawyer review** of the Terms and the Privacy Policy (roadmap, open), now that they cover payments, credits and under-18 learners (F2f-003: parental consent has no mechanism).
- **Last look** (roadmap): the abuse board empty, Turnstile off and understood, `require_reverification --keep-staff` and `grant_signup_credits --dry-run` if the database inherited accounts (B4 step 9), one staff account.

---

## 7. Target B: Vercel (Next.js) plus Render (Django, worker, beat, Postgres, Key Value)

### 7.1 Cookies and origins: keep one origin

The browser talks only to the Next origin, cookies are host-only and `SameSite=Lax`, the refresh cookie is scoped to `/api/auth`, the route guard reads the marker cookies at the Next origin, and there is no CORS (X1 §5.1). Two shapes are possible:

| | B1: one origin, Vercel proxies `/api` (recommended if Target B) | B2: subdomains, the browser calls `api.<domain>` itself |
|---|---|---|
| Origins | `https://<domain>` on Vercel; Django on Render with the custom domain `api.<domain>` | `https://<domain>` (Vercel) and `https://api.<domain>` (Render) |
| Cookies | unchanged (host-only on `<domain>`, Lax) | `Domain=.<domain>` on every auth and marker cookie (`AuthCookies`), `CSRF_COOKIE_DOMAIN=.<domain>`; `SameSite=Lax` still works because both hosts are the same site |
| CSRF and CORS | `DJANGO_CSRF_TRUSTED_ORIGINS=https://<domain>`; no CORS | the same CSRF origin, plus `django-cors-headers` (a new dependency) with `CORS_ALLOWED_ORIGINS=https://<domain>` and credentials on; `fetch(..., {credentials: "include"})` and `EventSource(..., {withCredentials: true})` in the client |
| Hosts | `DJANGO_ALLOWED_HOSTS=api.<domain>` (the proxy's `fetch` sends that host) | the same |
| Client address | Vercel overwrites `X-Forwarded-For` with the client (Vercel's request-headers page), Next forwards that one entry, Render appends Vercel's egress address: `TRUSTED_PROXY_COUNT=2`, `EDGE_PROXY_HOPS=1`, and the proxy-secret gate of D1-009 or the address can be forged by calling Render directly | Render's proxy appends the client: `TRUSTED_PROXY_COUNT=1`; still forgeable only if something else sits in front |
| Long requests and streams | cut at the function's maximum duration (D1-010) | not limited by Vercel |
| Code change | D1-009 gate, `maxDuration` on the route handler | cookie domain, CORS, every client call site, the route guard's assumptions; mixing B1 and B2 (for example only the stream direct) needs two different trust counts on one backend, so avoid it |

### 7.2 OAuth, payment returns and webhooks

- `AUTH_PUBLIC_BASE_URL=https://<domain>`: the Google redirect URI stays `https://<domain>/api/auth/oauth/google/callback`, through the Vercel proxy (the handler uses `redirect: "manual"`, so the 302 and its cookies pass).
- `PAYMENT_RETURN_BASE_URL=https://<domain>`.
- Webhooks: point Stripe and Razorpay at `https://api.<domain>/api/payments/webhooks/<gateway>` directly (exempt from the D1-009 gate; it avoids a function invocation per event and its limits). The route handler forwards the raw bytes, so signatures would also verify through Vercel.

### 7.3 Render service types and the free tier

| Socra process | Render type | Plan that fits | Monthly |
|---|---|---|---|
| Django (uvicorn, 3 workers) | Web service | `1c-2g` | US$25 |
| Celery, both queues (or two processes in one service with a small supervisor) | Background worker | `1c-2g` (two children plus a Chromium) | US$25 |
| Render check, isolated (B3g-001) | Private service or a second worker | `1c-2g` | US$25 (optional; see below) |
| Beat, exactly one | Background worker, 1 instance | `0.5c-512mb` | US$7 |
| Postgres | Render Postgres | `0.5c-1g` (100 connections) | US$19 + storage US$0.30/GB |
| Redis | Render Key Value, persistent | `256mb` (200 connections) | US$10 |

- **Free tier:** Render's free-plan page says free instances exist only for web services, Postgres and Key Value, "Other service types don't support Free instances", and "Do not use them for production applications". A free web service spins down after 15 minutes without traffic and takes about a minute to start again; free Postgres expires 30 days after creation and has no backups; free Key Value does not persist. So: **beat cannot run free at all** (and a beat inside a sleeping web service stops the payment sweep, the hourly credits tick and the purge); **the first request after a quiet spell waits about a minute** (sign-in pages spin, a sign-in code mail queues behind the start); **webhooks** wake the service and the provider retries, so payments arrive late rather than never, but the 5-minute reconcile is gone; a free database would delete the ledger after 30 days. The free tier cannot host Socra.
- **Beat as Render Cron Jobs** instead of a worker is possible (billed per minute, US$0.00016 a minute on the smallest plan) but needs management commands for `credits.tick`, `payments.reconcile` and `accounts.purge` (a small code change), and gives "exactly one" for free.
- **The render check on Render** cannot get `network_mode: none`: a Render service always has outbound internet. The isolation of B3g-001 then rests on the scrubbed environment, `context.route`, closing popups and blocking WebRTC in the script, not on the network.
- **Media:** a Render disk belongs to one service and blocks zero-downtime deploys, so the media path needs object storage (D1-008).

### 7.4 Region and latency for Indian learners

- Render's regions are Oregon, Ohio, Virginia, Frankfurt and Singapore; none in India (Render regions page). Vercel has a Mumbai compute region (`bom1`) and Singapore (`sin1`); functions default to `iad1` (Washington) unless changed.
- Every API call in shape B1 is browser → Vercel edge in India → the function (set its region to `sin1`, next to Render) → Render Singapore. That is one India–Singapore round trip per call (typically several tens of milliseconds; not measured here) on top of the function hop. A VPS in Bangalore or Mumbai avoids both. The model providers are outside India in both targets, and a lesson build's time is dominated by them.

### 7.5 Vercel function and edge limits

From Vercel's limits page (2026-11-29): Node functions with fluid compute run 300 s on Hobby (also the maximum) and up to 800 s on Pro (1,800 s in beta); streamed responses count; request bodies up to 4.5 MB; the Edge runtime must start a response within 25 s and may stream for 300 s. The `/api` route handler is a Node function, so the build stream and any slow request are cut at that limit (D1-010). The Hobby plan is for personal, non-commercial use (Vercel's Hobby docs and pricing FAQ), so a paid product needs Pro (US$20 a month for the first deploying seat, which includes US$20 of usage).

### 7.6 Managed Postgres backups and connections

Render's pricing page: point-in-time recovery of 3 days on the Hobby workspace and 7 days on Pro, logical exports on paid plans, 100 connections on the two smallest plans. The app needs about 15 to 25 connections (B4-020 item 5), so the limit fits, and B3e's burst is the thing to cut (throttle fix, plus Render has no `limit_conn` for you: the D1-009 gate and the Django throttles are the only brakes). Keep the off-platform `pg_dump` of §6.9 anyway: a 3-day window is short for a ledger, and one provider should not hold the only copy.

### 7.7 Environment and secrets on both platforms

- **Vercel:** project variables per environment (Production, Preview, Development), secrets marked Sensitive. **Preview deployments must not get the production `DJANGO_API_ORIGIN` or the proxy secret**, or every preview URL becomes a second front door to production data; give previews a staging backend or none. The frontend needs only `DJANGO_API_ORIGIN`, `EDGE_PROXY_HOPS`, the proxy secret (D1-009) and the build-time `NEXT_PUBLIC_*` (D1-006). The Vercel build must also build the sandbox runtime into `frontend/public/sandbox` (the `sandbox/` folder is outside the `frontend` root: "include files outside the root directory" and a custom build command).
- **Render:** per-service variables or Environment Groups (one group per role, so beat never holds provider or payment keys, B4-007), secret files where a tool wants a file, a `render.yaml` Blueprint with `sync: false` for every secret so none lands in the repo.
- Turn on two-factor sign-in on both platform accounts and on GitHub; on these targets the platform accounts are the root password.

### 7.8 Cost at launch scale (list prices, 2026-11-29)

| Item | VPS, minimum | VPS, comfortable | Vercel + Render |
|---|---|---|---|
| Compute | DigitalOcean 2 vCPU / 4 GB: US$24 | DigitalOcean 4 vCPU / 8 GB: US$48 | Vercel Pro US$20; Render web US$25, worker US$25, beat US$7 |
| Database | on the box | on the box | Render Postgres `0.5c-1g` US$19 + storage |
| Redis | on the box | on the box | Render Key Value `256mb` US$10 |
| Isolated render check | on the box | on the box | +US$25 if a separate service |
| Machine snapshots | weekly 20%: US$4.80 | weekly 20%: US$9.60 | included (PITR 3 days) |
| Off-site backups and media | Cloudflare R2 free tier (10 GB) | same | same (media must be in object storage, D1-008) |
| Bandwidth | 4,000 GiB included | 5,000 GiB included | Render Hobby 5 GB included, then US$0.15/GB; Vercel within the Pro credit at first |
| **Total a month** | **about US$29** | **about US$58** | **about US$106, or US$131 with the isolated render check; about US$190 with a 2c-4g worker for three lesson slots** |

Domain, mail (Brevo), error tracking and uptime checks cost the same on both sides and are left out. Hetzner would be cheaper in Europe but has no Indian region and its Singapore prices rose in 2026.

### 7.9 Comparison matrix

| | VPS + Docker Compose + nginx | Vercel + Render |
|---|---|---|
| Cost at launch | about US$29 to 58 a month | about US$106 to 190 a month (2 to 4 times as much) |
| Effort to operate | 2 to 3 days to set up from §6; then about 2 to 4 hours a month (updates are automatic; watch alerts, run the quarterly restore drill, update Docker by hand); you own the OS, the firewall and the backups | no OS to patch; but two dashboards, six services, two sets of secrets, preview-deployment hygiene, and the code changes below before the first deploy; about 1 to 2 hours a month afterwards |
| Reliability | one machine is a single point of failure: a host failure is an outage until a restore (about an hour with the drill done, up to 6 hours of data at risk); deploys blip for seconds | managed restarts and point-in-time recovery; zero-downtime web deploys; but a cross-provider hop on every request, function time limits that cut streams, and more parts that can fail independently |
| Security surface | SSH, the kernel, Docker and nginx are yours (keys only, ufw, fail2ban, unattended upgrades); Django, Postgres and Redis are not reachable from the internet; the render check can have no network at all | no SSH or OS surface; but Django is a public URL (D1-009: forged addresses and a public admin unless the code gates it), the render check always has outbound internet, secrets live in two platforms plus previews, and the platform accounts become the keys to everything |
| Latency from India | lowest with a Bangalore or Mumbai region; static and API from the same nearby box | static from Vercel's Indian edge; every API call goes to Singapore and through a function |
| What Socra's code must change | nothing beyond the shared launch blockers (§9); `compress: false` in `next.config.ts`; the harness origin (D1-011) is recommended on either target | the shared blockers, plus the proxy-secret gate and `TRUSTED_PROXY_COUNT=2` (D1-009), object storage for media (D1-008), `maxDuration` and a stream that tolerates cuts (D1-010), the sandbox runtime built in Vercel's build, beat as a worker or cron commands; shape B2 adds cookie domains and CORS |

### 7.10 Recommendation and go/no-go

- **Target A, the VPS: GO once §9 is done; NO-GO today.** Use one 4 vCPU / 8 GB VPS in an Indian region (or start at 2 vCPU / 4 GB with the limits and swap of §5 and move up on the first memory alert), Docker Compose with the production file of §6.4, nginx as in §6.5, backups off the box, and the alerts of §6.10. It keeps the code's one-origin contract, streams builds for as long as they take, runs the render check with no network, and costs the least.
- **Target B, Vercel plus Render: NO-GO as the code stands.** It becomes possible after D1-008, D1-009 and D1-010 and the same blockers, at two to four times the monthly cost, with longer API paths from India and a weaker render-check isolation. Revisit it when there is a second person to share operations, or when the app is multi-host ready anyway (object storage, a full Redis URL, the proxy gate).

---

## 8. Sources (web research, 2026-11-29)

- Render pricing: [render.com/pricing](https://render.com/pricing.md); compute plans: [render.com/docs/compute-plans](https://render.com/docs/compute-plans)
- Render free tier: [render.com/docs/free](https://render.com/docs/free)
- Render disks: [render.com/docs/disks](https://render.com/docs/disks)
- Render regions: [render.com/docs/regions](https://render.com/docs/regions)
- Render cron jobs: [render.com/docs/cronjobs](https://render.com/docs/cronjobs)
- Render request duration (100 minutes, from Render's own articles; not in the docs I found): [render.com/articles/real-time-ai-chat-websockets-infrastructure](https://render.com/articles/real-time-ai-chat-websockets-infrastructure), [render.com/articles/sse-vs-websockets-llm-streaming](https://render.com/articles/sse-vs-websockets-llm-streaming)
- Vercel function limits: [vercel.com/docs/functions/limitations](https://vercel.com/docs/functions/limits)
- Vercel regions: [vercel.com/docs/regions](https://vercel.com/docs/regions)
- Vercel pricing and plans: [vercel.com/pricing](https://vercel.com/pricing), [vercel.com/docs/plans/hobby](https://vercel.com/docs/plans/hobby), [vercel.com/docs/plans/pro-plan](https://vercel.com/docs/plans/pro-plan)
- Vercel request headers (`x-forwarded-for` overwritten): [vercel.com/docs/headers/request-headers](https://vercel.com/docs/headers/request-headers)
- DigitalOcean droplet pricing: [digitalocean.com/pricing/droplets](https://www.digitalocean.com/pricing/droplets)
- Hetzner 2026 price changes (secondary reports; the official page was not reachable): [northflank.com/blog/hetzner-cloud-server-price-increases](https://northflank.com/blog/hetzner-cloud-server-price-increases), [heise.de/-11333037](https://heise.de/-11333037), [docs.hetzner.com price adjustment](https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/)
- AWS Lightsail (Mumbai bundles include half the transfer): [aws.amazon.com/lightsail/pricing](https://aws.amazon.com/lightsail/pricing)
- Cloudflare R2 pricing: [developers.cloudflare.com/r2/pricing](https://developers.cloudflare.com/r2/pricing); Backblaze B2: [backblaze.com/cloud-storage/pricing](https://www.backblaze.com/cloud-storage/pricing)
- Next.js `compress` and `output: "standalone"`: the bundled docs in `frontend/node_modules/next/dist/docs/01-app/03-api-reference/05-config/01-next-config-js/`

---

## 9. Launch-blockers checklist (every report and the roadmap)

Severities are as the stage reports set them; the V skeptic stage has not run yet, so they may move. X2 is still running and may add items. "Planned" means the roadmap already lists it.

### A. Code, before real learners

Money and credits
- [ ] **B3b-001 (Critical)** parallel Retries share one reserve: whole lessons for 0 credits (probe-confirmed).
- [ ] **B3b-002 (High)** a reserve across an expiry brings credits back in a new 30-day bucket: credits never expire.
- [ ] **B1b-001 / B2b-001 (High)** a plan edited between checkout and payment changes what the payment grants and what a refund claws back.
- [ ] **B3d-001 (High)** a Stop after the last write releases the hold and keeps the lesson, sheet or retake.
- [ ] X1-003 (Medium) no creation call sends an `Idempotency-Key`: duplicate lessons and double holds (money, so before launch).

Marking and learner journeys
- [ ] **B1i-001 + X1-001 (High)** the numerical reader takes the first number; "3, 4" and "1,5" score full marks.
- [ ] **L1a-016 (High)** wrong answer keys in served Quick checks; **L1a-002 (High)** the right answer's position is predictable; **L1a-005 (High)** a hostile quiz topic steers the grader.
- [ ] **B1c-014 / LLM-01 (High, recommended)** invalid JSON skips the promised in-place repair (11% of strict Quick-check calls on Groq).
- [ ] **F1-024 (High)** the code editor never opens; **F2c-001 (High)** Enter in a code answer locks it.

Security
- [ ] **B3a-002 (High)** the template signing key mints a staff session, with **B4-002 / B4-003 (High/Medium)**: `check --deploy` must refuse it, `DEBUG`, insecure cookies and the dev defaults, and every container must run the check at start.
- [ ] **B3a-001 (High)** sign-up farming across IPv6 addresses and catch-all domains (Django keyed on /64; the edge map of §6.5 helps but is not the fix).
- [ ] **B3f-001 (High)** one staff session reads and erases everything: D1-002's edge gate now, staff two-factor before a second staff account (planned).
- [ ] **B3g-001 / B4-007 (High)** the render check runs scan-passing code in a root, `--no-sandbox` Chromium with the worker's secrets and egress (popup and WebRTC escape confirmed): split it out with no network and no secrets (D1-003).
- [ ] **F2a-001 / B2d-001 / F3-001 / B3a-005 (High or Medium; V settles one)** open redirect after sign-in.
- [ ] **B3d-002 / B3e-002 (High)** the numeric-answer regex freezes a whole web process for seconds to minutes.
- [ ] **B3d-004 (High)** event streams have no per-user cap and exhaust Postgres connections (edge cap in §6.5 plus the app fix).
- [ ] **B3e-005 (High)** the public health route leaks versions and wedges under a small flood: a cheap liveness route, the detailed one private (B4-014).
- [ ] **B1e-001 / B2e-010 (High)** the forwarded-header probe passes on a site that counts the forged address: fix it before relying on R15's check.
- [ ] D1-011 / F3-002 / F3-004 / B3g-002 (Medium, High if left): the lesson harness on its own origin with a real CSP header; the app's security headers.

Production shape (B4's ordered list, items 1 to 16, merged)
- [ ] **B4-001 (High)** production images (backend with the sandbox runtime, non-root, no dev deps; frontend `next build` / `next start`, F3-007) and **D1-005 (Medium)** the release workflow that builds, scans and tags them.
- [ ] **B4-004 (High)** several web workers, Redis and database timeouts (with X1-004).
- [ ] **B4-006 (High)** two Celery queues, task time and memory limits, drain step.
- [ ] **B4-008 (High)** provider spend caps and a paid Gemini key (owner part in C).
- [ ] B4-012 (Medium) a one-shot release job for migrations; B4-013 (Medium) beat schedule on a volume, purge as a crontab, a dead-man; B4-014 (Medium) liveness and readiness routes, log format, an error tracker; B4-015 (Medium) purge jobs and the 90-day promise (F2f-002, B3g-008); B4-016 (Medium) media on a shared volume; B4-017 (Medium) Django 5.2.18 or later and `pip-audit`, Next upgrade (F3-005); B4-019 (Medium) the first-deploy steps written down and `seed_registry` in the release job.
- [ ] X1-012 (Medium): `compress: false` and `no-transform` on the stream; D1-006 (Low) the build-time public variables.

### B. Infrastructure (this report)

- [ ] **D1-001 (High)** the edge: TLS, HSTS, redirect, headers, body caps, `X-Forwarded-For` overwrite, SSE settings, connection caps, blocked paths (§6.5).
- [ ] **D1-002 (High)** staff surfaces closed or behind Basic auth with `Authorization` stripped; `/admin/` through the SSH tunnel only.
- [ ] D1-003 (Medium) only nginx published, an internal data network, `DOCKER-USER` rules against metadata and the host.
- [ ] D1-004 (Medium) log rotation and query-free access logs.
- [ ] **B4-005 (High)** backups off the box every 6 hours, 30-day maximum retention, and one restore drill ending with `credits_audit` clean (§6.9).
- [ ] B4-009 (Medium; High if exposed) Redis private, password, AOF, `maxmemory` (§6.4); B4-010 (Medium) the owner and app database roles; **B4-011 (High, only if Supabase hosts production)** sync off and RLS or the Data API off.
- [ ] Host hardening R5 to R10 done and verified; R24's memory measurement written down; the alerts of §6.10 each received once in a rehearsal; one rehearsal rollback.

### C. Owner, accounts and legal (roadmap launch checklist and open work)

- [ ] Buy the domain (planned; blocks launch, D3) and set up DNS, including `sandbox.<domain>`.
- [ ] Brevo sender domain with SPF, DKIM and DMARC passing in real inboxes; the Brevo key in the production environment only (planned).
- [ ] The production Google OAuth client with the exact redirect URI, a real PKCE check, a school Workspace sign-in (planned).
- [ ] **F2f-001 (High)** the Privacy Policy update: Brevo, Google sign-in, Turnstile, hosting provider and region, backups, model providers' retention, the 30-day and 14-day windows, cookies, testimonials, the sandbox sentence; its version bumped (planned).
- [ ] `TRUSTED_PROXY_COUNT=1` and `EDGE_PROXY_HOPS=1` set on purpose and the probe passing from inside the production backend (planned; after B1e-001).
- [ ] Hard spend caps and budget alerts at every provider whose key is set; a paid-tier Gemini key (B4-008, B3e-012); `OPENAI_API_KEY` added if the L4 layers are wanted (roadmap: "before launch").
- [ ] Roll the Stripe key that once appeared in a chat (§6.6), and any other key that has been shown anywhere.
- [ ] `make payments-live` and `make e2e-payments` with fresh test keys; the first real webhook on the public address for each provider (planned).
- [ ] Stripe India onboarding and RBI re-check; the default gateway decided (planned, D20).
- [ ] GST registration and invoicing, or buying stays closed and "prices include tax" is reworded (planned, D17; F2f-010).
- [ ] A lawyer's review of the Terms and the Privacy Policy, including how parental consent for under-18 learners works (planned; F2f-003).
- [ ] Staff two-factor before a second staff account exists (planned).
- [ ] L1b (paid Gemini: lesson quality and cost per lesson) and X2 Pass 4 (live journeys) are deferred for billing; without them the release gate stays provisional (CP2).

### D. The last look before opening the door

- [ ] `require_reverification --keep-staff` (dry run first) if the database inherited accounts, and `grant_signup_credits --dry-run` reports that it skipped the unverified (planned).
- [ ] The console's abuse board is empty; the Turnstile switch is off and understood (planned).
- [ ] `check --deploy --fail-level ERROR` clean in every container; `credits_audit` and `stranded_threads` clean; the smoke script green; the uptime monitor green for 24 hours.
- [ ] `PAYMENTS_LIVE_MODE` switched only by the procedure in §6.6, after one real ₹20 purchase and refund round trip.

---

## 10. Coverage ledger

| Unit | Status |
|---|---|
| `docs/audit/AUDIT-RULES.md`, `.claude/agents/audit-deployment.md`, `00-product-brief.md` (sections 1, 3.13 to 3.18, 4 to 8, and the configuration inventory) | reviewed |
| `B4-deploy-readiness.md` | reviewed in full (findings, the 16-item list, the variable tables, the 17-step checklist) |
| "For B4/D1" sections: B3a §7, B3b §8, B3c, B3d §10, B3e §8 and its probe addendum, B3f, B3g (B3g-001 and the probe results); F3 §5 and F3-002, F3-006, F3-007 headlines; X1 §5 and X1-012 | reviewed |
| L1a (TPM and spend parts: L1a-003, L1a-012, L1a-015, the 8,000 TPM measurement) | partial: only the parts that bear on capacity and spend |
| F2f-001, F2f-002, F2f-010 | reviewed |
| B2e and B1e | partial: finding titles, B1e-001 / B2e-010 and B2e-007 as cited by B4; not re-read in full |
| `STATUS.md` (Critical/High list for §9) | reviewed |
| `docs/process/roadmap.md` launch checklist, open work, Phase M items, pre-launch audit entry | reviewed |
| `docker-compose.yml`, `docker-compose.audit.yml`, `docker-compose.audit-mock.yml`, `docker-compose.e2e.yml` | reviewed in full |
| `backend/Dockerfile`, `frontend/Dockerfile`, `backend/.dockerignore`, `frontend/.dockerignore`, `sandbox/.dockerignore` | reviewed in full |
| `.github/workflows/ci.yml` | reviewed in full |
| `.github/scripts/*.sh` (failure-issue and revert scripts) | not reviewed: CI reporting only, no build or deploy step |
| nginx or other edge configuration | none exists in the repo (searched) |
| `Makefile` | partial: target list and `probe-proxy` only |
| `frontend/next.config.ts`, `frontend/app/api/[...path]/route.ts`, `frontend/lib/client-address.ts`, `frontend/proxy.ts`, `frontend/app/api/session/route.ts` (existence) | reviewed |
| `frontend/components/lessons/lesson-sandbox.tsx`, `sandbox/src/harness.html` | partial: the iframe attributes and the CSP line |
| `backend/config/settings.py` | partial: hosts, CSRF, Redis/Celery/cache, beat schedule, throttles and `NUM_PROXIES`, mail, cookies, logging |
| `backend/config/urls.py`, `backend/accounts/authentication.py` (`authenticate`), `backend/accounts/throttling.py` (header), `backend/core/management/commands/probe_forwarded_header.py`, `lessons/views.py` (stream headers), the `SECRET_KEY` users (grep) | reviewed |
| `frontend/content/legal/privacy.md` | partial: sections 4 and 5 |
| Memory under a real lesson build, image sizes, the nginx and compose drafts in a running system | **not measured / not run**: Docker was owned by X2; `nginx -t` and `docker compose config` were not run on the drafts, so treat them as drafts and run both before use (R13, R15) |
| Provider prices | from the providers' pages on 2026-11-29 (§8); Hetzner's figures are from secondary reports; DigitalOcean's regional pricing is not stated on its page |

## 11. Commands run (no secret output)

```
git rev-parse audit-baseline-2026-11-21 HEAD; git status --short
git diff --stat audit-baseline-2026-11-21 -- backend frontend docker-compose*.yml Makefile sandbox .github     # empty
git check-ignore -v .env .env.bak token; ls -la .env .env.bak token | awk '{print $1,$3,$5,$9}'          # modes only
find . -name 'nginx*' -not -path '*/node_modules/*'                                                           # nothing
cat docker-compose*.yml backend/Dockerfile frontend/Dockerfile */.dockerignore .github/workflows/ci.yml next.config.ts route.ts …
grep over backend/ and frontend/ (settings, urls, authentication, throttling, SECRET_KEY users, stream headers, sandbox iframe)
docker ps --format '{{.Names}}\t{{.Status}}'; free -m; df -h /; nproc
docker stats --no-stream --format '…' socra-x2-backend-1 socra-x2-worker-1 socra-x2-beat-1 socra-x2-db-1 socra-x2-redis-1   # read-only, 300 rounds
ps -eo rss,args | grep next-server
WebSearch / WebFetch: Render pricing, free tier, disks, regions; Vercel limits, regions, plans, request headers; DigitalOcean droplets; Hetzner 2026 prices; Lightsail; R2 and B2 pricing (generic queries only)
```
No container was started, stopped or exec'd into; no `lessoncrafter-*` container was touched; no `.env` value was read; no tracing variable was set; no request left the machine except the generic web research.


