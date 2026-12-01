"""Turn a Study into a terminal summary and a self-contained HTML report."""

from __future__ import annotations

import inspect
import json
import math
from datetime import datetime, timezone
from pathlib import Path

from .game import SIDE_NAMES
from .simulate import END_REASONS, Study, _pct, summarize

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


def headline(study: Study, stats: dict) -> str:
    n, start = stats["sessions"], study.settings.bankroll
    broke = stats["busted_pct"]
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


def build_payload(study: Study, command: str = "") -> dict:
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

    # The run of losses that finished the featured session (ties don't break it).
    k = len(log)
    while k > 0 and log[k - 1]["net"] <= 0:
        k -= 1
    fatal_from = log[k]["hand"] if k < len(log) and f.busted else None
    tail = log[max(0, min(k - 3, len(log) - 12)):][-16:]

    # Chart windows: keep the featured session and most samples in frame.
    sample_hands = [r.hands for r in study.samples] or [f.hands]
    sample_peaks = [r.peak - start for r in study.samples] or [0]
    xmax = _ceil_nice(max(f.hands, _pct(sample_hands, 0.7)) * 1.02)
    ymax = _ceil_nice(max(f.peak - start, _pct(sample_peaks, 0.7), start * 0.1) * 1.1)
    samples = [_thin([[i, round(v - start, 2)] for i, v in enumerate(r.path)], 400)
               for r in study.samples if r.index != f.index]

    hands = sorted(r.hands for r in study.sessions)
    sx = _ceil_nice(_pct(hands, 0.9))
    survival, j, n = [], 0, len(hands)
    for i in range(121):
        h = sx * i / 120
        while j < n and hands[j] <= h:
            j += 1
        survival.append([round(h, 1), round(100 * (n - j) / n, 2)])

    peaks = [r.peak - start for r in study.sessions]
    width = _nice(max(_pct(peaks, 0.8), 1) / 12)
    nbins = math.ceil(_pct(peaks, 0.8) / width) or 1
    bins = [{"lo": width * i, "hi": width * (i + 1),
             "n": sum(width * i <= p < width * (i + 1) for p in peaks)} for i in range(nbins)]
    bins.append({"lo": width * nbins, "hi": None, "n": sum(p >= width * nbins for p in peaks)})

    return {
        "title": f"{cls.title} simulation",
        "headline": headline(study, stats),
        "strategy": {"key": cls.key, "title": cls.title, "rules": cls.rules, "params": params},
        "settings": vars(s),
        "seed": study.seed,
        "command": command,
        "hands_per_hour": HANDS_PER_HOUR,
        "stats": stats,
        "end_reasons": {k: {"n": v, "label": END_REASONS.get(k, k)}
                        for k, v in stats["end_reasons"].items()},
        "featured": {"index": f.index, "hands": f.hands, "end_reason": f.end_reason,
                     "busted": f.busted, "peak": round(f.peak - start, 2), "peak_hand": f.peak_hand,
                     "final": round(f.final - start, 2), "detail": detail, "points": pts,
                     "fatal_from": fatal_from, "tail": tail},
        "samples": samples,
        "view": {"xmax": xmax, "ymax": ymax},
        "survival": survival,
        "peak_bins": bins,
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
        f"Sessions        {st['sessions']:,} (seed {study.seed})",
        "",
        f"Went broke      {st['busted']:,} ({st['busted_pct']:.1f}%)   "
        + ", ".join(f"{v['n']} {v['label']}" for v in payload["end_reasons"].values()),
        f"Hands played    median {st['hands_median']:,.0f} (~{hrs:.1f} h at a live table), "
        f"middle 80% {st['hands_p10']:,.0f}-{st['hands_p90']:,.0f}, longest {st['hands_max']:,}",
        f"Peak profit     median {money(st['peak_median'], True)}, top 10% above "
        f"{money(st['peak_p90'], True)}, best {money(st['peak_max'], True)}",
        "Ever up         " + ", ".join(f"{money(float(t), True)}: {p:.0f}%" for t, p in st["ever_up"].items()),
        f"Final result    median {money(st['final_median'], True)}, mean {money(st['final_mean'], True)}",
        f"Money wagered   {money(st['wagered_mean'])} per session on average; "
        f"house kept {st['edge_pct']:.2f}% of it",
        f"Biggest bet     {money(st['biggest_bet'])}   longest losing streak {st['longest_losing_streak']}",
        "",
        f"Median session (#{f.index + 1}): {f.hands:,} hands, peaked at {money(f.peak - start, True)} "
        f"on hand {f.peak_hand:,}, ended {money(f.final - start, True)} ({END_REASONS[f.end_reason]}).",
        "Its last hands:",
        f"  {'hand':>6}  {'result':<12} {'bet':<18} {'won/lost':>10} {'bankroll':>10}",
    ]
    for r in payload["featured"]["tail"]:
        res = f"{SIDE_NAMES[r['outcome']]} {score(r)}"
        bet = f"{money(r['bet'])} on {SIDE_NAMES[r['side']]}"
        lines.append(f"  {r['hand']:>6}  {res:<12} {bet:<18} {money(r['net'], True):>10} {money(r['bankroll']):>10}")
    return "\n".join(lines)
