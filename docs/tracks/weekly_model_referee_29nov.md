# Forecasting referee's report on the weekly-model draft at 330327e, 29 Nov 2026, as delivered

Findings fixed after this report are listed in WEEKLY_MODEL_NOTE_FOR_TRACK_A.md; the report itself is unchanged.

REFEREE REPORT: weekly model as a candidate beside the baseline (note section "Held-out result, as the rule is written (VT-14)")
Reviewed at `weekly-model-draft` 330327e against evidence on `track-b-replay` (tip 55a06a5). No replay, score or model comparison was rerun.

## Verdict: accurate with corrections

Every number in the section is supported by the recorded outputs; I recomputed them from the per-release cards in the JSON and reproduced the 221 / 175 count. The folds are chronological, and the seasons, metric, cutoffs, grid and form were committed before the nested run. "No — it cannot be applied" is the right answer under VT-14. The section still needs five corrections:

1. **The public label says "passes", which overstates.** Nothing passed VT-14. Replace `--label "passes under John's post-result ruling"` with: **"challenger, not promoted: VT-14 is not met (bubble Brier not measured); weekly rank score better on the 2017–2025 replay, test not blind; published beside the baseline under John's 28 Nov ruling"**. The note says the label is the referee's word for word; this is my wording.
2. **No interval is given.** Add: "90% interval over the nine seasons −0.002576 to −0.001266 (2,000 resamples, descriptive); sign test p = 0.039; leaving any one season out −0.001625 to −0.002251; better at each cutoff and in each vintage."
3. **The grid-edge finding is missing, though the comparison file requires it to be reported.** Add: "The fold-chosen penalty was 10, the top of the grid, in 9 of 18 fold-cutoffs (6 of 9 at the Sunday cutoff). The grid was not widened. The 2026 value of 9 was fitted on 2014–2025 and has no held-out score of its own; no claim is made for nine places as such."
4. **The "Rests on" line misleads.** Replace with: "Rests on nine held-out seasons (the unit of the interval) and 35 releases, each scored at two cutoffs that share nearly all inputs. Ranked teams that lost between lists: 221 team-releases at reveal −60 (216 at the Sunday cutoff), 175 (172) distinct team-seasons, 72 (70) programmes. The refitted temperature changes every team's probabilities in every release, so the difference does not rest on those teams alone; the split between order and temperature was not measured."
5. **"Choices made after looking, all of them" is not all of them.** Either drop "all of them" or add the items in answer 3.

Also add to "Does it pass?": "SPEC.md SC-06 allows a component only under VT-14 and has no sentence for a challenger; the publication rests on a ruling in DECISIONS.md that is not yet in SPEC.md."

## 1. Are the numbers supported?

Yes. Source: `reports/replay/weekly_penalty_nested_primary_27nov.json` (SHA-256 `d99ac4b2…0252`, matching `records_27nov.sha256`), code `8683be8`.

| Claim in the note | Recomputed from the cards (`ranks.weekly[1]` and `[2]`, `.seasons.<y>.cards[].score`) |
|---|---|
| Fitted on 2014 to y−1 | `trained_on` equals 2014..y−1 in all nine folds, both models; `replay.py` lines 144–148 pass only earlier seasons to `for_fold` and `fit` |
| 35 releases, 70 release-cutoffs | 70 cards, 35 distinct releases (four per season, three in 2020) |
| Baseline 0.010616 | 0.0106157 |
| Candidate 0.008693 | 0.0086927 |
| Difference −0.001923 | −0.0019230 |
| 8 of 9 seasons, 2019 worse by 0.000623 | 2019 +0.000623; the other eight −0.001412 to −0.004231 |

- **Same draws:** the seeds are identical card for card between the two models.
- **Interval:** recorded 90% −0.002576 to −0.001266. My own season bootstrap (20,000 resamples) gives −0.002582 to −0.001241, and 95% −0.002725 to −0.001095. A t statistic on the nine season differences is −4.5.
- **Other cuts:** 61 of 70 cards and 31 of 35 releases are better. The splits match the record: Sunday −0.001770, reveal −60 −0.002076, authentic −0.002067 (34), reconstructed −0.001787 (36).
- **Sensitivities:** without the AP votes −0.001939; with the 2026 settings −0.001922; both 8 of 9.
- **Comparison file:** `docs/comparisons/weekly_loss_penalty.md` hashes to `f14b3e30…1dc8` at `b75056c` and at the branch tip, so it was not edited after the run.

