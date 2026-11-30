# Weekly-model draft: note for the issue track (Track A)

From Track B, 29 Nov 2026. Branch `weekly-model-draft`, rebased on main at `6bd21d0`. Track A reviews and
merges; Track B does not. **Gates (John, 30 Nov): merged and rehearsed on Actions by 10:00 ET Tuesday
1 Dec; the adopt command run by 12:00 ET Tuesday.** Otherwise Issue 2 goes out exactly as Issue 1 did, and
nothing here is needed. The branch is on origin; `ci.yml` runs on pull requests and pushes to main only,
so CI has not run on it. Track B has not opened a pull request.

## What it is

A weekly forecast model published beside the unchanged baseline, behind a setting that is off by default.
The model is Baseline 2's starting order and losses with a fitted number of places per loss (9 at both
cutoffs for 2026) and its own rank-noise temperatures. It is a **candidate, not the headline**. This is
publication beside the baseline, not promotion.

## The setting

- **Name:** the file `frozen/weekly_model_<season>.json` with `frozen/weekly_model_<season>.sha256`.
- **Where it is read:** `_forecast_issue` in `src/cfp/cli.py` calls
  `cfp.forecast.weekly_model.load_weekly_model(args.frozen, args.season)` and passes the result to
  `build_issue(weekly_model=...)`. No other code reads it.
- **Off (default):** no file. The edition is byte for byte what main writes.
- **On:** the file is present and matches its hash. Every weekly issue of the season carries the block.
- **Damaged file:** the command prints `WARNING: the named weekly model is left out: ...` and the issue
  goes out as with the setting off. A fault while the block is built gives `applies: false` with the error;
  the rest of the edition is unchanged.

## Turning it on

From a clean, committed tree (the command refuses otherwise), once:

```
uv run cfp forecast adopt-weekly-model --season 2026 \
  --name "Weekly challenger: fitted loss penalty" \
  --version "wlp-2026-p2" \
  --label "challenger, not promoted: VT-14 is not met (bubble Brier not measured); weekly rank score better on the 2017–2025 replay, test not blind; published beside the baseline under John's 28 Nov ruling" \
  --penalty proposals/weekly_penalty_2026.p2.json \
  --rank-noise proposals/rank_noise_2026.weekly_penalty.p2.json \
  --calibration proposals/calibration_2026.weekly_penalty.p2.json
```

It writes the two files in `frozen/` (write-once, both or neither), checks the three proposal files against
their recorded hashes and against each other, and prints the penalty and temperature per cutoff and the
file's SHA-256. Commit the two files.

The file is dated. It records the fit's code hash and store-read time and the moment of adoption
(`adopted_utc`, the clock when the command runs). Adoption is refused if any proposal was fitted on the
season itself or later, or if the three are not from one fit. **A live issue whose cutoff is earlier than
`adopted_utc` leaves the model out** (`applies: false`, with the reason): parameters written after a
cutoff cannot be that issue's forecast. So for Issue 2 (cutoff Tue 1 Dec 18:00 ET) the command must run
before that cutoff. A replay issue builds the block and marks it `adopted_after_cutoff: true`. Leave `--calibration` out to publish the model's P(top 25) raw.
The name, the version and the label are John's rulings of 30 Nov: the referee's 29 Nov label stands,
word for word. It replaces the 28 Nov label "passes under John's post-result ruling", which the referee now says
overstates: nothing passed VT-14. The name must not start with "baseline".

**Turning it off:** the files are write-once, so do not delete them by hand on a published tree; before
any issue has carried the block, revert the commit that added them. `cfp forecast issue` then builds as on
main. After an issue has carried it, turning it off is a decision for John.

## Rehearsing on Actions

This repository's `.github/workflows` holds only `ci.yml`; Track B cannot see or touch the issue workflow.
What the rehearsal should show, with the two files committed on the rehearsal branch:

1. `scripts/issue.sh` unchanged (it already runs `cfp ingest ap-others --season 2026 --current`).
2. The issue's `edition.json` has `forecasts.named_model` with `applies: true`, `role`,
   `model_version`, `label`, `params_sha256` equal to the hash file, and `ap_votes_outside_25_present`.
3. `inputs` has one more line, `weekly-model:<sha256>`.
4. Removing `forecasts.named_model` and that input line from the document gives exactly the document
   built without the files (the test `test_the_named_model_is_published_beside_an_unchanged_baseline_2`
   does this).
5. `cfp score` on a replayed reveal prints a `challenger` line under the two baselines.

