"""Find the stopping point (a number of hands) that sends the most sessions home ahead.

Each session is played once with no stop, recording the bankroll after every hand.
Every candidate stop is then replayed on that same path, so all candidates are judged
on identical cards. Two ways to stop are compared:

  exact     walk away the moment hand N has been played, even mid-progression
  next-win  after hand N, keep going until the next winning bet, then walk away
"""

from __future__ import annotations

import dataclasses
import statistics
from typing import Callable

from .simulate import Settings, _pct, _session_seed, run_session
from .strategies import Strategy

STYLES = ("next-win", "exact")


def stop_grid(limit: int = 1000) -> list[int]:
    return list(range(1, 201)) + list(range(205, 501, 5)) + list(range(510, limit + 1, 10))


def scan(strategy_cls: type[Strategy], params: dict, settings: Settings, sessions: int = 5000,
         seed: int = 1, grid: list[int] | None = None,
         progress: Callable[[int, int], None] | None = None) -> dict:
    grid = grid or stop_grid()
    base = dataclasses.replace(settings, stop_after=None)
    start = base.bankroll
    make = lambda: strategy_cls(**params)  # noqa: E731
    acc = {st: {k: [0.0] * len(grid) for k in ("ahead", "broke", "total", "hands")} for st in STYLES}
    hands, busted_hands, never_broke_ahead = [], [], 0

    for i in range(sessions):
        s = run_session(make, base, _session_seed(seed, i), i, record_path=True)
        p, H = s.path, s.hands
        hands.append(H)
        if s.busted:
            busted_hands.append(H)
        elif p[H] > start:
            never_broke_ahead += 1
        nxt, k = [None] * (H + 1), None          # nxt[j]: first winning hand at or after j
        for j in range(H, 0, -1):
            if p[j] > p[j - 1]:
                k = j
            nxt[j] = k
        for g, n in enumerate(grid):
            for st in STYLES:
                if n > H:
                    end = H                      # the session was over before the stop
                elif st == "exact":
                    end = n
                else:
                    end = nxt[n] if nxt[n] is not None else H
                a = acc[st]
                a["ahead"][g] += p[end] > start
                a["broke"][g] += end == H and s.busted
                a["total"][g] += p[end] - start
                a["hands"][g] += end
        if progress and (i + 1) % max(1, sessions // 20) == 0:
            progress(i + 1, sessions)

    curves = {st: {"ahead_pct": [100 * v / sessions for v in a["ahead"]],
                   "broke_pct": [100 * v / sessions for v in a["broke"]],
                   "avg": [v / sessions for v in a["total"]],
                   "hands": [v / sessions for v in a["hands"]]}
              for st, a in acc.items()}
    st, g = max(((st, g) for st in STYLES for g in range(len(grid))),
                key=lambda t: (curves[t[0]]["ahead_pct"][t[1]], -grid[t[1]], t[0] == "next-win"))
    c = curves[st]
    near = [grid[j] for j in range(len(grid)) if c["ahead_pct"][j] >= c["ahead_pct"][g] - 1]
    return {
        "sessions": sessions,
        "seed": seed,
        "grid": grid,
        "curves": curves,
        "best": {"style": st, "n": grid[g], "ahead_pct": c["ahead_pct"][g], "broke_pct": c["broke_pct"][g],
                 "avg": c["avg"][g], "hands": c["hands"][g]},
        "plateau": [min(near), max(near)],
        "no_stop": {
            "busted_pct": 100 * len(busted_hands) / sessions,
            "ahead_pct": 100 * never_broke_ahead / sessions,
            "hands_median": statistics.median(hands),
            "hands_mean": statistics.fmean(hands),
            "busted_hands_median": statistics.median(busted_hands) if busted_hands else None,
            "busted_hands_mean": statistics.fmean(busted_hands) if busted_hands else None,
            "busted_hands_p10": _pct(busted_hands, 0.1),
            "busted_hands_p90": _pct(busted_hands, 0.9),
            "max_hands": base.max_hands,
        },
    }


def style_text(style: str, n: int) -> str:
    return (f"walk away at the first win after hand {n:,}" if style == "next-win"
            else f"walk away right after hand {n:,}")
