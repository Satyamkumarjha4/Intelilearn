Scratch for F2d. The `f2d-*.test.ts` proofs import `./api`, `./console-api` etc. relative to `frontend/lib`; to rerun,
copy them into a temp copy of `frontend/lib` (never into the repo) and run `bun test lib/<file>`.
Tool outputs: `tsc.out` (empty = clean), `eslint.out` (slice) and `eslint-all.out` (whole project), `bun.out`, `knip.out`.
