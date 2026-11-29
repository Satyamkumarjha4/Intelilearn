# F2d: Console I: shell, overview, usage, runs (frontend code)

## 1. Header

- **Stage:** F2d (frontend code, slice 4 of 6), paths per `00-scope-map.md` §4.3 row F2d.
- **Agent:** frontend-code audit agent, Sonnet 5.5, effort medium.
- **Baseline:** tag `audit-baseline-2026-11-21`, SHA `c56dc680c3c238d948894a63bb2b21cc09182bcb`. `git status` shows nothing changed under `frontend/` (only `docs/audit/`, `prompt` and the rules file are modified or untracked).
- **Date:** 2026-11-23. **Mode:** none (read-only; no Docker, no browser, no live calls, no network). **Live tokens / spend:** 0 / $0.00.
- **Tooling rule followed:** `next typegen`, `tsc`, ESLint, `bun test` and knip ran only in a temp copy of `frontend/` under the session scratchpad (`node_modules` symlinked). Nothing was written into the repo except this report and `docs/audit/2026-11-21/F2d/` (proof tests and tool outputs).
- **Not done here:** `next build` (route sizes and first-load JS belong to F1, which builds once for the whole frontend); no browser, so UX findings are from code (marked Likely) unless a model-level proof is attached.

## 2. Summary

Slice read in full: 18 files under `app/console/`, 24 top-level `components/console/*` files, the 5 + 6 + 9 files of `overview/`, `usage/` and `runs/`, 16 `lib/` classes and their 16 test files. I also read, as context, `lib/api.ts`, `lib/run-follower.ts`, `lib/run-events.ts`, `components/confirm-dialog.tsx`, `components/credits/credits-provider.tsx`, `proxy.ts`, `app/layout.tsx`, `app/not-found.tsx`, the backend console views and services behind these screens, and `docs/reference/frontend.md` (console sections).

Tool results are clean: `tsc --noEmit` 0 errors (`strict: true`), ESLint 0 problems over the whole project, `bun test` 391 pass / 0 fail over the slice's 17 test files (the 16 plus `run-follower`). knip: 7 unused exports/types in this slice (F2d-014); nothing unused as a file.

The code is well structured: pure, tested `lib/` classes; thin components; one query layer for the overview, usage and sidebar; the page state really lives in the address; the console API answers `Cache-Control: no-store`, so there is no route for one user's console data to be cached for another. The staff gate works as documented: a learner makes no console request and sees the ordinary not-found page.

What matters:

1. The console's "404 means not staff" contract is also how it hides an expired session. `ConsoleApi` renews once a minute and retries, but two requests that fail together (the overview and the sidebar badge, which poll in step) race: the second is not retried and `useConsoleQuery` turns its 404 into the Not Found page, discarding unsaved edits (F2d-001).
2. A failed background refresh is invisible on the Overview and Usage pages: the old "Database working" pills stay up (F2d-002).
3. Several figures round or are defined in a way that hides problems (100% with failures, "133% made it to ready") (F2d-003).
4. The runs page sits outside the console's query layer (no auto-refresh, no 404 contract, a missing run is polled for ever) (F2d-004, F2d-005), and two search-box debouncers lose or overwrite input (F2d-006, F2d-007).

No Critical or High finding.

| Severity | Count |
|---|---|
| Critical | 0 |
| High | 0 |
| Medium | 2 |
| Low | 13 |
| Info | 1 |

## 3. Findings

Each finding names its heading (Structure, Server/client, Data and cache, Jobs, Forms, Errors, State, Types, Rich content, Hygiene) in its Category line. Server/client had no findings, and "Data and cache" has no cross-user leak (see section 4).

### F2d-001: Two console requests that meet the expired-session 404 together: the second gives the 404 back and the whole console turns into "We couldn't find that page"
- Severity: Medium
- Confidence: Confirmed at model level (`ConsoleApi` driven with a fake client that behaves like the real one); not seen in a browser
- Category: correctness (Errors / Data)
- Where: `lib/console-api.ts:333-348` (`send`, `refreshedRecently`), `components/console/use-console-query.ts:13-17`, `components/console/console-sidebar.tsx:52`, `components/console/overview/overview-view.tsx:31`
- Evidence: the console answers anyone without a valid access cookie with 404 (`backend/console/access.py`: `ConsolePermission` raises `NotFound`), so an expired session (`lc_access` lives 30 minutes, `JWT_ACCESS_MINUTES`) never gets the 401 that makes `ApiClient` renew. `ConsoleApi` therefore renews on a 404 and retries once, "at most one renewal a minute":
  ```ts
  if (!(error instanceof ApiError) || error.status !== 404 || !(await this.refreshedRecently())) throw error;
  private async refreshedRecently() {
    if (this.now() - this.lastRefresh < 60_000) return false;   // true for the second caller, at once
    this.lastRefresh = this.now();
    return this.client.refreshSession();
  }
  ```
  The second concurrent 404 sees `lastRefresh` already set, returns false without waiting for the renewal that is in flight, and throws. Proof `F2d/f2d-concurrent-404.test.ts` (overview and failed-runs fired together, 20 ms renewal): results `["fulfilled","rejected"]`, 1 refresh. The two calls are exactly what happens: the overview and the sidebar badge both use `refetchInterval: 60_000` and start together, and `refetchOnWindowFocus` (default on, 30 s stale time) fires every active query at once when a staff member comes back to the tab after 30 minutes. `useConsoleQuery` then calls `notFound()` "while rendering" for any query whose `error` is a 404, even when the query has data (proof `F2d/f2d-stale-poll.test.ts`, second test). The sidebar's query runs on every console page, so every console page is hit. Nothing in the app renews the session meanwhile (`CreditsProvider` does poll `/credits/balance` under `/console`, where its chip is not shown, but it too would race the console requests; and `lib/console-api.test.ts` only has sequential cases).
