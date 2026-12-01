import pytest

from baccarat import simulate
from baccarat.game import BANKER as B, PLAYER as P, TIE as T, Hand
from baccarat.simulate import Settings, run_session
from baccarat.strategies import get


def seq(monkeypatch, key, outcomes):
    it = iter(outcomes)
    monkeypatch.setattr(simulate, "deal_hand", lambda shoe: Hand(next(it), 0, 0, (), ()))
    s = run_session(lambda: get(key)(base_bet=5), Settings(bankroll=1_000_000, max_hands=len(outcomes)),
                    "t", record_log=True)
    return [(r["side"], r["bet"]) for r in s.log]


def test_banker_martingale(monkeypatch):
    assert seq(monkeypatch, "banker-martingale", [P, P, T, B, B, P]) == [
        (B, 5), (B, 10), (B, 20), (B, 20), (B, 5), (B, 5)]


def test_player_martingale(monkeypatch):
    assert seq(monkeypatch, "player-martingale", [B, B, T, P, P, B]) == [
        (P, 5), (P, 10), (P, 20), (P, 20), (P, 5), (P, 5)]


def test_flat_banker(monkeypatch):
    assert seq(monkeypatch, "flat-banker", [P, T, B, P]) == [(B, 5)] * 4


def test_flat_player(monkeypatch):
    assert seq(monkeypatch, "flat-player", [B, T, P, B]) == [(P, 5)] * 4


def test_paroli(monkeypatch):
    out = [B, B, B, B, B, P, B, T, B, P]
    assert seq(monkeypatch, "paroli", out) == [
        (B, 5), (B, 10), (B, 20),   # three wins in a row
        (B, 5), (B, 10),            # reset after third win; win
        (B, 20),                    # loss -> reset ...
        (B, 5), (B, 10), (B, 10), (B, 20)]


def test_dalembert(monkeypatch):
    out = [B, B, P, P, P, B, T, B, B]
    assert seq(monkeypatch, "dalembert", out) == [
        (B, 5), (B, 5), (B, 5), (B, 10), (B, 15), (B, 20), (B, 15), (B, 15), (B, 10)]


def test_fibonacci(monkeypatch):
    out = [P, P, P, P, T, P, B, B, B, P]
    assert seq(monkeypatch, "fibonacci", out) == [
        (B, 5), (B, 5), (B, 10), (B, 15), (B, 25), (B, 25), (B, 40),
        (B, 15), (B, 5), (B, 5)]


def test_oscars_grind(monkeypatch):
    # series: lose, lose, win (-1), win +2 at 2 units -> series done, new series (tie repeats), ...
    assert seq(monkeypatch, "oscars-grind", [P, P, B, B, T, P, B, B]) == [
        (B, 5), (B, 5), (B, 5), (B, 10), (B, 5), (B, 5), (B, 5), (B, 5)]


def test_oscars_grind_caps_raise(monkeypatch):
    # -3 after three losses; win@1 -> -2, raise to 2; win@2 -> 0, raise capped at 1; win -> +1, new series
    assert seq(monkeypatch, "oscars-grind", [P, P, P, B, B, B, B]) == [
        (B, 5), (B, 5), (B, 5), (B, 5), (B, 10), (B, 5), (B, 5)]


def test_one_three_two_six(monkeypatch):
    out = [B, B, T, B, B, B, P, B, B, P]
    assert seq(monkeypatch, "one-three-two-six", out) == [
        (B, 5), (B, 15), (B, 10), (B, 10), (B, 30),   # tie repeats the 2; win on 6 completes
        (B, 5), (B, 15), (B, 5), (B, 15), (B, 10)]    # loss on the 3 resets


def test_follow_the_shoe(monkeypatch):
    out = [P, T, P, B, B, P]
    assert seq(monkeypatch, "follow-the-shoe", out) == [
        (B, 5), (P, 5), (P, 5), (P, 5), (B, 5), (B, 5)]


def test_follow_martingale(monkeypatch):
    out = [P, T, P, B, B, P]
    assert seq(monkeypatch, "follow-martingale", out) == [
        (B, 5), (P, 10), (P, 10), (P, 5), (B, 10), (B, 5)]
