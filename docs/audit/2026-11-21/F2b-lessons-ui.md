# F2b: Lesson page, viewer, build progress, follow-ups, sheets (frontend code)

## 1. Header

- **Stage:** F2b (frontend code, slice 2 of 6), paths per `00-scope-map.md` §4.3.
- **Agent:** frontend-code audit agent, Sonnet 5.5, effort low-to-medium.
- **Baseline:** tag `audit-baseline-2026-11-21`, SHA `c56dc680c3c238d948894a63bb2b21cc09182bcb`. `git diff --stat audit-baseline-2026-11-21 -- frontend` is empty (working tree matches the tag for `frontend/`).
- **Date:** 2026-11-23. **Mode:** none (read-only; no Docker, no browser, no live calls). **Live tokens / spend:** 0 / $0.00.
- **Tooling rule followed:** `tsc`, ESLint, `bun test` and knip ran only in a temp copy of `frontend/` under the session scratchpad (with `node_modules` symlinked); nothing was written into the repo except this report and `docs/audit/2026-11-21/F2b/`.
- **Not done here:** `next build` (route sizes and first-load JS belong to F1, which builds once for the whole frontend); no browser, so every UX finding is from the code (marked Likely) unless a model-level proof is attached.

## 2. Summary

Slice read in full: 35 non-F2c components/hooks in `components/lessons/`, 25 `lib/` classes plus their 25 test files, and, because they drive the screen, `app/lessons/[id]/page.tsx`, `app/lessons/page.tsx`, `sandbox/src/runtime.tsx` and the lesson serializers (read for cross-checks, not audited as scope).

The code is in good shape. The domain logic is in pure, tested classes; components are thin; there is one API client class (`LessonsApi`); every double-submit path I looked at is guarded; polling, EventSource and key listeners all clean up on unmount. The tool results are clean: `tsc --noEmit` 0 errors (`strict: true`), ESLint 0 problems, `bun test` 707 pass / 0 fail over the slice's 29 files.

What matters:

1. Follow-up and quiz-result lessons are treated as if they had a quick check: wrong building steps, a bar stuck at 88%, a "Quick check answers" tab with nothing in it (F2b-001).
2. The sandbox bridge trusts numeric fields from generated code with no bounds: one `pages` message can freeze the tab (F2b-002).
3. The page-turning arrow keys hijack tab, radio and listbox keyboard navigation (F2b-003).
4. Quick check reviews show raw `$...$` LaTeX although the prompt asks for it (F2b-004).
5. Automatic repair is triggered by any error event from the iframe, and the "Fixing a glitch" overlay has no timeout (F2b-005, F2b-006).

No Critical or High finding. The sandbox, Markdown-image and open-redirect concerns are already known elsewhere (F3-004, B1j-001/002, F3-003, F2a-001/F3-001) and are only cross-referenced.

| Severity | Count |
|---|---|
| Critical | 0 |
| High | 0 |
| Medium | 6 |
| Low | 13 |
| Info | 3 |

## 3. Findings

Each finding names its heading (Structure, Server/client, Data and cache, Jobs, Forms, Errors, State, Types, Rich content, Hygiene) in its Category line. Server/client and Data/cache had no findings (see section 5).

### F2b-001 — Follow-up and quiz-result lessons are treated as lessons that had a quick check
- Severity: Medium
- Confidence: Confirmed at model level (the page classes were run with `entry: "followup"`); not seen in a browser
- Category: correctness (Jobs / State)
- Where: `lib/pipeline.ts:175-178` (`PipelinePaths.of`), `lib/pipeline.ts:182-194`, `lib/journey.ts:30`, `lib/lesson-tabs.ts:13`, `components/lessons/use-lesson.ts:57`, `app/lessons/[id]/page.tsx:49`, `lib/starting-point.ts:48`
- Evidence: the backend sends follow-ups (`Entry.FOLLOWUP`) and lessons made from a quiz result (`Entry.QUIZ_RESULT`) through `entry_router -> assess_from_source -> level_gate` with no quick check (`backend/graph/nodes/entry.py:93-120`, `backend/graph/builders.py:184`), and `LessonStatus.of` already knows it (`lesson.entry !== "diagnostic"`, `lib/lesson-status.ts:27`). Everywhere else only `entry === "self_rating"` counts as "no quick check":
  ```ts
  const rated = lesson.entry === "self_rating";          // pipeline.ts:176, journey.ts:30, use-lesson.ts:57
  lesson.entry === "self_rating" ? [] : [{ id: "answers", ...}]   // lesson-tabs.ts:13
  ```
  Proof (`F2b/followup-path.test.ts`, run against the temp copy): for `entry: "followup"`, the `preparing_diagnostic` screen lists `Getting to know you / Writing your questions / Checking the questions / Getting your quick check ready`; after every node of a real follow-up run has finished, the steps are `Prepared your quiz: done`, `Working out your starting point: pending`, then 6 done, so `percent` is 88 and the headline stays "Working out your starting point" (the `assess` step waits for `assess_learner`, which this route never runs). The journey shows "Diagnose: done", and the tab list contains "Quick check answers" (which can only show the placeholder "Your quick check answers will show up here.").
