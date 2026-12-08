"""The website's JavaScript engine (web/engine.js) must play exactly like the Python simulator.

Each test drives both engines with the same cards or the same outcomes and compares the results.
Skipped when Node.js is not installed.
"""

import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

import baccarat.simulate as sim
from baccarat import strategies
from baccarat.game import Shoe, deal_hand
from baccarat.simulate import Settings, payout, run_session
from baccarat.strategies import LOSS, PUSH, WIN, Bet, Table

NODE = shutil.which("node")
ENGINE = Path(__file__).resolve().parents[1] / "web" / "engine.js"
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")


def node(script: str, payload) -> object:
    """Run `script` with E = the engine and `input` = payload; it must print one JSON value."""
    prelude = (f"const E = require({json.dumps(str(ENGINE))});"
               "const input = JSON.parse(require('fs').readFileSync(0, 'utf8'));")
    out = subprocess.run([NODE, "-e", prelude + script], input=json.dumps(payload),
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def card_values(n: int, seed: int) -> list[int]:
    rng = random.Random(seed)
    values = []
    while len(values) < n:
        deck = [1, 2, 3, 4, 5, 6, 7, 8, 9, 0, 0, 0, 0] * 4 * 8
        rng.shuffle(deck)
        values.extend(deck)
    return values[:n]


def test_same_strategy_keys():
    js = node("console.log(JSON.stringify(E.STRATEGIES.map(s => s.key)))", None)
    assert sorted(js) == sorted(strategies.all_strategies())


def test_deal_matches_python_tableau():
    values = card_values(20_000, seed=3)
    shoe = Shoe.stacked(values)
    py = []
    while len(values) - shoe.pos >= 6:
        h = deal_hand(shoe)
        py.append([h.outcome, h.player_total, h.banker_total, len(h.player_cards), len(h.banker_cards)])
    js = node("""
        const shoe = E.Shoe.stacked(input.values), out = [];
        while (input.values.length - shoe.pos >= 6) {
          const h = {}; E.deal(shoe, h); out.push([h.outcome, h.pt, h.bt, h.pc.length, h.bc.length]);
        }
        console.log(JSON.stringify(out));""", {"values": values})
    assert js == py
    assert {"P", "B", "T"} <= {h[0] for h in py}


def py_bets(key, params, outcomes):
    strat = strategies.get(key)(**params)
    strat.reset()
    table, s, bets = Table(bankroll=1e9, start_bankroll=1e9), Settings(), []
    for outcome in outcomes:
        bet = strat.next_bet(table)
        bets.append([bet.side, bet.amount])
        net = payout(bet, outcome, s)
        strat.on_result(bet, WIN if net > 0 else LOSS if net < 0 else PUSH, None, table)
        table.hand_no += 1
    return bets


CASES = [(key, {"base_bet": 5}) for key in strategies.all_strategies()] + [
    ("alt-martingale", {"base_bet": 10, "max_doubles": 3}),
    ("fibonacci", {"base_bet": 2.5}),
]


@pytest.mark.parametrize("key,params", CASES, ids=[f"{k}-{p}" for k, p in CASES])
def test_strategy_bets_match_python(key, params):
    rng = random.Random(key)
    outcomes = rng.choices("PBT", weights=[44.6, 45.9, 9.5], k=600)
    js = node("""
        const st = E.STRATEGY[input.key].make(input.params), s = E.settingsOf({}), bets = [];
        st.reset();
        const table = {bankroll: 1e9, start_bankroll: 1e9, hand_no: 0};
        for (const o of input.outcomes) {
          const bet = st.next(table); bets.push([bet.side, bet.amount]);
          const net = E.payout(bet.side, bet.amount, o, s);
          st.result(bet, net > 0 ? E.WIN : net < 0 ? E.LOSS : E.PUSH, {outcome: o}, table);
          table.hand_no++;
        }
        console.log(JSON.stringify(bets));""", {"key": key, "params": params, "outcomes": outcomes})
    assert js == py_bets(key, params, outcomes)


SESSION_CASES = [
    ("alt-martingale", {}, {}),
    ("alt-martingale", {}, {"stop_after": 25}),
    ("alt-martingale", {}, {"stop_after": 40, "stop_style": "exact"}),
    ("banker-martingale", {}, {"loss_streak_stop": 4}),
    ("banker-martingale", {}, {"table_max": 200, "when_short": "stop"}),
    ("fibonacci", {}, {"loss_limit": 150, "win_target": 60}),
    ("paroli", {"base_bet": 25}, {"bankroll": 500, "win_target": 100}),
    ("flat-player", {"base_bet": 50}, {"bankroll": 300, "table_min": 10}),
    ("follow-martingale", {}, {"bankroll": 200}),
]


@pytest.mark.parametrize("key,params,rules", SESSION_CASES,
                         ids=[f"{k}-{r}" for k, _, r in SESSION_CASES])
def test_whole_session_matches_python(monkeypatch, key, params, rules):
    """Same cards in both engines -> same hands, bankroll, wagers and end reason."""
    settings = {"max_hands": 3000, **rules}
    for shoe_seed in range(4):
        values = card_values(20_000, seed=100 + shoe_seed)
        monkeypatch.setattr(sim, "Shoe", lambda *a, **k: Shoe.stacked(values))
        cls = strategies.get(key)
        py = run_session(lambda: cls(**params), Settings(**settings), seed=0, record_path=True)
        js = node("""
            const r = E.runSession(E.STRATEGY[input.key].make(input.params), input.settings,
                                   {shoe: E.Shoe.stacked(input.values), path: true});
            console.log(JSON.stringify(r));""",
                  {"key": key, "params": params, "settings": settings, "values": values})
        assert (js["hands"], js["end"]) == (py.hands, py.end_reason)
        assert js["final"] == py.final
        assert js["wagered"] == pytest.approx(py.wagered, abs=1e-6)
        assert js["path"] == py.path