**Track B's rehearsal of the fitted configuration (30 Nov, this branch's source, replay mode, its store
copy, the repository's own 2026 settings, rank noise and maps, the model adopted into a scratch folder
with the name, version and label above):** at 2026 release 4, reveal −60 (cutoff 2026-11-24T23:30Z), the
AP votes and open points are both present; the block applies with 9 places per loss, tau 1.803, P(top 25)
mapped and no caution line; the rest of the edition is byte-identical to the edition without the model;
the challenger's top 25 differs from Baseline 2's in 18 places. At the five earlier cutoffs the copy has no
AP votes outside the top 25 as of the cutoff and the block carries the caution line. Full output:
`~/Desktop/CFBTracks/handoff/weekly_model_rehearsal_fitted_30nov.md`. No field section was built at any
rehearsed cutoff, and it is not an Actions run.

## What the edition looks like

| State | `forecasts.named_model` | Everything else |
|---|---|---|
| Setting off | absent | byte-identical to main |
| On, weekly release | `applies: true`; `name`, `model_version`, `role: "candidate, not the headline"`, `label`, `params_sha256`, `sources`, `trained_on`, `places_per_loss`, `tau`, `paths`, `seed`, `top25`, `rows`, `calibration` | identical, plus the one `inputs` line |
| On, weekly, AP votes outside the top 25 missing | as above, plus `caution: "outside its fit: ..."` and `ap_votes_outside_25_present: false` | identical, plus the one `inputs` line |
| On, live, adopted after the cutoff | `applies: false` with the reason; no forecast | identical, plus the one `inputs` line |
| On, opening or final release | `applies: false` with the reason; no forecast, no rows | identical, plus the one `inputs` line |
| On, fault in the block | `applies: false`, `error`, `role`, `params_sha256` | identical, plus the one `inputs` line |

`headline_forecast` stays `baseline2`. Baseline 2's rows, order, probabilities, calibrated column, the
bubble cohort and pairs, the field section and the Committee Gap do not read the model.

## Files touched

| File | Change |
|---|---|
| `src/cfp/forecast/weekly_model.py` | new: the parameter document, its writer and loader |
| `src/cfp/forecast/baselines.py` | `baseline2(..., step=LOSS_STEP)`; default unchanged |
| `src/cfp/release/issue.py` | `build_issue(weekly_model=None)`; the block; one `inputs` line when set |
| `src/cfp/scoring/scorecard.py` | a `challenger` card when the edition carries the block |
| `src/cfp/release/forecast_page.py` | new: an HTML section with the challenger's column; nothing calls it |
| `src/cfp/cli.py` | `forecast adopt-weekly-model`; the load in `forecast issue`; the challenger line in `score` |
| `tests/unit/test_weekly_model.py`, `tests/unit/test_challenger.py` | new: 43 tests |
| `docs/tracks/weekly_model_leakage_audit_29nov.md`, `weekly_model_referee_29nov.md` | the two reviews, as delivered |
| `docs/DECISIONS.md`, `docs/PROGRESS.md` | one entry each |
| `tests/fixtures/weekly_model/` | three made-up proposal files and their hashes, for the tests |
| `proposals/*2026*.p2.*` | the 2026 penalty, temperatures and maps, with hashes (six files) |
| this note | |

Not touched: `frozen/`, `lake/`, the release steps, `scripts/`, the formula-hashed files, `docs/SPEC.md`.

## Inputs and time

- The block is built from the starting order and losses already computed for Baseline 2. It makes no store
  read of its own: `test_the_model_reads_nothing_the_baseline_does_not` compares every call to
  `Lake.as_of`, `scan`, `get_raw` and `open_ranking_view` with the model on and off, in live and replay
  mode. So the store's cutoff rule (`first_public_time`, and `ingest_time` in live
  mode) covers it unchanged.
- No market table, futures price or contract price is read. Game betting lines are not read by the block.
- The one live input it leans on is the AP votes outside the top 25, which the issue script already
  ingests. If they are missing the block says `ap_votes_outside_25_present: false` and is still built; the
  temperatures were fitted with those votes present.

## Leakage audit of this change (29 Nov, at `330327e`)

The auditor's report, as delivered, is `docs/tracks/weekly_model_leakage_audit_29nov.md`. John receives it
himself.

**Verdict:** no time travel; no market, futures, price or betting-line read; no change to the baselines,
field, bubble, headline or Committee Gap. Setting-off editions were byte-identical to main in all 11 cases
the auditor built, and with the setting on, removing the block and its one input line gave the off
edition's bytes in all 33. The auditor refitted the 2026 files from 2014–2025 data and got the same
numbers. No High finding.