**The 221 / 175 count.** It is recorded nowhere in either branch; the note is its only source. I recounted it from the store copy (`../data-replay`, the `committee_releases` and `games` tables only; a count of losses, no model and no score):

| Scope | Team-releases | Distinct team-seasons | Programmes |
|---|---|---|---|
| Held out, reveal −60 | 221 | 175 | 72 |
| Held out, Sunday cutoff | 216 | 172 | 70 |

By season at reveal −60: 28, 28, 21, 15, 22, 34, 23, 25, 25. The all-season Sunday figure is 310, which matches the 25 Nov entry in DECISIONS.md. The counting script should be committed with its output.

**Is it a fair reading of "team-seasons it rests on"? Only partly.**
- It is the reveal −60 figure presented as if it covered both cutoffs.
- It implies the gain comes only from teams that lost. The candidate also swaps the temperature (for example 3.43 to 2.71 in the 2017 fold), which changes every team's probabilities.
- Exact slots are 10.56 against 10.64 and rank error 1.08 against 1.02, so the order of ranked teams barely moves. The gain shows in exits called (57 to 124 of 174), entrants called (37 to 77 of 174) and sharper probabilities.
- 221 events are not 221 independent observations. The honest unit is nine seasons; the next is 35 releases.

## 2. Is "no — it cannot be applied" right under VT-14?

Yes, and for a stronger reason than the note gives.

- VT-14 (`docs/SPEC.md` line 110) promotes a component only if the primary score improves and bubble Brier worsens by no more than 0.01.
- `promotion.decide` returned "promote False (bubble Brier was not measured for both, so the rule cannot be applied)" (`…primary_27nov.txt`, the `rule:` line).
- One could argue the clause is met trivially because the field never reads the model. That argument only holds while the model is not promoted.
- Once promoted, the bubble cohort would follow the weekly order (`_bubble_pairs`), and a coherent field forecast would use the same penalty. Neither has been built or scored.

So the clause is unmeasured for the thing VT-14 is about, and "cannot be applied" is correct.

Where the note's wording falls short:
- **Overstates:** the label "passes under John's post-result ruling". John's 28 Nov ruling 2 itself says the model "becomes the headline only after VT-14 is met in full", so VT-14 is not met. An edition reader sees only the word "passes". What it meets is the 28 Nov challenger rule, which was written after the result.
- **Understates:** it omits that the five replication checks fixed in advance all hold (`against_baseline.replicated: true`).
- **Incomplete:** no interval, no "not blind" in the pass line, no grid-edge finding, and the SPEC.md conflict is buried in "Left as is" item 6.

## 3. Is the list of choices made after looking complete?

No. The note covers the form and grid, the weekly-only scope, the treatment of clause 2 and the stricter calibration check. It omits the following.

- **The hypothesis itself.** "Nine" came from a fit on all of 2014–2025 on 25 Nov (DECISIONS.md line 536). Its held-out rank score was then seen three times before the nested run: 0.008808 on 25 Nov, 0.008817 on 26 Nov, 0.008833 on 27 Nov. The note mentions this once, in passing.
- **The grid ceiling binds.** `DROP_GRID` 0–10 was created on 25 Nov (`26e8bca`), after nine was known, and 9 of 18 fold-cutoffs sit on that ceiling. "Penalty chosen in each fold" is partly "penalty capped by a grid set after looking". 2019, the one losing season, used 10 at both cutoffs.
- **The selection criterion.** Likelihood rather than the rank score, per cutoff, tie to the larger value, with the temperature refit bundled in. These were the referee's changes on 27 Nov, after the looks.
- **The input store.** The AP votes outside the top 25 were loaded for 2014–2025 on 27 Nov, after a 2024 with-and-without look at both models (nine places: 0.007041 without, 0.007048 with). It is harmless (−0.001923 against −0.001939) but it was chosen after looking.
- **Fold settings p1 to p2.** Made after the p1 scores were seen. The values are identical, so there is no effect.
- **Common draws.** Introduced on 26 Nov after the first nine-against-five figures.
- **The read-rule fix after the result** (`12c8cab`, re-dated records and unknown vintage). The "confirming rerun, identical line for line" at `33151c0` has no output on file; it is asserted only. That is one more pass over 2017–2025.
- **Post-result variants.** The 2026-settings variant ran on 28 Nov. The no-others variant ran from a dirty tree (`code_hash` is `8683be8…-dirty`).
- **The 2026 values.** Computed after the result. The rule for them was fixed in advance, so this is fine, but it should be said.
- **The challenger rule and the label.** Both were written on 28 Nov, after the result.
- **The mapped P(top 25) column.** The decision to publish it and its check are post-result. The check is leave-one-season-out, not forward-chained, and has no interval.

