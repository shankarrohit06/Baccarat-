"""Run a strategy session after session, each from a fresh bankroll, until it goes broke."""

from __future__ import annotations

import math
import multiprocessing
import os
import random
import statistics
from dataclasses import dataclass, field
from typing import Callable

from . import strategies
from .game import BANKER, TIE, Shoe, deal_hand
from .strategies import LOSS, PUSH, WIN, Bet, Strategy, Table


@dataclass
class Settings:
    bankroll: float = 1000
    table_min: float = 5
    table_max: float | None = None   # None = no table limit
    commission: float = 0.05         # taken from Banker wins
    tie_pays: float = 8              # Tie bet pays 8 to 1
    decks: int = 8
    max_hands: int = 100_000         # a session that survives this long is stopped
    when_short: str = "all-in"       # can't cover the next bet: "all-in" bets what's left, "stop" quits
    stop_after: int | None = None    # walk away once this many hands have been played...
    stop_style: str = "next-win"     # ..."exact": right at that hand; "next-win": at the first win from then on
    loss_streak_stop: int | None = None   # walk away after this many losing bets in a row (a push changes nothing)
    loss_limit: float | None = None       # walk away as soon as bankroll <= start - this
    win_target: float | None = None       # walk away as soon as bankroll >= start + this

    def __post_init__(self):
        if self.loss_streak_stop is not None and self.loss_streak_stop < 1:
            raise ValueError("loss_streak_stop must be at least 1")
        for name in ("loss_limit", "win_target"):
            v = getattr(self, name)
            if v is not None and v <= 0:
                raise ValueError(f"{name} must be positive")
        if self.stop_style not in ("exact", "next-win"):
            raise ValueError(f"stop_style must be 'exact' or 'next-win', not {self.stop_style!r}")

    @property
    def has_walk_away_rules(self) -> bool:
        return bool(self.stop_after or self.loss_streak_stop or self.loss_limit is not None
                    or self.win_target is not None)


@dataclass(slots=True)
class Session:
    index: int
    hands: int = 0
    final: float = 0.0
    peak: float = 0.0               # highest bankroll reached
    peak_hand: int = 0
    end_reason: str = ""            # broke | short | walked | max_hands
    wagered: float = 0.0
    biggest_bet: float = 0.0
    longest_losing_streak: int = 0
    wins: int = 0
    losses: int = 0
    pushes: int = 0
    path: list[float] | None = None                 # bankroll after each hand, path[0] = start
    log: list[dict] | None = field(default=None, repr=False)
    bets: list[float] | None = field(default=None, repr=False)   # amount wagered on each hand (record_trace)
    results: bytes | None = field(default=None, repr=False)      # b"W"/b"L"/b"P" per hand (record_trace)

    @property
    def busted(self) -> bool:
        return self.end_reason in ("broke", "short")


END_REASONS = {
    "broke": "ran out of money",
    "short": "couldn't cover the next bet",
    "walked": "strategy walked away",
    "stopped": "walked away at the stop",
    "loss_streak": "walked away after a run of losses",
    "loss_limit": "walked away at the loss limit",
    "win_target": "walked away at the win target",
    "max_hands": "still alive at the hand limit",
}


def stop_now(settings: Settings, hands_played: int, last_won: bool) -> bool:
    """The walk-away rule. stops.scan() replays the same rule, so keep the two in step."""
    if not settings.stop_after or hands_played < settings.stop_after:
        return False
    return settings.stop_style == "exact" or last_won


def profit(bal: float, settings: Settings) -> float:
    """Bankroll relative to the start, rounded the same way everywhere the limits are compared."""
    return round(bal - settings.bankroll, 2)


WALK_AWAY_ORDER = ("stopped", "loss_streak", "loss_limit", "win_target")


def walk_away(settings: Settings, hands_played: int, last_won: bool, streak: int, bal: float) -> str | None:
    """Every walk-away rule in one place. Returns the end reason of the first rule that fires, else None.

    Checked in WALK_AWAY_ORDER at the top of each hand, after the broke check. stops.scan() and
    stops.evaluate_rules() replay these rules on recorded bankroll paths and mirror this exactly.
    `streak` is the current run of losing bets; a push neither adds to it nor resets it.
    """
    if stop_now(settings, hands_played, last_won):
        return "stopped"
    if settings.loss_streak_stop and streak >= settings.loss_streak_stop:
        return "loss_streak"
    if settings.loss_limit is not None and profit(bal, settings) <= -settings.loss_limit:
        return "loss_limit"
    if settings.win_target is not None and profit(bal, settings) >= settings.win_target:
        return "win_target"
    return None


def payout(bet: Bet, outcome: str, s: Settings) -> float:
    if bet.side == TIE:
        return bet.amount * s.tie_pays if outcome == TIE else -bet.amount
    if outcome == TIE:
        return 0.0
    if outcome == bet.side:
        return bet.amount * (1 - s.commission) if bet.side == BANKER else bet.amount
    return -bet.amount


