/* Baccarat scoreboards ("roads"), computed from the results of the current shoe.
 *
 *   Bead plate    every hand in order, six per column
 *   Big road      a column per run of Banker or Player wins; ties mark the last entry
 *   Big eye boy   derived from the big road: red when it repeats its pattern, blue when it breaks it,
 *   Small road    comparing with the column 1, 2 or 3 back
 *   Cockroach pig
 *
 * Runs longer than six turn right along the bottom (the "dragon tail"). Pure functions, so
 * tests/test_web_roads.py can check them under Node.
 */
(function (root) {
  'use strict';
  const ROWS = 6;

  /* Lay out a sequence of keys on a six-row board: repeats go down, a change starts a new column,
     and a run blocked by the bottom or by a used cell turns right. Returns [{x, y}]. */
  function place(keys, rows = ROWS) {
    const used = new Set(), out = [];
    let startX = -1, x = 0, y = 0, prev = null, turned = false;
    for (const k of keys) {
      if (k !== prev) {
        startX++;
        while (used.has(startX + ',0')) startX++;
        x = startX; y = 0; turned = false; prev = k;
      } else if (!turned && y + 1 < rows && !used.has(x + ',' + (y + 1))) {
        y++;
      } else {
        x++; turned = true;
      }
      used.add(x + ',' + y);
      out.push({ x, y });
    }
    return out;
  }

  /* entries: [{o: 'B' | 'P' | 'T', pp, bp}] -> big road cells with their tie counts. */
  function bigRoad(entries) {
    const items = [];
    let leadTies = 0;
    for (const e of entries) {
      if (e.o === 'T') { if (items.length) items[items.length - 1].ties++; else leadTies++; continue; }
      items.push({ o: e.o, ties: 0, pp: !!e.pp, bp: !!e.bp });
    }
    const pos = place(items.map(i => i.o));
    items.forEach((it, i) => { it.x = pos[i].x; it.y = pos[i].y; });
    return { items, leadTies };
  }

  /* Lengths of the big road's columns (runs), ignoring the dragon-tail drawing. */
  function columns(entries) {
    const cols = [];
    let prev = null;
    for (const e of entries) {
      if (e.o === 'T') continue;
      if (e.o !== prev) { cols.push(1); prev = e.o; } else cols[cols.length - 1]++;
    }
    return cols;
  }

  /* The mark a derived road adds for the newest big road entry ('R' red, 'U' blue), or null.
     k = 1 big eye boy, 2 small road, 3 cockroach pig. */
  function derivedNext(cols, k) {
    const c = cols.length - 1;
    if (c < 0) return null;
    const r = cols[c] - 1;
    if (c < k || (c === k && r < 1)) return null;
    if (r === 0) return cols[c - 1] === cols[c - 1 - k] ? 'R' : 'U';
    return r === cols[c - k] ? 'U' : 'R';
  }

  function derived(entries, k) {
    const marks = [], cols = [];
    let prev = null;
    for (const e of entries) {
      if (e.o === 'T') continue;
      if (e.o !== prev) { cols.push(1); prev = e.o; } else cols[cols.length - 1]++;
      const m = derivedNext(cols, k);
      if (m) marks.push(m);
    }
    const pos = place(marks);
    return marks.map((m, i) => ({ m, x: pos[i].x, y: pos[i].y }));
  }

  /* What each derived road would add if `side` ('B' or 'P') won the next hand. */
  function ask(entries, side) {
    const cols = columns(entries);
    let last = null;
    for (let i = entries.length - 1; i >= 0; i--) if (entries[i].o !== 'T') { last = entries[i].o; break; }
    if (last === side) cols[cols.length - 1]++; else cols.push(1);
    return { bigEye: derivedNext(cols, 1), small: derivedNext(cols, 2), cockroach: derivedNext(cols, 3) };
  }

  function bead(entries) {
    return entries.map((e, i) => Object.assign({}, e, { x: Math.floor(i / ROWS), y: i % ROWS }));
  }

  function tally(entries) {
    const t = { B: 0, P: 0, T: 0, pp: 0, bp: 0, nat: 0, n: entries.length, streak: 0, streakSide: null };
    for (const e of entries) { t[e.o]++; if (e.pp) t.pp++; if (e.bp) t.bp++; if (e.nat) t.nat++; }
    for (let i = entries.length - 1; i >= 0; i--) {
      const o = entries[i].o;
      if (o === 'T') continue;
      if (!t.streakSide) t.streakSide = o;
      if (o !== t.streakSide) break;
      t.streak++;
    }
    return t;
  }

  const api = { ROWS, place, bigRoad, columns, derivedNext, derived, ask, bead, tally };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.Roads = api;
})(typeof self !== 'undefined' ? self : this);
