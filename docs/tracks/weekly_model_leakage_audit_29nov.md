# Leakage auditor's report on the weekly-model draft at 330327e, 29 Nov 2026, as delivered

Findings fixed after this report are listed in WEEKLY_MODEL_NOTE_FOR_TRACK_A.md; the report itself is unchanged.

## Verdict

No time travel, no market, futures, price or betting-line read, and no change to the baselines, field, bubble, headline or Committee Gap was found in commit 330327e. Setting-off editions are byte-identical to main in all 11 cases I built.
The one unguarded input is the parameter file itself: it is undated, and adoption accepts proposals trained on the target season or later. The real 2026 p2 files are clean — I refitted them and got the same numbers from 2014–2025 data only.

Audited: `git diff main..weekly-model-draft` at 330327e in `/Users/johntaylor/Desktop/CFBTracks/replay`. The permitted test files ran: `60 passed in 40.98s`.

One thing changed under me: at 21:16 ET on 29 Nov `docs/tracks/WEEKLY_MODEL_NOTE_FOR_TRACK_A.md` became modified in the working tree (83 insertions, 12 deletions, including a new `--label` text). I did not touch it; someone else is editing this worktree. Everything below is about the committed 330327e.

## Inputs traced

The block is built by `_named_model` (`src/cfp/release/issue.py:248-305`), called at `:522-536`. It takes only values already computed for Baseline 2, plus the model object.

| Input | Where it comes from | Live mode | Replay mode | Verdict |
|---|---|---|---|---|
| `start` (starting order) | `initial_order` at `issue.py:461`, from teams, membership, eligibility, prior committee release, AP poll incl. votes outside 25, open points, draw, designation | Store reads at `issue.py:369` need `first_public_time <= cutoff` and `ingest_time <= cutoff` | `first_public_time <= cutoff` only | Clean; same object Baseline 2 uses |
| `losses` | `losses_since` at `issue.py:452/455`, from the same games read | Same | Same | Clean |
| `names`, `votes_missing`, `stem`, `season`, `issue`, release kind | Same reads, the schedule and arguments | n/a | n/a | Clean |
| Extra store reads by the block | None. `_named_model` has no lake handle | n/a | n/a | Clean |
| Sampling seed | `sha256("rank-noise\|{stem}\|named-model")`, `issue.py:279`, recorded in the block | n/a | n/a | Clean, deterministic |
| Parameter file `weekly_model_<season>.json` | `load_weekly_model`, `src/cfp/forecast/weekly_model.py:187-224`, called at `src/cfp/cli.py:690-696` | No time gate. Only season and hash are checked | Same | Not guarded (M1). Actual p2 content is clean |
| Proposal `weekly_penalty_2026.p2.json` | `model_document`, `weekly_model.py:83-148` | `trained_on` 2014–2025, `store_read_as_of` 2026-11-28T03:04:26Z, `code_hash` d109629 | Same | Clean, reproduced |
| Proposal `rank_noise_2026.weekly_penalty.p2.json` | Same | Same fields; 48 weekly releases per cutoff, 1200 picks | Same | Clean, reproduced |
| Proposal `calibration_2026.weekly_penalty.p2.json` | Same | Same fields; only `top25` passes its check at both cutoffs | Same | Clean, reproduced |
| Scorecard challenger card | `_challenger`, `src/cfp/scoring/scorecard.py:83-121` | Edition block, `actual` and `prior` only, the same lists the baselines are scored on; scoring is refused before the reveal | Same | Clean |
| `forecast_page.forecast_section` | Edition document only; nothing calls it | n/a | n/a | Clean |

I ran eight post-cutoff probes on the block in both modes:
- **Unmoved in both modes:** a game public 1 s after the cutoff, the next AP poll, a correction to the prior release public after the cutoff, the target release sitting in the store, and a betting line.
- **Unmoved in live, moved in replay:** a game or an AP-others row public before but ingested after the cutoff. That is the DS-03 rule for replay, not a fault.
- **Moved in both:** a row public and ingested exactly at the cutoff, because `<=` is inclusive.

