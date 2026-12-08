/* Shared helpers for the website: formatting, storage, tooltip and chart scaffolding. */
(function () {
  'use strict';
  const E = window.Bacc;
  const $ = id => document.getElementById(id);
  const MINUS = '−';
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  function usd(x, dec = 2, signed = false) {
    const a = Math.abs(x), tiny = a < 0.5 * 10 ** -dec;
    const body = a.toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec });
    return (x < 0 && !tiny ? MINUS : signed && x > 0 && !tiny ? '+' : '') + '$' + body;
  }
  const usdA = (x, signed) => usd(x, Math.abs(x) >= 10000 || Number.isInteger(Math.round(x * 100) / 100) ? 0 : 2, signed);
  const int = x => Math.round(x).toLocaleString('en-US');
  const hands = n => `${int(n)} hand${Math.round(n) === 1 ? '' : 's'}`;
  const pct = (x, d = 1) => (x > 0 && x < 0.05 && d === 1 ? '<0.1' : x.toFixed(d)) + '%';
  const cls = x => (x > 0.004 ? 'gain' : x < -0.004 ? 'loss' : '');
  function nice(x) { const e = 10 ** Math.floor(Math.log10(x)), f = x / e; return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * e; }
  const numOr = (v, d = null) => { const n = parseFloat(v); return Number.isFinite(n) ? n : d; };
  const freshSeed = () => Math.random().toString(36).slice(2, 8) + Date.now().toString(36).slice(-3);

  function load(key) { try { return JSON.parse(localStorage.getItem(key) || 'null'); } catch (e) { return null; } }
  function store(key, v) { try { localStorage.setItem(key, JSON.stringify(v)); } catch (e) { /* private mode */ } }

  // ---- tooltip ----
  const tip = $('tip');
  function showTip(ev, html) {
    tip.innerHTML = html; tip.hidden = false;
    const w = tip.offsetWidth, h = tip.offsetHeight;
    let x = ev.clientX + 14, y = ev.clientY - h - 12;
    if (x + w > innerWidth - 8) x = ev.clientX - w - 14;
    if (y < 8) y = ev.clientY + 16;
    tip.style.left = Math.max(8, x) + 'px'; tip.style.top = y + 'px';
  }
  const hideTip = () => { tip.hidden = true; };

  // ---- charts ----
  const NS = 'http://www.w3.org/2000/svg';
  function mkSvg(fig) { fig.innerHTML = ''; const s = document.createElementNS(NS, 'svg'); fig.appendChild(s); return s; }
  function ticks(lo, hi, n) {
    const st = nice((hi - lo) / n || 1), out = [];
    for (let v = Math.ceil(lo / st) * st; v <= hi + st * 1e-9; v += st) out.push(+v.toFixed(10));
    out.step = st;
    return out;
  }
  function tickUsd(v, step) {
    const a = Math.abs(v), s = v < 0 && a > 1e-9 ? MINUS : '';
    if (step >= 1e6 && step % 1e6 === 0) return s + '$' + (a / 1e6).toLocaleString('en-US') + 'M';
    if (step >= 1000 && step % 100 === 0) return s + '$' + (a / 1000).toLocaleString('en-US', { maximumFractionDigits: 1 }) + 'K';
    return s + '$' + a.toLocaleString('en-US', { maximumFractionDigits: step < 1 ? 2 : 0 });
  }
  function downsample(xs, ys, x0, x1, px) {     // min and max per pixel column, in order
    const out = [], span = Math.max(1e-9, x1 - x0);
    let col = -1, lo = null, hi = null;
    const flush = () => { if (lo) { if (lo.i <= hi.i) { out.push(lo); if (hi !== lo) out.push(hi); } else { out.push(hi); out.push(lo); } } };
    for (let i = 0; i < xs.length; i++) {
      if (xs[i] > x1) break;
      const c = Math.floor((xs[i] - x0) / span * px);
      const p = { x: xs[i], y: ys[i], i };
      if (c !== col) { flush(); col = c; lo = hi = p; } else { if (p.y < lo.y) lo = p; if (p.y > hi.y) hi = p; }
    }
    flush();
    return out;
  }

  window.Lab = {
    E, $, MINUS, reduced, wait, esc, usd, usdA, int, hands, pct, cls, nice, numOr, freshSeed, load, store,
    showTip, hideTip, NS, mkSvg, ticks, tickUsd, downsample,
    save: () => {},          // play.js replaces this
  };
})();
