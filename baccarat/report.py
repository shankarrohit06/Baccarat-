"""Turn a Study into a terminal summary and a self-contained HTML report."""

from __future__ import annotations

import dataclasses
import inspect
import json
import math
from datetime import datetime, timezone
from pathlib import Path

from .game import SIDE_NAMES
from .simulate import END_REASONS, Session, Study, _pct, summarize
from .stops import style_text

TEMPLATE = Path(__file__).with_name("report_template.html")
HANDS_PER_HOUR = 70   # about what a live baccarat table deals


def money(v: float, sign: bool = False) -> str:
    s = "-" if v < 0 else ("+" if sign and v > 0 else "")
    v = abs(v)
    body = f"{v:,.2f}" if v < 100 and v != int(v) else f"{v:,.0f}"
    return f"{s}${body}"


def score(r: dict) -> str:
    """Hand totals with the winner's first, e.g. 'Banker 7-2'."""
    hi, lo = (r["b"], r["p"]) if r["outcome"] == "B" else (r["p"], r["b"])
    return f"{hi}-{lo}"


def _thin(points: list, limit: int) -> list:
    """Keep the shape of a long path: per bucket keep its lowest and highest point, plus the last."""
    if len(points) <= limit:
        return points
    size = math.ceil(len(points) / (limit / 2))
    out = []
    for i in range(0, len(points), size):
        chunk = points[i:i + size]
        lo, hi = min(chunk, key=lambda p: p[1]), max(chunk, key=lambda p: p[1])
        out.extend(sorted({id(lo): lo, id(hi): hi}.values(), key=lambda p: p[0]))
    if out[-1] is not points[-1]:
        out.append(points[-1])
    return out


def _nice(v: float) -> float:
    if v <= 0:
        return 1
    mag = 10 ** math.floor(math.log10(v))
    for m in (1, 2, 2.5, 5, 10):
        if v <= m * mag:
            return m * mag
    return 10 * mag


def _ceil_nice(v: float, parts: int = 5) -> float:
    """Round v up to a whole number of nice steps (about `parts` of them)."""
    step = _nice(v / parts)
    return max(step, math.ceil(v / step) * step)


def rule_texts(s) -> list[str]:
    """The active walk-away rules in plain English, one sentence each."""
    out = []
    if s.stop_after:
        out.append(style_text(s.stop_style, s.stop_after))
    if s.loss_streak_stop:
        k = s.loss_streak_stop
        out.append("walk away after a losing bet" if k == 1 else
                   f"walk away after {k} losing bets in a row (a tie neither counts nor breaks the run)")
    if s.loss_limit is not None:
        out.append(f"walk away as soon as you are down {money(s.loss_limit)} "
                   f"(bankroll {money(s.bankroll - s.loss_limit)} or less)")
    if s.win_target is not None:
        out.append(f"walk away as soon as you are up {money(s.win_target)} "
                   f"(bankroll {money(s.bankroll + s.win_target)} or more)")
    return [t[:1].upper() + t[1:] for t in out]


def stop_text(s) -> str:
    return "; ".join(t[:1].lower() + t[1:] for t in rule_texts(s))


def headline(study: Study, stats: dict) -> str:
    n, s = stats["sessions"], study.settings
    start = s.bankroll
    broke = stats["busted_pct"]
    if s.has_walk_away_rules:
        only_stop = s.stop_after and not (s.loss_streak_stop or s.loss_limit is not None or s.win_target is not None)
        if only_stop:
            how = (f"Stopping at the first win after hand {s.stop_after:,}" if s.stop_style == "next-win"
                   else f"Stopping right after hand {s.stop_after:,}")
            lead = f"{how} sent {stats['ahead_pct']:.1f}% of sessions home ahead"
        else:
            lead = f"With the walk-away rules in place, {stats['ahead_pct']:.1f}% of sessions went home ahead"
        if stats["final_mean"] < 0:
            return f"{lead}, but the average session still lost {money(-stats['final_mean'])}"
        return f"{lead}, and the average session made {money(stats['final_mean'])}"
    lead = (f"Every one of {n:,} bankrolls went broke" if stats["busted"] == n
            else f"{broke:.1f}% of {money(start)} bankrolls went broke")
    if broke < 50:
        return (f"Only {broke:.1f}% of {money(start)} bankrolls went broke; "
                f"the median session ended at {money(stats['final_median'], True)}")
    reached = [(int(t), p) for t, p in stats["ever_up"].items() if p >= 20]
    if reached:
        t, p = max(reached)
        what = "had doubled" if t >= start else f"were up {money(t)}"
        return f"{lead}, even though {p:.0f}% {what} at some point"
    return f"{lead}; the median one lasted {stats['hands_median']:,.0f} hands"