- Impact: every Foundation and Advanced follow-up (a headline feature, spec 3.3) shows a build screen describing steps that never happen, a bar that never reaches 100%, and a dead tab. The lesson itself works. The starting-point card also shows "How sure we are" for an assessment nobody tested (`source` is `"followup"`, not `"self_rating"`).
- Recommended fix: introduce one `Entry` predicate (for example `EntryKinds.hasQuickCheck(entry)`, true only for `"diagnostic"`) and use it in `PipelinePaths.of` (`rated` becomes "no quick check"; keep `beginner` tied to `self_rating`), `Journey.of` (labels: use a third list "Your level, Learn, Test, Revisit" or reuse RATED_STEPS with a neutral first label), `LessonTabs.of`, `use-lesson.ts`, `buildingTitle` and `StartingPoint.of`. Tests: add `entry: "followup"` and `"quiz_result"` cases to `pipeline.test.ts` (steps while preparing, 100% after the run), `journey.test.ts`, `lesson-tabs.test.ts`, `starting-point.test.ts`; each must fail without the fix.
- Fix size: S-M
- Related: `docs/` spec 3.3 (follow-ups); F2c (the answers tab content)

### F2b-002 — The sandbox bridge does not bound numbers that generated code sends (`pages.count`, `height`)
- Severity: Medium
- Confidence: Confirmed (proof run)
- Category: security (hardening) / correctness
- Where: `lib/sandbox-bridge.ts:27` (`count`), `:38`, `:55`; `lib/lesson-book.ts:49-57` (`flaps`), `:86-89` (`withPages`); `components/lessons/lesson-sandbox.tsx:64` (`setHeight(Math.max(message.height, 240))`)
- Evidence: the comment says "nothing in it is trusted to have a shape", but `count()` accepts any finite number. Generated code can call `parent.postMessage({type:"pages", count: 3e7, titles: []}, "*")` (the CSP does not stop `postMessage`). `LessonBook.flaps` then does `Array.from({ length: count })` on every render. Proof `F2b/pages-dos.test.ts`: `SandboxMessages.parse({type:"pages", count:3e7})` returns `count: 3e7`; building the flaps took 11.1 s of blocked thread in bun, before React would render 30 million buttons. `height: 1e12` is likewise accepted and becomes the iframe's `style.height`.
- Impact: a lesson whose generated code is faulty or was steered by a hostile topic (prompt injection) can freeze or crash the learner's own tab, or make the viewer 10^12 px tall. It cannot reach another user or the network (the iframe is opaque-origin, CSP-locked: see F3-004), so this is self-inflicted denial of service, and a faulty-but-honest lesson can also trigger it.
- Recommended fix: in `SandboxMessages.parse` clamp: `pages.count` to an integer 0..12 (the book is three pages; `titles` to `count` entries of at most 120 characters), `height` to 0..20000, `page_changed.index` to 0..count. Put the limits in constants next to the parser. Tests: parse tests with `3e7`, `-1`, `NaN`, `2.5`, `Infinity` (must come back clamped or `null`), plus a `LessonBook.withPages` test that never builds more flaps than the cap.
- Fix size: S
- Related: F3-004 (sandbox), B1j-001/002; `sandbox/src/scope/host.ts` is the sender

### F2b-003 — Arrow keys turn the lesson page even while a tab, radio, option or tree item has focus
- Severity: Medium
- Confidence: Likely (logic proven by `F2b/bookkeys.test.ts`; not tried in a browser)
- Category: a11y
- Where: `lib/lesson-book.ts:157-166` (`BookKeys.direction`), registered on `window` at `components/lessons/lesson-viewer.tsx:64-78`
- Evidence: the handler ignores only `INPUT`, `TEXTAREA`, `SELECT`, contenteditable, `role=slider` and anything inside a dialog or menu. Proof: for a `BUTTON` with `role` `tab`, `radio`, `option`, `treeitem` or `gridcell`, `direction({key:"ArrowRight"})` returns `1`. The lesson page mounts the viewer under the Lesson tab, so a keyboard user who focuses the "Lesson" tab and presses ArrowRight (to reach "Test") also turns the book's page. The test (`lesson-book.test.ts:216-217`) only covers the dialog and menu cases.
- Impact: keyboard and screen reader users lose their place in the book while navigating the tab list; WCAG 2.1.4 (character key shortcuts) is also not met because the shortcut cannot be turned off (arrow keys without a modifier on the whole window). Also breaks horizontal scrolling with the arrows when the page is zoomed.
- Recommended fix: only act when focus is on `body`/`document.documentElement` or inside the book's own root (pass the root element to the handler and check `root.contains(target)`); and treat `[role="tablist"] *`, `[role=radiogroup] *`, `[role=listbox] *`, `[role=tree] *`, `[role=grid] *` as ignorable. Tests: extend `BookKeys` tests with the roles above; fail-without proof by removing the new check.
- Fix size: S
- Related: F1 (a11y pass)

