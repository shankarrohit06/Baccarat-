# Baccarat strategy simulator

Describe a betting strategy and this program plays it over and over, starting
each session with a fresh bankroll and running until the money is gone. Then it
shows how the profit and loss moved over the hands.

The hands are real 8-deck Punto Banco baccarat, dealt card by card with the
standard third-card rules. Banker wins pay 0.95 to 1 (5% commission), ties push
Player and Banker bets, and the shoe is reshuffled at the cut card. Over many
hands that gives Banker about 45.9%, Player 44.6% and Tie 9.5%.

Pure Python 3.10+, no dependencies (pytest only for tests).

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

## Strategies

Each strategy is one file in `baccarat/strategies/`. It says what to bet next
and updates itself after each result; see `alt_martingale.py` and the template
in `baccarat/strategies/__init__.py`. New files are picked up automatically.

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