On the note's own sentence, "the seasons, the metric and the cutoffs were fixed in writing before the nested run":
- It is supported by commit order: the file at 19:19:48, the code commit at 19:27:00, and the run's `as_of_utc` of 00:27:00.69 UTC (19:27:00 ET).
- The margin is seven minutes on local, unsigned timestamps.
- "Run once" cannot be verified from the records.

Not a concern: 2020 release 2 (both cutoffs) and release 3 (Sunday) were scored without open points because of the Arizona State ledger error (`problems` in the JSON). It hits both models equally, but the note does not disclose it.

## 4. Are the 2026 parameters fitted by the fixed rule on data that excludes 2026?

Yes.

- **Rule:** `refit._choose` takes the grid value with the highest likelihood per cutoff, tie to the larger, as the comparison file fixes.
- **Data:** `trained_on` is 2014–2025, 48 weekly releases per cutoff and 144 past issues. `weekly_refit` refuses any season at or after 2026.
- **Penalty:** I confirmed the argmax from the recorded curves. Sunday is 9 (−1913.68 against −1914.81 at 10); reveal −60 is 9 (−1713.69 against −1719.03).
- **Temperatures:** 2.142 and 1.803, fitted with that penalty.
- **Hashes:** all three proposal files match their `.sha256` files and chain through `penalty_sha256`. The p2 penalty and temperature files equal p1 apart from the code hash and read time.
- **Maps:** only P(top 25) is verified, at both cutoffs, with the penalty refitted per left-out season. Rank ≤ 4 and rank ≤ 12 fail and are left out by `_calibrate`.

What the edition's reader is not told and should be:

- **No held-out score for these values.** The 0.008693 belongs to a procedure that chose 10 in half the fold-cutoffs. The Sunday likelihood is flat between 9 and 10, a gap of 1.1 log units.
- **"9 places per loss" is not a nine-place fall.** `baseline2` adds 9 to the adjusted position and breaks ties by starting order, so a lone loser lands eight places lower. Half-steps equal the next whole value, and 0 equals 1. Baseline 2's "five" is four in the same way.
- **The live comparison is not like for like.** Live Baseline 2 uses the frozen temperatures 2.916 and 2.549 (`frozen/rank_noise_2026.c2.json`), fitted without the AP votes. The replay's baseline used temperatures fitted with them (2.725 and 2.465 for 2026). The challenger also uses a different seed (`rank-noise|<stem>|named-model`), whereas the replay used common draws. The live gap is therefore not a replication of the replay gap.
- **The temperature assumes the AP votes are present.** Without them the fit gives 2.374 and 1.895. If the votes are missing, the block is still built, with a temperature that is too tight.
- **The fitted configuration has not been rehearsed.** In Track B's rehearsal the votes were missing in 5 of 6 cutoffs and open points in all 6 (`reports/replay/weekly_model_tests_28nov.txt`).
- **The maps are fitted on all of 2014–2025.** The raw column is what the held-out rank score measured. Raw P(top 25) is materially overconfident: leave-one-season-out log loss is 0.0839 raw against 0.0703 mapped at the Sunday cutoff.
- **The edition block carries no score, interval or "not blind" statement.** It has only the label and `trained_on`.

## 5. Conditions

