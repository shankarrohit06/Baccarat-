#!/usr/bin/env python3
"""Build reports/analysis.html from results/analysis.json and research/results.json.

Stdlib only. The page is "content only" (no doctype/html/head/body): the host wraps it.
Sections whose data is missing are skipped, so it can be built while experiments run.

    python experiments/build_analysis_report.py
    python experiments/build_analysis_report.py --data /tmp/x.json --out /tmp/x.html
"""
import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def g(d, *keys, default=None):
    for k in keys:
        if not isinstance(d, dict) or k not in d:
            return default
        d = d[k]
    return d


def research_subset(r):
    """Pick the card-counting and rebate numbers the page uses, in dollars."""
    out = {}
    cc = r.get("route1_card_counting")
    if cc:
        hps = g(r, "assumptions", "hands_per_hour", default=70)
        hpshoe = cc.get("hands_per_shoe") or 80.29
        shoes_per_hour = hps / hpshoe
        rows = []

        def add(label, blk, note, hours=None):
            ev = g(cc, blk, "ev_per_shoe_dollars", "mean")
            if ev is None:
                return
            rows.append(dict(label=label, per_shoe=ev, per_hour=g(cc, blk, "ev_per_hour_dollars", "mean"),
                             hours=hours if hours is not None else g(cc, blk, "hours_needed_to_show_profit_at_3se"),
                             bets=g(cc, blk, "bets_per_shoe"), note=note, est=False))

        add("Flat $5 on Banker, every hand", "baseline_flat_5_on_banker_every_hand", "No counting")
        add("Perfect count, $5 on Player, Banker or Tie when positive", "perfect_info_flat_5_player_banker_tie",
            "Knows every card left in the shoe")
        add("Perfect count, Kelly-sized bets", "perfect_info_kelly_1000_bankroll_min_5",
            "Bets more as the edge grows, up to $154")
        lc = cc.get("linear_count", {})
        for name, label, note in (("level2_balanced_count_pb", "Human count (level 2), Player and Banker only",
                                   "A count a person could keep at the table"),):
            blk = lc.get(name)
            if blk:
                ev = g(blk, "ev_per_shoe_units", "mean", default=0) * 5
                bets = blk.get("bets_per_shoe") or 0
                sd = 5 * math.sqrt(bets) if bets else None  # one $5 bet per bet placed
                hours = (3 * sd / ev) ** 2 / shoes_per_hour if sd and ev > 0 else None
                rows.append(dict(label=label, per_shoe=ev, per_hour=ev * shoes_per_hour, hours=hours,
                                 bets=bets, note=note, est=True))
        out["counting"] = dict(rows=rows, hands_per_hour=hps, hands_per_shoe=hpshoe, shoes_per_hour=shoes_per_hour,
                               positive_hands_pct=g(cc, "positive_ev_hands_pct", "any"),
                               shoes_any_pct=cc.get("shoes_with_any_positive_bet_pct"),
                               shoes=cc.get("shoes"),
                               best_count=g(lc, "best_count_pb", "name"),
                               best_count_ev=(g(lc, "best_count_pb", "ev_per_shoe_units", "mean") or 0) * 5)
    eb = r.get("ev_calculator_check_full_8_deck_shoe_pct") or {}
    out["edges"] = dict(banker=eb.get("banker", -1.06), player=eb.get("player", -1.24))
    rb = g(r, "route2_rebates", "stop_first_win_after_26")
    if rb:
        def pair(d):
            return [[k, v[0], v[1]] for k, v in (d or {}).items()]
        ks = []
        for k, v in (rb.get("breakeven_loss_rebate_pct_if_paid_on_net_loss_over_k_sessions") or {}).items():
            ks.append(dict(k=int(k), pct=v.get("mean"), se=v.get("se"), loss_periods=v.get("periods_with_net_loss_pct")))
        ks.sort(key=lambda x: x["k"])
        out["rebates"] = dict(
            sessions=rb.get("sessions"),
            avg=g(rb, "final_mean_dollars", "mean"), se=g(rb, "final_mean_dollars", "se"),
            wagered=g(rb, "wagered_mean_dollars", "mean"),
            turnover=g(rb, "breakeven_turnover_rebate_pct_low_noise", "mean") or g(rb, "breakeven_turnover_rebate_pct", "mean"),
            loss=g(rb, "breakeven_loss_rebate_pct_low_noise", "mean") or g(rb, "breakeven_loss_rebate_pct", "mean"),
            ks=ks, with_turnover=pair(rb.get("avg_with_turnover_rebate")), with_loss=pair(rb.get("avg_with_loss_rebate")))
    return out