def _ending(sess: Session, start: float) -> dict:
    """The last hands of a session, marking the losing run that ended it."""
    log = sess.log or []
    k = len(log)
    while k > 0 and log[k - 1]["net"] <= 0:      # ties don't break a losing run
        k -= 1
    fatal_from = log[k]["hand"] if k < len(log) and sess.busted else None
    return {"index": sess.index, "hands": sess.hands, "end_reason": sess.end_reason, "busted": sess.busted,
            "peak": round(sess.peak - start, 2), "peak_hand": sess.peak_hand,
            "final": round(sess.final - start, 2), "fatal_from": fatal_from,
            "tail": log[max(0, min(k - 3, len(log) - 12)):][-16:]}


def _bins(values: list[float], lo: float, hi: float, parts: int = 14, overflow: bool = False) -> list[dict]:
    width = _nice(max(hi - lo, 1) / parts)
    first = math.floor(lo / width) * width
    count = max(1, math.ceil((hi - first) / width))
    bins = [{"lo": first + width * i, "hi": first + width * (i + 1), "n": 0} for i in range(count)]
    for v in values:
        i = int((v - first) // width)
        if i >= count:
            if overflow:
                continue
            i = count - 1
        bins[max(i, 0)]["n"] += 1
    if overflow:
        top = first + width * count
        bins.append({"lo": top, "hi": None, "n": sum(v >= top for v in values)})
    return bins


def _round(x):
    if isinstance(x, float):
        return round(x, 2)
    if isinstance(x, list):
        return [_round(v) for v in x]
    if isinstance(x, dict):
        return {k: _round(v) for k, v in x.items()}
    return x


def build_payload(study: Study, command: str = "", scan: dict | None = None) -> dict:
    stats = summarize(study)
    s, start, f = study.settings, study.settings.bankroll, study.featured
    cls = study.strategy_cls
    params = {k: p.default for k, p in inspect.signature(cls.__init__).parameters.items()
              if k != "self" and p.default is not inspect.Parameter.empty}
    params.update(study.params)

    log = f.log or []
    detail = len(log) <= 4000
    if detail:
        pts = [[0, 0, None, 0, None, 0]] + [
            [r["hand"], round(r["bankroll"] - start, 2), r["side"], r["bet"], r["outcome"], r["net"]]
            for r in log]
    else:
        pts = _thin([[0, 0]] + [[r["hand"], round(r["bankroll"] - start, 2)] for r in log], 2500)

    # Chart windows: keep the featured session and most samples in frame.
    sample_hands = [r.hands for r in study.samples] or [f.hands]
    sample_peaks = [r.peak - start for r in study.samples] or [0]
    xmax = _ceil_nice(max(f.hands, _pct(sample_hands, 0.7)) * 1.02)
    ymax = _ceil_nice(max(f.peak - start, _pct(sample_peaks, 0.7), start * 0.1) * 1.1)
    samples = [_thin([[i, round(v - start, 2)] for i, v in enumerate(r.path)], 400)
               for r in study.samples if r.index != f.index]

    # Share of sessions not yet broke after h hands.
    n = len(study.sessions)
    sx = _ceil_nice(_pct([r.hands for r in study.sessions], 0.9))
    broke_at = sorted(r.hands for r in study.sessions if r.busted)
    survival, j = [], 0
    for i in range(121):
        h = sx * i / 120
        while j < len(broke_at) and broke_at[j] <= h:
            j += 1
        survival.append([round(h, 1), round(100 * (n - j) / n, 2)])

    if s.has_walk_away_rules:
        finals = [r.final - start for r in study.sessions]
        hist = {"kind": "final", "bins": _bins(finals, min(finals), max(finals))}
    else:
        peaks = [r.peak - start for r in study.sessions]
        hist = {"kind": "peak", "bins": _bins(peaks, 0, _pct(peaks, 0.8), 12, overflow=True)}

    table = study.example_loss if s.has_walk_away_rules and study.example_loss else f
    title = (f"{cls.title} stopping point" if s.stop_after else
             f"{cls.title} with walk-away rules" if s.has_walk_away_rules else f"{cls.title} simulation")
    return {
        "title": title,
        "headline": headline(study, stats),
        "strategy": {"key": cls.key, "title": cls.title, "rules": cls.rules, "params": params},
        "settings": dataclasses.asdict(s),
        "stop_text": stop_text(s),
        "rule_texts": rule_texts(s),
        "has_rules": s.has_walk_away_rules,
        "seed": study.seed,
        "command": command,
        "hands_per_hour": HANDS_PER_HOUR,
        "stats": stats,
        "end_reasons": {k: {"n": v, "label": END_REASONS.get(k, k)}
                        for k, v in stats["end_reasons"].items()},
        "featured": {**_ending(f, start), "detail": detail, "points": pts},
        "table": {**_ending(table, start), "is_example_loss": table is not f},
        "samples": samples,
        "view": {"xmax": xmax, "ymax": ymax},
        "survival": survival,
        "hist": hist,
        "scan": _round(scan) if scan else None,
        "side_names": SIDE_NAMES,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }


def write_html(payload: dict, path: Path) -> Path:
    data = json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")
    title = payload["title"][:1].upper() + payload["title"][1:]
    html = (TEMPLATE.read_text()
            .replace("__TITLE__", title.replace("&", "&amp;").replace("<", "&lt;"))
            .replace("/*__DATA__*/null", data))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html)
    return path


