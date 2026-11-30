#!/bin/sh
# Run the forecast issue that is due now, if any. Meant to be started well before the cutoff (up to three
# hours); safe to start more than once.
#
#   LAKE=<lake dir> scripts/issue.sh              the issue due now
#   REHEARSAL=1 LAKE=<lake dir> scripts/issue.sh  dry run of the next issue against a temporary copy of the lake
#
# Before the cutoff it refreshes inputs: committee releases, AP poll and votes, game results (again 30, 12 and
# 4 minutes before the cutoff, so late finals are in the store in time) and market captures (at the start,
# 12 minutes before the cutoff, and 4 minutes before it with a 120-second limit). After the cutoff
# it builds, writes, timestamps and tags the edition and pushes the tag. What the edition may read is decided
# by the store at the cutoff, not by when this script runs: anything ingested after the cutoff is invisible.
set -u
cd "$(dirname "$0")/.." || exit 1
SEASON=${SEASON:-2026}
LAKE=${LAKE:-lake}
RUN="${UV:-uv} run cfp"
# The weekly challenger as John ruled it on 30 Nov 2026. Used by the rehearsal only; the label is the referee's.
CHALLENGER_NAME="Weekly challenger: fitted loss penalty"
CHALLENGER_VERSION="wlp-2026-p2"
CHALLENGER_LABEL="challenger, not promoted: VT-14 is not met (bubble Brier not measured); weekly rank score better on the 2017–2025 replay, test not blind; published beside the baseline under John's 28 Nov ruling"
CAPTURE_LIMIT=120 # seconds allowed to the second capture, four minutes before the cutoff

say() { echo "$(date -u +%FT%TZ) $*"; }
try() { "$@" || say "WARNING: failed: $*"; }

results() {
    try $RUN --lake "$LAKE" ingest cfbd --season "$SEASON" --what games --stage "issue-$(date -u +%m%dT%H%M)"
}
other_inputs() {
    try $RUN --lake "$LAKE" ingest releases --season "$SEASON"
    try $RUN --lake "$LAKE" ingest cfbd --season "$SEASON" --what rankings --stage "polls-$(date -u +%m%dT%H%M)"
    try $RUN --lake "$LAKE" ingest ap-others --season "$SEASON" --current
}
capture() {
    try $RUN --lake "$LAKE" markets snapshot
    if [ -n "${ODDS_API_KEY:-}" ]; then try $RUN --lake "$LAKE" ingest odds; fi
}
within() { # within <seconds> <command...>: run the command and stop it if it is still running after that long
    secs=$1
    shift
    if command -v timeout >/dev/null 2>&1; then
        timeout -k 5 "$secs" "$@"
    else
        perl -e 'alarm shift; exec @ARGV' "$secs" "$@"
    fi
}
second_capture() { # second_capture <cutoff>: a capture with a hard limit; a failure or a stop is a warning only
    end=$(($(date +%s) + CAPTURE_LIMIT))
    say "second capture: starts $(($1 - $(date +%s))) seconds before the cutoff; limit $CAPTURE_LIMIT seconds"
    try within "$CAPTURE_LIMIT" $RUN --lake "$LAKE" markets snapshot
    if [ -n "${ODDS_API_KEY:-}" ]; then
        left=$((end - $(date +%s)))
        if [ "$left" -gt 0 ]; then
            try within "$left" $RUN --lake "$LAKE" ingest odds
        else
            say "WARNING: second capture: no time left for the odds"
        fi
    fi
    say "second capture: ended $(($1 - $(date +%s))) seconds before the cutoff"
}
run_up() { # run_up <cutoff>: results 30, 12 and 4 minutes before the cutoff; captures 12 and 4 minutes before it
    for lead in 1800 720 240; do
        wait=$(($1 - lead - $(date +%s)))
        if [ "$wait" -gt 0 ]; then
            sleep "$wait"
            results
            if [ "$lead" -eq 720 ]; then
                say "capture: starts $(($1 - $(date +%s))) seconds before the cutoff"
                capture
                say "capture: ended $(($1 - $(date +%s))) seconds before the cutoff"
            fi
            if [ "$lead" -eq 240 ]; then second_capture "$1"; fi
        fi
    done
}