**What the 2026 fit contains.** I extracted commit d109629 (on `track-b-replay` only) and ran its `forecast propose-weekly-penalty --season 2026 --folds proposals/open_ranking_folds.p2.json --report` against `../data-replay/lake`.
- It reproduced the files: 144 past issues, penalty 9 at both cutoffs, tau 2.142 and 1.803, log likelihood −1913.7 and −1713.7, and the same five 2020 ledger notes.
- Seasons are `range(2014, 2026)`, and `weekly_refit` refuses any example from 2026 or later. The count 144 is 72 releases × 2 cutoffs for 2014–2025; the four 2026 releases in the store are not in it.
- The store copy has no unknown-vintage row in any table, so the scored-mode drop had nothing to drop.
- Every row was ingested by 2026-11-28 00:14Z, so nothing after the Tue 1 Dec 18:00 ET cutoff can be in the fit.
- Past game results count as public at kickoff + 270 min (30,945 of 30,984 reconstructed finals; none earlier). Committee releases are public at reveal exactly.
- Past AP votes outside 25 are `reconstructed`, read from ESPN's core feed on 28 Nov 2026 and stamped with the stored poll's public time.

**Remarks.** No path of the change reads `chair_remarks`; the next-issue rule is not exercised.

## Findings

### High
None found.

### Medium

**M1. The parameter file is undated, and adoption does not refuse a fit that saw the target season.**
- `model_document` copies `trained_on` without checking it (`weekly_model.py:139`) and drops the proposals' `store_read_as_of` and `code_hash`.
- The loader checks only that `trained_on` is a list (`:211`); `build_issue` checks only the season (`issue.py:348-349`).
- Demonstrated: proposals with `trained_on` ending `[..., 2026, 2027]` and `store_read_as_of` 5 Dec 2026 were adopted for 2026. The block came out `applies: true` in an edition marked `prospective_eligible: true`.
- Concrete scenario this week: the Sunday cutoff for the 1 Dec release was 29 Nov 02:00 ET, and 330327e was committed 29 Nov 21:08 ET. Any `sun0200` edition or revision built from now would carry a model whose code and parameters postdate its cutoff and still be marked eligible. I built a live `sun0200` edition 63.5 hours after its cutoff with a file written that minute; it was accepted and marked eligible (in that test world the release is the final one, so the block itself read `applies: false`).
- SC-06 says "Each feature is dated".
- Proposed failing tests:
  - `test_adoption_refuses_a_fit_that_saw_the_season`: `model_document(2026, ...)` with any `trained_on >= 2026` in any of the three proposals raises `WeeklyModelError`.
  - `test_the_model_file_records_when_it_was_fitted_and_adopted`: the document carries the latest `store_read_as_of` and an adoption time.
  - `test_a_model_adopted_after_the_cutoff_is_left_out`: `build_issue` with such a model gives `applies: false` with the reason, in live mode.

**M2. Several tests do not test what their names claim.** Details under "Tests" below.

**M3. The fit cannot be re-made from the merged tree, and the file's `code_hash` names the wrong commit.**
- The fitting code (`scoring/refit.py`, `open_ranking/folds.py`, the changed `store/asof.py`, `release/history.py`, `scoring/replay.py`) and `proposals/open_ranking_folds.p2.json` exist only on `track-b-replay`. The three proposals cite that folds file by hash 94d0f0cd…; it is not in this branch.
- `adopt-weekly-model` stamps the adopting commit as `code_hash` (`cli.py:564-589`). The fit's d109629 survives only inside the embedded calibration document, and not at all if `--calibration` is left out.
- The temperatures' and maps' own `trained_on` are not compared with the penalty's. Demonstrated: temperatures with `trained_on [2014, 2026]` were accepted while the document recorded the penalty's 2014–2020.
- Proposed failing tests: `test_the_three_proposals_must_share_trained_on_code_hash_and_store_read`, and `test_the_model_document_keeps_the_fit_code_hash`.

**M4. Spec conflict to rule on, not improvised here.**
- SC-06: "A component is added only under VT-14." The note in this change says VT-14 as written is not met, because clause 2 was not measured.
- SPEC.md has no text for a candidate beside the baseline. The rulings cited are in `docs/DECISIONS.md` on `track-b-replay`; this branch has only the line at `docs/DECISIONS.md:1077` saying a draft arrives.
- The commit adds no DECISIONS or PROGRESS entry.

### Low

**L1. A non-finite number in a hash-valid file loses the whole issue.**
- The loader accepts `penalty: Infinity` (`weekly_model.py:206`; `inf < 0` is false). The block is built, then `canonical(doc)` at `issue.py:668` raises outside the guard at `:233-245`.
- Demonstrated: `ValueError: Out of range float values are not JSON compliant`.
- The `cfp` writer cannot produce such a file (`allow_nan=False`, `weekly_model.py:163`), so this needs a hand-made file.
- Proposed failing test: `load_weekly_model` refuses a non-finite penalty or tau.

**L2. The scorecard contradicts itself with the model on.**
- `fitted_model: "not issued"` (`scorecard.py:586`) and the note "The fitted model was not issued this season" (`:38`) are still written when an edition carries a challenger card.
- Proposed failing test: a scorecard with a scored challenger does not say so.

