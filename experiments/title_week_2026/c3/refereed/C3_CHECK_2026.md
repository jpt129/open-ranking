# c3 on the 2026 final list: a check written down before the list

Written on the night of 5 Dec 2026 (ET), after the title games and before the committee's final list of
6 Dec. Track D, branch `p21-contest-c2-referee`. An experiment beside the published forecast; it is not part
of `docs/PREREGISTRATION_2026.md`, changes nothing in it, and promotes nothing. It follows the forecasting
referee's read of c3 the same night.

## What is frozen

`title_week_2026.c3.json` in this folder, sha256 `039bcd93fa09ea6cc89c87e5592085c6107b9f17590cdc3a3116c057adca91ce`, written by code `0025883`. Its
`passer_test.passers` holds two rules for the chance that a team below a title-week loser is ranked above it
in the final list, both fitted on the final lists of 2014 to 2025:

| Name | Reads |
|---|---|
| `c3` | places apart, whether the team below won, the loser's margin, whether the winner stood above the loser |
| `no_open_points` | places apart, whether the team below won |

## Data, statistic, command

The pairs are `cfp.forecast.title_week._pairs` on the 2026 final example at the cutoff an hour before the
reveal: each team of the 1 Dec top 25 that lost in title week with each of the eight teams below it that did
not lose. Margins and winners are read from the store at that cutoff, not from news. The statistic is summed
pair log loss, `c3` minus `no_open_points`, on the same pairs. Beside it, each ranked loser's actual fall
against c3's drop, the twin's drop, the first challenger's 3.5 and the baseline's 5.

    uv run cfp --lake <lake> --data data forecast title-week --season 2026 --version c3 \
        --out experiments/title_week_2026/c3/refereed --score-pairs

It refuses while the final list is not in the store and writes `passer_test_2026.c3.json` once. No score of
any kind is computed on 2026 before the committee's announcement.

## How it will be read, decided now

- One season, about 25 to 30 pairs sharing 5 to 7 losers: nothing is promoted either way.
- Difference below zero: the first twelve-team season in which the two terms help.
- Difference at or above zero: three of three twelve-team seasons against (2024 and 2025 were both worse with
  the terms on the forward fit). Drop or era-gate both terms for 2027.
- Named case: Texas Tech, ranked 9th on 1 Dec, lost the Big 12 title game by one point to the team ranked
  2nd (as reported; the store's result governs). c3 drops it 0.74 places, the first challenger 3.5. A fall of
  2 places or fewer is read for c3's form; 3 or more against.

## Known limits

c3 was built after eight of the ten 2026 title games were played and read. This check is blind to the final
list only.
