# Baccarat strategy simulator

The user describes a betting strategy in plain words; we code it, simulate it and show the P&L.

## Adding a strategy the user describes

1. Create `baccarat/strategies/<name>.py` with a `@register("<key>")` subclass of `Strategy`
   (copy `alt_martingale.py`). Fill `title`, `rules` (plain-English steps shown in the report),
   `__init__` params with defaults (e.g. `base_bet=5`), `reset`, `next_bet`, `on_result`.
   `next_bet` returns `Bet(side, amount)` or `None` to walk away; `on_result` gets WIN/LOSS/PUSH.
2. Add a scripted-outcome test in `tests/test_simulate.py` that checks the exact bet sequence
   from the user's description (see `test_alt_martingale_bet_sequence`).
3. If the description is ambiguous (e.g. does a loss on one side double or switch?), implement the
   literal reading and tell the user which reading you used.
4. Run `python -m pytest -q`, then `python -m baccarat run <key>` (defaults: $1,000 bankroll,
   $5 minimum, no table max, 1,000 sessions, all-in when short).
5. Publish `reports/<key>.html` with the Artifact tool so the user can see the charts, and report
   the headline numbers.
6. Add the strategy to the website too: a class plus a `STRATEGIES` entry in `web/engine.js`
   mirroring the Python one. `tests/test_web_engine.py` checks the two play identically.

The website (`web/`, static, deployed by Netlify via `netlify.toml`) runs the same engine in the
browser: a Play tab with a demo balance and autoplay, and a Simulate tab. It is split into
`engine.js`, `roads.js`, `table.js`, `sound.js`, `common.js`, `sim.js`, `play.js` and `style.css`;
when publishing `web/index.html` as an Artifact, pass all of them in `files`. Smoke-test it with
Playwright against `python -m http.server -d web 8765`.

When the user asks how long a strategy lasts or where to stop, run
`python -m baccarat find-stop <key>` and publish `reports/<key>-stop.html`. Always report the average
result per session next to the win rate: a high win rate with a negative average is the usual story.

To compare many stop-loss / walk-away rules, use `baccarat.stops.evaluate_rules` (exact replay on the
same cards). Compare systems by loss per $100 bet, not per session: per session mostly measures how
much was bet. Full study: `experiments/run_analysis.py` -> `results/analysis.json` ->
`experiments/build_analysis_report.py` -> `reports/analysis.html`.

Table rules (min/max, commission, decks, when-short policy, stop rule) are CLI options, not strategy code.
`reports/` is generated output and is gitignored.
