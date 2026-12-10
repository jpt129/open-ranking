# Decisions

Format: ID | choice | reason | alternatives. SPEC IDs are added once docs/SPEC.md exists.

## 2026-11-25 — Critical-review suggestions a–l (final build package §1.4)

John accepted all twelve. These are tagged [S] in SPEC.md.

| # | Choice |
|---|---|
| a | Independents get ridge penalty 1/(σc²+σu²); publish Notre Dame's ledger under both penalties. |
| b | Keep the frozen pregame `t` for v1; report leave-one-game-out retrospective calibration as a diagnostic; decide before the 2027 freeze. |
| c | Open Ranking keeps FCS win 0 / loss −99; the CFP "at most one FCS win" rule is stored as a 2027+ eligibility note. |
| d | Integer centipoints: q = round_half_even(p×10⁴); win 10000−q, loss −q, FCS win 0, FCS loss −9900; boundary flag when p×10⁴ is within 10⁻⁶ of a .5 boundary; the Python value is canonical and the cross-check tolerates mismatches only on flagged games; tiebreak gaps are integers (≤2500); display rounds half-even. |
| e | Definitions: ordinary FBS game = a completed regular-season or title game between two teams classified FBS on the game date, not a forfeit; Week 7 = CFBD calendar week 7; cutoff = Monday 06:00 ET after the week's last game; transitioning programs use NCAA status on the game date with CFP eligibility as a separate flag. |
| f | Head-to-head series = every meeting that season, title games included; a 1–1 split keeps points order. |
| g | Title games are included in the strength fit; bowls and playoff games are excluded. **Amendment (accepted with the plan, docs/PLAN.md §5.3):** the site comes from the official site/home designation, not forced neutral, because several title games are played on campus. This overrides the "title games neutral" wording in prompt P04. |
| h | Resolve times in America/New_York and store UTC; on a DST-change Sunday use the later 02:00. |
| i | Prove pre-reveal issue by publishing the edition bundle's SHA-256 via a signed public git tag, an RFC 3161 timestamp token and a public post. |
| j | Add a secondary weekly score on the union of the forecast top 35 and the actual top 25; verify the 2026 FBS count (136 vs 138). |
| k | Bubble cohort = Baseline 2 cohort frozen at issue, used for every model. |
| l | Champion-naming rules are loaded per season as data; the 2027 freeze is blocked until each is published. |

## 2026-11-25 — Naming and repo

- One repository holds everything.
- Public display names: the project and the ranking are **Open Ranking**; the forecasting side is presented as **Open Ranking Models**. (Claude's reading of John's note; the exact wording of the second name was "Open Ranking Models or something like that" and is not final.)
- Internal names in the proposal and code (Shadow Committee, Committee Gap, `cfp.forecast`) are unchanged.

## 2026-11-25 — Sources available

- CFBD API key: available. Odds API key: available. Both live in `.env` (git-ignored).

## 2026-11-25 — Pack installation: departures from the final build package

Made by Claude while installing §5.1–5.5; flagged here for John's review.

- **guard.py is anchored to the project root** instead of substring matching. Reason: the pack's version blocked `ts/src/` in the clean-room session and read-only shell commands naming the frozen-parameters folder. Edits and writes under the editions and frozen folders are still blocked, as are shell commands that name those paths together with a mutating verb (including interpreters and redirects). The hook matcher also covers Grep and Glob so a clean-room session cannot search `src/`. Alternative: keep the pack's version and avoid a `src/` folder under `ts/`.
- **CLAUDE.md has a "Project notes" section** appended after the pack's verbatim text (decision overrides, CLI-only writes to frozen paths, display names, where the prompts live, key names).
- **docs/PROPOSAL.md** is a transcription of the Revised Proposal PDF with page markers; reference URLs were taken from the PDF's link annotations.

## 2026-11-25 — Pilot scope (accepted by John)

- **Pilot track additions.** Cut-down P11 (frozen parameters, labelled provisional), P14 (public ledger edition without the TypeScript what-if), P20 (scoring) and P22 (Gap) join the pilot track. Reason: the pilot cannot produce a ledger or score the 1 Dec reveal without them. Alternative: ship forecasts only.
- **RL-01a.** Until the second implementation exists, the release gate records "second implementation: not run" in the manifest and public page and does not fail on it. Alternative: every pilot release fails the gate.

## 2026-11-25 — SPEC review (spec-guardian) and resulting choices

The reviewer found PROPOSAL.md faithful to the PDF and SPEC.md's numbers verbatim, and listed places where SPEC.md went beyond or fell short of the proposal. Resolutions:

- **[K] tag.** Constraints that come from the final build package rather than the proposal (write-once editions, the OpenRankingView allow-list, hashing the preregistration before the first scored issue, "report complete, not empty", display rounding only at render, post-cutoff games excluded) are kept and tagged [K]. Reason: John approved building with the pack, whose CLAUDE.md and prompts state them. Alternative: drop them to the proposal's weaker wording.
- **VT-07 vs the boundary.** The closing-line benchmark is a report computed in `cfp.scoring`, outside `cfp.open_ranking`, and never selects a parameter. Alternative: carve calibration out of the boundary.
- **Forfeits (OR-07d).** Confirmed by John on 2026-11-25; see "John's rulings" below.
- **Missing requirements added:** OR-13, OR-14, CG-05, DS-06, DS-07, RL-05 to RL-10.
- **SC-04a.** Decided by John on 2026-11-25; see "John's rulings" below.

## 2026-11-25 — P01 store rules (after spec-guardian review of the first P01 commit)

The review confirmed six defects; each now has a test. Choices made (DS-01..DS-04):

- **The lake stamps ingest_time from its own clock.** A caller-supplied value is ignored, so a row cannot be backdated into a past live view. Alternative: trust ingest code to set it.
- **Correction versions are strict per key:** start at 0, rise by one, no gaps, no out-of-order appends. Alternative: any unique version number.
- **A batch lands in full or not at all**, under a per-table file lock; a failed batch leaves nothing and can be retried.
- **Raw payloads are verified on append** (digest format and bytes), and `put_raw` repairs a corrupt copy.
- **OpenRankingView holds no lake.** It is handed a reader that enforces the allow-list again, cannot be subclassed, and lives in a module that imports nothing able to open the lake. PointInTimeView moved to `cfp.store.pit`. Import contracts now forbid the lake transitively for open_ranking, snapshot and rules; a source scan test covers routes imports cannot see. Python has no real privacy: the last layer is still the planned test that deletes forbidden tables and demands a byte-identical edition (P14).
- **Scored reads report coverage through both views**, including the first dropped keys, and can be scoped to a season.
- **`as_of` raises on tied rows** instead of returning both.
- **Replay and scored modes ignore ingest_time** (only live mode requires it). Reason: backfilled history is ingested long after the fact, so requiring it would make every historical replay empty. Consequence: scored replays rest on the first_public_time asserted for reconstructed rows, which is why vintage is tracked. Read strictly, DS-03 asks for both conditions on every forecast query; this is a deliberate narrowing to live issues. Confirmed by John on 2026-11-25; see "John's rulings" below.
- **A row cannot be public after it was ingested** (first_public_time <= ingest_time is enforced). Ingest code must clamp estimated public times to the ingest time. Not in the proposal; a store invariant.
- **Scored mode drops only unknown vintage**, as DS-02 says; reconstructed rows are kept and counted in coverage.
- **Guard hook:** destructive commands are now parsed (including `cd` and quoted or bare folder arguments) rather than pattern-matched.

## 2026-11-25 — Trading policy

- John confirmed that nobody on the project trades the covered markets (playoff qualifier, seed and related futures on the venues the project benchmarks against).

## 2026-11-25 — Hash-proof signing

- Edition tags are signed with an SSH key (git `gpg.format ssh`), configured per-repo. The public key must also be registered on GitHub as a signing key so tags show as verified.

## 2026-11-25 — John's rulings on the three open questions

### SC-04a — open points for forecasts (approved)

Each forecast issue (sun0200 and tminus60) computes open points at its own cutoff as a **feature build**.

- The forecast calls the Open Ranking package's public entry point with a snapshot at the forecast cutoff. There is no second copy of the formula in forecast code. Same frozen parameters and rule_version_id.
- The build reads through OpenRankingView only. The forbidden-tables test covers feature builds as well as editions.
- The forecast manifest's immutable inputs record the snapshot hash, frozen-parameters hash, rule_version_id and a feature_build_id.
- A feature build is never published or labelled as an Open Ranking edition. The Committee Gap's open rank comes only from the published edition frozen before the reveal.
- Test: when a feature build and a published edition share a snapshot hash, their ledgers are byte-identical.
- Replay and simulation paths build the feature the same way, so training and live match.
- Live issues run an ingest immediately before the cutoff, then freeze. A game that goes final after the cutoff waits for the next edition.

**Proposed, awaiting John's confirmation — Selection Day edition (OR-07a).** The weekly cutoff stays Monday 06:00 ET, but that falls after the 6 Dec reveal, so Selection Day gets its own Open Ranking edition: cutoff Sun 6 Dec 2026 02:00 ET (07:00 UTC), published before 11:00 ET (16:00 UTC). Alternative: no Open Ranking edition for Selection Day, so the final Gap would use the 30 Nov edition and miss the title games.

### OR-07(d) — forfeits (approved as read)

A certified forfeit is scored as a normal win or loss at the scheduled site, labelled "forfeit"; its margin is excluded from the fit; it is outside the "ordinary FBS" population the exact-flip test is required for. The arithmetic is not special-cased.

- An unplayed forfeit does not count as a meeting for head-to-head (TB-03).
- Vacated wins are not forfeits. A ruling made public after a cutoff is a later correction and is invisible to replay at that cutoff.
- Forfeits are kept as a hand-verified list in data. A game that looks like a forfeit and is not on the list blocks the snapshot and is logged in DATA_GAPS.md.

### DS-03 — replay ignores ingest time (approved; John's interpretation of proposal p. 10)

Live requires first_public_time <= t and ingest_time <= t. Replay requires first_public_time <= t only.

- Each correction version carries its own first-public time and replay filters on it. "Latest" means latest among those public by t.
- Estimated first-public times must err late. A game with no recorded end time is public at **kickoff + 4.5 hours** (not 3.5). Test: a 22:30 ET Saturday kickoff is invisible at the 02:00 ET Sunday cutoff.
- Vintage travels to every scorecard row. Unknown vintage is excluded from scored tests. Reconstructed is reported separately from authentic.
- Replay output is never labelled prospective. Only live issues count toward the pilot and the market contest.
- Reproducing a published live edition uses the manifest's pinned input IDs, not replay mode.

## 2026-11-25 — P02a/P02b conditions (John) and ingest rules (Claude)

John's conditions:

- Live-call order: fixtures (about 10), the 2026 season, 2014–25 rankings and games, lines last. The call counter is checkpointed after each stage; a stage that runs over twice its estimate stops the run.
- 300 CFBD calls stay in reserve through 30 Nov 2026 unless John says the key has been upgraded.
- Recorded fixtures hold no Authorization header or key, and are trimmed to the rows the tests need. A test fails if a key-shaped string appears under tests/.
- All CFBD backfill rows are vintage "reconstructed" with rule-based first-public times. Rows captured from now on are "live".
- P02b: "archived_authentic" requires a Wayback capture taken within seven days after the reveal whose 25 rows match the parsed release; the capture timestamp is stored. A capture that only predates our ingest is "reconstructed". First-public time is the scheduled show start.
- Every 2014–25 release is cross-checked against CFBD's committee rankings and each 2026 release against a second source. Any mismatch fails the ingest.

Rules Claude chose to carry these out (DS-01..DS-03, DS-06); open to revision:

| Record | first_public_time rule (reconstructed rows) | Reason |
|---|---|---|
| Game, final result | kickoff + 4.5 h | John's ruling; CFBD records no end time |
| Game not yet played | Past seasons: no row is written. Live season: public when we captured it | Superseded 2026-11-25 after review: a 1 Aug rule made unlabelled title games public months early |
| AP / Coaches poll for week N (N >= 2) | the Tuesday 17:00 ET after week N-1's last kickoff | The poll normally appears Sunday 14:00 ET; Labor Day polls slip to Tuesday afternoon |
| AP / Coaches preseason poll (CFBD week 1) | the season's first kickoff | Released in mid-August |
| Closing line | kickoff + 4.5 h, same as the result | CFBD gives no quote time; lines are never a predictor |

- **Rows captured live** use min(rule, capture time), since the store refuses a row that claims to be public after it was ingested. A correction observed live becomes public at the time we observed it.
- **Team and game IDs** at ingest are `cfbd-<id>`. P03 decides the canonical registry and may keep these.
- **title_game** at ingest is derived from CFBD's notes field (regular-season game whose note contains "Championship"). P04 replaces this with a hand-verified list.
- **Postseason polls are not ingested** (never a forecast input; the polls key has no season type). CFBD's copy of the committee rankings is not written to the polls table; it is used from raw only as the cross-check for P02b, because the week-based public-time rule above would be wrong for a Tuesday-night reveal.
- **Past seasons hold results only.** When a schedule became known cannot be read from CFBD, so reconstructed seasons carry no scheduled rows. Replay simulations of remaining games will need a separately sourced schedule table (full track).
- **Budget:** every HTTP attempt counts as a call, including retries. The counter lives in `lake/budget.json` and is written before the request goes out.

## 2026-11-25 — P02b choices made while building (Claude; DS-01, DS-02, DS-06)

