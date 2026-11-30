# Track D merge note: the market contest (P21)

Branch `p21-contest`, rebased on `main` at `52fbd37` on 29 Nov 2026. Track A reviews and
merges; Track D does not. Gate on the rebased branch: ruff, mypy, import contracts (6 kept), 659 tests passed; 665 after the
rulings of 30 Nov (`109b2e5`).

The commit ids quoted in this branch's `docs/DECISIONS.md` and `docs/PROGRESS.md` entries of 27 Nov
(`12c4186`, `bea171c`, `ff30a3a`, `1af3473`) are from before the rebase. The same changes are now the
commits titled "spec review fixes", "John's rulings on brackets, rules text, leaks and the row universe",
"John's rulings on the contest logged" and "progress after John's rulings".

## What changes in main's behaviour

`cfp.markets`, one new module in `cfp.common`, new sub-commands of `cfp markets`, and the three changes
John ruled on 30 Nov (below).

- No file under `src/cfp/open_ranking`, `src/cfp/snapshot`, `src/cfp/gap`, `src/cfp/store` or
  `src/cfp/ingest` is changed.
- Ruled 30 Nov (`109b2e5`): `src/cfp/rules/seasons/2024.yaml` and `2025.yaml` gain `no_champion: [pac-12]`,
  read by `rules/engine.py`, `forecast/final_field.py` (no stand-in) and `scoring/scorecard.py` (no
  refusal); `release/field.py` chooses the season-dependent notes by season. `2026.yaml`, `2027.yaml`, the
  2026 notes and a made-up 2026 edition are unchanged byte for byte, each held by a test.
- `docs/SPEC.md`, `docs/PREREGISTRATION_2026.md`, the hashed clarifications note, `frozen/**`, the release
  skills, the issue scripts and `pyproject.toml` are not changed.
- `src/cfp/cli.py`: 124 lines added, none removed. `cfp markets` gains `contest`, `coverage` and
  `settlement`; the existing capture kinds behave as before (`contest` and `coverage` return before any
  venue client is built).
- The hourly capture is not changed and no table's schema is changed.

## The cross-conference section (asked for by John, 30 Nov evening; VT-09)

- New: `src/cfp/open_ranking/cross_conference.py`, `tests/unit/test_cross_conference.py`.
- Changed: `src/cfp/release/sensitivity.py` (the file gains `cross_conference`; `verify` reworks it where
  present) and `src/cfp/release/page.py` (the section, and a "not delivered" line when it is absent).
- No formula-hashed file, edition code or setting is changed. A sensitivity file already written has no
  section and still verifies; to show the section for an edition, write a new revision of its file.

## Files, by purpose