| Finding | State |
|---|---|
| M1. The parameter file was undated; adoption accepted a fit that saw the target season | **Fixed with tests seen failing first:** adoption refuses such a fit; the file records fit and adoption times; a live issue with an earlier cutoff leaves the model out |
| M2. Several tests did not test what their names claimed | **Fixed:** on/off comparisons are now of bytes, not dicts; the read spy covers `scan`, `get_raw` and `open_ranking_view` in both modes; two misnamed tests were rewritten to say what they check |
| M3. The fit cannot be re-made from this branch; the file named the adopting commit only; the three proposals' provenance was not compared | **Partly fixed:** the file keeps the fit's code hash and store-read time, and the three proposals must share seasons, code hash and read time. **Open:** the fitting code and the fold settings file (`94d0f0cd…`) live only on `track-b-replay`; they arrive with the replay track's own merge |
| M4. SPEC.md has no sentence for a candidate beside the baseline (SC-06, VT-14) | **Open, yours and John's.** John ruled on 28 Nov; the text is not in SPEC.md |
| L1. A non-finite number in a hand-made file lost the whole issue | **Fixed:** the loader refuses it; the issue goes out without the model |
| L2. The scorecard said "the fitted model was not issued" beside a scored challenger | **Fixed:** it now says a challenger was issued beside the baselines |
| L3. `cfp score` does not drop a release of unknown vintage (already so on main) | **Open, yours.** In `to_track_a.md` |
| L4. The "forecasts never import market code" contract covers `cfp.forecast` only, not `cfp.release.issue` where the block is built | **Open, yours.** In `to_track_a.md`. No market import exists today |
| L5. No test ran the real 2026 files; no CLI test sees an applied block | **Half fixed:** `test_the_2026_proposal_files_make_a_model_that_applies`. The CLI test still sees `applies: false`, because its test world's release is the final one |

Not checked by the auditor: the Actions workflow, the frozen folder, open points with real settings in
on/off builds, the Committee Gap end to end, and the held-out numbers (the referee checked those).

## Held-out result, as the rule is written (VT-14)

Reviewed by the forecasting referee on 29 Nov ("accurate with corrections"; the corrections are in this
text). Source: `reports/replay/weekly_penalty_nested_primary_27nov.json` on `track-b-replay`.

- **Fitted on:** for each held-out season y, the weekly releases of 2014 to y−1 only.
- **Held out:** 2017 to 2025, nine seasons, 35 weekly releases at two cutoffs (70 release-cutoffs).
- **Metric (clause 1):** the weekly rank score, lower is better.
- **Baseline (five places):** 0.010616. **Candidate (penalty chosen in each fold):** 0.008693.
  **Difference:** −0.001923. Better in 8 of 9 seasons (2019 worse by 0.000623).
- 90% interval over the nine seasons −0.002576 to −0.001266 (2,000 resamples, descriptive); sign test
  p = 0.039; leaving any one season out −0.001625 to −0.002251; better at each cutoff and in each vintage.
  The five replication checks fixed in advance all hold.
- **Grid edge:** the fold-chosen penalty was 10, the top of the grid, in 9 of 18 fold-cutoffs (6 of 9 at
  the Sunday cutoff). The grid was not widened. The 2026 value of 9 was fitted on 2014–2025 and has no
  held-out score of its own; no claim is made for nine places as such.
- **Rests on** nine held-out seasons (the unit of the interval) and 35 releases, each scored at two
  cutoffs that share nearly all inputs. Ranked teams that lost between lists: 221 team-releases at
  reveal −60 (216 at the Sunday cutoff), 175 (172) distinct team-seasons, 72 (70) programmes. The
  refitted temperature changes every team's probabilities in every release, so the difference does not
  rest on those teams alone; the split between order and temperature was not measured.
- 2020 release 2 (both cutoffs) and release 3 (Sunday) were scored without open points because of a
  ledger error for one team; it hits both models equally.
- **Clause 2 (bubble Brier no more than 0.01 worse): not measured.** No field forecast was built with the
  candidate. It is unchanged only because nothing in the field or the bubble reads the model, and that
  holds only while the model is not promoted.
- **Does it pass?** Under VT-14 exactly as written: **no — it cannot be applied**, because clause 2 was
  not measured. The test was not blind. Clause 1 is better, and John ruled on 27 and 28 Nov that a
  weekly-only model may be published beside the baseline as a challenger; that is why it is a candidate
  and not the headline. SPEC.md SC-06 allows a component only under VT-14 and has no sentence for a
  challenger; the publication rests on a ruling in DECISIONS.md that is not yet in SPEC.md.

**Choices made after looking** (the referee's list; the seasons, the metric, the cutoffs, the grid and the
form were committed in `docs/comparisons/weekly_loss_penalty.md` seven minutes before the nested run, on
local, unsigned timestamps; "run once" cannot be verified from the records):