**L3. Scoring does not drop unknown vintage (on main already; the new card inherits it).**
- `build_scorecard` reads the release in `live` or `replay` mode, never `scored` (`scorecard.py:496`).
- Demonstrated: a reveal stored with `vintage="unknown"` was scored, `cfp score` exit 0, edition `prospective: true`.
- Proposed failing test: `test_score_refuses_or_flags_an_unknown_vintage_release` (DS-02).

**L4. The import contract does not cover where the block is built.** "Forecasts never import market code" has `cfp.forecast` as its only source module (`pyproject.toml:114-118`); the block is built in `cfp.release.issue`. No market import exists today.

**L5. No test runs the real p2 files, and no CLI test sees an applied block.** In the CLI test world the release is the final one, so the block is `applies: false`.

## Answers to the five questions

1. **Inputs:** as tabled. The only input with no time guard is the parameter file (M1).
2. **Market, futures, price, line reads:** none on any path of the change. `weekly_model.py` imports hashing, `Calibration` and `ISSUES` only. The one `lines` read in `build_issue` is the existing field section (`issue.py:544`), unchanged. The training path builds issues without `pairing_files`, so it read no lines either.
3. **Can the rest of the edition differ:** no.
   - Setting off: 11 builds gave the same SHA-256 from this branch and from main's source. They covered weekly, opening and final releases, both cutoffs, live, replay and dry run, with and without noise and calibration, no AP others, and a built field section on weekly and final. The three hashes pinned in the test are correct.
   - Setting on: with the fixture model, the real p2 model and a broken model, removing `forecasts.named_model` and the one `weekly-model:` line gave bytes equal to the off edition in all 33 comparisons.
   - The Committee Gap reads Baseline 2's rows only (`src/cfp/gap/report.py:203`); read, not run.
4. **Scorecard:** the baselines' cards were byte-equal with and without the block over 200 random reveal lists, and end to end through `cfp score`. Eight malformed blocks were all reported "not scored" without costing the baselines. See L2 and L3.
5. **Tests:** below.

## Tests that are vacuous or would pass under a violation

- `test_the_model_reads_nothing_the_baseline_does_not` (`tests/unit/test_weekly_model.py:476`) spies `Lake.as_of` only. I patched the block in memory to scan `market_quotes`, `lines`, `chair_remarks` and `committee_releases` unfiltered through `Lake.scan`; the test passed. It runs in live mode only and cannot see the parameter file.
- `test_the_named_model_is_published_beside_an_unchanged_baseline_2` (`:109`, `assert rest == off` at `:120`) and `test_a_fault_in_the_model_never_costs_the_issue` (`:276`, `:294`) compare dicts, not bytes. I patched Baseline 2's `adjusted` from `8` to `8.0` only when the model is on; both passed while the baseline's bytes and hash changed.
- `test_past_examples_and_the_scorecard_inputs_read_baseline_2_not_the_model` (`:366`) never calls `past_examples` or the scorecard. It checks a constant and that two lists differ.
- `test_the_field_forecast_does_not_read_the_model` (`:181`): in its weekly case the field is not built (`FieldError: no temperature for baseline2, sun0200, final_two_back`), so it compares `None` with `None`. The last assertion (`:199`) accepts an error as success. Its final-release case does build the field, but the model does not apply there. The real cover is `test_the_field_is_the_same_with_the_model_applied` (`:345`).
- `test_with_no_weekly_model_the_edition_is_byte_identical_to_main` (`:98`) is sound but narrow: three pins, none with a field section, the hour-before cutoff, replay or opening.
- No test covers M1, M3, L1 or L2.

## Not checked

- `uv run lint-imports`, `ruff`, `mypy` and the full test suite.
- The frozen-parameters folder and `.env`: not read.
- Open points with real settings in on/off builds. The test worlds have no settings file; by code the block cannot reach that path.
- The held-out numbers in the note (0.010616 against 0.008693, 8 of 9 seasons) and the referee reports: not re-run.
- Whether `../data-replay/lake` matches the 27 Nov manifest. The refit reproducing the files is the evidence it was the store used.
- Whether the fold Open Ranking settings respect the boundary. They are outside this change.
- The Actions workflow, `scripts/issue.sh` beyond a grep, and the Committee Gap end to end.
- The uncommitted edit to the note.

Scripts and outputs are in `/private/tmp/claude-501/-Users-johntaylor-Desktop-CFBTracks-replay/db2cd990-43e8-48c6-a703-65dfd5cb0510/scratchpad/audit_draft/` (`break1.py` to `break4.py`, `refit_report.txt`).