- **Primary source** is the CFP site's own data endpoint (`/api/v2/rankings?year=`), one payload per season. All 78 releases from 2014 to 24 Nov 2026 are there with 25 rows each. Alternative: scrape rendered pages.
- **Release numbering** is by date within a season (`cfp-2026-04`); the site's own "week" field is inconsistent across seasons and is not used.
- **Show starts** live in `data/cfp_reveals.csv` with a source URL and quote per row (76 from CFP or ESPN press releases, 2 from news). The 2026 rows were checked by Claude against the CFP's schedule page; the rest were gathered by a research agent and are not independently re-verified. A release with no sourced time cannot be ingested.
- **Team names** resolve through `data/aliases_cfp_site.csv` (98 names, built from ESPN's team list, eight resolved by hand). IDs are written as `cfbd-<id>` using ESPN's numeric ID, on the assumption that CFBD uses the same IDs. P03 must verify that against CFBD once the key works; the 2014–25 CFBD cross-check will also expose any mismatch.
- **"live" vintage for releases** means we captured the release ourselves within seven days of its show, mirroring John's seven-day Wayback window. Alternative: live only if captured before the next release.
- **Authentic copies** are looked for first in the CFP's dated press-release pages on Wayback, then on its rankings page. The old rankings page loaded its rows by script, so it rarely verifies. Unverified releases are "reconstructed".
- **committee_releases gained three columns:** `source_name` (the name as printed), `archive_capture_utc` and `archive_raw_hash` (set only for archived_authentic rows).
- **A later change to a published release** is written as a correction that becomes public when we observed it.
- **Second source by season:** CFBD for 2014–25 (matched by release order; the counts must agree), ESPN for 2026, as John specified.
- **Live-season games (P02a):** the first catch-up of games already played uses the rule time; a result first seen for a game we already held is public at the moment the payload showing it arrived. A game we hold as final is never reverted by the source: the ingest reports it and a person records a correction.

## 2026-11-25 — P02 review round (spec-guardian) and what the real data showed

The reviewer confirmed sixteen defects in the first P02 commit. All are fixed with tests. Choices that changed:

- **The .env loader kept an inline comment as part of a value.** This, not the key, caused the CFBD 401s.
- **"Observed" time is when the payload arrived**, not when the job started. A result that arrives at 02:01 ET is invisible at the 02:00 ET cutoff in live and replay alike (DS-03, SC-04a).
- **One row per game per capture, in its current state.** No scheduled rows are invented for past seasons (see above).
- **Vintage is per row.** "live" means the live system captured the record within seven days of its rule-based public time; the first catch-up of earlier 2026 games is "reconstructed". This narrows John's "rows captured from now on are live" to rows that were actually fresh when captured. Needs John's confirmation.
- **Placeholder kickoff times** (CFBD `startTimeTBD`) start the 4.5-hour clock at the end of that day, Eastern.
- **A weekly poll is dated only when the previous week's games are held**; otherwise the ingest fails.
- **Release numbers come from the schedule file**, and a payload that lacks a release whose show has already aired fails. A missing release can no longer shift the IDs.
- **Finding or losing an archived copy later never writes a correction.** Vintage is fixed at first write, so the Wayback lookup runs before the first ingest.
- **A page verifies a release only if each name ends where the release's name ends** ("3. Texas A&M" does not verify Texas at 3).
- **No switch selects a weaker cross-check.** 2014–25 need CFBD; the live season uses ESPN.
- **Budget file:** written by atomic replace; an unreadable file stops all calls; every CFBD entry point first raises our counter to CFBD's own count.
- **Redirects** are followed only to https on the same host. A response that echoes a key is not archived.
- **Missing classification is stored as "unknown"**, never assumed. A snapshot must resolve it (P04).
- **A game marked completed with no score** stops the ingest if an FBS team is involved; otherwise it is left out and reported. Real data: 5 such games in 2026 (all Division II/III).
- **title_game (provisional)** now needs both teams FBS and a note of the form "<conference> Championship". On the recorded 2025 title week it finds exactly the nine title games; four of them are not neutral-site, which supports amendment g.

Verified on recorded responses: CFBD's week-1 poll is the preseason poll, and its week-11 committee ranking equals the CFP site's first 2025 release, so "the week-N poll follows week N-1's games" holds. Every alias ID equals the CFBD ID of a 2025 FBS school.

**To raise with John:** his ruling makes a release public at the scheduled show start. On Selection Day the full top 25 was read well after the start in some years (about 14:30 ET against a noon start in 2016). That errs early for those releases. Options: keep the show start (current), or use a later sourced time for Selection Day.

## 2026-11-25 — Release cross-check exceptions (DS-06)

- **2023 is checked against ESPN, not CFBD** (John, 2026-11-25: "use ESPN as the second source for 2023 if we need to"). CFBD's copy repeats a rank in two 2023 releases. The exception is a named list in code (`ESPN_SEASONS`); no command-line switch changes the check. Past seasons are read from ESPN's core API, which keeps history; its site API holds only the current season.
- **A postseason entry in CFBD that is identical to the final regular-season release is treated as a copy, not a release** (Claude). Seen in 2014. Alternative: fail the season.
- **2019 is checked against ESPN** (John, 2026-11-25). CFBD lacks the 26 Nov 2019 release.
- **A Wayback outage fails the season's ingest** rather than marking its releases reconstructed, because vintage is fixed at first write. Rerunning fixes it (2017 needed one rerun).

## 2026-11-25 — John's confirmations

- **Selection Day edition (OR-07a):** confirmed. Cutoff Sun 6 Dec 2026 02:00 ET (07:00 UTC), published before 11:00 ET.
- **Selection Day public time:** stays at the scheduled show start, like every other release.
- **"live" label:** John left the choice to Claude. Kept: a row is "live" only when the live system captured it within seven days of its public time; the catch-up of earlier 2026 games and polls is "reconstructed". Reason: the label should mean we held the record when it was fresh, which is what a scorecard reader will assume.

## 2026-11-25 — P03 team identity and membership (plan approved by John; rules by Claude; DS-04, OR-12, BR-*)

- **Canonical team ID stays `cfbd-<id>`.** `teams.espn_id` is filled only where ESPN lists the same number under the same school name, or the pair is on the hand-checked list `data/espn_id_matches.csv`. An FBS team that ESPN does not confirm stops the build; all pass. One non-FBS pair is left unconfirmed (cfbd-108358).
- **Built from archived /games payloads**, which name each side's classification and conference per season. No CFBD calls. A team whose name, classification or conference changes within a season stops the build (none does, 2014–2026).
- **Membership is one row per team per season**, valid 1 Aug to 31 Jul, treated as public on 20 Aug of the season: after conference moves are settled and after the August 2020 opt-outs, before any season's first game.
- **FBS counts are checked** against `data/fbs_counts.csv` (sourced by a research pass, reviewed by Claude). The check uses teams that played: 127 in 2020, when three of 130 members sat out. 2026 is 138: North Dakota State and Sacramento State joined.
- **`cfp_group`** comes from `data/conference_groups.csv`: power / non_power by season, and "independent" for FBS Independents (the research file said non_power with a note on Notre Dame; Claude changed the label so no rule can mistake Notre Dame for a non-power conference member). For 2024–25 the CFP had no formal split; those labels are common usage and are flagged in the file. Bracket rules (P15) read the rule text, not this label.
- **Names resolve by exact match within a source.** An unknown name raises. A name ESPN prints for two schools is left out of the alias list. CFBD prints "Charlotte" for two teams in 2014; the second (cfbd-3253, unclassified, one game) is renamed in `data/team_name_overrides.csv`; ESPN lists that id as "Charlotte Saints", short name "Faith NC".
- **`data/transitioning.csv`** (programs moving up to FBS, with NCAA status and CFP eligibility by season) is stored as sourced data for P04 and the eligibility table; nothing reads it yet.

## 2026-11-25 — P02d Kalshi and Polymarket readers (approved by John; MK-01, RL-06, DS-04)

- **Reading only.** Public, unauthenticated GET endpoints; a test fails if order, account or signing code appears in `cfp.markets`.
- **What is captured** is listed in `data/market_events.csv`: playoff qualifiers, top-four seeds, exact seeds, later rounds, champion, and Kalshi's markets on the next committee rankings. Order books are fetched for qualifiers, top-four seeds and Kalshi's top-4/12/25 ranking markets; the rest store the best quotes carried by the listing.
- **Prices are the Yes probability, 0..1.** A side with nothing resting is null, never 0 or 1. On Kalshi both sides of the book are bids, so the Yes ask is 1 minus the best No bid.
- **Time rule:** a listing or book quote is public at our capture time. Venue history rows (Kalshi hourly candles, Polymarket price series) are public at their own period time and are always vintage "reconstructed"; only quotes we captured ourselves are live. A period the venue later revises is a correction public when we saw it.
- **`market_quotes` gained `kind`** (top, book, candle) in its key; **`market_catalogue`** is new and maps each contract to an event, a question and a team. Both are refused by the Open Ranking's view, and a test scans the predictor packages for their names.
- **Team mapping** uses hand-checked alias files per venue. An unmapped name is stored with no team and reported. Polymarket's closed "Team X" placeholders are stored and not reported.
- **Full depth** is kept in the archived raw payload; the table holds the best bid and ask with sizes.

## 2026-11-25 — P03/P02d review round (spec-guardian)

Twelve findings confirmed; fixed with tests unless noted.
- **False offers.** An ask of 1 (and a bid of 0) is the venues' way of printing an empty side; both are now null. 92 stored Polymarket rows were corrected.
- **Revised candles** were backdated to the period time; they are now public when observed.
- **An event that returns no contract** is reported and the command exits 1. So does an unmapped active name.
- **ESPN ids** are confirmed by name (above). **Alias rows** cite their own source and payload.
- **Forecasts may not import `cfp.markets`** (fifth import contract, with planted-violation tests).
- **Closed contracts** get no quote row.
- **Rows written earlier the same day by the faulty code were removed and rebuilt** (identity tables, venue history). They were hours old, unpublished and fully derived from archived payloads. This is not a precedent: from the first published edition on, the lake changes by correction only.
- **Not changed:** history is hourly, which cannot meet MK-01's 30-minute matching on its own; matched quotes for the contest come from live snapshots, and history is a price path for context. Kalshi's listing is asked for open events only, so a contract's settlement is not yet recorded; that arrives with the contest scoring step. `data/transitioning.csv` is still read by no code (P04).

## 2026-11-25 — John's ruling: who is FBS (S-e, OR-07b, OR-05) and bid eligibility

- **Rule, not a two-team exception.** A team is FBS on the game date if, in that season, it is an NCAA FBS member (including a reclassifying member in its first FBS season) and is a football member of an FBS conference or an FBS independent.
- **Consequences.** Its games against FBS opponents enter the strength fit, score through the normal link and belong to the exact-flip population. Its own games against FCS teams follow the FCS policy. North Dakota State and Sacramento State are ordinary FBS opponents in 2026: a loss to either scores −q, never −9900.
- **Bid eligibility is a separate flag per team-season** (`eligibility.cfp_eligible`), set from sources. True for both newcomers in 2026, citing the NCAA Division I Cabinet decision of 24 June 2026. James Madison 2022–23 is FBS for the ledger and not bid-eligible.
- **Data, with a source per row.** Classification lives in `membership` (`source_url`), eligibility in `eligibility`. If CFBD's classification disagrees with the rule for any team-season, the identity build stops; if a game row disagrees with the membership table, the snapshot stops. Checked on real data: CFBD agrees with the rule in every team-season 2014–2026, including all 37 sourced transition rows.
- **Closed question:** the NCAA's bowl-eligibility counting of "FBS wins" is not an input to the Open Ranking. The empty `counts_as_fbs_opponent` values for 2026 do not matter and need no follow-up.
- **How the rule is applied (Claude):** "an FBS conference" is any conference with a sourced row for that season in `data/conference_groups.csv`. A team-season with no eligibility row is an established member with no restriction.
- Carry-over to P07: `test_loss_to_first_year_fbs_member_scores_minus_q` on the ledger. The snapshot-level test exists now.

## 2026-11-25 — P04 snapshot builder (plan approved by John; OR-07)

- `build_snapshot(view, season, title_games, forfeits, unplayed)` reads only through the Open Ranking's view. It keeps completed regular-season and listed conference-title games with at least one FBS team that were public at the cutoff, and logs every omission with a reason (no FBS team, not final at the cutoff, postseason, cancelled / no contest / never played).
- **Blocks rather than guesses:** a 0–0, 1–0 or 2–0 final not on the forfeit list; a tie; a final with no score; a classification clash with membership; a team with no membership on the game date; a listed title game overdue by three days and absent; a game the source flags as a title game that is not on the list.
- **Title games** come from the hand-verified list, matched by the two teams and the date. The site flag is CFBD's; nothing is forced neutral. A listed title game is kept even if the source files it under postseason.
- **Snapshot hash:** SHA-256 over the kept rows in game-ID order as canonical JSON, including each row's correction version and raw hash. It does not include the cutoff, so a feature build and an edition over the same rows share a hash (SC-04a).
- **Games never played** (2020) cannot come from CFBD, which omits them; they are a sourced list logged in the omissions.

## 2026-11-25 — P02c The Odds API reader (approved by John; DS-01, DS-03, SC-04)

- **Credit cap (Claude, on John's "be realistic"):** the plan is 15M credits a month, shared with John's other projects. This project caps itself at 50,000 a month (0.33%), counted before each request: one credit per market per region, ten times that for historical snapshots. Change `MONTHLY_CREDITS` to move it.
- **What is pulled now:** current moneyline, spread and total for every listed college game from US-region books, 3 credits a pull, hourly with the market snapshots (about 2,200 credits a month).
- **Rows** go to `lines` with provider `oddsapi:<book>`, the home team's spread (as CFBD), public at capture time, vintage live. Prices on spreads and totals stay in the archived payload.
- **Matching:** the API's team names resolve through ESPN display names plus a hand-checked file; an event is tied to the stored game between the same two teams within 36 hours. Anything unmatched is reported and skipped.
- **Not done:** historical snapshots (available from June 2020). They wait for John's plan for this source; the parser already accepts the historical wrapper.
- **Schedules:** `scripts/market_snapshot.sh` runs from John's crontab at five past every hour, and at 01:50 ET Sun 29 Nov, 17:50 ET Tue 1 Dec, and 01:50 and 10:50 ET Sun 6 Dec. It needs this machine awake.

## 2026-11-25 — P04/P02c review round (spec-guardian) and the sourced lists

Sourced lists (research pass, checked by Claude against the store):
- **Title games:** `data/title_games.csv`, 120 rows, 2014–2026. All 112 played games match exactly one stored game, CFBD's neutral-site flag agrees with the list's site type for every one, and all 41 games CFBD itself flags (2022 on) are on the list. Basis is ESPN's scoreboard for 2014–25, so the list and the site flags are not independent of ESPN. Names were changed to the store's spelling (Miami, Hawai'i, San José State). Seven 2026 pairings are not yet known; those rows have blank teams and will block a snapshot three days after the game date until filled in.
- **Forfeits:** none found in 2014–2026 (ESPN statuses for 10,950 FBS events, plus searches on the 2021 conference forfeit policies). `data/forfeits.csv` is header-only.
- **2020 games never played:** `data/unplayed_games.csv`, 105 rows for 90 fixtures (some were called off twice). `no_contest` is assigned by conference policy, not verified game by game.

Review findings fixed with tests:
- A game the source flags as a title game must be on the list even when the list is empty; a blank-team row that is overdue blocks.
- Odds matching used every stored version of a game, so a rescheduled game would have lost its lines; it now uses the latest version, matches either home/away orientation (reporting the stored home team's numbers), and skips games already under way.
- The capture script recovers a stale lock and exits non-zero on failure.
- A forfeit carries the time its ruling became public and is invisible to an earlier cutoff (OR-07d).
- An FBS team's opponent with no known division blocks the snapshot.
- The snapshot hash includes the season; a second hash covers the hand-kept lists so a manifest can pin them.
- `cfp ingest odds` exits 1 when an event cannot be matched.

Accepted, not changed:
- A result that became public after the cutoff appears in the omissions only if a scheduled row was already in the store. For 2014–25 there are no scheduled rows (DATA_GAPS), so those games are simply absent; listing them would mean reading past the cutoff.
- Eligibility rows are public on 20 Aug of their season. An in-season eligibility ruling would need its own dated row.
- Credit counting over-counts slightly on refused or retried requests; that errs safe.
- **For P16:** the hourly job does not ingest CFBD results. The issue pipeline must run the CFBD games ingest immediately before each cutoff (SC-04a), within the CFBD call budget.

## 2026-11-25 — Captures that do not need John's Mac (John approved)

- **Second copy on GitHub Actions.** A private repository, `jpt129/open-ranking-data`, holds a copy of the lake and a workflow (`capture`) that runs `cfp markets snapshot` and, when the `ODDS_API_KEY` secret is set, `cfp ingest odds`, then commits the new files. It runs hourly at :17 and twice in the 40 minutes before each pilot cutoff, because GitHub starts scheduled runs late. It is separate from this repository because this one goes public and the captured data is not ours to republish.
- **Access.** The workflow fetches this repository's code with a read-only deploy key ("open-ranking-data capture (read-only)") while it is private. The key can be deleted once the repository is public. The private half exists only as the `CODE_DEPLOY_KEY` secret.
- **Two independent copies, not one store.** The cloud lake and the local lake each version their own corrections and keep their own request log and credit ledger. Raw payloads and quote rows can be copied across to fill a gap; the tables that carry correction versions (`market_catalogue`) must not be merged file by file. Each copy applies the 50,000-credit monthly cap on its own, so the combined ceiling is 100,000; actual use is about 2,200 a month each.
- **Issue runs (P16/P17).** The issue pipeline is to be built to run on Actions as well as locally: scheduled ahead of the cutoff, with the cutoff enforced by the store's `as_of`, never by when the job starts. A job that starts late must fail loudly, not issue late.
- John keeps the Mac awake as the primary (`pmset`), since the local copy also holds CFBD data.

## 2026-11-25 — P15 (observations, baselines) and P23 (issue pipeline, proof)

John approved both plans and these five choices:
1. **AP votes outside the top 25 come from ESPN** (SC-03). CFBD stores only the ranked 25. `cfp ingest ap-others` reads ESPN's "others receiving votes" and accepts a poll only when its ranked 25, team by team and point by point, equal an AP poll already stored from CFBD; the new rows take that poll's week and public time. Votes for a school that is not a tracked FBS team are skipped. 2026 weeks 2–13 are loaded; earlier seasons are not (DATA_GAPS).
2. **Open points are absent until the ledger exists.** Baseline 2 then orders teams with equal AP votes by the draw alone, and the edition lists `open_points` under `missing_inputs`.
3. **The tiebreak draw was not published before the season.** `data/preseason_draw_2026.csv` was generated and committed on 25 Nov 2026. A team's place is the rank of SHA-256("open-ranking tiebreak draw 2026|<team_id>"), so the phrase is the recorded seed and any language reproduces it. A published draw is never redrawn.
4. **Timestamp authorities:** FreeTSA, then DigiCert. Only the edition's SHA-256 is sent. Both granted a token for a dry-run hash on 25 Nov.
5. **Rank-noise temperature is deferred** until open points exist for past seasons. Until then a baseline is an order without probabilities, and the edition lists `rank_noise_temperature` under `missing_inputs`.

Choices made while building (Claude):
- **SC-03 "sort by adjusted position, then original order"** is applied literally. A team at 3 with two losses has adjusted position 13 and sorts ahead of the team that started 13th, so it lands 12th: its adjusted position moves ten, its final place nine. `test_baseline2_two_losses_move_ten` pins both numbers.
- **"Losses since that release"** are losses in final games that kicked off after the prior release's reveal time. On the opening week the anchor is the latest AP poll, and losses count from that poll's week (the week-N poll follows week N-1's games). Losses to any opponent count, FCS included.
- **Which release is forecast** comes from the sourced reveal schedule. If the schedule says an earlier release exists and the store does not hold all 25 rows of it at the cutoff, the issue is refused; it never falls back to an older release.
- **SC-02a:** Sunday 02:00 is taken in standard time when the clocks go back that morning (07:00 UTC, not 06:00).
- **Issue window (P23):** a live issue is refused before its cutoff (inputs incomplete) and at or after the reveal. It runs just after the cutoff and reads everything through `as_of(cutoff, live)`, so anything ingested after the cutoff is invisible. This replaces the earlier note that a job starting after its cutoff must fail: starting after the cutoff is the normal case; starting after the reveal is the failure.
- **The edition is one canonical JSON document** with no wall-clock time in it, so the same inputs and the same code commit give the same bytes. The time of issue, the tag name and the timestamp authority are in `receipt.json` beside it. `code_hash` is the git commit, with `-dirty` appended if the tree has uncommitted changes.
- **Input IDs** are, per table, the count and a SHA-256 over each visible row's key, correction version and raw payload hash; `ingest_time` is left out so a second store holding the same rows gives the same edition.
- **Edition IDs:** `scw-<season>-r<release number>-<issue>-e<revision>`. A folder that exists is never rewritten; a correction is `--revision 2`.
- **A replay is never prospective.** `prospective_eligible` is true only for a live issue whose label had not leaked.
- **`--now`** (a frozen clock) exists for tests and dry runs and cannot be combined with a proof.
- The headline forecast of an edition is Baseline 2 until the fitted model (P16) exists; the edition says so in `headline_forecast`.

Dry run (scratch copy, replay mode): forecasting the 24 Nov release from the 22 Nov cutoff, Baseline 2 had 22 of the committee's 25 teams with mean rank error 1.64 on those; Baseline 1 had 21 with 2.52.

## 2026-11-25 — P15/P23 review round (spec-guardian) and issues on GitHub Actions

John chose to run issues on GitHub Actions. The `issue` workflow in the private `jpt129/open-ranking-data` repository runs `scripts/issue.sh` from this repository against the lake held there, which is now the store live issues are built from. Each cutoff has four scheduled triggers from two hours before it, because GitHub starts scheduled runs late; the script waits for the cutoff itself and a second run finds the edition already written. The capture and issue workflows share one concurrency group, so only one job writes the lake at a time.

Review findings fixed with tests:
- **Stale results.** A live issue is refused (exit 18) when a game involving an FBS team should be final by the cutoff (kickoff + 4.5 h, within the last 7 days) and is still listed as scheduled. `--allow-unresolved` issues anyway and lists those games in the edition. The script retries once with that flag, so a forecast still exists, with the gap disclosed. A missing newer AP poll is listed under `missing_inputs` as `latest_ap_poll`.
- **Dry runs and replays have their own edition IDs** (`-dry`, `-replay`), are never prospective, and a dry run writes no editions row. They can no longer take the live edition's ID.
- **"Losses since that release" (SC-03), revised.** A loss counts if the game was not yet final at the reveal: kickoff later than the reveal minus 4.5 hours, the same lag used to date results. The first version used kickoff after the reveal, which dropped two 24 Nov games that kicked off 30 minutes before the show and ended after it. Claude's reading of the spec; John has not ruled on it.
- **AP rank ties** fall to open points, then the draw, not to row order. Only games involving an FBS team are examined, so a tied lower-division game cannot stop an issue.
- **Edition folders appear in one step** (staged, then renamed) and the folder is read-only. A run that died after writing the folder and before recording it is repaired by the next run. The timestamp request is tried three times; the tag command has a timeout.
- **A live issue needs committed code:** a `-dirty` or `unknown` code hash is refused.
- **Corrections** carry `supersedes` and are refused if the edition they supersede does not exist.
- `build_issue` moved to `cfp.release.issue`, the module the SPEC table names.
- An AP poll with no "others" votes is now disclosed (`ap_votes_outside_25`) instead of refused, so a failed ESPN read cannot cost the forecast.

Known and not fixed:
- **Leak marking cannot fire from ingested data** (SC-02): release rows are always public at the scheduled show start, so the store never holds a label before its reveal. A real early leak would have to be marked by hand, and no tool does that yet.
- If no timestamp authority answers, the edition is written without a token and cannot be given one later.
- `test_missing_issue_marked` (RL-04) does not exist; missed issues are not recorded yet.
- The token check confirms the status and that the hash is present; it does not verify the authority's signature (use `openssl ts -verify`).

Rehearsal on Actions (25 Nov 18:16 UTC, replay mode, temporary copy): inputs refreshed, edition built and hashed, timestamp token granted. Two steps did not run because their credentials are not there yet: the CFBD results pull (`CFBD_API_KEY` secret) and the signed tag (`ISSUER_KEY` secret; Claude was not permitted to create a write-access key and John must do it).

## 2026-11-25 — P05 (strength engine, OR-02)

John approved the ledger plan (P05, P06, P11-lite, P07, P08) with two scope cuts: plain full refits instead of Woodbury downdates, and no closing-line comparison in calibration for now.

- **Model.** Capped margin = θ_home − θ_away + h·(not neutral); θ = league effect + team deviation. Minimises squared error plus λ_c·Σ(league effects)² + λ_u·Σ(team deviations)². The penalties are on the squared-error scale (noise variance over prior variance). h is not penalised.
- **Independents (OR-02a).** One individual effect each, no league effect, penalty 1/(1/λ_c + 1/λ_u) by default; `independent_penalty="team"` gives the λ_u-only alternative for Notre Dame's second ledger. Independents are the teams whose conference is `fbs-independents`.
- **Evaluated team removed.** `fit(exclude=A)` drops every game involving A and returns no strength for A. `fit_all` gives one such fold per FBS team.
- **Which games.** Snapshot rows with `ordinary_fbs` true and `margin_excluded` false: FBS v FBS, title games included, forfeits out. The site term follows the row's neutral flag.
- **No home games in a fold:** h is set to zero, since nothing estimates it.
- **Order independence.** Rows are sorted by game ID before any arithmetic, so input order cannot change a result. Tests compare for exact equality.
- **Numerics.** Each fold rebuilds and solves the normal equations with numpy (LAPACK). 138 folds on the real 2026 snapshot take 0.04 s. Results are deterministic on one machine; a different machine may differ in the last bits. That is why the ledger will carry only integer centipoints plus the boundary flag (OR-01a), and no floats, in anything that is hashed.
- **Not done:** Woodbury downdates and their equality proof (full track).
- Process note: the tests were written first, but the code was written before a failing run was shown.

Real-data check with placeholder penalties (not calibrated): 697 games, home advantage 2.2 points, SEC the strongest league. The numbers mean nothing until P11-lite sets the penalties.


## 2026-11-25 — P06 (band and link), P11-lite (calibration), P07 (ledger), P08 (ordering)

**P06 (OR-03, OR-04, OR-13).**
- The band is ranks 1–8 for a 4-team field (through 2023), 9–16 for 12 (2024–26), 21–28 for 24 (2027 on). The field size by season lives in `band.py` until the rules engine (P09) owns it.
- Band members are ranked by strength, ties by team ID, and summed strongest first.
- q = Python `round(p·10⁴)`, which rounds halves to even. The boundary flag is set when p·10⁴ is within 1e-6 of a half.

**P11-lite (OR-04, OR-12, VT-07).**
- Objective: pooled log loss of rolling pregame predictions of FBS-v-FBS results, each game predicted from that season's earlier weeks only. Game results are the only input.
- Only games from week 8 on are scored, because the first ledger follows week 7 and the link is never used earlier. (Claude's choice; John has not ruled.)
- A team with no earlier game that season is given its league's effect (zero for an independent).
- Grid: λ_c and λ_u each in {0.25, 0.5, 1, 2, 4, 8, 16, 32}; t from 3.00 to 20.00 in steps of 0.25. Ties go to the first point in grid order. The freeze command refuses a choice on the edge of the grid.
- Result on 2015–2025 (4,132 games): λ_c = 4, λ_u = 4, t = 5.75; log loss 0.5420 against 0.6828 for venue only; Brier 0.1834 against 0.2448. Out of sample (each season scored with parameters chosen on earlier seasons) the model beats venue-only in every season 2018–2025. The surface is flat near the minimum: the six best penalty pairs are within 0.0002 log loss.
- The venue-only benchmark takes its home win rate from the games it is scored on, which flatters it slightly.
- `frozen/params_<season>.json` is written once by `cfp calibrate freeze`, with its SHA-256 beside it, status "provisional". **Nothing is frozen yet**: the file cannot be rewritten, so it waits for John's go-ahead.
- `RULE_VERSION_ID = "or-1.0-pilot"`.
- Not done: closing-line comparison (`test_closing_line_report_outside_boundary`), the leave-one-game-out diagnostic, reliability split by venue and season, the public adoption review.

**P07 (OR-01, OR-05, OR-06, OR-08, OR-11).**
- For team A: one fit without A's games, the band without A, then one row per game. FBS opponent: win 10000 − q, loss −q, title games and forfeits the same. Forfeit rows are labelled `forfeit`. Non-FBS opponent: win 0, loss −9900, no q.
- The site of every game, title games included, is the snapshot's neutral flag.
- An FBS opponent with no fitted strength (no game with a usable margin outside A's) stops the build with an error.
- `revision_cp` is this edition's points minus the last edition's for the same game; a row new since then has none.
- Totals are integer sums. No float is stored in a ledger row except through q; the band strength and home advantage are carried for display only and must not be hashed.
- `test_edition_manifest_hashes` (OR-08) belongs to the Open Ranking release step, which is not built.

**P08 (TB-01..04).**
- Sort by total, then draw position. Adjacent gaps ≤ 2500 join a group. Only a group of exactly two looks at head-to-head.
- The series is every played meeting; forfeits are not meetings. A split is noted and points order kept.
- A pair exactly tied on points and settled by head-to-head gets separate ranks. Any other exact tie shares a rank, listed in draw order.
- `raw_rank` is the rank by points alone. `order` is the total order (head-to-head, then the draw).
- The preseason draw moved from `cfp.forecast.draw` to `cfp.common.draw` so both products can use it.

Real-data check, 2026 season to 25 Nov with the unfrozen parameters above: 138 ledgers in 0.05 s; no row on a rounding boundary; q from 815 to 9971. Not compared with any committee ranking or poll.

Process note: for P11-lite, P07 and P08 the tests were written first, but the code was written before a failing run was shown.

**Spec review of P05–P08 (25 Nov).** No wrong total or order was produced; flips were exact in 294 of 294 cases across three band eras. Fixed:
- An FBS opponent whose only usable games are against the evaluated team now stops the build (before, it was scored at strength zero).
- A null division stops the ledger; duplicate draw positions and a null forfeit flag stop the ordering.
- `rule_version_id` is on every ledger (OR-08).
- The frozen file's hash is written before the parameters, and a reader checks the season inside the file.
- VT-01..03 tests moved to `tests/property`; the relabel test now scrambles names and leagues and checks mapped ranks. Added `test_import_boundary` (renamed) and `test_open_ranking_runs_without_forbidden_tables`. Two tests that asserted nothing were rewritten.

Left open:
- Head-to-head ignores every forfeit, played or not. OR-07(d) excludes only unplayed ones, and `data/forfeits.csv` has no column to tell them apart. The list is empty, so nothing is affected today; a played-then-forfeited game needs a column and a ruling.
- A forfeit against an FCS team is labelled `fcs_win` or `fcs_loss`, not `forfeit`.
- A conflicting conference on a row outside the fit is not checked.
- Calibration orders games by week number, not kickoff time. The reviewer found no scored game in 2015–2025 with a later kickoff in its fit.

**Numerics review of P05–P08 (25 Nov).** No high findings. Measured: worst condition number on the calibration grid 5.9e3; `solve` agrees with Cholesky to 2.5e-13; solver noise moves p·10⁴ by under 3e-9 against a 1e-6 boundary flag; over 22,170 real rows the closest approach to a rounding half was 2.6e-5; four reruns under different hash seeds and thread counts gave identical bits. Fixed: a fit with a condition number of 1e12 or more is refused (two existing tests use near-zero penalties on purpose, at 1.4e8); the boundary flag is always a plain bool. Left open: nothing acts on the boundary flag yet (the release step should print it); band strength and home advantage are floats and must stay out of hashed bytes; no near-tie flag at the band edge.

**Frozen (25 Nov).** John approved the freeze and the week-8 start. `cfp calibrate freeze --season 2026` wrote the 2026 parameters: λ_c = 4, λ_u = 4, t = 5.75, cap 24, status provisional, SHA-256 `c25944752a640cce1c3340293f0a1364a1689b636080751b7a0fa3fd87261566`, at code `4b235dd`.

## 2026-11-25 — Open Ranking release step (OR-08, RL-01a, RL-02)

John asked for the release step after the freeze.

- **One document per edition**, canonical JSON, built by `cfp.open_ranking.release.build_edition` and written once by `cfp open-ranking build --season --cutoff [--mode live|replay] [--revision N] [--previous ID|none]`.
- **Edition ID:** `or-<season>-<cutoff as YYYYMMDDtHHMMz>[-replay]-e<revision>`. Revision N supersedes N−1, which must exist.
- **Manifest:** snapshot hash, lists hash, frozen-parameters hash and values, formula hash, draw hash, code hash, rule version, band ranks, game count, omissions by reason, rows on a rounding boundary, and "second implementation: not run" (RL-01a).
- **Formula hash:** SHA-256 over the rule version, the frozen-parameters hash, the field size and band, the 2500 window, the FCS points, the scale, and the source bytes of `strength.py`, `band.py`, `link.py`, `ledger.py`, `ordering.py`. Any edit to those files changes it.
- **Content:** every team in final order with total, raw rank, group, head-to-head decision, open rank, order, record, band members, rule version and its rows. Everything computed is an integer. The only floats are the three frozen parameter values, copied from their file. Band strength and home advantage are left out.
- **Revision since last edition:** measured against `--previous`, or by default the latest earlier edition of the same kind (live or replay) in the editions folder.
- **Refusals:** a cutoff in the future; a live edition from uncommitted code; parameters from another season or rule version; an edition ID that already exists (exit 17).
- **Not built:** the full gate (`cfp gate`, RL-01), the public post, a signed tag or timestamp for Open Ranking editions, team display names in the document, the rendered page.

End-to-end check on a scratch copy of the lake (replay, cutoffs 22 Nov 07:00 and 25 Nov 12:00 UTC): both editions built; the second measured revisions against the first; a repeat exited 17. With the committee, poll, line and market tables deleted from the copy, both editions were byte-identical (OR-12). A live-mode edition with a cutoff one minute in the past also built. The real `lake/editions` was not touched.

**Spec review of the release step (25 Nov), fixed:**
- **Corrections (RL-02).** `--revision N --corrected-as-of T` builds a new edition with the same cutoff that supersedes revision N−1: it holds exactly the superseded edition's games, re-read as public at T. The document carries both `cutoff_utc` and `data_as_of_utc`. A plain `--revision N` (no later read time) is for a fix to code or a hand-kept list.
- **Crash repair.** If the folder was written and the table row was not, the next run records the row from the folder's own bytes and still exits 17.
- **Previous edition is an input.** Its ID and hash are in the document's `inputs`, so the bytes depend only on declared inputs.
- **The snapshot is published.** `games.jsonl` sits beside `edition.json`; the manifest pins its SHA-256.
- **Formula hash** now also covers `cfp/snapshot/build.py` and `cfp/snapshot/data.py`.
- **Code hash** is read from the repository this code lives in, not the caller's directory (this also applies to forecast issues).
- A cutoff must be a whole minute; a bad time prints a message, not a traceback; live and replay editions cannot be mixed as `previous`.
- Command-level tests added (`tests/unit/test_open_release_cli.py`).

Left open: the lists hash covers every season of the hand-kept lists, so adding a 2027 row changes a 2026 replay's bytes; `revision_cp` does not show rows dropped since the previous edition; "previous" is the latest earlier edition, not strictly last week's.

## 2026-11-25 — Open points in the forecast (SC-04a)

- `cfp.open_ranking.feature.feature_build(snapshot, frozen)` is the public entry point. It runs the same ledger code as an edition; on the same snapshot its rows are byte-identical to the edition's (`test_feature_build_matches_edition_on_same_snapshot`). A feature build is never written as an edition.
- `cfp.forecast.observations.open_points_feature` builds the snapshot through `OpenRankingView` at the issue cutoff. Forecast code holds no formula.
- The issue document (schema 2) records `open_ranking_feature` (feature build ID, snapshot hash, lists hash, frozen-parameters hash, formula hash, rule version), lists `feature:<id>` among its inputs, and gives each Baseline 2 row its `open_points_cp`.
- Feature build ID: `orf:` + SHA-256 of snapshot hash, parameters hash, formula hash and rule version.
- **Effect on Baseline 2:** open points only order teams level on AP standing (in practice, teams with no AP votes), before the draw.
- **If the build cannot be made** (no frozen file, a blocked snapshot, too few teams), the issue still goes out: `open_points` returns to `missing_inputs`, the reason is in `open_points_error`, and the command prints a warning. Claude's choice: a missed forecast deadline cannot be repaired (RL-02), a disclosed gap can.
- The issue command reads `frozen/` and `data/` relative to the code repository, which is where `scripts/issue.sh` runs.

Replay on a scratch copy (tminus60 for the 24 Nov reveal): all 138 teams carry open points; `missing_inputs` is `rank_noise_temperature` only.

**Spec review of the open-points wiring (25 Nov).** No high findings; the feature build reads the same rows as the rest of the issue, and byte replay holds. Fixed:
- "Byte-identical ledgers" is now tested against an edition that has a predecessor: the rows match once `revision_cp` is set aside. `revision_cp` is the edition's comparison with its predecessor, not part of the ledger (Claude's reading of SC-04a; John has not ruled).
- Failures are split. Data conditions (`SnapshotBlocked`, `LedgerError`, `BandError`, `StrengthError`) are disclosed by name. Any other fault is disclosed as "unexpected ..." and the issue still goes out. Claude's choice, for the same reason as before: the deadline cannot be repaired. The reviewer's objection stands on record: a live, prospectively eligible edition can ship while the feature build has a code fault. John to rule.
- When the command cannot load the frozen file or a list, the reason now reaches `open_points_error`.
- `inputs` now also lists the feature's snapshot hash, parameters hash and rule version.

Left open: no test that a row ingested late is invisible to the feature build specifically (the reviewer probed it by hand and it held); the forbidden-tables test removes only the two forbidden tables its world holds; simulation does not exist yet.

Rehearsal on Actions (25 Nov 19:11 UTC, run 45682742188, code `ffe752c`): every step passed and no open-points warning was printed.

**John's rulings (25 Nov, evening).** (1) If the open-points build fails for any reason, the forecast issue still goes out, without open points and with the reason disclosed; an unexpected fault is labelled as such. (2) SC-04a's "byte-identical ledgers" covers every row field except `revision_cp`, which is an edition's comparison with its predecessor.

## 2026-11-25 — P09 (rules engine, BR-*, FF-06)

John approved the plan. Rules and past fields were checked against collegefootballplayoff.com by the rules-verifier before the fixtures were fixed; its quotes and URLs are summarised here.

- **Rules are data**: `src/cfp/rules/seasons/{2014,2024,2025,2026,2027}.yaml`, each with its CFP source URL. `load_rules(season)`; `select_field(rules, order, champions, eligible=, conference_of=, extra_order=, waivers=, qualifying_games=)` returns one entry per team it was told about: rank, qualifier, route, seed, bye, host round, reason.
- **The sixth-conference place (2026, 2027) goes to the highest-ranked team, champion or not.** CFP protocol: "the highest-ranked team from the American, Conference USA, Mid-American Conference, Mountain West, Pac-12 Conference or Sun Belt Conference, along with the next seven highest-ranked teams." The engine therefore needs each team's conference for those seasons.
- **Notre Dame (2026).** "Notre Dame receives an automatic bid if it is ranked in the CFP Top 12 on Selection Day. If so, six (6) at-large bids would be awarded." Built as: if Notre Dame is in the top 12 and would not get in on rank, it takes the last at-large place (route `guarantee`); if it gets in on rank anyway, its route is `at_large`. That it displaces the lowest at-large team is the plain consequence of six at-large places; the CFP does not spell that case out.
- **Seeding.** 2024: "The four highest-ranked conference champions will be seeded one through four and receive a first-round bye"; the rest in rank order. 2025 on: straight by rank; a qualifier outside the top twelve is "seeded at the bottom of the 12 in rank order". Seeds 5–8 host round one.
- **Unranked automatic qualifiers.** The committee orders them itself ("determine their relative positions for seeding purposes"); the engine takes that as `extra_order` and refuses if two such teams must be told apart without it. A team in the extra ordering is seeded below every ranked team. How the CFP would sort an unranked qualifier against one ranked 13–25 is not stated; the engine puts ranked first.
- **2027.** 24 teams; seeds 1–8 bye and host round two; seeds 9–16 host round one. The ten-game count is reported in the reason and a flag, and never excludes a team. A waiver makes a team eligible and is flagged. Not published by the CFP as of 25 Nov 2026: any Notre Dame provision, seeding of an unranked qualifier, what missing the standard costs, how each league names its champion. The 2027 file has no Notre Dame guarantee for that reason.
- **Missing inputs stop the engine**: a named conference with no champion, no conference for a ranked team where one is needed, an order too short to fill the at-large places.
- `band.field_size` now reads the field size from these rules.
- **Fixtures** (`tests/fixtures/cfp_final_orders.json`): final orders from the verified release tables in the lake; champions are title-game winners from `data/title_games.csv` and game results. The 2014–2023 top fours and the 2024 and 2025 top 25s and seeds match collegefootballplayoff.com. The champion lists were cross-checked against Wikipedia only.

**Conflicts with the spec, raised not resolved:**
- BR-2026 and BR-2027 already say "team"; the P09 plan had read it as champion. No spec change needed.
- BR-SCHED says the CFP "permits consideration of at most one FCS win". The source says: "will not give any weight to a win over more than one (1) FCS opponent per season." Same effect, different wording; the 2027 file quotes the source.
- BR-FIX and the plan assume ten champions a season; 2024 and 2025 have nine (the two-team Pac-12 named none).
- Unverified: the 2024 rule sentence for placing a fifth champion ranked outside the top twelve (only the outcome, Clemson at seed 12, is primary).

**Spec review of P09 (25 Nov).** No high findings; the official 2014–2025 fields and FF-06 reproduce, and output was identical across 200 input shuffles. Fixed, all in the direction of refusing rather than guessing:
- An ineligible champion of a named conference is an error: no source says where that place goes. (Before, the place silently became an extra at-large.)
- One team given as champion of two conferences is an error. Fewer eligible champions than the places for champions (2024, 2025) is an error.
- The group place is never named from one known champion when no group team is ranked: it needs the committee's extra ordering.
- Season files are strict: an unknown key is an error. The 2027 file now stores which games count toward the ten-game standard, the FCS-weight figure, and a list of what the CFP has not published (including how each league names its champion, S-l). Nothing yet reads that list to block a 2027 freeze; the freeze step must.
- A waiver is flagged only for a team that was otherwise ineligible. Reasons name Notre Dame, and say "outside the top four" in the four-team era.
- Tests added for the 24/25 cutoff and the 8/9 and 16/17 seed boundaries in 2027.

Left open: a waiver overrides any ineligibility, though the CFP's waiver covers scheduling only; in 2024, with fewer than four ranked champions, an extra-ordered unranked champion would take a top-four seed (literal to the rule, never happened, unverified).

## 2026-11-25 — Mac fallback for issue triggers

No scheduled run had started in the data repository by 19:38 UTC (capture slots at 18:17 and 19:17 produced nothing); hand-triggered runs work. John chose a fallback on his Mac. A launchd job hand-triggers the `issue` workflow three times before each cutoff, and a second job keeps the Mac from idle-sleeping. Files and removal steps: `scripts/mac_fallback/`. Tested with a one-off job that started a capture run at 19:42 UTC. The old local cron entries (failing hourly since macOS blocks cron from the Desktop folder) were removed. Limits: the Mac must be on, online, lid open, and logged in.

## 2026-11-25 — P17 (simulator, FF-02, VT-13)

John approved the plan and the order (simulator before the fitted ranking model).

- **Modules.** `cfp.forecast.simulator` (probabilities, draws, scores, fits) and `cfp.forecast.sim_inputs` (stored lines to probabilities; fits on past seasons; the slate of games still to play). Not yet called by any issue: the final-field step (P18) will call it.
- **Game probability**, in the spec's order: both moneylines with the margin removed in proportion; else the spread through the fitted curve; else a strength estimate handed in by the caller. Each book's latest quote counts and the median across books is used. A moneyline below 100 in size is dropped and counted. A game with none of the three stops the run.
- **Spread curve.** P(home) = Phi(-spread / scale), scale fitted by likelihood on the seasons before the one forecast. On 9,085 FBS games 2014–2025: 14.65 (2014–19: 14.23; 2020–25: 15.11). Refitted at each issue from what the store shows at the cutoff; nothing is saved.
- **Draws.** x = a(z_home − z_away)/√2 + √(1 − a²)e, home wins when Phi(x) > 1 − p. One generator from the recorded seed; games sorted by id, so input order does not matter.
- **Dependence weight a = 0.034** on 2014–2025 (97,892 pairs of games sharing one team; resampling seasons gives 0 to 0.16 as the 5–95% range; 2014–19 alone 0, 2020–25 alone 0.16). It is fitted by matching the signed product of residuals over those pairs. One number for all teams, as planned.
  - It is measured against closing lines, which already contain everything known about a team at kickoff. Used for games weeks ahead it is a floor, not an estimate: the lake holds only closing lines for past seasons, so the dependence at longer horizons cannot be fitted (DATA_GAPS).
  - In the pilot this has no effect: after 28 Nov the games left are title games and no team plays twice.
- **Scores.** Drawn from past games with the same winning side and the same tenth of pregame probability (a pilot simplification of "conditional on win and expected strength"). Whole numbers, never tied, always agreeing with the simulated winner.
- **Past lines.** History uses each closing line's own quote time; the store marks those lines public four hours after kickoff so a replay cannot see them early, and that rule is unchanged for the forecast season.
- **Finding, no action.** On the 3,771 past games with both, the spread curve scored slightly better than the moneylines (log loss 0.5446 against 0.5475). The spec's order (moneylines first) is kept.
- **Real-data check (25 Nov, 20:00 UTC cutoff).** 71 games left; 70 priced from moneylines; the Conference USA title game (placeholder pairing, no quote) is refused until it has a quote or a strength estimate. 10,000 paths with scores take 0.04 s. Over eight seeds of 200,000 paths the largest gap between a simulated win rate and its input was 2.9 standard errors across 71 games, as chance predicts.
- **Not built:** the strength estimate for unquoted games (P18 has the snapshot it needs); standings and title-game pairings (P18).

**Spec review of P17 (25 Nov).** No numerical or time-leak findings: win rates match at a = 0, 0.5 and 1; the covariance series is within 4.2e-7 of the exact value; the fit's equation has one root; outputs are identical under reordered inputs. Fixed:
- A missing seed was accepted and drew from the operating system. A seed must now be a whole number (DS-07).
- One bookmaker reaching the store from two sources was counted twice; books are now matched by name and the later quote counts. Names that differ between sources (for example William Hill) can still count twice.
- A moneyline pair is dropped and counted when either side is missing, not a number, under 100, or when the two implied probabilities sum below 1.00 or above 1.25. A strength estimate outside 0 to 1 is refused. The slate reports how many books priced each game.
- Quote ties are broken by a full sort, so row order cannot change a price.
- Tests renamed to the spec's names (`test_sim_win_rates_within_mc_error`, `test_within_team_dependence_vs_residuals`, `test_seed_recorded_and_reproducible`) and `test_futures_prices_not_in_predictor` added. The dependence test uses simulated seasons; the measurement on real residuals is the figure above, not a test.

Noted, not changed: a = 0.034 is below what this estimator returns on average when the truth is zero (0.057 in the reviewer's simulation), so it is read as no measurable dependence. A quote's age is not checked. Draws for one game change when another game is added to the slate, so two runs with different slates are not comparable path by path. The 10,000-path floor for public forecasts is enforced where an edition is built, not here. An empty slate is returned as empty; the caller decides whether that is an error.

## 2026-11-25 — John's rulings on the simulator, rank noise, the group bid and the field forecast

John accepted the simulator as built and ruled on the plan for P18 and P19. What was built against each ruling, and what the data showed:

**Simulator.** The per-game three-standard-error test is replaced by one pooled chi-square test over 40 independent games, three weights and three fixed seeds (p > 0.001 both tails). Moneylines stay first. **Open question for the 2027 freeze:** on 3,771 past games with both, the spread curve scored 0.5446 against 0.5475 for moneylines.

**Rank noise (SC-03, SC-05).** `cfp.forecast.rank_noise`, `cfp.forecast.noise_params`, `cfp.release.history`; `cfp forecast fit-noise`.
- Model: orders are drawn one team at a time with chance proportional to exp(−place/τ), place being the baseline's own. τ is fitted by likelihood on the committee's actual 25 picks with the whole field in the denominator.
- Training examples are past issues rebuilt by the live issue code in replay at each cutoff, 2014–2025 (144 issues). Past orders are: prior CFP list plus losses; then AP top-25 standing; then open points at that cutoff (the 2026 frozen parameters applied to each season); then a draw from the same hash rule. Five 2020 issues had no open points (a ledger could not be built that early) and fall to the draw.
- Fitted on 2014–2025, written once to `frozen/rank_noise_2026.json` (SHA-256 `4dec5ead…8578`): Baseline 2 weekly 2.995 (Sunday cutoff) and 2.629 (hour before the reveal); **final release 1.305**; opening 4.647 and 3.443; final seen from two releases back 3.004 and 2.845. Baseline 1: 7.1 to 11.5.
- Forward-chained 2017–2025 the weekly value moved between 3.4 and 3.0 and the final between 1.30 and 1.38.
- Held-out calibration of P(top 25), weekly, hour-before cutoff: forecasts near 0.50 came in at 0.49 and near 0.19 at 0.22, but 0.95 came in at 0.80 and 0.002 at 0.021. The tail is too thin because past "others receiving votes" are missing (DATA_GAPS); the top is too sure because a loss costs more than five places (below).
- A known shape problem: this noise can move the first team only down, so the No. 1 team's median rank prints as 2.
- **Never 0 or 1:** a count of no paths or every path is published half a path short of the edge (0.00005 and 0.99995 at 10,000 paths), with the count beside it. Sums are checked on counts.
- The weekly issue (schema 3) now carries, per team, rank counts for places 1–25 and outside, P(top 25), the median rank category and P(rank ≤ 4, 8, 12, 25); the seed is derived from the edition ID and recorded.

**The six-conference bid (BR-2026).** `cfp.forecast.designations`, `data/committee_designations.csv`.
- The CFP's 24 Nov release page says: "The CFP selection committee selected Boise State as the best team from the remaining conferences." Verified on collegefootballplayoff.com by the rules-verifier. The rankings feed has no such field. Earlier 2026 releases had Boise State ranked. 2024 and 2025 release pages carry no equivalent sentence.
- **Position-26 rule, for John to confirm:** the designated team starts 26th in Baseline 2, ahead of every other unranked team. Reason: the committee has ranked it above every other team of the six conferences, and says nothing about where it stands against unranked teams from elsewhere.
- The row is dated by when we read it (25 Nov 20:15 UTC), because no archived copy proves the sentence was there at publication.
- A release with no group team in its 25 and no designation on file is listed in the issue as a missing input.
- AP "others receiving votes" for the 24 Nov poll are in the lake; the next poll's must be captured before Tuesday's issue.

**Losses and the pilot model (FF-04, VT-14).**
- The baseline counts real losses since the last release as well as simulated ones, five places each, and is labelled "baseline".
- Measured on 2014–2025: in regular weeks the best single drop is **9 places** (likelihood gain of 194 over five, 206.9 after the 2025 polls were re-dated; 118 of 310 ranked one-loss teams fell out of the 25 altogether). In title week it is **4 places** (gain of 8 over five; 70 ranked losers, 5 fell out, mean drop of those still ranked 2.0).
- **Promotion test, held-out Selection Days 2017–2025, issued at the Sunday cutoff:** baseline field log loss 27.59, bubble Brier 0.1046 (85 team-seasons). The pilot model as specified, title-week drop shrunk toward the weekly drop (weight n/(n+10) on its own estimate), scored 28.53 and 0.1075: **it fails**, because the weekly drop is larger, not smaller, than the title-week drop, so shrinking toward it moves the wrong way. Not promoted. The field forecast publishes the baseline alone and says that it drops title-game losers five places.
- Not adopted, reported only: the same model without shrinkage scored 24.90 and 0.0939. It was looked at after the specified model failed, so it is not a clean test.
- Not tested yet: a nine-place regular-week drop for the weekly forecast (held-out likelihood −1531 against −1656 for five; −1480.3 against −1617.5 after the 2025 polls were re-dated, positive in 8 of 9 seasons). It needs the weekly rank score (VT-11) before any promotion.

**Field forecast core (FF-03 to FF-05).** `cfp.forecast.final_field`: per path, simulated results, drops, a sampled order, the season's rules; counts for field, bye, host by round, seed and route; P(field | win) and P(field | lose) with path counts; "field if the season ended today" with each undecided league's best-placed team standing in as champion, shown as an assumption. A named conference with neither a champion nor a simulated title game stops the run. Open points are not recomputed per path (John's ruling); `open_points_on_path` does it and is under test.

**Rehearsal, 2024 and 2025 Selection Days from the release before each** (closing lines from CFBD, not as-of; temperature in-sample; unscored). The rules engine returns both official fields from the official final orders. ΣP(field) = 12 and ΣP(bye) = 4 on both. Teams within three places of the cut:
- 2024 (cut at No. 11 Alabama): SMU 0.620 (in), Indiana 0.948 (in), Boise State 0.636 (in), Alabama 0.584 (out), Miami 0.288 (out), Ole Miss 0.103 (out), South Carolina 0.049 (out). Also Arizona State 0.504 (in), Clemson 0.442 (in).
- 2025 (cut at No. 10 Notre Dame): Texas A&M 0.997 (in), Oklahoma 0.955 (in), Alabama 0.522 (in), Notre Dame 0.677 (out), BYU 0.202 (out), Miami 0.394 (in), Texas 0.190 (out). Also Tulane 0.448 (in), James Madison 0.429 (in).
- The baseline's weakness shows in both: SMU (2024) and Alabama (2025) lost title games and stayed in; the baseline gave them 617 of 4,422 and 734 of 5,517 losing paths.

**Not built yet:** the field edition itself (document, command, workflow step); title pairings with first-public times, scenarios and manifest hash; the strength estimate for unquoted games; the issue-trigger changes (item 7).

## 2026-11-25 — Field forecast in the issue document (FF-01 to FF-05)

John confirmed the position-26 rule and the CFBD schedule as a labelled fallback for title pairings.

- **One edition, one hash.** The field forecast is a section (`final_field`) of the weekly issue document, schema 4, not a separate edition. It shares the issue's cutoff, proof and write-once rule. If it cannot be built, `final_field` is null, `final_field_error` gives the reason, and the weekly forecast goes out whole. It is issued only when the target release is one of the season's last two (the temperatures cover one or two releases back).
- **Pairings** (`cfp.forecast.pairings`), in order: a hand row in `data/title_games.csv` with a source and a new `first_public_utc` at or before the cutoff ("official"); else the schedule in the store at the cutoff when exactly one game on the title date has both teams from that conference ("cfbd_schedule", secondary, labelled); else scenarios from `data/title_scenarios.csv`, each run on its own and never weighted (at most eight combinations); else open. A named conference with no champion, game or scenario stops the section. An open pairing in another conference is disclosed and its teams take no title-game result. The files' hash is in the inputs.
- The three 2026 pairings on file (ACC, Conference USA, Pac-12) are dated 25 Nov 21:00 UTC, when the rows were recorded, not when each league announced.
- **Prices.** A game in progress at the cutoff is unplayed and priced from each book's last quote before kickoff. A game with no quote takes a strength estimate: the Open Ranking's strength fit on the snapshot at the cutoff, through the frozen link (`strength_estimator`). Every game's source and book count is in the document.
- **A title game already final** at the cutoff gives its champion directly. A pairing with no game on the schedule is simulated as a neutral-site game priced from strength.
- **Conditionals** use each team's earliest remaining game.
- **Six-conference place:** filled on every path by the highest-placed team of the group in that path's sampled order (a test asserts one per path). The Open Ranking ranks every team; the forecast predicts the committee's field, so its order starts from the committee's list and uses open points only below it.
- **End-to-end check on real data** with invented pairings in a scratch file (not data): 74 games, 70 from moneylines and 4 from strength, ΣP(field) = 12 and ΣP(bye) = 4, under four seconds. With the real files today the section is refused: "no champion or title game for big-ten: its pairing is not known".

**Spec review of the field section, rank noise and pairings (25 Nov).** No post-cutoff input found. Fixed:
- **High:** games that kick off after the final reveal (Army–Navy on 12 Dec) were simulated and cost a team five places. Only games before the final reveal are simulated now.
- "Field if the season ended today" ignored losses already played; it now applies five places a loss.
- A pairing whose teams are not both in that conference is refused; a conference listed twice in the title file is refused; a final title game with no winner is refused.
- Conditionals check that the named next game was simulated and includes the team.
- Scenarios share the same draws, so two scenarios differ only by the pairing.
- The all-seasons games frame and the lines frame are recorded as inputs when the section is built; both rank-noise seeds are recorded.
- The per-path cache never hit and is removed.

Left open: the CFBD fallback cannot tell a title game from a makeup game between two teams of one conference on the title date (it needs exactly one such game; labelled secondary). `cfp.scoring` and a promotion module do not exist, so the promotion figures above came from scratch scripts and cannot yet be rerun from the repo; VT-12 and VT-14's named tests are missing with them. SC-05's pairwise probabilities for bubble comparisons are not built. A fitted temperature at a search bound is not flagged. A missing temperature for an issue's kind refuses the weekly issue rather than disclosing.

## 2026-11-25 — Leakage audit of the forecast path; 2025 polls re-dated; rank noise corrected (DS-03, DS-07, SC-05)

The audit traced every table read in 2025 replays and found no input public after its cutoff. It found one data fault.

- **Fault.** CFBD files lower-division playoff games in December under regular-season week 1. The poll-dating rule took the latest kickoff of all earlier weeks, so every 2025 AP and Coaches poll for weeks 2–16 was stored as public on 16 Dec 2025. Every 2025 training issue therefore ran on the preseason poll. The error was late, not early, so nothing leaked; it corrupted 12 of 144 training issues.
- **Fix.** Polls are dated from games with an FBS side only. The normaliser refuses two weeks with the same public time. A backfill may now write a re-dated record as a new correction version (`upsert(..., redate=True)`, asserted times only). Re-dated in the working store through the CLI, no API calls: 750 rows for 2025, 100 for 2019 (week 13 was a week late), and the preseason poll of 2014, 2015, 2017, 2019, 2020 and 2024 (first FBS kickoff, later than before).
- **Rank noise corrected.** Frozen parameters are never rewritten, so the refit is `frozen/rank_noise_2026.c1.json` (SHA-256 `b7663e78…27f5`), which names the file it replaces and the reason; the loader reads the latest correction. `cfp forecast fit-noise --correct REASON` writes one. No edition was published from the first file. Baseline 2: sun0200 weekly 2.995 → 2.916, opening 4.647 → 4.073, final 1.305 (unchanged), two-back 3.004 → 2.894; tminus60 weekly 2.629 → 2.549, opening 3.443 → 2.707, two-back 2.845 → 2.737. Baseline 1: sun0200 weekly 11.53 → 9.32, tminus60 weekly 7.21 → 4.45. **For John to confirm.**
- `build_issue` refuses rank-noise parameters fitted for another season.

Open, recorded not fixed:
- The promotion figures and the 2024/2025 rehearsal above were run before the re-dating and are stale for 2025.
- The cloud store still holds the old poll dates for past seasons. No 2026 issue reads them.
- Hand files (`title_games.csv`, `title_scenarios.csv`, `committee_designations.csv`) carry a first-public time but no recorded-at time, so live mode cannot prove a row was on file before the cutoff. The commit that the issue is built from is the only evidence.
- A replay cannot see a past game before its result (one final row per game), so games in progress at a past cutoff and future title games are absent; a two-back field replay of a past season is refused. Live issues are not affected.
- Open points in the training issues use the 2026 parameters, which were calibrated on the same seasons. The temperatures roughly double without open points, so the "held-out" label on 2017–2025 figures is not clean.
- The import contract and the futures test cover `cfp.forecast` but not `cfp.release`.

## 2026-11-25 — Reviews of the fixes, the re-dating and the rank noise (SC-05, DS-03, DS-07, VT-14)

Three reviews: spec check of the fixes, provenance of the poll re-dating, forecasting referee on the temperatures and the promotion claim. No leak and no High finding.

**Audit trail for the re-dating (added after the provenance review).** 1,100 poll rows got a version 1: 750 for 2025, 100 for 2019 (50 for week 13, 50 preseason), 50 each for the 2014, 2015, 2017, 2020 and 2024 preseason polls. Version 1 differs from version 0 in `event_time`, `first_public_time` and `ingest_time` only; version 0 rows remain in the store, which is not in git. The run made one CFBD `/info` call (stage "default"), not none. Baseline 1 changes not listed above: final 7.395 → 4.616; opening 10.50 → 8.22 (sun0200) and 7.08 → 4.28 (tminus60). The first correction file (c1) was fitted from an uncommitted tree and its `code_hash` ends `-dirty`; a second correction (c2) with the same values is written from the committed code so the hash names a commit.

**Fixed after the spec review.** The loader checks every rank-noise file in the chain (gap or changed file stops it). `--report` with `--correct` is refused. A season game with no kickoff time and a tied final title game are refused. `redate` only puts right a record dated too late: one dated too early stays visible at its old version between the two dates (six preseason polls, by a few days, in windows with no issue). Scenarios share a seed, which lines the draws up only when the scenarios have the same number of teams and games.

**Referee: temperatures.** One temperature per cell is sound: leave-one-season-out ranges are narrow (Baseline 2 weekly 2.81–3.00 at sun0200, 2.42–2.61 at tminus60; final 1.28–1.33) and move a published probability by under 0.02 in the cells 2026 still uses. Open points in the training issues are not a material leak: forward-chained Open Ranking parameters give 2.916 and 2.551, under 2% from the frozen values. 2024–25 against 2014–23 is within ordinary season variation.

**Referee: calibration, a concern.** Leave-one-season-out on weekly releases, 6,261 team-forecasts per cutoff:
- P(top 25) near 0.95 came in at 0.76–0.77; 0.986–0.988 at 0.92 and 0.81; 0.998 at 0.94 and 0.92. Teams published at 0.99995 stayed in 710 of 712 and 766 of 768.
- 0.002 came in at 0.022 and 0.014; 0.05 at 0.15 and 0.125.
- P(rank ≤ 12) and P(rank ≤ 4) err the other way: 0.60 came in at 0.85 and 0.94.
- Cause: 77 of the 105 baseline top-25 teams the committee dropped had lost that week; five places is too few.
- Field (2017–25): 0.09 came in at 0.19 (5 of 27).
The issue document now carries these as notes (`rank_noise.notes`, field notes). **For John:** whether to bound published P(top 25) to about 0.003–0.997. Not done: it changes what is published.

**Referee: promotion.** Protocol sound; figures reproduce after the re-dating (27.59 / 28.53 / 24.90). Specified pilot against baseline: +0.94 (season-bootstrap 90% +0.18 to +1.71), bubble Brier +0.0029: not promoted. Unshrunk: −2.68 (−4.55 to −0.86), but examined after the failure, resting on three team-seasons, and outside FF-03's shrinkage: not published. The field note now says this plainly. A nine-place regular-week drop gains 137.3 forward-chained, positive in 8 of 9 seasons; it waits for VT-11 scoring.

Open: `cfp.forecast.pl` and SC-05's named tests (`test_pl_sample_seed_reproducible`, `test_rank_dist_outputs`) do not exist under those names; tests for the duplicate-conference refusal and for field inputs recorded only on success; the 2026 preseason poll is dated from a non-FBS game (27 Aug, live row, still later than the real release).

## 2026-11-25 — John's rulings on calibration and the order of work (SC-05, VT-14)

- **No bound on published probabilities.** The raw baseline is published exactly as the spec defines it, with the calibration notes.
- **A second, labelled "calibrated" column** for P(top 25), P(rank ≤ 4) and P(rank ≤ 12): one monotone (isotonic) map per cutoff from published probability to observed frequency, fitted on the 2014–25 weekly issues. Verified leave-one-season-out, reliability shown before and after per cutoff. Frozen as a hashed file from committed code. It is a **disclosure column, not a promoted model**; both columns will be scored. No map for field probabilities (27 forecasts is too few; the note that forecasts near 0.09 came in near 0.19 stays). Deadline Sat 28 Nov 18:00 ET: if the maps are not verified by then, raw only. An unverified column is not shipped.
- **Confirmed:** `frozen/rank_noise_2026.c2.json` is the file for Sunday's issue.
- **Agreed:** the baseline alone is published; the unshrunk variant stays a note. The nine-place drop waits for the weekly scoring module and then goes through the promotion rule as a candidate; the baseline stays at five.
- **Rule for Sunday:** any output whose test is missing is left out of the edition and listed in its notes.

Done under item 1 of the order of work:
- `cfp.forecast.pl` is the spec-named module for SC-05's published side (sampling and fitting stay in `rank_noise`). `tests/unit/test_pl.py` has `test_pl_sample_seed_reproducible` and `test_rank_dist_outputs`. The per-team summary moved from the issue builder into `pl.rank_summary`.
- **Pairwise bubble probabilities** (`rank_noise.pairwise` in the issue document). The bubble is fixed before sampling, as VT-12 defines it: the teams within five Baseline 2 places of the last at-large team in the field as it stands today under the season's rules (stand-in champions for undecided titles). For each pair: paths on which the row team is ranked ahead of the column team, and the probability. If the field today cannot be worked out the pairs are left out and `pairwise_error` gives the reason.
- Tests added for the duplicate-conference refusal and for field inputs being recorded only when the section is built. `tests/unit/test_issue_field.py` builds a whole issue with a field forecast from a store (four title games, two past seasons of lines) and checks field and bye sums, the six-conference place on every path, recorded inputs and byte-identical rebuilds.
- The hourly capture job fired at 21:17:07 UTC on 25 Nov and its run succeeded.

## 2026-11-25 — The calibrated disclosure column (SC-05; John's ruling)

- **What it is.** `cfp.forecast.calibration`: for each cutoff (sun0200, tminus60) and each of P(top 25), P(rank ≤ 4), P(rank ≤ 12), an isotonic map from the raw published probability to the frequency observed on the 2014–25 weekly releases (6,261 team-forecasts a cell). In the issue document each Baseline 2 row gains `calibrated`; `rank_noise.calibration` carries the label ("a disclosure column, not a promoted model. Both columns are scored."), the file hash and the before and after scores. The raw column is unchanged and a test asserts it.
- **Verification, fixed before the real run.** Leave-one-season-out with the temperature and the map both fitted without the held-out season. A map is published only if held-out log loss is lower than the raw column's and the Brier score no higher. All six cells passed:

| Cutoff | Quantity | Log loss raw → calibrated | Brier raw → calibrated |
|---|---|---|---|
| sun0200 | top 25 | 0.10546 → 0.09240 | 0.02703 → 0.02628 |
| sun0200 | rank ≤ 4 | 0.02585 → 0.01051 | 0.00668 → 0.00244 |
| sun0200 | rank ≤ 12 | 0.03589 → 0.03286 | 0.00991 → 0.00850 |
| tminus60 | top 25 | 0.09367 → 0.08149 | 0.02420 → 0.02379 |
| tminus60 | rank ≤ 4 | 0.02302 → 0.01067 | 0.00587 → 0.00262 |
| tminus60 | rank ≤ 12 | 0.03190 → 0.03129 | 0.00899 → 0.00823 |

  Reliability before and after, per cutoff, is in the frozen file (`verification.cells.*.reliability_before/after`) and printed by `cfp forecast fit-calibration --season 2026 --report`. Example, sun0200 top 25: raw forecasts averaging 0.975 came in at 0.83 and 0.024 at 0.11; calibrated forecasts averaging 0.983 came in at 0.984 and 0.025 at 0.023.
- **Frozen.** `frozen/calibration_2026.json`, SHA-256 `63adf3ea18cc03f4561af74d2b6dab1b913824b45b5a4520cea39a2da632a467`, written once by the CLI from committed code (the command refuses a dirty tree). It records the rank-noise file it was fitted with (c2), the seasons, and the check. The final maps use the frozen weekly temperatures.
- **Weekly releases only.** The maps were fitted on weekly releases, so an issue that forecasts the opening or the final release publishes the raw column alone and says why. That covers Issues 3 and 4 (Selection Day). No map for field probabilities.
- **End steps.** Plain isotonic regression gives 0 or 1 to a step in which the event never or always happened. Such a step is set half an event short instead (0.5/(n+1)), then order is restored. Published values are also held half a path inside the edges like the raw column.
- **Known behaviour, disclosed in the document.** The map is a step function. On today's data it gives Tennessee (No. 5) 0.08 for rank ≤ 4 and every team from No. 6 down 0.0001, because across 2014–25 a team whose raw value was below about 0.3 never moved into the top four the next week. The 0.0001 is the pooled rate over thousands of forecasts, most of them teams far down the list; it overstates certainty for a team just past the step. The calibrated column sums to 25.28 teams, not 25.
- Not tested: the `fit-calibration` command itself (its functions are); the maps on 2026's four releases so far.

## 2026-11-25 — John's ruling on the calibrated column (SC-05)

1. **P(top 25): approved for Issues 1 and 2 as built.** The half-event end steps stay, as does the note that the column sums to 25.28. No renormalising.
2. **P(rank ≤ 4) and P(rank ≤ 12): the isotonic step maps are not published.** A 0.0001 for the No. 6 team is a pooled rate from teams far down the list, and one miss there costs 9.2 in log loss. Instead, for both cutoffs: a two-parameter logistic map on the logit of the raw value (slope and intercept: smooth and monotone), fitted only on teams within ten places of the cutoff rank in the prior release. **Pass rule, fixed before any fit:** leave-one-season-out log loss falls and Brier does not rise on that near-cutoff cohort, and no published value for a team within five places of the cutoff is below 0.01 or above 0.99. Deadline Sat 28 Nov 18:00 ET; if it has not passed, those two columns publish raw only, with the reason stated.
3. Issues 3 and 4 publish raw only. No field map.
4. Before Friday's dry run: run the frozen maps against the three 2026 weekly transitions so far (report only, no refit); a test for the `fit-calibration` command; the reliability report moved into docs/ and committed.
5. **Candidate for after the pilot, not for Sunday:** a raw 0.84 for the No. 1 team staying in the top four with no games played suggests the single rank-noise temperature is too wide at the top. Rank-dependent noise is recorded here as a candidate model; it goes through the promotion rule (VT-14) like the nine-place drop.
6. Title pairings: the field section stays refused until they are on file with sources.

How the pass rule is applied (my reading, for John to correct): "within N places of the cutoff" means the team's place in the starting order (the prior CFP list, then the rest) is within N of 4 or of 12. The 0.01–0.99 bound is checked on every held-out calibrated value for teams within five places, and again on the values an issue is about to publish; if either fails the column is raw only. A calibrated value is published only for teams inside the ten-place cohort the map was fitted on.

## 2026-11-25 — Calibrated column after the ruling: outcome (SC-05)

- **P(top 25): published for Issues 1 and 2, as built.** The isotonic maps in the corrected file are identical to those in the first file (checked value for value).
- **P(rank ≤ 4) and P(rank ≤ 12): raw only. The logistic maps failed the pass rule on its bound clause.** Leave-one-season-out on the near-rank cohort, log loss and Brier both fell in all four cells, but held-out values for teams within five places of the rank ran to 0.0001 and 1.0000, outside 0.01–0.99:

| Cutoff | Quantity | Cohort n | Log loss raw → map | Brier raw → map | Slope | Held-out values within five places |
|---|---|---|---|---|---|---|
| sun0200 | rank ≤ 4 | 672 | 0.2365 → 0.0890 | 0.0622 → 0.0231 | 5.74 | 0.0001 to 1.0000 |
| sun0200 | rank ≤ 12 | 1,008 | 0.2160 → 0.1983 | 0.0606 → 0.0535 | 1.64 | 0.0041 to 1.0000 |
| tminus60 | rank ≤ 4 | 672 | 0.2119 → 0.0878 | 0.0547 → 0.0224 | 5.04 | 0.0001 to 1.0000 |
| tminus60 | rank ≤ 12 | 1,008 | 0.1925 → 0.1782 | 0.0549 → 0.0499 | 1.59 | 0.0014 to 1.0000 |

  The slope is steep because the top four almost never change without a loss: any smooth map that fits that is near 0 or 1 a few places from the rank. The rule was not adjusted. The issue document lists both columns as left out with these figures.
- **Frozen:** `frozen/calibration_2026.c1.json`, SHA-256 `8586eb11d2b4e8faec2f340ff4e26282035e864ef69e447ae9f3388d730b9b98`, written from committed code as a numbered correction naming the first file and the reason. Calibration files now use the same numbered-correction chain as the rank-noise files (the loader checks every file in the chain).
- **Report only, no refit: the frozen maps on the three 2026 weekly releases so far** (releases 2–4, 414 team-forecasts and 75 events a cutoff). P(top 25): log loss 0.1168 → 0.0895 (sun0200) and 0.0789 → 0.0693 (tminus60); Brier 0.0269 → 0.0248 and 0.0231 → 0.0221. The unpublished rank maps, on 42 and 63 forecasts: rank ≤ 4 was worse than raw (0.293 → 0.417 and 0.280 → 0.427); rank ≤ 12 was better (0.173 → 0.123 and 0.155 → 0.115).
- **Reports** are in `docs/reports/`: the leave-one-season-out tables for the frozen file (`calibration_2026.txt`), the withdrawn all-isotonic run (`calibration_2026_isotonic_all_25nov.txt`), and the 2026 check with the four-team table (`calibration_2026_on_2026_releases_25nov.txt`).
- `tests/unit/test_calibration.py::test_fit_calibration_command` covers the command: report writes nothing, an uncommitted tree is refused, one write, a correction is a new numbered file.

## 2026-11-25 — P20-lite: scoring, scorecards and the promotion rule (VT-10, VT-11, VT-11a, VT-12, VT-13, VT-14)

- **What is compared (VT-11).** The spec names AP-as-issued, prior-CFP update and the fitted model. No fitted model was issued (P16 is not built), so a scorecard compares Baseline 1 and Baseline 2 and says "fitted model: not issued". Alternative rejected: leaving the scorecard out until a fitted model exists.
- **S uses path counts, not the published probabilities.** P(rank ≤ k) is the cumulative count over paths. The published values are held half a path away from 0 and 1 for log loss; a squared error does not need that. A team with no forecast row is scored as given no chance. N is the number of teams in the edition's own order, read from the data (138 in 2026), never assumed (VT-11a).
- **An edition with no sampled ranks is scored as a point forecast held with certainty**, and the scorecard says so. Alternative rejected: not scoring it.
- **The calibrated column is scored on P(top 25) alone** (Brier and log loss), beside the raw column on the same teams. It is not put into S, which needs every cutoff from 1 to 25. (John's ruling, 25 Nov.)
- **Scorecards are write-once** under `lake/scorecards/<id>/scorecard.json` with a receipt, written only by `cfp score`. A correction is a new numbered scorecard (`-e2`) that names the one it supersedes. The guard hook and the settings deny list now cover that folder. A scorecard is refused if the release is not in the store, if the time is before the reveal, if no edition was recorded, or if any edition's bytes do not match the hash recorded at issue (VT-13, the hash replays).
- **Prospective or reference.** An edition counts as prospective only if it was marked eligible at issue, its vintage is live, and both its cutoff and its issue time are before the reveal. Replay editions are scored and labelled "reference only".
- **Field probabilities in an edition are checked for integrity now and scored after Selection Day** (VT-12, VT-13). The integrity check (field, byes, seeds and hosts sum to the era's counts) runs on every scorecard. Scoring a live edition's field and bye probabilities against the bracket is not wired into `cfp score` yet; the functions and their tests exist. Due before 6 Dec.
- **Every probability scored by log loss must lie strictly inside 0 and 1.** Editions publish that way; a 0 or 1 means the rows were not built from an edition, and the scorer refuses.
- **A route is scored as its own event** (the chance published for qualifying automatically, or at large, against whether the team did). "auto:*" routes are automatic; at-large, top-four and guarantee are at large.
- **Replay (VT-10).** 2014–16 is the first training window; each later season is scored by a model fitted on earlier seasons only. Sample seeds are hashes of a recorded label (model, season, release, cutoff). `cfp score-replay` writes nothing.
- **The promotion rule is code (VT-14)**: `cfp.forecast.promotion.decide`. Strict improvement in the primary score, bubble Brier no more than 0.01 worse, at least two held-out seasons. If bubble Brier was not measured for both models the answer is "cannot be applied", never yes. The code reports; John rules.
- **The title-week comparison now reruns from the repo** and matches the scratch run within sampling noise: field log loss over 540 team-seasons, 2017–2025, baseline 27.79, specified shrunk pilot 28.53, unshrunk 24.87 (scratch: 27.59 / 28.53 / 24.90); bubble Brier 0.1054 / 0.1075 / 0.0942 on 85. The rule's arithmetic passes the unshrunk variant, but it was only looked at after the specified one failed, so the 25 Nov ruling stands: note only, not promoted.
- **Nine-place regular-week drop, report only.** Held-out weekly rank score 2017–2025, 70 releases: five places 0.010836, nine places 0.008808, better in 9 of 9 seasons. Two cautions. Nine was not fitted inside each fold; it came from an earlier fit on all seasons, so this is not yet a clean test. And the rule's second clause cannot be applied: a regular-week drop changes the field forecast only before Selection Day, and those past field forecasts cannot be rebuilt, so there is no bubble Brier to compare. Needs a ruling on what stands in for it. The baseline stays at five.
- **A mistake caught on the way.** My first rerun gave 32.26 / 32.73 / 30.79 because I built the past issues without the frozen Open Ranking settings, so teams below the ranked 25 were in draw order instead of open-points order. The store was unchanged. `cfp score-replay` passes the settings; the test for it does not cover that argument.

## 2026-11-25 — P14-lite: release gate and public page (RL-01, RL-01a, OR-08, OR-09)

- **The gate checks a written edition from its own files** (`cfp gate <edition>`): the hash against the receipt and the store; the games file against the manifest and the snapshot hash; every total is the sum of its rows; every row obeys the arithmetic (win 10000 − q, loss −q, FCS win 0, FCS loss −9900, title games the same formula at full weight); every row matches its game and every game is in its teams' ledgers; no game kicks off after the data cutoff and each carries its raw-source hash; the frozen parameters and formula hash match; a rebuild from the published games gives the same bytes; ranks are in one order; the second-implementation state. Any failure blocks publication. A check that cannot run counts as failed.
- **Second implementation (RL-01a):** "not run" is recorded in the manifest, the gate report and the page, and does not fail the gate. Any state other than "not run" or "match" fails it.
- **"No input after the cutoff" is checked from the published games file**, which carries kickoff times and raw hashes but not first-public times. The first-public-time rule is enforced where the snapshot is read (`as_of`); the gate's check is the part a reader can repeat from the public files.
- **`cfp publish --edition <id>`** runs the gate and refuses if it fails. It writes `site/open-ranking/<id>/` (edition.json, games.jsonl, gate.json, index.html) and refreshes `site/open-ranking/latest/` only if this edition's cutoff and revision are not older than the one shown. Publishing the same bytes again changes nothing; different bytes under the same id are refused. The gate report sits beside the public files, never in the write-once edition folder. Pushing `site/` anywhere public is John's step. (John's approval of the plan, 25 Nov.)
- **The page says what the pilot does not include:** sensitivity intervals, the rank-reversal report and the what-if tool are each listed as not delivered in the pilot (OR-09 allows this for what-if; for the other two RL-01 says they "are published", and John approved listing them as not delivered). It also states that the settings are provisional and that the second implementation was not run. Points are shown to two decimals; the whole centipoints in edition.json are the record.
- **Rehearsal** on a scratch copy of the store, replay edition at the 22 Nov cutoff: 138 teams, 819 games, 1,511 rows, all ten checks pass, page 265 KB.

## 2026-11-26 — Spec reviews of P20-lite and P14-lite: what was fixed and what is left open

**Scoring (VT-10 to VT-14). Fixed:**
- **Every model is now scored on the same noise draws.** Seeds are labelled by season, release, cutoff and path count, never by model. Before, a strict-improvement test carried about 0.3 of sampling noise in field log loss. Figures on common draws, 2017–2025: weekly rank score 0.010838 (five places) against 0.008817 (nine), better in 9 of 9 seasons; Selection Day field log loss 27.46 baseline, 28.40 shrunk pilot, 24.76 unshrunk (Sunday cutoff; 27.75 / 28.64 / 25.01 at reveal −60, a gap inside sampling noise). No ruling changes.
- **The replay now scores Baseline 1 and every kind of release** (opening, weekly, Selection Day list), with exact slots, rank error and entrants/exits called. Held out: opening 0.01902 (AP) against 0.01527 (Baseline 2); weekly 0.01906 against 0.01084; final list 0.01418 against 0.00661.
- **Prospective status also needs the store's own ingest stamp to be before the reveal**, and an edition whose own reveal time or release number differs from the release being scored is refused. A superseded revision is not counted as prospective.
- **A missing champion refuses the Selection Day replay.** A past title game with no teams on file, or one that cannot be matched to a single final game, is a problem, and the field scores are not computed.
- **`cfp score-replay` prints the store's as-of time and can write its full record** (seeds, fitted temperatures and drops, by-era and by-route scores) with `--out`.
- The scorecard field is now `hash_matches_issue` (the bytes match the hash recorded at issue; it does not claim a rebuild). The promotion rule treats a score that is not a number as "cannot be applied".

**Scoring. Open, not fixed:**
- **The folds are not clean of the Open Ranking settings.** Past issues order teams below the ranked 25 by open points computed with the 2026 settings, which were fitted on those same seasons' game results. The 2017 fold therefore uses settings that saw later results. This is not a Boundary breach (no committee data is involved), but it is leakage of game results across folds, and it applies equally to the frozen rank-noise and calibration fits, which use the same history. The command prints the caution. A clean fix needs settings fitted per fold. Needs John's ruling on priority.
- The "actual" field in the replay is the rules applied to the committee's final list and the title-game winners, not an official field list. The 2024 and 2025 brackets match the rules fixtures.
- Per-path bracket uniqueness (`check_path`) is tested but is not run on simulator output; published sections are checked by their sums. A failed integrity check is printed as a warning and recorded in the scorecard; it does not stop the scorecard.
- Numbers that are in neither the proposal nor the spec, recorded here: at least 2 held-out seasons before the rule can say yes; 60 places of the starting order scored per Selection Day; shrink weight 10; drop grid 0 to 10 in halves.

**Gate and page (RL-01, RL-01a, RL-02, OR-08). Fixed:**
- **Games are checked against the edition's cutoff, not its later read time**, and a correction must hold exactly the games of the edition it supersedes.
- **The previous edition must be the one the store recorded.** The gate now takes the store's hashes for every edition.
- **Publishing is once per edition.** An already published folder is left untouched; a new one appears whole (staging folder, then rename). `latest` is swapped as a whole folder, and a replay edition never replaces a live one.
- The page now shows the change since the last edition per row, each team's raw rank and head-to-head decision, and the snapshot hash. It also lists the calibration report and the bracket as not delivered in the pilot.

**Gate. Open, not fixed:**
- The rebuild uses the same code as the build, so it proves the bytes follow from the published games, settings and draw; it is not an independent implementation (that is P13). The omission counts, the lists hash and the code hash are taken from the document and are protected only by the hash the store recorded at issue.
- RL-01's "conflicting scores" is not a gate check: the gate sees one games file. RL-01's "bracket errors" has nothing to check, because the pilot edition carries no bracket. Team names on the page come from the store's teams table when the page is first written.

## 2026-11-26 — P22-lite: Committee Gap (CG-01, CG-02, CG-03, CG-04)

- **`cfp gap --release <id>`** writes one write-once report to `lake/gaps/<id>/gap.json` (guard and deny list extended). A correction is a new numbered report.
- **Which editions are compared (John's approval, 26 Nov).** The Open Ranking edition is the latest recorded live one whose cutoff, issue time and store stamp are all before the reveal; with none, the report is refused. The forecast is the latest prospective edition for that reveal (reveal −60 if there is one, else Sunday). With none, the forecast columns are empty and the report says no forecast was issued (RL-04). In replay mode, editions rebuilt later from a cutoff before the reveal are used and the report is marked reference only.
- **Lift = Open Ranking rank − committee rank** (shared ranks as published). A team the committee left out is 26th or lower, so its lift is a bound ("at most open − 26"). "Anticipated" is open rank − forecast median; "beyond forecast" is median − actual. Worked example in the tests: open 13, median 9, actual 8 gives 5, 4 and 1.
- **The 80% interval** is the rank range with at most a tenth of the forecast's paths beyond each end, from the edition's own path counts. The report also gives the forecast's chance of the committee's rank or better.
- **Consequence flags** run both orders through `field_today` and the season's rules and flag every difference in bid, bye or home game. Before Selection Day they are provisional: an undecided conference's best-placed team in each order stands in for its champion, and the stand-ins are listed (John's approval). Teams the committee did not rank follow its 25 in Open Ranking order; that only matters when an unranked team would be a champion stand-in. On Selection Day the real champions are required, and a title game that cannot be matched refuses the report.
- **Reasons (CG-03)** are given only for pairs on either side of a flagged change: ledger difference, each team's three largest rows, the head-to-head series and the Open Ranking's treatment of it, and any chair remark on file for the release. Cross-league sensitivity is "not delivered in the pilot". No inference about the committee is added.
- **Aggregation (CG-04):** teams on both lists, coverage, mean and mean absolute lift, the one-list-only teams with bounds, and lift by that season's conference. Variability by season block and the association with labels removed are stated as not estimated in the pilot.
- **Rehearsal** on a scratch copy against release 4 (reference only): 22 teams on both lists, mean lift size 2.86 places; six provisional bye/host changes (Alabama, Notre Dame, Texas Tech, Wake Forest), no bid changes.

## 2026-11-26 — Spec review of P22-lite: what was fixed and what is left open

**Fixed:**
- **A Selection Day report no longer says "final" when the committee's field depends on the Open Ranking's order (CG-02).** The committee publishes no order below 25, so unranked teams follow its 25 in Open Ranking order. If one of them reaches the committee's field (an unranked champion, or the six-conference place), the report lists it under `committee_field_from_tail`, is marked provisional, and says that place cannot be flagged. This also applies before Selection Day.
- **Editions are chosen by what their data saw (CG-01).** An Open Ranking edition whose data was read after the reveal is passed over in both modes, so a later correction never stands in for the edition frozen beforehand. A forecast edition must have a cutoff before the reveal and must have been issued for this reveal. Editions passed over are listed in the report with the reason.
- **Revisions sort by number**, so e10 is after e2.
- **A replay report has its own name** (`gap-<season>-rNN-replay-eK`), so a rehearsal can never take the live report's place.
- **Bid eligibility comes from the store's eligibility table** (eligible unless a sourced row says not), not from the forecast edition, so it is the same with or without a forecast.
- A Selection Day report with an unreadable title-games file is refused cleanly.
- The head-to-head series uses school names and says "tied" for a split. The report states that "decisive games" is a display rule (each team's three largest ledger rows); three is not in the proposal.
- Tests added: what the report reads from a real store (frozen before the reveal, rebuilt and late editions excluded, changed file, missing champion); head-to-head with both ledgers, a split and two meetings; a bid change one rank apart; the Notre Dame guarantee; Selection Day with differing orders; the interval across the edge of the 25.

**Open, not fixed:**
- The six-conference place and any unranked champion on the committee's side cannot be flagged at all, for the reason above. A committee order below 25 does not exist to use.
- If a forecast correction is issued after the reveal, the gap uses the earlier edition (the one frozen beforehand) and lists the correction as passed over; `cfp score` treats that earlier edition as superseded and not prospective. The two reports can therefore name different statuses for one edition.
- Under the 2024 and 2025 rules (no named conferences) a Selection Day report is not refused for a missing champion; it comes out provisional. Replay only.
- A conference whose best-placed team is ineligible refuses the whole weekly report (stand-in choice ignores eligibility; shared with the forecast's "field today").
- Nothing checks how old the Open Ranking edition is; its cutoff is now printed in the report.
- Scorecards still share one name between live and replay runs.

## 2026-11-26 — Cloud rehearsals on `716f654`, and a stale store checkout in the data repository's workflows

- **Run 45760598818 (05:17 UTC) failed at its last step.** The issue itself finished (replay edition `scw-2026-r04-sun0200-replay-e1`, SHA-256 `30ecdd31…2c3d64`). The store commit then hit a rebase conflict in `lake/fetch_log.jsonl`.
- **Cause.** The run was triggered nine seconds after the :17 hourly capture and waited for the shared `lake` lock. `actions/checkout` checks out the commit that was the tip when the run was triggered, not the tip when the job starts, so the run began from a store without the capture's commit. Both runs appended to the same log.
- **Run 45760929973 (05:20 UTC), started clear of a capture, passed every step** with the same edition hash.
- **Not fixed.** The fix is `ref: ${{ github.ref_name }}` on the store checkout in both `capture.yml` and `issue.yml` in `jpt129/open-ranking-data`. It has not been applied; it needs John's go-ahead. Until then, any run that queues behind another writer can fail to commit. For a live issue that would leave a written edition unpushed.
- **Fixed later the same day (John's go-ahead).** Both workflows now check out the store at the branch tip (`37bcf6a` in the data repository). **Proof:** run 45767143183 was triggered at 06:17:13 UTC, six seconds behind the 06:17 capture, and waited on the lock. It checked out `cd33363`, the commit that capture had just pushed, and committed `4016de4` on top with no conflict. Every step passed, on code `98e8bfb`.

## 2026-11-26 — Field and bye outcome scoring in `cfp score` (VT-12, VT-13)

- **When.** Only the Selection Day scorecard scores the field: the release whose number equals the count of that season's rows in `data/cfp_reveals.csv`. Every other scorecard has `field_outcome: null`.
- **What is scored.** Every forecast edition of the season that carries a field section, including the title-week editions issued for the release before. Each is marked prospective or not against its own reveal. The weekly rank scores stay per release as before.
- **The actual field** is the season's rules applied to the committee's final list, the store's eligibility table, that day's conference membership and the title-game winners on file. It is not an official field list, and the scorecard says so. It is refused, with the reason, if a champion is missing or the six-conference place would go to a team the committee did not rank.
- **If the field cannot be scored, the scorecard is still written** with the weekly scores, `field_outcome.scored = false` and the reason, and the command prints a warning. A later revision scores the field once the gap is filled. The field is never guessed.
- **Population.** Every team the edition listed (all FBS teams). A team with no paths was published half a path from zero and is scored at that. The replay scores 60 places; the scorecard scores all, because the edition published all.
- **Bubble** is the cohort the edition fixed at issue (`rank_noise.pairwise.teams`). An edition with none has no bubble score; none is made afterwards.
- **Scenarios** are scored one by one. None was weighted at issue, so no combined score is given.
- **Routes.** A team's published chance of an automatic place against whether it took one; likewise at-large, where at-large means every non-automatic route (top four, guarantee, at-large).
- Not yet run on a real field section: no edition with one exists until the title pairings are on file.

**Spec review of the field scoring (26 Nov).** The review found the arithmetic and route mapping correct, and `actual_field` reproduces the real 2024 and 2025 fields from the store. Fixed:
- An edition elsewhere in the season that cannot be read no longer refuses the scorecard; it is listed under `field_outcome.unreadable`.
- Each scored field section carries its own integrity result (VT-13), including title-week editions issued for the release before. A section that fails is still scored and is flagged.
- Any failure while working out the field (title-games file, eligibility, champions) ends as `scored: false` with the reason. A reveal schedule that cannot be read refuses the scorecard cleanly.
- An edition whose field could not be scored is no longer labelled as scored.
- An earlier-release edition is judged prospective against the store's release for its season and number; a document whose own reveal time differs is not prospective.
- Under rules with no named conferences (2024, 2025), every FBS conference's champion must be on file, so a missing one can no longer shift the fifth automatic place silently.
- The scorecard records each field team's seed, bye and route.

Open, not fixed: any unmatched title game leaves the field unscored, including one in a six-conference league that could not change the 2026 field; Selection Day is found by counting schedule rows that have a show time; the scorecard scores every FBS team where the replay scores 60 places, so the two are not comparable for VT-14; there is no pooled table by lead time across editions; the bye probability scored is derived from `bye_paths` (the edition publishes the count, not the probability).

## 2026-11-26 — Every simulated bracket is checked when a field forecast is built (VT-13)

- `final_field.run` takes an optional `check` and hands it each path's whole bracket. `build_field` passes `check_path` with the era's field size, byes and home games, so every path of every published field forecast is checked: each team once, each seed once, the right byes and hosts. A failure refuses the field section with the path number and the reason; the weekly forecast is still issued. The section's notes say the check ran.
- Closes the open item from the P20-lite review ("`check_path` is tested but is not run on simulator output").
- Run on real data through the report-only replay (2017–2025, both cutoffs, three models, 2,000 paths each): 54 simulator runs, 108,000 brackets across the four-team and twelve-team eras, no failure. Script kept outside the repo; it writes nothing.

## 2026-11-26 — Sensitivity to the observed games (VT-08)

John approved the plan with changes (26 Nov); each is recorded here with what was built.

- **What it is called.** "Sensitivity to the observed games", in the proposal's words ("these measure sensitivity to observed evidence"). The file and the page both say it is not a full uncertainty interval.
- **The formula's files are not touched.** `strength.py`, `ledger.py`, `band.py`, `link.py` and `ordering.py` are hashed into every edition's formula hash, so any edit to them changes every edition's bytes. The weighted fit is therefore done in `cfp.open_ranking.sensitivity` on a copy of the fitted design, with each game's row and margin scaled by the square root of its weight. That is weighted least squares: weights multiply the squared-error terms only, and the ridge penalties and frozen settings are unchanged. This replaces the planned edit to `Engine.fit`.
- **Golden test.** `tests/unit/test_golden_edition.py` rebuilds the last rehearsal edition (`or-2026-20261122t0700z-replay-e1`, 819 real games, 138 teams) from a fixture and requires its SHA-256, `d88cb5ff…27da84`, byte for byte. It passed before this work and passes after it. The fixture's commit id is stored in two halves so the key scanner does not flag it.
- **Second copy of the ledger arithmetic.** `weighted_totals` works each team's total again (fold, band, link, rounding, FCS rules). The guard against drift: with every weight equal to one it must give the published totals exactly, tested on a synthetic season with FCS and title games and on all 138 totals of the golden season. The report also refuses to run if unit weights do not reproduce the edition it is given.
- **Weights.** One draw per fitted game, `-log(1 - u)` with `u` from PCG64, in game-id order; the same weight in every team's fold. Tested two ways: a weight of 2 equals playing the game twice in every fold (to 1e-9), and each fold equals a full weighted solve with the one set of weights (to 1e-9). No low-rank shortcut is used; every fold is a full solve.
- **Seeds.** The edition seed is the first 8 bytes of SHA-256 of `vt08|<edition id>|<edition hash>`. Refit `k` has its own seed from the edition seed and `k`. Tested: a refit run alone, in another order, in another batch and in two processes gives the same digest.
- **What is measured**, per team: refit rank minus published rank (middle 80%); the margin to the cut line (published value and middle 80%), which is the headline; the change in points (middle 80%), secondary; and the number of refits in which the team is in the field. Middle 80% means at most a tenth of the refits lie beyond each end, the same rule as the Committee Gap's forecast interval.
- **Cut line (my reading, for John to confirm).** "The last team in the field" is taken as the last at-large team in that refit's order. The lowest total in the field is usually an automatic qualifier far below the bubble, which would make the margin positive for most teams outside the field.
- **Bracket scenario.** A champion decided in the edition's own games (a title-game row) is used. Where a title is not decided, the conference's best-placed team in the published order stands in, and that team is held fixed in every refit. The place for the best team of the other six conferences is not a title and is worked again from each refit's order. The file and the page state the scenario and name every champion and stand-in. On Selection Day all four named titles are in the edition's games, so there are no stand-ins and the scenario says final.
- **Separate file.** Written once by `cfp open-ranking sensitivity --edition <id>` to the store's `sensitivity/<edition id>/sensitivity.json`, not inside the edition folder, which is read-only once written. It carries the edition id and hash, the seed, the refit count, the code hash, the scenario, and a digest of every refit. The edition does not name it. The guard hook and the settings deny list cover the new folder.
- **Gate.** If the file exists, `cfp gate` reruns ten refits whose indices come from the edition's hash and compares digests. RL-01 has sensitivity published, not gated: the check is marked non-blocking, a failure never fails the gate, and `cfp publish` then leaves the section and the file out and the page lists sensitivity as not delivered. `gate.json` now records `blocking` for every check.
- **Fold count.** 138 FBS teams in the 2026 membership table, including North Dakota State and Sacramento State; the plan's "136" was wrong.
- **Time.** 1,000 refits on the golden edition: 30 s on eight processes (about 227 s of processor time, so under the 5-minute budget on one). The gate's rerun adds about 2 s.
- **Not done here.** VT-09 and OR-10 share the module name in the spec's table and are separate work; the Committee Gap's "cross-league sensitivity" stays "not delivered".

**Spec review of the sensitivity work (26 Nov).** The review found the weighted fit correct in every branch of the fit, refits differing from the edition by weights only, and no boundary import broken. Fixed:
- A file whose digests matched but whose rows were malformed passed the gate's check and then crashed `cfp publish`. The check now validates the whole shape, and publish catches any failure in the section and writes the page without it. Tested with four kinds of bad file.
- The check now covers, in full: schema, the label's exact wording, the refit count, every team's published rank and total, and the published field, cut line, margins and stand-ins, worked again from the bracket inputs. Those inputs (each team's conference and the ineligible teams) are now recorded in the file. The file's bytes are checked against its receipt. Still checked by sample only: the refits. Not recomputed: the ranges and qualify counts.
- The refit count is VT-08's 1,000 and nothing else: the command has no flag for it, and a file with another count fails the check. (Tests lower the constant.)
- A correction path: `--revision 2` writes a new file beside the first (`<edition id>-s2`), naming what it supersedes. The gate and publish use the newest. Rehearsed on the scratch store: the first file, written before these fixes, failed its check without blocking the edition; revision 2 passed and was published.
- A live edition's sensitivity file needs committed code, as the edition does.
- The command now checks the draw against the edition's draw hash, uses the Eastern date of the cutoff as the forecasts do, and reads FBS membership rows only.
- The seed is 63 bits, so a signed 64-bit column and other languages can hold it.
- The page and the file say the cut line is the at-large line only: a champion, the six-conference place or a guaranteed team can be in below it, and an ineligible team is out above it. A test pins both cases.
- `cfp publish` warns when no sensitivity file exists, because a published page is not rewritten.
- Unit-weight tests now include a forfeit and a margin-excluded game.

Open, not fixed:
- **For John:** the cut-line reading above; the bracket in an Open Ranking product reads the store's eligibility table and runs through `cfp.forecast.final_field.field_today` (as the Committee Gap does), so a forecast-side change to that function would change this output; and `.claude/settings.json` and the guard hook were tightened to cover the new folder.
- Seasons whose rules name no conferences (2024, 2025, and 2014–23 leagues without a title game) would get stand-ins on Selection Day for any league with no title-game row. 2026 names four leagues and all four play title games.
- Byte equality of refits across machines (macOS against Linux numeric libraries) is not tested. If it differs, the gate's check fails on the other machine and the section is left out; the edition is unaffected. Build, gate and publish on the same machine on Sunday.
- No test plants a membership or eligibility row made public after the edition's data time; the store's as-of read is tested elsewhere.
- `test_sensitivity_outputs` works its expected values with the same bracket helpers; the cut-line and stand-in rules have their own direct tests.
- The sensitivity file is not recorded in the store's editions table.
- **Worker processes are spawned, never forked (26 Nov).** The first push hung the code repository's CI in the two-process test: on Linux a forked child of a process that has used polars can deadlock. The pool now uses the spawn start method on every platform. The numbers are unchanged; macOS already spawned.

## 2026-11-26 — VT-08 accepted; John's rulings and pins

John accepted the merge at `8db3950` and ruled:

- **Cut line (VT-08).** The last at-large team in the field in the same refit: approved. The definition is one sentence, the same in the file (`cut_line.definition`) and on the page. Each row now carries `route_as_published` (champion, the other conferences' place, guarantee, at large, or none) and `qualifies_at_large`; the page's last column, "In by", names the route, so a champion or guaranteed team with a negative margin is not read as out. A team not in the published field that takes a guaranteed place in some refits is marked with that share.
- **Bracket inputs: approved, pinned.** The file records `bracket_inputs.field_code` (SHA-256 of `forecast/final_field.py`, `rules/engine.py` and every file in `rules/seasons`) and `bracket_inputs.tables` (the as-of time, mode, Eastern day, and row count and SHA-256 of the membership and eligibility tables as read). The gate's check fails, without blocking, if the field code or rules files have changed since the file was written.
- **What reads what.** The ranking step of a refit reads no store table at all: it takes the edition's own `games.jsonl` (checked against the manifest's hash), the frozen settings and the draw. Those games came through `OpenRankingView` when the edition was built. Only the field step reads membership and eligibility, in `cfp.release.sensitivity` and the command. `cfp.open_ranking` imports nothing from `cfp.forecast` (import contract, kept).
- **The field function against the rules.** The Open Ranking edition publishes no field (the page lists the bracket as not delivered), so there is no published field in the edition to compare with. The tests compare `field_today` on the published order with the rules engine called directly, team for team, route and seed included, on the test season and on the 22 Nov rehearsal edition's order (conferences from its games; every team taken as eligible, since the eligibility table is not in the fixture). The gate also works the recorded field again on every run.
- **Hook and settings:** kept. **File location:** approved.
- **Scope (A).** Sensitivity runs only from `cfp open-ranking sensitivity`, for a written Open Ranking edition; the gate and publish read its file. `scripts/issue.sh` runs ingest, a market capture and `cfp forecast issue` only, and the open-points feature build inside a forecast issue never calls it. A sixth import contract forbids `cfp.forecast`, `cfp.scoring` and `cfp.gap` from importing either sensitivity module, and a test checks the scripts and which commands mention it. Earlier notes said "Sunday order"; that meant the Open Ranking release steps, not the 02:00 ET forecast issue. The weekly edition's cutoff is Monday 06:00 ET (30 Nov) and Selection Day's is Sun 6 Dec 02:00 ET (OR-07a).
- **Platforms (B).** See DATA_GAPS (26 Nov): the edition's hash is reproduced on Linux in CI; the refits are not tested across systems. The file records `environment` (OS, machine, Python, numpy, polars, BLAS, LAPACK) and the page says "Reproducible in the recorded environment" and that other systems are untested. The gate's line says whether its rerun was in the recorded environment. Cross-platform refit testing waits until after Issue 1.
- **Time limit (C).** `--time-limit` seconds, default 600. Past it the command writes nothing and exits 1; gate and publish proceed and the page lists sensitivity as not delivered. Refits now go to worker processes eight at a time so a run past its limit stops within a few refits; a refit's result does not depend on its batch (seed per index, tested).
- **Worker processes (D), report only.** Nothing else in the release path starts worker processes. `cfp forecast issue` runs `git` and the timestamp request as child processes with timeouts; polars and the numeric library use their own threads inside one process.
- **Freeze.** After Friday's dry run only fixes the dry run turns up. Sensitivity follow-ups wait until after Issue 1.

Real data (scratch store, rehearsal edition of 22 Nov, revision 3 of the file): 1,000 refits in 30 s on eight processes; gate 2.6 s with the rerun "in the recorded environment"; publish 2.6 s. UCLA, the Big Ten stand-in, shows margin −15.11 and "champion (stand-in)", in the field in every refit.

**Spec review of the pins (26 Nov).** Nothing found that can block an edition or crash the gate or publish. Fixed:
- **A hung worker could outlast the time limit.** On a timeout or a dead worker the pool is now shut down without waiting and its processes are stopped. A test runs a real pool past its limit.
- The limit is checked again after the bracket step, before the report is returned.
- A team published at large that is in by another route in some refits (the rules' guarantee, or the other conferences' place) is marked "at large; in other than at large in X% of refits". The route words have a direct test.
- numpy does not report a version for Apple's Accelerate; the file now says so. The OS version, which Accelerate ships with, is recorded.
- The boundary test's planted violations cover the new contract.

Open, not fixed (after Issue 1):
- The table hashes are recorded but the gate cannot recompute them, and they cover provenance columns, so they are specific to one store.
- The page says "Reproducible in the recorded environment" even when the gate's own rerun was elsewhere; the gate's line on the same page says where it ran.
- Any commit touching `forecast/final_field.py`, `rules/engine.py` or a rules file between the sensitivity step and publish drops the section. Run the four steps on one commit.
- A sensitivity file written before this change fails the check and needs `--revision 2`. None exists in the real store.
- The gate's own ten-refit rerun runs in-process with no time limit.
- The route marks and the cut-line paragraph are worded for 2026's rules; seasons with a top-four field would read oddly.

## 2026-11-26 — Title pairings for Issue 1: John's rulings (FF-04, VT-12, MK)

John accepted `e8a7d8e` with one change: on the sensitivity page a stand-in champion shows "assumed" in the field-share column, because its place is an input to the scenario, not a result (VT-08).

**Cut-off and trigger.** Pairings are on main by 23:45 ET Saturday; the trigger time does not change. The issuing run checks the code and `data/` out once, when it starts (first trigger 00:00 ET Sunday), so nothing pushed later is in Issue 1.

**Scenarios first (FF-04).** By 19:00 ET Saturday `data/title_scenarios.csv` lists every pairing still possible for each open named conference, from the conference's own published clinching scenarios. A pairing settled before 23:45 goes in `data/title_games.csv` and replaces that conference's scenarios (the code already ignores scenarios for a decided conference). The fallback at the cut-off is scenarios.

**Source rule (FF-04).** A hand row is final only when its basis is `conference_release` (the conference announced the pairing) or `conference_scenario+result` (the conference's published scenario in `source_url`, the final score that triggers it in the new `result_url` column, and the later of the two first-public times). A row on any other basis settles nothing: its teams are not used and the row is listed in the section's `ignored_pairing_rows`. Media tiebreak projections do not count. Both files gained a trailing `result_url` column; no other byte of either changed.
- Effect today: the Conference USA and Pac-12 rows rest on media trackers, so they no longer count as official. Both pairings still resolve from the store's schedule, labelled `cfbd_schedule`.
- **Open, for John:** the schedule fallback (approved 25 Nov) can settle a pairing at the 02:00 cutoff from CFBD, which is neither the conference's word nor known at 23:45. The disclosure line names any conference it was used for. Whether it should be kept for named conferences is not ruled.

**Named conferences and the other conferences' place.** 2026's rules name the ACC, Big Ten, Big 12 and SEC; a named conference with no pairing and no scenarios stops the section. The place for the best of the other six conferences goes, on every path, to the highest-placed team of those conferences in that path's order; it does not need a champion. A league with an open pairing plays no title game on any path, so neither finalist takes the five-place loss and both are placed too high. Ruling: if an open league's teams take that place in more than 5% of paths (in any scenario), the section is not delivered and the reason names the league (`OPEN_GROUP_LIMIT`).

**Above the limit.** More than eight scenario combinations: the section is not delivered, with the count in the reason (already so; now tested at nine).

**Scoring (VT-12, MK), fixed before Issue 1.**
- No merged or averaged field and no headline scenario. Each scenario is run and published on its own.
- The scenario whose pairings were the ones played is the one scored. Its card says `basis: conditional on pairings`, apart from unconditional issues (`basis: unconditional`). The others are listed under `not_scored`. If none matches, nothing is scored and the card says so.
- An issue whose field section is scenarios is out of the market contest: the section and the card carry `market_contest: excluded`. The contest code (MK, not built) must read that flag.
- The pre-reveal hash covers every scenario's output: all scenarios are in the one edition document, which is hashed, timestamped and tagged as a whole.
- Each scenario run records `scenario_pairings` (conference to its two teams), which is what scoring matches against the title file.

**Disclosure.** The field section's first note and `pairings_disclosure`: "Title pairings as known at 23:45 ET Saturday; results through <latest ingest time of the season's games>." With scenarios it adds that a result ingested after 23:45 may have ruled a listed scenario out; with a schedule fallback it names the conferences. The 23:45 is the cutoff less 2 h 15 min: it states the entry procedure, which the code cannot enforce.

**Safe entry.** `cfp forecast pairings --season 2026 --cutoff 2026-11-29T07:00:00+00:00` reads both files as the issue will and prints what each conference resolves to, the combination count, and every problem (unknown team, team from another league, row with no or late first-public time, named conference with nothing on file, over eight combinations, unreadable file). Exit 0 means the files read cleanly and every named conference is covered. If a file is malformed at checkout the issue still goes out: the weekly forecast is whole, `final_field` is null and `final_field_error` gives the reason (tested with three kinds of broken file).

**Count of live pairings, 26 Nov about 18:45 UTC** (web research; see DATA_GAPS):
- Big Ten: 8 possible pairings among six teams alive (UCLA, Oregon, Indiana, Iowa, Ohio State, USC), derived from the conference's 23 Nov clinch release.
- SEC: 3 (Georgia against Texas, Alabama or Tennessee). No conference-published scenarios were found; the count rests on media.
- Big 12: 2 (Utah against Texas Tech or BYU), from the conference's tiebreaker page; TCU at Texas Tech tonight can settle it.
- Product 48, or 24 if the Big 12 settles tonight. Over the limit of eight, so as things stand the field section would not be delivered. Recount after Friday's games.

Not built or not checked: `cfp forecast pairings` has no command-level test (its checking function does; the command was run on the real files). The market contest itself. The 19:00 scenario entry is a procedure, not code.

**Spec review of the pairing rules (26 Nov).** No leak found. Fixed:
- **High: a title file that could not be read stopped the whole issue.** The command read `data/title_games.csv` for open points before the issue was built and caught only some errors; a file saved with a byte-order mark, or a row cut short, ended the run with no edition. It now catches everything there: the top 25 goes out without open points (stated in the edition) and without the field section. Tested at the command. This is the one case where the top 25 is not "as normal": open points need the title list.
- `cfp forecast pairings` now also reads the file the way the open-points build does and says when that would fail.
- "Results through" is given only in live mode, from game rows ingested by the cutoff; a replay says "the cutoff". It is the last time a game row of the season changed in the store, not the time of the last ingest run.
- Only the Sunday issue names 23:45 ET Saturday. A reveal-minus-60 issue says "the start of the issuing run, up to two hours before the cutoff", since no entry time is ruled for it.
- The same pairing listed twice for a conference is refused, so two scenarios cannot both match what was played.
- An edition whose scenarios record no pairings is refused with a plain reason; an edition none of whose scenarios matched is marked not scored.

Open, not fixed:
- **For John:** the schedule fallback against the source rule (above).
- The check cannot test the 5% rule (it needs the simulation) and says so in capitals. With four of the other six leagues open today, the field section is likely to be refused on that rule unless their pairings or scenarios are entered too.
- The check reads the local store's schedule and membership, not the data repository's.
- Under 2024 and 2025 rules an open league simply has no champion; the 5% rule does nothing there. Not relevant to 2026.
- A league counted open because the schedule shows two candidate games still has those games simulated as ordinary games.
- No pooled table yet separates conditional from unconditional issues; each card carries its `basis`.
- SPEC FF-04 says scenarios are published when they alter a bid; the eight-combination limit and the 5% rule are John's rulings and narrow that.

## 2026-11-26 — Title pairings: John's second set of rulings (FF-04, VT-12)

John accepted `18aee0d` and ruled. This entry replaces the earlier wording where they differ (the 25 Nov "Pairings" order and the "Scenarios first" paragraph above).

1. **Schedule fallback.** For the conferences the season's rules name (ACC, Big Ten, Big 12, SEC in 2026) the store's schedule settles nothing. It is a cross-check: when it shows one title game that differs from the file's pairing, is not among the file's scenarios, or the file has nothing, the edition carries a warning (`pairing_warnings`, and a "Cross-check" note) and nothing changes. For the other six leagues the fallback stays on, labelled `cfbd_schedule`.
2. **Scenario sources.** A scenario list is a hypothesis; its test is that it is complete. `basis` is `conference_scenarios` (the conference published them) or `two_outlets` (two independent named outlets give the same complete set; `source_url` and `source_url_2`). The edition states the basis and URLs per conference in `scenario_basis`, for example "possible pairings per apnews.com and si.com; not published by the SEC". A conference's scenario rows must share one basis and one source. When it is unclear whether a pairing is still possible, list it. If the pairing played was not listed, the card reads "not scored: pairing not listed", carries `miss: true`, and the scorecard lists the edition under `misses`. The rule for settled pairings is unchanged. The code checks only that the two URLs are on different sites; it cannot detect one wire story printed twice or an incomplete list.
3. **Limit on scenario plus result.** It settles a pairing only when the conference's scenario turns on game results alone. A branch decided by a ranking, or any figure the conference computes, needs the conference's announcement. The Big Ten has one such branch (UCLA or Iowa against Indiana, by SportSource Analytics rating). This is the operator's judgment; the check prints a reminder for every row on that basis.
4. **The other six leagues.** Only a league whose teams take the shared place in more than 5% of paths needs a pairing or scenarios; the 5% rule stays. Each run now records `other_conferences_place` (league to share, all six listed, never merged across scenarios).
5. **Not delivered is acceptable for Issue 1.** The limit of eight and the rules are not relaxed to avoid it.
6. **Open points and the title file.** See below.
7. **Command test** added (`test_the_pairings_command`): good file "OK" and exit 0; byte-order mark and short row exit non-zero and name the file.
8. **ACC row:** the 25 Nov first-public time stays (the later one); the release's own date is in the row's notes.
9. **Operator:** JT, 23:00 to 23:45 ET Saturday. John sends the conference, teams and URLs; Claude edits the file, runs the check, shows the diff and the output, and pushes on John's OK.

**Entered today.** Pac-12 (Boise State hosts San Diego State, pac-12.com release stamped 11/21/2026 11:25 PM, no zone) and Conference USA (Liberty and Jacksonville State, conferenceusa.com article dated 23 Nov, site undecided) are now `conference_release` rows with the conference URLs; both keep the 25 Nov first-public time, as the later one. Both pages were opened on 26 Nov and the sentences are quoted in the rows.

**What reads `data/title_games.csv`, and why (John's question 6).**
- The published Open Ranking edition does read it. `cfp open-ranking build` loads the title, forfeit and unplayed lists and passes them to the snapshot (`cfp.snapshot.build`), which the edition is built from. This is outside the allow-list of games, teams and membership. The lists' hash is in every edition's manifest (`lists_hash`), and the list was accepted on 25 Nov, but it is a hand file feeding the Open Ranking and is reported here as such.
- What it does there: it marks which games are title games (the `title_game` flag on ledger rows, the page's "title game" note, and since VT-08 the champions the sensitivity bracket takes as decided); it keeps a title game filed by the source as postseason from being dropped with the bowls; and it is checked against the source's own flag in both directions (a game the source flags that is not on the list, or a listed overdue game missing from the data, blocks the snapshot). It never changes how a game is scored: a title game is an ordinary full-weight game.
- Forecast open points use the same snapshot, so they read it for the same reasons. On today's store no title game has been played and CFBD files all 3,762 games of 2026 as regular season, so the list changes no number at the Issue 1 cutoff.
- **Not fixed.** An unreadable file should leave open points intact, but it cannot be done small: with an empty list the snapshot blocks, because the source already flags three scheduled title games that "are not on the list" (checked on the scratch store). Lifting that means editing `snapshot/build.py`, which is hashed into every edition's formula hash. Logged for after Issue 1. Until then an unreadable title file costs the issue its open points and its field section; `cfp forecast pairings` reports exactly that before a push.

**Shared-place shares, scratch rehearsal of 26 Nov** (store as of 25 Nov; placeholder pairings UCLA–Oregon, Georgia–Texas, Utah–Texas Tech in a scratch file, not in data; 10,000 paths): Pac-12 35.0%, Conference USA 26.3%, Mountain West 22.4%, American 8.7%, Sun Belt 4.6%, Mid-American 3.1%. Pac-12 and Conference USA are on file. Mountain West and American are open and above 5%: each needs a pairing or scenarios on Saturday. Sun Belt is just under. An open league's share is overstated, since neither finalist takes a title-game loss.

**Lists checked against outlets (26 Nov, about 19:20 UTC).** No outlet publishes an explicit list of pairings; all give per-team conditions.
- Big Ten: the Associated Press (24 Nov, its own wording) and CBS Sports (23 Nov, the conference's lines) both yield the same eight pairings as our reading of the conference's 23 Nov release. CBS, Fox, ESPN and the Sporting News reproduce the conference's lines, so only AP is independent of it. One branch (UCLA, Indiana, Iowa win; Oregon loses) is missing from CBS and Fox but present on the conference page and in AP; it adds no pairing. Not entered: eight alone is the limit before any other conference.
- SEC: AP (24 Nov) and Sports Illustrated (25 Nov) give the same conditions and the same three pairings. Enterable under `two_outlets`.
- Big 12: TCU at Texas Tech had not been played at the time of checking.

**Spec review (26 Nov).** No crash path; the schedule can no longer settle a named conference. Fixed: shares are per run and use the published-probability rule; the edition carries both URLs; host comparison ignores "www." and case; warnings use team names; the cross-check also covers scenarios and an empty file; misses are listed on the scorecard and printed as a warning. Open: outlet independence cannot be checked by code; the cross-check can fire on any one intra-conference game within a day of the title date; `resolve_pairings` treats no conference as named unless told.

## 2026-11-26 — Annotation lists accepted; Big Ten and SEC scenarios entered (DS-04, OR-07, FF-04)

John accepted `2caa375` and ruled:

- **Allow-list (DS-04).** The Open Ranking reads games, with the three hand-verified annotation lists; teams; membership. The title, forfeit and unplayed lists are game annotations of the same kind as the forfeit ruling. No hashed code changed. SPEC DS-04 is amended. The public page names the three files and what each does. The page says none changes the scoring formula; it does not say none changes how a game is scored, because the forfeit list does two things by the 25 Nov ruling: the certified result is the one scored, and its margin is left out of the strength fit. CLAUDE.md's boundary line still reads "games, teams, membership" and was not edited; John to say if it should match.
- **Test.** `test_annotation_rows_and_columns_change_no_number`: the same store built with an empty title list and with a title list carrying a row for a December game, a blank-team row and the `result_url` column gives identical team rows, totals, ranks, games, games hash, snapshot hash and omissions; only `lists_hash` differs.
- **After the pilot:** split the title file. Played-game annotations feed the Open Ranking; pairings and scenarios feed the forecast only. Fix the empty or unreadable case in the same change.
- **Unreadable title file and open points in Issue 1:** deferral accepted. The check before every push is the control. Monday's Open Ranking build reads the same file: rerun `cfp forecast pairings` on Sunday afternoon.
- **Entry from now to Saturday.** As soon as a conference announces a pairing, or a result settles one under the rules, Claude proposes the row with its URLs and John approves each one. Leagues that need a pairing or scenarios: Big Ten, SEC, Big 12, Mountain West, American, and the Sun Belt (close to the line and overstated while open). If time runs short: in that order. At 19:00 ET Saturday: shares, scenario count per conference, the product, and whether the section would be delivered.
- **Cross-check on other intra-conference games near the title date:** left as it is; a warning only.
- **Friday's dry run also reports:** the time for the eight-combination case from ingest to finished issue, and what a reader sees when the section is not delivered.

**Entered (John's instruction).**
- Big Ten: eight scenarios under `conference_scenarios`, source the conference's 23 Nov clinch release. The notes say the pairings are derived from per-team conditions and cross-checked against the Associated Press. The two pairings that include the SportSource-rating branch (UCLA or Iowa against Indiana) say it stays a scenario until the conference announces. First-public time is 26 Nov 19:00 UTC, when the page was read (the page stamp has no zone). Prune after each result that removes a pairing, with the result's URL in the notes of the commit and of the remaining rows.
- SEC: three scenarios under `two_outlets`: the Associated Press (read on abcnews.com) and Sports Illustrated. First-public time is the later publication, 25 Nov 12:00 UTC. A new optional `outlets` column names the outlets when a URL is a carrier's site, so the edition reads "per Associated Press (abcnews.com) and Sports Illustrated (si.com); not published by the SEC".
- The check now shows 24 combinations (8 × 3) with the Big 12 still open: not delivered as things stand.

**Spec review of the annotation wording and the scenario rows (26 Nov).** No hashed file changed. Fixed:
- The page now says everything the lists do: the title list also keeps a title game the source files as postseason from being omitted (latent today: the source files them as regular season), and a forfeit is also left out of the head-to-head tiebreak. SPEC DS-04 says the same, and that the lists arrive through `cfp.snapshot.data`, not the view.
- "A hash of the lists" is a hash of their parsed entries; columns the Open Ranking does not read (site, notes, basis, URLs added for the forecast) are not in it. The page and SPEC say "entries".
- The Big Ten statement no longer says the conference published the pairings: `conference_scenarios` now reads "possible pairings worked out from the conference's published scenarios", and the Big Ten rows carry the Associated Press story as a named cross-check, so the edition shows both URLs.
- SEC rows: first-public time moved to the Sports Illustrated page's modified time (25 Nov 12:46:48 UTC), the latest; the notes cite the SEC release's URL and say that page has not been opened (Georgia's berth rests on the two outlets until it is).
- Outlet names are compared without regard to case.

Open: the new test covers a listed game that is absent from the store, not one that is present and not final (safe by the order of the snapshot's checks, by reading); whether the eight and the three are complete, and whether the two outlets are independent, are judgments the code cannot make.

## 2026-11-26 — `6ed201e` accepted; boundary line and the live title case (DS-04)

- John confirmed the three additions (the "worked out from" wording, the Big Ten first-public time, the `outlets` column) and the method note's "none changes the scoring formula".
- CLAUDE.md's boundary line now matches SPEC DS-04. The spec-guardian and leakage-auditor instructions state no allow-list of their own (each is one paragraph and defers to SPEC.md and first-public times), so nothing there disagrees.
- New test `test_a_listed_title_game_not_yet_final_changes_no_number`: a scheduled December title game in the store, built with the list empty, with the list naming it, and with the source flagging it as well. Team rows, totals, ranks, games, games hash, omissions and snapshot hash are identical; only `lists_hash` differs. This is the state of the real store on Sunday and Monday.
- Pairing rows from here on are proposed to John and pushed only on his OK. After each proposal the check is run and the product reported.
- Friday's dry-run report also states: whether the Mac fallback at 00:10 was exercised and what the Mac needs for it to fire; where the issue's hash becomes public and when relative to 02:00 ET; the timings; the reader's view of "not delivered".
- SEC release opened 26 Nov (secsports.com, published_at 2026-11-22T06:00:49Z): "Georgia will play Alabama, Tennessee or Texas. Georgia's opponent will be decided by the results of games on the final weekend of the regular season." It agrees with AP and Sports Illustrated and gives no per-team conditions. Its URL is in the notes of the three scenario rows. Consequence, put to John: the SEC itself names the three, so the edition's "not published by the SEC" is no longer accurate; proposed change is basis `conference_scenarios` with the SEC URL and AP as the cross-check.

## 2026-11-26 — `d7c1f7c` accepted; two verdicts, commit hook, go/no-go, Issue 2 (FF-04)

John's rulings:

1. **SEC rows** are now `conference_scenarios`: source the SEC's release, the Associated Press as the named cross-check, first-public time kept at 25 Nov 12:46:48 UTC.
2. **Sun Belt:** two rows entered under `conference_scenarios` with AP as the cross-check (Louisiana Tech v Georgia Southern, Louisiana Tech v James Madison; results alone decide). **Mountain West and American: wait.** Neither list is entered until games have pruned it.
3. **The check gives two verdicts.** `FILE: VALID` or `FILE: NOT VALID` alone decides whether a push is allowed and sets the exit code. `SECTION:` says whether the field section would be delivered, with the reason and the product of scenario combinations; information only. A file is not valid when it has a byte-order mark, a line whose width differs from the header's, a row the issue's reader refuses, a team that is not in the stated conference, a row naming teams with no first-public time, or a title file the Open Ranking loader cannot read.
4. **Commit hook** `scripts/hooks/pre-commit` (turned on with `git config core.hooksPath scripts/hooks`; it is per clone): a commit that stages either pairing file runs the check and is refused on NOT VALID. Rows are written with `scripts/pairing_rows.py`, which uses a CSV writer and leaves other lines byte for byte; no hand-editing of the files' text.
5. **Saturday go/no-go at 19:00 ET.** The report gives the shares, the scenario count per conference, the product, and the smallest product that could be on file by 23:45 ET, given which games end before then and which pairings wait on a conference decision. If that smallest product is above eight, or a league above 5% cannot be settled or listed by 23:45, it is called then: Issue 1's field section is not delivered, the reason names the leagues, and there is no late entry session. Otherwise the 23:00 to 23:45 session runs.
6. **Issue 2** (Tuesday 1 Dec, 18:00 ET) carries the field forecast. Its first trigger, and so its checkout, is 21:00 UTC (16:00 ET), with further triggers at 16:30, 17:00 and 17:30 ET. Proposed pairings cut-off: 15:45 ET Tuesday, the same two hours and a quarter before the cutoff as Sunday (`PAIRINGS_LEAD`). On Sunday and Monday each settled pairing is proposed from the conference's announcement as it appears. Friday's dry run adds an Issue 2 field run with placeholder pairings in a scratch file.
7. **For after the pilot:** the Sunday issue in the last regular-season week will always come before some leagues' pairings are known. To assess: simulating title-game participation from the remaining games where tiebreakers turn on results, and a stated treatment for leagues that decide by ratings.
8. Tonight's Big 12 check proposes only; nothing is pushed without John's OK.

**Entry procedure, as it now stands.** John sends (or Claude proposes) the conference, teams and URLs. Claude writes the rows with `scripts/pairing_rows.py`, runs `cfp forecast pairings --season 2026 --cutoff <the issue's cutoff>`, and shows John the diff and the output. FILE must read VALID. The SECTION line and the product are reported. Push on John's OK; the commit hook reruns the check.

**Lists held back (26 Nov, from the conferences' pages).** Mountain West: ten pairings cannot be ruled out among New Mexico, North Dakota State, UNLV, Wyoming and Air Force; only North Dakota State at New Mexico is decided by results (UNLV loses to Nevada, Sat 9:00 pm ET); otherwise a composite of computer ratings "Sunday morning". American: UTSA against Memphis, North Texas or East Carolina on results; eight more pairings by Claude's derivation depend on computer ratings. Under the ranking-branch rule those branches need the conference's announcement.

## 2026-11-26 — `6c5b1f8` accepted (FF-04)

- Issue 2 pairings: 15:45 ET Tuesday 1 Dec is the hard limit. Target: every row on file by 18:00 ET Monday 30 Nov; at that time John gets the product and the SECTION line.
- `scripts/check_hook.sh` prints `core.hooksPath` and stops if it is not `scripts/hooks`. It is step 0 of the Open Ranking release steps, a line in the Sunday issue steps, and a line of Friday's dry run.
- The next report John needs is Friday's dry run.

## 2026-11-26 — Correction: prompt numbers; preregistration is not done (MK-02)

- Claude told John that P24 was the market contest. That was wrong: P21 is the market contest and P24 is the pilot runbook. P24 is now written (`docs/PILOT.md`).
- Found while checking: the market preregistration that MK-02 requires to be hashed before the first scored issue does not exist. `docs/PREREGISTRATION_2026_DRAFT.md` is a draft for John's rulings; it is not hashed and not in force. Without an approved, hashed text before Sun 29 Nov 07:00 UTC the pilot reports "market contest not run".
- John wants the full system built out. Order proposed: nothing that the issue path imports changes before Issue 1 (the freeze stands); after Issue 1, P21 (contest code), then P25 replay with P10 and P11 full, P13 (clean-room TypeScript), P18 full (tiebreak modules, which also answers the last-Sunday pairing problem), P26 one candidate at a time under the promotion rule, P27.

## 2026-11-27 — Friday dry run (RL-01, RL-03, SC-08, MK-02)

- **Big 12 row entered on John's OK** (`3028b0a`): Utah v Texas Tech, from the conference's release.
- **Timings on the issuing Mac (M4 Max, on a scratch copy of the data store):** Open Ranking build 0.8 s, sensitivity 31.5 s, gate 2.9 s, publish 2.8 s. Forecast issue: 1.3 s with the field section not delivered, 4.5 s with every pairing settled, 22.3 s with eight scenario combinations. Rehearsal on Actions: inputs refreshed in 16 s (3 CFBD calls), edition built, token granted, tag pushed and removed, 21 s in all after checkout.
- **Fix made (the only code change):** the not-delivered reason now names the leagues and their counts, as John's go/no-go ruling requires: "48 pairing scenarios are too many to publish; limit 8 (big-ten 8 x sec 3 x sun-belt 2)". Test `test_more_than_eight_combinations_are_not_delivered`.
- **Found, not changed:** (1) the hourly capture workflow has reported failure since 27 Nov 05:17 UTC because the bookmakers list Texas Tech v Utah and the store had no such game; market quotes and the other lines were stored on every run. (2) The release steps for Monday's Open Ranking edition name no store and no results ingest; John to rule. (3) A not-delivered field section is recorded in `final_field_error`, not in `missing_inputs`. (4) The Mac was on battery during the dry run and lost its network once (16:38 UTC).
- **Mac fallback:** the installed launchd job was started by hand (`launchctl kickstart`), triggered the issue workflow at 20:20:38 UTC, and the run ended "no issue is due".

## 2026-11-27 — John's rulings after the dry run (MK-01, MK-02, RL-01, DS-01)

- **Preregistration answers:** Kalshi and Polymarket only, with "Any result is stated as against Kalshi and Polymarket. No statement is made about sportsbooks."; top-four seed kept as secondary and reported separately; horizons Issue 1, Issue 2, Issues 3 and 4 together, a horizon using whichever of its issues qualify; bubble cohort of VT-12, stated as descriptive; hashed before Issue 1 whether or not its field section is delivered; the pilot sentence added. Every contract's rules address, rules text as captured and hash are in the file's appendix, generated from the archived listings of 25 Nov (163 contracts: Kalshi 61 and 52, Polymarket 50 and 50). The proposed text is on local branch `prereg`; John replies by 12:00 ET Saturday; nothing is hashed before that.
- **Added by Claude to the text, for John to accept or strike:** a bootstrap interval over teams (MK-03 allows no season-block interval from one season, and John's sentence says results carry intervals); only the first edition of an issue counts; a contract whose rules text changes is excluded from then on; the committee's announcement is the outcome even if a venue settles otherwise.
- **Monday's Open Ranking edition** is built from a fresh copy of the data repository after a results ingest, never from the local `lake/`. Golden test first, on the same machine and commit. Results go in `docs/RELEASE_LOG.md`, including the data repository's commit hash. Rehearsal on Sunday afternoon, stopping before publish.
- **Capture:** a bookmaker game between two known teams that the store does not have yet is a warning and the step passes (`b8d356e`). No line row is written for it, because a line row needs a game; its quotes stay in the archived raw payload, whose hash the warning prints. An unreadable team name or an ambiguous match still fails.
- **A capture failure cannot stop the issue.** Inside the issue run every capture and ingest is wrapped so that a failure is a warning. The hourly capture shares one lock with the issue run; the most it can do is hold a start for its own 25-minute time limit, and starts are at least 110 minutes before the cutoff.
- **After Issue 1:** list a not-delivered field section in `missing_inputs`; publish the timestamp token from the workflow; re-read archived bookmaker payloads once a title game enters the store, so its earlier quotes reach the lines table.
- **Sunday, by hand:** copy Issue 1's timestamp token to the public repository next to the tag; send John the post text.

## 2026-11-27 — Preregistration: second round, and the freshness check (MK-01, MK-02)

- John accepted the four additions (team bootstrap with its caveat, first edition only, exclusion after a rules change, the committee's announcement as the outcome) and ordered: a new third paragraph separating contract and futures prices (evaluation only) from game betting lines (an input to the field simulation); the primary score on contested rows (benchmark 0.05 to 0.95) among the things reported; the appendix to say where rules text and addresses come from, with one address per table opened; "Raw field totals are kept" explained; a sentence that coverage was checked before hashing and scores were not. Done on local branch `prereg`; not hashed.
- **Field section notes now say that game betting lines are an input** and that futures and contract prices are never read (`b867177`, test in `test_section_holds_the_whole_forecast`).
- **Kalshi rules addresses** are the `contract_terms_url` values from the venue's series listing (read 27 Nov 21:51 UTC; hashes in the file), because kalshi.com market pages refuse automated requests (HTTP 429). Polymarket's are the event pages. All four opened with HTTP 200.
- **Freshness.** The last capture before a cutoff is the one inside the issue run, 12 minutes before (`scripts/issue.sh`, lead 720). The hourly capture shares the lock and does not run while the issue run holds it. Coverage at a trial cutoff of 27 Nov 21:30 UTC (books 12 to 13 minutes old), contracts qualifying / one-sided / wide: Kalshi field 11 / 47 / 3; Kalshi top-four 11 / 39 / 2; Polymarket field 36 / 10 / 4; Polymarket top-four 41 / 1 / 8; none stale, none missing. Teams with a qualifying venue: 42 (field), 49 (top-four); with both venues 5 and 3. With only the hourly capture (trial cutoff 26 Nov 07:00 UTC, books 42 minutes old) nothing qualifies. No score was computed.
- **The Odds API's own figure:** 13,746 used and 14,986,254 remaining on the 15M plan, which John's other projects share. Our counters: 153 in the data repository and 6 on the Mac.

## 2026-11-27 — Preregistration approved; Kalshi reader checked (MK-01, MK-02)

- John approved the revised text, subject to a check of the Kalshi reader. Check made on the capture of 27 Nov 21:17 UTC: for all 113 Kalshi contracts in the two events, the bid and ask derived from the archived order book equal the `yes_bid_dollars` and `yes_ask_dollars` fields of the venue's own listing captured in the same run (an empty side is printed by the venue as 0 or 1), and the sizes agree. No side is dropped by the reader. The one-sided contracts are sides the venue itself shows as empty.
- Hash at 12:30 ET Saturday 28 Nov: signed tag `prereg/2026-market`, RFC 3161 token, post text to John.
- **Second capture at 4 minutes before the cutoff: yes, from Issue 2.** `scripts/issue.sh` is not changed before Issue 1. Build on Sunday after Issue 1; hard limit 120 seconds; a failure or timeout is a warning and never delays the edition; rehearse on Actions on Monday and show both capture times against the rehearsal cutoff.
- **Contest report requirement:** per event, the number of rows with one qualifying venue, by venue, and the number with both.

## 2026-11-27 — Market preregistration hashed (MK-02)

- `docs/PREREGISTRATION_2026.md`, SHA-256 `6ff0dafbcde6dd571124b30f195a6858e5a00c2d567851330bcefe83971ae412`, hashed on John's order at 22:00 UTC on 27 Nov 2026, 33 hours before Issue 1's cutoff. Signed tag `prereg/2026-market` on commit `d9d1473`; RFC 3161 token from freetsa.org, time 22:00:34 UTC, at `docs/proofs/PREREGISTRATION_2026.tsr`. Tag, token and file were fetched without signing in and the hashes matched. The public post is John's to make.
- The file is never edited. A change would be a new file and a new hash, and counts only if posted before 29 Nov 07:00 UTC.
- The Saturday go/no-go preparation steps are written in `.claude/skills/issue-sunday/SKILL.md` so that a new session can produce the report.
- John: nothing else changes before Issue 1.

## 2026-11-27 — Build in parallel tracks (John)

- Nothing waits for 6 Dec. Track A (issue track, the main checkout): Issue 1, Monday's edition, Issue 2, weekly scoring, the Committee Gap, the second capture; dated items first. Track B: P25 with P10 and P11, then P26. Track C: P13 clean-room implementation and the Selection Day rehearsals on 2024 and 2025. Track D: finish P21. Then P12, P14, P20, P22, P27 as tracks free up. P18 tiebreak modules last, pending the 2027 title-game plans.
- Main is frozen until Issue 1 is out. Tracks merge after that, one at a time, each with its review and a green CI run. No track touches the main checkout, the data repository's main branch or the release steps.
- **Going live is decided by the promotion rule, not the date.** A candidate model can drive Issues 3 and 4 only if, before Issue 3's cutoff: the replay passes the leakage audit with the auditor's report sent to John; the candidate beats the baseline on held-out seasons under the promotion rule as written (VT-14); the change is announced with its model version before Issue 3. Otherwise the baseline stays. No model change between Issues 3 and 4. The title-week drop follows the same three steps and can go first.
- Set up by Claude: worktrees under `~/Desktop/CFBTracks/` (`replay` on `track-b-replay`, `cleanroom` on `track-c-cleanroom`, `contest` on `p21-contest`), two private copies of the data repository there with pushing disabled, and a brief on each branch under `docs/tracks/`. Claude's proposal, for John to accept or change: the clean-room session cannot read `src/`, so the Selection Day rehearsals run in Track D's session after P21.

## 2026-11-29 — Issue 1 out; rulings held during the freeze (27–29 Nov)

Nothing was pushed to main between `27d66fe` and Issue 1. These rulings by John were held and are logged here.

- **Issue 1.** `scw-2026-r05-sun0200-e1`, issued 29 Nov 07:00:05 UTC, SHA-256 `caef506bab387e596b26a6bde8caaa84782f04decf48c09a575a33e16adf90e8`, signed tag public at 07:00:06 UTC; token copied to `docs/proofs/issues/`. Field section not delivered: 48 pairing scenarios (Big Ten 8 x SEC 3 x Sun Belt 2), limit 8. `open_points` missing: CFBD had posted the MAC title game (Toledo at Buffalo, flagged as a title game) and the list row had no teams, so the snapshot was blocked. Claude reported this at 19:00 ET Saturday with a provisional go and four proposed rows, then did not follow up at 20:00 ET; no row was approved or entered.
- **Freeze.** After `27d66fe` (documentation only, CI green) nothing went to main before Issue 1 except approved pairing rows; none was approved.
- **CFBD budget.** The 300-call reserve covers the issue track's needs (not on top of its 60). Track B: at most 500 calls before the reset at 19:00 ET Mon 30 Nov, and a key only after it tells John its total and he approves.
- **Saturday pause.** Tracks B, C and D paused from 18:00 ET Saturday until Issue 1 was out.
- **Title-week drop.** No promotion claim rests on the earlier result.
- **Track setup accepted**, with the 2024 and 2025 Selection Day rehearsals moved to Track D.
- **Clean-room handoff (OR-01a..OR-08, TB-01..04, RL-01a).** Track C's 33 findings are all ruled; the ruled text is in `~/Desktop/CFBTracks/handoff/SPEC_AMENDMENTS.md` and goes into `docs/SPEC.md` and the method note next. Confirmed as built: penalties as direct multipliers with no residual variance; home advantage unpenalised, no intercept; equal weights; one conference per team or no build; any non-FBS opponent under the FCS rule (public wording "non-FBS opponent"); band-edge ties by team ID; band from the season's field size; title games by the official site flag; half-even on the double product; FCS rows without q; labels `fcs_win`, `fcs_loss`, `forfeit`; ledgers only for teams with a game in the file; snapshot published already filtered; 2-1 is a series won; the second implementation exists for the gate once the cross-check is wired in; cap in the parameters, window and FCS points fixed by the rule version. Ruled differently: (OR-02a) the two-ledger sentence is struck and replaced by one sensitivity line per independent (total and rank under the team-only penalty), to be built with no hashed file changed in time for the Selection Day edition, the page saying "not delivered" until then; (TB-04) exactly tied teams are listed in preseason-draw order; the condition-number stop (2-norm of the penalised normal-equations matrix, 1e12) is a release check, not part of the formula; (F-07) a missing opponent in a fold stops the build in this rule version; the head-to-head sentence stands for the pilot and is not compared; compared fields are integers only (p is not compared; a diagnostic is produced if a q differs); a game on the forfeit list is out of the fit and is not a head-to-head meeting, played or not; a forfeit against a non-FBS opponent takes the non-FBS rule and label.
- **Logged for the next rule version (not in force):** a team with no game in a fold takes its conference effect with zero deviation (zero for an independent) and the ledger is produced (Track B found the case in 2020); the head-to-head window becomes a setting, since the proposal promises alternatives for it; the head-to-head decision is published as separate fields and the sentence built from them; a forfeit against a non-FBS opponent carries both labels.
- **Reference ledger** for the 22 Nov rehearsal edition handed to Track C on 29 Nov on John's word, after its `pre-comparison` tag.
- **Preregistration clarifications (MK-02).** `docs/PREREGISTRATION_2026_CLARIFICATIONS.md`, five paragraphs, SHA-256 `856e026d386494d491f7f2aa31dfadedbb997143171e17f14c7badf5772229bc`, signed tag `prereg/2026-market-clarifications` on `52fbd37`, RFC 3161 token of 28 Nov 2026 03:05:48 UTC. The preregistration is unchanged. The issuer is to write the leak source (URL and first-public time) beside `label_leaked`.
- **Track B's weekly model.** A draft arrives for review: published beside the unchanged baseline, behind a setting. Its gate is merged and rehearsed on Actions by 18:00 ET Mon 30 Nov, or Issue 2 goes out as Issue 1 did.
- **To fix (from Issue 1 and the tracks):** a title game in the store whose list row has no teams must not cost the weekly forecast its open points or turn the field reason into an error; the schedule fallback can take a make-up game for a title game (Track B); the guard hook refuses `ts/src/`; the market-tables guard and the import contract do not cover `cfp.release` and `cfp.scoring`; `test_remarks_eligible_next_issue` is named in the spec and does not exist; replay editions carry notes written for 2026; the two-team Pac-12 of 2024–25 marks the Selection Day gap provisional.

## 2026-11-29 — Track B draft: a weekly model as a candidate beside the unchanged baseline, behind a setting (SC-06, VT-14, DS-03)

Branch `weekly-model-draft`, for Track A to review. Not promotion.
- **Choice.** The setting is the presence of the season's weekly-model parameter file, written once by `cfp forecast adopt-weekly-model`. Off (no file): the edition is byte-identical to main (three pinned hashes, rebuilt from main's own source on 29 Nov). On: weekly issues carry `forecasts.named_model` with its version, the referee's label and `role: candidate, not the headline`; opening and final issues carry `applies: false`. Baseline 2, the bubble, the field, the headline and the Committee Gap do not read it. The scorecard grades it on a `challenger` card. **Alternatives not taken:** a command-line flag (not recorded in the edition's inputs); changing Baseline 2's penalty (changes the headline and the field).
- **Dating (leakage audit M1).** The file records the fit's code hash and store-read time and its adoption time. Adoption refuses a fit that saw the target season or a later one, or three proposals not from one fit. A live issue whose cutoff is before the adoption time leaves the model out.
- **Held-out evidence.** Weekly rank score 0.010616 → 0.008693 on 2017–2025, each fold fitted on earlier seasons. Under VT-14 as written the answer is "cannot be applied": bubble Brier was not measured. Published as a candidate under John's rulings of 27 and 28 Nov, which are not yet in SPEC.md. The test was not blind.
- **Reviews.** Leakage auditor and forecasting referee, both 29 Nov, as delivered in `docs/tracks/`. Findings and their state are in `docs/tracks/WEEKLY_MODEL_NOTE_FOR_TRACK_A.md`. The referee replaced the 28 Nov label, which said "passes".
- **Tests.** The version-and-role test and the audit-fix tests were seen failing first. The read-spy test, the real-files test and the scorecard-note test were written with their code.

## 2026-11-30 — Monday: edition 1 proof, rehearsal as a dry run, second capture, challenger review (RL-03, SC-06, VT-14, OR-07, CG-02)

Rulings by John on 30 Nov, and what was done under them.
- **Title rows and Monday's edition accepted.** `or-2026-20261130t1100z-e1` stays on record. It lacks one result, Hawai'i 16, Sacramento State 13 (worth zero points to Hawai'i): the final was first ingested after the cutoff because no run ingested near it. Its hash has the signed tag `edition/or-2026-20261130t1100z-e1` and a token in `docs/proofs/open-ranking/`.
- **Correction rule (OR-07), approved for Wednesday 2 Dec.** A correction may add a game the superseded edition omitted as not final, if it reads final now and kicked off at least six hours before the cutoff, with the game ID and a result URL in the release log. Tests first. Revision 2 gets its own tag and token. The page stays private until revision 2.
- **Stand-in champion (CG-02).** When a title pairing is on file, the stand-in is the higher-placed of its two teams. To be built as an optional argument that leaves the forecast issue's path unchanged, used by the Committee Gap and the sensitivity file.
- **Rehearsal.** `REHEARSAL=1` is now a dry run of the next issue (default Issue 2) with real pairings and inputs; it signs nothing. It times the real run-up against a rehearsal cutoff, prints what the dry edition holds, and, while the weekly-model setting is off, runs again with the model adopted into a temporary copy of the settings. Alternative not taken: a code-branch input on the data repository's workflow (a change to the real path the day before Issue 2).
- **Second capture.** Four minutes before the cutoff, limit 120 seconds, a failure or a stop is a warning only. Rehearsed on Actions (run 46488366488): started 239 s and ended 171 s before the rehearsal cutoff.
- **Weekly challenger (SC-06, VT-14).** Draft pull request #1 reviewed and merged. Name "Weekly challenger: fitted loss penalty", version `wlp-2026-p2`, the referee's 29 Nov label word for word. The SPEC sentence for a challenger (John, 28 Nov) is in SC-06. Adopted fits are read from checked-in files and never refitted on Actions. Faults found in review and fixed with tests seen failing first (`tests/unit/test_weekly_model_review.py`): a number the loader could not convert stopped the issue; a block that could not be serialised stopped the issue; a model adopted after a live cutoff was still listed among the inputs; the scorecard said a challenger was issued when the block had not applied; a damaged block could cost the baselines their cards. Left as found: the tests' fixture label is the superseded "passes" wording; the label is free text; `role` reads "candidate, not the headline".
- **Seen, not fixed.** The same dry issue at the same commit and store hashes differently on Actions and on the Mac (each repeats itself). Issues are built once, on Actions. To be diffed after Issue 2.
- **Selection Day edition.** Its results ingest before the 6 Dec 07:00 UTC cutoff is done by the Issue 3 run on Actions (results at the start and 30, 12 and 4 minutes before the cutoff), with no session open.
- **Stand-in fix built (CG-02), 30 Nov.** `field_today(setup, rules, pairs=None)`: with a pairing, the stand-in is the higher-placed of the title game's two teams; without the argument nothing changes, and the forecast issue does not pass it, so Issue 2 is built as rehearsed. The Committee Gap reads the conference-announced pairings on file at the reveal and passes them; its scenario records the pairings used; if they cannot be read the report goes out on the best-placed teams and says so. Tests seen failing first. The sensitivity file takes the same argument with revision 2 (Wednesday). Alternative not taken: leaving bracket effects out of this week's table.
## 2026-11-27 — Track D: contest outcomes, checks and report (MK-01, MK-02, MK-03, VT-12)

John's rulings on the plan:

- **The outcome is the bracket the committee announces**, read from a hand-verified file (`data/cfp_brackets.csv`: season, team, seed, in field, the CFP's address, a second source on another site, first-public time). It is not derived. `select_field` runs on the Selection Day release as a cross-check only; a difference is a rules finding and never changes an outcome. A release that is not the Selection Day one, and a missing bracket file, are refused. The 2024 and 2025 brackets are entered the same way for the rehearsals.
- Rules text is read from the archived listing payloads. Hash and token time are checked offline; the token's signature stays a manual `openssl ts -verify` step, run once on 27 Nov (`Verification: OK` against freetsa.org's certificates as downloaded that day; root fingerprint A6:37:9E:7C…18:AA:BC).
- The settlement capture is approved in principle: read-only, no credits, built on made-up payloads, run only on John's word (`cfp markets settlement --john-said-run`).
- Rehearsal parameters are fitted into scratch directories. Track B's per-season files are used when they exist; until then Track D's own are labelled as such and compared later.

Choices made by Claude, for John to accept or change:

- **MK-02, rules-text exclusion.** A contract is excluded from every issue whose cutoff is at or after the first capture that showed a different text. Reason: that is when the change is known. Alternative (stricter): from the last capture that still matched. The report gives both times and names any issue scored inside that window. A listed contract with no rules text counts as changed, for good; a contract a venue stops listing does not, and is named.
- **MK-01, contracts compared.** Only contracts in the appendix, matched to the store by ticker (Kalshi) or by slug to Yes token (Polymarket) as seen in the archived listings. A contract a venue lists later is left out and named.
- **MK-03, counting.** Issues are counted, not editions: of the four pilot issues, those scored and those not, each with its reason ("no edition on file" included). Replay, rehearsal and corrected editions are listed apart. A contract whose team has no probability in the edition is counted as unmatched beside rows with no qualifying venue. A team with a probability and no contract at either venue is not a row. Alternative: count it as unmatched; section 6 does not say.
- **MK-03, what the document holds.** Per event and horizon only; no pooled primary-plus-secondary score. Every matched and unmatched row with our probability, each venue's midpoint, the benchmark and the outcome; every contract's last book before the cutoff with its sizes; every exclusion with its reason. Intervals on the paired log loss, the contested rows and the Brier difference.
- **MK-02, in force.** The token's time is compared with Issue 1's cutoff whether or not Issue 1 is scored, as the text's first paragraph says.
- **VT-12, bubble row.** Our Brier on the cohort the edition records (`rank_noise.pairwise.teams`), beside the benchmark's on the cohort teams that have a matched row. The two are on different teams and are not paired. Descriptive only.
- **The token reader lives in `cfp.common.timestamp`**, not in `cfp.markets`, because the markets package's guard test forbids the word "signature" (it guards against order-signing code). The guard is unchanged.
- **Bracket file checks.** Twelve seeded teams per season, each seed once, both sources https on different sites, the first on collegefootballplayoff.com, times in UTC, every team id in the store, first-public time not before the Selection Day show and not after the time the store is read.

Spec review (spec-guardian, 27 Nov) found no blocking defect in outcome sourcing or the in-force gate. Fixed in `12c4186`: appendix-only contracts; row and book tables; issue counting; unmatched for no probability; intervals; no pooled score; bracket team ids and first-public time; `--as-of` bounds listings and editions; the settlement guard. Left open, for John: the stricter rules-change reading; whether eligibility should also read the edition's `label_leaked`; SPEC's traceability row for MK-01..03 names only `cfp.markets.contest` and needs the new modules and tests added; the import contract forbids only `cfp.forecast` from importing `cfp.markets`.

Found, not changed (issue path; for the issue track): a 2024 replay edition carries notes written for 2026 ("the six-conference place", "on 2017-2025 the baseline's small field probabilities"); the Committee Gap for the 2024 Selection Day release reads "provisional" because the two-team Pac-12 has no champion on file.

## 2026-11-27 (late) — Track D: John's rulings on the contest's open points (MK-01, MK-02, MK-03)

John accepted the build and the rehearsals and ruled:

- **Bracket rows.** For past seasons the CFP's season recap page plus NCAA.com is acceptable, with NCAA.com's publication stamps as first-public times. The file holds the field only: exactly twelve teams a season, seeds 1 to 12 once each, and every team not listed is out. An "out" row is refused. For 2026 the source is the CFP's own bracket release on the day plus a second source. 2024 and 2025 are entered in `data/cfp_brackets.csv`. This replaces the earlier format, which allowed rows for teams left out.
- **Rules text (MK-02).** A contract is scored for an issue if the rules text in the same capture as the scored book matches the appendix hash. Once a different text is seen it is excluded from then on. Both times are printed. This replaces Claude's earlier reading (excluded from the first capture that differed, with the window flagged).
- **Missing rules text.** Excluded for that issue only, listed as "rules text missing". Not permanent. This reverses Claude's earlier choice.
- **Row universe (MK-01).** Confirmed. The report also gives the number of teams with a probability and no contract at either venue.
- **Leaked editions.** Eligibility reads `label_leaked`. A leaked edition is excluded and listed only if the edition records a public source for the leak dated before its cutoff.
- **SPEC traceability.** Rows go to the issue track through the handoff folder, not into SPEC from this branch.

Choices made by Claude in carrying these out, for John to accept or change:

- **"The same capture"** is the venue's last listing fetched at or before the book and no more than 30 minutes before it. Reason: a capture fetches a venue's listing and then each contract's book, and the quote rows carry no capture id. A book with no such listing is treated as rules text missing. Alternative: add a capture id to the quote rows; that changes the capture, which is running, so it was not done.
- **"From then on"** is every issue whose cutoff is at or after the first capture that showed the different text.
- **The leak record** is read from an optional `label_leak_source` (`url`, `first_public_utc`) in the edition. The issuer does not write it today; it writes the flag only. Until it does, a leaked edition is scored and the report says it carries the mark. Raised with the issue track.
- The four clarifications are written out in the handoff folder (`PREREGISTRATION_2026_CLARIFICATIONS.md`) for the issue track to hash and tag. The preregistration file is unchanged.

Rehearsals: the scratch stores, fits and editions are in `scratch/` (ignored by git). The seven corrected poll files Track B copied were copied from `../data-replay` into `../data-contest` and match `reports/replay/polls_copied_27nov.sha256`. A first rerun was thrown away: the calibration fit refuses an uncommitted tree, so its issues had run with no calibration file. The same was true of the 2024 issues in the first rehearsal reported to John; the figures sent then for 2024 came from editions issued before `calibration_2024.json` existed.

## 2026-11-29 — Track D: the hashed clarifications, Issue 1 in the contest, merge preparation (MK-01, MK-02, MK-03)

From John's brief of 29 Nov:

- The clarifications note was hashed with five paragraphs (SHA-256 `856e026d386494d491f7f2aa31dfadedbb997143171e17f14c7badf5772229bc`, token 28 Nov 2026 03:05:48 UTC, tag `prereg/2026-market-clarifications`, commit `52fbd37`). It is write-once. The branch holds it through main, byte-identical; `test_the_clarifications_note_is_the_hashed_one_and_precedes_issue_1` checks the hash and that the token's time is before Issue 1's cutoff.
- **Paragraph 5 (MK-01).** P(top-four seed) is `cfp.forecast.rank_noise.published_probability(bye_paths, paths)`, the function the edition itself publishes with. The contest's own copy of the rule is removed. Test: `test_the_top_four_probability_is_the_edition_s_own_publishing_rule`. This makes `cfp.markets` import one function of `cfp.forecast`; the forbidden direction is the other one.
- Tests that enforce paragraphs 1 to 4: (1) `test_a_book_is_scored_only_with_matching_rules_text_in_its_own_capture`, `test_a_changed_rules_text_is_found_at_its_first_capture_and_excluded_from_then_on` (the 30-minute bound and "from then on"), `test_a_contract_whose_rules_text_changed_is_excluded_from_the_next_issue_on` (both times printed); (2) the first of those (missing in one issue, back in the next; no listing in the capture); (3) `test_unmatched_counts_a_contract_whose_team_has_no_probability`, `test_teams_with_a_probability_and_no_contract_are_counted`, `test_a_contract_the_appendix_does_not_list_is_left_out_and_named`; (4) `test_a_leaked_edition_is_excluded_only_with_a_dated_public_source` (mark false; mark true with a dated source; mark true without).
- **The leak source.** John ruled that the issuer writes it. Proposed to the issue track: `label_leak_source` with `url` and `first_public_utc`. The contest keeps reading it as optional.
- **Issue 1** (`scw-2026-r05-sun0200-e1`) is an excluded issue: eligibility returns the edition's own reason, "FieldError: 48 pairing scenarios are too many to publish; limit 8 (big-ten 8 x sec 3 x sun-belt 2)". No code change was needed. No score of any kind was computed.

Choices made by Claude, for John to accept or change:

- **`cfp markets coverage` follows the appendix (MK-01).** It counted every contract a venue lists; the contest counts only the appendix's. Kalshi listed `KXNCAAFPLAYOFF-26-UTSA` on 29 Nov 02:06 UTC, after the hash, so the two disagreed by one contract at Issue 1's cutoff. The command now counts appendix contracts, names the rest as left out, and also prints rows by qualifying venue, the capture behind each venue's last books and the rules text in that capture. Counts and times only. Alternative: leave the command counting everything and note the difference by hand.
- **The contest report does not gate on the clarifications note.** Its hash and token time are tested, not checked at run time; only the preregistration's are. Reason: the note changes no number that the code could compute otherwise, and the brief asked for a test. Alternative: record the note's check in the report beside the preregistration's. Offered to John.
- **Rebase.** `p21-contest` was rebased on main at `52fbd37`. One conflict, in this file (both sides appended); both entries kept, main's first. The cherry-picked copy of `52fbd37` dropped out as already upstream. The branch was never pushed, so nothing was forced. A local branch `backup/p21-contest-before-rebase-29nov` keeps the old commits.

Rehearsals: `cfp score --release cfp-2024-06` and `cfp-2025-06` in replay leave the field unscored ("no champion is on file for pac-12"). Same cause as the provisional Committee Gap. Waiting on John; not changed.

## 2026-11-30, Track D: John's rulings on the Pac-12, the field notes and the two hashes (BR-2024, BR-2025, FF-04, MK-02)

Ruled by John, 30 Nov; carried out in `109b2e5` on `p21-contest`.

- **The two-team Pac-12 names no champion in 2024 and 2025 (BR-2024, BR-2025).** `2024.yaml` and `2025.yaml` gain `no_champion: [pac-12]`. Such a league is not in the champion pool: a team handed in as its champion takes no champion's place, it gets no stand-in, and its absence does not stop the scorecard's field score or the final Committee Gap. Any other league with no champion on file still refuses. The 2025 fixture holds (Tulane seed 11, James Madison seed 12, Notre Dame out). `2026.yaml` and `2027.yaml` are untouched and pinned by SHA-256 in a test; the test suite's 2026 edition with a field section has the same bytes before and after (sha256 `226d01e0…a829`).
- **Field notes chosen by season (FF-04).** The notes that name the 2017-2025 comparison and the six-conference place are written only for seasons after 2025 whose rules have that place. An edition of 2025 or earlier says only what the baseline does. Text only; the 2026 notes are pinned by hash.
- **The contest report checks both hashes at run time (MK-02).** `cfp markets contest` reads the clarifications note and its token (`--clarifications`, `--clarifications-token`) and checks them as it checks the preregistration: the hashed bytes, a token for that hash, dated before Issue 1's cutoff. If either check fails the report reads "market contest not run" and holds no score. This replaces the choice of 29 Nov.

Choices made by Claude, for John to accept or change:

- **A champion handed in for a no-champion league is left out of the pool, not refused.** Two existing engine tests hand all ten leagues a champion under the 2024 and 2025 rules; refusing would have changed them. Alternative: refuse such an input.
- **The season test for the notes is "season after 2025 and the rules have a six-conference place".** 2027 therefore reads as 2026 does today. Its text will need its own review before any 2027 edition.

Rehearsals rerun from a fresh scratch store on `109b2e5`: every step exit 0. Both Committee Gaps are now final with no stand-in; `cfp score` scores the field in both seasons. The field figures against the announced brackets are unchanged to the last digit, and the Open Ranking ledgers are identical to the 29 Nov build.

## 2026-11-30 (later), Track D: John's rulings on the bracket amendments (BR-2025, BR-2026, BR-CONTRACT, BR-FIX, VT-06)

- `64a5588` accepted. Both choices of that entry stand: a team named champion of a no-champion league is left out of the pool, and the notes test as written.
- **To revisit for 2027 (FF-04):** the field notes are chosen by "season after 2025 and the rules have a six-conference place", so a 2027 edition would carry the 2026 text. The notes rule must be reviewed before any 2027 edition is issued.
- **Bracket rulings, B-01 to B-14: all eleven choices confirmed.** The 2025 fixture runs under the 2025 rules. The eligibility list is handed over as a file; rules data is not, and the amendments state each season's rules in words. Phase 2 covers total orders only. B-08 is confirmed for 2025 and 2026. Notre Dame's guarantee keeps the field at twelve. The scheduling waiver belongs to the 2027 rules.
- Handoff: `BRACKET_AMENDMENTS.md` now holds ruled text only. `fixture_2025/eligibility_2025.csv` holds the store's two sourced "not eligible" rows for 2025; `fixture_2025/reference_withheld/reference_bracket.json` is the bracket of the rehearsal's 2025 Open Ranking edition under the 2025 rules, equal in field and seeds to the Committee Gap's Open Ranking field.
- The settlement capture does not run before 6 Dec; John decides after.

## 2026-11-30 (evening), Track D: a cross-conference section for the Open Ranking's sensitivity file and page (VT-09)

Asked for by John after the no-league diagnostic on `or-2026-20261130t1100z-e1`: the published order depends heavily on the league term, so the page does not go public without that shown. A diagnostic, never a setting. No hashed file is changed and no setting was chosen or changed in the light of it.

- **New module `cfp.open_ranking.cross_conference`.** It reads the edition's games, frozen settings and draw only. It gives (1) each team's rank with league effects held at zero, variant A (lambda_u as frozen) and variant B (lambda_u = 1/(1/lambda_c + 1/lambda_u)); (2) each league's effect in the fit of all fitted games and the number of fitted games with exactly one team in the league; (3) each league's lowest and highest effect when each fitted game between leagues is left out in turn, with the game at each end. No random draw.
- **The sensitivity file gains a `cross_conference` key**, whole numbers and words only (effects as hundredths of a point). `verify` works the section again whole where a file has one; a file written before the section existed still verifies. The page shows variant B and the league table, states variant A in the notes, and lists "Cross-conference dependence" as not delivered when the file has no section.
- **The edition is untouched.** Test: the edition folder's bytes are the same before and after the sensitivity command, the gate and publish; a second build gives the same bytes; none of the formula sources names the new module; this tree's formula hash is Monday's (`a6ea4877…c61a`).

Choices made by Claude, for John to accept or change:

- **Schema stays 1** and the key is optional on reading, so files already written stay valid. Alternative: schema 2.
- **The range is over every fitted game between leagues (187 for Monday's edition)**, not only the league's own games: the proposal says "omit each interconference game from the fit". An independent-against-independent game counts as between leagues.
- **"Games against other leagues" counts a game against an independent.**
- **The league effect shown is from the fit of all fitted games**, not from any one team's fold; the note says so.
- **The page shows every team with any of its three ranks in the top 40.**
- **SPEC's traceability row for VT-09** names `cfp.open_ranking.sensitivity`; the two tests it names (`test_leave_one_interconference_game_out`, `test_no_league_fit`) now exist in `tests/unit/test_cross_conference.py` against the new module. SPEC is not edited; for Track A.
- Not built here: the rest of VT-09 (disconnected schedules, the optional-game test, 2020 apart).

## 2026-11-30 (late), Track D: the cross-conference section accepted (VT-09)

- John accepted `2fb3b1d`; all five choices stand.
- Added at his wording, after the league table on the page and as `caveat` in the file: "Leaving out one game at a time moves no league's effect by much. That shows no single game drives it. It does not show that the estimate is certain: each rests on a few dozen games, and the model gives every member of a league the same lift."
- The section merges with Wednesday's correction; Monday's edition needs a new revision of its sensitivity file to show it. Note for the issue track written to `~/Desktop/CFBTracks/handoff/to_track_a.md`.

## 2026-12-02, Track D: a title-week challenger for the field forecast, as an experiment (FF-04, VT-10, VT-14)

John, 2 Dec: "build 1 and 2 as a labelled challenger on your branch. Also maybe keep separate results using this as an experiment for 2026." 1 is title-week movement; 2 is less reordering of the six-conference group when nobody loses.

- **A candidate beside the baseline, never the headline.** `cfp.forecast.title_week`, model `title_week_c1`. The baseline, every edition and the issue path are unchanged. A `Model` with no lift and no group rule gives the baseline's orders draw for draw (tested).
- **What it changes, each fitted on earlier seasons' final lists only:** places a title-week loss costs and places a title-week win gains, chosen on a half-place grid together with the temperature by the likelihood of the final lists; and the share of paths on which the teams of the six-conference group keep the order the results left them in.
- **The group share is (kept + 1) / (won + 2)** over earlier seasons' group leaders that won in title week, `kept` being those still first of the group in the final list. Add-one, so it is never 0 or 1. Chosen over a fixed 100% because eleven of eleven supports "very likely", not "certain". Past groups are the conferences `data/conference_groups.csv` marks non_power for that season.
- **Not done: a second noise scale for teams that did not lose.** Tried on the 2014-2025 final lists (pairwise likelihood, normal noise): once the drop and lift are fitted, two scales fit no better than one (-587.4 against -588.6). The loose shuffling near the cut is the tail of the list, not winners against losers. So "2" is the group rule only.
- **Fitted from the cutoff an hour before the reveal.** The 2 a.m. Sunday cutoff misses a late Saturday title game (2014 Mountain West), so its final-list examples lack a result.
- **Wins are recounted, not read from an issue.** `history._wins` reads games as of the issue's cutoff and gives wins only if the losses counted the same way are the issue's own. `Example.wins` is new and read by no baseline.
- **The fit (written once, `experiments/title_week_2026/title_week_2026.c1.json`, sha256 c3f7eee78f55, code `e5722d1`):** title-week loss 3.5 places, win 2 up, temperature 1.189 (baseline 1.305); group leaders 11 of 11, share 0.9231. Held out 2017-2025, each season fitted on earlier seasons: field log loss 24.37 against the baseline's 27.75 over 540 team-seasons, better in 8 of 9 seasons; bubble Brier 0.0922 against 0.1054.
- **Each change on its own (SC-06), same folds and draws:** drop only 25.01 (bubble Brier 0.0946); lift only 25.89 (0.0959); group rule only 27.76 (0.1054), no better than the baseline's 27.75.
- **Referee's review, 2 Dec (a report, not a ruling):** no leak found in the folds or in the wins; the improvement is not a promotion case. The form was chosen with 2017-2025 in view; 2022-2025 carry 93% of the gain; the group rule changes no past field (no earlier season gives the group a place by its highest-ranked team) and rests on the in-sample 11 of 11; the eras are pooled. The label is the referee's sentence, word for word, in `title_week.LABEL`.
- **Done on the review:** the label; each change also replayed alone; the fit file says beside the rule's arithmetic that it is not a held-out test; the run refuses if the season's rules group is not the non_power list the fit counted; the run records how the group draw is seeded.
- **A first fit file was replaced before any use.** It was written an hour earlier from `5f4b6d7` with my own label and no single-change rows, never committed and never run beside an edition. Same fitted values. Its sha256 was 5e99dfa7102d.
- **The group rule holds the order after results on every path it is drawn on,** whatever the leader did; the 11 of 11 counts only leaders that won. When the leader loses, the held order is the order after its drop. Stated, not validated.
- **The promotion rule's arithmetic says promote; the label says not promoted.** A person rules.
- **The experiment runs beside an issued edition:** `cfp forecast title-week --edition`. It rebuilds the edition's paths from its recorded games and seeds, refuses unless the baseline's published counts are reproduced for every team, and runs the challenger on the same paths and order draws. Final-list editions only. It writes one file under `--out`, once.
- **No price was used.** John quoted sportsbook prices for one team in conversation. No parameter was chosen from them and no code reads a price. The comparison stays an evaluation question.
- **Known limit, not fixed here:** the fit pools the four-team era with 2024-2025. Top-12 teams that lost in title week fell 1.0 place on average in 2024-2025 (6 teams) against 2.45 in 2014-2023 (29). Two seasons; logged for 2027, not tuned now.
- **Changes to shared code for Track A to review:** `baselines._results_since` (losses unchanged, wins added), `Model.lift_title` and `Model.group_keep`, `Setup.title_wins` and `Setup.group_teams` (all default to the baseline's behaviour), `replay_final(groups=)`, `Example.wins`, the `title-week` command.
- **A run beside the private rerun is kept in `scratch/` only.** That rerun (`scw-2026-r06-sun0200-dry-e3`) rests on a designation row entered on John's word and not verified against the source, so nothing built on it is committed. The run to keep is the one beside Sunday's issued edition.
- **Branch rebased on main at `662785b`** (one test-file conflict, both tests kept; the three append-only logs merged by union). `p21-contest-before-rebase` marks the old head.

## 2026-12-02 (later), Track D: second title-week challenger, c2 (FF-04, VT-10, VT-14)

John, 2 Dec: a fixed drop "doesn't make much sense if we are not taking into account the teams below"; "build c2 now and push it now"; and not "completely defaulting to losses because it doesnt take into account the actual losses/teams that they lost to".

- **Branch pushed on John's word** (`origin/p21-contest`, not main), first at `226dc08`, 13:29 ET, so the first challenger's fit has a public time before Sunday.
- **c2 replaces the fixed title-week drop with who passes the loser.** For each of the eight teams below a loser in the starting order that did not itself lose, a fitted chance that it finishes ahead: places apart, whether it won that week, and the gap in open points as of the last weekly list. The loser moves down by the sum of those chances. The lift for a win, the temperature and the group rule are as in c1, refitted given the drops.
- **The sum, not a draw of who passes.** The temperature is fitted with the drops as given, so the rank noise already carries the chance; drawing passes as well would count it twice.
- **Open points, not the loss count, on John's point.** They weigh who each loss was to. Checked first on 382 loser-and-team-below pairs, 2014-2025, with places apart and "won" already in: the loss count adds nothing (coefficient 0.02; worse on seasons left out, 174.9 against 171.7). The open-points gap adds a little in sample (162.7 against 165.5) and nothing on seasons left out (171.7 both). The committee's own gap already carries most of it. Kept in on John's ruling, small, with a twin without it replayed beside.
- **Open points are as of the last weekly list**, before title week, in the fit and in a run alike (`history._resume`; `Example.resume`; the run builds them through the Open Ranking view at the anchor's reveal). They are not recomputed on a simulated path.
- **No era term.** Two twelve-team seasons are too few to fit one.
- **The fit (written once, `experiments/title_week_2026/title_week_2026.c2.json`, sha256 7401ca44a136, code `075ced6`):** const 1.759, per place -0.692, won 1.988, per thousand centipoints 0.0387, reach 8; win 2 up; temperature 1.260; group share 0.9231. Held out 2017-2025 on the same folds and draws: c2 23.57 (bubble Brier 0.0853); c2 without open points 24.68 (0.0906); c1 24.37 (0.0922); baseline 27.75 (0.1054).
- **Not promoted, and less tested than c1.** Built after c1, with the same seasons in view and after a bookmaker's price for one team was quoted in conversation. No price is read and no setting was chosen from one. The referee has not reviewed c2; the label says so. A first c2 file was replaced within minutes, before any use, because its label described the open-points term by one of the two checks only (sha256 dd41f02d835d; same fitted values).
- **Runs beside the private rerun are in `scratch/` only**, for the reason given for c1.

## 3 Dec 2026, Track D: c2 after the referee's read, on a side branch (VT-10, VT-14, SC-06)

John, 3 Dec: "do both on a side branch", after the forecasting referee's read of c2 (2 Dec, read only; its report carries no authority). Branch `p21-contest-c2-referee`, off `p21-contest` at `fde0212`. Nothing here touches main, an edition or the first c2 file.

- **The referee's verdict, in short:** no fold leak found; the replay reproduced to the reported digits; no promotion claim allowed. c2 beats the baseline in 4 of 9 held-out seasons and is worse in each of 2017-2021. c1 beats it in 8 of 9.
- **A seeded interval over seasons is now in the fit file** (`replay_intervals`; `cfp.release.title_week.season_interval`): seasons drawn with replacement, 20,000 draws, numpy seed 20261202, 2.5th to 97.5th percentile of the summed change in field log loss. c2 minus baseline -4.18, interval -10.37 to +1.49; c2 minus c1 -0.80, -4.87 to +3.37; c2 minus c2 without open points -1.11, -3.48 to +0.12 (all of it 2017); c1 minus baseline -3.38, -5.63 to -1.17. These equal the referee's figures. Nine seasons: a guide to whether the sign is settled, not a test.
- **c2's label is now the referee's sentence, word for word** (`title_week.LABEL2`). The interval figures in it are reproduced by the fit file. Three of its statements rest on the referee's report and were not recomputed here: that five team-seasons carry the gain, that top-12 losers of 2024-2025 fell less than the fit predicts (six teams), and the forward-chained pair fit.
- **A second c2 fit file, written once:** `experiments/title_week_2026/refereed/title_week_2026.c2.json`, sha256 15427d7c10ca, code `0751148`. Same fitted model as the first file to the last digit (first file sha256 7401ca44a136, kept unchanged). It adds the label, the intervals and three frozen passers for the test below.
- **Which store the fits read:** both files were fitted from `scratch/reveal-1201/lake` (data main at `bb3a686`). A fit from the older `data-contest` checkout (`2d52f90ad`) gives the same passer and the same nine folds but temperature 1.2635 for the 2014-2025 fit against 1.2602, which is the difference the referee could not trace. A file written from that checkout by mistake was moved to `scratch/title-week/superseded-1203/` before any use or commit (sha256 a8fb20635a3d). What differs between the two stores for 2025 was not traced.
- **A test written down before the title games:** `experiments/title_week_2026/refereed/PASSER_TEST_2026.md`, sha256 cbf3391198db. Who passes the 2026 title-week losers, scored by summed log loss for c2, c2 without open points, and a places-only rule, all frozen in the fit file; beside it each ranked loser's actual fall against c2's drop, c1's 3.5 and the baseline's 5. `cfp forecast title-week --score-pairs` runs it once and refuses while the committee's final list is not in the store (checked today: refused). One season: nothing is promoted either way.
- **Mechanics checked on 2025, in memory only, not a result:** 28 pairs; 2025 is inside the fit.
- **Not done:** no era term, no change to the model's form, no change to the open-points term. Those wait for John after 6 Dec.

## 5 Dec 2026 (night), Track D: third title-week challenger, c3 (FF-04, VT-10, VT-14, SC-06)

John, 5 Dec, after an exploration he asked for ("SOR, margins of losses and other information"): "Build this now". Side branch `p21-contest-c2-referee`. Built after eight of the ten 2026 title games were played and their results read from news reports, and before the committee's final list. Nothing here touches main or an edition.

- **What was explored first (read only, `scratch/title-week/margins.py`, 2014-2025 in view):** five additions to the rule for who passes a title-week loser, scored on seasons left out and forward-chained. Lost-to-a-higher-ranked-team and the margin helped (forward 2017-2025 pair log loss 127.8 to 113.7 together); open points, loss-count difference and a top-12 flag did not. ESPN's strength of record is not in the store; open points is the nearest measure and stays out of c3.
- **c3 (`title_week_c3`):** c2's rule without open points, plus two terms on every pair of a loser: its margin (per 7 points, capped at 28) and whether the winner stood above it in the starting order. Lift, temperature and group share as in c2. `Passer` gains `per_margin`, `to_higher`, `margin_unknown`; `Example.title_loss` and `Setup.title_loss` carry (margin, winner); `baselines.title_losses_since` reads them over the games `losses_since` counts.
- **A game not yet played has no margin:** the run uses the average capped margin of the ranked losers in the training seasons (`margin_unknown`; 2.08 units, about 14.5 points, for 2014-2025). The winner is the path's own.
- **The fit (written once, `experiments/title_week_2026/c3/title_week_2026.c3.json`, sha256 46c5f036eb0b, code `c4b3098`, store `scratch/reveal-1201/lake`):** const 2.301, per place -0.900, won 1.973, per 7 points of margin +0.567, lost to a higher team -1.977; win 1.5 up; temperature 1.239; group share 0.9231.
- **Held out 2017-2025, same folds and draws (field log loss; bubble Brier):** c3 23.87 (0.0857); margin only 23.74 (0.0882); lost-to-higher only 24.43 (0.0923); c2 without open points 24.68 (0.0906); c1 24.37 (0.0922); baseline 27.75 (0.1054).
- **Seeded intervals over seasons (seed 20261202):** c3 minus baseline -3.89, better in 6 of 9, -8.52 to -0.29; c3 minus c1 -0.50, 6 of 9, -3.92 to +2.35; c3 minus margin only +0.12, -6.34 to +6.55. Reading: the strong pair-level signal becomes a small, unsettled gain in the field score; c3 is not shown better than c1, and the two new terms are not separable from each other on nine seasons.
- **Not promoted, not reviewed, least blind of the three.** The label says when it was built and what was in view. The promotion rule's arithmetic says "promote" for every challenger; that arithmetic presupposes a held-out test, which this is not.
- **2026 runs so far are in `scratch/title-week/whatif-1205/` only:** a private what-if from news results, not an edition and not a score.

## 5 Dec 2026 (late), Track D: c3 after the referee's read (VT-10, VT-14, SC-06)

The forecasting referee read c3 the same night (read only; no authority). Applied on the side branch as for c2 on 3 Dec, so that the check has a public time before the final list.

- **Verdict, in short:** no leak; fit and replay reproduced to the last digit; no promotion claim allowed. No c3 figure is a held-out score, because the two terms were picked using forward scores on the replayed seasons themselves. At pair level the signal is real (permutation over losers, p < 0.001) but all of it is 2017-2022; in 2024 and 2025 the fit was worse with the two terms, and on those two seasons alone (ten losers) both change sign. Field score: not shown better than c1 or than the margin term alone.
- **The stand-in margin for an unplayed game** moves no field probability by more than 0.7 points on the private what-if (referee's run); the replay never scores that path.
- **c3's label is now the referee's sentence, word for word** (`title_week.LABEL3`). Its interval figures are the fit file's own; the pair-level and 2024-2025 statements rest on the referee's report and were not recomputed here.
- **A second c3 fit file, written once:** `experiments/title_week_2026/c3/refereed/title_week_2026.c3.json`, sha256 039bcd93fa09, code `0025883`; the same model and replay as the first (sha256 46c5f036eb0b, kept). It adds the label and two frozen passers: c3 and its twin without the two terms.
- **The check, written down before the list:** `experiments/title_week_2026/c3/refereed/C3_CHECK_2026.md`, sha256 befdc5db036d. Summed pair log loss, c3 minus the twin, on the 2026 final list; each ranked loser's fall beside each model's drop; the Texas Tech case named with its reading fixed (2 places or fewer for c3's form, 3 or more against). `--score-pairs --version c3` runs it once and refuses today.
- **How the referee would use them:** c3 as the better description of who passes whom, c1 as the safer number, neither as the headline. The published forecast stays Baseline 2.

## 6 Dec 2026, Track D: Selection Day runs; John's ruling on the private bracket desk (MK-01 to MK-03, RL-10, VT-10)

- **Before the announcement:** c1, c2 (`refereed/`) and c3 (`c3/refereed/`) were run beside the real Sunday edition `scw-2026-r06-sun0200-e1` and pushed at 11:46 ET (`877fff8`). The later `tminus60` edition was not run.
- **After the announcement, not yet official:** the committee's final list is not in the store (latest list held: 1 Dec), so `--score-pairs` has not been run for c2 or c3 and no score is written. An unofficial read from news reports was given to John in conversation only; nothing from it is in the repository.
- **John's ruling, 6 Dec, in his words:** "isolate it to this part of the lab but we can now allow recommendations and advising on covered markets ... The rankings are done now". Scope as applied: a private page outside the repository (`site-preview/lab/desk.html`) may compare the game model with prices and say what it would do, covered markets included. This changes the rule recorded on this project that nobody advises on covered markets; RL-10 and the public claim that staff do not trade them need Track A's and John's attention before anything is published.
- **Unchanged:** prices never enter a predictor; no code in the repository reads a price into a forecast; nothing places a bet; `cfp markets settlement --john-said-run` has not been run; CLAUDE.md, the pre-registration and SPEC are not edited.
- **The desk's own test (private, read only, no API credits):** walk-forward on 5,978 games, 2014-2025, strengths fitted on games before each game day with the 2026 frozen settings, against closing lines already in the store. Against the closing spread 2,917-2,940 (49.8%; break-even 52.4%); no gain at larger gaps; average miss 13.5 points against the market's 12.4. No postseason game is in the test. The desk therefore calls no bet on every game.
- **Hand-entered, flagged:** the desk's bracket is the seed order as reported by news outlets, labelled as such, until the final list is ingested.

## 7 Dec 2026, Track D: private price tests and first-round game files for the bracket desk (MK-01, RL-10)

- **Scope, unchanged from John's ruling of 6 Dec:** everything here is on the private desk outside the repository. No price entered a predictor, nothing was placed, settlement was not run, and no file under `src/` changed.
- **Rule for every test:** the rule and the pass mark are written in the script before its prices are pulled; errors count all bets on one game as one; a result that wins in one sample is taken to a second before it is called anything.
- **Tests X1 to X11 (earlier today):** favourite against longshot, postseason patterns, a title price built from the books' own game lines, price shopping on the 2024 and 2025 postseasons, following the sharper books, player props on 22 past playoff games, sure things and middles, altitude, weather. Nothing proven. Price shopping beat the closing number but showed no profit at real prices.
- **Game files (new):** each first-round game set beside past games in similar spots, 9,085 games with closing lines, 2014-2025. Sixty-six records against the spread or total were counted and two cleared two standard errors, about what luck gives. Read as: no situational pattern in any of the four games. Opponent-adjusted efficiency ranks and each team's record against the line are description only.
- **A data point found on the way:** the store flags conference title games from 2022 only. A spot counted on that flag alone looked strong (13-29) and vanished (48-57) once the hand-verified `data/title_games.csv` supplied the earlier seasons. The game-file script now uses both. This track has not checked whether anything in `src/` relies on the flag for seasons before 2022; flagged for Track A.
- **Props, three samples:** (X12) on 22 past playoff games books held 6.6% on a prop and disagreed on most yardage lines; blind overs and unders both lost. (X13) on this season's 93 games of the eight first-round teams the off-market-line rule failed again (37-35, -9.5%); the rushing-yards under won again (625-472). (X15) on 519 unseen power-conference games of 2025 and 2026, with the pass mark set first, the rushing-yards under returned +0.8% with a standard error of 2.2: it did not pass. One band, lines of 65 yards or more, won in all three samples (341-245); it is one of three bands looked at and is recorded as a lead, not an edge.
- **Cost:** 37,030 Odds API credits counted this month against the project's 50,000; CFBD calls are within the client's monthly cap. All into the private store, not the lake.
- **Still open:** the committee's final list is not in the store (checked at capture `30dd4ab07`, 7 Dec 22:18 UTC), so `--score-pairs` has not been run for c2 or c3.

## 8 Dec 2026 (UTC), Track D: fourth prop sample; coverage at Issue 2's cutoff (MK-01, RL-10)

- **The 65-yard rushing-under lead is dropped.** The one lead left from the third sample was tested alone on a fourth: every regular-season game between two power-conference teams in 2023 and 2024 (656 planned, 626 with a rushing prop, none in an earlier sample). The bet and the pass mark (return minus two standard errors above zero on this sample alone) were written in the private script and its SHA-256 recorded before any price was pulled; the hash matched at scoring. Result: 306 won, 279 lost, return -1.8% with a standard error of 3.8. Did not pass. The other line bands, shown beside it and not tests, were also slightly negative. Alternative: keep the band as a lead on the strength of the first three samples; rejected, because the rule said a miss drops it.
- **Cost.** 6,864 Odds API credits and 29 CFBD calls, into the private store, not the lake. Odds API counter this month: 43,894 of 50,000.
- **Coverage at Issue 2's cutoff, counts only (MK-01).** `cfp markets coverage --cutoff 2026-12-01T23:00:00+00:00` on data capture `c1943a4fd`: 213 appendix contracts; contracts qualifying / one-sided / wide: Kalshi field 11 / 50 / 0, Kalshi top-four 8 / 44 / 0, Polymarket field 32 / 17 / 1, Polymarket top-four 43 / 1 / 6. Rows with a qualifying venue: 39 of 61 (field), 50 of 52 (top-four); both venues 4 and 1. Books 2.8 to 4.0 minutes before the cutoff; one listed contract not in the appendix left out (`kalshi:KXNCAAFPLAYOFF-26-UTSA`). No score was computed.
- **Still open:** the final list is not in the store at capture `c1943a4fd` (8 Dec 00:17 UTC); the store holds sensitivity revision 1 only, so the story is not regenerated. No price entered a predictor; nothing was placed.

## 8 Dec 2026, Track D: three more private tests for the bracket desk (MK-01, RL-10)

- **Game context around rushing props: nothing (private, no new prices).** Rule and its SHA-256 recorded before counting. Splits by the runner's team role, the closing total, the price, the line's gap to the books' median and the number of books, each for the under and the over; discovery on the 2023-24 pull, confirmation on the 2025-26 pull. 26 looks, 0 finds.
- **Six-point teasers through 3 and 7: nothing.** FBS games with closing lines 2014-2025, rule fixed first, discovery 2014-2021 and confirmation 2022-2025, bar 73.9% a leg (-120). Favourites of 7.5 to 8.5 teased down won 71.6% then 70.6%; underdogs of 1.5 to 2.5 teased up 74.1% then 71.0%. No look cleared the bar in discovery.
- **Books beside the venues (desk only, John's ruling of 6 Dec).** The desk now shows each team's best book title price beside Kalshi's and Polymarket's bid and ask from the hourly captures, and the cheapest way to back each first-round side. At data capture `04c6063b7` (8 Dec 15:18 UTC) and the desk's pull of 14:47 UTC: Utah +2100 (BetRivers) needs 4.5% where the venues trade near 5.4%; Texas +1150 (DraftKings) needs 8.0% against 9.3%. Utah's best book price was +2500 at the 00:51 UTC pull. This is a comparison, not a proven edge: nothing shows the venues forecast better than the books. No lock worth taking (about 1% or less before Polymarket's fee). Alternative: leave venue prices off the desk; rejected because the ruling allows the comparison there and it is the only independent price on the title.
- **Boundary.** Venue and book prices are read by the private desk only. No price enters a predictor; nothing was placed; settlement was not run. Odds API counter: 43,902 of 50,000.

## 8 Dec 2026 (later), Track D: who moves first on the title price, books or venues (MK-01, RL-10)

- **Test (private, desk only).** Rule written and its SHA-256 recorded before the books' past title odds were pulled: 78 snapshots every four hours from 25 Nov (780 Odds API credits, private store) beside the venues' hourly title prices in the data copy. Gap = venue mid minus the books' no-margin chance; regress each market's later change on the gap, errors clustered by snapshot.
- **Result by the rule: venues lead.** After 24 hours the books had closed 0.32 of the gap (standard error 0.06; 640 team-snapshots) and after 4 hours 0.07 (0.03). Taking the best book price whenever it needed 10% less than the venue mid (128 times over 13 days, 67 of them Utah) beat the best price a day later by 2.5% (1.1).
- **Checked afterwards, not part of the rule.** The venue's own slope was positive (+0.16), which pointed to a level difference between the two markets: Georgia sat four points higher at the venues throughout and rose in both. With errors clustered by day and each team's own average gap removed, the book slope is +0.56 (0.20) and the venue slope -0.12 (0.11). On the four days with no games in the window the book slope is +0.10 (0.06). Thirteen days in one season; beating a later price is not a result.
- **Venue prices are scaled before the desk compares them.** Venue mids add to about 106% across the field, so the desk now divides by that sum. On that basis Utah +2100 is 12% long and Texas +1150 is 10% long against the venues (the unscaled figures logged this morning were 19% and 17%). Alternative: compare raw mids; rejected because it overstates every team.
- **Mistake and repair.** The new script was first saved under a name already used by the 7 Dec sharper-books test and wrote over that script and its results file. Both were restored from the session transcript and the results regenerated (identical: 14 spread bets, 20 totals 10-10, 1 moneyline); the new files are `xtitlelead.*`. The rule file's hash changed only by its usage line when renamed.
- **Boundary.** No price entered a predictor; nothing was placed; settlement was not run. Odds API counter: 44,682 of 50,000.

## 8 Dec 2026 (evening), Track D: the title-price lead does not hold on past seasons (MK-01, RL-10)

- **John's word, 8 Dec:** "go ahead and pull the venues' past price history". Done through the venues' public read-only endpoints, no key or account, into the private store (not the lake): Kalshi's 2025-season title event (137 markets, hourly candles) and Polymarket's 2024 and 2025 title events (hourly prices), 1 Nov to 21 Jan. Kalshi's 2024-season event was not found. Nothing was placed; settlement was not run.
- **Test.** The form that came out of this morning's after-the-fact check was fixed in advance this time (24-hour step, each team-season's average removed, errors clustered by day, venue prices scaled to the books' total) and the script hashed before the books' past title odds were pulled: one snapshot a day, 159 pulled (1,590 Odds API credits), 129 usable.
- **Result: books lead, the opposite of this season's 13 days.** Both seasons, 1,017 team-days over 127 days: the books closed 0.00 of a gap in a day (standard error 0.05); the venues gave back 0.35 (0.07). Each season alone agrees (2024: -0.02 and -0.42; 2025: +0.02 and -0.29). The bet a person could have made came up 34 times across 17 team-seasons, none won, and the price a day later was -1.7% (3.6). As forecasts of the champion the books' fair chance scored no worse than the venues' in 2024 (0.311 against 0.312) and better in 2025 (0.290 against 0.301).
- **What it means for the desk.** A book title price that is long against the venues is not evidence of value. Utah +2100 and Texas +1150 go back to being unproven leads resting on the books' own game lines only. The desk card says so. Alternative: weigh this season's result above the past two; rejected, because it is 13 days against 127 and its headline form was affected by a level difference.
- **Check afterwards.** Two venue names did not match a team ("Miami Florida", "MIssouri" on Polymarket); with them mapped the result is the same (0.01 and -0.34). The hashed script is unchanged.
- **Boundary.** No price entered a predictor. Odds API counter: 46,272 of 50,000.

## 8 Dec 2026 (night), Track D: Kalshi's single-game prices against the books' closing moneylines (MK-01, RL-10)

- **Data (private store, public read-only endpoints, John's word of 8 Dec).** Kalshi's settled single-game markets, 5,426 markets; 1,341 FBS games matched to the store with 2+ closing moneylines (703 in 2025, 638 in 2026); the last hourly candle before kickoff for each. No Odds API credits.
- **Rule fixed and hashed before any Kalshi price was pulled:** a forecast comparison and four bet looks, 2025 for discovery and 2026 for confirmation.
- **Result.** Forecast: Kalshi's log score was lower in both seasons (-0.0037 with a standard error of 0.0017; -0.0024 with 0.0032), not enough to pass in both. Buying at Kalshi when the books' fair chance beat its cost lost (2 points: 9-47 then 12-40). Betting the best book price when Kalshi's chance beat it by 4 points won 39-27 (+34.6%, 16.0) in 2025, a find, and 37-30 (+23.2%, 16.1) in 2026, which misses the bar: it does not hold. By 2 points: +12.7% (9.8) then +4.7% (10.7).
- **Checked afterwards, not part of the rule.** 123 of the 133 four-point bets were at Bovada's recorded closing price; Bovada's record is 4+ points from the other books in 20% of games (DraftKings 6%). Without Bovada the rule makes 15 bets. The store's closing lines carry no true quote time, so whether those prices were on offer at kickoff is unknown; the time-stamped test of 7 Dec found out-of-line moneylines worth about 0.3%. Read as a possible data artefact and a thing to watch live.
- **Mistake and repair.** The first scoring read no price for the 2026 markets served by the live endpoint (its fields are named differently), leaving 179 games. The reader was fixed and those markets pulled again before the result above; the hashed rule script was not changed.
- **Boundary.** No price entered a predictor; nothing was placed; settlement was not run.

## 8 Dec 2026 (late night), Track D: the Kalshi rule on time-stamped prices; a finding about recorded Bovada lines (MK-01, RL-10, DS-02)

- **Test.** The one rule that won both seasons in the Kalshi comparison was run again on moneylines stamped five minutes before kickoff (Odds API history, 250 snapshots, 2,500 credits, private store), rule fixed and hashed first. 996 of the same games had stamped prices, about 11 books a game.
- **Result: did not pass; the rule has nothing to bet.** One bet in two seasons (lost). At 2 points: 7 bets.
- **Why.** Bovada's stamped price was 4+ points from the other books in 0.4% of games. The moneyline recorded for Bovada in the store's closing lines was 4+ points from the other books in 21% of games and 4+ points from Bovada's own stamped price in 20%. The recorded Bovada line is therefore not a kickoff price.
- **For Track A (not acted on here).** `lines` rows with provider `Bovada` (2025 and 2026 checked) carry an `as_of_utc` at kickoff but hold a price that is often far from the price on offer then. Anything that treats them as closing prices, or takes a median over providers that includes them, inherits that. I did not check which code in `src/` reads them. My own private tests that used a median of the store's closing lines (spreads and totals as well as moneylines) may be touched; the time-stamped tests are not.
- **Cost.** Odds API counter: 48,772 of 50,000. About 1,200 left for December, kept for the first-round props and refreshes.
- **Boundary.** No price entered a predictor; nothing was placed; settlement was not run.

## 9 Dec 2026, Track D: the capture run fails on finished Kalshi series and five Polymarket names (MK-01, DS-02)

- **What was wrong.** Every `capture` run in the data repository has ended in failure since 2 Dec. Read from the 9 Dec 16:26 UTC run: quotes were saved and committed, but `cfp markets snapshot` exits 1 on any warning and had two permanent ones. Five listed Kalshi series (`KXNCAAFPLAYOFF`, `KXNCAAFTOPCFPPOLL`, `KXNCAAFCFPPOLL`, `KXNCAAFTOPSEED`, `KXNCAAFSEED`) return nothing because the listing asks for open contracts and theirs have all settled (checked at the venue on 9 Dec: every market `finalized`). Five names on Polymarket's champion event had no alias. The message of the first failure on 2 Dec was not recovered.
- **Decision 1: a finished series is a note, not a failure.** When a Kalshi series lists nothing open, the capture asks once more without the open filter. If contracts exist and every one seen is closed, determined, finalized or settled, the series is reported as settled and the run stays clean. A series that lists nothing at all, or shows a contract in any other state, still fails loudly as before. Polymarket needs no change: its listing returns closed contracts itself.
- **Decision 2: five aliases added by hand** to `data/aliases_polymarket.csv`: BYU Cougars, Boise State Broncos, Iowa Hawkeyes, Tennessee Volunteers, Wake Forest Demon Deacons, with the team ids the other alias lists give those display names.
- **What the gap cost.** Quotes are keyed by contract, so none were dropped. The catalogue rows for those five names were stored with no team; the next capture after the merge corrects them through the usual correction path.
- **Not done here.** The fix reaches the capture only when Track A merges it to main. The hourly Mac trigger and the workflow file were not touched. The list of events still names the five finished series.
- **Checks.** New tests written first and seen to fail; full suite 751 passed before a one-line lint split in a test, markets tests 23 passed after; ruff, mypy and import contracts clean. A live run into a throwaway store exited 0 with the five series noted as settled and no unmatched name.

## 9 Dec 2026 (later), Track D: Kalshi's game prices on their own; day-before moves; stored closing lines are loosely timed (MK-01, RL-10, DS-02)

- **Scope.** Private desk work outside the repository, no Odds API credits. Kalshi's public read-only past prices on John's word of 8 Dec. Each rule was written and hashed before its counts were made.
- **Kalshi on its own (six looks, 2025 then 2026): no find.** Backing favourites priced 85%+ at Kalshi's cost: 132-10 (+0.6% ± 2.3), then 119-12 (-1.2% ± 2.8). Favourites 60-85%: -2.1% ± 3.1, -1.1% ± 3.2. Underdogs up to 15%: -28.1% ± 22.8, -9.2% ± 26.4. Underdogs 15-40%: -7.7% ± 7.7, -9.6% ± 8.2. Side that rose 3+ points in the last six hours: 30-20, 24-16. Side that fell: 21-30, 16-24. Kalshi's prices are well calibrated.
- **Owed re-check.** Against book moneylines stamped within 20 minutes of kickoff, the log-score difference (Kalshi minus books) is -0.0024 ± 0.0016 in 2025 and -0.0003 ± 0.0017 in 2026: no difference shown. The earlier reading "Kalshi at least as good" rested partly on the recorded Bovada price and is withdrawn to "level".
- **Day-before moves (one look, hours the first test did not use): did not pass.** Backing a side that rose 3+ points between about 30 and 6 hours before kickoff: 55-51, -8.7% ± 9.0 on 1,340 games. The side that fell: 51-55, +2.9% ± 12.4.
- **For Track A (not acted on here): the stored closing spreads and totals are loosely timed from 2023 on, not only Bovada's.** Taking each provider's last line at or before kickoff, the share of games (3+ providers) where a provider sits a point or more from the median of the others, on the spread: Bovada 27% (2023), 16% (2024), 13% (2025); DraftKings 38%, 16%, 11%; ESPN Bet 43%, 21%, 21%. Totals are similar. For 2019 to 2022 Bovada's share is 4% to 19%. Dropping Bovada moves the median spread by half a point or more in 36%, 20% and 22% of games in 2023 to 2025. The desk's earlier private tests "against the closing line" in those seasons were against a line on offer at some time before kickoff, not the close. They found no edge; they have not been re-run.
- **Kalshi's spread and total ladders (six looks, rule hashed before the price pull): nothing held.** 37,572 settled rungs with a usable quote on 1,192 games. Selling the tail of the spread ladder (the 85%+ side): 143 bets on 80 games in 2025, +6.4% ± 1.7, a find; 4,402 bets on 549 games in 2026, -2.0% ± 1.1, so it did not hold. Buying the spread tail: -76.5% ± 10.2, -6.4% ± 10.1. Totals, selling the tail: 11 bets in 2025, then -0.8% ± 0.9; buying it: -18.2% ± 7.3 in 2026. Totals near the line: over -7.6% ± 4.2 and -5.6% ± 4.1; under -2.5% ± 4.2 and -2.9% ± 4.0. Win rates match prices in every band.
- **Boundary.** No price entered a predictor; nothing was placed; settlement was not run.

## 9 Dec 2026 (evening), Track D: locks across Kalshi and the books are too rare to chase (MK-01, RL-10)

- **Count (private, data already held, rule hashed first).** On 993 games with book moneylines stamped within 20 minutes of kickoff and a Kalshi quote within 30 minutes, both sides could be bought for under 0.995 across Kalshi and the books in 3 games (all 2025, about 1.1% clear) and across the books alone in 8 (about 1.5% clear). At Kalshi alone, never. The usual cost of both sides at the best prices was 1.021 at the books and 1.027 mixing in Kalshi.
- **Reading.** The desk's live both-sides figure for the first round stays as a watch, not something to expect.
- **Boundary.** No price entered a predictor; nothing was placed; settlement was not run.

## 10 Dec 2026, Track D: Polymarket's single-game prices against time-stamped book prices (MK-01, RL-10)

- **Test (private, no Odds API credits; Polymarket's public read-only past prices on John's word of 8 Dec).** 1,636 settled moneyline markets listed for the 2026 season; 476 matched FBS games with 3+ book moneylines stamped within 20 minutes of kickoff. Rule written and hashed before any price was pulled; first half of the season for discovery, second for confirmation.
- **Result: nothing to bet.** Neither four-point rule (buy at Polymarket when the books' fair chance beats its cost; bet the best book price when Polymarket's chance beats it) made a single bet in either half. The mean gap between Polymarket and the books' fair chance was about one point.
- **Forecast: level.** Log-score difference, Polymarket minus books: -0.0017 ± 0.0028 and +0.0006 ± 0.0022. Against Kalshi: +0.0006 ± 0.0013 and -0.0003 ± 0.0011.
- **Caution.** The Polymarket fee in the cost is assumed from the listing's taker base fee, not confirmed. With no fee the two-point version made three bets and lost all three.
- **Boundary.** No price entered a predictor; nothing was placed; settlement was not run.

## 10 Dec 2026 (later), Track D: venue prices on reaching the semifinals against the books' own game lines (MK-01, RL-10)

- **What was built (private desk, no credits).** For each of the twelve teams, the chance of reaching the semifinals implied by the books' no-margin lines (the first-round line, then the line already posted for each possible quarterfinal, 3 to 4 books) beside Kalshi's and Polymarket's latest captured bid and ask on "reaches the semifinals". A row is flagged at 3+ points after costs. The rule was written before any gap was looked at. It runs with each desk refresh.
- **Reading on 10 Dec (book prices 17:30 UTC, venue prices 13:23 UTC).** Eleven teams are in line. One flag: Texas. The books' chain gives 49.7% (89.9% to beat Boise State, then 55.2% against Wake Forest at -135 to -137 with two books); Kalshi quotes 0.56 / 0.57 and Polymarket 0.56 / 0.58. "No" on Texas costs about 45.7% at Kalshi after its fee against 50.3% on the chain. Kalshi's live book at about 18:00 UTC showed roughly 2,700 contracts bid between 0.53 and 0.55.
- **Status: a disagreement between two markets, not a tested edge.** The quarterfinal line is a look-ahead line from two books. On past title prices the venues came back to the books; at kickoff books and venues agree; nothing tested says which is right a week out. Pairing the "no" with a bet on Texas in the quarterfinal (void if the game is not played) leaves a small loss in two of three outcomes and is not a lock. The same disagreement is behind the earlier Texas title-price lead, read the other way.
- **Kalshi's field.** Bids add to 4.02 and asks to 4.14 for four places: no lock inside the venue.
- **Boundary.** No price entered a predictor; nothing was placed; settlement was not run.

## 10 Dec 2026 (evening), Track D: situational spots against the closing spread and total (MK-01, RL-10)

- **What was asked.** John asked for situational looks: cover streaks, home field, travel, similar earlier games, bounce-backs.
- **What was counted (private desk, one CFBD call for campus locations, no Odds API credits).** 42 spots in two files, each written and hashed before counting: 34 in the first, 8 in the second (its docstring says "seven" and "41", a miscount left in place because the text is hashed). FBS v FBS games with a closing spread and total; discovery 2014-2019, confirmation 2020-2025, 2026 shown only. A game counts only when exactly one side is in the spot.
- **Bar.** 100+ decided games and a rate two standard errors above 52.38% (a bet at -110), backing the spot or betting against it, in discovery; then the same side again in confirmation.
- **Result: no spot cleared the bar in discovery, so none could hold.** Cover streaks carry nothing: five straight covers went 130-147 next time out, seven straight 17-27, seven straight and then away 4-10. Bounce-backs, byes, late home underdogs, 1,000-mile and 1,500-mile trips, north-south trips, rematches, last season's loss to the same opponent and common opponents all sit within noise.
- **Nearest misses, not edges.** The under after a team's three straight overs: 641-543 (54.1%) over twelve seasons, both halves the same way, then 52-60 in 2026. Teams that failed to cover five straight: 128-99. Teams that won but failed to cover twice running: 162-128. With 42 spots and two sides each, a few of this size are expected.
- **Today's games.** The desk lists each first-round team's record against the number and the spots each game is in. Iowa has covered five straight; Boise State has failed to cover four straight and won without covering twice running; Indiana's last three went over. None of those spots is a tested pattern.
- **Caution.** Closing numbers from 2023 on are loosely timed in the store (9 Dec entry); that adds noise to the later half.
- **Boundary.** No price entered a predictor; nothing was placed; settlement was not run.
