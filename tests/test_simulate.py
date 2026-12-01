import dataclasses

import pytest

from baccarat import simulate
from baccarat.game import BANKER, PLAYER, TIE, Hand
from baccarat.report import build_payload, write_html
from baccarat.simulate import Settings, payout, run_session, run_study
from baccarat.strategies import Bet, get


def scripted(monkeypatch, outcomes):
    """Make the table produce exactly these outcomes, in order."""
    it = iter(outcomes)
    monkeypatch.setattr(simulate, "deal_hand", lambda shoe: Hand(next(it), 0, 0, (), ()))


def make_alt(base_bet=5):
    return lambda: get("alt-martingale")(base_bet=base_bet)


def bets_for(monkeypatch, outcomes, bankroll=10_000):
    scripted(monkeypatch, outcomes)
    s = run_session(make_alt(), Settings(bankroll=bankroll, max_hands=len(outcomes)), "t", record_log=True)
    return [(r["side"], r["bet"]) for r in s.log]


def test_alt_martingale_bet_sequence(monkeypatch):
    outcomes = [BANKER,   # $5 on Player loses        -> $5 on Banker
                PLAYER,   # $5 on Banker loses        -> $10 on Banker
                PLAYER,   # $10 on Banker loses       -> $20 on Banker
                TIE,      # push                      -> $20 on Banker again
                BANKER,   # $20 on Banker wins        -> back to $5 on Player
                PLAYER,   # $5 on Player wins         -> $5 on Banker
                BANKER,   # $5 on Banker wins         -> $5 on Player
                PLAYER]
    assert bets_for(monkeypatch, outcomes) == [
        (PLAYER, 5), (BANKER, 5), (BANKER, 10), (BANKER, 20), (BANKER, 20),
        (PLAYER, 5), (BANKER, 5), (PLAYER, 5)]


def test_payouts():
    s = Settings()
    assert payout(Bet(PLAYER, 10), PLAYER, s) == 10
    assert payout(Bet(BANKER, 10), BANKER, s) == pytest.approx(9.5)
    assert payout(Bet(BANKER, 10), PLAYER, s) == -10
    assert payout(Bet(PLAYER, 10), TIE, s) == 0
    assert payout(Bet(TIE, 10), TIE, s) == 80
    assert payout(Bet(TIE, 10), BANKER, s) == -10


def test_banker_win_pays_less_commission(monkeypatch):
    scripted(monkeypatch, [BANKER, BANKER])   # lose $5 on Player, then win $5 on Banker
    s = run_session(make_alt(), Settings(bankroll=100, max_hands=2), "t")
    assert s.final == pytest.approx(99.75)


def test_all_in_when_short_then_broke(monkeypatch):
    scripted(monkeypatch, [BANKER, PLAYER, PLAYER, PLAYER, PLAYER])
    s = run_session(make_alt(), Settings(bankroll=30), "t", record_log=True)
    assert [r["bet"] for r in s.log] == [5, 5, 10, 10]     # wanted $20, only $10 left
    assert (s.final, s.end_reason, s.hands) == (0, "broke", 4)


def test_stop_when_short(monkeypatch):
    scripted(monkeypatch, [BANKER, PLAYER, PLAYER, PLAYER])
    s = run_session(make_alt(), Settings(bankroll=30, when_short="stop"), "t")
    assert (s.final, s.end_reason, s.hands) == (10, "short", 3)


def test_table_max_caps_the_bet(monkeypatch):
    scripted(monkeypatch, [BANKER] + [PLAYER] * 6)
    s = run_session(make_alt(), Settings(bankroll=10_000, table_max=50, max_hands=7), "t", record_log=True)
    assert [r["bet"] for r in s.log] == [5, 5, 10, 20, 40, 50, 50]


def test_study_is_reproducible_and_reports(tmp_path):
    settings = Settings(max_hands=3000)
    a = run_study(get("alt-martingale"), {}, settings, sessions=25, seed=3, sample_paths=5)
    b = run_study(get("alt-martingale"), {}, settings, sessions=25, seed=3, sample_paths=5)
    assert [r.hands for r in a.sessions] == [r.hands for r in b.sessions]
    assert a.featured.hands == next(r.hands for r in a.sessions if r.index == a.featured.index)
    html = write_html(build_payload(a, "test"), tmp_path / "r.html").read_text()
    assert "/*__DATA__*/" not in html and "__TITLE__" not in html


def test_exact_stop(monkeypatch):
    scripted(monkeypatch, [BANKER, PLAYER, PLAYER, BANKER, PLAYER])
    s = run_session(make_alt(), Settings(stop_after=3, stop_style="exact"), "t")
    assert (s.hands, s.end_reason) == (3, "stopped")
    assert s.final == 1000 - 5 - 5 - 10


def test_next_win_stop_finishes_the_progression(monkeypatch):
    # stop after hand 2, but hands 2 and 3 are losses, so keep going until the win on hand 4
    scripted(monkeypatch, [BANKER, PLAYER, PLAYER, BANKER, PLAYER])
    s = run_session(make_alt(), Settings(stop_after=2, stop_style="next-win"), "t")
    assert (s.hands, s.end_reason) == (4, "stopped")
    assert s.final == pytest.approx(1000 - 5 - 5 - 10 + 19)


def test_scan_matches_a_real_run_with_the_stop():
    """The scan replays stops on recorded paths; a real run with that stop must agree exactly."""
    from baccarat.simulate import summarize
    from baccarat.stops import scan
    cls, settings = get("alt-martingale"), Settings(max_hands=3000)
    res = scan(cls, {}, settings, sessions=60, seed=9, grid=list(range(1, 81)))
    for style in ("next-win", "exact"):
        for n in (1, 7, 26, 80):
            stopped = dataclasses.replace(settings, stop_after=n, stop_style=style)
            st = summarize(run_study(cls, {}, stopped, sessions=60, seed=9, sample_paths=0))
            g = res["grid"].index(n)
            assert res["curves"][style]["ahead_pct"][g] == pytest.approx(st["ahead_pct"])
            assert res["curves"][style]["broke_pct"][g] == pytest.approx(st["busted_pct"])
            assert res["curves"][style]["avg"][g] == pytest.approx(st["final_mean"])
    assert res["best"]["ahead_pct"] == max(max(c["ahead_pct"]) for c in res["curves"].values())