def text_summary(study: Study, payload: dict) -> str:
    st, s, f = payload["stats"], study.settings, study.featured
    start = s.bankroll
    hrs = st["hands_median"] / HANDS_PER_HOUR
    lines = [
        payload["headline"] + ".",
        "",
        f"Strategy        {study.strategy_cls.title} ({study.strategy_cls.key}) {payload['strategy']['params']}",
        f"Table           {money(start)} bankroll, {money(s.table_min)} min, "
        f"{'no max' if not s.table_max else money(s.table_max) + ' max'}, "
        f"{s.decks} decks, {s.commission:.0%} Banker commission, when short: {s.when_short}",
    ]
    for text in payload["rule_texts"]:
        lines.append(f"Walk-away rule  {text}")
    lines += [
        f"Sessions        {st['sessions']:,} (seed {study.seed})",
        "",
        f"Ended ahead     {st['ahead']:,} ({st['ahead_pct']:.1f}%)   typical win {money(st['win_median'], True)}, "
        f"typical loss {money(st['loss_median'], True)}",
        f"Went broke      {st['busted']:,} ({st['busted_pct']:.1f}%)   "
        + ", ".join(f"{v['n']} {v['label']}" for v in payload["end_reasons"].values()),
        f"Hands played    median {st['hands_median']:,.0f} (~{hrs:.1f} h at a live table), "
        f"middle 80% {st['hands_p10']:,.0f}-{st['hands_p90']:,.0f}, longest {st['hands_max']:,}",
        f"Peak profit     median {money(st['peak_median'], True)}, top 10% above "
        f"{money(st['peak_p90'], True)}, best {money(st['peak_max'], True)}",
        f"Final result    median {money(st['final_median'], True)}, mean {money(st['final_mean'], True)}",
        f"Money wagered   {money(st['wagered_mean'])} per session on average; "
        f"house kept {st['edge_pct']:.2f}% of it",
        f"Biggest bet     {money(st['biggest_bet'])}   longest losing streak {st['longest_losing_streak']}",
        "",
    ]
    t = payload["table"]
    what = "A session that still went broke" if t["is_example_loss"] else "Median session"
    lines += [
        f"{what} (#{t['index'] + 1}): {t['hands']:,} hands, peaked at {money(t['peak'], True)} "
        f"on hand {t['peak_hand']:,}, ended {money(t['final'], True)} ({END_REASONS[t['end_reason']]}).",
        "Its last hands:",
        f"  {'hand':>6}  {'result':<12} {'bet':<18} {'won/lost':>10} {'bankroll':>10}",
    ]
    for r in t["tail"]:
        res = f"{SIDE_NAMES[r['outcome']]} {score(r)}"
        bet = f"{money(r['bet'])} on {SIDE_NAMES[r['side']]}"
        lines.append(f"  {r['hand']:>6}  {res:<12} {bet:<18} {money(r['net'], True):>10} {money(r['bankroll']):>10}")
    return "\n".join(lines)


def scan_summary(scan: dict) -> str:
    ns, b = scan["no_stop"], scan["best"]
    grid, cur = scan["grid"], scan["curves"]
    lines = [
        f"Stop-point scan: {scan['sessions']:,} sessions (seed {scan['seed']}), each played to the end with no stop.",
        "",
        (f"With no stop:   {ns['busted_pct']:.1f}% went broke. Hands before going broke: "
         f"median {ns['busted_hands_median']:,.0f}, average {ns['busted_hands_mean']:,.0f}, "
         f"middle 80% {ns['busted_hands_p10']:,.0f}-{ns['busted_hands_p90']:,.0f}."
         if ns["busted_hands_median"] is not None else
         f"With no stop:   {ns['busted_pct']:.1f}% went broke; sessions lasted {ns['hands_median']:,.0f} hands "
         f"(median), {ns['hands_mean']:,.0f} on average."),
        f"Best stop:      {style_text(b['style'], b['n'])} -> {b['ahead_pct']:.1f}% of sessions end ahead, "
        f"{b['broke_pct']:.1f}% go broke, average result {money(b['avg'], True)} over ~{b['hands']:.0f} hands.",
        f"                Any stop from hand {scan['plateau'][0]:,} to {scan['plateau'][1]:,} is within "
        f"1 point of that.",
        "",
        f"  {'stop at hand':>12}  {'ahead (next win)':>16}  {'ahead (exact)':>13}  {'avg result':>10}  {'broke':>6}",
    ]
    for n in (1, 5, 10, 15, 20, 25, 30, 40, 50, 75, 100, 150, 200, 300, 500, 750, 1000):
        if n in grid:
            g = grid.index(n)
            nw, ex = cur["next-win"], cur["exact"]
            lines.append(f"  {n:>12,}  {nw['ahead_pct'][g]:>15.1f}%  {ex['ahead_pct'][g]:>12.1f}%  "
                         f"{money(cur[b['style']]['avg'][g], True):>10}  {cur[b['style']]['broke_pct'][g]:>5.1f}%")
    return "\n".join(lines)
