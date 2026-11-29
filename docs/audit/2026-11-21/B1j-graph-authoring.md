# B1j: Graph II (authoring, media, build, sandbox, repair): code quality, design, SOLID, behaviour

## 1. Header

- **Stage:** B1, slice j (combined B1 quality/design/SOLID review and B2-style checks against the specs and the business-rules digest)
- **Agent:** `audit-backend-quality` (general-purpose agent), Sonnet 5.5, effort low
- **Baseline:** tag `audit-baseline-2026-11-21` = commit `c56dc680c3c238d948894a63bb2b21cc09182bcb`. `git diff --stat audit-baseline-2026-11-21 -- backend sandbox tests frontend` is empty, so the code matches the tag. The only working-tree differences are under `docs/audit/` and the untracked `prompt`.
- **Date:** 2026-11-23 · **Mode:** none (read only: no Docker, no browser, no network, no Celery, no DB)
- **Live tokens and spend:** 0 / $0.00
- **Local-only probes** (scratch in `docs/audit/2026-11-21/B1j/`):
  - `node` ran the project's own `sandbox/scripts/check.mjs` on crafted input.
  - The backend `.venv` Python ran small LangGraph and `ipaddress` experiments with in-memory fakes.
  - `ruff` and `radon` (from the uv cache, offline) ran over the slice.
  - Nothing was written outside `docs/audit/2026-11-21/`.

## 2. Summary

Slice j is well built. Its layers are clear: pure policies (`AlignmentPolicy`, `RenderPolicy`, `RegressionCheck`, `RepairTargetLocator`), one `ContentWriter` for first drafts and fixes, a media facade behind ports, and a Node sandbox shared by the render check and the browser. Ruff is clean. Radon finds nothing worse than C. The tests are behaviour-focused, with injected fakes and no `mock.patch`.

No Critical or High finding. There are nine Medium findings. The ones to fix first:

