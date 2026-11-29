# Manual checks: how to run them and hand the results back

These are the checks the audit could not run itself (FINAL-REPORT §7 and §8, taken from X2-clickthrough.md §8 and D1-deployment.md). Checks 1 to 11 test the app; checks 12 to 21 are owner tasks before launch.

## 1. Open the checklist

Open `docs/audit/2026-11-21/manual-checks.html` in any browser (double-click it, or `xdg-open docs/audit/2026-11-21/manual-checks.html`). It is one file with no network use and no libraries. On a phone, copy it over (AirDrop, USB, email to yourself) and open it there.

- For each check set a **Result** (Pass, Fail, Blocked, Not run), write **what you observed**, the **device and browser**, the **date** and any **screenshot file names**. Keep the screenshot files themselves; do not paste them in.
- Answers save automatically in this browser (localStorage). If your browser blocks that, the page tells you; use Export before closing it.
- **Never type passwords, codes, keys or real personal data** in the page.
- "Clear all" erases everything after a second confirmation.

## 2. Start the stack each check needs

There are two stacks. Stop each when you are done.

| Stack | Start | Stop | Site / API |
|---|---|---|---|
| **Audit mock stack** (fake model, fake gateway, outbox mail, stand-in Google, seeded personas) | `make audit-up MODE=mock` | `make audit-down` (deletes its database; the personas file is kept) | http://localhost:7200 / http://localhost:7210 |
| **Your dev stack** (your own test keys from the root `.env`) | `make up` | `make down` | http://localhost:3000 / http://localhost:8000 |

Personas are created by `make audit-up` and are named `audit-<name>@example.test`: `new-learner`, `zero-credits`, `weekly`, `monthly`, `streak`, `history`, `hindi`, `google`, `staff`. The one shared password is in `docs/audit/2026-11-21/personas.local` (git-ignored). Open that file on your own machine when you need it; it is never printed by any command and must not be pasted anywhere.

| Check | Stack | Persona / account |
|---|---|---|
| 1 Real Google sign-in | dev stack, Google client id and secret in `.env` | your own test Google account |
| 2 Real Razorpay test payment | dev stack, Razorpay TEST keys, `PAYMENT_GATEWAYS_ENABLED=razorpay` | any new test account |
| 3 Real Stripe test payment | dev stack, Stripe TEST keys, `PAYMENT_GATEWAYS_ENABLED=stripe` | any new test account |
| 4 Real bank OTP | none (live mode only; see check 18) | none |
| 5 Turnstile on password reset | dev stack, Cloudflare TEST keys, switch on in /console/abuse | a staff account to flip the switch, a test learner |
| 6 Dispatch-only queue failure | dev stack with `CELERY_BROKER_URL` temporarily on a closed port | any test learner |
| 7 Stop on a cold worker | audit mock stack, then `docker compose -p socra-audit restart worker` | `audit-history@example.test` |
| 8 Repair overlay with a real model | dev stack, a real model key with a provider spend cap | any test learner; synthetic topics only |
| 9 Slow phone | audit mock stack, opened from the phone on your Wi-Fi (or browser throttling) | `audit-new-learner@example.test` |
| 10 PDF and print | audit mock stack | `audit-history@example.test`, `audit-hindi@example.test` |
| 11 Email delivery | dev stack with Brevo configured | Gmail, Outlook and .ac.in addresses you can read |
| 12 to 21 | no stack; accounts and consoles you own | none |

Notes:
- Never set `PAYMENTS_LIVE_MODE`. Checks 2 and 3 use test keys only.
- Use synthetic topics and test accounts only; no real learner data.
- If the audit stack's site shows a 500 with a Google Fonts error, the container could not download the font (the audit sandbox had no network). On a normal connection it should load; if it does not, tell me and I will say so in the report. This is the open finding F1-022.
- If you run out of memory, stop the dev stack before starting the audit stack.

## 3. Export and hand the results back

1. Press **Export (.md + .json)**. The browser downloads `manual-checks-results.md` and `manual-checks-results.json` (the same data). To continue later on another device, use **Import JSON** with the `.json` file.
2. Put both files in `docs/audit/2026-11-21/` (or tell me where they are), with your screenshots in a folder next to them (for example `docs/audit/2026-11-21/manual-screens/`; files over 1 MB are git-ignored, so keep them under 1 MB or send them another way).
3. Tell me in the session: "manual checks are back".

## 4. What I do when you hand them back

- Add the results to FINAL-REPORT §7 (and mark each manual-check gap closed, still open, or blocked).
- Turn every **Fail** into a finding `MC-001`, `MC-002`, ... in the AUDIT-RULES format, with a severity and a recommended fix. The exported `.md` already contains a draft of each, with the severity left for me to rate.
- Update FIX-PLAN where a Fail adds or changes work (a Pass that disproves an earlier finding goes through the skeptic stage first).
- Update `STATUS.md` with the counts.

L1b (paid Gemini lessons and cost per lesson) and X2 Pass 4 (live happy paths) stay deferred until Gemini billing is enabled; they are not part of these checks.