def run_session(make_strategy: Callable[[], Strategy], settings: Settings, seed, index: int = 0,
                record_path: bool = False, record_log: bool = False, record_trace: bool = False) -> Session:
    rng = random.Random(seed)
    shoe = Shoe(settings.decks, rng)
    strat = make_strategy()
    strat.reset()
    table = Table(bankroll=settings.bankroll, start_bankroll=settings.bankroll)
    out = Session(index=index, peak=settings.bankroll)
    path = [settings.bankroll] if record_path or record_log or record_trace else None
    log = [] if record_log else None
    bets = [] if record_trace else None
    kinds = bytearray() if record_trace else None
    rules_on = settings.has_walk_away_rules
    bal, streak, last_won = settings.bankroll, 0, False

    while table.hand_no < settings.max_hands:
        if bal < settings.table_min - 1e-9:
            out.end_reason = "broke"
            break
        if rules_on:
            why = walk_away(settings, table.hand_no, last_won, streak, bal)
            if why:
                out.end_reason = why
                break
        bet = strat.next_bet(table)
        if bet is None:
            out.end_reason = "walked"
            break
        amount = max(bet.amount, settings.table_min)
        if settings.table_max:
            amount = min(amount, settings.table_max)
        if amount > bal + 1e-9:
            if settings.when_short == "stop":
                out.end_reason = "short"
                break
            amount = bal
        placed = Bet(bet.side, amount)

        hand = deal_hand(shoe)
        net = payout(placed, hand.outcome, settings)
        result = WIN if net > 0 else LOSS if net < 0 else PUSH
        bal = round(bal + net, 2)
        table.bankroll = bal
        table.hand_no += 1
        table.history.append(hand.outcome)
        strat.on_result(placed, result, hand, table)

        last_won = result == WIN
        out.wagered += amount
        out.biggest_bet = max(out.biggest_bet, amount)
        if result == WIN:
            out.wins += 1
            streak = 0
        elif result == LOSS:
            out.losses += 1
            streak += 1
            out.longest_losing_streak = max(out.longest_losing_streak, streak)
        else:
            out.pushes += 1
        if bal > out.peak:
            out.peak, out.peak_hand = bal, table.hand_no
        if path is not None:
            path.append(bal)
        if bets is not None:
            bets.append(amount)
            kinds.append(87 if result == WIN else 76 if result == LOSS else 80)   # W / L / P
        if log is not None:
            log.append({"hand": table.hand_no, "outcome": hand.outcome, "side": placed.side,
                        "bet": amount, "net": round(net, 2), "bankroll": bal,
                        "p": hand.player_total, "b": hand.banker_total})
    else:
        out.end_reason = "max_hands"

    out.hands, out.final = table.hand_no, bal
    out.path, out.log = path, log
    if bets is not None:
        out.bets, out.results = bets, bytes(kinds)
    return out


@dataclass
class Study:
    strategy_cls: type[Strategy]
    params: dict
    settings: Settings
    seed: int
    sessions: list[Session]
    featured: Session          # the median-length session, replayed with a full hand log
    samples: list[Session]     # a handful of sessions with their bankroll paths
    example_loss: Session | None = None   # with a stop rule: a session that still went broke, with its log


def _session_seed(seed: int, i: int) -> str:
    return f"{seed}:{i}"


def resolve_workers(workers: int | None) -> int:
    return max(1, workers if workers else (os.cpu_count() or 1))


def resolve_strategy(key: str) -> type[Strategy]:
    return strategies.get(key)


def strategy_key(strategy_cls: type[Strategy], workers: int) -> str:
    """The registry key worker processes use to find the class again (no lambdas cross the pipe)."""
    if workers > 1:
        try:
            ok = strategies.get(strategy_cls.key) is strategy_cls
        except KeyError:
            ok = False
        if not ok:
            raise ValueError(f"{strategy_cls.__name__} is not a registered strategy, "
                             f"so it can't be used with workers > 1")
    return strategy_cls.key


def chunk_ranges(n: int, workers: int) -> list[tuple[int, int]]:
    """Split range(n) into contiguous index ranges: enough to balance load and report progress."""
    size = max(1, min(20_000, math.ceil(n / max(20, workers * 8))))
    return [(lo, min(lo + size, n)) for lo in range(0, n, size)]


def map_chunks(func: Callable, jobs: list[tuple], workers: int, progress: Callable[[int, int], None] | None,
               total: int, strategy_cls: type[Strategy]):
    """Yield func(job) for every job (each job starts with its (lo, hi) index range), in job order.

    func(job, cls=None) is a top-level function. workers=1 runs it in-process with the strategy class
    we were given; otherwise a process pool runs it, resolving the class from the registry key in the
    job, and the results stream back in order, so everything downstream is identical either way."""
    done = 0
    if workers <= 1 or len(jobs) <= 1:
        for job in jobs:
            yield func(job, strategy_cls)
            done += job[1] - job[0]
            if progress:
                progress(done, total)
        return
    with multiprocessing.get_context().Pool(min(workers, len(jobs))) as pool:
        for job, res in zip(jobs, pool.imap(func, jobs)):
            yield res
            done += job[1] - job[0]
            if progress:
                progress(done, total)


