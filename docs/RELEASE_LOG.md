# Release log

One entry per Open Ranking release or rehearsal, written as the steps of `/release-open-ranking` are run:
date and operator; code commit; golden test result; data repository commit after the results ingest (the
store the edition is built from); pairings check FILE line; edition id, SHA-256 and snapshot hash;
sensitivity, gate and publish results; data repository commit that holds the edition.

## 2026-11-30 — `or-2026-20261130t1100z-e1` (first published edition; operator Claude, on John's order)

- Run at 12:13–12:18 ET Monday, six hours after the 06:00 ET cutoff: the session was not running at the cutoff, and the title rows the snapshot needs were approved on Monday.
- Code `1478a7f`, tree clean, hook `scripts/hooks`; golden test: 1 passed.
- Store: fresh clone of the data repository at `1953385c`; results ingest `or-1130` (2 CFBD calls, 25 new, 2 corrected), pushed as `9423cda`.
- Pairings check: `FILE: VALID`.
- Edition `or-2026-20261130t1100z-e1`, cutoff 2026-11-30T11:00:00Z, live; SHA-256 `7326156923d781a06767063de88a1231064f08fbb4306918d345257d47e53152`; snapshot `508ac09a1b4f2e338ffedc3b809767cffd23c1646090379ac2eb97acace87198`; 890 games, 138 teams; omissions: 2867 with no FBS team, 7 not final at the cutoff.
- One of the seven was final in fact: Hawai'i 16, Sacramento State 13 (kickoff 29 Nov 04:00 UTC). Its result first reached the store in this run's ingest, after the cutoff, so the snapshot does not see it. It is an FCS win (0 points, outside the fit): no total or rank changes; Hawai'i's ledger lacks the row and its record reads one win short. The other six are scheduled games (title games and Army–Navy).
- Sensitivity: written. Gate: passed (all checks). Published to `site/open-ranking/` (John pushes `site/`). Data repository commit holding the edition: `d5921f4`.
