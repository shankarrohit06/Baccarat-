"""Merge the route 1 / route 2 outputs into research/results.json (headline numbers with SEs)."""

import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from baccarat_ev import evs, full_shoe  # noqa: E402

r1 = json.loads((HERE / "data" / "route1.json").read_text())
r2 = json.loads((HERE / "data" / "route2.json").read_text())
cc = json.loads((HERE / "data" / "route2_crosscheck.json").read_text())
UNIT = 5.0
hph = r1["hands_per_hour"]
shoes_per_hour = hph / r1["hands_per_shoe"]
hours_per_shoe = 1 / shoes_per_hour


def ms(m, s, scale=1.0, nd=6):
    return {"mean": round(m * scale, nd), "se": round(s * scale, nd), "z": round(m / s, 1) if s else None}


def strat(o, dollars_per_unit):
    """dollars_per_unit = UNIT for unit-staked strategies, 1 for strategies already in dollars."""
    sd_shoe = o["realised_per_shoe_se"] * math.sqrt(r1["shoes"])
    shoes_needed = (3 * sd_shoe / o["ev_per_shoe"]) ** 2 if o["ev_per_shoe"] > 0 else None
    return {
        "bets_per_shoe": round(o["bets_per_shoe"], 4),
        "share_of_hands_bet_pct": round(o["share_of_hands_bet_pct"], 4),
        "avg_edge_when_betting_pct": ms(o["avg_edge_when_betting_pct"], o["avg_edge_when_betting_pct_se"], nd=4),
        "ev_per_shoe_dollars": ms(o["ev_per_shoe"], o["ev_per_shoe_se"], dollars_per_unit, 5),
        "ev_per_hour_dollars": ms(o["ev_per_hour"], o["ev_per_hour_se"], dollars_per_unit, 5),
        "realised_per_shoe_dollars": ms(o["realised_per_shoe"], o["realised_per_shoe_se"], dollars_per_unit, 5),
        "mean_stake_dollars": round(o["mean_stake"] * dollars_per_unit, 2),
        "max_stake_dollars": round(o["max_stake"] * dollars_per_unit, 2),
        "shoes_needed_to_show_profit_at_3se": round(shoes_needed) if shoes_needed else None,
        "hours_needed_to_show_profit_at_3se": round(shoes_needed * hours_per_shoe) if shoes_needed else None,
    }


e = evs(full_shoe(8))
best_count = max(((k, v) for k, v in r1["count_strategies"].items() if k.endswith("_pb_tuned")),
                 key=lambda kv: kv[1]["ev_per_shoe"][0])
balanced = r1["count_strategies"]["level2_pb_tuned"]
stop, nostop = r2["stop_next_win_after_26"], r2["no_stop"]