- Impact: a staff member who leaves the console open for half an hour, or returns to it, gets the root "We couldn't find that page" screen (no sidebar; `SiteHeader` is hidden under `/console`; the only button is "Back to my lessons"). On the Routing page the same race unmounts the form and discards unsaved edits: its `profiles` query (5-minute stale time) and the sidebar badge refetch together on focus (the Lesson settings page is exposed the same way through the sidebar badge plus any other stale query). The same happens for any real 404 on a background refresh. A dead refresh token (7 days, or after a password reset) gives the same Not Found page instead of the sign-in page. Workaround: reload.
- Recommended fix: in `ConsoleApi`, keep the renewal as a shared promise (`private renewing: Promise<boolean> | null`) and let every 404 caller `await` it and retry once, while the once-a-minute limit only decides whether to *start* a renewal. In `useConsoleQuery` and `notFoundIfRefused`, call `notFound()` only when the query has no data (`query.error` is a 404 and `query.data === undefined`); on a background 404 show the error state and refresh the session. Treat a failed renewal as "signed out" (go to `/auth?next=`) rather than "not found". Tests (fail without the fix): two concurrent calls both succeed after one renewal; a 404 on a refetch with data does not throw `notFound()`; add a component-level test of `useConsoleQuery` if a DOM test setup is added (F2d-015).
- Fix size: S-M
- Related: F2a-004, F2a-008 (session handling); F3-011 (client gate); `docs/reference/frontend.md` "Access" (promises every 404 renders not-found); `docs/reference/frontend.md` "Known limits" (CSV export)

### F2d-002: A failed background refresh is invisible: Overview and Usage keep drawing the last good numbers, health pills included
- Severity: Medium
- Confidence: Confirmed at model level (`QueryObserver` run: `status: "error"`, `hasData: true`)
- Category: correctness / ux (Errors)
- Where: `components/console/overview/overview-view.tsx:49` (`if (error && !data)`), `components/console/usage/usage-view.tsx:56`, `components/console/usage/revenue-card.tsx:14`, `components/console/console-sidebar.tsx:52`
- Evidence: TanStack Query keeps `data` when a refetch fails and sets `error`. Both views draw the error state only when there is no data, and show nothing about `isRefetchError`, `dataUpdatedAt` or `isFetching`. The overview page exists to say "is Socra healthy": polled every minute, a 502, a timeout or a throttle (429; `shouldRetry` asks again twice) leaves "Database 4 ms / Redis 2 ms / Workers 2 running" on screen with a green dot for as long as the backend is down. Proof `F2d/f2d-stale-poll.test.ts` first test. The sidebar badge silently keeps its old count.
- Impact: during an outage the operations page reads healthy. A staff member who leaves it on a second monitor is told nothing.
- Recommended fix: show a thin banner "Could not refresh at 14:32 (showing the figures from 14:30). Try again" when `isRefetchError` is true, and a "Updated 2 min ago" line from `dataUpdatedAt` in `PageHeader` actions; dim the health pills when stale. Test: a pure `Staleness` helper in `lib/` (text from `dataUpdatedAt`, `isRefetchError`) with unit tests.
- Fix size: S
- Related: F2d-001 (same query layer), `docs/reference/frontend.md` ("Health and attention are polled every minute")

### F2d-003: Rounding and definitions hide problems: "100%" with failures, "133% made it to ready", a funnel that cannot be read as a funnel
- Severity: Low
- Confidence: Confirmed (`F2d/f2d-rounding.test.ts`)
- Category: correctness (Hygiene)
- Where: `lib/console-format.ts:71-73` (`percent`, zero decimals), `lib/console-charts.ts:199-213` (`OverviewKpis.finished`), `:227-240` (`worked`), `components/console/usage/steps-card.tsx:13,37` ("Worked", "Fell through" columns)
- Evidence: 997 of 1,000 calls worked and 3 failed: the tile reads "Model calls that worked 100%". 399 of 400 lessons finished, 1 failed: "399 / 400, 100% made it to ready · 1 failed". With `started: 3, finished: 4` (the API counts a lesson as finished by `updated_at` in the range, not by when it started: `console/services/overview.py` `LessonCounts`) the tile reads "4 / 3" and "133% made it to ready". The step table rounds `ok_pct` 99.95 to "100%" the same way.
- Impact: the two headline health figures round a small failure rate up to perfect. "x% of those started made it" is not a cohort rate, so on a quiet day it exceeds 100%.
- Recommended fix: show one decimal when the figure is within 1 point of 0 or 100 (`ConsoleFormat.percent` with a `nearEdge` rule: never print "100%" while the part is below the whole, never "0%" above zero); for the finished tile say "finished in the period" and do not call it a share when `finished > started` (or ask the API for a cohort). Tests: add `99.6 -> "99.6%"`, `100 -> "100%"`, and the 4/3 case to `console-format.test.ts` and `console-charts.test.ts`.
- Fix size: S
- Related: B1f/B2f (`LessonCounts` semantics)

