"""Run experiments E1-E6 and write results/analysis.json incrementally.
Usage: PYTHONPATH=. python experiments/run_analysis.py [E1 E3 E4 E5 E2 E6]"""
import json, math, os, statistics, sys, time, datetime
from baccarat.simulate import Settings, run_study, summarize, _pct
from baccarat.stops import scan, stop_grid, evaluate_rules
from baccarat.strategies import get, all_strategies

OUT = "results/analysis.json"
W = 4
ALT = get("alt-martingale")
T0 = time.time()

def log(*a):
    print(f"[{time.time()-T0:7.0f}s]", *a, flush=True)

def rnd(x):
    if isinstance(x, float): return round(x, 4)
    if isinstance(x, dict): return {k: rnd(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)): return [rnd(v) for v in x]
    return x

def load():
    return json.load(open(OUT)) if os.path.exists(OUT) else {}

def save(key, val):
    d = load(); d[key] = rnd(val); d["generated"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    os.makedirs("results", exist_ok=True)
    tmp = OUT + ".tmp"; json.dump(d, open(tmp, "w"), indent=1); os.replace(tmp, OUT)

def prog(name):
    last = [0]
    def f(done, total):
        if done - last[0] >= total / 5 or done == total:
            last[0] = done; log(f"  {name}: {done}/{total}")
    return f

def metrics(study):
    """Same metric names as evaluate_rules rows, from a real run_study."""
    s = summarize(study); st = study.settings; n = len(study.sessions)
    fin = [r.final - st.bankroll for r in study.sessions]
    mean = statistics.fmean(fin); se = statistics.stdev(fin) / math.sqrt(n)
    wag = s["wagered_mean"]
    return {"ahead_pct": s["ahead_pct"], "broke_pct": s["busted_pct"], "avg_result": mean, "se_result": se,
            "avg_hands": s["hands_mean"], "avg_wagered": wag,
            "result_per_100_wagered": 100 * mean / wag if wag else 0.0,
            "end_reasons": s["end_reasons"], "sessions": n}

def rule_row(r):
    return {k: r[k] for k in ("ahead_pct", "broke_pct", "avg_result", "se_result", "avg_hands", "avg_wagered",
                              "result_per_100_wagered", "end_reasons", "sessions")}

def zflag(row):
    se = row["se_result"]
    row["z"] = row["avg_result"] / se if se else 0.0
    return row

def best_of():
    lv = load()["stop_scan"]["levels"]
    b = lv[-1]
    return b["best_n"], b["style"]

# ---------------------------------------------------------------------------
def e1():
    levels = [{"sessions": 5000, "seed": 1, "best_n": 26, "style": "next-win", "ahead_pct": 92.2,
               "plateau": [16, 36], "note": "earlier scan, supplied"}]
    save("stop_scan", {"levels": levels})
    for N, S in ((100_000, 21), (1_000_000, 11)):
        log(f"E1 scan {N} seed {S}")
        r = scan(ALT, {}, Settings(max_hands=600), sessions=N, seed=S, grid=stop_grid(500), workers=W, progress=prog("scan"))
        b = r["best"]
        levels.append({"sessions": N, "seed": S, "best_n": b["n"], "style": b["style"], "ahead_pct": b["ahead_pct"],
                       "plateau": r["plateau"], "broke_pct": b["broke_pct"], "avg": b["avg"], "hands": b["hands"],
                       "max_hands": 600})
        d = {"levels": levels}
        if N == 1_000_000:
            c = r["curves"]
            d["curve"] = {"sessions": N, "seed": S, "n": r["grid"], "ahead_next_win": c["next-win"]["ahead_pct"],
                          "ahead_exact": c["exact"]["ahead_pct"], "avg_next_win": c["next-win"]["avg"],
                          "broke_next_win": c["next-win"]["broke_pct"], "avg_exact": c["exact"]["avg"],
                          "broke_exact": c["exact"]["broke_pct"], "hands_next_win": c["next-win"]["hands"]}
        save("stop_scan", d)
        log("  best", b, "plateau", r["plateau"])

def e3():
    n, st = best_of(); log("E3", n, st)
    study = run_study(ALT, {}, Settings(stop_after=n, stop_style=st), sessions=1_000_000, seed=12, sample_paths=0,
                      workers=W, progress=prog("E3"))
    m = metrics(study); s = summarize(study)
    row = {"sessions": 1_000_000, "seed": 12, "stop_after": n, "stop_style": st, **m,
           "win_mean": s["win_mean"], "loss_mean": s["loss_mean"], "max_hands": 100000}
    save("validation", zflag(row)); log("  ", row)

def label_rule(r, n, st):
    parts = []
    if r.get("stop_after"):
        parts.append("stop at the first win after hand %d" % r["stop_after"] if r.get("stop_style", "next-win") == "next-win"
                     else "stop right after hand %d" % r["stop_after"])
    if r.get("win_target"): parts.append("as soon as you are $%d ahead" % r["win_target"])
    if r.get("loss_limit"): parts.append("as soon as you are $%d down" % r["loss_limit"])
    if r.get("loss_streak_stop"): parts.append("after %d losing bets in a row" % r["loss_streak_stop"])
    if not parts: return "No rule"
    s = parts[0]
    if len(parts) > 1: s += ", or " + ", or ".join(parts[1:])
    s = s[0].upper() + s[1:]
    if not r.get("stop_after"):
        s += " (no hand stop; otherwise play until broke or the 600-hand cap)"
    return s

def e4():
    n, st = best_of(); B = {"stop_after": n, "stop_style": st}; log("E4", B)
    rules = [("baseline", B)]
    rules += [("loss_streak", {**B, "loss_streak_stop": k}) for k in range(3, 10)]
    rules += [("loss_limit", {**B, "loss_limit": x}) for x in (50, 100, 200, 300, 500)]
    rules += [("win_target", {"win_target": t}) for t in (10, 25, 50, 100, 200)]
    rules += [("no_hand_stop", {"loss_streak_stop": k}) for k in (4, 6, 8)]
    rules += [("no_hand_stop", {"loss_streak_stop": 6, "win_target": 50})]
    res = evaluate_rules(ALT, {}, Settings(max_hands=600), [r for _, r in rules], sessions=1_000_000, seed=13,
                         workers=W, progress=prog("E4"))
    rows = []
    for (g, r), o in zip(rules, res):
        row = {"group": g, "label": label_rule(r, n, st), "rule": r, **rule_row(o)}
        row["cap_pct"] = 100 * o["end_reasons"].get("max_hands", 0) / o["sessions"]
        rows.append(zflag(row))
    save("stop_loss", {"sessions": 1_000_000, "seed": 13, "max_hands": 600, "rules": rows})
    for r in rows: log("  ", r["label"], round(r["ahead_pct"], 2), round(r["avg_result"], 3), round(r["z"], 1))

def e5():
    n, st = best_of(); log("E5")
    rows = []
    for k in (3, 4, 5, 6, 7, 8, None):
        log(" max_doubles", k)
        study = run_study(ALT, {"max_doubles": k}, Settings(stop_after=n, stop_style=st), sessions=1_000_000, seed=14,
                          sample_paths=0, workers=W, progress=prog("E5"))
        row = {"max_doubles": k, "label": "No cap on doubling" if k is None else
               f"Give up after {k} Banker losses in a row (largest bet ${5 * 2 ** k})", **metrics(study)}
        rows.append(zflag(row))
        save("max_doubles", {"sessions": 1_000_000, "seed": 14, "stop_after": n, "stop_style": st, "rows": rows})

def e2():
    log("E2")
    study = run_study(ALT, {}, Settings(), sessions=100_000, seed=31, sample_paths=0, workers=W, progress=prog("E2"))
    rs = study.sessions; bh = [r.hands for r in rs if r.busted]
    m = metrics(study)
    d = {"sessions": len(rs), "seed": 31, "busted_pct": 100 * len(bh) / len(rs),
         "busted_hands_median": statistics.median(bh) if bh else None,
         "busted_hands_mean": statistics.fmean(bh) if bh else None,
         "busted_hands_p10": _pct(bh, .1), "busted_hands_p90": _pct(bh, .9),
         "ahead_pct": m["ahead_pct"], "avg_result": m["avg_result"], "se_result": m["se_result"],
         "end_reasons": m["end_reasons"], "avg_hands": m["avg_hands"], "avg_wagered": m["avg_wagered"],
         "result_per_100_wagered": m["result_per_100_wagered"], "max_hands": 100000}
    save("no_stop", zflag(d)); log("  ", d)

def e6():
    rows = []; N = 200_000
    for key, cls in sorted(all_strategies().items()):
        log("E6", key)
        r = scan(cls, {}, Settings(max_hands=600), sessions=N, seed=41, grid=stop_grid(500), workers=W)
        b = r["best"]
        study = run_study(cls, {}, Settings(max_hands=600, stop_after=b["n"], stop_style=b["style"]), sessions=N,
                          seed=42, sample_paths=0, workers=W)
        row = {"key": key, "title": cls.title, "stop_after": b["n"], "stop_style": b["style"],
               "scan_ahead_pct": b["ahead_pct"], "scan_avg_result": b["avg"], "plateau": r["plateau"],
               "max_hands": 600, **metrics(study)}
        row["cap_pct"] = 100 * row["end_reasons"].get("max_hands", 0) / N
        rows.append(zflag(row))
        save("variants", {"sessions": N, "seeds": {"scan": 41, "check": 42}, "max_hands": 600, "rows": rows})
        log("  ", key, b["n"], b["style"], round(b["ahead_pct"], 2), "->", round(row["ahead_pct"], 2),
            "avg", round(row["avg_result"], 3), "z", round(row["z"], 1))

if __name__ == "__main__":
    steps = sys.argv[1:] or ["E1", "E3", "E4", "E5", "E2", "E6"]
    for s in steps:
        {"E1": e1, "E2": e2, "E3": e3, "E4": e4, "E5": e5, "E6": e6}[s]()
    log("done")