results = {
    "assumptions": {"decks": 8, "banker_pays": 0.95, "tie_pays": 8, "reshuffle_at_cards_left": 14,
                    "burn": "first card exposed, that many (tens: 10) burned face down; counter sees only exposed cards",
                    "hands_per_hour": hph, "unit_dollars": UNIT, "bankroll": 1000},
    "ev_calculator_check_full_8_deck_shoe_pct": {"player": round(100 * e[0], 4), "banker": round(100 * e[1], 4),
                                                 "tie": round(100 * e[2], 4)},
    "route1_card_counting": {
        "shoes": r1["shoes"], "hands": r1["hands"], "hands_per_shoe": round(r1["hands_per_shoe"], 2),
        "positive_ev_hands_pct": {k: round(v, 4) for k, v in r1["positive_hands_pct"].items()},
        "shoes_with_any_positive_bet_pct": round(r1["shoes_with_any_positive_bet_pct"], 2),
        "positive_hands_within_last_N_cards_pct": {k: round(v, 2) for k, v in r1["positive_hands_by_cards_left"].items()},
        "max_ev_seen_pct": {k: round(v, 2) for k, v in r1["max_ev_seen_pct"].items()},
        "calibration_realised_minus_ev": r1["calibration_realised_minus_ev"],
        "baseline_flat_5_on_banker_every_hand": strat(r1["baseline_always_banker"], UNIT),
        "perfect_info_flat_5_player_banker_tie": strat(r1["perfect_flat_all_bets"], UNIT),
        "perfect_info_flat_5_player_banker_only": strat(r1["perfect_flat_pb_only"], UNIT),
        "perfect_info_kelly_1000_bankroll_min_5": strat(r1["kelly_1000_min5"], 1.0),
        "perfect_info_kelly_1000_bankroll_skip_below_5": strat(r1["kelly_1000_skip_below_min"], 1.0),
        "perfect_info_flat_100_when_positive": strat(r1["flat_100_when_positive"], 1.0),
        "linear_count": {
            "note": "fit on shoes 0-29,999, evaluated on shoes 30,000-59,999; EV per shoe in units (x5 for dollars)",
            "r2_exact_ev_vs_linear_density_model": {k: round(v["r2_linear_density_model"], 3)
                                                    for k, v in r1["count_fit"].items()},
            "banker_tags_level2_balanced_by_value_0to9": r1["count_fit"]["Banker"]["levels"]["2"]["tags_by_value_0to9"],
            "player_tags_level2_balanced_by_value_0to9": r1["count_fit"]["Player"]["levels"]["2"]["tags_by_value_0to9"],
            "perfect_pb_only_ev_per_shoe_units_test": ms(*r1["perfect_on_test_half"]["pb_only_ev_per_shoe"]),
            "perfect_all_ev_per_shoe_units_test": ms(*r1["perfect_on_test_half"]["all_bets_ev_per_shoe"]),
            "level2_balanced_count_pb": {
                "thresholds_true_count": balanced["thresholds_true_count"],
                "bets_per_shoe": balanced["bets_per_shoe"],
                "ev_per_shoe_units": ms(*balanced["ev_per_shoe"]),
                "share_of_perfect_pct": round(balanced["share_of_perfect_pct"], 1)},
            "best_count_pb": {"name": best_count[0], "ev_per_shoe_units": ms(*best_count[1]["ev_per_shoe"]),
                              "share_of_perfect_pct": round(best_count[1]["share_of_perfect_pct"], 1)},
            "all_variants": r1["count_strategies"],
        },
    },
    "route2_rebates": {
        "stop_first_win_after_26": {
            "sessions": stop["sessions"],
            "final_mean_dollars": ms(stop["final_mean"], stop["final_mean_se"], nd=3),
            "expected_loss_model_dollars": ms(-cc["expected_loss_per_session_model"],
                                              cc["expected_loss_per_session_model_se"], nd=4),
            "wagered_mean_dollars": ms(stop["wagered_mean"], stop["wagered_mean_se"], nd=2),
            "hands_mean": round(stop["hands_mean"], 2),
            "ahead_pct": round(stop["ahead_pct"], 2), "behind_pct": round(stop["behind_pct"], 2),
            "avg_loss_when_behind_dollars": round(stop["loss_given_behind_mean"], 2),
            "expected_net_loss_per_session_dollars": ms(stop["expected_loss_per_session"],
                                                        stop["expected_loss_per_session_se"], nd=3),
            "player_share_of_wagered_pct": round(cc["player_share_of_wagered_pct"], 2),
            "breakeven_loss_rebate_pct": ms(stop["breakeven_loss_rebate_pct"], stop["breakeven_loss_rebate_pct_se"], nd=3),
            "breakeven_loss_rebate_pct_low_noise": ms(cc["breakeven_loss_rebate_pct_model"],
                                                      cc["breakeven_loss_rebate_pct_model_se"], nd=3),
            "breakeven_turnover_rebate_pct": ms(stop["breakeven_turnover_rebate_pct"],
                                                stop["breakeven_turnover_rebate_pct_se"], nd=4),
            "breakeven_turnover_rebate_pct_low_noise": ms(cc["breakeven_turnover_rebate_pct_model"],
                                                          cc["breakeven_turnover_rebate_pct_model_se"], nd=5),
            "per_hour_dollars": ms(stop["loss_per_hour_at_70_hands"], stop["loss_per_hour_at_70_hands_se"], nd=3),
            "breakeven_loss_rebate_pct_if_paid_on_net_loss_over_k_sessions": {
                k: {"mean": round(v["pct"], 2), "se": round(v["se"], 2),
                    "periods_with_net_loss_pct": round(v["periods_with_net_loss_pct"], 1)}
                for k, v in cc["breakeven_loss_rebate_by_sessions_per_period"].items()},
            "avg_with_loss_rebate": stop["avg_with_loss_rebate"],
            "avg_with_turnover_rebate": stop["avg_with_turnover_rebate"],
        },
        "no_stop": {
            "sessions": nostop["sessions"],
            "note": ("sessions end broke or at the simulator's 100,000-hand cap; 0.47% reached the cap far ahead, "
                     "which is what pulls the mean above -$1,000"),
            "final_mean_dollars": ms(nostop["final_mean"], nostop["final_mean_se"], nd=2),
            "wagered_mean_dollars": ms(nostop["wagered_mean"], nostop["wagered_mean_se"], nd=1),
            "hands_mean": round(nostop["hands_mean"], 1), "hands_median": nostop["hands_median"],
            "busted_pct": nostop["summarize_per_chunk"][0].get("busted_pct"),
            "ahead_pct": round(nostop["ahead_pct"], 2),
            "breakeven_loss_rebate_pct": ms(nostop["breakeven_loss_rebate_pct"], nostop["breakeven_loss_rebate_pct_se"], nd=2),
            "breakeven_turnover_rebate_pct": ms(nostop["breakeven_turnover_rebate_pct"],
                                                nostop["breakeven_turnover_rebate_pct_se"], nd=4),
            "per_hour_dollars": ms(nostop["loss_per_hour_at_70_hands"], nostop["loss_per_hour_at_70_hands_se"], nd=3),
            "avg_with_turnover_rebate": nostop["avg_with_turnover_rebate"],
        },
    },
    "runtime_seconds": {"route1_deal_and_exact_ev_60000_shoes_2_workers": round(r1["generation_seconds"], 1),
                        "route1_analysis_1_process": 136,
                        "route2_run_study_2_workers": round(r2["seconds"], 1),
                        "route2_crosscheck_2_workers": 31},
}
(HERE / "results.json").write_text(json.dumps(results, indent=2))
print(json.dumps({k: v for k, v in results.items() if k != "route1_card_counting"}, indent=1)[:4000])
rc = results["route1_card_counting"]
for k in ("baseline_flat_5_on_banker_every_hand", "perfect_info_flat_5_player_banker_tie",
          "perfect_info_flat_5_player_banker_only", "perfect_info_kelly_1000_bankroll_min_5",
          "perfect_info_kelly_1000_bankroll_skip_below_5", "perfect_info_flat_100_when_positive"):
    print(k, json.dumps(rc[k]))
lc = rc["linear_count"]
print(json.dumps({k: v for k, v in lc.items() if k != "all_variants"}, indent=1))