CSS = r"""
:root{color-scheme:light dark;--bg:light-dark(#ffffff,#0f1513);--ink:light-dark(#14201b,#e8eee9);--mute:light-dark(#5b6963,#9aa8a2);--grid:light-dark(#e3e8e5,#26302c);--axis:light-dark(#b9c3be,#3d4944);--acc:light-dark(#137a55,#24a06f);--you:light-dark(#a9760a,#e3b041);--youwash:light-dark(rgba(227,176,65,.18),rgba(227,176,65,.13));--wash:light-dark(rgba(19,122,85,.10),rgba(36,160,111,.16));--line:light-dark(rgba(11,11,11,.10),rgba(255,255,255,.10));--felt:#0e3b2c;--fink:#f4f1e8;--fmute:rgba(244,241,232,.74);--fgrid:rgba(244,241,232,.13);--gold:#e3b041;--bust:#f0645a}
:root[data-theme=light]{color-scheme:light}
:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 Inter,system-ui,-apple-system,"Segoe UI",sans-serif;overflow-x:clip}
.band{padding-block:clamp(28px,4vw,56px);padding-left:max(5vw,16px,env(safe-area-inset-left,0px));padding-right:max(5vw,16px,env(safe-area-inset-right,0px))}
.wrap{max-width:1240px;margin:0 auto}
.felt{background:var(--felt);color:var(--fink);margin-top:calc(-1*env(safe-area-inset-top,0px));padding-top:calc(env(safe-area-inset-top,0px) + clamp(28px,4vw,48px))}
h1,h2,.v{font-family:"Inter Tight",Inter,system-ui,sans-serif;font-weight:600;letter-spacing:-.02em}
h1{font-size:clamp(30px,4.2vw,48px);line-height:1.06;margin:0 0 14px;max-width:21em}
.sub{margin:0;color:var(--fmute);font-size:17px;max-width:64ch}
.figs{display:grid;grid-template-columns:repeat(auto-fit,minmax(10.5em,1fr));gap:18px 24px;margin:30px 0 34px}
.figs div{border-top:1px solid var(--fgrid);padding-top:10px}
.v{display:block;font-size:clamp(26px,2.6vw,34px);line-height:1.1;white-space:nowrap}
.l{display:block;font-size:14px;font-weight:500;margin-top:4px}
.n{display:block;font-size:13px;color:var(--fmute)}
.head{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:6px 24px;margin-bottom:8px}
h2{font-size:22px;line-height:1.2;margin:0 0 6px;max-width:30em}
.felt h2{font-size:19px;margin:0}
.key{display:flex;flex-wrap:wrap;gap:4px 18px;font-size:13px;color:var(--fmute)}
.key span::before{content:"";display:inline-block;width:18px;height:8px;border-radius:2px;margin:0 7px 0 0;vertical-align:middle;background:rgba(244,241,232,.4)}
.key span.y::before{background:var(--gold)}
.fig{position:relative;height:300px;outline:none}
.fig.sm{height:300px}
.fig>svg{position:absolute;inset:0;width:100%;height:100%;overflow:visible}
.fig text{pointer-events:none}
.note{margin:10px 0 0;font-size:14px;color:var(--fmute);max-width:70ch}
svg text{font:13px Inter,system-ui,sans-serif}
.felt .g{stroke:var(--fgrid)}
.felt .zero{stroke:rgba(244,241,232,.55)}
.felt .ax{fill:var(--fmute)}
.felt .nm,.felt .vl{paint-order:stroke;stroke:var(--felt);stroke-width:4px;stroke-linejoin:round}
.felt .nm{fill:var(--fink)}
.felt .nm.y,.felt .vl.y{fill:var(--gold);font-weight:600}
.felt .vl{fill:var(--fmute)}
.felt .bar{fill:rgba(244,241,232,.38)}
.felt .bar.y{fill:var(--gold)}
.felt .ref{stroke:var(--fink);stroke-width:1.25;stroke-dasharray:4 3;opacity:.8}
.felt .rl{fill:var(--fink);font-size:12px}
.felt .wh{stroke:var(--fink);stroke-width:1.5}
.felt .whh{stroke:#072318;stroke-width:3.5}
.felt .tip{background:#072318;color:var(--fink);border-color:var(--fgrid)}
.felt .tip span{color:var(--fmute)}
main .g{stroke:var(--grid)}
main .base{stroke:var(--axis)}
main .ax{fill:var(--mute)}
main .lab{fill:var(--ink);font-weight:500;paint-order:stroke;stroke:var(--bg);stroke-width:4px;stroke-linejoin:round}
main .xh{stroke:var(--ink);opacity:.4}
main .dot{fill:var(--you);stroke:var(--bg);stroke-width:2}
main .zero{stroke:var(--axis)}
main .bar{fill:var(--mute);opacity:.6}
main .bar.y{fill:var(--you);opacity:1}
.ln{fill:none;stroke:var(--acc);stroke-width:2;stroke-linejoin:round}
.ln2{fill:none;stroke:var(--mute);stroke-width:2;stroke-linejoin:round;opacity:.75}
.band-fill{fill:var(--wash)}
.eln{stroke:var(--acc);stroke-width:1.5;fill:none}
.pt{fill:var(--mute);opacity:.75;stroke:var(--bg);stroke-width:1.5}
.pt.y{fill:var(--you);opacity:1}
.pt.on{stroke:var(--ink);stroke-width:2}
.bar{pointer-events:none}
.bh{fill:transparent;outline:none;cursor:default}
.bh:hover+.bar,.bh:focus+.bar{opacity:.72}
.hit{fill:transparent;cursor:crosshair}
.keyrow{display:flex;flex-wrap:wrap;gap:4px 18px;margin:10px 0 0;font-size:13px;color:var(--mute)}
.keyrow span::before{content:"";display:inline-block;width:18px;height:2px;margin:0 7px 4px 0;vertical-align:middle;background:var(--acc)}
.keyrow span.q::before{background:var(--mute)}
.keyrow span.d::before{width:9px;height:9px;border-radius:50%;margin-bottom:1px;background:var(--mute)}
.keyrow span.dy::before{width:9px;height:9px;border-radius:50%;margin-bottom:1px;background:var(--you)}
[hidden]{display:none!important}
.tip{position:absolute;top:0;left:0;z-index:2;pointer-events:none;padding:8px 10px;border-radius:8px;font-size:13px;line-height:1.45;white-space:nowrap;background:var(--bg);color:var(--ink);border:1px solid var(--line);box-shadow:0 2px 8px rgba(0,0,0,.12)}
.tip strong{display:block;font-size:15px}
.tip span{display:block;color:var(--mute)}
.sec{margin-bottom:clamp(40px,5vw,72px)}
.two.wide{grid-template-columns:minmax(0,1.75fr) minmax(0,1fr)}
.two{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:clamp(28px,4vw,64px);align-items:start}
.cap{margin:0 0 14px;color:var(--mute);font-size:15px;max-width:68ch}
.scroll{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}
th{font-weight:500;color:var(--mute);font-size:13px;text-align:right;padding:6px 8px;border-bottom:1px solid var(--axis);white-space:nowrap}
td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th:first-child,td:first-child{text-align:left}
td.wrapc{white-space:normal;min-width:11em}
tr.grp td{font-weight:500;font-size:13px;color:var(--mute);padding-top:16px;border-bottom:1px solid var(--axis)}
tr.you td{background:var(--youwash)}
.tag{display:inline-block;margin-left:6px;padding:0 6px;border-radius:5px;font-size:12px;font-weight:600;background:var(--you);color:#14201b;vertical-align:1px}
.sd{color:var(--mute)}
h3{font-size:15px;margin:22px 0 8px;font-family:"Inter Tight",Inter,sans-serif;font-weight:600}
h3:first-child{margin-top:0}
.foot{margin:0;font-size:13px;color:var(--mute);max-width:80ch}
p.txt{margin:0 0 12px;font-size:15px;max-width:68ch}
@media(max-width:760px){.two,.two.wide{grid-template-columns:minmax(0,1fr)}.fig{height:300px}}
@media(max-width:600px){table{font-size:13px}th,td{padding:6px 5px}}
"""

BODY = r"""
<header class="felt band">
  <div class="wrap">
    <h1 id="headline"></h1>
    <p class="sub" id="sub"></p>
    <div class="figs" id="figs"></div>
    <section id="s-main" hidden>
      <div class="head">
        <h2 id="mainh"></h2>
        <div class="key"><span class="y">Your strategy, best stop</span><span>Everything else we tested</span></div>
      </div>
      <div class="fig" id="bars" tabindex="-1"><svg aria-hidden="true"></svg><div class="tip" hidden></div></div>
      <p class="note" id="mainnote"></p>
    </section>
  </div>
</header>

<main class="band">
  <div class="wrap">
    <section class="sec" id="s-scan" hidden>
      <h2 id="scanh"></h2>
      <p class="cap" id="scanc"></p>
      <div class="two">
        <div>
          <div class="scroll"><table id="levels"></table></div>
          <p class="note" id="nostop" style="color:var(--mute)"></p>
        </div>
        <div>
          <div class="fig" id="curve" tabindex="0" aria-label="Share of sessions ending ahead for each stopping hand; use the arrow keys"><svg aria-hidden="true"></svg><div class="tip" hidden></div></div>
          <div class="keyrow"><span id="kc1"></span><span class="q" id="kc2"></span></div>
        </div>
      </div>
    </section>

    <section class="sec" id="s-loss" hidden>
      <h2 id="lossh"></h2>
      <p class="cap" id="lossc"></p>
      <div class="two wide">
        <div class="scroll"><table id="losst"></table></div>
        <div>
          <h3 id="scath"></h3>
          <div class="fig" id="scat" style="height:380px" tabindex="0" aria-label="Money bet per session against average result for every system; use the arrow keys"><svg aria-hidden="true"></svg><div class="tip" hidden></div></div>
          <div class="keyrow"><span class="dy">Your strategy</span><span class="d">Other systems</span><span class="q">House-edge band</span></div>
        </div>
      </div>
    </section>

    <section class="sec" id="s-dbl" hidden>
      <h2 id="dblh"></h2>
      <p class="cap" id="dblc"></p>
      <div class="scroll"><table id="dblt"></table></div>
    </section>

    <section class="sec" id="s-var" hidden>
      <h2 id="varh"></h2>
      <p class="cap" id="varc"></p>
      <div class="scroll"><table id="vart"></table></div>
      <p class="note" id="varn" style="color:var(--mute)"></p>
    </section>

    <section class="sec" id="s-pos" hidden>
      <h2 id="posh"></h2>
      <p class="cap" id="posc"></p>
      <div class="two">
        <div id="s-cc" hidden>
          <h3 id="cch"></h3>
          <div class="scroll"><table id="cct"></table></div>
          <p class="note" id="ccn" style="color:var(--mute)"></p>
        </div>
        <div id="s-rb" hidden>
          <h3 id="rbh"></h3>
          <div class="scroll"><table id="rbt"></table></div>
          <h3 id="rbkh"></h3>
          <div class="fig sm" id="kbars" tabindex="-1" style="height:260px"><svg aria-hidden="true"></svg><div class="tip" hidden></div></div>
          <p class="note" id="rbn" style="color:var(--mute)"></p>
        </div>
      </div>
    </section>

    <section class="sec" id="s-method" hidden>
      <h2>Method</h2>
      <p class="txt" id="method"></p>
      <p class="foot" id="foot"></p>
    </section>
  </div>
</main>
"""