### F2d-004: The runs page bypasses the console's query layer: no auto-refresh, no 404 contract, a duplicate failed-runs request, and two different "failed" counts
- Severity: Low
- Confidence: Likely (clear from code)
- Category: design / correctness (Data)
- Where: `components/console/runs/use-runs.ts`, `use-run-detail.ts`; `components/console/console-shell.tsx:14-15` ("TanStack Query is the console's only"); `lib/console-queries.ts:114-124` (`failedRuns`); `lib/run-filters.ts:113-117` (`tabLabel`)
- Evidence: `useRuns` and `useRunDetail` call `consoleApi` from `useEffect`. Consequences: (1) the doc's rule "any console endpoint answering 404 renders not-found" does not hold here (the error text "Not found." shows in an alert); (2) the list never refreshes by itself (a "Running" tab does not update when runs finish; only the Refresh button and the end of the open run refresh it); (3) `useRuns` sends the same `runs?status=failed&page_size=100` request as the sidebar badge, but with its own copy and no cache, on each mount and refresh; (4) "Failed · 100+" (all failed runs, newest 100, any age) and the sidebar badge (failed runs created in the last 24 hours) both say "failed" on one screen with different numbers.
- Impact: a monitoring page that needs a manual refresh and shows two counts that disagree; extra requests against the 120/min console throttle.
- Recommended fix: move the list to `useInfiniteQuery` (as `learners-view.tsx` already does) with `refetchInterval` while any listed run is active; read the failed count from `consoleQueries.failedRuns()` (or label the tab "Failed (last 24 h)"); keep `RunFollower` for the detail. Tests: `ConsoleQueries.runs(filters)` key and fetcher test, in the style of `console-queries.test.ts`.
- Fix size: M
- Related: F2d-005, F2d-007

### F2d-005: A run that is gone (404) is requested every 3 seconds for as long as the panel stays open, and each minute renews the session
- Severity: Low
- Confidence: Confirmed at model level (`F2d/f2d-follower-404.test.ts`: 200 loads in 10 minutes)
- Category: correctness (Jobs)
- Where: `lib/run-follower.ts:69-73` (`catch` always `schedule(POLL_MS)`), `components/console/runs/use-run-detail.ts:37`, `lib/console-api.ts:333-348`
- Evidence: `onError` marks the panel "That run isn't there (any more)" but the follower keeps polling; every poll is a 404 so `ConsoleApi` also starts a renewal once a minute (`POST /api/auth/refresh`, which rotates the refresh token). The run can be missing because the learner deleted the lesson, or from a pasted run id.
- Impact: harmless for one panel, but it is background traffic and token rotation for a state that will not change, with no way to stop it except closing the panel.
- Recommended fix: in `RunFollower.load`, treat a 404 (and any 4xx) as final: report it and stop; retry only 5xx, network errors and 429 with back-off. Test: a fake `load` that throws `ApiError(404)` is called once.
- Fix size: S
- Related: F2b (RunFollower is shared with the lesson page)

### F2d-006: `useDebouncedText` overwrites what was typed while its own write is still arriving in the address
- Severity: Low
- Confidence: Likely (state machine traced; no DOM test library is installed to run it)
- Category: state
- Where: `components/console/use-debounced-text.ts:9-17`; used by `people/learners-view.tsx:31` and other F2e pages
- Evidence: the hook writes `text.trim()` through `commit` 300 ms after the last key and treats a change of `committed` that differs from the *current* text as "the address changed by itself". Sequence: type "ab", pause; at 300 ms `router.replace(?q=ab)` starts; type "c" (text "abc") before the URL has updated; the URL lands (`committed` becomes "ab"); during render `committed !== text.trim()` so `setText("ab")` and the "c" is gone. `runs-view.tsx:36-44` solves the same problem correctly (it remembers what it last wrote in `committed.current` and ignores that value coming back), so there are two debouncers with different behaviour.
- Impact: lost characters in the search boxes when the navigation takes longer than the next keystroke (slow dev server: the only image runs `next dev`, F3-007; slow link).
- Recommended fix: use one hook. Keep `lastCommitted` in a ref and sync from the address only when `committed !== lastCommitted.current`; make `RunsView` use it. Test with a small reducer-style class in `lib/` (the logic is state, not DOM): typed text survives its own write coming back.
- Fix size: S
- Related: F2e (callers), F2d-007