def _study_chunk(job: tuple, cls: type[Strategy] | None = None) -> list[Session]:
    lo, hi, key, params, settings, seed, sample_paths = job
    cls = cls or resolve_strategy(key)
    make = lambda: cls(**params)  # noqa: E731
    return [run_session(make, settings, _session_seed(seed, i), i, record_path=i < sample_paths)
            for i in range(lo, hi)]


def run_study(strategy_cls: type[Strategy], params: dict | None = None,
              settings: Settings | None = None, sessions: int = 1000, seed: int = 1,
              sample_paths: int = 30, progress: Callable[[int, int], None] | None = None,
              workers: int | None = None) -> Study:
    """Play `sessions` independent sessions. Session i always uses seed f"{seed}:{i}", so the
    result is identical for any `workers` (default: one per CPU)."""
    params = params or {}
    settings = settings or Settings()
    workers = resolve_workers(workers)
    key = strategy_key(strategy_cls, workers)
    make = lambda: strategy_cls(**params)  # noqa: E731

    jobs = [(lo, hi, key, params, settings, seed, sample_paths) for lo, hi in chunk_ranges(sessions, workers)]
    results = []
    for chunk in map_chunks(_study_chunk, jobs, workers, progress, sessions, strategy_cls):
        results.extend(chunk)

    median_hands = statistics.median_low([r.hands for r in results])
    pick = min(results, key=lambda r: (abs(r.hands - median_hands), r.index))
    featured = run_session(make, settings, _session_seed(seed, pick.index), pick.index,
                           record_log=True)
    samples = [r for r in results if r.path is not None]
    example_loss = None
    if settings.has_walk_away_rules:
        broke = [r for r in results if r.busted]
        if broke:
            # the busted session whose length is closest to the typical bust
            mid = statistics.median_low([r.hands for r in broke])
            pick = min(broke, key=lambda r: (abs(r.hands - mid), r.index))
            example_loss = run_session(make, settings, _session_seed(seed, pick.index), pick.index,
                                       record_log=True)
    return Study(strategy_cls, params, settings, seed, results, featured, samples, example_loss)


def _pct(values: list[float], q: float) -> float:
    values = sorted(values)
    if not values:
        return 0.0
    k = (len(values) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (k - lo)


def summarize(study: Study) -> dict:
    s, rs = study.settings, study.sessions
    start = s.bankroll
    hands = [r.hands for r in rs]
    peaks = [r.peak - start for r in rs]
    finals = [r.final - start for r in rs]
    wagered = sum(r.wagered for r in rs)
    net = sum(finals)
    busted = sum(r.busted for r in rs)
    reasons = {}
    for r in rs:
        reasons[r.end_reason] = reasons.get(r.end_reason, 0) + 1
    wins = [f for f in finals if f > 0]
    losses = [f for f in finals if f < 0]
    busted_hands = [r.hands for r in rs if r.busted]
    return {
        "ahead": len(wins),
        "ahead_pct": 100 * len(wins) / len(rs),
        "behind_pct": 100 * len(losses) / len(rs),
        "win_median": statistics.median(wins) if wins else 0.0,
        "win_mean": statistics.fmean(wins) if wins else 0.0,
        "loss_median": statistics.median(losses) if losses else 0.0,
        "loss_mean": statistics.fmean(losses) if losses else 0.0,
        "busted_hands_median": statistics.median(busted_hands) if busted_hands else None,
        "busted_hands_mean": statistics.fmean(busted_hands) if busted_hands else None,
        "sessions": len(rs),
        "busted": busted,
        "busted_pct": 100 * busted / len(rs),
        "end_reasons": reasons,
        "hands_median": statistics.median(hands),
        "hands_mean": statistics.fmean(hands),
        "hands_p10": _pct(hands, 0.10),
        "hands_p90": _pct(hands, 0.90),
        "hands_max": max(hands),
        "peak_median": statistics.median(peaks),
        "peak_p90": _pct(peaks, 0.90),
        "peak_max": max(peaks),
        "ever_up": {f"{int(t)}": 100 * sum(p >= t for p in peaks) / len(rs)
                    for t in (start * 0.1, start * 0.25, start * 0.5, start)},
        "final_mean": statistics.fmean(finals),
        "final_median": statistics.median(finals),
        "wagered_mean": wagered / len(rs),
        "edge_pct": 100 * -net / wagered if wagered else 0.0,
        "biggest_bet": max(r.biggest_bet for r in rs),
        "longest_losing_streak": max(r.longest_losing_streak for r in rs),
        "win_rate_pct": 100 * sum(r.wins for r in rs) / max(1, sum(r.wins + r.losses for r in rs)),
    }
