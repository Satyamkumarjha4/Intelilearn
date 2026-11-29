# F2c — Tests, attempts, Quick check, quick quizzes, code editor (frontend code)

- **Stage:** F2c · **Agent:** frontend code reviewer (Sonnet 5.5, effort low-to-medium) · **Baseline:** `audit-baseline-2026-11-21` = `c56dc680c3c238d948894a63bb2b21cc09182bcb` (working tree matches the tag for `frontend/`) · **Date:** 2026-11-21 run · **Mode:** none (read-only: no stack, no browser, no live calls) · **Live tokens / spend:** 0 / $0.00
- **Tooling rule followed:** `tsc`, ESLint and `bun test` ran only in a temp copy of `frontend/` under the session scratchpad (with `node_modules` symlinked). Nothing was written into the repo except this report and `docs/audit/2026-11-21/F2c/` (two proof tests, below). `next build` and `knip` were not run for this slice: the orchestrator said tsc/eslint/bun test only, and F2b's `knip` output (same tree) was reused and each hit that touches my files was confirmed by hand (finding F2c-019).

## Summary

The slice is built the way the project says: the rules live in small pure classes (`DeckSession`, `AttemptPreparation`, `AnswerLocker`, `AttemptSubmitFlow`, `CalibrationWalk`, `QuizConfigForm`, `QuestionInputs`) with headers and tests, the components are thin, and forward-only is held by the server (each answer is saved and locked when the learner continues; a refresh resumes from the server's copy). Marks are never computed in the browser, answer keys only appear after the attempt is sealed, and the lesson Test and the quick quiz share one runner. Tool results: `tsc --noEmit` exit 0 (`"strict": true`), ESLint 0 problems, `bun test` 268 pass / 0 fail over the 19 test files of the slice (all 19 have the required header and use-case list).

What is wrong is in the seams the unit tests cannot see (there are no component tests and the e2e specs only answer with plain MCQ/number/short text):

1. **F2c-001 (High):** the deck's global key handler treats the code editor as "not typing", so **pressing Enter inside a code answer moves to the next question and locks the answer** (on the last card it opens the hand-in dialog). A multi-line code answer cannot be typed.
2. After the last warm-up answer the quiz page **refetches the quiz in a tight loop** until the worker moves the stage on (F2c-002).
3. Leaving the Test tab or quiz page while "Getting your questions ready" is shown makes the page toast "We couldn't get your questions ready" (F2c-003), although the page invites the learner to leave.
4. The numeric answer box sends exactly what was typed (decimal comma, thousands separators, U+2212 minus) into the backend reader that B1i-001 already shows takes "the first number then anything" (F2c-004); the iOS number keypads have no minus (F2c-005, suspected).
5. Every unstarted quick quiz reads "Being marked" in the list (F2c-006); a hidden question kind can stay in the request after the topic changes (F2c-007); a new card is never announced to a screen reader (F2c-008); question stems are Markdown but options, feedback and criteria are plain text (F2c-009).

Findings by severity: **Critical 0 · High 1 · Medium 9 · Low 9 · Info 1** (20 in total).

The numeric answer input versus B1i-001, forward-only state, double-submit, MK-* handling and the code editor are covered below (F2c-004/005, "What's good", F2c-001/010/015).

---

## Findings

### F2c-001 — Enter inside the code editor advances to the next card, locks the answer, and on the last card opens the hand-in dialog
- Severity: High
- Confidence: Likely (clear from code and from CodeMirror's source; not tried in a browser: no browser allowed for this stage)
- Category: correctness
- Where: `components/lessons/flashcard-deck.tsx:60-78` (window `keydown` handler) with `components/lessons/code-editor.tsx` and `components/lessons/attempt-runner.tsx:83-101,147-152`; reached by any short or long question that names a `language` (`lib/question-inputs.ts:175-178`, `QuestionInputs.forQuestion`) in a quick quiz (and a legacy `code` question)
- Evidence:
```ts
// flashcard-deck.tsx
const typing = target instanceof HTMLTextAreaElement || target instanceof HTMLInputElement || target instanceof HTMLSelectElement;
if (event.key === "Enter") {
  if (target instanceof HTMLTextAreaElement || target?.closest?.("[data-deck-continue]")) return; // a textarea wants its newline
  if (deck.canContinue) { event.preventDefault(); next(); }   // <- reached from the code editor
  return;
}
```
  CodeMirror's editable surface is a `contenteditable` `div.cm-content`, so none of the three `instanceof` checks match. CodeMirror binds Enter (`defaultKeymap` -> `insertNewlineAndIndent`) on its own element and never calls `stopPropagation` (`@codemirror/view` `runHandlers`: `stopPropagation` is only set when a binding asks for it, and the default keymap does not), so the event still bubbles to `window`. `deck.canContinue` is true as soon as one character has been typed (the editor's `onChange` has already stored the text with the new newline: `question-input.tsx:122`, `deck.answer`). So the first Enter after typing `def f(x):` calls `onContinue()`: `AnswerLocker.lock` PUTs the one-line answer, the server locks it (forward-only), and the next card appears. On the last card `onContinue` opens `ConfirmDialog` instead.
- Impact: in a programming quick quiz that asks written answers (the code-editor feature, golden topic T4 "Binary search") the learner cannot write more than one line; whatever they typed up to the first Enter is locked and marked by the AI grader, with no way back. Pasting the whole answer in one go is the only way around it. The Test tab never shows the editor (objective questions only), so it is limited to quick quizzes, but those are the only place the editor exists.
- Recommended fix: move the "is the user typing" decision into a pure class (for example `DeckKeys.isTyping(target)` in `lib/deck-keys.ts`) that also returns true for `target.isContentEditable`, anything inside `.cm-editor`, `[role="textbox"]` and `[contenteditable]`; use it in the Enter branch and the letter-key branch of the handler. Tests: `lib/deck-keys.test.ts` with a fake element (`closest`, `isContentEditable`, tag name) for input, textarea, select, a contenteditable inside `.cm-editor`, the continue button, a radio button; fail-without proof: run the new test against the current inline logic extracted unchanged. Add one e2e: a quiz on a programming topic with a written code question, type two lines with Enter, expect the card to stay.
- Fix size: S
- Related: F2c-018 (no component or e2e test touches the editor), F2c-010, F2c-015; F2b-003 (the same "window key handler ignores what has focus" family); MK-07

### F2c-002 — After the last warm-up answer the quiz page refetches the quiz in a tight loop until the worker advances the stage
- Severity: Medium (High if the worker is slow or busy)
- Confidence: Likely (all code paths read, including the backend stage change; not run)
- Category: performance
- Where: `components/quizzes/calibration-runner.tsx:34-36`; `app/quizzes/[id]/page.tsx` (`<CalibrationRunner ... onFinished={() => void refresh()} />`, an inline arrow); `components/quizzes/use-quiz.ts:23-30` (`refresh`); backend `quizzes/services.py:CalibrationService.answer` and `graph/nodes/quiz.py:206`
- Evidence:
```tsx
useEffect(() => { if (state.kind === "done") onFinished(); }, [state.kind, onFinished]);   // calibration-runner.tsx
// page: onFinished={() => void refresh()}  -> a new function on every render of the page
// use-quiz.ts: setQuiz(await quizzesApi.get(id))  -> a new object every time -> the page renders again
```
  After the fifth answer the server returns `{done: true}` and queues the resume run, but the quiz stays in `awaiting_calibration` until the worker runs `level_from_walk` and calls `quiz.advance_to(PREPARING)` (`graph/nodes/quiz.py:206`). Until then every `refresh()` returns a fresh object, the page re-renders, `onFinished` has a new identity, the effect fires again, and `refresh()` runs again. There is no delay, so the loop runs at network latency.
- Impact: each learner who finishes a warm-up sends a continuous stream of `GET /api/quick-quizzes/{id}` (no view-level throttle: `00-scope-map.md` §2) for as long as the worker takes to pick the run up (seconds when idle, longer when the queue is busy), and the page re-renders at the same rate. Many learners at once multiply it. The e2e run hides it because the fake model flips the stage at once.
- Recommended fix: call `onFinished` once per walk (a `useRef` guard, or `useEffectEvent`) and let `useQuiz` poll slowly while the stage is `awaiting_calibration` and the walk is done (its existing 4 s `POLL_MS`), or have the page memoise the handler with `useCallback`. Test: a small hook test (or an e2e assertion that counts `GET /quick-quizzes/{id}` calls during the five-answer warm-up; expect a handful, not hundreds); fail-without: the same count on the baseline.
- Fix size: S
- Related: F2b-008 (page polling without backoff); QZ-05

### F2c-003 — Leaving the Test tab or quiz page while the questions are being written shows a false "We couldn't get your questions ready" error
- Severity: Medium
- Confidence: Likely (code path read; the library behaviour is pinned by a unit test, the component reaction is not run)
- Category: ux
- Where: `lib/attempt-flow.ts:72-84` (`AttemptPreparation.run`: `if (this.disposed) return { kind: "failed" }`), `components/lessons/test-tab-panel.tsx:41,50-81` and `components/quizzes/quiz-taker.tsx:43,52-80` (`begin`), `components/lessons/lesson-tab-bar.tsx:35` (panels not active are unmounted: `tab.id === active ? panels[tab.id] : null`)
- Evidence: the screen says "Fresh questions are being written for you ... you can leave this page: they'll be here when you come back." The unmount effect calls `preparing.current?.dispose()`; `run` then returns `{kind: "failed"}` (the test `attempt-flow.test.ts` "leaving the page stops following the run and reports nothing ready" pins exactly this), and `begin` goes on: `onChanged(); if (outcome.kind === "failed") toast.error("We couldn't get your questions ready. Nothing was lost: try again.")`, then `lessonsApi.attempts(...)` and `setView` on an unmounted component. Switching to the Lesson tab, or navigating away, is enough.
- Impact: a learner who does what the page tells them to do sees an error toast on whatever page they moved to, and may start the retake again (a second 2-credit retake is refused or reuses the open attempt, but the learner believes it failed).
- Recommended fix: give `Preparation` a fourth outcome (`"left"`) or have `begin` check an `unmounted` ref and return before any toast or state update; keep the dispose behaviour of the class. Tests: `attempt-flow.test.ts` expects `{kind: "left"}` when disposed; a component-free check that `begin` toasts nothing for it.
- Fix size: S
- Related: F2c-016; F2b-009 (three hand-written ways to follow a run)

### F2c-004 — The number box sends exactly what was typed: decimal commas, thousands separators and the Unicode minus reach the backend reader unchanged
- Severity: Medium
- Confidence: Confirmed for the client side (proof: `F2c/numeric-input.test.ts`, 6 pass); the backend result is B1i-001's reproduction plus the extra rows below
- Category: correctness
- Where: `components/lessons/question-input.tsx:90-105` (`NumberBox`), `lib/question-inputs.ts:89-106` (`NumberInput.instruction/inputMode`), `lib/deck-session.ts:66-82` (`answer`), `lib/attempt-flow.ts:148-156` (`AnswerLocker.lock`); backend `graph/questions/types.py:123,141-148` (`NumericalType.NUMBER/number`)
- Evidence: the proof test feeds `3,14`, `1,000`, `1,00,000`, `−3` (U+2212) and `0,75` through `DeckSession.answer` and `AnswerLocker.lock` and the `saveAnswer` call receives each unchanged. The same strings run through the backend regex (`NUMBER` copied from `types.py:123`, run with `python3`):
```
'0,75' -> 0.0    '3,14' -> 3.0    '1,000' -> 1.0    '1,00,000' -> 1.0
'−3' (U+2212) -> None (wrong)     '3 4' -> None     '1 000' -> None     '3.14' -> 3.14
```
  The only guidance is "Give your answer to 2 decimal places" (and "Give a whole number"); nothing says "no commas".
- Impact: this is the learner-side half of B1i-001 (High, MK-06). A learner whose keyboard types a decimal comma (the interface offers `fr`, `de`, `es`; iOS and Android decimal pads follow the device locale), who writes an Indian-grouped amount (`1,00,000`), or whose keyboard autocorrects to the true minus sign, loses the marks on a question they got right; one who types `3,4` for a key of 3 gains them. Numerical cells are 2 of the 10 questions in every quantitative Test and part of every quantitative quiz.
- Recommended fix: normalise and constrain on the client in addition to the backend fix of B1i-001. In `QuestionInputs.number` add `normalise(typed)` (pure, tested): map U+2212/U+2013/U+2014 to `-`, strip spaces, accept `,` as a decimal separator only when there is no `.` and a single `,`, and strip valid thousands groups (`1,000`, `1,00,000`); keep the typed text on screen and send the normalised text (or show "We read this as 3.14" under the box so the learner can see what is sent). Add the hint "Use digits and a point, for example 3.14". Tests: a table of typed -> sent strings, plus one e2e that types `1,000` and `0,75`.
- Fix size: S-M
- Related: B1i-001 (backend reader), B1i-002, MK-05, MK-06; F2c-005

### F2c-005 — `inputMode="numeric"` and `"decimal"` give iOS (and some Android) learners a keypad with no minus sign, so negative answers cannot be typed
- Severity: Medium
- Confidence: Suspected (a platform behaviour I know from the iOS and Android keyboards, not testable here: needs a device)
- Category: ux
- Where: `lib/question-inputs.ts:102-105` (`NumberInput.inputMode`), `components/lessons/question-input.tsx:95` (`inputMode={...}`); the same box is used by the practice sheet
- Evidence: `inputMode` is `numeric` for `decimal_precision === 0` and `decimal` otherwise; the input is a plain text `<Input>` with no sign button and no way to switch keyboard. iOS's `numeric` and `decimal` pads have digits (and the point) only.
- Impact: any numerical question whose answer is negative (temperature change, a root such as x = -2, a signed velocity, profit/loss) cannot be answered by an iPhone learner, and the same on Android keyboards that omit the minus on the decimal pad. The learner cannot even switch keyboards while `inputMode` forces the pad. The question is worth 2 or 3 marks.
- Recommended fix: give the number box a small "+/-" toggle button next to the unit (an `aria-label`ed icon button that flips the leading sign), or use `inputMode="text"` with a `pattern`; keep the digits keypad as the default. Verify on an iOS device before and after.
- Fix size: S
- Related: F2c-004

### F2c-006 — Every quick quiz that has not been taken yet reads "Being marked" in the list
- Severity: Medium
- Confidence: Confirmed (backend and frontend read; the unit test pins the unreachable input)
- Category: correctness
- Where: `lib/quiz-list.ts:21-35` (`QuizList.status`), `components/quizzes/quiz-card.tsx`; backend `quizzes/presenters.py:19-32` (`attempts_count: len(attempts)`) and `graph/nodes/quiz.py:244-272` (`persist_attempt`)
- Evidence: `if (quiz.latest_score === null) return { label: quiz.attempts_count ? "Being marked" : "Ready to take", ... action: quiz.attempts_count ? "See" : "Start" }`. A ready quiz always has its first attempt row (`QuickQuizAttempt` created `generating`, flipped to `in_progress` by `persist_attempt`, then `stage = READY`), and `attempts_count` counts every row including the open one. So for a ready quiz that was never submitted `attempts_count` is 1, `latest_score` is null, and the card says "Being marked" with the action "See". "Ready to take" / "Start" can only appear for `attempts_count: 0`, which the server never sends for a ready quiz (`quiz-list.test.ts:41` pins that unreachable case; e2e never looks at the list labels).
- Impact: the learner's list of quizzes calls every new quiz "being marked" (and a quiz with a retake in progress the same), on the page that is the entry point to all quizzes.
- Recommended fix: either the serializer sends the open attempt's status (`open_attempt_status`) and `QuizList.status` reads it, or `attempts_count` counts only attempts that are over. Tests: backend summary test for a ready quiz with an open attempt; `quiz-list.test.ts` case for `{stage: "ready", attempts_count: 1, latest_score: null, open_attempt_status: "in_progress"}` -> "Ready to take"; an e2e assertion on `/quizzes` after making a quiz. Fail-without: the new frontend case fails on the baseline.
- Fix size: S
- Related: B1h (quizzes); F2c-018

### F2c-007 — A kind of question hidden after the topic changes stays in the request, and the server then refuses it where the learner cannot see it
- Severity: Medium
- Confidence: Likely (proof: `F2c/stale-kinds.test.ts` mirrors the wizard's own calls; the 400 itself is QZ-02, read in the brief, not run)
- Category: ux
- Where: `components/quizzes/quiz-wizard.tsx:58-72` (the topic judge effect only calls `setJudged`), `:56-57,142` (`setSource`), `lib/quiz-config-form.ts:56-58,80-84,157-159` (`setSource`/`settle` call `setCount(state, count)` with the default `kinds = null`), `lib/question-type-catalog.ts:42-47` (`keep`)
- Evidence: the proof test: with the topic "Quadratic equations" (judged `numerical: true`) the learner picks "Numbers"; they go back and type "Poetry of the Romantics"; the judge now says `numerical: false`, `offered()` no longer lists it, but `QuizConfigForm.request(state).types` still contains `"numerical"`. Only choosing a count again re-applies the judge (`setCount(state, count, kinds)` in the count button handler). `question-type-catalog.test.ts` claims "drops a picked kind that is no longer offered (the count went down, or the topic changed)" but nothing in the component runs `keep` when the judgement arrives.
- Impact: "Make my quiz" returns a 400 (numerical refused for a topic not about calculation, QZ-02) and the message names a kind the kinds step no longer shows; the learner has no checkbox to untick. The way out (click a different count and back) is not discoverable.
- Recommended fix: run `QuestionTypeCatalog.keep(types, judged, count)` when `judged` changes (in the effect that sets it, or derive `types` at request time with `keep`), and send `QuestionTypeCatalog.keep(...)` from `QuizConfigForm.request`. Test: the proof test turned into `quiz-config-form.test.ts` (request after a topic change has `types: ["mcq"]`).
- Fix size: S
- Related: QZ-02; F2c-018

### F2c-008 — A new question card is never announced to a screen reader, and focus is dropped when Continue disables itself
- Severity: Medium
- Confidence: Likely (markup and handlers read; no screen reader run)
- Category: a11y
- Where: `components/lessons/flashcard-deck.tsx:83-128` (used by the quick check, the Test and quick quizzes), `components/quizzes/calibration-runner.tsx:68-113`
- Evidence: the deck has `role="group"` with a label, a `SegmentBar` and `n / total` as plain text, no `aria-live`, no heading per card and no focus move. After "Continue" the next card replaces the current one and the Continue button becomes `disabled={!session.canContinue ...}` (the next card has no answer yet), so a focused button is disabled and focus falls back to `body`. The flying-off card is `aria-hidden inert`, which is right, but nothing replaces it for assistive tech.
- Impact: a keyboard or screen-reader learner who continues is left on `body` with no announcement that question 4 of 10 is now showing, and has to navigate from the top of the page to find it, for every question of a 10 to 30 question forward-only attempt.
- Recommended fix: after the card changes, move focus to the card's question text (a `tabIndex={-1}` heading) and add a visually hidden `aria-live="polite"` line "Question 4 of 10"; keep the focus move out of the first render. Tests: a pure `DeckAnnouncer.words(index, total)` unit test; a Playwright check using `page.getByRole("heading", { name: /Question 4 of 10/ })` focus.
- Fix size: S-M
- Related: F2c-012; F1 (a11y pass)

### F2c-009 — Question stems go through Markdown, but options, correct answers, criteria and feedback are plain text; the test prompt never says which is meant
- Severity: Medium
- Confidence: Likely for the rendering (proof: `F2c/markdown-stem.test.ts`, run in the temp copy); Suspected for how often the model writes `*` or `$`
- Category: correctness (rich content)
- Where: stems: `components/lessons/attempt-runner.tsx:191` and `components/lessons/result-parts.tsx:90` (`<Markdown>`); plain: `components/lessons/question-input.tsx:57,79` (`{option}` of MCQ and MSQ), `result-parts.tsx:83` (`line-clamp-2` summary), `:111` (`row.feedback`), `:99` (`criterion.text`), `:128` (`Answer`, correct answer `answer.text`), `components/lessons/quick-check.tsx:154,173` and `quick-check-answers.tsx:146,161,184` (F2b-004 names these as F2c); prompt: `backend/graph/prompts/author.py:90-133` (`WriteQuestionsPrompt`) says nothing about Markdown or LaTeX, while `prompts/diagnose.py:59,182` tells the model to use `` `code` `` and `$...$`
- Evidence: the proof renders the stems through the same `react-markdown` + `remark-math` + `rehype-katex` stack as `components/markdown.tsx`:
```
"Evaluate 5*x + 3*y when x = 2 and y = 4"  =>  <p>Evaluate 5<em>x + 3</em>y when x = 2 and y = 4</p>
"Compute 2^10 and 3*4*5"                   =>  <p>Compute 2^10 and 3<em>4</em>5</p>
"A cost of $5 and $10 in total"            =>  <p>A cost of <span class="katex">...5 and ...</span>10 in total</p>
```
  The multiplication signs disappear in the stem, while the options of the same question show the raw text, so the stem and the options of one question can disagree about what the characters mean.
- Impact: numerical and maths questions (T3 fractions and decimals, any quantitative Test) can lose `*` in the stem and show `$` pairs as formulas; programming questions whose options contain backticks or `$` show them raw. Wrong text in a question the learner is marked on.
- Recommended fix: decide once and apply it to every learner-facing LLM string: render stems, options, feedback, criteria and correct answers through the same inline `Markdown` (no block gaps), and add one line to the test/quiz question prompts ("Write maths as LaTeX between $...$ and code in backticks; write a literal asterisk as \*"); or render stems as plain text. Test: component-free `MarkdownText` helper tests for the three strings above; L1 live run for T3/T4 to confirm what the real model writes.
- Fix size: M
- Related: F2b-004 (same cause for the quick check), F2a-005 (`PlainText` damages LaTeX), F3 (Markdown images, F2a-016); MK-07

### F2c-010 — If a code-editor language pack fails to load, the answer box never appears and the card cannot be answered
- Severity: Medium
- Confidence: Likely (code read; no network failure injected)
- Category: correctness
- Where: `components/lessons/code-editor.tsx:46-76` (`void (pack ? pack() : Promise.resolve(null)).then(...)` with no `.catch`), `components/lessons/code-editor-loader.tsx:8-11` (`dynamic(..., { ssr: false })`)
- Evidence: `PACKS.python = () => import("@codemirror/lang-python").then(...)` is awaited with no rejection handler: if the chunk request fails (mobile network, deploy replaced the chunk) the effect ends with an unhandled rejection, `view.current` stays null and the host `div` stays empty. There is no fallback `<textarea>`. The deck needs an answer to continue and is forward-only, so the card is stuck; a reload fetches the pack again but only if the network is back.
- Impact: low probability, high annoyance: a learner on a flaky connection loses the ability to answer one question of a 30-question forward-only attempt. The same is true if the dynamic import of the editor itself fails (Next shows the page error boundary).
- Recommended fix: catch the pack failure and mount the editor without a language pack (it already supports `plain`), and fall back to a `<Textarea>` if the editor module itself fails (`dynamic` `loading`/error component). Test: `CodeLanguages` stays pure; add a `CodeEditor` fallback test once a DOM test harness exists (F2c-018).
- Fix size: S
- Related: F2c-001, F2c-015

### F2c-011 — A refused retake, new quiz, quiz-to-lesson or "Make a lesson on this" says "not enough credits" with no way to buy
- Severity: Low
- Confidence: Likely
- Category: ux
- Where: `components/lessons/test-tab-panel.tsx:73` (`AttemptErrors.message`), `components/quizzes/quiz-taker.tsx:73`, `components/quizzes/quiz-wizard.tsx:98` (`QuizMessages.make`), `components/quizzes/quiz-result.tsx:76`, `components/lessons/test-results.tsx:167` (`TestReport.followUpMessage`); only `components/lessons/quick-check.tsx:93-95` uses `ActionRefusedMessage.refusal(...)` to offer `buyPath`
- Evidence: all of these use `ActionRefusedMessage.of(error)` (message only); the global listener in `components/credits/credits-provider.tsx:85-86` only refreshes the balance on a 402.
- Impact: a learner without credits who presses Try again (2 credits), Make my quiz or Create a lesson for this gets a toast or inline text and has to find the Buy page alone.
- Recommended fix: use `ActionRefusedMessage.refusal` and add a "Get more credits" link (`buyPath`) in the toast/alert, as the Quick check does.
- Fix size: S
- Related: F2b-011 (the same omission in five sites of the lesson slice)

### F2c-012 — Single-key shortcuts on the whole window, Enter on a focused option continues, and the option groups are not real radio groups
- Severity: Low
- Confidence: Likely
- Category: a11y
- Where: `components/lessons/flashcard-deck.tsx:60-78`; `components/lessons/question-input.tsx:43-88`; `components/lessons/quick-check.tsx:155-175`; `components/quizzes/calibration-runner.tsx:82-101`
- Evidence: digits and letters pick an answer from anywhere on the page (no way to turn it off: WCAG 2.1.4 Character Key Shortcuts, level A); Enter anywhere (also on a focused option button) continues when the card is answered, and it calls `preventDefault`, so a keyboard user who tabs to option B and presses Enter to choose it instead locks option A. The options are `role="radio"` buttons inside a `radiogroup` but every one is a tab stop and the arrow keys do nothing (the radio pattern asks for a roving tabindex and arrows).
- Impact: voice-control and screen-reader users can trigger answers by accident; keyboard users meet unexpected locking. Locks are forward-only, so a mistake is final.
- Recommended fix: only handle shortcuts when focus is on `body` or inside the deck; do not treat Enter on an option as "continue"; implement the radio keys (arrows, Space) in one shared `OptionGroup` component (there are three near copies, F2c-019).
- Fix size: S-M
- Related: F2b-003, F2c-008

### F2c-013 — The Test and quiz screens force an answer to every question although the server allows a blank one
- Severity: Low
- Confidence: Confirmed
- Category: spec-mismatch
- Where: `lib/deck-session.ts:48-50,85-90` (`canContinue` needs an answer; `payload()` throws unless all are answered), `components/lessons/flashcard-deck.tsx:123`; spec MK-10, `lib/quizzes-api.ts:60` ("`null` leaves it blank")
- Evidence: MK-10 says a blank answer scores 0 and a missing answer at submit is blank, and `saveAnswer` accepts `null`, but the only card with an "I don't know" button is the Quick check. A numerical, short, long or code question cannot be left, and a learner who does not know cannot move on without typing something.
- Impact: junk text ("?", "x") is saved, locked and sent to the AI grader for short and long questions; learners are pushed to guess on questions with no negative marking, which is fine for MCQ but not for written answers. Minor, but it contradicts the "I don't know is a great answer" tone of the Quick check.
- Recommended fix: a "Skip this one" secondary button on non-MCQ cards that locks the card with a blank answer (`saveAnswer(..., null)`), with the deck counting it as answered; update MK-10's UI text in the docs.
- Fix size: S
- Related: MK-10, MK-01

### F2c-014 — The result headline uses 90/75/50/25 thresholds, not the settled bands (exactly 90% is "Outstanding" but "Normal")
- Severity: Low
- Confidence: Confirmed
- Category: spec-mismatch
- Where: `lib/test-report.ts:13-19` (`TestReport.headline`), pinned by `lib/test-report.test.ts:37` (`[90, "Outstanding"]`); `lib/quiz-list.ts:34` (`>= 75` success tone); `components/lessons/result-parts.tsx:26-31` (the ring is `stroke-success` at any score)
- Evidence: BD-01 (settled 2026-11-21): below 30% Fail, 30% to 90% Normal with both edges Normal, only more than 90% Excellent. `headline(90)` returns "Outstanding work!", and 18 of 20 marks is exactly 90%, a likely score. The same attempt gets band `normal` ("Good" in the history), no Advanced pop-up, and an "Outstanding" headline. A 25 to 29% score (Fail) reads "A good start".
- Impact: mixed messages on the result screen; a small trust issue, no wrong marks.
- Recommended fix: derive the headline from the server's `band` (already on `TestSubmission`/`QuizAttempt`) rather than re-deriving thresholds, and add a "Normal at 90%" case; colour the ring by band.
- Fix size: S
- Related: BD-01, BD-03, BD-04

### F2c-015 — Nothing tells the learner that a code answer is read by an AI, not run
- Severity: Low
- Confidence: Likely
- Category: ux
- Where: `lib/question-inputs.ts:138-145` (`CodeAnswerInput.instruction` = "Write your code in the editor"), `components/lessons/code-editor.tsx:92`, `components/lessons/result-parts.tsx:106-111`
- Evidence: MK-07: short/long code answers are LLM-graded against a rubric, "code read not run". The card only says "Write your code in the editor"; the results badge says "graded by AI" (good) but only after the attempt. There is no syntax checking or run button in the editor.
- Impact: a learner who expects "run my code" and sees a test-style editor may spend marks on output formatting the grader does not need, or be surprised at feedback.
- Recommended fix: the instruction line: "Your code is read and marked by AI, it isn't run. Explain tricky parts in comments." Test: `question-inputs.test.ts` for the new text.
- Fix size: S
- Related: MK-07, F2c-001

### F2c-016 — Several attempt-screen paths have no error handling, and result polling never ends
- Severity: Low
- Confidence: Likely
- Category: correctness
- Where and what:
  1. `components/lessons/test-tab-panel.tsx:111-115` `handedIn` has no `try/catch`: if `lessonsApi.attempts` fails after a hand-in the rejection is unhandled (`void handedIn(...)`), the history stays stale and `onChanged()` is not called.
  2. `test-tab-panel.tsx:72-75`: inside `catch (err)` the call `await showLatest(history)` can itself throw; the view then stays on "Getting your questions ready" with no Cancel (the `preparing` view was set earlier) until a reload.
  3. `components/lessons/test-results.tsx:56-69` and `components/quizzes/quiz-result.tsx:44-57`: `setInterval` every 3 s with no limit, overlapping requests when the server is slow, `catch(() => undefined)` so a deleted or forbidden attempt is polled for ever.
  4. `components/quizzes/use-quiz.ts:23-30,57-61`: one failed poll sets `error`, and the page replaces the whole quiz (including a running `AttemptRunner` if `onChanged` triggered it) with the error card; `refresh` has no request ordering (F2b-007's issue).
  5. `components/lessons/attempt-runner.tsx:53`, `components/quizzes/quiz-taker.tsx:154`, `test-tab-panel.tsx:140`: `test.attempt!` non-null assertions; `QuizzesApi.test` reads the quiz and then the attempt in two requests, so a hand-in from another tab between them can make `attempt` null.
- Impact: edge cases of flaky networks and two tabs; each ends in a stuck spinner or a blank card, none loses marks.
- Recommended fix: wrap `handedIn` and the `catch` body; stop polling after N tries or on 404; keep the last good `quiz` on a failed poll and show a small "Reconnecting" note; guard the three assertions and fall back to the loading view.
- Fix size: S-M
- Related: F2b-007, F2b-008, F2a-004

### F2c-017 — Quick check answers are kept under `lessonId:kind`, not the quiz's id
- Severity: Low
- Confidence: Suspected (needs the question ids of a regenerated Quick check to be equal; the diagnostic prompt's id format was not checked)
- Category: correctness
- Where: `components/lessons/quick-check.tsx:69` (`useDeck(`${lessonId}:${kind}`, ids)`), `components/lessons/use-deck.ts:11-13`, `lib/deck-session.ts:104-122,135-145` (`restore` keeps answers whose card id exists)
- Evidence: `QuizForLearner` carries `quiz_id`, but the store key does not use it, and a snapshot is only dropped by `clear()` after a successful submit. `restore` keeps an answer for every id that is still in the deck. If a Quick check is regenerated for the same lesson while an old snapshot exists in the same tab (stopped or abandoned half-way, then retried) and the model reuses ids like `q1..q10`, the new questions inherit the old answers and positions, and the cards are shown as already answered and locked. Whether the ids are positional was not checked (the Test uses `t1..t10`, `graph/questions/blueprint.py:22`).
- Impact: wrong answers recorded against different questions, which feed `assess_learner` and the level. Low probability; a learner can only trigger it with the sessionStorage of the same tab (F2b-021 notes storage is not user-scoped either).
- Recommended fix: key the store by `quiz_id` (`deck:${quiz_id}`), and clear it on any `already_attempted`. Test: `use-deck` key unit test.
- Fix size: S
- Related: F2b-021, F2a-011

### F2c-018 — Tests: no component or hook tests, and e2e never exercises the editor, written answers, separators or skipping
- Severity: Low
- Confidence: Confirmed
- Category: test-gap
- Where: `components/lessons/{attempt-runner,flashcard-deck,quick-check,test-tab-panel,test-results,code-editor}.tsx` and all of `components/quizzes/` (0 test files); `e2e/tests/quizzes.spec.ts` (`types: ["mcq"]` in every quiz; the only free-text answer is the digit in `AttemptPage.answerCard`); `lib/quiz-list.test.ts:41` and `lib/test-report.test.ts:37` pin behaviour that is wrong (F2c-006, F2c-014); `question-type-catalog.test.ts` claims a topic-change use case the component does not do (F2c-007)
- Evidence: `e2e/spec-map.json` maps `frontend/components/quizzes/**` and `frontend/lib/{question-*,attempt-*,deck-*,test-*,calibration-walk,...}.ts` to `quizzes.spec.ts`, `journey.spec.ts` and friends, so the routes are covered by name; but the fake model writes the right option as "Right..." and numerical answers as the digit in the stem, so none of F2c-001, 002, 004, 005, 007, 009 or 010 can fail an existing spec. All 19 `lib/*.test.ts` files of the slice have the required header, a use-case list and names that state outcomes.
- Impact: the defects above sit in untested code; a future refactor would not be caught.
- Recommended fix: move the key policy, the numeric normaliser and the stage-label rule into pure classes (the project's own pattern) and test them; add e2e for (a) a code question typed over two lines, (b) a numeric answer `1,000`, (c) a quiz list label for an untaken quiz, (d) the warm-up request count. Add a DOM test harness (happy-dom with `bun test`) for `FlashcardDeck` only if the pure extraction is not enough.
- Fix size: M
- Related: F2b-017, F2a-019

### F2c-019 — Duplicated option widgets, dead members, an unchecked default cast
- Severity: Low
- Confidence: Confirmed (`grep` counts; knip hits reproduced by hand)
- Category: code-quality
- Where:
  - three near-identical multiple-choice implementations: `question-input.tsx:43-63` (letters), `quick-check.tsx:155-175` (numbers), `calibration-runner.tsx:82-101` (letters); the option class string is also in `quick-check-answers.tsx`, `quiz-wizard.tsx` (count and kind buttons). The project rule "never hand-roll button styles" applies to `components/ui/button.tsx` variants; these are card-style radios, so a shared `OptionButton` is the fix.
  - members used only by tests or nowhere: `QuestionInput.isAnswered` (`question-inputs.ts:32`), `DeckSession.answeredCount` (`deck-session.ts:44`), `TestResultView.summary` and `.topics` (`test-session.ts`), `QuestionTypeCatalog.label`, `PracticeSession.revealed`, `HistoryRow.band` and its `BANDS` map (`attempt-history.ts:21,53`: the band is computed and never shown); unused exported types `QuizTone` (`quiz-list.ts:3`) and `ProgressState` (`quiz-progress.ts:3`) (knip, confirmed).
  - `components/lessons/attempt-runner.tsx:49`: `api = lessonsApi as unknown as AttemptApi<A>` hides a wrong pairing of `A` and the default api.
  - `TestResults` and `QuizResult` repeat the same grading card, failed card, polling effect and regrade handler (about 60 lines each); `AttemptRunner` is 195 lines and mixes the hand-in flow, the lock flow and the card.
- Impact: maintenance only.
- Recommended fix: extract `OptionGroup`, remove or use the dead members, drop the default cast by making `api` required for quizzes, extract `useGradingPoll`.
- Fix size: M
- Related: F2b-019

### F2c-020 — Info: decisions, references and things I did not do
- Severity: Info
- Confidence: n/a
- Category: design
- Notes:
  - **Forward-only** is held by the server (`PUT .../answers/{q}` locks, `409 locked` is treated as saved, resume reads the server's answers: `use-attempt-deck.ts`); the Quick check is forward-only in the browser only (`sessionStorage`), which is fine because there are no marks.
  - **Double-submit:** the hand-in, the wizard and the buttons are guarded by state, a dialog that waits, and the server's `409 attempt_sealed`/`locked`, which the flow treats as "read the attempt". No creating POST sends an `Idempotency-Key`: this is **F2a-003**; the sites in my slice that add to its list are `lib/quizzes-api.ts` (`create`, `startAttempt`, `createLesson`) and `components/lessons/test-results.tsx` `Revisit.start` (`lessonsApi.create` for "Make a lesson on this").
  - **Error codes:** 401 is global (F2a-004), 402 is handled by `ActionRefusedMessage` (F2c-011), 403 refusals by the same, 404 and 409 per screen (`QuizMessages`, `AttemptErrors`), 429 has words on every create path, 5xx falls to the generic text. No empty `catch {}` hides a user-visible failure; the only silent ones are the `DeckStore` storage guards and the poll `catch(() => undefined)` (F2c-016).
  - **Practice sheet:** `components/lessons/practice-sheet-view.tsx` is rendered only for old materials (`study-material-view.tsx:159`); LS-08 settled that the practice sheet is retired, so this is a legacy reader kept on purpose ("legacy readers", brief §6).
  - **Hindi and `lang`:** question text, options, feedback and the editor carry no `lang` attribute and the fonts are Latin-only: F2a-015 owns it.
  - **Not run:** `next build` (bundle size of the editor and the `dynamic` split could not be measured; F1 owns the production build) and any browser.

---

## Hand-written API types and their endpoints (for X1)

All in `frontend/lib/types.ts` (the `ApiClient` casts every response `as T`, F2a-007). Compare each with the serializer named after the endpoint.

| Type (line) | Endpoint(s) | What to check |
|---|---|---|
| `QuizForLearner`, `LearnerQuestion` (144-145) | `GET /lessons/{id}/quizzes/{kind}` | `band?`, `allow_dont_know`, no `correct_index` |
| `QuizResultSummary`, `QuizReview`, `ReviewQuestion` (103, 148-160) | `POST .../quizzes/{kind}/attempt`, `GET .../quizzes/{kind}/review` | `by_band` shape (F2b); `answer: number | "dont_know"`, `correct_index`, `explanation` only after submit |
| `LearnerTest`, `LearnerTestQuestion`, `AttemptRef` (355-377) | `GET /lessons/{id}/test` | `unit`, `decimal_precision`, `language`, `starter_code` optional fields; no answer key |
| `AttemptStarted` (379) | `POST /lessons/{id}/test/attempts` | `status` only `generating` or `in_progress`; `run_id` null cases |
| `AnswerSaved` (389) | `PUT /lessons/{id}/test/attempts/{a}/answers/{q}` | `locked`, `answered` |
| `AttemptSubmitted` (391) | `POST .../attempts/{a}/submit` | optional fields (`result?`, `followup?`) vs always present |
| `TestSubmission`, `ScoreCard`, `QuestionResult`, `RevisitLink` (301-349) | `GET .../attempts/{a}`, `GET .../test/submission`, `.../submissions/{id}`, `POST .../regrade` | `result.score.percent` integer or float; `graded_by` enum; `criteria?`; `band` strings; `followup` |
| `AttemptHistory`, `AttemptSummary`, `TrendPoint` (403-424) | `GET /lessons/{id}/test/attempts`, and embedded in `QuizDetail` | `percent`, `delta_previous`, `delta_best` null rules, `best_attempt_no` |
| `PracticeSheet`, `PracticeQuestion`, `Solution`, `PracticeGrade` (225-263) | `GET /lessons/{id}/materials/practice_sheet`, `POST .../practice_sheet/grade` | legacy; `Solution` has many optional keys |
| `QuizSummary`, `QuizDetail`, `QuizSourceRow` (438-474) | `GET /quick-quizzes`, `GET /quick-quizzes/{id}` | `attempts_count` meaning (F2c-006), `open_attempt`, `run_id`, `can_create_lesson`, `level_source` |
| `Calibration`, `CalibrationQuestion` (475-479) | `GET /quick-quizzes/{id}/calibration`, `POST .../calibration/answer` | `done` discriminant; `level` type |
| `QuizAttempt`, `QuizRecommendations`, `ConceptLink` (481-515) | `GET /quick-quizzes/{id}/attempts/{a}` | `recommendations` null/`kind`; `links?` (older answers), `deleted` |
| `QuizSubmitted` (517) | `POST .../attempts/{a}/submit` | not the same shape as `AttemptSubmitted` |
| `TopicTraits` (436) | `POST /quick-quizzes/topic-traits` | `source` values |
| `QuizCreateRequest`, `QuizSourceRequest`, `QuizLevelRequest` (527-535) | `POST /quick-quizzes` | `types` allowed values (no `code`), `rating` in halves |
| `AttemptStatus`, `ScoreBand`, `QuizStage`, `QuestionType`, `QuizQuestionType` (221, 325-326, 429, 433) | enums repeated as strings in several places | compare with `Status`/`QuizStage`/`QuestionType` choices in Django |

## What's good (a fix must not break)

- **Forward-only through the server:** answer locked on Continue (`AnswerLocker`), `409 locked` counts as saved, `useAttemptDeck` resumes from the server's answers, the final card's answer travels with the submit, and a failed hand-in can be retried (`AttemptSubmitFlow` treats `attempt_sealed` as "read it"). No client-side marks anywhere; keys only after the seal.
- **Run following stops where it should:** `AttemptPreparation` (dispose, cancel, "run ended" no-op, polling fallback with a cap), `AttemptSubmitFlow.dispose`, the 3 s result polls and the 4 s quiz poll all clean up on unmount; `RunEventStream` closes itself.
- **Pure classes with real tests:** `DeckSession` (mends a snapshot instead of trusting it), `QuestionInputs` (a new kind is a new class), `QuizConfigForm`/`QuestionTypeCatalog` (hide what the server would refuse), `CalibrationWalk` (an answer sent twice is one answer, a 409 re-reads the walk), `QuizStageView`, `AttemptHistoryView`.
- Copy follows the project rules ("Quick check", "Basics check", "Quick quiz", "Test", "Try again" with new questions, "graded by AI", no internal terms), no raw colours, `motion-safe:` and `matchMedia` for reduced motion, lucide icons only, `aria-label`s on the icon buttons, answers rendered as text (`whitespace-pre-wrap`, never HTML).
- `AttemptHistory`/`AttemptChart` give the chart a text summary (`role="img"` with `aria-label`) and a `<title>` per bar.

## Coverage ledger

| Unit | Status |
|---|---|
| `components/lessons/attempt-history.tsx`, `attempt-runner.tsx`, `question-input.tsx`, `test-results.tsx`, `test-tab-panel.tsx`, `result-parts.tsx`, `use-attempt-deck.ts`, `flashcard-deck.tsx`, `quick-check.tsx`, `quick-check-answers.tsx`, `quick-check-done.tsx`, `practice-sheet-view.tsx`, `code-editor.tsx`, `code-editor-loader.tsx` | reviewed |
| `components/lessons/use-deck.ts` (used by `quick-check.tsx`; not listed in a slice) | reviewed |
| `components/quizzes/calibration-runner.tsx`, `quiz-building.tsx`, `quiz-card.tsx`, `quiz-result.tsx`, `quiz-taker.tsx`, `quiz-wizard.tsx`, `use-quiz.ts` | reviewed |
| `lib/attempt-flow.ts`, `attempt-history.ts`, `attempt-words.ts`, `answers-view.ts`, `question-inputs.ts`, `question-solution.ts`, `question-type-catalog.ts`, `practice-session.ts`, `deck-session.ts`, `deck-motion.ts`, `calibration-walk.ts`, `code-languages.ts`, `quiz-config-form.ts`, `quiz-list.ts`, `quiz-messages.ts`, `quiz-names.ts`, `quiz-progress.ts`, `quiz-results.ts`, `quiz-stage-view.ts`, `quizzes-api.ts` | reviewed |
| `lib/test-report.ts`, `lib/test-session.ts`, `lib/action-refused.ts` (read because the slice's components use them; not in any slice list) | reviewed |
| The 19 `lib/*.test.ts` files of the slice | partial: all headers, use-case lists and test names read; bodies read in full for `attempt-flow.test.ts`, and in part for `deck-session`, `question-inputs`, `quiz-list`, `test-report`; the others are green and their names match their headers |
| `e2e/tests/quizzes.spec.ts`, `e2e/tests/journey.spec.ts` (attempt part), `e2e/support/attempt.ts`, `e2e/spec-map.json` | reviewed for coverage of this slice |
| Backend files read for context only: `quizzes/services.py` (calibration), `quizzes/presenters.py`, `graph/nodes/quiz.py`, `graph/questions/types.py`, `lessons/attempts.py` (`AnswerCleaner`), `quizzes/views.py` (idempotency) | context only |
| Production build, bundle size of the editor, any browser behaviour | not reviewed: no build or browser allowed for this stage (F1 owns it) |

## Commands run

All in a temp copy of `frontend/` under the session scratchpad (`.../scratchpad/f2c`, `node_modules` symlinked):

- `bunx next typegen`, then `bunx tsc --noEmit`: exit 0; `tsconfig.json` has `"strict": true`.
- `bunx eslint components/lessons components/quizzes lib`: exit 0, no output.
- `bun test lib/{attempt-flow,attempt-history,attempt-words,answers-view,question-inputs,question-solution,question-type-catalog,practice-session,deck-session,calibration-walk,code-languages,quiz-config-form,quiz-list,quiz-messages,quiz-names,quiz-progress,quiz-results,quiz-stage-view,quizzes-api}.test.ts`: 268 pass, 0 fail.
- Proofs, copied from `docs/audit/2026-11-21/F2c/` into `lib/` of the temp copy and run with `bun test`: `numeric-input.test.ts` (F2c-004, 6 pass), `stale-kinds.test.ts` (F2c-007, 1 pass), `markdown-stem.test.ts` (F2c-009, prints the rendered stems; it imports `react-dom/server`, `react-markdown`, `remark-math`, `rehype-katex` from the temp copy's `node_modules`).
- `python3` one-off: the backend `NumericalType.NUMBER` regex copied from `types.py:123` applied to typed strings (F2c-004; no Django import, no data).
- `grep -rn` counts for dead members and for `Idempotency`, `lang=`, raw colours and `dangerouslySetInnerHTML` over the slice (none of the last two found).