JS = r"""
{
const A = /*__A__*/null, R = /*__R__*/null;
const $ = id => document.getElementById(id);
const num = (v, d = 0) => Number(v).toLocaleString('en-US', {minimumFractionDigits: d, maximumFractionDigits: d});
const money = (v, sign) => { const a = Math.abs(v); return (v < 0 && a >= 0.005 ? '−' : (sign && v > 0 && a >= 0.005 ? '+' : '')) + '⁠$' + num(a, a >= 1000 ? 0 : 2); };
const fine = v => { const a = Math.abs(v); return a >= 0.1 ? money(v, true) : (v < 0 ? '\u2212' : '+') + '$' + num(a, a < 0.01 ? 4 : 3); };
const axMoney = v => (v < 0 ? '−' : '') + '$' + num(Math.abs(v), Math.abs(v) < 10 && v % 1 ? 1 : 0);
const pct = (v, d = 1) => num(v, d) + '%';
const sdev = v => '± $' + num(v, 2);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const show = id => { $(id).hidden = false; };
const sum = a => a.reduce((x, y) => x + y, 0);
function ticks(lo, hi, n) {
  const raw = (hi - lo) / n || 1, mag = Math.pow(10, Math.floor(Math.log10(raw))), e = raw / mag;
  const step = (e >= 7.5 ? 10 : e >= 3.5 ? 5 : e >= 1.5 ? 2 : 1) * mag, out = [];
  for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + step * 1e-6; v += step) out.push(Math.round(v * 1e6) / 1e6);
  return out;
}
function placeTip(tip, x, y, W) {
  tip.hidden = false;
  const w = tip.offsetWidth;
  tip.style.left = (x + 14 + w > W ? Math.max(0, x - 14 - w) : x + 14) + 'px';
  tip.style.top = y + 'px';
}
function tipText(tip, strong, ...lines) {
  tip.replaceChildren(el('strong', null, strong), ...lines.filter(Boolean).map(t => el('span', null, t)));
}
function table(host, heads, rows) {
  const t = el('thead'), tr = el('tr');
  heads.forEach(h => tr.append(el('th', null, h)));
  t.append(tr);
  const b = el('tbody');
  for (const r of rows) {
    const row = el('tr', r.cls || (r.group ? 'grp' : null));
    if (r.group) { const td = el('td', null, r.group); td.colSpan = heads.length; row.append(td); }
    else r.cells.forEach((c, i) => {
      const td = el('td', i === 0 && r.wrap ? 'wrapc' : null);
      if (c instanceof Node) td.append(c); else td.textContent = c;
      row.append(td);
    });
    b.append(row);
  }
  host.replaceChildren(t, b);
}
const avgCell = r => { const f = el('span'); f.append(money(r.avg_result, true) + ' ', el('span', 'sd', sdev(r.se_result))); return f; };
const you = (label, yours) => { const f = el('span'); f.append(label); if (yours) f.append(el('span', 'tag', 'Yours')); return f; };
const metricCells = r => [pct(r.ahead_pct), pct(r.broke_pct), avgCell(r), money(r.result_per_100_wagered, true)];
const METRIC_HEADS = ['% ahead', 'Went broke', 'Average result', 'Per $100 bet'];

const V = A.validation, SCAN = A.stop_scan, LV = SCAN && SCAN.levels && SCAN.levels.length ? SCAN.levels.slice().sort((a, b) => a.sessions - b.sessions) : null;
const top = LV ? LV[LV.length - 1] : null;
const phr = (style, n) => style === 'exact' ? `exactly at hand ${num(n)}` : `at the first win after hand ${num(n)}`;
const styleLabel = (style, n) => style === 'exact' ? `stop at hand ${num(n)}` : `first win after hand ${num(n)}`;
const SL = A.stop_loss && A.stop_loss.rules ? A.stop_loss.rules : [];
const MD = A.max_doubles && A.max_doubles.rows ? A.max_doubles.rows : [];
const VR = A.variants && A.variants.rows ? A.variants.rows : [];
const isYours = r => /alt[-_ ]?martingale/i.test(r.key || '') || /alternating/i.test(r.title || '');
const bestN = V ? V.stop_after : top ? top.best_n : null;
const bestStyle = V ? V.stop_style : top ? top.style : 'next-win';
const bestLabel = bestN != null ? `best stop (${styleLabel(bestStyle, bestN)})` : 'best stop';

// ---- every system, for the headline and the main chart
const ruleLabel = r => {
  const q = r.rule || {}, g = r.group, hs = q.stop_after != null ? `Hand-${num(q.stop_after)} stop` : null;
  const ls = q.loss_streak_stop, ll = q.loss_limit, wt = q.win_target;
  if (g === 'baseline' && q.stop_after != null) return q.stop_style === 'exact' ? `Your stop: hand ${num(q.stop_after)}` : `Your stop: first win after hand ${num(q.stop_after)}`;
  if (g === 'loss_streak' && hs && ls != null) return `${hs} + quit after ${ls} losses`;
  if (g === 'loss_limit' && hs && ll != null) return `${hs} + quit when down $${num(ll)}`;
  if (g === 'win_target' && wt != null) return `Quit when up $${num(wt)} (no hand stop)`;
  if (g === 'no_hand_stop' && ls != null) return wt != null ? `Quit after ${ls} losses or up $${num(wt)}` : `Quit after ${ls} losses (no hand stop)`;
  return r.label || r.group;
};
const varLabel = r => r.stop_after === 1 && r.stop_style === 'next-win' ? `${r.title}, until first win` : `${r.title}, hand ${num(r.stop_after)}`;
const mdLabel = r => r.max_doubles == null ? 'No cap on doubling' : `Give up after ${r.max_doubles} doubles`;
const p100 = r => r.result_per_100_wagered, se100 = r => 100 * r.se_result / r.avg_wagered;
const EDGE = R.edges || {banker: -1.06, player: -1.24};
const items = [];
const yourLabel = V ? (bestStyle === 'exact' ? `Your stop: hand ${num(bestN)}` : `Your stop: first win after hand ${num(bestN)}`) : '';
if (V) items.push({label: yourLabel, long: `Your strategy, stop ${phr(bestStyle, bestN)}`, r: V, you: true, kind: 'You'});
const baseRow = SL.find(r => r.group === 'baseline');
for (const r of SL) { if (r.group === 'baseline' && V) continue; items.push({label: ruleLabel(r), long: r.label, r, you: r.group === 'baseline', kind: r.group === 'baseline' ? 'You' : 'Stop-loss'}); }
for (const r of VR) { if (isYours(r) && V) continue; items.push({label: varLabel(r), long: `${r.title}, ${styleLabel(r.stop_style, r.stop_after)}`, r, you: isYours(r), kind: 'Other system'}); }
const systems = items.concat(MD.map(r => ({r, label: mdLabel(r), long: r.label, kind: 'Doubling cap'})));
const nSys = systems.length;
const nonNeg = systems.filter(s => s.r.avg_result >= 0);
const bestSys = systems.length ? systems.reduce((a, b) => b.r.avg_result > a.r.avg_result ? b : a) : null;

// ---- 1. header
if (!nSys) {
  $('headline').textContent = 'Results are still being generated';
  $('sub').textContent = 'This page fills in as the experiments finish.';
} else if (!nonNeg.length) {
  $('headline').textContent = nSys > 2 ? `Nothing we tried made the average positive: all ${nSys} systems lost money per session` : 'Nothing we tried made the average positive';
  const pv = systems.map(s => Math.abs(p100(s.r))), pa = Math.min(...pv), pb = Math.max(...pv);
  $('sub').textContent = `Per $100 bet, every system lost between ${money(pa)} and ${money(pb)}, which is about the house edge. Systems that lose less per session simply bet less.`;
} else {
  const sig = nonNeg.filter(s => s.r.avg_result > 2 * s.r.se_result).length;
  $('headline').textContent = `${nonNeg.length} of ${nSys} systems averaged above zero${sig ? '' : ', but none by more than noise'}`;
  $('sub').textContent = `Best average: ${bestSys.label}, ${money(bestSys.r.avg_result, true)} per session (${sdev(bestSys.r.se_result)}). A result within two standard errors of zero is not evidence of an edge.`;
}
const figs = [];
if (top) figs.push([`Hand ${num(top.best_n)}`, `Best stop at ${num(top.sessions)} sessions`, phr(top.style, top.best_n).replace(/^at/, 'walk away at')]);
if (V) {
  figs.push([pct(V.ahead_pct), 'Ahead with that stop', `re-checked on ${num(V.sessions)} fresh sessions`]);
  figs.push([money(V.avg_result, true), 'Average result per session', sdev(V.se_result) + ' standard error']);
  const p10 = 100 * (1 - Math.pow(1 - V.broke_pct / 100, 10));
  figs.push([pct(p10), 'Broke at least once in 10 sessions', `${pct(V.broke_pct)} chance in each session`]);
} else if (top) figs.push([pct(top.ahead_pct), 'Ahead with that stop', `${num(top.sessions)} sessions`]);
if (R.rebates && R.rebates.turnover != null) figs.push([pct(R.rebates.turnover, 2), 'Break-even rebate', `of money bet, or ${pct(R.rebates.loss)} of session losses`]);
$('figs').replaceChildren(...figs.map(([v, l, n]) => { const d = el('div'); d.append(el('span', 'v', v), el('span', 'l', l), el('span', 'n', n)); return d; }));
if (!figs.length) $('figs').hidden = true;

// ---- 1b. main chart: lost per $100 bet
const bars = items.concat(systems.filter(s => s.kind === 'Doubling cap')).filter(i => i.r).sort((a, b) => p100(b.r) - p100(a.r));
if (bars.length) {
  show('s-main');
  const lo100 = Math.min(...bars.map(b => Math.abs(p100(b.r)))), hi100 = Math.max(...bars.map(b => Math.abs(p100(b.r))));
  $('mainh').textContent = bars.every(b => p100(b.r) < 0) ? `Every system loses about ${money(lo100)} to ${money(hi100)} of every $100 bet` : `Per $100 bet, systems range from ${money(Math.min(...bars.map(b => p100(b.r))), true)} to ${money(Math.max(...bars.map(b => p100(b.r))), true)}`;
  $('mainnote').textContent = `Average result per $100 bet, with a whisker for one standard error. The dashed lines are the house edge on Banker (${money(EDGE.banker)}) and Player (${money(EDGE.player)}). Ranking by average result per session would only reward betting less. Hover a bar for the detail.`;
  const box = $('bars'), svg = box.querySelector('svg'), tip = box.querySelector('.tip');
  const short = (t, n) => t.length > n ? t.slice(0, n - 1) + '\u2026' : t;
  function drawBars() {
    const W = box.clientWidth;
    if (!W) return;
    const narrow = W < 600, rowH = narrow ? 48 : 28, pad = 30, axisH = 34, H = pad + bars.length * rowH + axisH;
    box.style.height = H + 'px';
    const nameW = narrow ? 0 : Math.min(290, Math.round(W * .3)), valW = narrow ? 4 : 128;
    const xL = narrow ? 4 : nameW + 10, xR = W - valW;
    let lo = Math.min(0, EDGE.player, ...bars.map(b => p100(b.r) - se100(b.r))), hi = Math.max(0, ...bars.map(b => p100(b.r) + se100(b.r)));
    const tk = ticks(lo, hi, narrow ? 4 : 6), st = tk.length > 1 ? tk[1] - tk[0] : 1;
    lo = Math.floor(lo / st - 1e-9) * st; hi = Math.ceil(hi / st - 1e-9) * st;
    const X = v => xL + (v - lo) / (hi - lo) * (xR - xL), fmt = v => (v < 0 ? '\u2212' : '') + '$' + num(Math.abs(v), st < 1 ? 1 : 0);
    let s = '';
    for (let v = lo; v <= hi + st / 2; v += st) {
      const r = Math.round(v * 1e6) / 1e6;
      s += `<line class="${r === 0 ? 'zero' : 'g'}" x1="${X(r)}" x2="${X(r)}" y1="${pad}" y2="${H - axisH + 4}"/><text class="ax" x="${X(r)}" y="${H - axisH + 22}" text-anchor="${r === lo && !narrow ? 'start' : r === hi ? 'end' : 'middle'}">${fmt(r)}</text>`;
    }
    bars.forEach((b, i) => {
      const y0 = pad + i * rowH, bh = 14, by = narrow ? y0 + 24 : y0 + (rowH - bh) / 2, cy = by + bh / 2;
      const v = p100(b.r), sev = se100(b.r), xv = X(v), xz = X(0), d = v < 0 ? -1 : 1, rr = Math.min(4, Math.abs(xv - xz));
      const path = d < 0 ? `M${xz},${by}H${xv + rr}Q${xv},${by} ${xv},${by + rr}V${by + bh - rr}Q${xv},${by + bh} ${xv + rr},${by + bh}H${xz}Z`
        : `M${xz},${by}H${xv - rr}Q${xv},${by} ${xv},${by + rr}V${by + bh - rr}Q${xv},${by + bh} ${xv - rr},${by + bh}H${xz}Z`;
      const a = X(v - sev), c = X(v + sev), y = [by + 2, by + bh - 2];
      s += `<rect class="bh" data-i="${i}" tabindex="0" x="0" y="${y0}" width="${W}" height="${rowH}"/><path class="bar${b.you ? ' y' : ''}" d="${path}"/>`;
      s += `<g pointer-events="none">` + ['whh', 'wh'].map(c2 => `<line class="${c2}" x1="${a}" x2="${c}" y1="${cy}" y2="${cy}"/><line class="${c2}" x1="${a}" x2="${a}" y1="${y[0]}" y2="${y[1]}"/><line class="${c2}" x1="${c}" x2="${c}" y1="${y[0]}" y2="${y[1]}"/>`).join('') + `</g>`;
      const vtxt = money(v, true) + ' \u00b1 $' + num(sev, 2);
      if (narrow) s += `<text class="nm${b.you ? ' y' : ''}" x="${xL}" y="${y0 + 16}">${esc(short(b.label, Math.floor((W - 112) / 6.3)))}</text><text class="vl${b.you ? ' y' : ''}" x="${W - 4}" y="${y0 + 16}" text-anchor="end">${vtxt}</text>`;
      else s += `<text class="nm${b.you ? ' y' : ''}" x="0" y="${cy}" dy=".35em">${esc(short(b.label, Math.floor(nameW / 6.6)))}</text><text class="vl${b.you ? ' y' : ''}" x="${xR + 10}" y="${cy}" dy=".35em">${vtxt}</text>`;
    });
    const bot = H - axisH + 4;
    s += `<line class="ref" x1="${X(EDGE.banker)}" x2="${X(EDGE.banker)}" y1="${pad - 6}" y2="${bot}"/><text class="rl" x="${X(EDGE.banker) + 6}" y="${pad - 12}">${narrow ? 'Banker edge' : 'Banker house edge'} ${money(EDGE.banker)}</text>`;
    s += `<line class="ref" x1="${X(EDGE.player)}" x2="${X(EDGE.player)}" y1="${pad - 6}" y2="${bot}"/><text class="rl" x="${X(EDGE.player) - 6}" y="${pad - 12}" text-anchor="end">${narrow ? 'Player edge' : 'Player house edge'} ${money(EDGE.player)}</text>`;
    svg.innerHTML = s;
    tip.hidden = true;
    svg.querySelectorAll('.bh').forEach(h => {
      const sh = () => {
        const b = bars[+h.dataset.i], r = b.r;
        tipText(tip, b.label, b.long !== b.label ? b.long : null, `${money(p100(r), true)} ${'\u00b1\u00a0$' + num(se100(r), 2)} per $100 bet`, `${money(r.avg_result, true)} ${sdev(r.se_result)} per session, bets ${money(r.avg_wagered)}`, `${pct(r.ahead_pct)} ahead, ${pct(r.broke_pct)} went broke`);
        placeTip(tip, Math.min(W * .6, Math.max(20, X(p100(r)))), pad + (+h.dataset.i) * rowH + rowH, W);
      };
      h.addEventListener('pointerenter', sh); h.addEventListener('focus', sh);
      h.addEventListener('pointerleave', () => { tip.hidden = true; }); h.addEventListener('blur', () => { tip.hidden = true; });
    });
  }
  draws.push(drawBars); boxes.push(box);
}
function esc(t) { return String(t).replace(/&/g, '&amp;').replace(/</g, '&lt;'); }

// ---- 2. does the stopping hand hold up?
if (LV) {
  show('s-scan');
  const bests = LV.map(l => l.best_n), same = bests.every(n => n === bests[0]);
  const inPlateau = LV.every(l => bests.every(n => n >= l.plateau[0] && n <= l.plateau[1]));
  const first = LV[0], last = LV[LV.length - 1];
  const pl = Math.max(...LV.map(l => l.plateau[0])), ph = Math.min(...LV.map(l => l.plateau[1])), ok = pl <= ph;
  const a = Math.min(...bests), b = Math.max(...bests), rl = ok ? pl : Math.min(...LV.map(l => l.plateau[0])), rh = ok ? ph : Math.max(...LV.map(l => l.plateau[1]));
  $('scanh').textContent = `The best stop ${b - a > rh - rl ? 'moves between' : 'stays at'} hand ${num(a)}${a === b ? '' : (b - a > rh - rl ? ' and ' : '\u2013') + num(b)}; anything from ${num(rl)} to ${num(rh)} is about as good`;
  $('scanc').textContent = `Each row ran a fresh set of sessions with no stop, then asked which walk-away hand left the most sessions ahead. The plateau is every hand within a point of the best, so small differences inside it are noise.`;
  table($('levels'), ['Sessions', 'Best hand', 'Rule', '% ahead', 'Plateau'], LV.map(l => ({
    cls: l === last ? 'you' : null,
    cells: [num(l.sessions), num(l.best_n), l.style === 'exact' ? 'Stop at hand' : 'First win after', pct(l.ahead_pct), `hands ${num(l.plateau[0])} to ${num(l.plateau[1])}`]
  })));
  const NS = A.no_stop;
  if (NS) {
    $('nostop').textContent = `With no stop at all, ${pct(NS.busted_pct)} of ${num(NS.sessions)} sessions went broke, after a median ${num(NS.busted_hands_median)} hands (middle 80%: ${num(NS.busted_hands_p10)} to ${num(NS.busted_hands_p90)}). Average result ${money(NS.avg_result, true)} ${sdev(NS.se_result)}.`;
  }
  const C = SCAN.curve;
  if (C && C.n && C.n.length > 2) {
    const n = C.n, N = n.length, bi = n.reduce((b, v, i) => Math.abs(Math.log(v / top.best_n)) < Math.abs(Math.log(n[b] / top.best_n)) ? i : b, 0);
    $('kc1').textContent = 'Walk away at the first win after hand N';
    $('kc2').textContent = 'Walk away exactly at hand N';
    const box = $('curve'), svg = box.querySelector('svg'), tip = box.querySelector('.tip');
    const l0 = Math.log10(n[0]), l1 = Math.log10(n[N - 1]);
    let geo = null, idx = -1;
    const w = C.ahead_next_win, ex = C.ahead_exact;
    function drawCurve() {
      const W = box.clientWidth, H = box.clientHeight;
      if (!W || !H) return;
      const m = {l: 46, r: 12, t: 26, b: 30};
      const vals = w.concat(ex || []);
      const tk = ticks(Math.min(...vals), 100, 4), st = tk[1] - tk[0], lo = Math.floor(Math.min(...vals) / st - 1e-9) * st, hi = 100;
      const X = v => m.l + (Math.log10(v) - l0) / (l1 - l0) * (W - m.l - m.r), Y = v => m.t + (hi - v) / (hi - lo) * (H - m.t - m.b);
      let s = '';
      for (let v = lo; v <= hi + 1e-6; v += st) { const r = Math.round(v * 1e6) / 1e6; s += `<line class="${r === lo ? 'base' : 'g'}" x1="${m.l}" x2="${W - m.r}" y1="${Y(r)}" y2="${Y(r)}"/><text class="ax" x="${m.l - 8}" y="${Y(r)}" dy=".35em" text-anchor="end">${r}%</text>`; }
      const xt = (W < 420 ? [1, 10, 100, 1000, 10000, 100000] : [1, 3, 10, 30, 100, 300, 1000, 3000, 10000, 100000]).filter(v => v >= n[0] && v <= n[N - 1]);
      for (const v of xt) s += `<text class="ax" x="${X(v)}" y="${H - m.b + 20}" text-anchor="${v === n[0] ? 'start' : 'middle'}">${v === 1 ? 'Hand 1' : num(v)}</text>`;
      const line = a => 'M' + a.map((v, i) => X(n[i]).toFixed(1) + ',' + Y(v).toFixed(1)).join('L');
      if (ex) s += `<path class="ln2" d="${line(ex)}"/>`;
      s += `<path class="ln" d="${line(w)}"/>`;
      const mx = X(n[bi]), my = Y(w[bi]), text = `Best: hand ${num(top.best_n)}, ${pct(top.ahead_pct)} ahead`, tw = text.length * 7.2;
      s += `<circle class="dot" cx="${mx}" cy="${my}" r="4.5"/><text class="lab" x="${Math.min(Math.max(mx, m.l + tw / 2), W - m.r - tw / 2)}" y="${my - 12}" text-anchor="middle">${text}</text>`;
      s += `<line class="xh" y1="${m.t}" y2="${H - m.b}" visibility="hidden"/><circle class="dot hov" r="4.5" visibility="hidden" style="fill:var(--acc)"/><rect class="hit" x="${m.l}" y="0" width="${W - m.l - m.r}" height="${H}"/>`;
      svg.innerHTML = s; tip.hidden = true; geo = {X, Y, W, m};
    }
    function showC(i) {
      if (!geo) return;
      idx = Math.max(0, Math.min(N - 1, i));
      const x = geo.X(n[idx]), y = geo.Y(w[idx]);
      const xh = svg.querySelector('.xh'), dot = svg.querySelector('.hov');
      xh.setAttribute('x1', x); xh.setAttribute('x2', x); xh.setAttribute('visibility', 'visible');
      dot.setAttribute('cx', x); dot.setAttribute('cy', y); dot.setAttribute('visibility', 'visible');
      tipText(tip, `${pct(w[idx])} ahead`, `first win after hand ${num(n[idx])}`, ex ? `${pct(ex[idx])} stopping exactly at hand ${num(n[idx])}` : null,
        C.avg_next_win ? `average ${money(C.avg_next_win[idx], true)} per session` : null, C.broke_next_win ? `${pct(C.broke_next_win[idx])} went broke first` : null);
      placeTip(tip, x, 8, geo.W);
    }
    svg.addEventListener('pointermove', e => {
      if (!geo) return;
      const r = svg.getBoundingClientRect(), lx = l0 + (e.clientX - r.left - geo.m.l) / (r.width - geo.m.l - geo.m.r) * (l1 - l0);
      let b = 0; for (let i = 1; i < N; i++) if (Math.abs(Math.log10(n[i]) - lx) < Math.abs(Math.log10(n[b]) - lx)) b = i;
      showC(b);
    });
    const hideC = () => { tip.hidden = true; svg.querySelectorAll('.xh,.hov').forEach(e => e.setAttribute('visibility', 'hidden')); };
    svg.addEventListener('pointerleave', hideC); box.addEventListener('blur', hideC);
    box.addEventListener('keydown', e => {
      if (e.key === 'ArrowRight') { showC(idx + 1); e.preventDefault(); }
      if (e.key === 'ArrowLeft') { showC(idx < 0 ? 0 : idx - 1); e.preventDefault(); }
    });
    draws.push(drawCurve); boxes.push(box);
    $('curve').closest('div').hidden = false;
  } else $('curve').parentElement.hidden = true;
}

// ---- 3. stop-losses, and why they lose the same per $100
const lab = (short, long) => { const f = el('span', null, short); if (long && long !== short) f.title = long; return f; };
if (SL.length) {
  show('s-loss');
  const GN = {loss_streak: 'Hand stop + quit after k losses in a row', loss_limit: 'Hand stop + quit when down $X', win_target: 'Quit when up $T, no hand stop', no_hand_stop: 'No hand stop'};
  const order = ['baseline', 'loss_streak', 'loss_limit', 'win_target', 'no_hand_stop'];
  const xs = SL.map(r => r.ahead_pct), ys = SL.map(r => r.avg_result), mx = sum(xs) / xs.length, my = sum(ys) / ys.length;
  const cov = sum(xs.map((x, i) => (x - mx) * (ys[i] - my)));
  const pr = SL.map(r => p100(r)), wg = SL.map(r => r.avg_wagered);
  $('lossh').textContent = SL.some(r => r.avg_result >= 0) ? 'Some stop-loss rules averaged above zero' :
    cov > 0 ? 'Rules that lose less per session also send fewer sessions home ahead, and per $100 bet they all lose about the same'
    : 'A stop-loss changes how often you finish ahead, but per $100 bet every rule loses about the same';
  $('lossc').textContent = `${num(A.stop_loss.sessions)} sessions per rule (seed ${A.stop_loss.seed}), each played until broke, the rule fired or ${num(A.stop_loss.max_hands)} hands. Per $100 bet the rules lose between ${money(Math.min(...pr.map(Math.abs)))} and ${money(Math.max(...pr.map(Math.abs)))}. A rule that loses less per session is one that bets less (${money(Math.min(...wg))} to ${money(Math.max(...wg))} per session). Hover a rule name for its full wording.`;
  const rows = [];
  for (const g of order) {
    const rs = SL.filter(r => r.group === g);
    if (!rs.length) continue;
    if (g !== 'baseline') rows.push({group: GN[g] || g});
    rs.forEach(r => rows.push({cls: g === 'baseline' ? 'you' : null, wrap: true, cells: [g === 'baseline' ? you(ruleLabel(r), true) : lab(ruleLabel(r), r.label), ...metricCells(r)]}));
  }
  table($('losst'), ['Rule', ...METRIC_HEADS], rows);

  const pts = systems.filter(s => s.r.avg_wagered > 0 && s.r.avg_result < 0).map(s => ({...s, x: s.r.avg_wagered, y: -s.r.avg_result})).sort((a, b) => a.x - b.x);
  const eb = -EDGE.banker / 100, ep = -EDGE.player / 100;
  const near = pts.filter(p => Math.abs(p100(p.r)) >= -EDGE.banker - 0.15 && Math.abs(p100(p.r)) <= -EDGE.player + 0.15).length;
  $('scath').textContent = `The less you bet, the less you lose: ${near} of ${pts.length} systems sit on the house-edge line`;
  const box = $('scat'), svg = box.querySelector('svg'), tip = box.querySelector('.tip');
  let geo = null, idx = -1;
  const l10 = Math.log10, lowTxt = v => (v < 1 ? '−$' + num(v, v < 0.1 ? 2 : 1) : '−$' + num(v));
  function drawScat() {
    const W = box.clientWidth, H = box.clientHeight;
    if (!W || !H || !pts.length) return;
    const m = {l: 58, r: 16, t: 24, b: 44};
    const xlo = Math.pow(10, Math.floor(l10(Math.min(...pts.map(p => p.x)) * .9))), xhi = Math.pow(10, Math.ceil(l10(Math.max(...pts.map(p => p.x)) * 1.1)));
    const ylo = Math.pow(10, Math.floor(l10(Math.min(...pts.map(p => p.y)) * .9))), yhi = Math.pow(10, Math.ceil(l10(Math.max(...pts.map(p => p.y)) * 1.1)));
    const X = v => m.l + (l10(v) - l10(xlo)) / (l10(xhi) - l10(xlo)) * (W - m.l - m.r), Y = v => m.t + (l10(v) - l10(ylo)) / (l10(yhi) - l10(ylo)) * (H - m.t - m.b);
    let sv = `<defs><clipPath id="spclip"><rect x="${m.l}" y="${m.t}" width="${W - m.l - m.r}" height="${H - m.t - m.b}"/></clipPath></defs>`;
    for (let v = ylo; v <= yhi * 1.01; v *= 10) sv += `<line class="g" x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}"/><text class="ax" x="${m.l - 8}" y="${Y(v)}" dy=".35em" text-anchor="end">${lowTxt(v)}</text>`;
    for (let v = xlo; v <= xhi * 1.01; v *= 10) sv += `<text class="ax" x="${X(v)}" y="${H - m.b + 18}" text-anchor="middle">$${num(v)}</text>`;
    sv += `<line class="base" x1="${m.l}" x2="${W - m.r}" y1="${H - m.b}" y2="${H - m.b}"/>`;
    sv += `<text class="ax" x="${m.l}" y="12">Average result per session (log scale)</text><text class="ax" x="${(m.l + W - m.r) / 2}" y="${H - 6}" text-anchor="middle">Money bet per session (log scale)</text>`;
    const ln = e => `${X(xlo)},${Y(e * xlo)} ${X(xhi)},${Y(e * xhi)}`;
    sv += `<g clip-path="url(#spclip)"><polygon class="band-fill" points="${ln(eb)} ${X(xhi)},${Y(ep * xhi)} ${X(xlo)},${Y(ep * xlo)}"/><polyline class="eln" points="${ln(eb)}"/><polyline class="eln" points="${ln(ep)}"/></g>`;
    sv += `<text class="lab" x="${m.l + 8}" y="${H - m.b - 12}" text-anchor="start">House edge: ${pct(-EDGE.banker, 2)} to ${pct(-EDGE.player, 2)} of money bet</text>`;
    pts.forEach((p, i) => { sv += `<circle class="pt${p.you ? ' y' : ''}" data-i="${i}" cx="${X(p.x)}" cy="${Y(p.y)}" r="${p.you ? 6.5 : 5}"/>`; });
    sv += `<rect class="hit" x="${m.l}" y="${m.t - 10}" width="${W - m.l - m.r}" height="${H - m.t - m.b + 14}"/>`;
    svg.innerHTML = sv; tip.hidden = true; geo = {X, Y, W, m};
  }
  function showS(i) {
    if (!geo) return;
    idx = Math.max(0, Math.min(pts.length - 1, i));
    svg.querySelectorAll('.pt').forEach((c, j) => c.classList.toggle('on', j === idx));
    const p = pts[idx], r = p.r;
    tipText(tip, p.label, p.long !== p.label ? p.long : null, `bets ${money(r.avg_wagered)} per session`, `${money(r.avg_result, true)} ${sdev(r.se_result)} per session`, `${money(p100(r), true)} per $100 bet`);
    placeTip(tip, geo.X(p.x), Math.max(4, geo.Y(p.y) - 80), geo.W);
  }
  svg.addEventListener('pointermove', e => {
    if (!geo) return;
    const r = svg.getBoundingClientRect(), px = e.clientX - r.left, py = e.clientY - r.top;
    let b = -1, bd = 28 * 28;
    pts.forEach((p, i) => { const d = (geo.X(p.x) - px) ** 2 + (geo.Y(p.y) - py) ** 2; if (d < bd) { bd = d; b = i; } });
    if (b >= 0) showS(b); else hideS();
  });
  const hideS = () => { tip.hidden = true; svg.querySelectorAll('.pt.on').forEach(c => c.classList.remove('on')); };
  svg.addEventListener('pointerleave', hideS); box.addEventListener('blur', hideS);
  box.addEventListener('keydown', e => {
    if (e.key === 'ArrowRight') { showS(idx + 1); e.preventDefault(); }
    if (e.key === 'ArrowLeft') { showS(idx < 0 ? 0 : idx - 1); e.preventDefault(); }
  });
  draws.push(drawScat); boxes.push(box);
}

// ---- 4. max doublings
if (MD.length) {
  show('s-dbl');
  const rs = MD.slice().sort((a, b) => (a.max_doubles == null ? 1e9 : a.max_doubles) - (b.max_doubles == null ? 1e9 : b.max_doubles));
  const lo = rs[0], hi = rs[rs.length - 1];
  const avgs = rs.map(r => r.avg_result), spread = Math.max(...avgs) - Math.min(...avgs), maxSe = Math.max(...rs.map(r => r.se_result));
  const pp = rs.map(r => Math.abs(p100(r)));
  $('dblh').textContent = Math.max(...pp) - Math.min(...pp) < 0.3 ? 'Giving up the doubling cuts the loss per session only because you bet less' : `Giving up the doubling moves the loss per $100 bet from ${money(Math.min(...pp))} to ${money(Math.max(...pp))}`;
  $('dblc').textContent = `${num(A.max_doubles.sessions)} sessions per row (seed ${A.max_doubles.seed}). "${mdLabel(lo)}": ${pct(lo.ahead_pct)} ahead, average ${money(lo.avg_result, true)}. "${mdLabel(hi)}": ${pct(hi.ahead_pct)} ahead, average ${money(hi.avg_result, true)}. Per $100 bet every row loses about the same, ${money(Math.min(...pp))} to ${money(Math.max(...pp))}; a tighter cap just means less money bet per session.`;
  table($('dblt'), ['Doublings allowed', ...METRIC_HEADS, 'Bet per session'], rs.map(r => ({cls: r === hi && false ? 'you' : null, wrap: true, cells: [lab(mdLabel(r), r.label), ...metricCells(r), money(r.avg_wagered)]})));
}

// ---- 5. variants
if (VR.length) {
  show('s-var');
  const rs = VR.slice().sort((a, b) => p100(b) - p100(a)), pv = rs.map(r => Math.abs(p100(r)));
  $('varh').textContent = rs.some(r => r.avg_result >= 0) ? `${rs.filter(r => r.avg_result >= 0).length} of ${rs.length} betting systems averaged above zero` : `All ${rs.length} betting systems lose, between ${money(Math.min(...pv))} and ${money(Math.max(...pv))} per $100 bet`;
  const uf = rs.filter(r => r.stop_after === 1 && r.stop_style === 'next-win'), uw = uf.map(r => r.avg_wagered);
  $('varn').textContent = uf.length ? `"Until first win" means bet until your first win, then leave. Those systems bet only ${money(Math.min(...uw))} to ${money(Math.max(...uw))} per session, so they lose little per session. Sorted by loss per $100 bet.` : 'Sorted by loss per $100 bet.';
  $('varc').textContent = `${num(A.variants.sessions)} sessions per system. Each system's best stop was found on seed ${g2(A.variants, 'seeds', 'scan')} and re-checked on fresh cards, seed ${g2(A.variants, 'seeds', 'check')}. The scan column shows the % ahead the stop promised; the re-check column is what it did on new cards.`;
  table($('vart'), ['System', 'Best stop', '% ahead, scan', '% ahead, re-check', 'Went broke', 'Average result', 'Per $100 bet'], rs.map(r => ({
    cls: isYours(r) ? 'you' : null,
    wrap: true, cells: [you(r.title, isYours(r)), (r.stop_after === 1 && r.stop_style === 'next-win' ? 'until first win' : styleLabel(r.stop_style, r.stop_after)), pct(r.scan_ahead_pct), pct(r.ahead_pct), pct(r.broke_pct), avgCell(r), money(r.result_per_100_wagered, true)]
  })));
}
function g2(o, a, b) { return o && o[a] ? o[a][b] : '?'; }

// ---- 6. what could make it positive
const CC = R.counting, RB = R.rebates;
if (CC || RB) {
  show('s-pos');
  const perf = CC && CC.rows.find(r => /^Perfect count, \$5/.test(r.label)), human = CC && CC.rows.find(r => /^Human/.test(r.label));
  const yrs = h => h >= 8766 * 2 ? `${num(h / 8766)} years of nonstop play` : `${num(h)} hours`;
  $('posh').textContent = RB && perf ? `Only money from outside the game turns it positive: a rebate above ${pct(RB.turnover, 2)} of money bet, or counting worth pennies`
    : RB ? `Only a rebate above ${pct(RB.turnover, 2)} of money bet turns it positive` : 'Counting cards is worth pennies';
  $('posc').textContent = `Both routes are measured on real 8-deck shoes. Rebates are paid by the casino, so they are outside money. Counting beats the house only on a small share of hands.`;
  if (CC) {
    show('s-cc');
    $('cch').textContent = perf ? `Perfect card counting earns ${fine(perf.per_shoe)} per shoe; a human count about ${human ? fine(human.per_shoe) : 'nothing'}` : 'Card counting';
    table($('cct'), ['Play', 'Per shoe', 'Per hour', 'Hours to prove it'], CC.rows.map(r => ({wrap: true, cells: [r.label, fine(r.per_shoe), r.per_hour != null ? fine(r.per_hour) : '', r.hours ? (r.est ? '~' : '') + num(Math.round(r.hours)) : r.per_shoe < 0 ? 'never' : '']})));
    $('ccn').textContent = `Dealt ${num(CC.shoes)} shoes at $5 a bet, ${CC.hands_per_hour} hands an hour (${num(CC.hands_per_hour / CC.hands_per_shoe, 2)} shoes). The count is positive on only ${pct(CC.positive_hands_pct, 2)} of hands, in ${pct(CC.shoes_any_pct)} of shoes. "Hours to prove it" is how long you would need to play for the profit to sit three standard errors above zero` +
      (perf && perf.hours ? `: ${yrs(perf.hours)} even with a perfect count` : '') + (human && human.hours ? `; the human count figure is our estimate from its bet frequency.` : '.');
  }
  if (RB) {
    show('s-rb');
    $('rbh').textContent = `A rebate has to beat ${pct(RB.turnover, 2)} of money bet, or ${pct(RB.loss)} of each session's loss`;
    const rows = [{group: 'Break-even rebates for the best-stop strategy'},
      {cells: ['Turnover rebate (share of money bet)', pct(RB.turnover, 2), '']},
      {cells: ['Loss rebate (share of each session’s net loss)', pct(RB.loss), '']}];
    if (RB.with_turnover.length) { rows.push({group: 'Average result per session with a turnover rebate'}); RB.with_turnover.forEach(([k, v, s]) => rows.push({cells: [k, money(v, true), sdev(s)]})); }
    if (RB.with_loss.length) { rows.push({group: 'Average result per session with a loss rebate'}); RB.with_loss.forEach(([k, v, s]) => rows.push({cells: [k, money(v, true), sdev(s)]})); }
    table($('rbt'), ['Offer', 'Result', 'SE'], rows);
    if (RB.ks.length) {
      show('rbkh'); $('rbkh').textContent = 'Loss rebate needed if paid on net loss over many sessions';
      $('rbn').textContent = `If the casino pays only on your net loss across ${num(RB.ks[RB.ks.length - 1].k)} sessions, wins cancel losses and the rebate that breaks even rises to ${pct(RB.ks[RB.ks.length - 1].pct)}. Over a single session it is ${pct(RB.ks[0].pct)}. Based on ${num(RB.sessions)} sessions at ${money(RB.wagered)} bet each.`;
      const box = $('kbars'), svg = box.querySelector('svg'), tip = box.querySelector('.tip'), K = RB.ks;
      function drawK() {
        const W = box.clientWidth, H = box.clientHeight;
        if (!W || !H) return;
        const m = {l: 40, r: 8, t: 22, b: 46}, band = (W - m.l - m.r) / K.length, bw = Math.min(24, band - 8);
        const yt = ticks(0, Math.max(...K.map(k => k.pct)), 4), y1 = yt[yt.length - 1], Y = v => m.t + (y1 - v) / y1 * (H - m.t - m.b), base = Y(0);
        let s = '';
        for (const v of yt) s += `<line class="${v ? 'g' : 'base'}" x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}"/><text class="ax" x="${m.l - 8}" y="${Y(v)}" dy=".35em" text-anchor="end">${v}%</text>`;
        K.forEach((k, i) => {
          const cx = m.l + band * (i + .5), x = cx - bw / 2, y = Y(k.pct), r = Math.min(4, base - y);
          s += `<rect class="bh" data-i="${i}" tabindex="0" x="${m.l + band * i}" y="${m.t - 14}" width="${band}" height="${base - m.t + 14}"/><path class="bar${i === 0 ? ' y' : ''}" d="M${x},${base}V${y + r}Q${x},${y} ${x + r},${y}H${x + bw - r}Q${x + bw},${y} ${x + bw},${y + r}V${base}Z"/>`;
          s += `<text class="lab" x="${cx}" y="${y - 7}" text-anchor="middle">${pct(k.pct)}</text><text class="ax" x="${cx}" y="${H - m.b + 18}" text-anchor="middle">${num(k.k)}</text>`;
        });
        s += `<text class="ax" x="${m.l}" y="${H - 4}">Sessions pooled before the rebate is paid</text>`;
        svg.innerHTML = s; tip.hidden = true;
        svg.querySelectorAll('.bh').forEach(h => {
          const sh = () => { const k = K[+h.dataset.i]; tipText(tip, `${pct(k.pct)} break-even`, `paid on net loss over ${num(k.k)} session${k.k === 1 ? '' : 's'}`, k.loss_periods != null ? `${pct(k.loss_periods)} of those periods end in a net loss` : null); placeTip(tip, +h.getAttribute('x') + band / 2, 8, W); };
          h.addEventListener('pointerenter', sh); h.addEventListener('focus', sh);
          h.addEventListener('pointerleave', () => { tip.hidden = true; }); h.addEventListener('blur', () => { tip.hidden = true; });
        });
      }
      draws.push(drawK); boxes.push(box);
    }
  }
}

// ---- 7. method
{
  const parts = [];
  parts.push('Every session is dealt card by card from a real 8-deck shoe with standard third-card rules, reshuffled at the cut card, and Banker wins pay 0.95 to 1.');
  parts.push('Each experiment uses a fixed random seed, so a run can be repeated exactly.');
  if (LV || V || VR.length) parts.push('A stopping hand is chosen on one set of cards (the scan), then re-checked on a different seed so it is not fitted to the cards that picked it.');
  parts.push('Every ± is one standard error of the average, the spread of session results divided by the square root of the number of sessions; a gap smaller than about two of them is noise.');
  $('method').textContent = parts.join(' ');
  $('foot').textContent = `Bankroll $1,000, $5 base bet, $5 minimum.${A.generated ? ' Simulated ' + A.generated + '.' : ''} Built by experiments/build_analysis_report.py from results/analysis.json and research/results.json.`;
  show('s-method');
}

const ro = new ResizeObserver(() => draws.forEach(d => d()));
boxes.forEach(b => ro.observe(b));
}
"""


