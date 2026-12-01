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


# ---- walk-away rules: scripted outcomes -------------------------------------------------------

def run_script(monkeypatch, outcomes, **settings):
    scripted(monkeypatch, outcomes)
    return run_session(make_alt(), Settings(max_hands=len(outcomes), **settings), "t", record_log=True)


def test_loss_streak_stop_ignores_ties_inside_the_run(monkeypatch):
    #  hand: 1 Player loses, 2 Banker loses, 3 tie (push), 4 Banker $10 loses -> third losing bet
    s = run_script(monkeypatch, [BANKER, PLAYER, TIE, PLAYER, PLAYER, PLAYER], loss_streak_stop=3)
    assert (s.hands, s.end_reason, s.final) == (4, "loss_streak", 1000 - 5 - 5 - 10)
    assert [r["bet"] for r in s.log] == [5, 5, 10, 10]


def test_loss_streak_not_reset_by_a_tie_and_reset_by_a_win(monkeypatch):
    # two losses, a tie, a win: the win resets the run, so 3 more losses are needed
    s = run_script(monkeypatch, [BANKER, PLAYER, TIE, BANKER, BANKER, PLAYER, PLAYER, PLAYER], loss_streak_stop=3)
    # hand 4 is the win (Banker $10); then Player $5 loses, Banker $5 loses, Banker $10 loses
    assert s.end_reason == "loss_streak" and s.hands == 7
    s = run_script(monkeypatch, [BANKER, PLAYER, TIE, TIE, TIE], loss_streak_stop=3)
    assert (s.hands, s.end_reason) == (5, "max_hands")      # only two losses, ties never add one


def test_loss_limit_fires_as_soon_as_the_bankroll_reaches_the_limit(monkeypatch):
    outcomes = [BANKER, PLAYER, PLAYER, PLAYER]               # -5, -5, -10, -20
    s = run_script(monkeypatch, outcomes, loss_limit=10)      # down exactly $10 after hand 2
    assert (s.hands, s.end_reason, s.final) == (2, "loss_limit", 990)
    s = run_script(monkeypatch, outcomes, loss_limit=11)
    assert (s.hands, s.end_reason, s.final) == (3, "loss_limit", 980)


def test_win_target_fires_as_soon_as_the_bankroll_reaches_the_target(monkeypatch):
    outcomes = [PLAYER, BANKER, PLAYER, BANKER]               # Player $5 +5, Banker $5 +4.75, Player $5 +5 ...
    s = run_script(monkeypatch, outcomes, win_target=9.75)
    assert (s.hands, s.end_reason, s.final) == (2, "win_target", pytest.approx(1009.75))
    s = run_script(monkeypatch, outcomes, win_target=10)
    assert (s.hands, s.end_reason, s.final) == (3, "win_target", pytest.approx(1014.75))


def test_broke_is_checked_before_the_walk_away_rules(monkeypatch):
    # $10 bankroll: lose $5, then lose $5 more -> $0. Both broke and the loss limit hold at the top of hand 3.
    s = run_script(monkeypatch, [BANKER, PLAYER, PLAYER], bankroll=10, loss_limit=6)
    assert (s.hands, s.end_reason, s.final) == (2, "broke", 0)
    # one hand earlier only the loss limit (down $5) holds, so it is the loss limit that ends it
    s = run_script(monkeypatch, [BANKER, PLAYER, PLAYER], bankroll=10, loss_limit=5)
    assert (s.hands, s.end_reason, s.final) == (1, "loss_limit", 5)


def test_rules_combine_and_the_earliest_wins(monkeypatch):
    outcomes = [BANKER, PLAYER, PLAYER, BANKER, PLAYER]
    s = run_script(monkeypatch, outcomes, stop_after=2, stop_style="exact", loss_limit=15)
    assert (s.hands, s.end_reason) == (2, "stopped")
    s = run_script(monkeypatch, outcomes, stop_after=4, stop_style="exact", loss_limit=15)
    assert (s.hands, s.end_reason) == (3, "loss_limit")         # -5, -5, -10 = -20
    # same hand: the hand-count stop is listed first
    s = run_script(monkeypatch, outcomes, stop_after=3, stop_style="exact", loss_limit=15, loss_streak_stop=3)
    assert (s.hands, s.end_reason) == (3, "stopped")


def test_settings_validation():
    for bad in ({"loss_streak_stop": 0}, {"loss_limit": 0}, {"win_target": -5}, {"stop_style": "later"}):
        with pytest.raises(ValueError):
            Settings(**bad)


def alt_bets(monkeypatch, outcomes, **params):
    scripted(monkeypatch, outcomes)
    s = run_session(lambda: get("alt-martingale")(**params), Settings(bankroll=100_000, max_hands=len(outcomes)),
                    "t", record_log=True)
    return [(r["side"], r["bet"]) for r in s.log]


