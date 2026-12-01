"""Find the stopping point (a number of hands) that sends the most sessions home ahead.

Each session is played once with no stop, recording the bankroll after every hand.
Every candidate stop is then replayed on that same path, so all candidates are judged
on identical cards. Two ways to stop are compared:

  exact     walk away the moment hand N has been played, even mid-progression
  next-win  after hand N, keep going until the next winning bet, then walk away

evaluate_rules() does the same replay for any mix of stop_after, loss_streak_stop, loss_limit and
win_target. Both use the walk-away rules of simulate.walk_away(); tests/test_simulate.py proves each
replay equals real run_study runs, and that the answers do not depend on the number of workers.
"""

from __future__ import annotations

import dataclasses
import math
import statistics
from bisect import bisect_left, bisect_right
from collections import Counter
from itertools import accumulate
from typing import Callable

from .simulate import (Settings, Session, WALK_AWAY_ORDER, _pct, _session_seed, chunk_ranges, map_chunks,
                       profit, resolve_strategy, resolve_workers, run_session, strategy_key)
from .strategies import Strategy

STYLES = ("next-win", "exact")
RULE_KEYS = ("stop_after", "stop_style", "loss_streak_stop", "loss_limit", "win_target")
_ACC_KEYS = ("ahead", "broke", "total", "hands")
_W, _L = ord("W"), ord("L")


def stop_grid(limit: int = 1000) -> list[int]:
    grid = list(range(1, 201)) + list(range(205, 501, 5)) + list(range(510, limit + 1, 10))
    return [n for n in grid if n <= limit]


def _cents(x: float) -> int:
    return round(x * 100)


def _wins(results: bytes) -> list[int]:
    """Hand numbers (1-based) of the winning bets."""
    return [j for j, c in enumerate(results, 1) if c == _W]


# ---------------------------------------------------------------------------------------------
# scan: every candidate hand-count stop, replayed on one recorded path per session
#
# Sums are kept as integers (cents) so that the partial results of any number of workers add up
# to exactly the same totals, whatever order they were produced in.
#
# A stop fires at the top of hand j+1 (after j hands) and is checked after the broke check but
# before the strategy picks its bet. So on a session the base run ended after H hands:
#   * reason "broke": the stop can only fire at j < H (broke is checked first);
#   * reason "short"/"walked": the stop can also fire at j == H, ahead of the strategy's own exit;
#   * reason "max_hands": the loop exits before any stop check, so j < H only.
# Only the "broke" count depends on this: a session counts as broke if the stop did not get in first.
# ---------------------------------------------------------------------------------------------

def _scan_chunk(job: tuple, cls: type[Strategy] | None = None) -> dict:
    lo, hi, key, params, base, seed, grid = job
    cls = cls or resolve_strategy(key)
    make = lambda: cls(**params)  # noqa: E731
    start, ng = base.bankroll, len(grid)
    acc = {st: {k: [0] * ng for k in _ACC_KEYS} for st in STYLES}
    tail = {k: [0] * (ng + 1) for k in _ACC_KEYS}      # difference arrays: grid points beyond the session
    hands, busted_hands, never_broke_ahead, reasons = [], [], 0, Counter()
    ex, nw = acc["exact"], acc["next-win"]

    for i in range(lo, hi):
        s = run_session(make, base, _session_seed(seed, i), i, record_trace=True)
        H, reason = s.hands, s.end_reason
        cents = [_cents(x - start) for x in s.path]
        hands.append(H)
        reasons[reason] += 1
        if s.busted:
            busted_hands.append(H)
        elif cents[H] > 0:
            never_broke_ahead += 1

        G = bisect_right(grid, H)                       # grid points the session reached
        # every later grid point sees the whole session, with no stop firing
        t = tail
        t["ahead"][G] += cents[H] > 0
        t["broke"][G] += s.busted
        t["total"][G] += cents[H]
        t["hands"][G] += H
        if not G:
            continue

        # exact: leave right after hand n
        ea, et, eh = ex["ahead"], ex["total"], ex["hands"]
        for g in range(G):
            n = grid[g]
            c = cents[n]
            ea[g] += c > 0
            et[g] += c
            eh[g] += n
        if reason == "broke" and G and grid[G - 1] == H:
            ex["broke"][G - 1] += 1                     # broke is checked before the stop at hand H

        # next-win: leave at the first winning bet from hand n on
        wins = _wins(s.results)
        na, nb, nt, nh = nw["ahead"], nw["broke"], nw["total"], nw["hands"]
        nwin = len(wins)
        is_broke = reason == "broke"
        for g in range(G):
            idx = bisect_left(wins, grid[g])
            if idx < nwin:
                end = wins[idx]
                nb[g] += is_broke and end == H
            else:
                end = H                                  # no win left: played on to the end
                nb[g] += s.busted
            c = cents[end]
            na[g] += c > 0
            nt[g] += c
            nh[g] += end

    for k in _ACC_KEYS:                                  # fold the beyond-the-session part into every point
        run = 0
        for g in range(ng):
            run += tail[k][g]
            for st in STYLES:
                acc[st][k][g] += run
    return {"acc": acc, "hands": hands, "busted_hands": busted_hands,
            "never_broke_ahead": never_broke_ahead, "reasons": reasons}