### F2b-004 — Quick check review shows raw `$...$` LaTeX and backticks as plain text
- Severity: Medium
- Confidence: Likely (prompt and renderer both read; no run)
- Category: correctness (Rich content)
- Where: `components/lessons/quiz-review.tsx:165,170,175,178` (mine); the same plain rendering is in `components/lessons/quick-check.tsx:151` and `quick-check-answers.tsx` (F2c)
- Evidence: `backend/graph/prompts/diagnose.py:59,182`: "Use Markdown for code (`inline`) and LaTeX between $...$ for maths." The review prints `q.question`, `q.options[...]` and `q.explanation` as text nodes; the Markdown component is used only in the sheets and the attempt/result views (`grep -l Markdown components/lessons/*.tsx`: attempt-runner, cheat-sheet-view, result-parts, practice-sheet-view, revision-sheet-view).
- Impact: for maths and programming topics (golden topic T3, "Fractions and decimals", and T4) the learner reads `$\frac{3}{4}$` and `` `mid` `` literally in the quick check, in the review, and on the answers tab. Unless the backend strips markup for diagnostics (not found), this is visible on the first screen after "Start my quick check".
- Recommended fix: render question, options and explanation through `Markdown` (inline variant, no block gaps) in `quiz-review.tsx` and the F2c quick-check cards, or have the diagnostic prompt forbid markup. Decide once; add a test that a `$x^2$` question renders a `.katex` node. Verify in the L1 live run for T3.
- Fix size: S-M
- Related: F2c (quick-check cards), B1h-quizzes, F3-003 (Markdown images)

### F2b-005 — Any error event from the iframe starts an automatic LLM repair, without the learner doing anything
- Severity: Medium
- Confidence: Suspected (needs a browser: does a healthy lesson ever raise a benign window error?)
- Category: correctness / design (Jobs)
- Where: `sandbox/src/runtime.tsx:21-22` (any `error` / `unhandledrejection` is reported), `components/lessons/lesson-viewer.tsx:152-160` (`onMessage`), `lib/sandbox-bridge.ts:163-172` (`RepairGate`)
- Evidence: `window.addEventListener("error", e => reportError("runtime", e.event ?? e.message))` forwards every window error, including the benign Chromium `ResizeObserver loop completed with undelivered notifications`, which has no `.error` and fires on pages that use their own `ResizeObserver` (generated interactives can). `RepairGate.shouldRepair` then allows one `POST /repair` per code version; it is held in `useState`, so it resets whenever the viewer remounts (every `?page=` change and every tab switch, `page.tsx:149`).
- Impact: a healthy lesson can be sent for an LLM rewrite (a repair "counts against the lesson's `max_auto_runtime_repairs`, whether or not the repair works", `backend/lessons/views.py:419`), spending model calls and risking a worse version (versions are kept, so it can be restored). After the limit is reached each remount fires one more request that is refused with 409.
- Recommended fix: in the runtime, ignore errors with no `error` object and a `ResizeObserver` message; in the viewer, keep `RepairGate` state per lesson in a module-level map (or `sessionStorage`) so remounts do not repeat a request. Test: `RepairGate` retained across instances; parse test for the benign message.
- Fix size: S
- Related: B1j (repair graph), F3-004

### F2b-006 — "Fixing a glitch on this page" overlay has no timeout and no way out except the menu
- Severity: Medium
- Confidence: Likely
- Category: ux / correctness (Jobs)
- Where: `components/lessons/lesson-viewer.tsx:112-129` (`follow`), `:282-289` (overlay), `components/lessons/lesson-book.tsx:432-439`
- Evidence: `repair.state === "running"` ends only on a terminal event from `RunEventStream` (`done`, `error`, `cancelled`, `awaiting_input`) or on a `connection` error from a CLOSED stream. A dropped stream that the browser keeps reconnecting (readyState CONNECTING), a run whose worker died, or a server that closes without a terminal event leaves `running` for ever. The overlay is `absolute inset-0 z-20` over the page and the footer; it is not `inert`, so the keyboard can still reach the hidden buttons. `awaiting_input` is also a "terminal" event and is treated as failure in the `else` branch ("The repair was cancelled.").
- Impact: the lesson is covered by a spinner until the learner finds "Reload this lesson" in the "More" menu (which does reset it). There is no "taking longer than usual" text.
- Recommended fix: add a timeout (for example 120 s) that sets `repair` to `failed`, poll `lessonsApi.get` for `code_version` as a fallback, and set `inert` on the covered content while the overlay is up. Test the timeout with fake timers.
- Fix size: S-M
- Related: F2b-005

### F2b-007 — `useLesson` has no request ordering, and its updater mutates state
- Severity: Low
- Confidence: Likely
- Category: state
- Where: `components/lessons/use-lesson.ts:27-41`, `:43-52`, `:77-81`
- Evidence: `refresh` is started from three places (terminal SSE event, the 4 s poll, page actions) with no sequence number or abort, so responses can land out of order and `setLesson(older)` can overwrite newer data; a late `refresh` for a previous `id` also still calls `setLesson`. `current.model.setStage(...)` runs inside a `setLive` updater (a side effect in a function React may run twice).
- Impact: a stale lesson can show for up to one poll (4 s); harmless while `working`, because the poll repairs it. Next 16 remounts the page per `[id]` segment, so the "stale lesson under the new id" case I looked for should not occur (not verified in a browser; if the page ever stops remounting, `readPages` and `book` in `LessonViewer` would also keep the old id).
- Recommended fix: keep a `requestId` ref, ignore responses older than the latest applied; move `setStage` into the effect that creates the stream or into `PipelineModel` getters; add an `AbortController` per `id`.
- Fix size: S
- Related: F2b-008

