# Track D: market contest (finish P21), then the Selection Day rehearsals on 2024 and 2025

Worktree `~/Desktop/CFBTracks/contest`, branch `p21-contest`. Data: a private copy of the data repository at
`~/Desktop/CFBTracks/data-contest` (pass `--lake ../data-contest/lake`; its push address is disabled).

## Rules for every track (John, 27 Nov 2026)

- Read `CLAUDE.md`, `docs/PROTOCOL.md` and the last ten entries of `docs/DECISIONS.md` first. Plan, get
  John's approval, write failing tests first, implement, review, log decisions with SPEC IDs.
- Work only in this worktree and on this branch. Never touch the main checkout
  (`~/Desktop/CFBRankingsProjects`), the `main` branch, the data repository's main branch, the release
  steps (`.claude/skills/release-*`, `issue-*`, `scripts/issue*.sh`, `scripts/mac_fallback`) or the title
  pairing files in `data/`. Do not push to `main`. Pushing this branch to origin is fine.
- Main is frozen until Issue 1 is out (Sun 29 Nov 2026, 02:00 ET). After that, tracks merge one at a time,
  each with its review and a green CI run. Rebase on main before asking to merge.
- Never edit `frozen/**` or `lake/editions/**`. Frozen parameters are write-once: a new fit is a new,
  versioned file proposed in a branch, never a rewrite. Never edit the formula-hashed files:
  `src/cfp/open_ranking/{strength,band,link,ledger,ordering}.py`, `src/cfp/snapshot/{build,data}.py`.
- No API calls that spend credits (CFBD, Odds API) without John's OK: 300 CFBD calls stay in reserve.
  `.env` is not in this worktree; do not look for it. Never trade or advise on the covered markets;
  market prices never enter a predictor.
- Never choose Open Ranking settings using committee rankings, polls or odds. Never use a post-issue input.
  Never invent data: a missing source fails loudly and goes in `docs/DATA_GAPS.md`.
- Never claim a test passed without running it. Gate before every commit:
  `uv run ruff format . -q; uv run ruff check . && uv run mypy src && uv run lint-imports && uv run pytest -q`.
  Commit messages end with `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`.
- First step in a new worktree: `uv sync`.
- The issue track (the session in the main checkout) owns every dated item. If something you find affects
  an issue, tell John; do not fix it on main.

## Scope, part 1: P21

The contest is fixed by `docs/PREREGISTRATION_2026.md` (SHA-256 6ff0dafb…e412, hashed 27 Nov 2026, tag
`prereg/2026-market`). That file is never edited, and the code follows it, not the other way round. Built on
this branch already: `cfp.markets.contest` (filters, benchmark, clipped paired log loss, per-event and
per-horizon report, venue coverage, contested rows, team bootstrap) and `cfp.markets.contest_inputs`
(archived books and editions to contest rows). Still to build, tests first:

1. Outcomes from the committee's Selection Day announcement (field and seeds 1 to 4), read from the ingested
   release, never typed in.
2. A command, `cfp markets contest`, that reads the issued editions and the archive and writes the report:
   per event and horizon; rows with one qualifying venue (which) and with both; contested rows; clip counts;
   each venue separately; Brier; bubble calibration on the VT-12 cohort, labelled descriptive; excluded
   issues with their reasons, counted beside those scored; every excluded quote with its reason.
3. The checks the text promises: a contract whose rules text changed after the hash is excluded from then on
   and reported; a venue settlement that differs from the committee's announcement is reported; the
   preregistration hash and its posting time are verified before anything is scored, else the report reads
   "market contest not run".
4. `cfp markets coverage --cutoff`: counts only, usable before outcomes exist.

No score is computed on 2026 prices before the outcomes exist. Tests use made-up rows.

## Scope, part 2: Selection Day rehearsals

Replay the Selection Day issues of 2024 and 2025 (the 02:00 and 11:00 ET cutoffs) from the store as it stood,
and compare the field forecast with the field the committee announced: field Brier and log loss, seeds,
which teams were missed, and how long each run takes. Report what would have been published. Change no
model on the strength of it; findings go to John and to Track B.

## Will not touch

Main, the data repository, the release steps, the issue path, the preregistration file, the predictors
(`cfp.forecast` may not import `cfp.markets`; keep it so).

## First report to John

The plan for approval; then the contest command run end to end on made-up outcomes with the real archive's
coverage; then the 2024 rehearsal.