def scan(strategy_cls: type[Strategy], params: dict, settings: Settings, sessions: int = 5000,
         seed: int = 1, grid: list[int] | None = None,
         progress: Callable[[int, int], None] | None = None, workers: int | None = None) -> dict:
    """Score every stop in `grid` (both styles) on the same `sessions` recorded sessions.

    Any other walk-away rules in `settings` (loss_streak_stop, loss_limit, win_target) stay in force
    in the recorded sessions, so they act as fixed extra rules while the hand stop is scanned.
    The result is identical for any `workers`."""
    grid = grid or stop_grid()
    if any(b <= a for a, b in zip(grid, grid[1:])) or grid[0] < 1:
        raise ValueError("grid must be strictly increasing positive hand counts")
    base = dataclasses.replace(settings, stop_after=None)
    start = base.bankroll
    workers = resolve_workers(workers)
    key = strategy_key(strategy_cls, workers)
    jobs = [(lo, hi, key, params, base, seed, grid) for lo, hi in chunk_ranges(sessions, workers)]

    ng = len(grid)
    acc = {st: {k: [0] * ng for k in _ACC_KEYS} for st in STYLES}
    hands, busted_hands, never_broke_ahead, reasons = [], [], 0, Counter()
    merged = map_chunks(_scan_chunk, jobs, workers, progress, sessions, strategy_cls)
    for part in merged:
        for st in STYLES:
            for k in _ACC_KEYS:
                a, b = acc[st][k], part["acc"][st][k]
                for g in range(ng):
                    a[g] += b[g]
        hands += part["hands"]
        busted_hands += part["busted_hands"]
        never_broke_ahead += part["never_broke_ahead"]
        reasons.update(part["reasons"])

    curves = {st: {"ahead_pct": [100 * v / sessions for v in a["ahead"]],
                   "broke_pct": [100 * v / sessions for v in a["broke"]],
                   "avg": [v / 100 / sessions for v in a["total"]],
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
            "end_reasons": dict(reasons),
        },
    }


# ---------------------------------------------------------------------------------------------
# evaluate_rules: any combination of walk-away rules, replayed exactly on one recorded path
#
# Each session is played once with none of the rules, recording the bankroll, bet and result of
# every hand. A rule set ends the real session at the first hand count j at which any rule's
# condition holds (checked in WALK_AWAY_ORDER), as long as j is one the real loop would reach the
# check for: j < H, or j == H when the base run ended by "short"/"walked" (the rules are checked
# before the strategy is asked for a bet). For j == H after "broke" (checked first) or
# "max_hands" (the loop is already over) the base ending stands.
# Each condition's first firing hand is found without walking the path once per rule:
#   stop_after   exact: hand N; next-win: first winning bet at or after N (bisect on the wins)
#   loss streak  the hand at which the losing run first reaches k (pushes neither add nor reset)
#   loss limit   first hand with profit <= -X (bisect on the running low), same rounding as simulate.profit
#   win target   first hand with profit >= X (bisect on the running high)
# ---------------------------------------------------------------------------------------------

def normalize_rule(rule: dict) -> dict:
    unknown = set(rule) - set(RULE_KEYS)
    if unknown:
        raise ValueError(f"unknown rule keys {sorted(unknown)}; allowed: {list(RULE_KEYS)}")
    full = {"stop_after": None, "stop_style": "next-win", "loss_streak_stop": None,
            "loss_limit": None, "win_target": None, **rule}
    Settings(**full)                               # same validation as a real run
    return full


def _first_hits(s: Session, start_settings: Settings, rules: list[dict]) -> list[tuple[int, str | None]]:
    """For each rule, (hands played, rule end reason or None if the base ending stands)."""
    H, reason = s.hands, s.end_reason
    last = H if reason in ("short", "walked") else H - 1       # latest hand count a rule can fire at
    res, bank = s.results, s.path

    wins = _wins(res) if any(r["stop_after"] for r in rules) else []
    streak_first = [0]                                          # streak_first[k]: hand where a run of k losses first completes
    if any(r["loss_streak_stop"] for r in rules):
        run = 0
        for j, c in enumerate(res, 1):
            if c == _L:
                run += 1
                if run == len(streak_first):
                    streak_first.append(j)
            elif c == _W:
                run = 0
    lows_at, lows, highs_at, highs = [], [], [], []             # records of the running low (negated) and high
    if any(r["loss_limit"] is not None or r["win_target"] is not None for r in rules):
        lo = hi = None
        for j, b in enumerate(bank):
            p = profit(b, start_settings)
            if lo is None or p < lo:
                lo = p
                lows_at.append(j)
                lows.append(-p)                                  # increasing
            if hi is None or p > hi:
                hi = p
                highs_at.append(j)
                highs.append(p)                                  # increasing

    out = []
    for r in rules:
        cands = {}                                               # hand count -> reason (first in order wins)
        n = r["stop_after"]
        if n:
            if r["stop_style"] == "exact":
                j = n
            else:
                k = bisect_left(wins, n)
                j = wins[k] if k < len(wins) else None
            if j is not None and j <= last:
                cands["stopped"] = j
        k = r["loss_streak_stop"]
        if k and k < len(streak_first) and streak_first[k] <= last:
            cands["loss_streak"] = streak_first[k]
        x = r["loss_limit"]
        if x is not None:
            q = bisect_left(lows, x)                             # first record with -profit >= x
            if q < len(lows) and lows_at[q] <= last:
                cands["loss_limit"] = lows_at[q]
        x = r["win_target"]
        if x is not None:
            q = bisect_left(highs, x)
            if q < len(highs) and highs_at[q] <= last:
                cands["win_target"] = highs_at[q]
        if not cands:
            out.append((H, None))
            continue
        j = min(cands.values())
        out.append((j, next(why for why in WALK_AWAY_ORDER if cands.get(why) == j)))
    return out