1. The static AST scan of generated code is bypassable in six ways (B1j-001, reproduced with the project's own `check.mjs`). The render check then runs that code in a `--no-sandbox` Chromium as root with the worker's full environment (B1j-002). Together they leave the iframe sandbox and the CSP as the only real containment. B3g should try the render-check escape chain (popup, WebRTC) with a browser. If it works, B1j-001 and B1j-002 become High.
2. Media safety and robustness:
   - A host that does not resolve crashes the whole build, because `socket.gaierror` is not a `MediaError` (B1j-004).
   - The SSRF guard resolves separately from connecting and uses a blacklist (B1j-003).
   - A GIPHY API key can reach the model through an `httpx` error string (B1j-005).
   - CC attribution is incomplete and `source_url` is never shown, against the data-model spec (B1j-009).
3. The nested sub-graphs (media agent and code-fix loop) are checkpointed into Postgres, contrary to their docstring and test name (B1j-006). This was proven with an in-memory saver.
4. A review fix to a test question that keeps its wording leaves the old question and answer key in the database, while the state and `design.md` say they cannot differ (B1j-007).
5. A Markdown image or link in lesson text breaks or fails the build, and a CSP violation can never be repaired or degraded (B1j-008).

**Counts by severity:** Critical 0 · High 0 · Medium 9 · Low 14 · Info 3 (26 findings)

## 3. Findings

### B1j-001: The static security scan of generated code is bypassable (this, computed and template keys, destructuring, createElement, spread, motion)
- Severity: Medium (upgrade to High if B3g proves the escape chain in B1j-002)
- Confidence: Confirmed (scan bypass, reproduced with the project's `check.mjs`); the impact chain is Suspected (it needs a browser)
- Category: security
- Where: `sandbox/scripts/check.mjs:91-105` (`MemberExpression`), `:122-126` (`JSXAttribute`), `:107-121` (`JSXOpeningElement`); `sandbox/src/scope-names.mjs:34-46`; `sandbox/src/runtime.tsx:98` (`new Function(...)`, sloppy mode)
- Evidence: each snippet below is accepted (`{"ok":true,"errors":[]}`) by `docs/audit/2026-11-21/B1j/run_check.sh`, which runs the real `check.mjs`. The bad fixture `constructor-escape.tsx` (`[].constructor.constructor(...)`) is rejected, so the scan only catches the literal spelling.
  ```
  const g = (function(){ return this; })();   g["fe"+"tch"]          // sloppy-mode global object, computed key
  []["const"+"ructor"]["const"+"ructor"]("return 1")()               // concatenated key
  [][`constructor`][`constructor`]                                   // template-literal key (not StringLiteral)
  const { constructor: F } = () => 1; F("return 1")()                // destructuring is not a MemberExpression
  React.createElement("iframe", {dangerouslySetInnerHTML:{__html:"<b>"}})  // only JSX attributes/elements are scanned
  <div {...{dangerouslySetInnerHTML:{__html:"<i>"}}} />;  motion["i"+"frame"]
  ```
  `check.mjs` says computed keys are "allowed; only literal keys can be checked" (line 97). `ThisExpression` is never scanned. The runtime evaluates the code with `new Function`, which is sloppy mode, so `this` is `window`. `FORBIDDEN_GLOBALS` (`window`, `fetch`, `location`, `open`, and so on) is only matched as a referenced identifier, so every global above is reachable through the global object.
- Impact: LS-06 sells "contained four ways". The AST scan and scope allow-list can be walked around by any code the model writes, whether or not prompted to. What remains is the iframe `sandbox="allow-scripts"` with an opaque origin and the harness CSP (`connect-src 'none'`, `img-src` limited, `frame-src 'none'`). The CSP does not cover navigation: `location.href` and `<a href>` can leave the page. The render check runs the same code at the top level (see B1j-002). The code only comes from the model, and a learner can steer it only for their own lesson, so the harm is small today. The scan is still not a boundary, and nobody should rely on it as one.
- Recommended fix:
  - Make the scan deny by default instead of listing spellings. In `check.mjs` add visitors for `ThisExpression` (reject it unless inside a class or object method, or reject outright, since lesson code needs no `this`).
  - Reject computed member access unless the key is a numeric literal or a plain identifier bound by `const`/`let`/`for…of` (a loop index).
  - Reject `ObjectPattern` properties named in `FORBIDDEN_MEMBERS`.
  - Reject `ObjectProperty` and `JSXSpreadAttribute` keys named `dangerouslySetInnerHTML`, and `React.createElement`/`cloneElement`/`motion[...]` with a non-literal or forbidden tag.
  - Reject `<a>` with a non-relative `href` (or give lessons a link component that does nothing).
  - Keep these checks as hygiene only. Run the render check in a hardened browser (B1j-002) and add a CSP `navigate-to`-equivalent by making the frame unable to navigate (a `beforeunload` guard in the runtime, or `sandbox` without top-navigation plus an app-side iframe reload on `load`).
  - Add one `bad/` fixture per evasion above (`this-global.tsx`, `computed-key.tsx`, `template-key.tsx`, `destructure-constructor.tsx`, `create-element-html.tsx`, `spread-html.tsx`), each with `// expect:` rules. `tests/graph/test_sandbox.py` already runs every fixture, so no new test code is needed. Show each fails without the fix.
- Fix size: M
- Related: B1j-002, B1j-021; LS-06; `docs/architecture/lesson-graph.md` (the "four ways" claim); B3g

### B1j-002: The render check runs generated JS in a `--no-sandbox` Chromium, as root, with the worker's whole environment
- Severity: Medium
- Confidence: Likely (code and Dockerfile); the exploit chain is Suspected (not run, per the rules)
- Category: security
- Where: `sandbox/scripts/render-check.mjs:44-68,146` (`chromium.launch({args:["--no-sandbox", …]})`, `page.route("**/*")`); `backend/graph/sandbox.py:79-86` (`subprocess.run(...)` with no `env=`); `backend/Dockerfile` (no `USER`, so root)
- Evidence:
  ```js
  const browser = await chromium.launch({ headless: true, args: ["--no-sandbox", "--disable-dev-shm-usage"] });
  …
  await page.route("**/*", async (route) => { … report.security.push(`Blocked request: …`); return route.abort(...) });
  ```
  ```python
  completed = subprocess.run([self.node, str(self.dir / "scripts" / script)], input=json.dumps(payload),
                             capture_output=True, text=True, timeout=timeout_s, cwd=self.dir)   # inherits os.environ
  ```
  Network blocking is `page.route`, which covers only that one page object. The generated code runs top-level in this page (no iframe), and B1j-001 shows the scan does not stop it reaching `window`. The harness CSP is delivered by a `<meta>` tag. `page.route` does not see a popup opened with `window.open` (a click handler is enough, and the checker clicks up to 8 buttons with user activation). It does not see WebRTC (no CSP directive governs it).
- Impact: untrusted, model-written JS runs in a Chromium without its own sandbox, as root, in the worker container. That container holds the DB password, `DJANGO_SECRET_KEY` and every provider key in its environment. Today it is a dev image. The same Dockerfile is the base for any deployment. A blind request from the worker to an internal address, or a renderer bug, would be worth much more than the learner-side harm in B1j-001.
- Recommended fix:
  - In `SandboxRunner._run`, pass a scrubbed `env` (`PATH`, `HOME` set to a temp dir, `PLAYWRIGHT_BROWSERS_PATH`, `NODE_*`), never the worker's environment.
  - Run Chromium without `--no-sandbox` (a non-root `USER` in `backend/Dockerfile` plus `--cap-add SYS_ADMIN`-free user namespaces or the Playwright `chromiumSandbox: true` setup), or at least in a separate unprivileged container or user.
  - In `render-check.mjs` use `context.route` instead of `page.route` so popups are covered. Add `context.on("page", p => p.close())` and `--disable-features=WebRtcHideLocalIpsWithMdns` with `--force-webrtc-ip-handling-policy=disable_non_proxied_udp`. Add `page.on("popup")` as a security violation.
  - Tests: extend `tests/graph/test_sandbox.py` with a render case whose click handler calls `window.open` to an `https://popup.invalid/` URL. It must be reported as a security violation. Add a unit test that `SandboxRunner._run` passes an `env` without `DJANGO_SECRET_KEY` (assert on a stub `check.mjs` that prints `process.env`).
- Fix size: M
- Related: B1j-001; B3g; `docs/process/test-audit.md` B7 (a shared browser was rejected for this isolation reason, which supports tightening rather than sharing)

### B1j-003: The media SSRF guard resolves, then lets `httpx` resolve again, and it is a blacklist with gaps
- Severity: Medium
- Confidence: Confirmed (the blacklist gaps, from `ipaddress` on Python 3.12.2); Likely (the rebinding window)
- Category: security
- Where: `backend/graph/media/downloader.py:37-54` (`UrlGuard.check`), `:71-88` (`_fetch`)
- Evidence:
  ```python
  for info in self.resolve(parsed.hostname, 443, proto=socket.IPPROTO_TCP):
      address = ipaddress.ip_address(info[4][0])
      if address.is_private or address.is_loopback or address.is_link_local or address.is_reserved: raise ...
  ...
  self.guard.check(url)                         # resolves once
  with self.client.stream("GET", url) as response:   # httpx resolves again and connects
  ```
  Python 3.12.2 results (`B1j/` scratch): `100.64.0.1` (CGNAT, also the Alibaba/Tailscale metadata range), `224.0.0.1` (multicast), `2002:7f00:1::` (6to4 of 127.0.0.1) and `192.0.0.8` are all not blocked. `is_global` is `False` for the first, so `not is_global` would have caught it.
- Impact: the search APIs return arbitrary third-party image URLs (Openverse indexes many hosts). A hostile or rebinding DNS name can pass the check and then connect inside the network. Reads are limited because the body must sniff as an image and the response is not returned. It is still a blind GET to an internal address from the worker, and a guard described as SSRF protection (LS-05) should not have a check-then-use gap. The guard also checks resolution on port 443 even when the URL names another port.
- Recommended fix:
  - Replace the blacklist with `not address.is_global` (also reject multicast).
  - Close the gap by connecting to the address that was checked. Subclass `httpx.HTTPTransport` (or use `httpx` `local_address`/a custom `socket` factory) so the connection uses the validated IP while keeping SNI and `Host` from the URL, or resolve once in `UrlGuard.check` and return the address to `_fetch`.
  - Check the URL's actual port (allow 443 only, or reject non-default ports).
  - Add a total deadline for a download (see B1j-013).
  - Tests in `tests/graph/media/test_downloader.py`:
    - parametrize the private-address test with `100.64.0.1`, `224.0.0.1`, `192.0.0.8`, `::ffff:10.0.0.1`;
    - a rebinding test with a resolver that returns a public address on the first call and a private one on the second (must fail);
    - a URL on port 8443.
- Fix size: M
- Related: B1j-011, B1j-013; LS-05; B3g

### B1j-004: A search result whose host does not resolve crashes the whole lesson build
- Severity: Medium
- Confidence: Confirmed (probe `B1j/guard_gaierror_probe.py`)
- Category: correctness
- Where: `backend/graph/media/downloader.py:43-55` (`UrlGuard.check`, outside the `try`), `:71-88`; `backend/graph/nodes/media_agent.py:124-128` (`except MediaError` only)
- Evidence: the probe loads the real `UrlGuard` and `MediaDownloader` with a resolver that raises what `socket.getaddrinfo` raises for a dead name. Output: `NOT a MediaError -> gaierror is MediaError: False | bases: ['gaierror', 'OSError', 'Exception']`. `_fetch` wraps only `httpx.HTTPError` around `client.stream`. `guard.check(url)` runs before it. `DownloadAndStoreNode.run` catches `MediaError` only.
- Impact: link rot is routine for third-party image URLs, and a DNS blip does the same. One unresolvable candidate raises out of the media sub-graph and `find_media`, and the run fails with an unexplained error. The design promises "nothing suitable becomes an SVG diagram, a lesson never has an empty slot" (LG, the `FindMediaNode` docstring). The learner's lesson fails, the credits are refunded, and Retry hits the same wall only if the same URL is chosen again. A lesson has up to ~9 media searches, so the odds add up.
- Recommended fix: in `UrlGuard.check`, wrap the resolver in `try/except OSError as exc: raise MediaError(f"{host} could not be resolved") from exc` (and also catch `ValueError` from `ip_address`). In `MediaDownloader._fetch`, also catch `OSError`. Tests in `tests/graph/media/test_downloader.py`: a resolver raising `socket.gaierror` gives a `MediaError`; in `tests/graph/nodes/test_media_agent.py`, a candidate with a dead host is reported back and the agent tries the next one (extend `make_library` in `tests/support/media.py` with a `resolve` argument).
- Fix size: S
- Related: B1j-003

### B1j-005: A GIPHY API key is sent to the model and the logs when a GIPHY call fails
- Severity: Medium
- Confidence: Confirmed (probe: an `httpx.HTTPStatusError` for a 403 prints the full request URL)
- Category: security
- Where: `backend/graph/media/sources.py:34-40` (`HttpMediaSource.get`), `:133` (the key is a query parameter); `backend/graph/nodes/media_agent.py:93-97` (`content = f"Search failed: {type(exc).__name__}: {exc}"`)
- Evidence:
  ```
  giphy search failed: HTTPStatusError: Client error '403 Forbidden' for url 'https://api.giphy.com/v1/gifs/search?api_key=SECRETKEY123&q=cat'
  ```
  `MediaError(f"{self.key} search failed: {type(exc).__name__}: {exc}")` embeds `str(exc)`, which for `HTTPStatusError` contains the request URL with the query string. `RunToolsNode` turns it into a `ToolMessage` that goes straight back to the model provider in the next `media.search` call, so the key is also recorded in the call record unless the redactor matches it.
- Impact: when GIPHY is enabled (`GIPHY_API_KEY` set) and returns a 4xx or 5xx (rate limit, bad key), the key is sent to the LLM provider and may be stored in `ModelCall`. It is an operator secret leaving the machine. Wikimedia and Openverse carry no key, so they are unaffected.
- Recommended fix:
  - In `HttpMediaSource.get`, build the message from `exc.response.status_code` and `exc.request.url.host + path` only (never the query), for `HTTPStatusError`. For other `HTTPError` use `type(exc).__name__`.
  - Move the GIPHY key to a request header if the API allows (it does not, so strip the query in the message).
  - Same treatment in `MediaDownloader._fetch` (`f"download failed: …{exc}"`), where the URL is public but still noisy.
  - Test in `tests/graph/media/test_sources.py`: a GIPHY source with key `"sekrit"` whose transport returns 403 must raise a `MediaError` whose text does not contain `sekrit`. It must fail without the fix.
- Fix size: S
- Related: B3g; AUDIT-RULES §2

### B1j-006: The media agent and the code-fix loop are checkpointed into Postgres, although the docs and a test say they are not
- Severity: Medium
- Confidence: Confirmed (probes `B1j/nested_checkpoint_probe.py` and `nested_dataclass_probe.py`, LangGraph 1.2.12)
- Category: design
- Where: `backend/graph/builder_base.py:16-20` (`build(self, checkpointer=None)`); `backend/graph/nodes/media_agent.py:8-9,240`; `backend/graph/nodes/build.py:103`; `tests/graph/nodes/test_media_agent.py:247-249`
- Evidence: the module docstring says the sub-graph runs "without a checkpointer: the session … is not JSON". But `Pregel.stream` (`pregel/main.py:2579-2582`) uses the parent's saver whenever `CONFIG_KEY_CHECKPOINTER` is in the context config, and `compile(checkpointer=None)` does not stop that. A parent with an `InMemorySaver` whose node calls a `compile()`d child gave `{'<root>': 3, 'o:<task id>': 4}` (the child wrote 4 checkpoints). With `compile(checkpointer=False)` it gave `{'<root>': 3}`. A dataclass in the child state (like `MediaSession`) serialises, and on reload LangGraph warns `Deserializing unregistered type … This will be blocked in a future version`. Re-running the parent node after a crash did not re-run the child's nodes (they resumed from their own saved checkpoint).
- Impact:
  - Every media search and every page compile writes several checkpoints (the media `ref` carries the image as base64, up to 4 MB per candidate, in state and writes) into the production Postgres saver.
  - The state contains a `MediaSession` object, which a future LangGraph version will refuse to load. A redelivered `find_media` would then fail.
  - Behaviour on redelivery differs from what the docstring says (sub-graph results are replayed).
  - The test named `test_the_graph_builder_compiles_without_a_checkpointer` only asserts `is not None`, so it proves nothing (B1j-021).
- Recommended fix:
  - In `GraphBuilder.build`, make the checkpointer an explicit choice: `build(self, checkpointer=None, *, nested=False)` passing `checkpointer=False` when `nested`. Make `MediaGraphBuilder` and `CodeFixLoopBuilder` set `nested = True` (class attribute).
  - Keep `_b64` out of state altogether by storing it on the finder instead.
  - Test: a parent graph with `InMemorySaver` whose node runs `MediaFinder` or `CodeFixer`. Assert `saver.list(...)` shows only the root namespace. It fails today (4 child checkpoints).
  - Add a note to `design.md` (§ media agent) on why nested graphs opt out.
- Fix size: S
- Related: B1j-021; LangGraph docs (checkpointer inheritance)

### B1j-007: A review fix that rewrites a test question with the same wording keeps the old question and answer key in the database
- Severity: Medium
- Confidence: Likely (code path proven; whether a model repeats the wording is likely but not measured)
- Category: correctness
- Where: `backend/graph/nodes/author.py:396-403` (`FixItemNode.replaced`); `backend/lessons/bank.py:17-35` (`QuestionBank.add`, `get_or_create` on `(lesson, stem_hash)`); `backend/graph/authoring.py:52-59` (`ContentWriter.question`)
- Evidence:
  ```python
  (stored,) = self.bank.add(state["lesson_id"], AuthoredJoinNode.batch(ctx), [question])
  if old.get("question_id") and old["question_id"] != stored["question_id"]:
      self.bank.replace_in_first_set(...)     # skipped when the stem hash is the same
  return {**test, "questions": [stored if q["id"] == question_id else q ...]}
  ```
  `bank.add` uses `get_or_create`, so a new question with the same normalised stem returns the old row, with the old payload (options, `correct_index`, marks). `stored` is `{**question, "question_id": old row id}`, so the state carries the new key while the row keeps the old one. Attempt 1 is served from `QuestionBank.first_set` (the rows), so learners are marked against the pre-fix key. The test file has no case where the fix reuses the stem: `test_a_fixed_question_replaces_only_its_own_cell…` uses a brand-new stem.
- Impact: the alignment judge flags "a test question with a wrong answer" (its own major-issue example). The natural fix keeps the question and changes the key. The writer is told not to repeat asked questions, so a model sometimes rewords, but when it does not the fix silently does nothing and the run reports success. Wrong marks for every taker of attempt 1 of that lesson. It also contradicts `design.md` line 2826 ("the record and the test can never differ").
- Recommended fix: in `ContentWriter.question`, add a problem when the new stem's hash equals the old question's (`StemHash.of`), for example `"Write a different question: this has the same wording as the one being replaced."` The graph then retries or keeps the old one with a warning. As a backstop, in `FixItemNode.replaced` raise or warn if `stored["question_id"] == old["question_id"]`. Tests: in `tests/graph/nodes/test_author.py::TestFixItem`, a fix whose reply keeps the old stem and changes `correct_index` must produce the "could not apply the review fix to the test" warning and leave `Question.payload` unchanged. Add the same case to `tests/graph/validators/test_lesson.py` if the check lives in the validator.
- Fix size: S
- Related: ML §4 (questions immutable, retired not edited); `design.md:2826`

### B1j-008: A Markdown image or link in the lesson text breaks the build or the viewer, and a CSP violation can never be repaired or degraded
- Severity: Medium
- Confidence: Likely (code reading; the render check was not run, per the rules)
- Category: correctness
- Where: `sandbox/src/scope/markdown.tsx:138-145` (default `a` and `img` renderers); `sandbox/src/harness.html:6` (CSP `img-src __MEDIA__ data:`); `sandbox/scripts/render-check.mjs:50-55,153-156`; `backend/graph/rendering.py:62-80` (`RenderPolicy`); `backend/graph/validators/lesson.py:43-76` (`PageValidator`)
- Evidence:
  - Neither the page prompt (`prompts/author.py` `WritePagePrompt`) nor `PageValidator` forbids Markdown images (`![x](https://…)`) or links, and the `Markdown` component renders both with defaults.
  - An image from any other host is refused by the CSP. The render check turns the console message `Refused to load…` into `report.security`, which makes `report.ok` false with no broken page or component to blame.
  - `RenderPolicy.decide` then sees `repairable == False`. It falls back to the standard layout everywhere (which renders the same data), then fails after round 3. The run fails with "Blocked by the CSP". The text is data, so Retry fails the same way.
  - A link (`[Khan Academy](https://…)`) passes the render check, because it only clicks buttons. In the learner's iframe a click navigates the frame itself. `sandbox="allow-scripts"` allows that, and the CSP has no navigation directive. The lesson viewer is replaced by the external page or an error, until the learner reloads.
  - The `URL_PATTERN` scan covers only the generated TSX, never the `LESSON` data.
- Impact: this contradicts the stated failure policy "generated layout is never worth failing a lesson for" (`lesson-graph.md:373`). An image in a model's Markdown is unlikely but unconstrained, and one occurrence fails a whole build (and its retries). Links are ordinary in model prose. The same "unattributed security violation fails everything" rule also applies to any blocked request from an interactive: nothing can name the component, so it cannot be dropped.
- Recommended fix:
  - In `markdown.tsx`, override `a` (render the text only, or `<span>` with the URL in a `title`) and `img` (render nothing or the alt text) in `components`, so data can never navigate or load.
  - Add a `PageValidator` rule that rejects `](` followed by `http`, `<img`, and `![` in section bodies and callouts, with a retry message.
  - In `RenderPolicy`, when `security` is the only problem, attribute it where possible (the render check can record the failing page) so a page or component can be repaired or dropped.
  - Tests: a `bad/` content fixture or a `tests/graph/test_sandbox.py` render case for a page whose data holds `![x](https://evil.example/a.png)` (the report must not be a security violation after the override) and for a link click (the frame must not navigate: assert on a `beforeunload` or a click that posts no navigation); a `tests/graph/validators/test_lesson.py` case for the new rule.
- Fix size: M
- Related: B1j-001; LG failure policy; F2b (viewer)

### B1j-009: Media attribution is incomplete and `source_url` is never shown, against the data-model spec
- Severity: Medium
- Confidence: Likely (code against the spec; licence terms are not legal advice)
- Category: spec-mismatch
- Where: `sandbox/src/scope/figure.tsx:16-24`; `backend/graph/media/licenses.py:10-19` (versions are dropped); `backend/graph/media/sources.py:65-79,100-115` (no licence URL kept); `docs/architecture/data-model.md:193`
- Evidence: the spec says `source_url / license / attribution` are "Displayed under the figure". `Figure` shows `caption · attribution · license` and ignores `source_url`, although the `Media` type declares it. The shown licence is the normalised short name (`cc-by-sa`, lowercase, no version), because `LicensePolicy.normalise` strips the version and neither source keeps `LicenseUrl` (Wikimedia `extmetadata`) or `license_url` (Openverse). CC BY and BY-SA ask for the author, a link to the source, and a link to the licence, with the version.
- Impact: lessons that use the images do not meet the licence terms the product relies on for "openly licensed". CC terms end for a non-complying reuse. The exposure grows with a public launch. A reviewer reading the spec sees a promised link that is not there.
- Recommended fix: store the original licence name, version and licence URL on the result (`WikimediaSource`: `meta["LicenseUrl"]`; `OpenverseSource`: `license_url` and `license_version`), and add them to `MediaAsset` (new nullable columns, a migration) and to `LessonData.media_entry`. In `Figure`, render title or caption, author, a link-looking text of the source page, and the licence name with version (as text, since links navigate the frame; see B1j-008, so render plain text and let the app show clickable credits in its own chrome). Tests: `tests/graph/media/test_sources.py` asserts the URL and version are kept; a `lessons` test asserts they reach `LESSON.media`.
- Fix size: M
- Related: LS-05; B1j-008

### B1j-010: The code sanitizer deletes or rewrites lines inside multi-line strings
- Severity: Low
- Confidence: Confirmed (run against `graph/sanitizer.py`)
- Category: correctness
- Where: `backend/graph/sanitizer.py:16-25` (`CodeSanitizer.sanitize`)
- Evidence: input with a template literal holding sample code:
  ```
  const SAMPLE = `
  import bisect
  export PATH=/usr/bin
  render(x)
  print(bisect.bisect([1,2,3], 2))
  `;
  ```
  becomes ``const SAMPLE = `\nPATH=/usr/bin\nprint(bisect.bisect([1,2,3], 2))\n` ``: the `import` and `render(` lines are dropped and `export ` is stripped. The scan is line-based and knows nothing about strings.
- Impact: a `code_playground` or any widget that shows source code (a likely interactive for a programming topic) loses its example's `import` lines or gets text changed, with no error.
- Recommended fix: do the stripping on the Babel AST (top-level `ImportDeclaration`, `ExportNamedDeclaration`/`ExportDefaultDeclaration` unwrap, a top-level `render(...)` expression statement), or at least track whether a line is inside a template literal. The code could be done in `check.mjs` (a `sanitize` mode) and called by `SandboxRunner`. Test in `tests/graph/test_sanitizer.py`: the sample above must come through unchanged.
- Fix size: M
- Related: B1j-001 (an AST pass is shared)

### B1j-011: `MEDIA_ALLOW_PRIVATE_HOSTS` has no deploy safety check
- Severity: Low
- Confidence: Confirmed
- Category: deploy
- Where: `backend/config/settings.py:216`; `backend/graph/media/downloader.py:47-48`; `docker-compose.e2e.yml:17`, `docker-compose.audit-mock.yml:13`
- Evidence: every other test-only switch (the fake gateway `payments.E004`, the fake sign-in `accounts.E005/E006`, the fake LLM `llm_registry.E001/E002`, the outbox mailer) has a system check that stops the app outside `DEBUG`. This one does not, and when it is on the guard returns before the scheme check, so plain `http` to any private address is accepted. The e2e and audit compose files already set it to `true`.
- Impact: copying an e2e environment to a real one turns SSRF protection off silently.
- Recommended fix: add `media.E001` ("MEDIA_ALLOW_PRIVATE_HOSTS is only for DEBUG") next to the other safety checks, with a test in `tests/graph/media/` modelled on `tests/payments/test_safety_checks.py`.
- Fix size: S
- Related: B1j-003; LS-05

### B1j-012: Media files are orphaned, and a new HTTP client is created for every run segment
- Severity: Low
- Confidence: Likely
- Category: code-quality
- Where: `backend/graph/nodes/build.py:297` (`MediaAsset…exclude(...).delete()` removes rows, not files); `backend/graph/nodes/author.py:389-391` (`FixItemNode` replaces `media[target_id]` without discarding the old file); `backend/graph/nodes/media_agent.py:130` (stores before the vision check); `backend/graph/media/library.py:46`
- Evidence: the only `discard` call is in `VerifyMediaNode` for a rejected picture. The row delete in `PersistLessonNode`, a media fix that replaces an earlier ref, and a run that fails or is retried between `store` and the end all leave the file on disk. `MediaLibrary.default()` builds a new `httpx.Client` that is never closed, and `default_context()` runs per execution segment.
- Impact: disk grows by every unused or replaced image; lesson deletion cannot find them (the row is gone).
- Recommended fix: have `PersistLessonNode` and `FixItemNode` call `MediaStorage.discard` for the refs they drop (or sweep `lesson-media/<lesson>/` for ids not in the final set); keep one process-wide client (a module-level lazily-built `MediaClient` object) closed on worker shutdown. Test: a `TestPersist` case with an unused stored file asserts it is gone.
- Fix size: S

### B1j-013: `submit_media` accepts any number of candidates, and a download has no total deadline
- Severity: Low
- Confidence: Likely
- Category: performance
- Where: `backend/graph/schemas/interactive.py:370-373` (`MediaSelection.candidates`, "1-3" is a description only); `backend/graph/nodes/media_agent.py:123-140`; `backend/graph/media/downloader.py:71-88`
- Evidence: the model can submit more than three candidates. `DownloadAndStoreNode` tries them one after another, each with `httpx` timeouts of 15 s per operation and up to 4 redirects and 8 MB. A host that sends a byte at a time never trips a per-read timeout.
- Impact: one badly behaved model reply or host holds a worker thread (and the run's progress events) for many minutes.
- Recommended fix: `Field(max_length=3)` on `candidates`; in `_fetch` check a `time.monotonic()` deadline (say 30 s) inside the chunk loop; test both in `tests/graph/media/test_downloader.py` and `test_media_agent.py`.
- Fix size: S
- Related: B1j-003

### B1j-014: `find_media` does not degrade when the media models are all down, although `verify_media` does
- Severity: Low
- Confidence: Likely
- Category: design
- Where: `backend/graph/nodes/author.py:280-306` (`FindMediaNode.run`); `backend/graph/nodes/media_agent.py:176-179` (only `media.verify` catches `AllModelsFailed`)
- Evidence: `MediaFinder.find` lets `AllModelsFailed` from `media.search` escape, and the node does not catch it. The run fails even though the lesson already has a defined fallback (an SVG diagram through `interactive.generate`, a different model chain).
- Impact: an outage of the `media.search` chain (a different chain from the code writer's) fails the build for a feature the docs call optional.
- Recommended fix: in `FindMediaNode.run`, catch `AllModelsFailed` around `self.finder.find(...)`, warn, and take the SVG path. Test: `tests/graph/nodes/test_author.py::TestFindMedia` with a scripted `AllModelsFailed` for `media.search`.
- Fix size: S

### B1j-015: A page fix can leave an interactive anchored to a section that no longer exists, and nothing says so
- Severity: Low
- Confidence: Likely
- Category: correctness
- Where: `backend/graph/nodes/author.py:378-380` (`FixItemNode` page branch); `backend/graph/validators/lesson.py:43-76` (`PageValidator`, no anchor check); `backend/graph/codegen.py:27-30,46-61` (`template_page` and `placements_for` match on section ids)
- Evidence: the interactive plan (anchors) is made after the pages, and a review fix rewrites a page with only the outline for guidance. The page validator checks id uniqueness, not that the section ids the interactives anchor to still exist. A placement keyed to a missing id is never matched by `template_page`, and the compile prompt names a section that is not there.
- Impact: the learner silently loses a built interactive or figure. Low because the writer is told to keep ids `s1…sN` in outline order.
- Recommended fix: pass the anchor ids of the page's specs to `ContentWriter.page` as a required-ids list and add them to `PageValidator`'s problems (`"Keep sections s2, s4: interactives are anchored there"`); also warn in `placements_for` callers when a spec's anchor is missing. Test: `tests/graph/nodes/test_author.py::TestFixItem` with a fixed page that drops `s2`.
- Fix size: S

### B1j-016: The "shown unchecked" warning of the media vision check is not saved on the lesson
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where: `backend/graph/nodes/media_agent.py:176-179`
- Evidence: `ctx.warn(...)` returns the list to add to the state (`context.py:123-126`), but here the return value is dropped and `MediaState` has no `warnings` key. The event goes to the live stream only, and the test (`test_a_picture_the_vision_models_could_not_judge…`) asserts the event only.
- Impact: `Lesson.warnings`, which `persist_lesson` writes from the state, never mentions the unchecked picture.
- Recommended fix: add `warnings` to `MediaState`, return it from `VerifyMediaNode`, and have `MediaFinder.find` return it (or put the message on the ref) so `FindMediaNode` can add it to the state. Test: extend that test to assert the warning reaches the `find_media` node's update.
- Fix size: S

### B1j-017: A missing sandbox is handled three different ways
- Severity: Low
- Confidence: Confirmed
- Category: design
- Where: `backend/graph/sandbox.py:113-121,73-76,123-126`; `backend/graph/context.py:86` (`sandbox: CodeSandbox | None = None`); `backend/graph/authoring.py:27,46,78`
- Evidence: `latex()` returns `[]` and logs when the sandbox is not installed (the LaTeX check is silently skipped), `check_code()` and `render_check()` raise `SandboxError`, and `FlowContext.sandbox` is optional while every node calls it without a guard.
- Impact: a worker without Node would pass pages with unparseable LaTeX and then fail at the first component check, so the failure shows late and mixed. Lessons with broken LaTeX would show raw errors in the viewer.
- Recommended fix: decide once. Make the sandbox required (non-optional field, `default_context` always builds it, a system check that `SandboxRunner().available()` outside tests) and let `latex()` raise like the others.
- Fix size: S

### B1j-018: Complexity hotspots and one file over 400 lines
- Severity: Low
- Confidence: Confirmed (`radon cc -s -n C`, output in `B1j/radon-cc.txt`)
- Category: code-quality
- Where: `validators/lesson.py:47` `PageValidator.validate` CC 20, `:126` `InteractivePlanValidator.validate` 16, `:18` `PlanValidator.validate` 15; `media/sources.py:46` `WikimediaSource.search` 15, `:88` `OpenverseSource.search` 13; `alignment.py:46` `fixable` 14; `rendering.py:82` `RenderPolicy.fallback` 14, `:17` `PageParts.of` 11; `repair.py:34` `locate` 13, `:69` `RegressionCheck.problems` 12; `nodes/author.py:373` `FixItemNode.run` 11, `UsableSpecs.of` 11; `nodes/build_routers.py:26` 12. Radon `mi` is A for every file. `nodes/author.py` is 410 lines and holds four jobs (plan, pages and test, widgets and media, the alignment judge and fixes).
- Impact: these are the places the next change will break.
- Recommended fix:
  - Split `PageValidator.validate` into small rule objects (`SectionShape`, `ConceptCoverage`, `MathExpressions`, `CodeSnippets`) behind the same `validate`.
  - Move the shared Wikimedia/Openverse result mapping to a `SearchResult.of(...)` builder on the base.
  - Break `FixItemNode.run` into one method per target (`fix_page`, `fix_question`, `fix_media`, `fix_component`).
  - Split `nodes/author.py` into `plan.py`, `pages.py`, `widgets.py`, `alignment_nodes.py` (behaviour-neutral, tests unchanged apart from imports).
- Fix size: M

### B1j-019: Duplicated knowledge: lazy collaborators, the `Interactive_` prefix, and default settings
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where:
  - The lazy property `self._x = self._x or X()` is copied six times: `FindMediaNode`, `FixItemNode`, `CompilePageNode`, `RepairPageNode`, `RepairComponentNode`, `RepairRuntimeNode`.
  - The literal `Interactive_` is spelled in `schemas/interactive.py:357` (`component_name`), `repair.py:31,52`, `sandbox/scripts/render-check.mjs:135`, and in the prompts. The inverse mapping (`{component_name(id): id}`) is rebuilt in `build_routers.py:36` and `rendering.py:84`.
  - Defaults of settings are repeated at each reader: `max_interactives_per_page` 3 in `author.py:200`, `validators/lesson.py:129`, `prompts/author.py:142`; `alignment_min_score` 3, `alignment_max_rounds` 2, `render_check_max_rounds` 2; `media_sources` and licences in `media_agent.py:43` — all next to the same defaults in `FlowSettings`.
  - Module-level `assembler = DocumentAssembler()` in `rendering.py`, `nodes/build.py`, `nodes/repair.py`.
- Impact: a prefix or default changed in one place drifts. The two Python sides and the JS side must agree for repair to find a component.
- Recommended fix:
  - Put `COMPONENT_PREFIX` in one Python class (`ComponentNames` with `of(spec_id)`, `spec_id_of(name)` and the regexes) and read the prefix from `scope-names.mjs` or pass it to `render-check.mjs` in the request.
  - Read settings through one `FlowLimits.of(state["settings"])` value object that holds the defaults once (a snapshot always carries the real value).
  - Add a tiny `Lazy` helper or build the collaborator in `__init__` (graph construction is cheap enough for the tests that care).
- Fix size: M
- Related: B1j-020

### B1j-020: Small departures from the "all behaviour in classes" rule
- Severity: Low
- Confidence: Confirmed
- Category: design
- Where:
  - `backend/graph/sandbox.py:47` `_format` is a new module-level function that holds logic. The others in the slice (`sources_of`, `strip_html`, `component_name`, `public_question`) are already on the refactor backlog and are not repeated here.
  - `RenderCheckNode.media_files` (`nodes/build.py:224-230`) is a static helper with function-local imports (`Path`, `settings`) that another graph's node (`VerifyRepairNode`) calls through the other node's class.
  - `PlanRouter.__call__` (`author_routers.py:15-17`) assigns a variable only to return it.
  - `FinalTest(questions=[]).title` is built to read a default title (`author.py:161`).
- Impact: small, but they are the pattern the design rules forbid, in code that predates none of them.
- Recommended fix: make `_format` a method of a `CheckErrorFormatter` (or on `CheckResult.of`); move `media_files` to `PageParts` (it already owns `asset_ids`), importing at the top of the module; read the title from a constant on `FinalTest`.
- Fix size: S
- Related: `docs/architecture/design.md` refactor backlog

### B1j-021: Test gaps and tests that cannot fail
- Severity: Low
- Confidence: Confirmed
- Category: test-gap
- Where:
  - `tests/graph/nodes/test_media_agent.py:247-249` `test_the_graph_builder_compiles_without_a_checkpointer` asserts `build() is not None` and `json.dumps({"ok": True})`. It cannot fail, and it hides B1j-006.
  - There is no test for: a dead host (B1j-004), a secret in a source error (B1j-005), a fix that keeps the question wording (B1j-007), an evasion form of generated code (B1j-001), Markdown data with an image or link (B1j-008), a private-network address other than the six listed (B1j-003).
  - `tests/graph/media/test_library.py:73-86` uses `try/except/else` with `# pragma: no cover` instead of `pytest.raises`.
  - `tests/graph/nodes/test_author.py:294` asserts only `pages is not None`; `tests/graph/prompts/test_prompts.py:244` asserts an `or`.
  - The sandbox and render tests skip silently when Node, `node_modules` or `dist/` is missing (`test_sandbox.py:38,165`). CI builds the image with them, so it runs there; a local run without `make up` skips the security fixtures with no warning in the summary beyond "skipped".
- Impact: the behaviours in the Medium findings above have no tests, and one test is a placebo.
- Recommended fix: add the tests named in each finding; replace the placebo with the checkpoint test in B1j-006; use `pytest.raises` in `test_library.py`; make the skip a hard failure in CI (`CI=true` env) so a missing sandbox cannot hide the gate.
- Fix size: M

### B1j-022: `LicensePolicy.allowed` is dead code
- Severity: Low
- Confidence: Confirmed (no caller outside tests)
- Category: dead-code
- Where: `backend/graph/media/licenses.py:21-23`; callers: `tests/graph/media/test_licenses.py` only. `WikimediaSource` and `OpenverseSource` do `LicensePolicy.normalise(raw) not in session.allowed_licenses` themselves.
- Impact: two spellings of one rule can drift.
- Recommended fix: use `LicensePolicy.allowed` in both sources and in `MediaSession` (or delete it and its tests).
- Fix size: S

### B1j-023: `design.md` does not name several classes this slice added
- Severity: Low
- Confidence: Confirmed (`grep -c` on `docs/architecture/design.md`)
- Category: code-quality
- Where: `docs/architecture/design.md`; counts of 0 for `AlignmentPolicy`, `UsableSpecs`, `WidgetStatus`, `MediaAssets`, `MediaFinder`, `HttpMediaSource`. `CLAUDE.md` says a new class goes into `design.md` in the same change. Line 2826 says the record and the test "can never differ", which B1j-007 contradicts.
- Recommended fix: add the six to the Stage B/media class diagrams, with the Strategy/Template/Facade role of each, in the change that closes the Medium findings.
- Fix size: S

### B1j-024: Linters (summary)
- Severity: Info
- Confidence: Confirmed
- Category: code-quality
- Where: `ruff check` (backend config) over the 31 slice files and the slice's tests: 0 findings. `radon cc -a`: average A (3.81) over 317 blocks, 14 blocks C-rated (B1j-018), none D or worse. `radon mi`: A for every file. `mypy` is not configured for the backend. Type hints are present on public methods, with gaps: `RenderPolicy.decide(report, …)` and `fallback(…, report)` leave `report` untyped, and `SandboxRunner.check_code` types its list defaults as `()`.
- Recommended fix: none now; if mypy is added later, start with `graph/sandbox.py` and `graph/rendering.py`.

### B1j-025: Third-party text reaches the media agent's prompt
- Severity: Info
- Confidence: Confirmed
- Category: security
- Where: `backend/graph/media/sources.py` (titles, descriptions, attribution) → `backend/graph/media/library.py:70-74` → the `ToolMessage` in `media_agent.py:97`
- Evidence: image titles, tags and descriptions from Wikimedia and Openverse are given to the model as tool results.
- Impact: the agent can only choose among URLs the tools returned, and the later stages treat what it returns as untrusted data (download guards, licence check, vision check), so an injected description can at most steer which candidate is picked. Noting it so B3g does not have to rediscover it. The vision model's `alt_text` and `caption` come back into the lesson as plain text, which React escapes.
- Recommended fix: none needed. Optionally strip control text and cap description length in `strip_html`.

### B1j-026: Retry after a failed render check re-runs the same, unchanged code
- Severity: Info
- Confidence: Likely
- Category: design
- Where: `backend/graph/nodes/build.py:216-221` (`failed_node: "assemble_document"`, `retry_keys: ["render"]`); `lesson-graph.md:373` (stated behaviour)
- Evidence: after the last round the pages are already the standard layout. Retry resumes at `assemble_document` with the same `page_code`, so a deterministic failure fails again. Only a timing-dependent failure (a loaded machine, an 8 s page deadline) can pass.
- Impact: none beyond a wasted Retry. It matches the spec, so no action; noted because "Retry" is promised to the learner.
- Recommended fix: none now. A "decision to revisit" if flaky render failures show up in the live runs: resume at `prepare_build`.

## 4. What's good

- **`ContentWriter` is the one writer** for first drafts and fixes, and returns the content together with the validator's problems, so the join decides. A fix is held to the same rules as a draft.
- **Decisions in code, not by the model:**
  - `AlignmentPolicy.decide` recomputes `passed` from the scores and only fixes items that exist. This closed a real crash.
  - `RenderPolicy` is a pure function of the report and the round count.
  - The level and the blueprint are set in code after the plan (`PlanLessonNode.to_state`).
- **The failure ladder** is easy to follow and tested, from `CodeFixer`, `RepairPageNode` and the template layout (`DocumentAssembler.template_page`) to the run failing.
- **The runtime repair graph** is conservative. It checks the version, finds the target from the error, refuses unchanged code, runs the cheap checks (static, regression) before the browser, and saves under `select_for_update` with a re-check of `code_version`. A learner's report is bounded (2,000 and 8,000 characters) and counted (`max_auto_runtime_repairs`).
- **The media pipeline's design:** ports (`MediaSource` Protocol, `HttpMediaSource` base), a facade, a signed-URL-only exposure, only URLs from this session's searches, redirects followed by hand with a check per hop, type sniffed from bytes, size and pixel limits, SVG excluded, an 8 MB decompression-safe stream.
- **A single scope list** (`scope-names.mjs`) drives both the checker and a start-up check in `runtime.tsx` that the runtime provides every name. The render check loads the same bundle and harness (with its CSP) as the browser, so what passes is what the learner sees.
- **`SandboxRunner` fails loudly** (timeouts, crashes and garbage output are `SandboxError`), and the tests prove each.
- **The tests:** behaviour names, a header with the use cases, fake gateway and fake sources, a real browser case for the repair acceptance path, and no `mock.patch`. The fixture-driven `check.mjs` tests are the right shape to extend.

## 5. Coverage ledger

| Unit | Status |
|---|---|
| `graph/alignment.py` | reviewed |
| `graph/authoring.py` | reviewed |
| `graph/codegen.py` | reviewed |
| `graph/rendering.py` | reviewed |
| `graph/repair.py` | reviewed |
| `graph/sandbox.py` | reviewed |
| `graph/sanitizer.py` | reviewed (probe run) |
| `graph/media/{__init__,downloader,errors,library,licenses,session,sources,storage}.py` | reviewed |
| `graph/nodes/author.py`, `author_routers.py`, `authoring_media.py` | reviewed |
| `graph/nodes/build.py`, `build_routers.py` | reviewed |
| `graph/nodes/media_agent.py` | reviewed |
| `graph/nodes/repair.py` | reviewed |
| `graph/prompts/{author,build,media}.py` | reviewed (prompt injection beyond what is noted in B1j-025 belongs to B3g) |
| `graph/validators/lesson.py` | reviewed |
| `graph/schemas/{lesson,interactive}.py` | reviewed |
| `sandbox/scripts/check.mjs`, `render-check.mjs`, `build.mjs` | reviewed (`check.mjs` exercised with `node`; `render-check.mjs` and `build.mjs` read only, no browser) |
| `sandbox/src/{scope-names.mjs,runtime.tsx,harness.html,css-modules.d.ts}` | reviewed |
| `sandbox/src/scope/{assessment,blocks,code,figure,host,index,markdown,shell}` | reviewed |
| `sandbox/fixtures/bad/*` (24), `fixtures/good/*` (4) | reviewed |
| Context files read (not in scope, for evidence): `graph/{context,builder_base,state}.py`, `graph/nodes/{base,branches}.py`, `lessons/bank.py`, `lessons/services.py:request_repair/restore`, `lessons/document.py:LessonSource`, `lessons/serializers.py` (repair error), `frontend/lib/sandbox-bridge.ts`, `components/lessons/lesson-sandbox.tsx`, `backend/Dockerfile`, `.github/workflows/ci.yml` | reviewed for evidence only |
| Tests: `tests/graph/test_{author_graph,build_graph,repair_graph,codegen,rendering,repair,sandbox,sanitizer,alignment}.py` | reviewed (`test_sandbox.py`, `test_sanitizer.py` fully; the graph wiring files by header and test names plus the cases named in findings) |
| Tests: `tests/graph/media/*` (4 files) | reviewed |
| Tests: `tests/graph/nodes/test_{author,build,media_agent,repair}.py` | reviewed (`test_media_agent.py` and `TestFixItem` in full; the rest by header, test names and sampled bodies) |
| Tests: `tests/graph/prompts/*`, `tests/graph/validators/test_lesson.py` | partial: headers, test names and grep for weak assertions; bodies not read line by line |
| Spec rules: LS-04, LS-05 (guard, licences, signed URL), LS-06 (four layers), MK/BD rules not in this slice | LS-04 and LS-05 reviewed; LS-06 reviewed (B1j-001, B1j-002); the signed-URL HMAC is in `lessons/media_urls.py` (slice g) and was not reviewed |
| Not done: running any test (they need Docker Postgres); running `render-check.mjs` (no browser); any live call | not reviewed (by instruction) |

## 6. Commands run

```
git rev-parse HEAD; git rev-parse "audit-baseline-2026-11-21^{commit}"; git diff --stat audit-baseline-2026-11-21 -- backend sandbox tests frontend
cd backend && .venv/bin/ruff check <the 31 slice files>               # All checks passed
cd backend && .venv/bin/ruff check --config pyproject.toml <slice tests>   # All checks passed
uvx --offline radon cc -s -n C <slice files> | tee docs/audit/2026-11-21/B1j/radon-cc.txt
uvx --offline radon mi -s <slice files>; uvx --offline radon cc -a <slice files>
docs/audit/2026-11-21/B1j/run_check.sh '<tsx>'        # node sandbox/scripts/check.mjs on crafted snippets (B1j-001)
backend/.venv/bin/python -I docs/audit/2026-11-21/B1j/nested_checkpoint_probe.py        # {'<root>': 3, 'o:…': 4}
backend/.venv/bin/python -I docs/audit/2026-11-21/B1j/nested_checkpoint_false_probe.py   # {'<root>': 3}
backend/.venv/bin/python -I docs/audit/2026-11-21/B1j/nested_resume_probe.py
backend/.venv/bin/python -I docs/audit/2026-11-21/B1j/nested_twice_probe.py
backend/.venv/bin/python -I docs/audit/2026-11-21/B1j/nested_dataclass_probe.py
backend/.venv/bin/python -I docs/audit/2026-11-21/B1j/guard_gaierror_probe.py            # NOT a MediaError -> gaierror
backend/.venv/bin/python -I -c "…ipaddress checks for 100.64.0.1, 224.0.0.1, ::ffff:…, 2002:7f00:1::…"
backend/.venv/bin/python -I -c "…httpx HTTPStatusError message with an api_key query…"   # B1j-005
backend/.venv/bin/python -I - (CodeSanitizer on a multi-line template string)            # B1j-010
grep -c <class> docs/architecture/design.md                                              # B1j-023
```

No secret values were read or printed. No setting that sends data off the machine was set. No network request, Docker container or browser was started. Every probe used fakes or in-memory stand-ins.