Contest core (the first two commits on the branch, written before Track D's session; not in main):

- `src/cfp/markets/contest.py`: filters, median-venue benchmark, clipped paired log loss, per-event and
  per-horizon report, contested rows, team bootstrap (10,000 resamples, seed 2026). Track D added
  intervals for the contested rows and the Brier difference.
- `src/cfp/markets/contest_inputs.py`: archived books and editions to contest rows; eligibility
  (including the leak record); P(top-four seed) through `cfp.forecast.rank_noise.published_probability`.

Outcomes:

- `src/cfp/markets/outcomes.py`: the announced bracket from `data/cfp_brackets.csv`; the rules engine on
  the Selection Day release as a cross-check that never changes an outcome.
- `data/cfp_brackets.csv`: see "Data files".

Preregistration checks:

- `src/cfp/common/timestamp.py`: reads an RFC 3161 token offline (hash covered, time). It does not check
  the token's signature and says so. It lives in `cfp.common` because the markets package's guard test
  forbids the word "signature"; the guard is unchanged.
- `src/cfp/markets/prereg.py`: hash and token time before anything is scored; the appendix's contracts;
  each archived listing's rules text against the appendix; the reading in a book's own capture.

Settlement:

- `src/cfp/markets/settlement.py`: reads venue results from archived listings; compares with the
  announced bracket; a difference is reported and changes nothing.

Report and store reader:

- `src/cfp/markets/report.py`: builds the report document and its printed summary.
- `src/cfp/markets/archive.py`: finds archived listings in the store's fetch log, assembles the report,
  the coverage counts, and holds the one function that reaches a venue (`capture_settlements`).

Tests: `tests/unit/test_market_contest.py`, `test_contest_inputs.py`, `test_market_outcomes.py`,
`test_market_prereg.py`, `test_market_settlement.py`, `test_market_report.py`, `test_market_archive.py`.

Docs: `docs/DECISIONS.md`, `docs/DATA_GAPS.md`, `docs/PROGRESS.md` (appended), `docs/tracks/TRACK_D.md`,
this note, `docs/tracks/TRACK_D_SELECTION_DAY.md`. `.gitignore` gains `scratch/`.

## New commands

Counts at a cutoff; reads no probability of ours and computes no score:

    uv run cfp --lake ../data-contest/lake markets coverage --cutoff 2026-11-29T07:00:00+00:00

The contest report; refuses without the season's bracket rows, and reads "market contest not run" unless
the preregistration's and the clarifications note's hashes and token times check out. Not to be run on 2026 before the announcement:

    uv run cfp --lake <lake> markets contest --season 2026 --out <folder outside the store> \
        --as-of 2026-12-07T05:00:00+00:00

Kalshi's settled listings; the only contest command that reaches a venue; never yet run; refuses without
the flag:

    uv run cfp --lake <lake> markets settlement --john-said-run

## Data files

| File | Rows | Source | Verified by |
|---|---|---|---|
| `data/cfp_brackets.csv` | 2024 and 2025, twelve each | CFP season recap pages (collegefootballplayoff.com) and NCAA.com; first-public times are NCAA.com's publication stamps | Proposed by Track D with both addresses; approved by John, 27 Nov. The store's Selection Day release run through the rules gives the same twelve at the same seeds in both seasons. |

The 2026 rows are entered on 6 Dec from the CFP's own bracket release plus a second source, John approving.

## The boundary

- No predictor reads a market table, a futures price or a contract price. Outside `src/cfp/markets`, the
  only code that names `cfp.markets`, `market_quotes` or `market_catalogue` is `src/cfp/cli.py` (command
  wiring) and `src/cfp/store/schemas.py` (the table definitions). Checked by search on the rebased branch.
- Market code imports `cfp.common`, `cfp.store`, `cfp.ingest` (HTTP client, errors, release schedule),
  `cfp.rules.engine`, `cfp.release.history` (past champions, for the cross-check) and one function of
  `cfp.forecast.rank_noise` (`published_probability`). It writes nothing but market tables, raw payloads
  and a report outside the store.
- It places nothing, signs nothing and holds no account code; the existing guard test covers the package.
- The import contract forbids `cfp.forecast` from importing `cfp.markets`. Open Ranking, snapshot and rules
  are forbidden by the first contract. `cfp.release`, `cfp.scoring` and `cfp.gap` are not covered. A wider
  contract is proposed in the handoff file; Track D has not changed `pyproject.toml`.

## Running the 2024 and 2025 rehearsals

On a scratch copy of the store (never the real one), in replay mode. `R` is a scratch folder with a
clone of the lake, a copy of `data/` and an empty `frozen/`; `Y` is the season and `D` its Selection Day
(2024-12-08, 2025-12-07). The tree must be committed: the fits refuse an uncommitted one.

    uv run cfp --lake $R/lake --data $R/data calibrate freeze --season $Y --frozen $R/frozen
    uv run cfp --lake $R/lake --data $R/data forecast fit-noise --season $Y --frozen $R/frozen
    uv run cfp --lake $R/lake --data $R/data forecast fit-calibration --season $Y --frozen $R/frozen
    uv run cfp --lake $R/lake --data $R/data forecast draw --season $Y
    uv run cfp --lake $R/lake --data $R/data forecast issue --season $Y --issue sun0200 --reveal $D \
        --mode replay --no-proof --frozen $R/frozen
    uv run cfp --lake $R/lake --data $R/data forecast issue --season $Y --issue tminus60 --reveal $D \
        --mode replay --no-proof --frozen $R/frozen
    uv run cfp --lake $R/lake --data $R/data open-ranking build --season $Y --cutoff ${D}T07:00:00+00:00 \
        --mode replay --previous none --frozen $R/frozen
    uv run cfp --lake $R/lake --data $R/data open-ranking sensitivity --edition <edition id> --frozen $R/frozen
    uv run cfp --lake $R/lake --data $R/data score --release cfp-$Y-06 --mode replay
    uv run cfp --lake $R/lake --data $R/data gap --release cfp-$Y-06 --mode replay

There are no venue prices for 2024 or 2025, so the contest command has nothing to score there; it loads
the bracket, runs the rules cross-check and reports "no issue scored". The field forecast is compared with
the announced bracket by `scratch/rehearsal_score.py` (not committed; scratch is ignored).

## Open, not blocking the merge

- SPEC's traceability row for MK-01..03 (rows proposed in the handoff file).
- The issuer does not yet write `label_leak_source`.
- The settlement capture's payload shapes are unconfirmed (DATA_GAPS).
