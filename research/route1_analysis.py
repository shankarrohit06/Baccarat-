"""Route 1 analysis: perfect-information end-of-shoe betting, Kelly sizing, and a linear point count.

Reads research/data/shoes.npz (from route1_shoes.py) and writes research/data/route1.json.

Estimators. For every strategy two per-shoe totals are reported:
  * ev     -- the sum of the exact conditional EVs of the bets taken. Because each decision uses
              only the cards already seen, this is an unbiased estimate of the expected result with
              far less noise than the realised result (Rao-Blackwell).
  * real   -- the realised win/loss from the actual dealt outcomes (a consistency check).
Standard errors are across shoes (shoes are independent).
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from baccarat_ev import full_shoe  # noqa: E402

HANDS_PER_HOUR = 70
UNIT = 5.0
BANKROLL = 1000.0
TABLE_MIN = 5.0
SIDES = ["Player", "Banker", "Tie"]
PAY = np.array([[1.0, -1.0, 0.0],     # Player bet vs outcome P, B, T
                [-1.0, 0.95, 0.0],    # Banker bet
                [-1.0, -1.0, 8.0]])   # Tie bet


def mean_se(x):
    x = np.asarray(x, float)
    return float(x.mean()), float(x.std(ddof=1) / math.sqrt(len(x)))


def ratio_se(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    R = a.sum() / b.sum()
    z = a - R * b
    return float(R), float(z.std(ddof=1) * math.sqrt(len(a)) / b.sum())


d = np.load(HERE / "data" / "shoes.npz")
seen, ev, outcome, L = d["seen"].astype(np.int64), d["ev"], d["outcome"].astype(np.int64), d["shoe_len"]
nshoes, H = len(L), len(outcome)
shoe = np.repeat(np.arange(nshoes), L)
full = full_shoe(8)
remaining = full.sum() - seen.sum(axis=1)          # unseen cards (incl. face-down burns)
hands_per_shoe = float(L.mean())
shoes_per_hour = HANDS_PER_HOUR / hands_per_shoe


def per_shoe(x):
    return np.bincount(shoe, weights=x, minlength=nshoes)


def evaluate(side, stake, label):
    """side: (H,) int in {-1 (sit out), 0, 1, 2}; stake: (H,) units or dollars (0 when sitting out)."""
    bet = side >= 0
    s = np.where(bet, side, 0)
    evh = np.where(bet, ev[np.arange(H), s] * stake, 0.0)
    realh = np.where(bet, PAY[s, outcome] * stake, 0.0)
    ev_shoe, real_shoe = per_shoe(evh), per_shoe(realh)
    n_bets = per_shoe(bet.astype(float))
    wag = per_shoe(np.where(bet, stake, 0.0))
    m, se = mean_se(ev_shoe)
    rm, rse = mean_se(real_shoe)
    out = {
        "label": label,
        "share_of_hands_bet_pct": 100 * bet.mean(),
        "bets_per_shoe": float(n_bets.mean()),
        "by_side_bets_per_shoe": {SIDES[k]: float(((side == k).sum()) / nshoes) for k in range(3)},
        "ev_per_shoe": m, "ev_per_shoe_se": se,
        "realised_per_shoe": rm, "realised_per_shoe_se": rse,
        "ev_per_hour": m * shoes_per_hour, "ev_per_hour_se": se * shoes_per_hour,
        "realised_per_hour": rm * shoes_per_hour, "realised_per_hour_se": rse * shoes_per_hour,
        "wagered_per_shoe": float(wag.mean()),
    }
    if bet.any():
        e, e_se = ratio_se(ev_shoe, wag)
        r, r_se = ratio_se(real_shoe, wag)
        out["avg_edge_when_betting_pct"] = 100 * e
        out["avg_edge_when_betting_pct_se"] = 100 * e_se
        out["realised_edge_when_betting_pct"] = 100 * r
        out["realised_edge_when_betting_pct_se"] = 100 * r_se
        out["max_stake"] = float(stake[bet].max())
        out["mean_stake"] = float(stake[bet].mean())
        out["cards_left_when_betting_median"] = float(np.median(remaining[bet]))
        out["cards_left_when_betting_p10_p90"] = [float(np.percentile(remaining[bet], 10)),
                                                  float(np.percentile(remaining[bet], 90))]
    out["z_ev"] = m / se if se > 0 else None
    return out, ev_shoe


R = {"shoes": int(nshoes), "hands": int(H), "hands_per_shoe": hands_per_shoe,
     "generation_seconds": float(d["seconds"]), "generation_workers": int(d["workers"]),
     "hands_per_hour": HANDS_PER_HOUR, "unit_dollars": UNIT}

# ---------------------------------------------------------------- sanity: always-bet baselines
for k, name in enumerate(SIDES):
    o, _ = evaluate(np.full(H, k), np.ones(H), f"flat 1 unit on {name} every hand")
    R[f"baseline_always_{name.lower()}"] = o

# ---------------------------------------------------------------- calibration check of the EV calculator
# realised payoff minus predicted EV should average zero (all hands, and the EV>0 tail)
R["calibration_realised_minus_ev"] = {}
for k, name in enumerate(SIDES):
    resid = PAY[k, outcome] - ev[:, k]
    for tag, m in (("all_hands", np.ones(H, bool)), ("ev_positive_hands", ev[:, k] > 0)):
        r = per_shoe(np.where(m, resid, 0.0))
        n = per_shoe(m.astype(float))
        if n.sum() > 0:
            mean, se = ratio_se(r, n)
            R["calibration_realised_minus_ev"][f"{name}_{tag}"] = {"per_hand": mean, "se": se,
                                                                  "hands": int(n.sum()), "z": mean / se}

# ---------------------------------------------------------------- (b) perfect information, flat 1 unit
best3 = ev.argmax(axis=1)
best3v = ev.max(axis=1)
side_all = np.where(best3v > 0, best3, -1)
best2 = ev[:, :2].argmax(axis=1)
best2v = ev[:, :2].max(axis=1)
side_pb = np.where(best2v > 0, best2, -1)
R["perfect_flat_all_bets"], ev_perfect_all = evaluate(side_all, np.ones(H), "perfect count, 1 unit, P/B/Tie")
R["perfect_flat_pb_only"], ev_perfect_pb = evaluate(side_pb, np.ones(H), "perfect count, 1 unit, P/B only")
R["positive_hands_pct"] = {"any": 100 * (best3v > 0).mean(), "player": 100 * (ev[:, 0] > 0).mean(),
                           "banker": 100 * (ev[:, 1] > 0).mean(), "tie": 100 * (ev[:, 2] > 0).mean()}
R["max_ev_seen_pct"] = {SIDES[k]: 100 * float(ev[:, k].max()) for k in range(3)}
pos = best3v > 0
R["positive_hands_by_cards_left"] = {
    f"<= {c}": 100 * float((pos & (remaining <= c)).sum() / max(1, pos.sum())) for c in (30, 52, 104, 208)}
R["shoes_with_any_positive_bet_pct"] = 100 * float((per_shoe(pos.astype(float)) > 0).mean())

# ---------------------------------------------------------------- (b) Kelly sizing, $1,000 bankroll
pt = (ev[:, 2] + 1) / 9
ppb = 1 - pt
pp = (ppb + ev[:, 0]) / 2
pb = ppb - pp
f_kelly = np.stack([(pp - pb) / ppb,               # Player: even money
                    ev[:, 1] / (0.95 * ppb),       # Banker: 0.95 to 1
                    ev[:, 2] / 8.0], axis=1)       # Tie: 8 to 1
fk = f_kelly[np.arange(H), best3]
stake_k = np.floor(np.maximum(fk, 0) * BANKROLL)
side_k = np.where((best3v > 0) & (stake_k >= TABLE_MIN), best3, -1)
R["kelly_1000_skip_below_min"], _ = evaluate(side_k, stake_k, "Kelly $ on fixed $1,000 bankroll; skip if < $5")
stake_k5 = np.maximum(stake_k, TABLE_MIN)
R["kelly_1000_min5"], _ = evaluate(side_all, stake_k5, "Kelly $ on fixed $1,000 bankroll, at least $5 when EV>0")
# a big flat bet whenever the edge is positive (scale reference)
R["flat_100_when_positive"], _ = evaluate(side_all, np.full(H, 100.0), "$100 flat when EV>0")

# ---------------------------------------------------------------- (c) linear point count
rng = np.random.default_rng(7)
train = shoe < nshoes // 2
test = ~train
N = remaining.astype(float)
p0 = full / full.sum()
dens = (full[None, :] - seen) / N[:, None] - p0[None, :]   # remaining-density deviation


def fit_tags(y, mask):
    """OLS of EV on remaining-density deviations -> balanced per-card tags for SEEN cards."""
    idx = np.flatnonzero(mask)
    if len(idx) > 600_000:
        idx = rng.choice(idx, 600_000, replace=False)
    X = np.column_stack([np.ones(len(idx)), dens[idx]])
    beta, *_ = np.linalg.lstsq(X, y[idx], rcond=None)
    b = beta[1:]
    pred = X @ beta
    r2 = 1 - ((y[idx] - pred) ** 2).sum() / ((y[idx] - y[idx].mean()) ** 2).sum()
    # EV ~ a + sum_v b_v dens_v = a - sum_v (b_v - bbar) seen_v / N  =>  tag(seen v) = -(b_v - bbar)
    bbar = (b * p0).sum()
    raw = -(b - bbar)
    return raw, float(r2)


CARDS_SEEN = seen.sum(axis=1).astype(float)


def count_tc(tags):
    """True count = (running count - pivot drift) / decks remaining.

    For a balanced count (sum of tags over a full shoe = 0) the drift term is zero and this is the
    usual running count / decks left. For an unbalanced rounding the drift m * cards_seen is taken off
    (a human does this from the discard tray, like a key-count adjustment)."""
    m = float((np.asarray(tags) * p0).sum())
    rc = seen @ tags - m * CARDS_SEEN
    return rc / (N / 52.0)


count = {}
for k, name in ((1, "Banker"), (0, "Player"), (2, "Tie")):
    raw, r2_full = fit_tags(ev[:, k], train)
    info = {"raw_tags_by_value_0to9": raw.tolist(), "r2_linear_density_model": r2_full, "levels": {}}
    for level in (1, 2, 3, 4):
        tags = np.round(raw / np.abs(raw).max() * level)
        tc = count_tc(tags)
        # calibrate EV ~ a + c*TC on training shoes
        A = np.column_stack([np.ones(train.sum()), tc[train]])
        coef, *_ = np.linalg.lstsq(A, ev[train, k], rcond=None)
        corr = float(np.corrcoef(tc[test], ev[test, k])[0, 1])
        info["levels"][level] = {"tags_by_value_0to9": tags.astype(int).tolist(),
                                 "balanced": bool(abs((tags * full).sum()) < 1e-9),
                                 "calib_intercept": float(coef[0]), "calib_slope": float(coef[1]),
                                 "corr_with_exact_ev_test": corr}
    count[name] = info
R["count_fit"] = count


def best_threshold(score, k, mask, grid):
    """Pick the threshold on `score` maximising the exact EV taken on the training shoes."""
    best = (-1e18, None)
    for th in grid:
        tot = ev[mask & (score >= th), k].sum()
        if tot > best[0]:
            best = (tot, th)
    return best[1]


TC_CACHE = {}


def count_strategy(level, include_tie, how):
    """Bet Banker if TC_B >= thB, Player if TC_P >= thP, (optionally) Tie if TC_T >= thT; if several
    trigger, take the one with the largest calibrated EV.
    how = "zero":  threshold where the training calibration a + c*TC crosses zero;
    how = "tuned": threshold maximising the exact EV collected on the training shoes."""
    tcs, ths = {}, {}
    for k, name in ((1, "Banker"), (0, "Player"), (2, "Tie")):
        lv = count[name]["levels"][level]
        if (name, level) not in TC_CACHE:
            TC_CACHE[(name, level)] = count_tc(np.array(lv["tags_by_value_0to9"], float))
        tcs[k] = TC_CACHE[(name, level)]
        if how == "zero":
            ths[k] = -lv["calib_intercept"] / lv["calib_slope"]
        else:
            q = np.unique(np.quantile(tcs[k][train], 1 - np.geomspace(0.1, 1e-6, 400)))
            ths[k] = best_threshold(tcs[k], k, train, q)
    side = np.full(H, -1)
    # among the triggered bets choose the one with the largest calibrated EV
    pred = np.full((H, 3), -np.inf)
    for k, name in ((1, "Banker"), (0, "Player"), (2, "Tie")):
        if k == 2 and not include_tie:
            continue
        lv = count[name]["levels"][level]
        trig = tcs[k] >= ths[k]
        pred[trig, k] = lv["calib_intercept"] + lv["calib_slope"] * tcs[k][trig]
    any_trig = np.isfinite(pred).any(axis=1)
    side[any_trig] = pred[any_trig].argmax(axis=1)
    return side, {SIDES[k]: float(v) for k, v in ths.items() if include_tie or k != 2}


def restrict(side, mask):
    return np.where(mask, side, -1)


R["count_strategies"] = {}
test_shoes = np.arange(nshoes) >= nshoes // 2
perf_pb_test = per_shoe(np.where(restrict(side_pb, test) >= 0, best2v, 0.0))[test_shoes]
perf_all_test = per_shoe(np.where(restrict(side_all, test) >= 0, best3v, 0.0))[test_shoes]
R["perfect_on_test_half"] = {"pb_only_ev_per_shoe": mean_se(perf_pb_test),
                             "all_bets_ev_per_shoe": mean_se(perf_all_test)}
for level, include_tie, how in [(lv, t, h) for lv in (1, 2, 3, 4) for t in (False, True)
                                for h in ("zero", "tuned")]:
    if True:
        side_c, ths = count_strategy(level, include_tie, how)
        side_c = restrict(side_c, test)
        evh = np.where(side_c >= 0, ev[np.arange(H), np.maximum(side_c, 0)], 0.0)
        realh = np.where(side_c >= 0, PAY[np.maximum(side_c, 0), outcome], 0.0)
        e = per_shoe(evh)[test_shoes]
        r = per_shoe(realh)[test_shoes]
        ref = perf_all_test if include_tie else perf_pb_test
        diff = e - ref
        key = f"level{level}_{'pbt' if include_tie else 'pb'}_{how}"
        R["count_strategies"][key] = {
            "thresholds_true_count": ths,
            "bets_per_shoe": float((side_c >= 0).sum() / test_shoes.sum()),
            "ev_per_shoe": mean_se(e), "realised_per_shoe": mean_se(r),
            "perfect_ev_per_shoe_same_shoes": mean_se(ref),
            "count_minus_perfect": mean_se(diff),
            "share_of_perfect_pct": 100 * float(e.mean() / ref.mean()) if ref.mean() else None,
        }

(HERE / "data" / "route1.json").write_text(json.dumps(R, indent=2))
print(json.dumps({k: R[k] for k in ("shoes", "hands", "hands_per_shoe", "positive_hands_pct",
                                    "max_ev_seen_pct", "positive_hands_by_cards_left",
                                    "shoes_with_any_positive_bet_pct")}, indent=1))
for k in ("baseline_always_banker", "perfect_flat_all_bets", "perfect_flat_pb_only", "kelly_1000_skip_below_min",
          "kelly_1000_min5", "flat_100_when_positive"):
    o = R[k]
    print(f"{k}: bets/shoe {o['bets_per_shoe']:.3f}  EV/shoe {o['ev_per_shoe']:+.5f} ± {o['ev_per_shoe_se']:.5f} "
          f"(z={o['z_ev']:.1f})  real {o['realised_per_shoe']:+.4f} ± {o['realised_per_shoe_se']:.4f}  "
          f"edge {o.get('avg_edge_when_betting_pct', 0):.3f}%  per hr {o['ev_per_hour']:+.5f}  "
          f"by side {o['by_side_bets_per_shoe']}")
for k in ("Banker", "Player", "Tie"):
    c = R["count_fit"][k]
    print(k, "R2", round(c["r2_linear_density_model"], 3), "raw", np.round(c["raw_tags_by_value_0to9"], 5))
    for lv, v in c["levels"].items():
        print("   L", lv, v["tags_by_value_0to9"], "corr", round(v["corr_with_exact_ev_test"], 3))
print(json.dumps(R["calibration_realised_minus_ev"], indent=0))
print("perfect test", R["perfect_on_test_half"])
for k, v in R["count_strategies"].items():
    print(k, v["bets_per_shoe"], v["ev_per_shoe"], v["count_minus_perfect"], v["share_of_perfect_pct"],
          v["thresholds_true_count"])
