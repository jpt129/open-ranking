"""The forecast section of a public page: the two baselines side by side, and a challenger when one was
issued (SC-06).

One self-contained HTML fragment, read from the edition document alone. Baseline 2 is the headline. A named
model is shown beside it, after it, labelled as a challenger with the referee's label word for word.
"""

from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any, Final

RANKED: Final = 25
HEADLINE: Final = (
    "Baseline 2 is the headline forecast. The bubble, the field forecast and the Committee Gap use it."
)


def _challenger(block: Mapping[str, Any]) -> tuple[str, list[str] | None, str]:
    """(column heading, its top 25 or None, the note under the table)."""
    name = escape(str(block.get("name", "unnamed model")))
    label = escape(str(block.get("label", "")))
    if not block.get("applies"):
        why = escape(str(block.get("reason") or block.get("error") or "no reason recorded"))
        return name, None, f"Challenger: {name} was not issued for this release ({why})."
    step = f"{float(block['places_per_loss']):g}"
    note = (
        f"Challenger: {name} is a challenger, not the headline. It is Baseline 2's starting order with "
        f"{step} places per loss instead of five. Referee's label: &ldquo;{label}&rdquo;. It is scored "
        "against the committee's list beside the baselines and feeds nothing else in this edition."
    )
    return f"Challenger: {name}", [str(team) for team in block["top25"]], note


def forecast_section(doc: Mapping[str, Any]) -> str:
    """The forecast table for one issue: rank, Baseline 1, Baseline 2, and the challenger if there is one."""
    forecasts = doc["forecasts"]
    rows = forecasts["baseline2"]["rows"]
    names = {str(row["team_id"]): str(row["name"]) for row in rows}
    columns: list[tuple[str, list[str]]] = [
        ("Baseline 1: AP as issued", [str(t) for t in forecasts["baseline1"]["top25"]]),
        ("Baseline 2: prior CFP update, five places per loss", [str(r["team_id"]) for r in rows[:RANKED]]),
    ]
    notes = [HEADLINE]
    block = forecasts.get("named_model")
    if block is not None:
        try:
            heading, order, note = _challenger(block)
        except (KeyError, TypeError, ValueError) as error:  # a damaged block is said, never shown half-made
            order, note = None, f"Challenger: not shown ({escape(type(error).__name__)})."
        if order is not None:
            columns.append((heading, order))
        notes.append(note)
    head = "".join(
        f"<th>{escape(title) if not title.startswith('Challenger') else title}</th>" for title, _ in columns
    )
    body = []
    for place in range(RANKED):
        cells = "".join(
            f"<td>{escape(names.get(order[place], order[place])) if place < len(order) else ''}</td>"
            for _, order in columns
        )
        body.append(f'<tr><td class="n">{place + 1}</td>{cells}</tr>')
    foot = "".join(f'<p class="mute">{note}</p>' for note in notes)
    return (
        '<section id="forecast"><h2>Forecast of the next committee top 25</h2>'
        f'<div class="wrap"><table><thead><tr><th class="n">Rank</th>{head}</tr></thead>'
        f"<tbody>{''.join(body)}</tbody></table></div>{foot}</section>"
    )
