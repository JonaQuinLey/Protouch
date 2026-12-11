# Protouch

Turns researched NFL lines into Protouch picks, double ranks and a ticket card image.
The rules are Playbook Part C (approved through Dec 10, 2026). Change the code and tests together with the Playbook.

    pip install pillow
    python3 protouch.py week.json --out card.png
    python3 -m unittest discover -s tests

## week.json

    {"concurso": 899, "label": "Week 14", "doubles": 4, "status": "Friday - Saturday re-check pending",
     "games": [{"home": "GB", "away": "CHI", "day": "Sun", "kickoff": "",
                "lines": [{"source": "...", "fav": "GB", "by": 4.5, "total": 43.5,
                           "stamp": "2026-12-11T16:45", "qualifies": true}],
                "weather": {"wind_mph": 10, "rain_pct": 20},
                "override": {"pick": "L", "reason": "only with a stated reason"}}],
     "flyer": {"games": [{"home": "GB", "away": "CHI"}], "doubles": 3,
               "inicial_game": {"home": "GB", "away": "CHI"}}}

- `doubles` is the budget for the week: 3 = $80 (default), 4 = $160.
- `fav` is a team code and `by` is positive; use `by: 0` for a pick'em.
- `qualifies` is false for a page stamped before the latest QB or injury news (Playbook C5).
- `weather`, `override` and `flyer` are optional. A flyer lists exactly 13 games.
- A game with no line is shown as NOT VERIFIED.
- Games tied on every Playbook tiebreak keep the order of the input.
- Order inside tier 3 (under 2.5) and among singles is a script convention; the Playbook does not set it.