**Before it is published beside the baseline:**
1. Use the corrected label from the verdict. No bare "passes" in the edition or the page.
2. Put the SC-06 / VT-14 challenger sentence into SPEC.md first. DECISIONS.md itself says this is needed before publication, and under the project's rules the spec wins.
3. Apply the five corrections to the note. Put the held-out statement in the edition block or link it from there: score, interval, not blind, grid edge, clause 2 unmeasured.
4. The Actions rehearsal must show `ap_votes_outside_25_present: true` and open points present. If the votes are missing at a live cutoff, withhold the block or mark it as outside its fit; do not publish it as normal.
5. State in advance that 2026 has one weekly release left (1 Dec; 6 Dec is the final list, where the model does not apply). One release at two cutoffs decides nothing either way. No retrospective scoring of 2026 releases 1–4 may be presented as prospective.
6. State on the scorecard that the baseline's live temperature and the seed differ from the replay comparison.
7. Say that "9" means adjusted position plus nine.
8. Publish the mapped column only with the words "checked leave-one-season-out, not forward-chained; the held-out rank score is of the raw column". Otherwise publish raw.
9. Keep the order of no further looks at 2017–2025. Commit the counting script and its output.

**Before it could ever be the headline:**
1. VT-14 clause 2 measured on a forecast with the component in it, with the bubble cohort rule fixed in SPEC.md. That means the title-week field replay under its own file fixed in advance.
2. Fresh evidence. 2017–2025 is spent for this candidate: seen at least five times, not blind, with the ceiling binding. That needs a full prospective season of weekly releases (2027), parameters frozen before it and a pass criterion written before it. VT-14's "one live season is a pilot" applies; one release in 2026 is not a season.
3. The grid-edge question settled in a new comparison file written before any run, labelled as a further look at already-seen seasons.
4. An order-against-temperature decomposition, specified in advance.
5. Everything that reads `LOSS_STEP` refitted and reviewed, and the baseline's temperature store question settled.
6. SPEC.md amended.

## What I did not check

- I did not rerun the replay. The cards in the JSON are taken as the true output of `8683be8`; I verified arithmetic and consistency only.
- "Run once", the unrecorded confirming rerun, and what was dirty in the no-others run.
- The leakage audit's findings, the store manifest (227 files), and the authenticity or timing of the AP, ESPN and committee data.
- The calibration maps' values, the reliability tables, and the rank-noise and ledger numerics.
- The test suite (not run), the issue workflow on Actions, and the byte-identity of editions with the setting on and off.
- The title-week comparison and the derived stores.
- Anything in `frozen/` beyond `rank_noise_2026.c2.json`; `.env` was not read.
- My loss count read the store copy's games and committee lists for 2014–2025. It is a count, not a score, but it is a read of those seasons and the owner should know it happened.

Files (absolute):
- /Users/johntaylor/Desktop/CFBTracks/replay/docs/tracks/WEEKLY_MODEL_NOTE_FOR_TRACK_A.md
- /Users/johntaylor/Desktop/CFBTracks/replay/proposals/weekly_penalty_2026.p2.json
- /Users/johntaylor/Desktop/CFBTracks/replay/proposals/rank_noise_2026.weekly_penalty.p2.json
- /Users/johntaylor/Desktop/CFBTracks/replay/proposals/calibration_2026.weekly_penalty.p2.json
- /Users/johntaylor/Desktop/CFBTracks/replay/frozen/rank_noise_2026.c2.json
- /Users/johntaylor/Desktop/CFBTracks/replay/src/cfp/forecast/weekly_model.py
- /Users/johntaylor/Desktop/CFBTracks/replay/src/cfp/forecast/baselines.py
- /Users/johntaylor/Desktop/CFBTracks/replay/src/cfp/release/issue.py
- /Users/johntaylor/Desktop/CFBTracks/replay/data/cfp_reveals.csv
- On `track-b-replay` (read with `git show`): docs/SPEC.md, docs/DECISIONS.md, docs/comparisons/weekly_loss_penalty.md, reports/replay/weekly_penalty_nested_primary_27nov.json and .txt, reports/replay/weekly_penalty_nested_no_others_27nov.json, reports/replay/weekly_penalty_nested_2026settings_28nov.json, reports/replay/weekly_penalty_2026_p2_28nov.txt, reports/replay/weekly_model_tests_28nov.txt, reports/replay/leakage_audit_27nov.md, reports/replay/referee_verdict_weekly_penalty_28nov.md, src/cfp/scoring/replay.py, src/cfp/scoring/refit.py, src/cfp/forecast/promotion.py