- The hypothesis itself: "nine" came from a fit on all of 2014–2025 on 25 Nov, and its held-out rank
  score was seen three times before the nested run (0.008808, 0.008817, 0.008833).
- The grid 0–10 was created on 25 Nov, after nine was known, and its ceiling binds in half the
  fold-cutoffs. 2019, the one losing season, used 10 at both cutoffs.
- The selection criterion (likelihood, per cutoff, a tie to the larger value, temperature refitted with
  it): the referee's changes of 27 Nov, after the looks.
- The AP votes outside the top 25 were loaded for 2014–2025 on 27 Nov, after a 2024 with-and-without
  look (difference without them −0.001939).
- Fold settings p1 to p2, after p1 scores were seen (values identical). Common draws, from 26 Nov.
- The read-rule fix after the result (re-dated records, unknown vintage). The confirming rerun of 28 Nov
  was not saved. It was run again on 30 Nov on John's order and saved: identical to the 27 Nov record
  apart from the run time and code hash (`reports/replay/weekly_penalty_nested_confirm_30nov.txt` on
  `track-b-replay`). Two more passes over 2017–2025.
- The 2026-settings variant ran on 28 Nov; the no-others variant ran from a tree with uncommitted files.
- The 2026 values were computed after the result, by the rule fixed before it.
- The scope "weekly only", the treatment of clause 2, the challenger rule and the label: all ruled or
  written after the weekly result.
- The mapped P(top 25) column and its stricter check: after the result; leave-one-season-out, not
  forward-chained.

## What a reader of the block is not told, and should be

- **No held-out score belongs to these values.** 0.008693 is the score of a procedure that chose 10 in
  half the fold-cutoffs. The Sunday likelihood is flat between 9 and 10.
- **"9 places per loss" is adjusted position plus nine**, with ties broken by starting order: a lone
  loser lands eight places lower. Baseline 2's "five" is four in the same way.
- **The live comparison is not like for like with the replay.** Live Baseline 2 uses the frozen
  temperatures (2.916 and 2.549), fitted without the AP votes; the replay's baseline used temperatures
  fitted with them. The candidate also draws with its own seed; the replay used common draws.
- **The temperatures assume the AP votes outside the top 25 are present.** Without them the fit gives
  2.374 and 1.895, so a block built without the votes is too tight. In Track B's rehearsal the votes
  were missing at 5 of 6 cutoffs and open points at all 6. On 30 Nov the fitted configuration was
  rehearsed once with both present (release 4, reveal −60; see "Rehearsing on Actions"). The Actions
  rehearsal must show `ap_votes_outside_25_present: true` and open points present.
- **The maps are fitted on all of 2014–2025** and checked leave-one-season-out, not forward-chained; the
  held-out rank score is of the raw column. Only P(top 25) is mapped; rank ≤ 4 and rank ≤ 12 failed
  their check and are left raw.
- **2026 has one weekly release left** (1 Dec; 6 Dec is the final list, where the model does not apply).
  One release at two cutoffs decides nothing either way. Scores of 2026 releases 1 to 4 made afterwards
  are not prospective.

## The referee's conditions before it is published beside the baseline

1. The corrected label; no bare "passes" in the edition or on a page.
2. The SC-06 / VT-14 challenger sentence in SPEC.md first (Track A's file; John's ruling of 28 Nov).
3. The corrections above (done in this note).
4. The rehearsal shows the AP votes and open points present. If the votes are missing at a live cutoff,
   the block is marked as outside its fit (done: the `caution` line) or withheld.
5. to 8. The statements in the section above, on the scorecard or the page where the candidate is shown.
9. No further looks at 2017–2025 for this candidate.

Before it could be the headline, the referee requires: clause 2 measured on a forecast with the component
in it; fresh evidence (a full prospective season, parameters frozen before it); the grid-edge question in
its own file before any run; an order-against-temperature decomposition specified in advance; everything
that reads the five-place constant refitted; SPEC.md amended.

## Left as is

1. The post text and the issue command's printed summary do not mention the candidate (release path).
2. With no rank-noise file the model still publishes probabilities while Baseline 2 has none.
3. The edition's schema number stays 4 with the optional key.
4. The label and version are free text.
5. The public page for a forecast issue does not exist; `forecast_section` is ready for one.
6. SPEC.md has no sentence yet for a candidate beside the baseline (SC-06, VT-14) or for the re-dated
   read rule (DS-03, replay branch only). John ruled on both on 28 Nov; the text is in
   `docs/DECISIONS.md` on `track-b-replay` for you to carry into SPEC.md.