### F2d-007: `RunsView` can overwrite a click made within 300 ms of typing, and "Show more" can append a stale page to a refreshed list
- Severity: Low
- Confidence: Likely
- Category: state
- Where: `components/console/runs/runs-view.tsx:33-35,54-63` (`go` and the debounce effect); `components/console/runs/use-runs.ts:57-70` (`loadMore`)
- Evidence: the debounce effect depends only on `[search]` (with an `eslint-disable`), so its timer calls the `go` of the render in which the text last changed, which captured that render's `filters`. A status tab or a row opened in the next 300 ms is written to the address, then the timer fires `go({ q })` from the old filters and writes the old `status`/`run` back (the tab flips back to "All", or the open run closes). In `loadMore`, `current.next` is the cursor of the old listing; if "Refresh" (or a finished run) replaces the listing with the same key while the request is in flight, `setListing` appends the old page to the new rows (`now.key === key` holds), which can duplicate rows (duplicate React keys `run.id`) or skip some.
- Impact: rare, self-inflicted confusion on the main monitoring page.
- Recommended fix: have `go` read the latest address (`useRef` that mirrors `filters`, or build the href from `window.location.search`); drop a `loadMore` result whose `round` differs from the current one (store `round` in the listing). Tests: `RunFilters.change` against the current filters; a `Listing` helper class in `lib/` with `append(page, fromRound)`.
- Fix size: S
- Related: F2d-004, F2d-006

### F2d-008: Staff see every learner's name, topics and rejected model output, reads are not logged, the search puts learner emails in the address, and the Privacy page does not mention staff access
- Severity: Low
- Confidence: Likely
- Category: privacy
- Where: `components/console/runs/runs-table.tsx:53-56`, `run-detail-panel.tsx:103-105`, `run-model-calls.tsx:30-34` (`rejected_output`), `runs-view.tsx` (`?q=`), `frontend/content/legal/privacy.md`; backend `console/services/runs.py` (`RunQuery`: search over names and emails), `console/views/base.py` (only writes are audited)
- Evidence: the run list shows `topic` and `learner_name` for every run of every learner; the detail shows the last 20 calls, including `rejected_output` ("what a lesson was about", kept 14 days by `REJECTED_OUTPUT_RETENTION_DAYS`). The search accepts an email and keeps it in `?q=` (browser history, any server log of page URLs). `privacy.md` lists what is collected and who it is shared with but says nothing about the operator reading learner topics and model outputs in an admin console; the controller is one individual, so the "staff" are probably the same person.
- Impact: small today (one operator), a transparency gap and an audit gap the moment a second staff account exists. The brief says staff erase accounts on request, so staff access is intended.
- Recommended fix: add one sentence to the Privacy page ("our team can see your topics and the text the AI wrote while fixing a problem; this is kept 14 days"); keep the email search out of the address (search in state, not in `?q=`, when the text contains `@`); decide whether console reads of learner content should write an `AuditEntry` (X-level decision).
- Fix size: S
- Related: F3-010 (privacy page vs behaviour), B3f

### F2d-009: The funnel says "N have not answered it" for lessons that never had a Quick check
- Severity: Low
- Confidence: Likely (UI note read against `Funnel.of`)
- Category: correctness
- Where: `lib/console-charts.ts:292,299` (`unanswered = started - quick_check_done`); backend `console/services/overview.py:145-165`
- Evidence: `quick_check_done` counts lessons with a diagnostic quiz that has an attempt. Self-rated lessons, follow-ups and lessons from a quiz result have no diagnostic at all (`entry != "diagnostic"`), yet they sit in `started`, so the note reads "40 have not answered it" for learners who were never asked. The "Study sheets" note ("Learners who answered the whole quick check right") is also not true of a sheets-only lesson made from a topic.
- Impact: the one chart meant to show where learners stop points at a Quick check problem that does not exist.
- Recommended fix: ask the API for `quick_check_offered` (lessons with an `entry` of diagnostic) and compute the note from it, or drop the note. Test in `console-charts.test.ts`.
- Fix size: S
- Related: B1f/B2f (funnel)

### F2d-010: Health pills show a latency, not the reason; a failed dependency looks like a warning and the check's own message is never shown
- Severity: Low
- Confidence: Likely
- Category: ux
- Where: `lib/console-charts.ts:248-259` (`HealthPills.of`), `components/console/health-pill.tsx:8`
- Evidence: the API returns `{ ok, latency_ms, detail }` per component (`detail` is "no workers responded" or the exception text) but the pill prints `${latency_ms} ms` whatever `ok` says, so a failed Redis reads "Redis 5003 ms" with an amber dot; `detail` is unused. (The `detail` text of a failed check can contain the connection error: B3f should confirm it carries no secret.)
- Impact: the first thing staff look at on a bad day does not say what is wrong.
- Recommended fix: when `!ok`, show `detail` (shortened) in the pill and use the `destructive` token (wrong), keep marigold for "degraded".
- Fix size: S
- Related: B3f (secrets in error text)

