/* Drawing for the table: playing cards, casino chips, the curved betting areas and the scoreboards.
   Everything is SVG markup built from data, drawn at the real pixel size of its box. */
(function () {
  'use strict';
  const E = window.Bacc;

  // ---------------------------------------------------------------- cards
  const RED = '#c3172d', BLACK = '#17171b';
  const PIP = {   // pip centres on a 100 x 140 card; y > 70 pips are drawn upside down
    1: [[50, 70]],
    2: [[50, 30], [50, 110]],
    3: [[50, 30], [50, 70], [50, 110]],
    4: [[31, 30], [69, 30], [31, 110], [69, 110]],
    5: [[31, 30], [69, 30], [50, 70], [31, 110], [69, 110]],
    6: [[31, 30], [69, 30], [31, 70], [69, 70], [31, 110], [69, 110]],
    7: [[31, 30], [69, 30], [50, 50], [31, 70], [69, 70], [31, 110], [69, 110]],
    8: [[31, 30], [69, 30], [50, 50], [31, 70], [69, 70], [50, 90], [31, 110], [69, 110]],
    9: [[31, 30], [69, 30], [31, 56.7], [69, 56.7], [50, 70], [31, 83.3], [69, 83.3], [31, 110], [69, 110]],
    10: [[31, 30], [69, 30], [50, 43.3], [31, 56.7], [69, 56.7], [31, 83.3], [69, 83.3], [50, 96.7], [31, 110], [69, 110]],
  };
  const use = (suit, x, y, s, flip) => `<use href="#su${suit}" x="${x - s / 2}" y="${y - s / 2}" width="${s}" height="${s}"${flip ? ` transform="rotate(180 ${x} ${y})"` : ''}/>`;

  function cardFace(code) {
    const suit = E.cardSuit(code), rank = (code % 13) + 1, label = E.cardRank(code);
    const col = suit === 1 || suit === 2 ? RED : BLACK;
    const idxSize = label.length > 1 ? 17 : 21;
    const index = `<text x="12" y="23" text-anchor="middle" font-family="Inter,system-ui,sans-serif" font-weight="700" font-size="${idxSize}" letter-spacing="-1">${label}</text>${use(suit, 12, 34, 12)}`;
    let mid = '';
    if (rank > 10) {
      const tint = col === RED ? '#fbece6' : '#eceef3';
      mid = `<rect x="23" y="22" width="54" height="96" rx="4" fill="${tint}" stroke="${col}" stroke-width="1.4"/>`
        + `<rect x="26.5" y="25.5" width="47" height="89" rx="2.5" fill="none" stroke="${col}" stroke-width=".6" opacity=".6"/>`
        + `<text x="50" y="73" text-anchor="middle" dominant-baseline="central" font-family="Cinzel,Georgia,serif" font-weight="700" font-size="44">${label}</text>`
        + use(suit, 50, 38, 14) + use(suit, 50, 104, 14, true);
    } else {
      const s = rank === 1 ? 46 : 19;
      mid = PIP[rank].map(([x, y]) => use(suit, x, y, s, y > 70)).join('');
    }
    return `<svg viewBox="0 0 100 140" aria-hidden="true"><rect x="1" y="1" width="98" height="138" rx="9" fill="#fffdf6" stroke="#d6cfbd"/>`
      + `<g fill="${col}">${index}<g transform="rotate(180 50 70)">${index}</g>${mid}</g></svg>`;
  }

  const cardBack = () => `<svg viewBox="0 0 100 140" aria-hidden="true"><rect x="1" y="1" width="98" height="138" rx="9" fill="#fffdf6" stroke="#d6cfbd"/>`
    + `<rect x="7" y="7" width="86" height="126" rx="5" fill="url(#backPat)"/>`
    + `<rect x="7" y="7" width="86" height="126" rx="5" fill="none" stroke="#e9cf8a" stroke-width="1.6"/>`
    + `<rect x="12" y="12" width="76" height="116" rx="3" fill="none" stroke="#e9cf8a" stroke-width=".7" opacity=".7"/>`
    + `<circle cx="50" cy="70" r="13" fill="#7a1522" stroke="#e9cf8a" stroke-width="1.2"/><use href="#su0" x="42" y="62" width="16" height="16" fill="#e9cf8a"/></svg>`;

  /* A card that can sit face down and flip over. third = drawn sideways, as dealers place it. */
  function cardHTML(code, { third = false, up = false } = {}) {
    const inner = `<div class="c3d${up ? ' up' : ''}"><div class="cf back">${cardBack()}</div><div class="cf front">${cardFace(code)}</div></div>`;
    return `<div class="cw${third ? ' third' : ''}"><div class="rot">${inner}</div></div>`;
  }

  // ---------------------------------------------------------------- chips
  const CHIP = {        // value: [body, text on the inlay]
    1: ['#f1ece0', '#1d4f9c'], 5: ['#c8312b', '#c8312b'], 10: ['#2563c9', '#2563c9'], 25: ['#1d8a4a', '#1d8a4a'],
    50: ['#e07a1f', '#c4620f'], 100: ['#1f1f22', '#1f1f22'], 500: ['#6b37ad', '#6b37ad'], 1000: ['#d6a531', '#8a6410'],
  };
  const DENOMS = [1000, 500, 100, 50, 25, 10, 5, 1];
  const RACK = [1, 5, 10, 25, 50];
  const chipLabel = v => (v >= 1000 ? +(v / 1000).toFixed(2) + 'K' : String(+(+v).toFixed(2)));

  function chipInner(v, custom) {
    const [body, ink] = custom ? ['#23235c', '#23235c'] : CHIP[v] || CHIP[1];
    const label = custom ? (v ? chipLabel(v) : 'ANY') : chipLabel(v);
    const fs = label.length <= 2 ? 30 : label.length === 3 ? 25 : label.length === 4 ? 20 : 16;
    const edge = custom ? '#f1d27a' : '#fbf6e8';
    return `<circle cx="50" cy="50" r="48" fill="${body}"/>`
      + `<circle cx="50" cy="50" r="41.5" fill="none" stroke="${edge}" stroke-width="12" stroke-dasharray="16.3 16.3" transform="rotate(11 50 50)"/>`
      + `<circle cx="50" cy="50" r="47.5" fill="none" stroke="rgba(0,0,0,.3)" stroke-width="1.5"/>`
      + `<circle cx="50" cy="50" r="32" fill="${body}" stroke="rgba(255,255,255,.6)" stroke-width="1.6" stroke-dasharray="2.5 2.5"/>`
      + `<circle cx="50" cy="50" r="27" fill="#f8f2e2"/>`
      + `<text x="50" y="51" text-anchor="middle" dominant-baseline="central" font-family="Inter,system-ui,sans-serif" font-weight="800" font-size="${fs}" fill="${ink}">${label}</text>`;
  }
  const chipSVG = (v, custom) => `<svg viewBox="0 0 100 100" aria-hidden="true">${chipInner(v, custom)}</svg>`;

  function breakdown(amount) {
    let left = Math.floor(amount + 1e-9);
    const out = [];
    for (const d of DENOMS) while (left >= d && out.length < 9) { out.push(d); left -= d; }
    if (!out.length && amount > 0) out.push(1);
    return out.reverse();       // small chips on top
  }

  /* A stack of chips standing at (cx, cy), drawn bottom up. */
  function stackSVG(amount, cx, cy, d, cls = '') {
    const chips = breakdown(amount), step = d * 0.09;
    let g = `<g class="stack ${cls}"><ellipse cx="${cx}" cy="${cy + d * 0.42}" rx="${d * 0.5}" ry="${d * 0.16}" fill="rgba(0,0,0,.35)"/>`;
    chips.forEach((v, i) => {
      const y = cy - d / 2 - i * step;
      g += `<circle cx="${cx}" cy="${y + d / 2 + 2.2}" r="${d / 2}" fill="rgba(0,0,0,.45)"/>`;
      g += `<svg x="${cx - d / 2}" y="${y}" width="${d}" height="${d}" viewBox="0 0 100 100">${chipInner(v, false)}</svg>`;
    });
    return g + '</g>';
  }

  // ---------------------------------------------------------------- betting areas
  const BANDS = [
    { side: 'P', name: 'PLAYER', pays: 'PAYS 1 TO 1', short: '1 TO 1' },
    { side: 'B', name: 'BANKER', pays: 'PAYS 19 TO 20', short: '19 TO 20' },
    { side: 'T', name: 'TIE', pays: 'PAYS 8 TO 1', short: '8 TO 1' },
  ];

  /* Three concentric arcs, Tie nearest the dealer and Player nearest you, as printed on mini-baccarat felt. */
  function betGeometry(W) {
    const narrow = W < 560;
    const t = narrow ? { T: 44, B: 54, P: 58 } : { T: 50, B: 62, P: 70 };
    const phi = (narrow ? 33 : 25) * Math.PI / 180, half = W / 2 - 4;
    const r3 = half / Math.sin(phi), r2 = r3 - t.P, r1 = r2 - t.B, r0 = r1 - t.T;
    const H = Math.ceil(r3 - r0 * Math.cos(phi)) + 8;
    return { narrow, W, H, phi, cx: W / 2, cy: H - 4 - r3, r: { T: [r0, r1], B: [r1, r2], P: [r2, r3] }, d: narrow ? 32 : 40 };
  }
  const pt = (g, r, a) => [g.cx + r * Math.sin(a), g.cy + r * Math.cos(a)];
  const f1 = n => n.toFixed(1);

  /* state: {bets: {P, B, T}, outcome, pays: {side: amount}, anim: bool, locked: bool, won: side} */
  function betAreaSVG(W, state) {
    const g = betGeometry(W);
    let defs = '', body = '', chips = '';
    for (const b of BANDS) {
      const [ri, ro] = g.r[b.side], rm = (ri + ro) / 2, a = g.phi, a2 = g.phi - 0.03;
      const [x1, y1] = pt(g, ro, -a), [x2, y2] = pt(g, ro, a), [x3, y3] = pt(g, ri, a), [x4, y4] = pt(g, ri, -a);
      const d = `M${f1(x1)},${f1(y1)}A${f1(ro)},${f1(ro)} 0 0 0 ${f1(x2)},${f1(y2)}L${f1(x3)},${f1(y3)}A${f1(ri)},${f1(ri)} 0 0 1 ${f1(x4)},${f1(y4)}Z`;
      const [mx1, my1] = pt(g, rm, -a2), [mx2, my2] = pt(g, rm, a2);
      defs += `<path id="arc${b.side}" d="M${f1(mx1)},${f1(my1)}A${f1(rm)},${f1(rm)} 0 0 0 ${f1(mx2)},${f1(my2)}"/>`;
      const won = state.won === b.side;
      const lost = !!state.outcome && state.outcome !== b.side && !(state.outcome === 'T' && b.side !== 'T');
      const bet = lost && !state.anim ? 0 : state.bets[b.side] || 0;   // lost bets are swept once settled
      const right = bet ? `<tspan class="bamt">${Lab.usdA(bet)}</tspan>` : (g.narrow ? b.short : b.pays);
      body += `<path class="band ${b.side}${won ? ' win' : ''}" d="${d}" data-side="${b.side}" tabindex="${state.locked ? -1 : 0}" role="button" aria-label="Bet on ${E.SIDE_NAMES[b.side]}${bet ? ', ' + Lab.usdA(bet) + ' on it' : ''}"/>`;
      body += `<text class="blabel${g.narrow ? ' sm' : ''}" dy=".35em"><textPath href="#arc${b.side}" startOffset="21%" text-anchor="middle">${b.name}</textPath></text>`;
      body += `<text class="bpays${bet ? ' has' : ''}${g.narrow ? ' sm' : ''}" dy=".35em"><textPath href="#arc${b.side}" startOffset="79%" text-anchor="middle">${right}</textPath></text>`;
      const [sx, sy] = pt(g, rm, 0);
      if (bet) {
        chips += stackSVG(bet, sx, sy, g.d, lost ? 'fly-out' : state.dropSide === b.side ? 'drop' : '');
        const pay = state.pays && state.pays[b.side];
        if (pay > 0) {
          const [px, py] = pt(g, rm, (g.d * 1.05) / rm);
          chips += stackSVG(pay, px, py, g.d, state.anim ? 'fly-in' : '');
        }
      }
    }
    return { H: g.H, svg: `<svg width="${W}" height="${g.H}" viewBox="0 0 ${W} ${g.H}"><defs>${defs}</defs>${body}${chips}</svg>` };
  }

  // ---------------------------------------------------------------- scoreboards
  const RC = { B: '#d23b2e', P: '#2a62d6', T: '#1f9e5a', R: '#d23b2e', U: '#2a62d6' };

  function grid(cols, rows, cell, major) {
    let g = '';
    for (let i = 0; i <= cols; i++) g += `<line x1="${i * cell}" x2="${i * cell}" y1="0" y2="${rows * cell}" class="${major && i % major ? 'gm' : 'gl'}"/>`;
    for (let j = 0; j <= rows; j++) g += `<line y1="${j * cell}" y2="${j * cell}" x1="0" x2="${cols * cell}" class="${major && j % major ? 'gm' : 'gl'}"/>`;
    return g;
  }
  function board(el, lastX, cell, rows, inner, major) {
    const fit = Math.floor((el.clientWidth || 300) / cell);
    const cols = Math.max(fit, lastX + 3);
    el.innerHTML = `<svg width="${cols * cell}" height="${rows * cell + 1}" viewBox="0 -0.5 ${cols * cell} ${rows * cell + 1}">${grid(cols, rows, cell, major)}${inner}</svg>`;
    el.scrollLeft = el.scrollWidth;
  }
  const pairDots = (e, cx, cy, r) => (e.bp ? `<circle cx="${cx - r * 0.72}" cy="${cy - r * 0.72}" r="${r * 0.3}" fill="${RC.B}" stroke="#fff" stroke-width="1"/>` : '')
    + (e.pp ? `<circle cx="${cx + r * 0.72}" cy="${cy + r * 0.72}" r="${r * 0.3}" fill="${RC.P}" stroke="#fff" stroke-width="1"/>` : '');

  function drawBead(el, entries, cell) {
    const items = Roads.bead(entries);
    let s = '';
    for (const e of items) {
      const cx = (e.x + 0.5) * cell, cy = (e.y + 0.5) * cell, r = cell * 0.42;
      s += `<circle cx="${cx}" cy="${cy}" r="${r}" fill="${RC[e.o]}"/><text x="${cx}" y="${cy}" dy=".35em" text-anchor="middle" class="bt" font-size="${cell * 0.46}">${e.o}</text>${pairDots(e, cx, cy, r)}`;
    }
    board(el, items.length ? items[items.length - 1].x : 0, cell, 6, s);
  }
  function drawBig(el, entries, cell) {
    const big = Roads.bigRoad(entries);
    let s = '', lastX = 0;
    if (!big.items.length && big.leadTies) s += `<line x1="${cell * 0.2}" y1="${cell * 0.8}" x2="${cell * 0.8}" y2="${cell * 0.2}" stroke="${RC.T}" stroke-width="2.4" stroke-linecap="round"/>`;
    big.items.forEach((e, i) => {
      const cx = (e.x + 0.5) * cell, cy = (e.y + 0.5) * cell, r = cell * 0.36;
      const ties = e.ties + (i === 0 ? big.leadTies : 0);
      lastX = Math.max(lastX, e.x);
      s += `<circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="${RC[e.o]}" stroke-width="${cell * 0.11}"/>`;
      if (ties) s += `<line x1="${cx - r}" y1="${cy + r}" x2="${cx + r}" y2="${cy - r}" stroke="${RC.T}" stroke-width="2.2" stroke-linecap="round"/>`;
      if (ties > 1) s += `<text x="${cx}" y="${cy}" dy=".35em" text-anchor="middle" class="tn" font-size="${cell * 0.42}">${ties}</text>`;
      s += pairDots(e, cx, cy, r);
    });
    board(el, lastX, cell, 6, s);
  }
  function mark(kind, m, cx, cy, cell) {
    const r = cell * 0.36, c = RC[m];
    if (kind === 1) return `<circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="${c}" stroke-width="${cell * 0.15}"/>`;
    if (kind === 2) return `<circle cx="${cx}" cy="${cy}" r="${r}" fill="${c}"/>`;
    return `<line x1="${cx - r}" y1="${cy + r}" x2="${cx + r}" y2="${cy - r}" stroke="${c}" stroke-width="${cell * 0.2}" stroke-linecap="round"/>`;
  }
  function drawDerived(el, entries, kind, cell) {
    const marks = Roads.derived(entries, kind);
    const s = marks.map(e => mark(kind, e.m, (e.x + 0.5) * cell, (e.y + 0.5) * cell, cell)).join('');
    board(el, marks.length ? Math.max(...marks.map(e => e.x)) : 0, cell, 6, s, 2);
  }
  function drawStrip(el, entries, cell) {
    const fit = Math.max(8, Math.floor((el.clientWidth || 300) / cell));
    const last = entries.slice(-fit);
    let s = '';
    last.forEach((e, i) => {
      const cx = (i + 0.5) * cell, cy = cell / 2;
      s += `<circle cx="${cx}" cy="${cy}" r="${cell * 0.4}" fill="${RC[e.o]}"/><text x="${cx}" y="${cy}" dy=".35em" text-anchor="middle" class="bt" font-size="${cell * 0.44}">${e.o}</text>`;
    });
    el.innerHTML = `<svg width="${fit * cell}" height="${cell}" viewBox="0 0 ${fit * cell} ${cell}">${grid(fit, 1, cell)}${s}</svg>`;
  }
  const askIcon = (kind, m, size = 18) => (m
    ? `<svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" aria-label="${m === 'R' ? 'red' : 'blue'}">${mark(kind, m, size / 2, size / 2, size)}</svg>`
    : `<span class="na" title="Not started yet">–</span>`);

  window.Table = {
    cardHTML, cardFace, cardBack, chipSVG, chipLabel, RACK, breakdown, betAreaSVG, betGeometry,
    drawBead, drawBig, drawDerived, drawStrip, askIcon, RC,
  };
})();
