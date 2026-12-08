/* The Simulate tab: run thousands of sessions of a strategy and chart how they ended.
   Every run deals fresh random shoes unless a seed is typed in; Compare deals the same fresh
   shoes to every system so they are compared on identical cards. */
(function () {
'use strict';
const {E, $, esc, usd, usdA, int, pct, cls, nice, numOr, showTip, hideTip, ticks, tickUsd, mkSvg, downsample, freshSeed} = Lab;

// ---------- simulate ----------
const SIM_FIELDS = ['sStrat', 'sBase', 'sBank', 'sMaxD', 'sN', 'sShort', 'sMin', 'sMax', 'sStop', 'sStyle', 'sDown', 'sUp', 'sStreak', 'sComm', 'sTie', 'sDecks', 'sCap', 'sSeed'];
function readSimForm(raw) {
  if (raw) return Object.fromEntries(SIM_FIELDS.map(id => [id, $(id).value]));
  const pos = (id, d = null) => { const v = numOr($(id).value); return v != null && v > 0 ? v : d; };
  const key = $('sStrat').value, base = pos('sBase', 5), bank = pos('sBank', 1000);
  const params = {base_bet: base};
  if (key === 'alt-martingale' && pos('sMaxD')) params.max_doubles = Math.floor(pos('sMaxD'));
  const settings = E.settingsOf({
    bankroll: bank, table_min: Math.max(0, numOr($('sMin').value, 0)), table_max: pos('sMax'),
    commission: Math.min(1, Math.max(0, numOr($('sComm').value, 5) / 100)), tie_pays: Math.max(0, numOr($('sTie').value, 8)),
    decks: Math.min(8, Math.max(1, Math.round(numOr($('sDecks').value, 8)))), max_hands: Math.floor(pos('sCap', 100000)),
    when_short: $('sShort').value, stop_after: pos('sStop') ? Math.floor(pos('sStop')) : null, stop_style: $('sStyle').value,
    loss_streak_stop: pos('sStreak') ? Math.floor(pos('sStreak')) : null, loss_limit: pos('sDown'), win_target: pos('sUp'),
  });
  return {key, params, settings, sessions: +$('sN').value || 1000, seed: $('sSeed').value.trim() || freshSeed()};
}
function writeSimForm(v) { if (v) for (const id of SIM_FIELDS) if (v[id] != null && $(id)) $(id).value = v[id]; syncSimForm(); }
function syncSimForm() {
  const key = $('sStrat').value, def = E.STRATEGY[key];
  $('sMaxDWrap').hidden = key !== 'alt-martingale';
  $('simRules').innerHTML = def.rules.map(r => `<li>${esc(r)}</li>`).join('');
  $('rulesTitle').textContent = 'The rules: ' + def.title;
}

const mc = new MessageChannel(), queue = [];
mc.port1.onmessage = () => { const f = queue.shift(); if (f) f(); };
const later = f => { queue.push(f); mc.port2.postMessage(0); };
const SAMPLES = 24;

function study(cfg, job, onTick) {
  return new Promise(resolve => {
    const st = new E.Study(cfg.sessions, cfg.settings), paths = [], def = E.STRATEGY[cfg.key];
    let i = 0;
    const slice = () => {
      if (job.cancel) return resolve(null);
      const t0 = performance.now();
      while (i < cfg.sessions && performance.now() - t0 < 30) {
        const r = E.runSession(def.make(cfg.params), cfg.settings, {seed: `${cfg.seed}:${i}`, path: cfg.paths && i < SAMPLES});
        if (r.path) paths.push({i, ys: r.path, end: r.end, final: r.final});
        st.add(r); i++;
      }
      onTick(i, st, paths);
      if (i < cfg.sessions) later(slice); else resolve({st, paths});
    };
    later(slice);
  });
}

let simJob = null, lastSim = null;
function progress(done, total, hands, label) {
  $('prog').firstChild.style.width = (100 * done / total).toFixed(1) + '%';
  $('progText').textContent = `${label}${int(done)} of ${int(total)} sessions, ${int(hands)} hands dealt`;
}
async function runSim() {
  if (simJob) simJob.cancel = true;
  const cfg = {...readSimForm(), paths: true}, job = {cancel: false};
  simJob = job; $('sStopBtn').disabled = false; $('sRun').textContent = 'Running…';
  Lab.save();
  let last = 0;
  const out = await study(cfg, job, (i, st, paths) => {
    progress(i, cfg.sessions, st.totalHands, '');
    const now = performance.now();
    if (now - last > 350 || i === cfg.sessions) { last = now; renderSim(cfg, st, paths, i < cfg.sessions); }
  });
  if (simJob === job) { simJob = null; $('sStopBtn').disabled = true; $('sRun').textContent = 'Run simulation'; }
  if (out) { lastSim = {cfg, ...out}; Sound.done(); }
  else $('progText').textContent += '. Stopped.';
}

function describe(cfg) {
  const s = cfg.settings, bits = [];
  bits.push(`${int(cfg.sessions)} sessions of ${E.STRATEGY[cfg.key].title}`);
  bits.push(`${usdA(s.bankroll)} bankroll, ${usdA(cfg.params.base_bet)} base bet`);
  bits.push(`table ${usdA(s.table_min)} to ${s.table_max ? usdA(s.table_max) : 'no max'}`);
  const w = [];
  if (s.stop_after) w.push(s.stop_style === 'exact' ? `at hand ${s.stop_after}` : `at the first win from hand ${s.stop_after}`);
  if (s.loss_streak_stop) w.push(`after ${s.loss_streak_stop} losses in a row`);
  if (s.loss_limit) w.push(`if down ${usdA(s.loss_limit)}`);
  if (s.win_target) w.push(`if up ${usdA(s.win_target)}`);
  if (cfg.params.max_doubles) w.push(`(gives up after ${cfg.params.max_doubles} Banker losses)`);
  bits.push(`up to ${int(s.max_hands)} hands each`);
  return bits.join(', ') + (w.length ? '. Walks away ' + w.join(', ') + '.' : '. No walk-away rule.') + ` Fresh random shoes (seed ${cfg.seed}).`;
}

function headline(sm) {
  const avg = sm.mean, loss = usd(-avg, 2);
  if (sm.bustedPct >= 90) return `${pct(sm.bustedPct)} of sessions went broke, after a median of ${int(sm.handsMedian)} hands.`;
  if (avg < 0 && sm.aheadPct >= 50) return `${pct(sm.aheadPct, 0)} of sessions finished ahead, but the average session lost ${loss}.`;
  if (avg < 0) return `The average session lost ${loss}, and ${pct(sm.aheadPct, 0)} finished ahead.`;
  if (avg - 2 * sm.se > 0) return `The average session finished ${usd(avg, 2)} ahead. Check the per $100 figure before trusting it.`;
  return `The average session came out ${usd(avg, 2, true)}, which is within the noise of ±${usd(2 * sm.se, 2)}.`;
}

function renderSim(cfg, st, paths, running) {
  const sm = st.summary(); if (!sm) return;
  $('finding').textContent = headline(sm);
  $('findSub').textContent = describe(cfg) + (running ? ' Still running…' : '');
  const per = sm.per100;
  const tiles = [
    ['Average result per session', `<span class="${cls(sm.mean)}">${usd(sm.mean, 2, true)}</span>`, `95% range ±${usd(1.96 * sm.se, 2)}`],
    ['Sessions that finished ahead', pct(sm.aheadPct), sm.ahead ? `they won ${usd(sm.winMean, 2)} on average` : 'none did'],
    ['Went broke', pct(sm.bustedPct), !sm.busted ? 'no session ran out' : cfg.settings.when_short === 'stop' ? `or couldn't cover the next bet` : `less than the ${usdA(cfg.settings.table_min)} minimum left`],
    ['Result per $100 bet', `<span class="${cls(per)}">${usd(per, 2, true)}</span>`, `house edge on this play: ${sm.edgePct.toFixed(2)}%`],
    ['Median hands played', int(sm.handsMedian), `middle 80%: ${int(sm.handsP10)} to ${int(sm.handsP90)}`],
    ['Average total bet', usdA(sm.wageredMean), `biggest single bet ${usdA(sm.biggest)}`],
  ];
  $('tiles').innerHTML = tiles.map(([k, v, s]) => `<div class="tile"><div class="k">${k}</div><div class="v">${v}</div><div class="s">${s}</div></div>`).join('');
  const reasons = Object.entries(sm.reasons).sort((a, b) => b[1] - a[1]);
  $('reasons').innerHTML = reasons.map(([k, n]) => {
    const p = 100 * n / sm.sessions, bad = E.BUSTED.has(k);
    return `<div class="reason"><span>${esc(E.END_REASONS[k] || k)}</span><span class="num" style="text-align:right">${pct(p)}</span><span class="bar"><i style="width:${Math.max(0.5, p)}%;background:${bad ? 'var(--loss)' : k === 'max_hands' ? 'var(--muted)' : 'var(--gold)'}"></i></span></div>`;
  }).join('');
  lastDraw = {cfg, st, paths, sm};
  drawHist(); drawPaths();
}
let lastDraw = null;

function drawHist() {
  const fig = $('histFig'), W = fig.clientWidth, H = fig.clientHeight;
  if (!lastDraw || !W) return;
  const {st, sm} = lastDraw, n = st.n, vals = st.final.subarray(0, n);
  const sorted = Float64Array.from(vals).sort();
  const lo = sorted[0], max = sorted[n - 1], q = sorted[Math.floor(0.995 * (n - 1))];
  const overflow = n >= 200 && max > q && q - lo >= 0.05 * lastDraw.cfg.settings.bankroll && max - lo > 3 * (q - lo);
  const top = overflow ? q : max;
  const step = nice(Math.max(top - lo, 10) / (W < 520 ? 14 : 28));
  const start = Math.floor(lo / step) * step;
  let nb = Math.max(1, Math.ceil((top - start) / step - 1e-9));
  if (!overflow && start + nb * step <= top) nb++;
  const counts = new Array(nb + (overflow ? 1 : 0)).fill(0);
  for (let i = 0; i < n; i++) { let k = Math.floor((vals[i] - start) / step); if (k >= nb) k = overflow ? nb : nb - 1; counts[Math.max(0, k)]++; }
  const svg = mkSvg(fig), m = {l: 46, r: 14, t: 44, b: 28}, bins = counts.length;
  const bw = (W - m.l - m.r) / bins, maxP = 100 * Math.max(...counts) / n;
  const yt = ticks(0, maxP, 3), yTop = Math.max(maxP, yt[yt.length - 1]);
  const Y = p => m.t + (1 - p / yTop) * (H - m.t - m.b), Xv = v => m.l + (v - start) / step * bw;
  let g = '';
  for (const v of yt) g += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="#24453a"/><text x="${m.l - 8}" y="${Y(v) + 4}" text-anchor="end">${+v.toFixed(2)}%</text>`;
  g += `<defs><pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" fill="var(--gain)" opacity=".45"/><line x1="0" y1="0" x2="0" y2="6" stroke="var(--gain)" stroke-width="3"/></pattern></defs>`;
  counts.forEach((c, k) => {
    if (!c) return;
    const p = 100 * c / n, x = m.l + k * bw, y = Math.min(Y(p), H - m.b - 3), gain = start + k * step >= 0;
    const fill = overflow && k === nb ? 'url(#hatch)' : gain ? 'var(--gain)' : 'var(--loss)';
    g += `<rect x="${(x + 1).toFixed(1)}" y="${y.toFixed(1)}" width="${Math.max(1, bw - 2).toFixed(1)}" height="${(H - m.b - y).toFixed(1)}" rx="${Math.min(3, bw / 4)}" fill="${fill}"/>`;
  });
  const xt = ticks(start, start + nb * step, W < 520 ? 3 : 6);
  for (const v of xt) if (!overflow || Xv(v) < m.l + nb * bw - 30) g += `<text x="${Xv(v)}" y="${H - 8}" text-anchor="middle">${tickUsd(v, xt.step)}</text>`;
  if (overflow) g += `<text x="${m.l + (nb + .5) * bw}" y="${H - 8}" text-anchor="middle">more</text>`;
  const marks = [];
  if (start <= 0 && 0 <= start + nb * step) marks.push({x: Xv(0), label: 'Even', color: '#f4eedb', dash: ''});
  const mx = sm.mean > start + nb * step ? m.l + nb * bw : Xv(sm.mean);
  marks.push({x: mx, label: `Average ${usd(sm.mean, 2, true)}`, color: '#d9b75e', dash: '5 4'});
  marks.forEach((mk, i) => {
    const row = marks.length === 2 && Math.abs(marks[0].x - marks[1].x) < 140 && i === 1 ? 18 : 0;
    const anchor = mk.x < m.l + 70 ? 'start' : mk.x > W - m.r - 70 ? 'end' : 'middle';
    g += `<line x1="${mk.x}" x2="${mk.x}" y1="${m.t - 20 + row}" y2="${H - m.b}" stroke="${mk.color}" stroke-dasharray="${mk.dash}" opacity=".85"/><text x="${mk.x + (anchor === 'start' ? -2 : anchor === 'end' ? 2 : 0)}" y="${m.t - 26 + row}" text-anchor="${anchor}" style="fill:${mk.color}">${mk.label}</text>`;
  });
  counts.forEach((c, k) => { g += `<rect class="hb" data-k="${k}" x="${m.l + k * bw}" y="${m.t}" width="${bw}" height="${H - m.t - m.b}" fill="transparent"/>`; });
  svg.innerHTML = g;
  svg.onpointermove = ev => {
    const r = ev.target.closest && ev.target.closest('.hb'); if (!r) return hideTip();
    const k = +r.dataset.k, c = counts[k];
    const range = overflow && k === nb ? `${usd(start + nb * step, 0, true)} or more` : `${usd(start + k * step, 0, true)} to ${usd(start + (k + 1) * step, 0, true)}`;
    showTip(ev, `${range}<br><b class="num">${int(c)}</b> sessions (${pct(100 * c / n)})`);
  };
  svg.onpointerleave = hideTip;
}

function drawPaths() {
  const fig = $('pathFig'), W = fig.clientWidth, H = fig.clientHeight;
  if (!lastDraw || !W) return;
  const {paths, sm, cfg} = lastDraw;
  const svg = mkSvg(fig), m = {l: 54, r: 16, t: 14, b: 28};
  if (!paths.length) { svg.innerHTML = `<text x="${W / 2}" y="${H / 2}" text-anchor="middle">Waiting for sessions…</text>`; return; }
  const lens = paths.map(p => p.ys.length - 1).sort((a, b) => a - b);
  const p90 = lens[Math.floor(0.9 * (lens.length - 1))];
  const x1 = Math.max(10, Math.min(lens[lens.length - 1], nice(p90 * 1.15)));
  const cut = lens.filter(l => l > x1).length;
  const xsOf = p => { const a = new Array(Math.min(p.ys.length, x1 + 1)); for (let i = 0; i < a.length; i++) a[i] = i; return a; };
  let hi = cfg.settings.bankroll;
  for (const p of paths) for (let i = 0; i <= Math.min(x1, p.ys.length - 1); i++) if (p.ys[i] > hi) hi = p.ys[i];
  const yt = ticks(0, hi, 4); hi = Math.max(hi, yt[yt.length - 1]);
  const X = v => m.l + v / x1 * (W - m.l - m.r), Y = v => m.t + (1 - v / hi) * (H - m.t - m.b);
  const typical = paths.reduce((b, p) => Math.abs(p.ys.length - 1 - sm.handsMedian) < Math.abs(b.ys.length - 1 - sm.handsMedian) ? p : b, paths[0]);
  let g = '';
  for (const v of yt) g += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="#24453a"/><text x="${m.l - 8}" y="${Y(v) + 4}" text-anchor="end">${tickUsd(v, yt.step)}</text>`;
  for (const v of ticks(0, x1, W < 520 ? 3 : 6)) g += `<text x="${X(v)}" y="${H - 8}" text-anchor="middle">${int(v)}</text>`;
  g += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(cfg.settings.bankroll)}" y2="${Y(cfg.settings.bankroll)}" stroke="#f4eedb" stroke-dasharray="4 4" opacity=".5"/>`;
  const line = (p, stroke, w, op) => {
    const pts = downsample(xsOf(p), p.ys, 0, x1, W - m.l - m.r);
    return `<path d="${pts.map((q, i) => `${i ? 'L' : 'M'}${X(q.x).toFixed(1)},${Y(q.y).toFixed(1)}`).join('')}" fill="none" stroke="${stroke}" stroke-width="${w}" opacity="${op}" stroke-linejoin="round"/>`;
  };
  for (const p of paths) if (p !== typical) g += line(p, '#f4eedb', 1.2, .28);
  g += line(typical, '#d9b75e', 2.4, 1);
  for (const p of paths) {
    const L = p.ys.length - 1; if (L > x1) continue;
    const c = p.final < cfg.settings.bankroll ? 'var(--loss)' : p.final > cfg.settings.bankroll ? 'var(--gain)' : '#f4eedb';
    g += `<circle cx="${X(L)}" cy="${Y(p.ys[L])}" r="4" fill="${c}" stroke="var(--panel)" stroke-width="2"/>`;
  }
  g += `<text x="${W - m.r}" y="${Y(cfg.settings.bankroll) - 8}" text-anchor="end">Start ${usdA(cfg.settings.bankroll)}</text>`;
  g += `<line id="pX" y1="${m.t}" y2="${H - m.b}" stroke="#f4eedb" opacity="0"/><rect x="${m.l}" y="0" width="${W - m.l - m.r}" height="${H}" fill="transparent" id="pHit"/>`;
  svg.innerHTML = g;
  $('pathTitle').textContent = `${paths.length} sample sessions, hand by hand`;
  $('pathNote').textContent = `Dots mark where a session ended: red below the starting bankroll, green above.` + (cut ? ` ${cut} of these sessions ran past hand ${int(x1)} and are cut off at the right edge.` : '');
  const cross = svg.querySelector('#pX');
  svg.querySelector('#pHit').addEventListener('pointermove', ev => {
    const r = svg.getBoundingClientRect(), hand = Math.round(Math.max(0, Math.min(x1, (ev.clientX - r.left - m.l) / (W - m.l - m.r) * x1)));
    cross.setAttribute('x1', X(hand)); cross.setAttribute('x2', X(hand)); cross.setAttribute('opacity', '.35');
    const alive = paths.filter(p => p.ys.length - 1 > hand).length;
    const tv = typical.ys[Math.min(hand, typical.ys.length - 1)];
    showTip(ev, `Hand ${int(hand)}<br>${alive} of ${paths.length} still playing<br>Gold session: <b class="num">${usd(tv)}</b>`);
  });
  svg.querySelector('#pHit').addEventListener('pointerleave', () => { cross.setAttribute('opacity', '0'); hideTip(); });
}

// ---------- compare all ----------
let cmpJob = null;
async function runCompare() {
  if (cmpJob) { cmpJob.cancel = true; return; }
  const base = readSimForm(), job = {cancel: false}, rows = [];
  cmpJob = job; $('cmpGo').textContent = 'Stop';
  const tbody = $('cmpTable').tBodies[0];
  const draw = () => {
    const done = rows.slice().sort((a, b) => b.sm.per100 - a.sm.per100);
    const worst = Math.max(0.01, ...done.map(r => Math.abs(r.sm.per100)));
    tbody.innerHTML = done.map(r => {
      const w = Math.max(2, 70 * Math.abs(r.sm.per100) / worst);
      return `<tr class="${r.key === base.key ? 'me' : ''}"><td>${esc(r.title)}</td><td>${pct(r.sm.aheadPct)}</td><td class="${cls(r.sm.mean)}">${usd(r.sm.mean, 2, true)}</td><td><span class="mbar"><span class="${cls(r.sm.per100)}">${usd(r.sm.per100, 2, true)}</span><i class="${r.sm.per100 > 0 ? 'g' : ''}" style="width:${w}px"></i></span></td><td>${pct(r.sm.bustedPct)}</td><td>${int(r.sm.handsMedian)}</td></tr>`;
    }).join('') || '<tr><td colspan="6" class="empty">Running…</td></tr>';
  };
  draw();
  for (let k = 0; k < E.STRATEGIES.length && !job.cancel; k++) {
    const def = E.STRATEGIES[k];
    const params = {base_bet: base.params.base_bet};
    if (def.key === 'alt-martingale' && base.params.max_doubles) params.max_doubles = base.params.max_doubles;
    const cfg = {...base, key: def.key, params, paths: false};
    const out = await study(cfg, job, (i, st) => progress(i, cfg.sessions, st.totalHands, `Comparing ${k + 1} of 12, ${def.title}: `));
    if (!out) break;
    rows.push({key: def.key, title: def.title, sm: out.st.summary()});
    draw();
  }
  cmpJob = null; $('cmpGo').textContent = 'Compare all 12';
  if (rows.length) {
    const losers = rows.filter(r => r.sm.mean < 0).length, sorted = rows.slice().sort((a, b) => b.sm.per100 - a.sm.per100);
    $('cmpTitle').textContent = `${losers} of ${rows.length} systems lost money on average`;
    Sound.done();
    const few = base.sessions < 10000 ? ` With ${int(base.sessions)} sessions each, expect gaps of a dollar or more per $100 from luck alone; use 10,000 or more for a fair ranking.` : '';
    $('cmpSub').textContent = `Per $100 bet they ranged from ${usd(sorted[0].sm.per100, 2, true)} for ${sorted[0].title} to ${usd(sorted[sorted.length - 1].sm.per100, 2, true)} for ${sorted[sorted.length - 1].title}. Every Banker-only system faces the same 1.06% edge and Player bets 1.24%, so gaps between systems on the same side are luck.` + few + (job.cancel ? ' Stopped early.' : '');
  }
}

$('simForm').addEventListener('submit', e => { e.preventDefault(); Sound.click(); runSim(); });
$('sStopBtn').onclick = () => { if (simJob) simJob.cancel = true; simJob = null; $('sStopBtn').disabled = true; $('sRun').textContent = 'Run simulation'; };
$('sStrat').addEventListener('change', () => { syncSimForm(); Lab.save(); });
SIM_FIELDS.forEach(id => $(id).addEventListener('change', () => Lab.save()));
$('cmpGo').onclick = runCompare;
const PRESETS = [
  ['Your system', {sStrat: 'alt-martingale', sStop: '', sDown: '', sUp: '', sStreak: '', sMaxD: ''}],
  ['Your system, stop at hand 25', {sStrat: 'alt-martingale', sStop: '25', sStyle: 'next-win', sDown: '', sUp: '', sStreak: '', sMaxD: ''}],
  ['Banker martingale, quit at first win', {sStrat: 'banker-martingale', sStop: '1', sStyle: 'next-win', sDown: '', sUp: '', sStreak: ''}],
  ['Flat bets on Banker', {sStrat: 'flat-banker', sStop: '', sDown: '', sUp: '', sStreak: ''}],
];
$('simPresets').innerHTML = PRESETS.map((p, i) => `<button type="button" class="pill" data-i="${i}">${esc(p[0])}</button>`).join('');
$('simPresets').addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; Sound.click(); writeSimForm(PRESETS[+b.dataset.i][1]); runSim(); });


Lab.sim = {readSimForm, writeSimForm, syncSimForm, runSim, redraw() { drawHist(); drawPaths(); }};
})();