### F2b-008 — The lesson page polls every 4 s for as long as a lesson is "working", with no backoff, no pause when hidden and no "taking longer" message
- Severity: Low
- Confidence: Likely
- Category: performance / ux (Jobs)
- Where: `components/lessons/use-lesson.ts:12`, `:76-81`; `lib/run-follower.ts:72` (console side retries a failing load every 3 s for ever)
- Evidence: `working = StageView.of(lesson) === "progress" || active_run_id !== null`; `StageView.of` returns `"progress"` for every unknown stage (default branch), so a lesson that is in a generating stage with no active run (a run lost without the stage being set to `failed`) shows "Building your lesson" with no Stop (`onCancel` needs `active_run_id`) and no Retry, polled for ever. The lesson endpoints are not throttled (`backend/config/settings.py` has no `lesson_detail` scope), so the cost is load, not refusals.
- Impact: battery and server load for background tabs; a stuck build has no learner-visible escape except leaving the page.
- Recommended fix: `document.visibilityState` pause, backoff after repeated errors, and after about five minutes of "progress" show "This is taking longer than usual" with a Back button; `RunFollower.onError` should stop after N consecutive 404/403. Tests with fake timers for each rule.
- Fix size: S-M
- Related: F2b-007, F2b-009

### F2b-009 — Three hand-written ways to follow a run
- Severity: Low
- Confidence: Confirmed
- Category: design / code-quality
- Where: `components/lessons/use-lesson.ts` (stream + 4 s poll + refetch on terminal), `components/lessons/lesson-viewer.tsx:112-129` (stream for repair), `lib/run-follower.ts` (stream + 5 s tick + 3 s poll + gap throttle, used only by `components/console/runs/use-run-detail.ts`)
- Evidence: each re-implements "open stream, close on terminal, fall back to a reload"; only `RunFollower` handles a refused stream and the lag between a closing event and the database. Only the console one is unit-tested for these cases (`run-follower.test.ts`, 10 tests); the learner-side hook has no test.
- Impact: bugs fixed in one (F2b-006, F2b-008) will be missed in the others.
- Recommended fix: make `RunFollower` generic (inject `load`) and use it in `useLesson` and the viewer's repair; delete the hand-rolled copies. Keep the existing run-follower tests and add one for the lesson `load`.
- Fix size: M
- Related: F2d (console runs)

### F2b-010 — A 409 on the mastery choice says "Reloading shows where your lesson is" but nothing reloads
- Severity: Low
- Confidence: Confirmed
- Category: ux (Forms)
- Where: `components/lessons/mastery-choice.tsx:85-94`, `lib/mastery-options.ts:57`
- Evidence: on `ApiError` 409 the message is "That choice was already made. Reloading shows where your lesson is.", the toast shows, `busy` is set false, `onChosen()` is not called. `awaiting_choice` is not a polled stage, so the screen stays on the stale choice.
- Impact: choice made in another tab or by a double submit: the learner stays on a dead screen and has to reload by hand. Pressing the button again repeats the 409.
- Recommended fix: on 409 call `onChosen()` (it refreshes the lesson) and keep the toast. Test: `TwoOptions` 409 path (component test, or move `choose` into a small class with an injected api like `FollowupMaker`).
- Fix size: S

### F2b-011 — Five refusal sites drop the "Buy credits" path, and the class comment is out of date
- Severity: Low
- Confidence: Confirmed
- Category: ux / code-quality (Errors)
- Where: `components/lessons/study-material-view.tsx:86`, `mastery-choice.tsx:91`, `use-followup.ts:27`, `app/lessons/[id]/page.tsx:129` (retry), `lib/new-lesson.ts:92-103`; comment at `lib/action-refused.ts:9-15`
- Evidence: `ActionRefusedMessage.refusal()` returns `buyPath` and the numbers; only `quick-check.tsx:93-95` uses them. The others call `.of()` (words only) into a toast. The class comment says "Nothing raises either yet", which is no longer true (`backend/credits/refusals.py`, `credits/gate.py`).
- Impact: the price label (`CostLabel`) shows "Buy credits" before the click, so this only matters when the balance changes between the label and the click (another tab, a hold); then the learner reads "You need 9 credits..." with no link.
- Recommended fix: one `RefusalToast` helper (toast with action button to `/buy`) used by all five sites; update the comment. Test: the helper adds the action only for `insufficient_credits`.
- Fix size: S