### F2d-011: Accessibility details in the console chrome
- Severity: Low
- Confidence: Likely (markup read; not tested with a screen reader)
- Category: a11y
- Where: `components/console/chart-card.tsx:39` and `hover-tip.tsx:8`; `components/console/runs/runs-table.tsx:36-46`; `components/console/console-sidebar.tsx:65`; `components/console/runs/runs-view.tsx:97-129`
- Evidence: (1) `ChartCard` wraps its content in `role="img"`; the funnel puts a focusable `tabIndex={0}` `HoverTip` per row inside it (and Recharts adds its own focusable chart layer), so keyboard focus lands on elements the role hides, and the `role="tooltip"` text is unreachable. (2) A run row is `<tr tabIndex=0 onClick onKeyDown>` with no role or label of "open"; the caption tells users to press Enter, but a screen reader announces a row, not a control. (3) The sidebar's `<nav className="contents">` uses `display: contents`, which drops the landmark in some browser and assistive technology combinations. (4) The runs page does not use `PageHeader` and its `h1`/actions differ from the other console pages. (5) The Overview and Usage `aria-busy` region toggles opacity but never announces that figures changed.
- Impact: keyboard and screen-reader users of the console (staff only) get less than the mouse does.
- Recommended fix: make the funnel a real table or a list without `role="img"` on the wrapper (keep the summary as `aria-describedby`); give the row's first cell a button or link that opens the run and let the row click be a mouse shortcut; use `<nav>` with a normal display and put the section label inside it. Add `role="status"` text "Showing figures for 30 days" when the range changes.
- Fix size: S-M
- Related: F1 (a11y pass), F2d-001

### F2d-012: Charts and tables identify a model by its name alone, although the same name can exist under two providers
- Severity: Low
- Confidence: Suspected (schema allows it; the seed does not do it)
- Category: correctness
- Where: `components/console/usage/latency-card.tsx:38` and `outcome-card.tsx:34` (`YAxis dataKey="model"`), `components/console/data-table.tsx:103` (`key={row[0]}`), `lib/console-charts.ts:344-357,446-457` (`LatencyRow.id` and `OutcomeRow.id` are built but not used), `lib/console-filters.ts:176-180`
- Evidence: the registry's constraint is unique `(provider, name)` (`llm_registry/models.py:171`), and `console-filters.test.ts` itself uses `gemini-3.5-flash` under both `gemini` and `vertex`. Recharts' category axis merges rows with the same label (two bars on one line), the table view of both charts keys rows by the model name (React duplicate-key warning, merged or dropped row), the Model filter lists the name once and filters by name only, and `shorten(model, 22)` makes long names with a common prefix identical.
- Impact: the numbers of two providers' models of the same name overlap on the Usage page.
- Recommended fix: use the existing `id` (`provider/model`) as the axis key and row key, and show the provider in the label; filter by `(provider, model)` or label the option "name (provider)". Test: two rows with the same model name give two distinct axis keys and table keys.
- Fix size: S
- Related: F2e (models page)

### F2d-013: The Stop dialog tells the staff member the learner can retry, which is not true for every kind of run
- Severity: Low
- Confidence: Likely
- Category: ux (copy)
- Where: `components/console/runs/run-detail-panel.tsx:185`; `lib/run-actions.ts:6-11`
- Evidence: the text is "...the lesson is marked as failed, so {name} can retry it" for every run; `REFUSALS.not_retryable` says only a lesson build can be retried ("A study sheet, repair or grading run starts again from the lesson"), and a quiz run belongs to a quiz, not a lesson.
- Impact: a wrong promise at the moment of a destructive confirmation.
- Recommended fix: derive the sentence from `detail.graph` and `detail.quiz_id` (a small `RunText.stopNote(detail)`), with a test per graph.
- Fix size: S
- Related: F2d-016

### F2d-014: Hygiene: dead exports, duplicated maps, unencoded path parameters, redundant work
- Severity: Low
- Confidence: Confirmed (knip output, each hit checked by hand)
- Category: code-quality / dead-code
- Where: see list
- Evidence:
  - Unused exports in this slice (`F2d/knip.out`; each confirmed with `grep`): `GAP` (`chart-parts.tsx:9`, never used), `Segment` (`chart-parts.tsx:14`) and `Legend` (`chart-card.tsx:53`) and `errorId` (`field-row.tsx:16`) are exported but only used in their own file, types `LegendItem`, `PhaseGroup` (`run-timeline.ts`), `ConsoleHealth` (`types.ts:568`, used only by `ConsoleOverview`). `public/sandbox/*` shown as unused files is a false positive (loaded at runtime).
  - The job names exist three times: `ConsoleGraph` (`types.ts`), `RunFilters.JOBS` and `RunText.JOBS` (`run-filters.ts:70`, `run-text.ts:127`), with identical labels. `StatusTone` and a pill component exist twice (`components/console/status-pill.tsx` and `runs/run-status-pill.tsx`, with different tone sets).
  - `RunText.cost` (`run-text.ts:176-180`) prints `$0.000` for a $0.0004 run (proof in `F2d/f2d-rounding.test.ts`), while its comment and test promise a cheap run is not read as free; `ConsoleFormat.money` already does this right. `ConsoleFormat.money(999.996)` prints `$1000.00` (no separator).
  - `ConsoleApi` puts ids and keys into paths unencoded in most of its path-parameter methods (about 20: `run`, `retryRun`, `cancelRun`, `updateProvider`, `updateModel`, `deleteModel`, `probeModel`, `saveNode`, `previewProfile`, `wallet`, `adjustWallet`, `erasurePreview`, `refund`, ...) but `revisePrice` and `updatePlan` use `encodeURIComponent`; the dynamic pages `learners/[id]` and `learners/[id]/verification` pass `params.id` straight through, whereas the run id is checked against a UUID pattern (`run-filters.ts:59`). A `%2F` or `..` in the address changes which console endpoint is called (staff only, GET and PATCH on other console routes).
  - `consoleQueries.steps()` downloads the whole routing payload (`/console/nodes`) to read the node keys, under a different key from `routing()`, so the Usage page and the Routing page fetch it twice; the model filter reads only 100 models (`pageSize: 100`) with no sign that more exist.
  - `DataTable` memoises on `rows`, which `StepTable.rows(byNode)` rebuilds on each render, so the memo never hits. `components/console/kpi-tile.tsx:7-8` has two stacked doc comments.
  - `RangeWords.of("custom")` computes `end - 1 ms` from the API's `period.end`; correct only while the API's end is an exclusive midnight or "now" (comment it).
