"""Run a strategy session after session, each from a fresh bankroll, until it goes broke."""

from __future__ import annotations

import random
import statistics
from dataclasses import dataclass, field
from typing import Callable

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


@dataclass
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

    @property
    def busted(self) -> bool:
        return self.end_reason in ("broke", "short")


END_REASONS = {
    "broke": "ran out of money",
    "short": "couldn't cover the next bet",
    "walked": "strategy walked away",
    "stopped": "walked away at the stop",
    "max_hands": "still alive at the hand limit",
}


def stop_now(settings: Settings, hands_played: int, last_won: bool) -> bool:
    """The walk-away rule. stops.scan() replays the same rule, so keep the two in step."""
    if not settings.stop_after or hands_played < settings.stop_after:
        return False
    return settings.stop_style == "exact" or last_won


def payout(bet: Bet, outcome: str, s: Settings) -> float:
    if bet.side == TIE:
        return bet.amount * s.tie_pays if outcome == TIE else -bet.amount
    if outcome == TIE:
        return 0.0
    if outcome == bet.side:
        return bet.amount * (1 - s.commission) if bet.side == BANKER else bet.amount
    return -bet.amount


def run_session(make_strategy: Callable[[], Strategy], settings: Settings, seed, index: int = 0,
                record_path: bool = False, record_log: bool = False) -> Session:
    rng = random.Random(seed)
    shoe = Shoe(settings.decks, rng)
    strat = make_strategy()
    strat.reset()
    table = Table(bankroll=settings.bankroll, start_bankroll=settings.bankroll)
    out = Session(index=index, peak=settings.bankroll)
    path = [settings.bankroll] if record_path or record_log else None
    log = [] if record_log else None
    bal, streak, last_won = settings.bankroll, 0, False

    while table.hand_no < settings.max_hands:
        if bal < settings.table_min - 1e-9:
            out.end_reason = "broke"
            break
        if stop_now(settings, table.hand_no, last_won):
            out.end_reason = "stopped"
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
        if log is not None:
            log.append({"hand": table.hand_no, "outcome": hand.outcome, "side": placed.side,
                        "bet": amount, "net": round(net, 2), "bankroll": bal,
                        "p": hand.player_total, "b": hand.banker_total})
    else:
        out.end_reason = "max_hands"

    out.hands, out.final = table.hand_no, bal
    out.path, out.log = path, log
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


def run_study(strategy_cls: type[Strategy], params: dict | None = None,
              settings: Settings | None = None, sessions: int = 1000, seed: int = 1,
              sample_paths: int = 30, progress: Callable[[int, int], None] | None = None) -> Study:
    params = params or {}
    settings = settings or Settings()
    make = lambda: strategy_cls(**params)  # noqa: E731

    results = []
    for i in range(sessions):
        results.append(run_session(make, settings, _session_seed(seed, i), i,
                                   record_path=i < sample_paths))
        if progress and (i + 1) % max(1, sessions // 20) == 0:
            progress(i + 1, sessions)

    median_hands = statistics.median_low([r.hands for r in results])
    pick = min(results, key=lambda r: (abs(r.hands - median_hands), r.index))
    featured = run_session(make, settings, _session_seed(seed, pick.index), pick.index,
                           record_log=True)
    samples = [r for r in results if r.path is not None]
    example_loss = None
    if settings.stop_after:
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
