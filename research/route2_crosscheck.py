"""Low-noise cross-check of the break-even turnover rebate for the stop-after-26 form.

Every bet's expected value is -edge x amount (Player edge 1.2351%, Banker 1.0579% for a full
8-deck shoe; the strategy never looks at the cards). Replaying the same sessions as
route2_rebates.py (same seeds) with per-hand bet traces, the side of each bet is reconstructed
from the alt-martingale rules, giving the money-weighted house edge = the break-even turnover
rebate, with a much smaller standard error than the realised-result estimate.
"""

from __future__ import annotations

import json
import math
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
from baccarat.simulate import Settings, run_session  # noqa: E402
from baccarat.strategies import get  # noqa: E402
from baccarat_ev import evs, full_shoe  # noqa: E402

EV_P, EV_B, _ = evs(full_shoe(8))
SEED = 1000


def work(rng_):
    lo, hi = rng_
    cls = get("alt-martingale")
    s = Settings(stop_after=26, stop_style="next-win")
    out = np.zeros((hi - lo, 4))   # final, wagered, wagered_player, wagered_banker
    for j, i in enumerate(range(lo, hi)):
        r = run_session(lambda: cls(), s, f"{SEED}:{i}", i, record_trace=True)
        side, wp, wb = "P", 0.0, 0.0
        for amt, res in zip(r.bets, r.results):
            if side == "P":
                wp += amt
            else:
                wb += amt
            if res == 87:                       # win: switch
                side = "B" if side == "P" else "P"
            elif res == 76:                     # loss: Player->Banker, Banker stays
                side = "B"
        out[j] = (r.final - s.bankroll, r.wagered, wp, wb)
    return out


if __name__ == "__main__":
    n = int(sys.argv[1])
    step = 10_000
    with Pool(2) as pool:
        arr = np.concatenate(pool.map(work, [(a, min(a + step, n)) for a in range(0, n, step)]))
    f, w, wp, wb = arr.T
    assert np.allclose(wp + wb, w)
    exp_loss = -(EV_P * wp + EV_B * wb)          # expected loss of the bets made
    R = exp_loss.mean() / w.mean()
    z = exp_loss - R * w
    se = z.std(ddof=1) / (math.sqrt(len(w)) * w.mean())
    loss = np.maximum(0.0, -f)                   # realised net loss of each session
    RL = exp_loss.mean() / loss.mean()
    seL = (exp_loss - RL * loss).std(ddof=1) / (math.sqrt(n) * loss.mean())
    res = {
        "breakeven_loss_rebate_pct_model": float(100 * RL),
        "breakeven_loss_rebate_pct_model_se": float(100 * seL),
        "sessions": n,
        "final_mean_check": float(f.mean()),
        "player_share_of_wagered_pct": float(100 * wp.sum() / w.sum()),
        "expected_loss_per_session_model": float(exp_loss.mean()),
        "expected_loss_per_session_model_se": float(exp_loss.std(ddof=1) / math.sqrt(n)),
        "breakeven_turnover_rebate_pct_model": float(100 * R),
        "breakeven_turnover_rebate_pct_model_se": float(100 * se),
    }
    # a casino loss rebate is usually paid on the NET loss over a period (a trip / a month), not per
    # session; wins in the period offset losses, so the break-even rate rises with the period length
    res["breakeven_loss_rebate_by_sessions_per_period"] = {}
    for k in (1, 3, 10, 30, 100, 300):
        m = (n // k) * k
        per_f = f[:m].reshape(-1, k).sum(axis=1)
        per_e = exp_loss[:m].reshape(-1, k).sum(axis=1)
        per_l = np.maximum(0.0, -per_f)
        Rk = per_e.mean() / per_l.mean()
        sek = (per_e - Rk * per_l).std(ddof=1) / (math.sqrt(len(per_l)) * per_l.mean())
        res["breakeven_loss_rebate_by_sessions_per_period"][k] = {
            "pct": float(100 * Rk), "se": float(100 * sek), "periods": int(len(per_l)),
            "periods_with_net_loss_pct": float(100 * (per_f < 0).mean())}
    (HERE / "data" / "route2_crosscheck.json").write_text(json.dumps(res, indent=2))
    print(json.dumps(res, indent=1))
