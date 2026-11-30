# Selection Day runbook for the market contest (Sunday 6 Dec 2026)

Written by Track D, 29 Nov 2026. The contest is fixed by `docs/PREREGISTRATION_2026.md` and
`docs/PREREGISTRATION_2026_CLARIFICATIONS.md`; neither is edited. The committee's announcement is the
outcome. Nothing in this runbook trades, advises or prices anything.

Times are ET (UTC in brackets). The committee's show is listed for noon to 3 p.m.

## Before the day

| Step | Who | Needs John |
|---|---|---|
| `p21-contest` reviewed and merged, CI green | Track A | merge decision |
| Issue 2 (Tue 1 Dec, cutoff 18:00 ET [23:00]): after it is out, run `cfp markets coverage --cutoff 2026-12-01T23:00:00+00:00`. Counts only. | Track D | no |
| Hourly capture still running; last capture before each cutoff is no more than 30 minutes old (Issue 1's was 11 minutes) | Track A | no |
| Issuer writes `label_leak_source` beside `label_leaked` (paragraph 4) | Track A | field name |
| Ruling on the first real settlement run (see below) | John | yes |

## On the day

| When | Step | Who | Needs John |
|---|---|---|---|
| 02:00 [07:00] | Issue 3 goes out (issue path). | Track A | as for any issue |
| after | `cfp markets coverage --cutoff 2026-12-06T07:00:00+00:00`. Counts only: contracts qualifying, rows with one venue and with both, rules text in each book's capture, contracts outside the appendix. | Track D | no |
| 11:00 [16:00] | Issue 4 goes out. | Track A | as for any issue |
| after | Coverage again at `2026-12-06T16:00:00+00:00`. | Track D | no |
| noon to 3 p.m. | The committee announces the bracket. Nothing is scored during the show. | — | — |
| after the show | The Selection Day release is ingested (`ingest-release`), as for every release. | Track A | as usual |
| after the CFP posts its bracket | Track D proposes twelve rows for `data/cfp_brackets.csv`: season, team id, team, seed, `in_field` yes, the CFP's own bracket release address, a second source on another site, first-public time in UTC. Twelve teams, seeds 1 to 12 once each, nobody else. | Track D proposes | **John approves each row against both sources** |
| after approval | Rows committed. The loader refuses an "out" row, a missing seed, a first source not on collegefootballplayoff.com, a second source on the same site, a team id the store lacks, a first-public time before the show or after the time the store is read. | Track D | — |
| after the data repository holds the release | `cfp markets contest --season 2026 --out <folder outside the store> --as-of <time>`. First run with outcomes. It checks two hashes and token times first, the preregistration's and the clarifications note's; if any fails the report reads "market contest not run" and holds no score. | Track D | **John says run** |
| same run | The rules engine is run on the Selection Day release as a cross-check. A difference from the announced bracket is printed as a rules finding and changes no outcome. | Track D | reads the finding |
| after | Report to John: the summary as printed and the JSON document. Nothing is published by Track D. | Track D | **John decides what is published** |

If the CFP's own release does not print seeds on the day (in 2024 and 2025 the Selection Day ranking
release did not), the rows wait until a CFP page does. Nothing is typed from a broadcast or a third party
alone. Logged in DATA_GAPS if it happens.

## What can stop the contest, and what the report then says

- The preregistration's or the clarifications note's hash or token time fails: "market contest not run".
- No bracket rows for 2026: the command refuses and writes nothing.
- The store's last release is not the Selection Day one: refused.
- An issue with no field section, a conditional field forecast, a replay or rehearsal edition, a corrected
  edition, or a leaked edition with a dated public source: counted as excluded with its reason. Issue 1 is
  already in this group (field section not delivered).
- No issue scored at all: status "no issue scored"; the issues are still listed.

## The settlement capture

`cfp markets settlement --john-said-run` asks Kalshi for the settled listing of each contest event and
archives the answer. It is read-only, costs no credits, and has never been run. It runs only when John
says so, some days after 6 Dec when the venues have settled. Polymarket needs no call: its closed
contracts stay in the listing the hourly capture already archives.

Unconfirmed, because the readers were built on made-up payloads:

1. That Kalshi's `/events` listing accepts `status=settled` with `series_ticker` and nested markets, and
   returns every contract of the event in one page. More than one page is refused, not followed.
2. The words Kalshi uses for a settled contract's status. The reader accepts `determined`, `finalized` and
   `settled`; any other status is read as not settled.
3. That the result field is `result` with `yes` or `no`. Anything else is reported as "other", never
   guessed.
4. That Polymarket marks a settled market `closed` with `outcomePrices` of exactly 1 and 0. Anything else
   is reported as "other".
5. Whether the hourly Kalshi capture, which asks for open contracts, keeps listing a contract between the
   announcement and settlement. If not, its last book is still in the archive; only the listing stops.
6. Whether either venue edits a contract's rules text at settlement. A change after the last scored
   cutoff excludes nothing but is reported.

On the first real run, before any comparison is trusted: read one raw payload per event by eye; count
contracts against the appendix (61 and 52 at Kalshi); confirm every contract has a result or is listed as
unsettled; then run the contest report and read the settlement section. A venue result that differs from
the announced bracket is reported and changes no outcome.

## What the final report holds

Per event (make the field: primary; top-four seed: secondary, reported apart) and per horizon (issue 1,
issue 2, issues 3 and 4):

- paired log loss, ours minus the benchmark, probabilities clipped to [0.000001, 0.999999] for log loss
  only, with clip counts; the benchmark is the median qualifying venue;
- rows with one qualifying venue (and which) and with both; unmatched rows, split into no qualifying venue
  and no probability in the edition; teams with a probability and no contract;
- contested rows, benchmark between 0.05 and 0.95 inclusive;
- each venue alone on its own rows; Brier scores;
- 95% intervals from 10,000 bootstrap resamples over teams, seed 2026, with the caveat that teams within
  one season are not independent and the interval understates the uncertainty; no season-block interval;
- the bubble row, marked descriptive;
- issues scored and excluded side by side, each exclusion with its reason;
- every row, every book with its depth, every excluded quote with its reason;
- rules text: contracts seen to differ (last capture that matched, first that differed) and contracts
  with the text missing in an issue's capture; contracts a venue listed that the appendix does not;
- the venues' settlements against the announcement;
- the bracket's sources, first-public time and file hash, and the rules cross-check.

It is labelled "pilot: one season; no claim", states every result as against Kalshi and Polymarket, and
makes no statement about sportsbooks.

## Known before the day

- Kalshi listed `KXNCAAFPLAYOFF-26-UTSA` on 29 Nov 02:06 UTC, after the hash. It is not in the appendix
  and is left out and named.
- At Issue 1's cutoff, 6 of 61 field rows and 4 of 52 top-four rows had both venues qualifying; most
  Kalshi books were one-sided.
