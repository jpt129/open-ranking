# Who passes the 2026 title-week losers: a test written down before the games

Written 3 Dec 2026, before this week's conference title games and before the committee's final list of
6 Dec. Track D, branch `p21-contest-c2-referee`. An experiment beside the published forecast. It is not part
of `docs/PREREGISTRATION_2026.md`, changes nothing in it, and promotes nothing.

## What is frozen

The file `title_week_2026.c2.json` in this folder, sha256
`15427d7c10ca6f1f8d6e042f0f3e7bf1c46d0dc7e6901eef9204f46692106394`, written by code `0751148`. Its
`passer_test.passers` holds three fitted rules for the chance that a team ranked below a title-week loser
is ranked above it in the final list, all fitted on the final lists of 2014 to 2025:

| Name | Reads |
|---|---|
| `c2` | places apart, whether the team below won that week, open-points gap |
| `no_open_points` | places apart, whether the team below won |
| `places_only` | places apart |

## The data

The pairs are the ones the rules were fitted on in earlier seasons (`cfp.forecast.title_week._pairs`):
each team of the committee's 1 Dec top 25 that loses in title week, with each of the eight teams ranked
below it in that list that does not lose; a pair with neither team in the final list is left out. The
outcome is whether the lower team is above the loser in the 6 Dec list. Open points are as of the 1 Dec
reveal. Results and the final list are read from the store at the cutoff an hour before the reveal.

## The statistic

Summed log loss over those pairs for each of the three rules, and two differences: `c2` minus
`no_open_points`, and `c2` minus `places_only`. Beside them, one row for each ranked loser: places it
actually fell, against c2's drop, the first challenger's 3.5 and the baseline's 5.

## The command, run once after the final list is in the store

    uv run cfp --lake <lake> --data data forecast title-week --season 2026 --version c2 \
        --out experiments/title_week_2026/refereed --score-pairs

It refuses while the final list is missing, and it writes `passer_test_2026.c2.json` once. No score of any
kind is computed on 2026 before the committee's announcement.

## How it will be read, decided now

- One season, about 25 to 30 pairs, which share losers. Nothing is promoted either way.
- `c2` lower than `places_only`: support for the win term.
- `no_open_points` no worse than `c2`: a third null for the open-points term, after the pair fit on seasons
  left out and the replay outside 2017.
- Ranked losers in the top 12 falling one place or less on average, as in 2024 and 2025: support for an era
  term in a 2027 model.
- The 2026 field score cannot separate c2 from the first challenger; two or three teams decide it.

## Known limits

The form of c2 was chosen with 2014 to 2025, the 2026 forecasts and the 1 Dec list in view. The test is
blind to the 2026 title-week results and the final list only. The six-conference group rule is not tested
here.