- Impact: low; each item is a small maintenance cost or a stray surprise.
- Recommended fix: delete the dead exports, derive `RunFilters.JOBS` from one table next to `ConsoleGraph`, use `ConsoleFormat.money` in `RunText.cost`, add a `ConsoleApi.path(...segments)` helper that encodes, and validate `[id]` with the UUID pattern in the two pages (call `notFound()`). One commit; the existing tests stay green.
- Fix size: S-M
- Related: F2a-017 (duplicated literals)

### F2d-015: Test gap: the console's components, hooks and the concurrent 404 have no tests; end to end covers only the gate and a heading
- Severity: Low
- Confidence: Confirmed
- Category: test-gap
- Where: `components/console/**` (no `*.test.*`), `e2e/tests/console.spec.ts`, `e2e/spec-map.json:203-218`
- Evidence: all 391 passing tests are on `lib/` classes (mostly configuration and pure shaping; `console-queries.test.ts` checks keys and timings, not behaviour when a refetch fails). There is no test for `useConsoleQuery`, `AccessGate`, `UnsavedChangesGuard`, `useDebouncedText`, `useRuns`, `useRunDetail`, or the runs page. `console.spec.ts` covers: a learner sees not-found and the API answers 404; staff open `/console/usage?range=30d`; signed-out is sent to sign in. No spec opens the Overview or Lesson runs, retries or stops a run, or lets a session expire. The spec map routes `app/console/**` and `components/console/**` to `@console`, which is right, but that group contains no runs spec.
- Impact: F2d-001, F2d-002 and F2d-005 to F2d-007 all live in code that tests cannot reach.
- Recommended fix: add a DOM test setup (happy-dom) for the hooks, or move their state into `lib/` classes (the project's own rule) and test those; add `e2e/tests/console-runs.spec.ts` (audit seed has failed runs; open one, see timeline, retry) and a session-expiry case (delete `lc_access`, wait for the poll, expect no Not Found). Register the spec in `e2e/spec-map.json` in the same change.
- Fix size: M
- Related: F2d-001

### F2d-016: Decisions and documented limits worth revisiting (Info)
- Severity: Info
- Confidence: Items 1, 2, 3 and 5 are documented in `docs/reference/frontend.md`; item 4 is Likely (read from the code, not requested)
- Category: design
- Where: `docs/reference/frontend.md` lines 308 and 368; `components/console/unsaved-guard.tsx:9-13`; `components/console/runs/run-detail-panel.tsx:167-175`
- Evidence and notes:
  1. "Open lesson" opens the learner's `/lessons/{id}`, which is owner-only, so it is a dead link for every lesson except the staff member's own (documented known limit). Decision to revisit: hide the button unless the run's learner is the signed-in staff member, or add a read-only staff view.
  2. Export CSV is a plain download link, so an expired session saves a JSON 404 as `export.csv` (documented). It is the same cause as F2d-001; a fetch-and-save through `ConsoleApi` would also renew the session.
  3. The unsaved-changes guard catches link clicks and tab close, not the browser's Back (documented and a Next.js limit). It works as described in the unit tests; but see F2d-001, where a Not Found page discards edits it cannot warn about.
  4. A learner who opens `/console` (not signed out) gets HTTP 200 with the console's page title and a skeleton before the not-found view, whereas a missing address returns 404. The gate promises "the same not-found page as for any address that does not exist"; the status code and title differ, and the console's JavaScript is served to everyone (see F3-011). Fine for a small private tool; do not rely on it as secrecy.
  5. The run detail opens an event stream (`/api/runs/{id}/events`) for each active run of another learner; the server refuses it (404, owner only) and the panel falls back to polling (documented). It costs one failing request per opened run.
- Impact: none now.
- Recommended fix: none required; decide on 1 and 2.
- Fix size: S
- Related: F3-011, F2d-001

## 4. What's good (a fix must not break these)

- **The gate:** `ConsoleGate.decide` plus `AccessGate` mean a learner never triggers a console request (queries sit below the gate), and a stale session marker is sent to sign in with `next=` and the filters kept. The `proxy.ts` matcher includes `/console/:path*`.
- **No cross-user cache:** console API responses are `Cache-Control: no-store` (`console/views/base.py:21`), including error responses; the query client is created per layout mount (`useState(ConsoleQueryClient.create)`), so nothing outlives the visit; keys carry every filter; the proxy streams responses (the CSV is not buffered).
- **URL state:** `ConsoleUrl` and `RunFilters` read forgivingly and write only non-defaults; the run id from the address is checked against a UUID pattern before it reaches an API path; a custom range is only written when both dates are valid; `keepPreviousData` dims old numbers while new ones load; `Suspense` boundaries are in place for every `useSearchParams` page.
- **Unsaved-changes guard:** capture-phase click interception that leaves new tabs, downloads, modifiers, other sites and same-page links alone; `beforeunload` only while dirty; listeners removed on cleanup; the dialog stays open and both buttons wait while its action runs.
- **Run actions:** `ConfirmDialog` blocks double submits, `RunActions` explains each 409 code, 404 and 429 in words, and the detail panel's buttons are disabled while busy.
- **Charts and tables:** every chart has a text summary and a "Show as table" form, colours are fixed per provider and status colours are used for status only, only the outer segment of a stack is rounded, reduced motion is respected (`motion-safe:`), NaN and divide-by-zero are guarded (`ratio`, `Sparkline` gaps, `LatencyChart.geometry`).
- **Types:** no `any`, no `@ts-*`; the few casts are validated first (`outcome`, `range`) or are Recharts' untyped shape props. `tsc --noEmit` 0 errors, ESLint 0 problems.
- **Responsive:** the sidebar becomes a scrolling top bar under 900 px, the runs table folds its columns under 768 px, `DataTable` scrolls inside its own region, and nothing makes the page scroll sideways at 400 px (read from the classes; not measured).

## 5. Hand-written API types and their endpoints (for X1)

All are in `frontend/lib/types.ts` (lines 540-760) unless stated; none is generated from the OpenAPI schema and none is checked at runtime (F2a-007).

| TypeScript type | Endpoint | Backend serializer / source to compare |
|---|---|---|
| `ConsoleOverview`, `ConsoleHealth`, `HealthComponent`, `Attention`, `AttentionKind` | `GET /api/console/overview` | `console/services/overview.py` (`OverviewReport.build`), `console/services/health.py`, `console/services/attention.py` (the kinds and severities are string unions here: `lessons_failed`, `model_failing`, `rate_limit_waits`, `provider_key_missing`; `error`/`warning`/`info`) |
| `ConsoleUsage`, `UsageFilters`, `UsageRange` | `GET /api/console/usage`, `GET /api/console/usage/export.csv` (link built in `ConsoleApi.usageExportUrl`) | `console/serializers.py` (`UsageSerializer`, `UsageQuerySerializer`), `console/services/usage.py` |
| `RunRow`, `RunQuery`, `RunTrigger`, `RunStatus`, `ConsoleGraph`, `Page<RunRow>` | `GET /api/console/runs` | `RunRowSerializer`, `GraphRun.Trigger/Status/Graph` (string unions copied three times in the frontend: `ConsoleGraph`, `RunFilters.JOBS`, `RunText.JOBS`) |
| `RunDetail`, `TimelineStep`, `TimelineState`, `RunModelCall`, `CallOutcome`, `CallStatus` | `GET /api/console/runs/{id}` | `RunDetailSerializer`, `TimelineStepSerializer`, `RunCallSerializer`, `ModelCall.Status`, `CallOutcomes.NAMES`, `TimelinePhase` |
| `{ run_id, lesson_id }` (inline in `ConsoleApi.retryRun`) | `POST /api/console/runs/{id}/retry` | `RunRetriedSerializer` |
| `{ id, status }` (inline in `ConsoleApi.cancelRun`) | `POST /api/console/runs/{id}/cancel` | `RunCancelledSerializer` |
| `ConsoleProvider`, `ConsoleModel` (read here by `consoleQueries.providers/models` for the filters) | `GET /api/console/providers`, `GET /api/console/models` | `ProviderSerializer`, model serializer (F2e owns the pages) |
| `ConsoleRouting` (read by `consoleQueries.steps` for the step names) | `GET /api/console/nodes` | `console/views/routing.py` |
| `User.is_staff` (`ConsoleGate`) | `GET /api/auth/me` | `accounts` user serializer |
| `RunEvent`, `RunEventName` (the follower's event stream) | `GET /api/runs/{id}/events` (SSE; owner only) | `lessons/events.py` |

Enums kept as strings in two places (frontend copy, backend source): run status, trigger, graph; call status and outcome; attention kind and severity; timeline phase; stage and quiz stage labels in `RunText.STAGES`; provider keys in `ProviderSeries.of` (`groq`, `google`/`gemini`/`google_genai`/`vertex`, `openai`).

## 6. Coverage ledger

| Unit | Status |
|---|---|
| `app/console/(shell)/layout.tsx`, `loading.tsx`, `error.tsx` (checked against `node_modules/next/dist/docs`: `retry` is the stable prop since 16.3), `page.tsx` | reviewed |
| `app/console/(shell)/{abuse,audit,credits,learners,models,payments,routing,runs,settings,signups,testimonials,usage}/page.tsx` | reviewed (all are 9-15 lines; the views they mount belong to F2e except `runs` and `usage`) |
| `app/console/(shell)/learners/[id]/page.tsx`, `learners/[id]/verification/page.tsx` | reviewed (unvalidated `params.id`: F2d-014) |
| `components/console/console-shell.tsx`, `console-sidebar.tsx`, `not-found-guard.ts`, `use-console-query.ts` | reviewed (F2d-001, F2d-011) |
| `components/console/unsaved-guard.tsx` | reviewed (works as designed; F2d-016 item 3) |
| `components/console/use-debounced-text.ts` | reviewed (F2d-006) |
| `components/console/{page-header,error-state,empty-state,skeletons,kpi-tile,delta-chip,health-pill,hover-tip,meter,range-toggle,filter-bar,sparkline,status-pill,chart-card,chart-parts,data-table,save-bar,field-row}.tsx` | reviewed (F2d-010, F2d-011, F2d-012, F2d-014; `save-bar` and `field-row` are used only by F2e pages and are fine) |
| `components/console/overview/{overview-view,attention-card,funnel-card,slowest-steps-card,spend-chart}.tsx` | reviewed (F2d-002, F2d-009) |
| `components/console/usage/{usage-view,usage-filters,revenue-card,steps-card,outcome-card,latency-card}.tsx` | reviewed (F2d-002, F2d-012; `revenue-card` reads `lib/console-credits` which is F2e) |
| `components/console/runs/{runs-view,use-runs,use-run-detail,run-filter-bar,runs-table,run-status-pill,run-detail-panel,run-timeline-view,run-model-calls}` | reviewed (F2d-004 to F2d-007, F2d-011, F2d-013) |
| `lib/console-api.ts` | reviewed (F2d-001, F2d-014; methods of F2e pages read only for the path and method) |
| `lib/console-charts.ts`, `console-format.ts`, `console-filters.ts`, `chart-shapes.ts`, `table-sort.ts` | reviewed (F2d-003, F2d-009, F2d-010, F2d-012) |
| `lib/console-failure.ts`, `console-gate.ts`, `console-nav.ts`, `console-queries.ts`, `console-url.ts`, `unsaved-guard.ts` | reviewed (F2d-001, F2d-002) |
| `lib/run-actions.ts`, `run-filters.ts`, `run-text.ts`, `run-timeline.ts` | reviewed (F2d-013, F2d-014) |
| The 16 test files beside them (`console-api`, `console-charts`, `console-failure`, `console-filters`, `console-format`, `console-gate`, `console-nav`, `console-queries`, `console-url`, `chart-shapes`, `run-actions`, `run-filters`, `run-text`, `run-timeline`, `table-sort`, `unsaved-guard`) | reviewed: all read at the header and use-case list; `console-queries.test.ts` and the `ConsoleApi` 404 cases read in full; the rest skimmed for gaps (F2d-015). All pass |
| Context only (owned elsewhere): `lib/api.ts`, `lib/run-follower.ts`, `lib/run-events.ts`, `components/confirm-dialog.tsx`, `credits-provider.tsx`, `site-header.tsx`, `proxy.ts`, `app/layout.tsx`, `app/not-found.tsx`; backend `console/{access,periods,outcomes}.py`, `views/{base,runs,usage}.py`, `services/{runs,overview,usage}.py`, serializers | read; findings that depend on them cite them |
| `next build` (route sizes, first-load JS, warnings; Recharts weight on Overview and Usage) | not reviewed: F1 builds once for the whole frontend |
| Browser behaviour (focus, screen reader, 400 px layout, hydration) | not reviewed: no browser allowed; hydration reasoned from the code (the console views sit below `Suspense` boundaries for `useSearchParams` and the gate renders a skeleton on the server and client alike, so no `Date`-dependent markup is server-rendered) |
| Hindi and fonts | not applicable: the console is English-only by design (`ConsoleFormat` comment); `lang="en"` issue is F2a-015 |

## 7. Commands run (temp copy under the session scratchpad; outputs in `docs/audit/2026-11-21/F2d/`)

- `rsync` of `frontend/` (without `node_modules`, `.next`) to the scratchpad, `node_modules` symlinked; `bunx next typegen`; `bunx tsc --noEmit`: exit 0, empty output (`tsc.out`); `tsconfig.json` has `"strict": true`.
- `bunx eslint app/console components/console lib/console-*.ts lib/chart-shapes.ts lib/run-*.ts lib/table-sort.ts lib/unsaved-guard.ts` and `bunx eslint .`: exit 0, no problems (`eslint.out`, `eslint-all.out`).
- `bun test` over the 16 slice test files plus `lib/run-follower.test.ts`: 391 pass, 0 fail, 612 expects (`bun.out`).
- `bunx knip --no-progress`: `knip.out`; the in-slice hits are in F2d-014, each confirmed with `grep`.
- Proof tests (they import `./api`, `./console-api` and so on relative to `frontend/lib`; to rerun, copy them into a temp copy of `frontend/lib`): `f2d-concurrent-404.test.ts` (F2d-001, fails as described), `f2d-stale-poll.test.ts` (F2d-001, F2d-002), `f2d-rounding.test.ts` (F2d-003, F2d-014), `f2d-follower-404.test.ts` (F2d-005).
- `grep` and `git status` for the baseline check; no `.env` read, no network, nothing sent off the machine.