if [ "${REHEARSAL:-}" = "1" ]; then
    # A dry run of the next issue (default: Issue 2) from a temporary copy: real pairings and inputs as they
    # stand now, a frozen clock just after that issue's cutoff, no token, no tag, nothing written to $LAKE's
    # editions. REHEARSAL_ISSUE, REHEARSAL_REVEAL and REHEARSAL_NOW choose another issue. Before the dry run
    # the real run-up is timed against a rehearsal cutoff REHEARSAL_LEAD seconds from now (default 13 minutes,
    # so both captures run); REHEARSAL_LEAD=0 skips it.
    r_issue=${REHEARSAL_ISSUE:-tminus60}
    r_reveal=${REHEARSAL_REVEAL:-2026-12-01}
    r_now=${REHEARSAL_NOW:-2026-12-01T23:00:05+00:00}
    say "REHEARSAL: refreshing inputs in $LAKE, then a dry run of $r_issue for the $r_reveal reveal from a temporary copy"
    other_inputs
    results
    r_lead=${REHEARSAL_LEAD:-780}
    if [ "$r_lead" -gt 0 ]; then
        r_cutoff=$(($(date +%s) + r_lead))
        say "REHEARSAL: run-up to a rehearsal cutoff at $(date -u -d "@$r_cutoff" +%FT%TZ 2>/dev/null || date -u -r "$r_cutoff" +%FT%TZ)"
        capture
        run_up "$r_cutoff"
    fi
    copy=$(mktemp -d)
    cp -R "$LAKE/normalized" "$copy/normalized"
    $RUN --lake "$copy" forecast issue --season "$SEASON" --issue "$r_issue" --reveal "$r_reveal" \
        --now "$r_now" --no-proof --allow-unresolved
    code=$?
    ${UV:-uv} run python scripts/rehearsal_summary.py "$copy"
    if [ "$code" -eq 0 ] && [ ! -e "frozen/weekly_model_$SEASON.json" ] &&
        [ -e "proposals/weekly_penalty_$SEASON.p2.json" ]; then
        # The setting is off. Run the same dry issue again with the weekly challenger adopted into a temporary
        # copy of the settings, so one rehearsal shows the edition with the setting off and on.
        say "REHEARSAL: again, with the weekly challenger adopted into a temporary copy of the settings"
        settings=$(mktemp -d)
        cp -R frozen/. "$settings/"
        copy_on=$(mktemp -d)
        cp -R "$LAKE/normalized" "$copy_on/normalized"
        $RUN forecast adopt-weekly-model --season "$SEASON" --frozen "$settings" \
            --name "$CHALLENGER_NAME" --version "$CHALLENGER_VERSION" --label "$CHALLENGER_LABEL" \
            --penalty "proposals/weekly_penalty_$SEASON.p2.json" \
            --rank-noise "proposals/rank_noise_$SEASON.weekly_penalty.p2.json" \
            --calibration "proposals/calibration_$SEASON.weekly_penalty.p2.json" &&
            $RUN --lake "$copy_on" forecast issue --season "$SEASON" --issue "$r_issue" --reveal "$r_reveal" \
                --frozen "$settings" --now "$r_now" --no-proof --allow-unresolved
        code=$?
        ${UV:-uv} run python scripts/rehearsal_summary.py "$copy_on"
    fi
    say "REHEARSAL finished, status=$code (edition in $copy/editions)"
    exit $code
fi

# shellcheck disable=SC2046
set -- $($RUN --lake "$LAKE" forecast due --season "$SEASON")
if [ $# -ne 3 ]; then
    say "no issue is due"
    exit 0
fi
ISSUE=$1
REVEAL=$2
CUTOFF=$3
say "due: $ISSUE for the $REVEAL reveal; cutoff in $((CUTOFF - $(date +%s))) seconds"
if [ "$(date +%s)" -ge "$CUTOFF" ]; then
    say "WARNING: LATE START. Anything ingested now is after the cutoff and will not be in the edition."
fi

other_inputs
results
capture
run_up "$CUTOFF"
wait=$((CUTOFF + 5 - $(date +%s)))
if [ "$wait" -gt 0 ]; then sleep "$wait"; fi

tries=0
extra=""
while :; do
    # shellcheck disable=SC2086
    $RUN --lake "$LAKE" forecast issue --season "$SEASON" --issue "$ISSUE" --reveal "$REVEAL" --push $extra
    code=$?
    tries=$((tries + 1))
    case $code in
        0) break ;;
        17) say "the edition was already issued"; code=0; break ;;
        75) if [ "$tries" -ge 30 ]; then break; fi; sleep 10 ;;
        18)
            if [ -n "$extra" ]; then break; fi
            say "WARNING: results look stale; issuing anyway and listing the unresolved games in the edition"
            extra="--allow-unresolved"
            ;;
        *) break ;;
    esac
done
say "issue finished, status=$code"
exit "$code"