def test_max_doubles_gives_up_the_progression(monkeypatch):
    outcomes = [BANKER, PLAYER, PLAYER, PLAYER, PLAYER, BANKER]
    # Player loses; then Banker $5, $10, $20 lose (3 in a row) -> back to $5 on Player, which loses -> Banker $5
    assert alt_bets(monkeypatch, outcomes, max_doubles=3) == [
        (PLAYER, 5), (BANKER, 5), (BANKER, 10), (BANKER, 20), (PLAYER, 5), (BANKER, 5)]
    assert alt_bets(monkeypatch, outcomes) == [          # default: keep doubling
        (PLAYER, 5), (BANKER, 5), (BANKER, 10), (BANKER, 20), (BANKER, 40), (BANKER, 80)]


def test_max_doubles_counts_only_consecutive_banker_losses(monkeypatch):
    # B5 loses (1), tie, B10 wins -> counter resets; Player $5 loses; B5 loses (1), B10 loses (2) -> give up
    outcomes = [BANKER, PLAYER, TIE, BANKER, BANKER, PLAYER, PLAYER, PLAYER]
    assert alt_bets(monkeypatch, outcomes, max_doubles=2) == [
        (PLAYER, 5), (BANKER, 5), (BANKER, 10), (BANKER, 10),   # Player loses; B5 loses (1); tie; B10 wins
        (PLAYER, 5), (BANKER, 5), (BANKER, 10), (PLAYER, 5)]    # P5 loses; B5 loses (1); B10 loses (2) -> Player


# ---- replay == real run ------------------------------------------------------------------------

def _stats_match(e, st, finals):
    import math
    import statistics
    assert e["ahead_pct"] == pytest.approx(st["ahead_pct"])
    assert e["broke_pct"] == pytest.approx(st["busted_pct"])
    assert e["avg_result"] == pytest.approx(st["final_mean"], abs=1e-9)
    assert e["se_result"] == pytest.approx(statistics.stdev(finals) / math.sqrt(len(finals)), abs=1e-9)
    assert e["avg_hands"] == pytest.approx(st["hands_mean"])
    assert e["avg_wagered"] == pytest.approx(st["wagered_mean"])
    assert e["end_reasons"] == st["end_reasons"]
    if st["wagered_mean"]:
        assert e["result_per_100_wagered"] == pytest.approx(100 * st["final_mean"] / st["wagered_mean"])


RULE_SETS = [
    {"loss_streak_stop": 3},
    {"loss_streak_stop": 6},
    {"loss_limit": 100},
    {"loss_limit": 12.5},
    {"win_target": 30},
    {"win_target": 5},
    {"stop_after": 25, "loss_limit": 150},
    {"stop_after": 10, "stop_style": "exact", "win_target": 40, "loss_streak_stop": 5},
    {"stop_after": 40, "stop_style": "next-win", "loss_streak_stop": 4},
    {"stop_after": 3, "stop_style": "exact"},
    {"stop_after": 7},
    {},
]
SHORT_RULES = ([{"stop_after": n, "stop_style": st} for n in (1, 2, 3, 5, 8) for st in ("exact", "next-win")]
               + [{"loss_streak_stop": 2}, {"loss_limit": 25}, {"win_target": 10},
                  {"stop_after": 4, "stop_style": "exact", "loss_limit": 40}])


@pytest.mark.parametrize("settings, rules", [
    (Settings(max_hands=500), RULE_SETS),
    (Settings(bankroll=60, when_short="stop", max_hands=400), SHORT_RULES),    # sessions end "short"
    (Settings(bankroll=120, table_max=40, max_hands=300), RULE_SETS),
])
def test_evaluate_rules_matches_real_runs(settings, rules):
    from baccarat.simulate import summarize
    from baccarat.stops import evaluate_rules
    cls = get("alt-martingale")
    got = evaluate_rules(cls, {}, settings, rules, sessions=60, seed=11, workers=1)
    assert len(got) == len(rules)
    for rule, e in zip(rules, got):
        assert e["rule"] == rule
        study = run_study(cls, {}, dataclasses.replace(settings, **rule), sessions=60, seed=11,
                          sample_paths=0, workers=1)
        _stats_match(e, summarize(study), [r.final - settings.bankroll for r in study.sessions])