def build(data, research):
    subset = research_subset(research)
    def emb(o):
        return json.dumps(o, separators=(",", ":")).replace("</", "<\\/")
    js = JS.replace("/*__A__*/null", emb(data)).replace("/*__R__*/null", emb(subset))
    # draws/boxes must exist before the first section pushes into them
    js = js.replace("const V = A.validation", "const draws = [], boxes = [];\nconst V = A.validation", 1)
    return ('<title>Stopping rules analysis</title>\n'
            '<meta name="claude:viewport-fit-sides" content="cover">\n'
            '<link rel="preconnect" href="https://fonts.googleapis.com">\n'
            '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
            '<link href="https://fonts.googleapis.com/css2?family=Inter+Tight:wght@600&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">\n'
            f'<style>{CSS}</style>\n{BODY}\n<script>{js}</script>\n')


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", default=str(ROOT / "results" / "analysis.json"))
    ap.add_argument("--research", default=str(ROOT / "research" / "results.json"))
    ap.add_argument("--out", default=str(ROOT / "reports" / "analysis.html"))
    a = ap.parse_args()
    data, research = load(a.data), load(a.research)
    html = build(data, research)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html)
    print(f"wrote {out} ({len(html) // 1024} KB); sections: " +
          ", ".join(k for k in ("stop_scan", "no_stop", "validation", "stop_loss", "max_doubles", "variants") if k in data))


if __name__ == "__main__":
    main()
