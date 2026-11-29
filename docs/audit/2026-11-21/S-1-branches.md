# S-1: branch inventory

Run: 2026-11-21. `git fetch --all --prune` done. `main` = `5b4ea83` ("merge: docs/model-strategy", 2026-11-15, 300 commits).
Remote: `origin` has only `main` (no other remote branches). `gh pr list --state all`: no PRs at all. Worktrees: only the main checkout (on `phase-m/observe-clean`).

## Classification

### Ship (finished, unmerged work): 1

| Branch | Ahead / behind main | Last commit | Notes |
|---|---|---|---|
| `phase-m/observe-clean` | 12 / 0 | 2026-11-17 `docs(roadmap): fix the escaping of the LaTeX examples` | Phase M (model strategy M1/M2: price rows, costing, per-layer settings, strict schemas, breaker, rejected-output capture) plus the Quick check symbol fix. 104 files, +4618 / -413. Roadmap marks M1 and the quick-check fix done. It is 0 behind `main`, so no conflicts. |

### Already merged into main: 40 (ahead 0; not deleted, listed for the user)

`chore/env-layout`, `chore/model-costs`, `chore/pricing-2x`, `chore/test-speed`, `dev`, `docs/credits-plan`, `docs/model-strategy`, `docs/signin-plan`, `docs/spec-fixes`, `feature/landing-page`, `fix/e2e-razorpay-checkout`, `fix/live-suite-findings`,
`phase-10/{earning,gate,ledger,payments,plans,prepare,razorpay,stripe,switch-on,wallet-ui}`,
`phase-11/{console,email-code,google,prepare,reset}`,
`phase-9/{concept-links,followups,questions,quick-quiz,retest,retire,self-rating,sheets}`,
`refactor/{action-gate,docs-layout,levels,run-subject}`.

### Stale / experimental: 0

## Planned merge order

1. `phase-m/observe-clean` into `main` through a PR (nothing else to order against).
2. `audit/prep` (new branch off the updated `main`): scripted fake LLM, `make audit-up/down`, `audit_seed`, the audit kit.
3. Tag `audit-baseline-2026-11-21` on green `main`.

## Blocker found: GitHub Actions is not running

Every CI run on `main` since at least 2026-11-12 fails in 1-2 seconds with
"The job was not started because your account is locked due to a billing issue." No job step executes, so no test has run on GitHub for these pushes. Consequences:

- "CI green" cannot be reached on GitHub until the billing lock is cleared (account setting, not fixable in code).
- The existing `on-failure` job would revert a push to `main` and open issues once Actions runs again, so the first real runs after the lock is cleared are the ones to watch.
- `ci.yml` triggers on `push` only (no `pull_request`), so a PR's checks are the runs of the branch's push.