def _rules_chunk(job: tuple, cls: type[Strategy] | None = None) -> list[dict]:
    lo, hi, key, params, base, seed, rules = job
    cls = cls or resolve_strategy(key)
    make = lambda: cls(**params)  # noqa: E731
    start = base.bankroll
    accs = [{"n": 0, "ahead": 0, "broke": 0, "sum": 0, "sum2": 0, "hands": 0, "wagered": 0,
             "reasons": Counter()} for _ in rules]
    for i in range(lo, hi):
        s = run_session(make, base, _session_seed(seed, i), i, record_trace=True)
        cum = list(accumulate(s.bets))
        for a, (j, why) in zip(accs, _first_hits(s, base, rules)):
            c = _cents(s.path[j] - start)
            end = why or s.end_reason
            a["n"] += 1
            a["ahead"] += c > 0
            a["broke"] += end in ("broke", "short")
            a["sum"] += c
            a["sum2"] += c * c
            a["hands"] += j
            a["wagered"] += round(cum[j - 1] * 1_000_000) if j else 0
            a["reasons"][end] += 1
    return accs


def evaluate_rules(strategy_cls: type[Strategy], params: dict, settings: Settings, rules: list[dict],
                   sessions: int = 5000, seed: int = 1, workers: int | None = None,
                   progress: Callable[[int, int], None] | None = None) -> list[dict]:
    """Outcome of each walk-away rule set, exactly as run_study would give it, from one set of plays.

    Each rule is a dict with any of stop_after, stop_style, loss_streak_stop, loss_limit, win_target
    (any rule inside `settings` is ignored: the sessions are recorded with none). Strategy parameters
    that change the bets themselves (e.g. max_doubles) are not rules and are the same for every rule.
    Returns one dict per rule: rule, sessions, ahead_pct, broke_pct, avg_result, se_result (standard
    error of avg_result), avg_hands, avg_wagered, result_per_100_wagered, end_reasons.
    The result is identical for any `workers`."""
    given = [dict(r) for r in rules]
    rules = [normalize_rule(r) for r in rules]
    base = dataclasses.replace(settings, stop_after=None, loss_streak_stop=None, loss_limit=None,
                               win_target=None)
    workers = resolve_workers(workers)
    key = strategy_key(strategy_cls, workers)
    jobs = [(lo, hi, key, params, base, seed, rules) for lo, hi in chunk_ranges(sessions, workers)]
    total = [{"n": 0, "ahead": 0, "broke": 0, "sum": 0, "sum2": 0, "hands": 0, "wagered": 0,
              "reasons": Counter()} for _ in rules]
    for part in map_chunks(_rules_chunk, jobs, workers, progress, sessions, strategy_cls):
        for t, a in zip(total, part):
            for k in ("n", "ahead", "broke", "sum", "sum2", "hands", "wagered"):
                t[k] += a[k]
            t["reasons"].update(a["reasons"])

    out = []
    for rule, t in zip(given, total):
        n = t["n"]
        var_num = n * t["sum2"] - t["sum"] ** 2            # n(n-1) * sample variance, in cents squared
        se = math.sqrt(var_num / (n * n * (n - 1))) / 100 if n > 1 else 0.0
        wagered = t["wagered"] / 1_000_000
        out.append({
            "rule": rule,
            "sessions": n,
            "ahead_pct": 100 * t["ahead"] / n,
            "broke_pct": 100 * t["broke"] / n,
            "avg_result": t["sum"] / 100 / n,
            "se_result": se,
            "avg_hands": t["hands"] / n,
            "avg_wagered": wagered / n,
            "result_per_100_wagered": 100 * (t["sum"] / 100) / wagered if wagered else 0.0,
            "end_reasons": dict(t["reasons"]),
        })
    return out


def style_text(style: str, n: int) -> str:
    return (f"walk away at the first win after hand {n:,}" if style == "next-win"
            else f"walk away right after hand {n:,}")