def test_evaluate_rules_with_a_tie_inside_a_losing_streak(monkeypatch):
    from baccarat.stops import evaluate_rules
    outcomes = [BANKER, PLAYER, TIE, PLAYER, PLAYER, BANKER, TIE, PLAYER]
    cls, settings = get("alt-martingale"), Settings(max_hands=len(outcomes))
    rules = [{"loss_streak_stop": 3}, {"loss_streak_stop": 2}, {"loss_streak_stop": 4},
             {"loss_limit": 20}, {"stop_after": 2, "stop_style": "exact"}]
    scripted(monkeypatch, outcomes)
    got = evaluate_rules(cls, {}, settings, rules, sessions=1, seed=1, workers=1)
    assert [e["end_reasons"] for e in got[:3]] == [{"loss_streak": 1}, {"loss_streak": 1}, {"loss_streak": 1}]
    for rule, e in zip(rules, got):
        scripted(monkeypatch, outcomes)
        real = run_session(make_alt(), dataclasses.replace(settings, **rule), "1:0")
        assert e["end_reasons"] == {real.end_reason: 1}
        assert (e["avg_hands"], e["avg_wagered"]) == (real.hands, real.wagered)
        assert e["avg_result"] == pytest.approx(real.final - settings.bankroll)
        assert e["ahead_pct"] == 100 * (real.final > settings.bankroll)
    assert got[0]["avg_hands"] == 4          # losses on hands 1, 2 and 4; the tie on hand 3 neither counts nor resets


def test_evaluate_rules_rejects_bad_rules():
    from baccarat.stops import evaluate_rules
    with pytest.raises(ValueError):
        evaluate_rules(get("alt-martingale"), {}, Settings(), [{"loss_limt": 5}], sessions=2)
    with pytest.raises(ValueError):
        evaluate_rules(get("alt-martingale"), {}, Settings(), [{"loss_limit": -5}], sessions=2)


@pytest.mark.parametrize("settings, fixed", [
    (Settings(max_hands=500), {"loss_streak_stop": 5}),
    (Settings(max_hands=500), {"loss_limit": 120, "win_target": 60}),
    (Settings(bankroll=60, when_short="stop", max_hands=400), {}),
])
def test_scan_with_fixed_extra_rules_matches_real_runs(settings, fixed):
    from baccarat.simulate import summarize
    from baccarat.stops import scan
    cls = get("alt-martingale")
    settings = dataclasses.replace(settings, **fixed)
    grid = list(range(1, 41)) + [60, 90]
    res = scan(cls, {}, settings, sessions=50, seed=5, grid=grid, workers=1)
    for style in ("next-win", "exact"):
        for n in (1, 2, 3, 4, 6, 9, 17, 40, 90):
            st = summarize(run_study(cls, {}, dataclasses.replace(settings, stop_after=n, stop_style=style),
                                     sessions=50, seed=5, sample_paths=0, workers=1))
            g = grid.index(n)
            assert res["curves"][style]["ahead_pct"][g] == pytest.approx(st["ahead_pct"])
            assert res["curves"][style]["broke_pct"][g] == pytest.approx(st["busted_pct"])
            assert res["curves"][style]["avg"][g] == pytest.approx(st["final_mean"])
            assert res["curves"][style]["hands"][g] == pytest.approx(st["hands_mean"])


# ---- parallel runs give the same answers ------------------------------------------------------

def test_workers_do_not_change_the_results():
    from baccarat.simulate import summarize
    from baccarat.stops import evaluate_rules, scan
    cls, settings = get("alt-martingale"), Settings(max_hands=1500, loss_limit=300)
    kw = dict(sessions=45, seed=7)
    a = run_study(cls, {"max_doubles": 6}, settings, sample_paths=5, workers=1, **kw)
    b = run_study(cls, {"max_doubles": 6}, settings, sample_paths=5, workers=2, **kw)
    assert [dataclasses.asdict(r) for r in a.sessions] == [dataclasses.asdict(r) for r in b.sessions]
    assert summarize(a) == summarize(b)
    assert (a.featured.index, a.featured.hands) == (b.featured.index, b.featured.hands)
    grid = list(range(1, 60, 3))
    assert scan(cls, {}, settings, grid=grid, workers=1, **kw) == scan(cls, {}, settings, grid=grid, workers=2, **kw)
    rules = [{"loss_streak_stop": 4}, {"stop_after": 20, "win_target": 25}, {}]
    assert (evaluate_rules(cls, {}, settings, rules, workers=1, **kw)
            == evaluate_rules(cls, {}, settings, rules, workers=2, **kw))


def test_unregistered_strategy_needs_workers_of_one():
    from baccarat.strategies import Strategy
    class Mine(Strategy):
        key = "not-registered"
        def next_bet(self, table):
            return Bet(PLAYER, 5)
    assert run_study(Mine, {}, Settings(max_hands=20), sessions=3, workers=1).sessions[0].hands == 20
    with pytest.raises(ValueError):
        run_study(Mine, {}, Settings(max_hands=20), sessions=3, workers=2)
