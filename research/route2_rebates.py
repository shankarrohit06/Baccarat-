"""Route 2: what rebate would make the user's alternating martingale break even?

Runs the package's own simulator (read-only import) for 'alt-martingale':
  (i)  walk away at the first win after hand 26 (stop_after=26, stop_style="next-win")
  (ii) no stop: play until broke (or the max-hands cap)
and computes, with delta-method standard errors,
  break-even loss rebate     r_L = -E[final] / E[max(0, -final)]   (share of net session loss refunded)
  break-even turnover rebate r_T = -E[final] / E[wagered]          (share of total amount bet refunded)

Usage: python route2_rebates.py STOP_SESSIONS NOSTOP_SESSIONS [WORKERS] -> research/data/route2.json
"""

from __future__ import annotations

import inspect
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from baccarat.simulate import Settings, run_study, summarize  # noqa: E402
from baccarat.strategies import get  # noqa: E402

KEY = "alt-martingale"


def one(args, workers):
    label, kwargs, sessions, seed = args
    t = time.perf_counter()
    extra = {"workers": workers} if "workers" in inspect.signature(run_study).parameters else {}
    study = run_study(get(KEY), {}, Settings(**kwargs), sessions=sessions, seed=seed, sample_paths=0,
                      **extra)
    summ = summarize(study)
    start = study.settings.bankroll
    finals = np.array([r.final - start for r in study.sessions])
    wagered = np.array([r.wagered for r in study.sessions])
    hands = np.array([r.hands for r in study.sessions])
    return label, seed, finals, wagered, hands, summ, time.perf_counter() - t


def mean_se(x):
    x = np.asarray(x, float)
    return float(x.mean()), float(x.std(ddof=1) / math.sqrt(len(x)))


def ratio_se(a, b):
    """R = mean(a)/mean(b) with a delta-method standard error."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    R = a.mean() / b.mean()
    z = a - R * b
    return float(R), float(z.std(ddof=1) / (math.sqrt(len(a)) * b.mean()))


def analyse(finals, wagered, hands, summaries):
    n = len(finals)
    loss = np.maximum(0.0, -finals)
    win = np.maximum(0.0, finals)
    fm, fse = mean_se(finals)
    out = {
        "sessions": n,
        "final_mean": fm, "final_mean_se": fse,
        "wagered_mean": mean_se(wagered)[0], "wagered_mean_se": mean_se(wagered)[1],
        "hands_mean": float(hands.mean()), "hands_median": float(np.median(hands)),
        "ahead_pct": float(100 * (finals > 0).mean()),
        "behind_pct": float(100 * (finals < 0).mean()),
        "loss_given_behind_mean": float(-finals[finals < 0].mean()) if (finals < 0).any() else 0.0,
        "expected_loss_per_session": mean_se(loss)[0], "expected_loss_per_session_se": mean_se(loss)[1],
        "expected_win_per_session": mean_se(win)[0],
        "realised_edge_pct_of_wagered": 100 * ratio_se(-finals, wagered)[0],
        "loss_per_hour_at_70_hands": None,
    }
    r_l, r_l_se = ratio_se(-finals, loss)
    r_t, r_t_se = ratio_se(-finals, wagered)
    out["breakeven_loss_rebate_pct"] = 100 * r_l
    out["breakeven_loss_rebate_pct_se"] = 100 * r_l_se
    out["breakeven_turnover_rebate_pct"] = 100 * r_t
    out["breakeven_turnover_rebate_pct_se"] = 100 * r_t_se
    ph, ph_se = ratio_se(finals, hands)
    out["loss_per_hour_at_70_hands"] = 70 * ph
    out["loss_per_hour_at_70_hands_se"] = 70 * ph_se
    # average result per session under some example rebate levels
    out["avg_with_loss_rebate"] = {f"{p}%": mean_se(finals + p / 100 * loss) for p in (5, 10, 15, 20)}
    out["avg_with_turnover_rebate"] = {f"{p}%": mean_se(finals + p / 100 * wagered)
                                       for p in (0.2, 0.5, 0.8, 1.0, 1.2)}
    out["summarize_per_chunk"] = [{k: s[k] for k in ("sessions", "final_mean", "wagered_mean", "ahead_pct",
                                                     "busted_pct", "loss_mean", "win_mean", "hands_mean")
                                   if k in s} for s in summaries]
    return out


if __name__ == "__main__":
    n_stop, n_nostop = int(sys.argv[1]), int(sys.argv[2])
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    forms = {
        "stop_next_win_after_26": dict(stop_after=26, stop_style="next-win"),
        "no_stop": dict(),
    }
    # run_study parallelises internally (workers=...); one call per form, seed 1000
    jobs = [(label, forms[label], n, 1000)
            for label, n in (("stop_next_win_after_26", n_stop), ("no_stop", n_nostop))]
    t = time.perf_counter()
    res = []
    for job in jobs:
        res.append(one(job, workers))
        print(f"{job[0]}: {res[-1][6]:.1f}s", flush=True)
    total = time.perf_counter() - t
    out = {"strategy": KEY, "settings_defaults": {k: v for k, v in vars(Settings()).items()},
           "seconds": total, "workers": workers}
    for label in forms:
        rs = [r for r in res if r[0] == label]
        finals = np.concatenate([r[2] for r in rs]); wagered = np.concatenate([r[3] for r in rs])
        hands = np.concatenate([r[4] for r in rs])
        out[label] = analyse(finals, wagered, hands, [r[5] for r in rs])
        out[label]["settings"] = forms[label]
        out[label]["seeds"] = [r[1] for r in rs]
        out[label]["wall_seconds"] = sum(r[6] for r in rs)
    (HERE / "data").mkdir(exist_ok=True)
    (HERE / "data" / "route2.json").write_text(json.dumps(out, indent=2, default=str))
    for label in forms:
        o = out[label]
        print(f"{label}: n={o['sessions']} final_mean={o['final_mean']:.3f}±{o['final_mean_se']:.3f} "
              f"wagered={o['wagered_mean']:.1f} loss_rebate={o['breakeven_loss_rebate_pct']:.2f}±"
              f"{o['breakeven_loss_rebate_pct_se']:.2f}% turnover_rebate={o['breakeven_turnover_rebate_pct']:.3f}±"
              f"{o['breakeven_turnover_rebate_pct_se']:.3f}%")
    print(f"total {total:.1f}s")