### F2b-012 — Switching tabs reloads the whole lesson document and forgets the page
- Severity: Low
- Confidence: Likely
- Category: performance / ux (State)
- Where: `components/lessons/lesson-tab-bar.tsx:98-102` (only the active tab's panel is rendered), `components/lessons/lesson-viewer.tsx:56,99-108`
- Evidence: leaving the Lesson tab unmounts `LessonViewer`; coming back re-requests `GET /lessons/{id}/document` (code and data, the largest payload on the page), re-creates the iframe (the runtime and every interactive start again) and opens page 1 again (`ReadPages` stores which pages were read, not the open one). The "Reload this lesson?" dialog says "Your place in the book is kept", which is true only for that button.
- Impact: slower and loses the place for a learner who checks the Study sheets tab mid-lesson.
- Recommended fix: keep the viewer mounted and `hidden` (as `StudyMaterialView` does for its sheets), or cache the document and page index in the page component. Test: page index survives a tab switch.
- Fix size: S-M

### F2b-013 — LLM-written sheet content is cast, not validated, and nothing catches a render crash
- Severity: Low
- Confidence: Likely
- Category: types / errors (Rich content)
- Where: `components/lessons/study-material-view.tsx:60,157-159` (`material.content as CheatSheet`), `lesson-viewer.tsx:187` (`doc!.data as Parameters<...>`), `cheat-sheet-view.tsx:328` (`item.variables.length`), `cheat-sheet-view.tsx:352` (`sheet.sections.map`), `revision-sheet-view.tsx:411,423`
- Evidence: the shapes come from `lib/types.ts` by hand; the views assume every array exists. There is no error boundary in this slice (only `app/error.tsx`, whole-page). Keys are LLM strings (`key={item.label}`, `section.heading`, `sub.title`, `example.problem`, `point`, `tip`, `mistake`), which can repeat. `Formula` also builds Markdown from LLM text (`` `$$${item.formula}$$` ``): a formula containing `$$` ends the maths and the rest is parsed as Markdown (images: F3-003).
- Impact: a sheet missing a field (an older stored sheet, or a prompt change) takes down the lesson page into the global error screen; duplicate keys cause React warnings and wrong reuse. The backend validates sheets before saving (not re-checked here), so this is defensive.
- Recommended fix: a small `SheetBoundary` error boundary around each sheet view with "This sheet couldn't be shown" and a retry; index-based keys (`${i}-${label}`); a zod/valibot parse at the `material()` call (shared by the X1 contract test). Test: a sheet with `sections` missing renders the fallback.
- Fix size: M
- Related: X1, F3-003, F2c (practice sheet has the same cast)

### F2b-014 — Load failures have no retry (viewer, sheets, version history), and the page-level message blames the connection for every error
- Severity: Low
- Confidence: Confirmed
- Category: errors / ux
- Where: `components/lessons/lesson-viewer.tsx:211-217` (Alert only), `:162-169` (`showVersions` leaves "Loading..." after a failure), `study-material-view.tsx:66,145-149` (no retry), `app/lessons/[id]/page.tsx:91-110` ("Check your connection" for 429, 5xx and 403 alike)
- Impact: a transient failure needs a full page reload; a 429 or 500 reads as the learner's connection problem.
- Recommended fix: a shared `LoadFailed` with a Try again button and a message by status (`ApiError.status`); tests for the message mapping.
- Fix size: S

### F2b-015 — Chips and the lesson frame ignore the learner's language
- Severity: Low
- Confidence: Likely (Chips proven by reading; frame from the harness source)
- Category: i18n
- Where: `lib/chips.ts:9-20`; `sandbox/src/harness.html:2` (`<html lang="en">`); `lib/types.ts:121-140` (`LessonDetail` has no language field)
- Evidence: `Chips.sentence` treats a string with no Latin lowercase as shouting and lower-cases all of it, so a Hindi chip "DNA की संरचना" becomes "Dna की संरचना" (acronym lost). The lesson iframe is always `lang="en"` and uses a rounded system stack (the CSP blocks webfonts), so a Hindi lesson is read out with the English voice and rendered in whatever Devanagari font the device has.
- Impact: small wrongness on Hindi lessons (golden topic T6); `lang` matters for screen readers and hyphenation.
- Recommended fix: `Chips.sentence`: use `shouting` only when the text has an uppercase Latin letter and no lowercase letter of any script (`/\p{Lu}/u` and not `/\p{Ll}|\p{Lo}/u`). Send `lang` in `RenderMessage` and set `document.documentElement.lang` in the runtime; expose the lesson's language from the API. Test with "DNA की संरचना".
- Fix size: S-M

### F2b-016 — Accessibility odds and ends in markup
- Severity: Low
- Confidence: Likely
- Category: a11y
- Where: `pipeline-progress.tsx:67-71`, `lesson-book.tsx:401`, `quiz-review.tsx:160-162` (svg with `aria-label`, no `role="img"`); `pipeline-progress.tsx:41` plus `lesson-header.tsx:33` (two `h1` on the building screen); `lesson-book.tsx:432` (overlay not `inert`); `sheet-parts.tsx:267` (`role="region"` on every box); `sheet-tab-row.tsx` (36 px high tab buttons); `lesson-viewer.tsx:312` (`font-extrabold` paragraph used as a heading)
- Impact: inconsistent screen reader output; targets under 44 px on touch.
- Recommended fix: `role="img"` on labelled icons (or `aria-hidden` and visible text), make the progress card heading an `h2`, `inert` on the covered content, drop the region role on the boxes, `h-11` on the tab row.
- Fix size: S
- Related: F1

### F2b-017 — Tests: no component or hook tests, and gaps in the lib tests
- Severity: Low
- Confidence: Confirmed
- Category: test-gap
- Where: all of `components/lessons/` (0 test files; `use-lesson`, `lesson-viewer`, `lesson-sandbox`, `study-material-view`, `mastery-choice`, `use-followup` carry the stateful logic); `lib/page-links.test.ts` has no header (the project rule requires unit, why, use cases); no `followup` / `quiz_result` cases in `pipeline`, `journey`, `lesson-tabs`, `starting-point` tests; `BookKeys` tests miss tab/radio/listbox roles
- Evidence: `bun test` 707 pass; `grep -c "followup" lib/{pipeline,journey,lesson-tabs}.test.ts` is 0.
- Impact: F2b-001, 003, 005, 006 and 010 all sit in untested paths.
- Recommended fix: move the logic out of the hooks into small classes (as `FollowupMaker` does) and test those; add the cases named in the findings above; add the header to `page-links.test.ts`. E2E: `e2e/spec-map.json` maps `frontend/components/lessons/**` and `frontend/app/lessons/**` (lines 175-176), so the routes are covered by specs; I did not check what those specs assert about follow-ups.
- Fix size: M

### F2b-018 — Blob download is copy-pasted and fragile
- Severity: Low
- Confidence: Likely
- Category: code-quality
- Where: `lesson-viewer.tsx:184-195`, `study-material-view.tsx:93-105` (and the same pattern is likely in F2c/F2f)
- Evidence: `URL.revokeObjectURL(url)` runs synchronously after `.click()` on a detached anchor (can cancel the download in Safari and some Firefox versions); no in-flight guard, so a second click starts a second PDF build; `doc!` non-null assertion.
- Recommended fix: one `BlobDownload.save(blob, name)` class in `lib/` (append, click, revoke after a timeout), a `busy` flag on the buttons.
- Fix size: S

### F2b-019 — Duplicated UI and small hygiene items
- Severity: Low
- Confidence: Confirmed
- Category: code-quality
- Where: `mastery-choice.tsx:49-79` (`ChoiceCard`) versus `choice-cards.tsx` (`ChoiceCards`): two radio-card designs; `lesson-book.tsx` component `LessonBook` and `lib/lesson-book.ts` class `LessonBook` share a name (imported as `Book` / `LessonBook` in the viewer); hand-rolled `<button>` styles for the flaps, the "+N more" chip and the star radios, against the project's "never hand-roll button styles" rule; `knip` (in the temp copy) reports `FLAP` (`lesson-book.tsx:10`), `EVENT_NAMES` (`run-events.ts:6`) and the types `FollowupLink`, `JourneyStepState`, `SheetTabState` as exported but only used in their own file (harmless); `knip` also lists `public/sandbox/*` as unused files, which is a false positive (they are fetched at runtime by the harness).
- Recommended fix: one `ChoiceCard` in `choice-cards.tsx`; rename the component `LessonBookView`; drop the unneeded `export`s.
- Fix size: S

### F2b-020 — Info: sandbox, Markdown and redirect items already tracked
- Severity: Info
- Confidence: Confirmed
- Category: security
- Where: `lesson-sandbox.tsx:96-105` (`sandbox="allow-scripts"`, no `allow-same-origin`, `postMessage(..., "*")` to the one frame, messages accepted only from `frame.contentWindow`: all correct for an opaque origin); `lib/sandbox-bridge.ts:91-95` (`new URL(entry.url, origin)` throws on a malformed URL and is not caught inside the message handler; media host allow-listing is the CSP's job, F3-004); `cheat-sheet-view.tsx` / `revision-sheet-view.tsx` use `Markdown` for LLM text (remote images: F3-003)
- Impact: none new. Noted so a fix of F3-004 also reviews `HarnessBuilder.absolute`.

### F2b-021 — Info: storage is not scoped to the signed-in user
- Severity: Info
- Confidence: Confirmed
- Category: privacy
- Where: `lib/lesson-book.ts:129-131` (`lesson-book:read:<lessonId>` in `localStorage`), `components/lessons/use-deck.ts` (`sessionStorage`)
- Impact: lesson ids are random UUIDs and the value is a list of page numbers, so a second user of the same browser learns at most "these pages were read" for a lesson they cannot open. No action needed; clear the keys on sign-out if F2a wants a clean logout.

### F2b-022 — Info: client-only rendering of the lesson page
- Severity: Info
- Confidence: Confirmed
- Category: design
- Where: `app/lessons/[id]/page.tsx` (`"use client"`, data only after mount), `components/lessons/lesson-card.tsx:125` (reads `localStorage` while rendering)
- Impact: positive for caching (nothing user-specific is rendered on the server or cached, so no cross-user cache risk in this slice) and for hydration (the first render is always the skeleton, so the `localStorage` read in `LessonCard` and `LessonViewer`'s initial state cannot mismatch). It would become a hydration bug if the list were ever server-rendered; a comment would protect it.

## 4. Hand-written API types and their endpoints (for X1)

All in `frontend/lib/types.ts` (lines in the 36-420 range), used by `lib/lessons-api.ts`. Verified by eye against `backend/lessons/serializers.py` for the summary and detail types (match); the rest are for X1 to diff against the OpenAPI schema.

| Type (`lib/types.ts`) | Endpoint(s) |
|---|---|
| `LessonSummary`, `Page<T>` | `GET /api/lessons` (also `cursorOf` reads the `next` link) |
| `LessonDetail` (fields `followup_of`, `followups`, `sheets_asked`, `origin`, `level_source`, `self_rating`, `assessment`, `results`, `materials`, `active_run_id`) | `GET /api/lessons/{id}` |
| `Stage`, `Route`, `Intent`, `Entry` (includes `followup`, `quiz_result`), `FollowupLevel`, `Origin`, `LevelSource`, `Band` (string unions kept in two places: backend `TextChoices` and here) | all lesson endpoints |
| `QuizForLearner`, `LearnerQuestion`, `Answer` | `GET /lessons/{id}/quizzes/{kind}` |
| `QuizResultSummary` (`by_band: [number, number]` here; the serializer declares a list of integers) | `POST /lessons/{id}/quizzes/{kind}/attempt`, embedded in `LessonDetail.results` |
| `QuizReview`, `ReviewQuestion` | `GET /lessons/{id}/quizzes/{kind}/review` |
| `MasteryPick` | `POST /lessons/{id}/choice` |
| `MaterialSummary`, `StudyMaterial<T>`, `CheatSheet`, `CheatItem`, `RevisionSheet`, `PracticeSheet`, `PracticeQuestion`, `Solution`, `PracticeGrade` | `GET /lessons/{id}/materials`, `GET /lessons/{id}/materials/{kind}?reveal=`, `POST .../practice_sheet/grade`, `POST /lessons/{id}/materials` |
| `OfferedSheet`, `CreateOptions` (request bodies) | `POST /lessons`, `POST /lessons/{id}/materials` |
| `LessonDocument`, `LessonMedia`, `RepairError`, `LessonVersion` | `GET /lessons/{id}/document`, `POST /lessons/{id}/repair`, `GET /lessons/{id}/versions`, `POST /lessons/{id}/versions/{n}/restore` |
| `RunEvent`, `RunSnapshot`, `NodeStatus`, `RunEventName`, `RunStatus` | `GET /api/runs/{id}/events` (SSE; not in OpenAPI: X1 should check it by hand), `POST /api/runs/{id}/cancel` |
| `FollowupOffer`, `OfferKind`, `OfferAction`, `LessonLink` | on the attempt (`TestSubmission.followup_offer`) and `POST /lessons/{id}/followups` (`{lesson_id, run_id}`, `409 already_exists` carries `lesson_id`) |
| `LearnerTest`, `AttemptStarted`, `AnswerSaved`, `AttemptSubmitted`, `AttemptHistory`, `TestSubmission` | `/lessons/{id}/test`, `/test/attempts`, `/test/attempts/{a}`, `.../answers/{q}`, `.../submit`, `.../regrade` (F2c reviews the use; listed because `LessonsApi` is in this slice) |
| error extras read by the slice: `already_exists` (`lesson_id`, `kinds`), `insufficient_credits` (`required`, `available`), `repair_limit_reached`, `stale_code_version`, `wrong_stage`, `llm_not_configured`, `queue_unavailable` | codes are string literals in `lib/followup-maker.ts`, `lib/new-lesson.ts`, `lib/action-refused.ts`, `lesson-viewer.tsx`, `lib/study-sheets.ts`; X1 should check each against the backend |
| `SandboxMessage` (`ready`, `rendered`, `height`, `error`, `pages`, `page_changed`, `test_submit`) | not an HTTP API: posted by `sandbox/src/runtime.tsx` and `sandbox/src/scope/host.ts` |

Hard-coded copies of backend rules to include in the X1 diff: `NewLesson.TOPIC_MAX = 200`, `CONTEXT_MAX = 1000`, topic minimum 2 (all three match `backend/lessons/serializers.py:43-48`); `RepairReport` limits 2000 / 8000 / 20 (match `serializers.py:491-493`); `StarScale.levelOf` (documented as mirroring the server's table); `LessonStatus.PAGES = 3`; `PageLinks.KEYS`; the sheet price text in `SheetCatalog` ("15 to 25 questions", "2 min read").

## 5. What's good (a fix must not break these)

- One API class (`LessonsApi`); no raw `fetch` for data in the slice (only the static harness page). Nothing user-specific is cached by Next, and no `NEXT_PUBLIC_*` or server-only import appears in the slice (`grep process.env` is empty).
- Every polling timer, `EventSource`, `window` listener and `setInterval` in the slice is cleaned up in an effect return (`use-lesson`, `use-now`, `lesson-sandbox`, `lesson-viewer`, `run-events`, `run-follower`).
- Double-submit is handled consistently: `FailedCard.retrying`, `TwoOptions.busy` (stays busy after success), `useFollowup.busy` ("stay busy while the page changes"), `FollowupDialog` cannot close while busy, `StudyMaterialView.starting`, and `FollowupMaker` turns `409 already_exists` into "open it".
- The sandbox wiring is right for an opaque-origin frame: `sandbox="allow-scripts"` only, messages accepted only from the frame's own `contentWindow` (`SandboxMessages.from`), every field re-typed in `parse`, media URLs made absolute, theme and page sent as messages, `RepairGate` once per code version and stops on `repair_limit_reached`.
- Pure domain classes with tests: `PipelineModel`, `LessonBook`, `StageView`, `Journey`, `LessonStatus`, `SheetTabs`, `FollowupOffers`; 707 tests pass; `tsc` strict and ESLint clean.
- Copy follows the rules (no node/run/graph/pipeline/stage/LLM/model wording anywhere learner-facing; `PlainError` and `PlainWarning` translate developer messages); `prefers-reduced-motion` is respected (`motion-safe:`, `matchMedia` checks before animations and smooth scroll); no raw colours.
- `ReadPages` and the deck storage fail soft when storage is blocked.

## 6. Coverage ledger

| Unit | Status |
|---|---|
| `lib/lessons-api.ts` + test | reviewed |
| `lib/lesson-status.ts` + test | reviewed |
| `lib/lesson-tabs.ts` + test | reviewed (F2b-001) |
| `lib/lesson-book.ts` + test | reviewed (F2b-002, F2b-003) |
| `lib/stage-view.ts` + test | reviewed |
| `lib/pipeline.ts` + test | reviewed (F2b-001); tests skimmed by name and header, not line by line |
| `lib/run-events.ts` + test | reviewed |
| `lib/run-follower.ts` + test | reviewed (F2b-008, F2b-009); only used by the console |
| `lib/stop-control.ts` + test | reviewed |
| `lib/sandbox-bridge.ts` + test | reviewed (F2b-002, F2b-005) |
| `lib/journey.ts` + test | reviewed (F2b-001) |
| `lib/new-lesson.ts` + test | reviewed (limits match the backend) |
| `lib/level-choice.ts` + test | reviewed |
| `lib/star-scale.ts` + test | reviewed |
| `lib/starting-point.ts` + test | reviewed (F2b-001) |
| `lib/mastery-options.ts` + test | reviewed (F2b-010) |
| `lib/study-sheets.ts` + test | reviewed |
| `lib/cheat-groups.ts` + test | reviewed |
| `lib/followup-links.ts` + test | reviewed |
| `lib/followup-maker.ts` + test | reviewed |
| `lib/followup-offer.ts` + test | reviewed |
| `lib/page-links.ts` + test | reviewed (test has no header, F2b-017) |
| `lib/plain-notes.ts` + test | reviewed |
| `lib/action-refused.ts` + test | reviewed (F2b-011) |
| `lib/chips.ts` + test | reviewed (F2b-015) |
| `components/lessons/band-dots, choice-cards, cheat-sheet-view, failed-card, finish-test-first, followup-dialog, followup-offer-card, journey-stepper, lesson-book, lesson-card, lesson-header, lesson-sandbox, lesson-tab-bar, lesson-viewer, level-meter, mastery-choice, pipeline-progress, quiz-result-card, quiz-review, results-summary, revision-sheet-view, segment-bar, sheet-icons, sheet-parts, sheet-tab-row, small-notes, star-rating, starting-point-card, status-pill, study-material-view` (.tsx/.ts) | reviewed |
| `components/lessons/use-lesson, use-now, use-deck, use-followup, use-diagnostic-review` | reviewed |
| `components/lessons/attempt-history, attempt-runner, question-input, test-results, test-tab-panel, result-parts, use-attempt-deck, flashcard-deck, quick-check, quick-check-answers, quick-check-done, practice-sheet-view, code-editor, code-editor-loader` | not in this slice (F2c); only read where they touch mine (quick-check.tsx card rendering, F2b-004; `refusal` use, F2b-011) |
| `app/lessons/[id]/page.tsx`, `app/lessons/page.tsx`, `sandbox/src/runtime.tsx` | read in full as context (owned by F2a / B3g); findings that depend on them are cited above |
| Hydration, `next build` route sizes, first-load JS | not done here (F1 builds once); hydration reasoned from the code (F2b-022) |
| Browser behaviour (keyboard, overlay, iframe sizing, Hindi) | not reviewed, no browser allowed; findings marked Likely/Suspected accordingly |

## 7. Commands run (all in a temp copy under the session scratchpad; outputs in `docs/audit/2026-11-21/F2b/`)

- `bunx next typegen`, then `bunx tsc --noEmit`: exit 0 (`tsc.out`); `tsconfig.json` has `"strict": true`.
- `bunx eslint components/lessons lib`: exit 0, no output (`eslint.out`).
- `bun test components/lessons lib/<the 25 slice files>`: 707 pass, 0 fail, 29 files, 1125 expects (`bun.out`).
- `bunx knip --no-progress`: output in `knip.out`; only the in-slice hits listed in F2b-019 (all confirmed by hand as exported-but-locally-used; `public/sandbox/*` false positive).
- Proof scripts (they import the temp copy by absolute path; to rerun, point the imports at `frontend/lib`): `F2b/pages-dos.test.ts` (F2b-002), `F2b/followup-path.test.ts` (F2b-001), `F2b/bookkeys.test.ts` (F2b-003).
- `grep` / `git diff --stat audit-baseline-2026-11-21 -- frontend` for the baseline check; no secrets read, no network.
