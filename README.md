# Baccarat strategy simulator

Describe a betting strategy and this program plays it over and over, starting
each session with a fresh bankroll and running until the money is gone. Then it
shows how the profit and loss moved over the hands.

The hands are real 8-deck Punto Banco baccarat, dealt card by card with the
standard third-card rules. Banker wins pay 0.95 to 1 (5% commission), ties push
Player and Banker bets, and the shoe is reshuffled at the cut card. Over many
hands that gives Banker about 45.9%, Player 44.6% and Tie 9.5%.

Pure Python 3.10+, no dependencies (pytest only for tests).

## Website

`web/` is a browser version that needs no server or build step:

- **Play**: a baccarat table with a demo balance you set ($100 by default). Bet with $1 to $50
  chips or a custom chip of any amount; Undo, Clear, Rebet, Double (rebet at twice the size) and
  Deal. Cards are dealt face down from the shoe and turned over with sound, at Slow, Normal or
  Fast pace. Pick a strategy and let it play at Watch, Quick or Turbo speed, with walk-away rules.
  If the balance runs out it refills to the starting amount by itself (autoplay stops there) and
  a fresh shoe is shuffled; the profit and loss keeps counting. Start over resets the balance and
  the shoe, and Reset shoe shuffles a new shoe without touching the balance. A Scoreboard button at the bottom left opens the casino scoreboard, laid out like the
  screens beside a real table: bead plate on the left; big road, big eye boy, small road and
  cockroach pig on the right (the derived roads at half the big road's cell size), the counts, and
  Banker Ask / Player Ask buttons that blink what each road would add. Full screen keeps the table plus a rail with the
  balance, P&L, the bets on the table and the previous hands.
- **Simulate**: pick a strategy, bankroll, bet size, table limits, walk-away rules and up to
  100,000 sessions (defaults: $1,000 bankroll, $1 bets, $1 table minimum, up to 1,000 hands per
  session). Every run deals fresh random shoes unless you type a seed. It shows the average
  result per session next to the share of sessions ahead, the result per $100 bet, a histogram
  of results and sample bankroll paths. It can also compare all 12 systems on the same cards.

Files: `index.html` (markup), `style.css`, `engine.js` (the game), `roads.js` (scoreboard
roads), `table.js` (cards, chips, table and road drawing), `sound.js` (sounds synthesised with
Web Audio, no audio files), `common.js` (shared helpers), `sim.js` (Simulate tab) and `play.js`
(Play tab).

`web/engine.js` is a JavaScript port of the game, payouts, walk-away rules and strategies.
`tests/test_web_engine.py` runs it under Node and checks it plays exactly like the Python code
(same cards give the same hands, bets and bankroll to the cent). `tests/test_web_roads.py`
checks the scoreboard roads against hand-worked examples and an independent reference on
thousands of random shoes.

Run it locally with `python -m http.server -d web 8000` and open http://localhost:8000.

**Hosting on Netlify** (free, redeploys on every push): in Netlify choose *Add new site* →
*Import an existing project* → *GitHub*, pick this repository and the branch to deploy, and
click *Deploy*. `netlify.toml` already sets the publish directory to `web` with no build command.

To add a strategy to the website, add a class and an entry to `STRATEGIES` in `web/engine.js`
that mirror the Python strategy, and the cross-check test will compare them.

## Run it

```bash
python -m baccarat list                                  # strategies available
python -m baccarat run alt-martingale                    # 1,000 sessions, $1,000 each, $5 bets
python -m baccarat run alt-martingale -p base_bet=10 --bankroll 2000 --table-max 500
```

Each run prints a summary and writes `reports/<strategy>.html`: the median
session's P&L hand by hand (with 30 others behind it), how long bankrolls
survive, how high they got before going broke, and the hands that ended it.

| Option | Default | Meaning |
|---|---|---|
| `-n, --sessions` | 1000 | sessions to simulate |
| `--bankroll` | 1000 | starting money per session |
| `--table-min` / `--table-max` | 5 / none | table limits |
| `--commission` | 0.05 | taken from Banker wins |
| `--when-short` | all-in | next bet is more than you have: `all-in` bets the rest, `stop` quits |
| `--max-hands` | 100000 | a session that survives this long is stopped |
| `--seed` | 1 | same seed, same results |
| `-p key=value` | | strategy settings, e.g. `-p base_bet=10` |
| `--stop-after N` | none | walk away once N hands have been played |
| `--stop-style` | next-win | with `--stop-after`: `next-win` walks away at the first win from hand N on (never mid-progression), `exact` right at hand N |
| `--loss-streak-stop K` | none | walk away after K losing bets in a row (ties don't count or reset) |
| `--loss-limit X` / `--win-target X` | none | walk away once down / up $X from the start |
| `--workers N` | all cores | parallel processes; results are identical for any N |

## Finding where to stop

```bash
python -m baccarat find-stop alt-martingale          # 5,000 sessions by default
```

Plays every session to the end with no stop, then replays each candidate stop (hand 1 to
1,000, both stop styles) on those same cards and picks the one that sends the most
sessions home ahead. It then re-runs that stop on fresh shoes (seed + 1) so the result
isn't fitted to the cards it was chosen on, and writes `reports/<strategy>-stop.html`
with the win-rate and average-result curves.

## Big experiments

`experiments/run_analysis.py` runs the full study (1M-session stop scan, stop-loss grid,
progression caps, every strategy) into `results/analysis.json`; about 45 minutes on 4 cores.
`experiments/build_analysis_report.py` turns that plus `research/results.json` into
`reports/analysis.html`. `research/` holds the exact-EV card-counting and rebate studies.

```bash
PYTHONPATH=. python experiments/run_analysis.py          # or pick experiments: E1 E3 ...
python experiments/build_analysis_report.py
```

For many walk-away rules at once on the same cards, use `baccarat.stops.evaluate_rules`.

## Strategies

Each strategy is one file in `baccarat/strategies/`. It says what to bet next
and updates itself after each result; see `alt_martingale.py` and the template
in `baccarat/strategies/__init__.py`. New files are picked up automatically.

`python -m baccarat list` shows all 12, including flat betting, Banker/Player
martingale, Paroli, D'Alembert, Fibonacci, Oscar's Grind, 1-3-2-6 and follow-the-shoe.

### alt-martingale

1. Start with $5 on Player.
2. Player loses: $5 on Banker.
3. Banker loses: stay on Banker and double ($10, $20, $40...) until Banker wins.
4. Any win: switch sides and go back to $5.
5. Tie: the bet pushes, so repeat it.

## Tests

```bash
python -m pytest -q
```
