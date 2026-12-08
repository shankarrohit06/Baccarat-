/* The Play tab: the table, the demo balance, autoplay, the scoreboards and full screen. */
(function () {
  'use strict';
  const { E, $, reduced, wait, esc, usd, usdA, int, hands, cls, numOr, load, store, showTip, hideTip, mkSvg, ticks, tickUsd, downsample } = Lab;
  const T = window.Table, R = window.Roads, SND = window.Sound;
  const RULES = E.settingsOf({});
  const KEY = 'baccarat-lab-v2';
  const SIDES = ['P', 'B', 'T'];
  const PACE = {          // milliseconds for each step of a hand
    slow: { card: 720, flip: 520, look: 900, draw: 850, end: 450, shuffle: 1500 },
    normal: { card: 430, flip: 400, look: 520, draw: 480, end: 300, shuffle: 1100 },
    fast: { card: 190, flip: 220, look: 220, draw: 200, end: 120, shuffle: 600 },
  };
  const zero = () => ({ P: 0, B: 0, T: 0 });
  const total = b => (b ? E.round2(b.P + b.B + b.T) : 0);
  const blankStats = () => ({ hands: 0, wagered: 0, net: 0, wins: 0, losses: 0, pushes: 0, biggest: 0, streak: 0, longest: 0 });
  const newShoe = () => new E.Shoe(8, E.rngFrom('table:' + Date.now() + ':' + Math.random()));
  const MIN_CHIP = 1;

  const S = {
    balance: 100, start: 100, refills: 0, topped: 0,
    hx: [0], hy: [100], refillAt: [],
    stats: blankStats(), log: [], road: [], lastHand: null, fresh: false,
    pending: zero(), undo: [], lastBets: null,
    chip: 5, custom: null, chipCustom: false,
    auto: { key: 'alt-martingale', base: 1, speed: 'watch', stop: '', down: '', up: '' },
    prefs: { sound: true, vol: 0.7, pace: 'slow' },
    sim: null,
  };
  let shoe = newShoe();
  let busy = false, autoRun = null, animToken = 0;
  let view = { bets: S.pending, outcome: null, pays: null, anim: false, won: null, dropSide: null };

  // ------------------------------------------------------------ saving
  function snapshot() {
    const keep = 1500, n = S.hx.length, step = Math.max(1, Math.ceil(n / keep)), hx = [], hy = [];
    for (let i = 0; i < n; i += step) { hx.push(S.hx[i]); hy.push(S.hy[i]); }
    if (hx[hx.length - 1] !== S.hx[n - 1] || hy[hy.length - 1] !== S.hy[n - 1]) { hx.push(S.hx[n - 1]); hy.push(S.hy[n - 1]); }
    return {
      v: 2, balance: S.balance, start: S.start, refills: S.refills, topped: S.topped, hx, hy, refillAt: S.refillAt,
      stats: S.stats, log: S.log.slice(0, 60), road: S.road, lastHand: S.lastHand, fresh: S.fresh,
      shoe: { cards: Array.from(shoe.cards), pos: shoe.pos },
      lastBets: S.lastBets, chip: S.chip, custom: S.custom, chipCustom: S.chipCustom,
      auto: S.auto, prefs: S.prefs, sim: Lab.sim.readSimForm(true),
    };
  }
  let saveT = 0;
  function save() { dirty = true; clearTimeout(saveT); saveT = setTimeout(() => { dirty = false; store(KEY, snapshot()); }, 400); }
  // a save still waiting on its timer must not be lost when the tab is closed or hidden
  let dirty = false;
  const flush = () => { if (dirty) { clearTimeout(saveT); dirty = false; store(KEY, snapshot()); } };
  addEventListener('pagehide', flush);
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') flush(); });
  Lab.save = save;
  function restore(d) {
    if (!d || d.v !== 2 || !Number.isFinite(d.balance)) return false;
    for (const k of ['balance', 'start', 'refills', 'topped', 'hx', 'hy', 'refillAt', 'log', 'road', 'lastHand', 'fresh', 'lastBets', 'custom', 'chipCustom']) if (d[k] !== undefined) S[k] = d[k];
    S.stats = Object.assign(blankStats(), d.stats);
    if (T.RACK.includes(d.chip)) S.chip = d.chip;
    Object.assign(S.auto, d.auto || {});
    Object.assign(S.prefs, d.prefs || {});
    S.sim = d.sim || null;
    if (d.shoe && Array.isArray(d.shoe.cards) && d.shoe.cards.length === shoe.cards.length) { shoe.cards.set(d.shoe.cards); shoe.pos = d.shoe.pos; }
    else S.road = [];
    return true;
  }

  // ------------------------------------------------------------ small UI helpers
  const hint = t => { $('hint').textContent = t; };
  const chipValue = () => (S.chipCustom ? S.custom : S.chip);
  function setVerdict(a, b, c, side, cl) {
    const v1 = $('v1'); v1.textContent = a; v1.className = 'v1 ' + (side || '');
    $('v2').textContent = b || '';
    const v3 = $('v3'); v3.textContent = c || '';
    v3.className = 'v3 num' + (c ? ' ' + (cl || 'even') + ' show' : '');
  }
  function setTot(side, v) {
    const el = $('tot' + side);
    el.textContent = v == null ? '–' : v;
    if (v != null && !reduced) { el.classList.remove('pop'); void el.offsetWidth; el.classList.add('pop'); }
  }
  const handTotal = cards => cards.reduce((t, c) => t + E.VALUE[c], 0) % 10;

  // ------------------------------------------------------------ the table
  function drawTable() {
    const el = $('betArea'), W = el.clientWidth;
    if (!W) return;
    const lock = busy || !!autoRun;
    el.innerHTML = T.betAreaSVG(W, Object.assign({}, view, { locked: lock })).svg;
    el.classList.toggle('locked', lock);
    view.dropSide = null;
  }
  function showView(next, animMs) {
    view = Object.assign({ bets: zero(), outcome: null, pays: null, anim: false, won: null, dropSide: null }, next);
    drawTable();
    if (view.anim) {
      const tok = ++animToken;
      setTimeout(() => { if (tok === animToken) { view.anim = false; drawTable(); } }, animMs || 800);
    }
  }
  function showFlat(h) {
    $('cardsP').innerHTML = h.pc.map((c, i) => T.cardHTML(c, { third: i === 2, up: true })).join('');
    $('cardsB').innerHTML = h.bc.map((c, i) => T.cardHTML(c, { third: i === 2, up: true })).join('');
    $('totP').textContent = h.pt; $('totB').textContent = h.bt;
  }
  function aim(cw) {      // cards travel from the shoe
    const s = document.querySelector('.shoe svg');
    if (!s) return;
    const a = s.getBoundingClientRect(), b = cw.getBoundingClientRect();
    cw.style.setProperty('--fx', (a.left + a.width * 0.25 - b.left) + 'px');
    cw.style.setProperty('--fy', (a.top + a.height * 0.4 - b.top) + 'px');
  }
  function bankerWhy(bt, p3) {
    if (p3 == null) return `Banker has ${bt} and draws on 0 to 5`;
    return `Banker has ${bt}; Player's third card is ${E.VALUE[p3]}`;
  }

  async function maybeShuffle(paceKey) {
    if (!shoe.needsShuffle()) return;
    setVerdict('New shoe', 'Shuffling 8 decks', '', '');
    $('cardsP').innerHTML = ''; $('cardsB').innerHTML = ''; setTot('P', null); setTot('B', null);
    SND.shuffle();
    await wait(PACE[paceKey].shuffle);
  }

  /* Deal one hand the way a dealer does: four cards face down, Player's turned, then Banker's,
     then any third cards, sideways. */
  async function runDeal(h, paceKey) {
    const P = PACE[paceKey], cp = $('cardsP'), cb = $('cardsB');
    cp.innerHTML = ''; cb.innerHTML = ''; setTot('P', null); setTot('B', null);
    setVerdict(h.shuffled ? 'New shoe' : 'No more bets', h.shuffled ? `Burned ${shoe.burned} cards` : '', '', '');
    document.documentElement.style.setProperty('--flip', Math.max(0.18, P.flip / 1000) + 's');
    const place = async (el, code, third) => {
      el.insertAdjacentHTML('beforeend', T.cardHTML(code, { third }));
      const cw = el.lastElementChild;
      if (!reduced) { aim(cw); cw.style.setProperty('--dur', Math.min(P.card * 0.85, 560) + 'ms'); cw.classList.add('slide'); }
      SND.deal();
      await wait(P.card);
      return cw;
    };
    const flip = async (cws, side, v) => {
      for (const cw of cws) { cw.querySelector('.c3d').classList.add('up'); SND.flip(); await wait(110); }
      await wait(P.flip);
      setTot(side, v);
    };
    const p1 = await place(cp, h.pc[0]), b1 = await place(cb, h.bc[0]);
    const p2 = await place(cp, h.pc[1]), b2 = await place(cb, h.bc[1]);
    await wait(P.look * 0.4);
    const pt2 = handTotal(h.pc.slice(0, 2)), bt2 = handTotal(h.bc.slice(0, 2));
    await flip([p1, p2], 'P', pt2);
    setVerdict(`Player ${pt2}`, '', '', 'P');
    await wait(P.look * 0.6);
    await flip([b1, b2], 'B', bt2);
    const natural = pt2 >= 8 || bt2 >= 8;
    if (natural) setVerdict('Natural ' + Math.max(pt2, bt2), 'No more cards are drawn', '', pt2 >= bt2 ? 'P' : 'B');
    else setVerdict(`Player ${pt2}, Banker ${bt2}`, '', '', '');
    await wait(P.look);
    if (h.pc[2] != null) {
      setVerdict('Player draws', `Player has ${pt2} and draws on 0 to 5`, '', 'P');
      await wait(P.draw * 0.5);
      const c = await place(cp, h.pc[2], true);
      await flip([c], 'P', h.pt);
      await wait(P.look * 0.6);
    } else if (!natural) { setVerdict('Player stands', `Player has ${pt2}`, '', 'P'); await wait(P.draw * 0.6); }
    if (h.bc[2] != null) {
      setVerdict('Banker draws', bankerWhy(bt2, h.pc[2]), '', 'B');
      await wait(P.draw * 0.5);
      const c = await place(cb, h.bc[2], true);
      await flip([c], 'B', h.bt);
      await wait(P.look * 0.6);
    } else if (!natural) { setVerdict('Banker stands', `Banker has ${bt2}`, '', 'B'); await wait(P.draw * 0.6); }
    await wait(P.end);
  }

  function verdictFor(h, net, bet) {
    const head = h.outcome === 'T' ? 'Tie' : E.SIDE_NAMES[h.outcome] + ' wins';
    const nat = h.pc.length === 2 && h.bc.length === 2 && (h.pt >= 8 || h.bt >= 8) ? ', natural' : '';
    const line = `${Math.max(h.pt, h.bt)} to ${Math.min(h.pt, h.bt)}${nat}`;
    const res = bet ? (net === 0 ? 'Push, bet returned' : usd(net, 2, true)) : '';
    setVerdict(head, line, res, h.outcome, cls(net));
  }

  // ------------------------------------------------------------ money
  function record(h, bet, net, sides) {
    if (h.shuffled) S.road = [];
    const pp = h.pc[0] % 13 === h.pc[1] % 13, bp = h.bc[0] % 13 === h.bc[1] % 13;
    const nat = h.pc.length === 2 && h.bc.length === 2 && (h.pt >= 8 || h.bt >= 8);
    S.road.push({ o: h.outcome, pp, bp, nat });
    S.lastHand = { pc: h.pc, bc: h.bc, pt: h.pt, bt: h.bt, outcome: h.outcome };
    S.fresh = false;
    S.balance = E.round2(S.balance + net);
    const st = S.stats;
    st.hands++; st.wagered = E.round2(st.wagered + bet); st.net = E.round2(st.net + net);
    if (bet > st.biggest) st.biggest = bet;
    if (net > 0) { st.wins++; st.streak = 0; } else if (net < 0) { st.losses++; st.streak++; st.longest = Math.max(st.longest, st.streak); } else st.pushes++;
    S.hx.push(st.hands); S.hy.push(S.balance);
    if (S.hx.length > 8000) {
      const hx = [], hy = [];
      for (let i = 0; i < S.hx.length; i += 2) { hx.push(S.hx[i]); hy.push(S.hy[i]); }
      if (hx[hx.length - 1] !== st.hands) { hx.push(st.hands); hy.push(S.balance); }
      S.hx = hx; S.hy = hy;
    }
    S.log.unshift({ n: st.hands, o: h.outcome, pt: h.pt, bt: h.bt, bet, sides, net, bal: S.balance });
    if (S.log.length > 60) S.log.length = 60;
  }

  /* A fresh, shuffled 8-deck shoe and an empty scoreboard. With `clearTable` the cards on the felt
     go too (a reset you asked for); an automatic refill leaves the last hand on show. */
  function resetShoe(clearTable) {
    shoe.shuffle();
    S.road = [];
    if (!clearTable) return;
    S.lastHand = null; S.fresh = true;
    $('cardsP').innerHTML = ''; $('cardsB').innerHTML = '';
    setTot('P', null); setTot('B', null);
    setVerdict('New shoe', `Shuffled 8 decks, burned ${shoe.burned} cards`, '', '');
  }

  /* Out of money: put the balance back to the starting amount and shuffle a new shoe.
     P&L keeps counting. */
  function refill(quiet) {
    const add = E.round2(S.start - S.balance);
    if (add <= 0) return false;
    resetShoe(false);
    S.refills++; S.topped = E.round2(S.topped + add); S.balance = S.start;
    S.refillAt.push(S.stats.hands);
    S.hx.push(S.stats.hands); S.hy.push(S.balance);
    S.log.unshift({ refill: true, n: S.stats.hands, add, bal: S.balance });
    if (S.log.length > 60) S.log.length = 60;
    if (!quiet) { SND.broke(); setTimeout(() => SND.chips(6), 800); setTimeout(() => SND.shuffle(), 1500); }
    return true;
  }
  function payoutsFor(bets, outcome) {
    let net = 0;
    const pays = zero();
    for (const s of SIDES) if (bets[s]) { const n = E.payout(s, bets[s], outcome, RULES); net += n; if (n > 0) pays[s] = E.round2(n); }
    return { net: E.round2(net), pays };
  }
  function settleSounds(net, bet, pays) {
    if (!bet) return;
    if (net > 0) { SND.win(pays.T > 0 || net >= 2 * bet); setTimeout(() => SND.chips(5), 420); }
    else if (net < 0) SND.lose();
    else SND.push();
  }

  // ------------------------------------------------------------ betting by hand
  function addChip(side) {
    if (busy || autoRun) return;
    const v = chipValue();
    if (!v) { openCustom(true); return; }
    if (view.bets !== S.pending) showView({ bets: S.pending });
    const t = total(S.pending);
    if (t + v > S.balance + 1e-9) { hint(`Not enough balance for another ${usdA(v)} chip. You have ${usd(S.balance)}.`); SND.blip(false); return; }
    S.pending[side] = E.round2(S.pending[side] + v);
    S.undo.push([side, v]);
    view.dropSide = side;
    SND.chip();
    hint(`${usdA(total(S.pending))} on the table. Deal when ready.`);
    afterBetChange();
  }
  function setPending(bets, msg) {
    S.pending = bets; S.undo = SIDES.filter(s => bets[s]).map(s => [s, bets[s]]);
    showView({ bets: S.pending });
    hint(msg);
    afterBetChange();
  }
  function afterBetChange() { drawTable(); setControls(); renderFsBets(); }

  async function dealManual() {
    if (busy || autoRun) return;
    const bets = Object.assign({}, S.pending), t = total(bets);
    if (!t) { hint('Pick a chip and tap Player, Banker or Tie first.'); SND.blip(false); return; }
    if (t > S.balance + 1e-9) { hint('Those bets are more than your balance.'); return; }
    busy = true; hideTip(); closeCustom();
    showView({ bets }); setControls();
    await maybeShuffle(S.prefs.pace);
    const h = {}; E.deal(shoe, h);
    await runDeal(h, S.prefs.pace);
    const { net, pays } = payoutsFor(bets, h.outcome);
    record(h, t, net, SIDES.filter(s => bets[s]).join('+'));
    verdictFor(h, net, t);
    showView({ bets, outcome: h.outcome, pays, anim: true, won: h.outcome }, 900);
    settleSounds(net, t, pays);
    S.lastBets = bets; S.pending = zero(); S.undo = [];
    busy = false;
    if (S.balance < MIN_CHIP && refill()) {
      hint(`Out of money. Your balance is back to ${usdA(S.start)} (refill ${S.refills}) and the shoe is freshly shuffled. Your P&L still counts it.`);
    } else hint('Add chips for the next hand, or Rebet or Double.');
    renderAll(); save();
  }

  // ------------------------------------------------------------ autoplay
  function readAutoForm() {
    S.auto = { key: $('aStrat').value, base: numOr($('aBase').value, 1), speed: S.auto.speed, stop: $('aStop').value, down: $('aDown').value, up: $('aUp').value };
  }
  function writeAutoForm() {
    $('aStrat').value = E.STRATEGY[S.auto.key] ? S.auto.key : 'alt-martingale';
    $('aBase').value = S.auto.base; $('aStop').value = S.auto.stop; $('aDown').value = S.auto.down; $('aUp').value = S.auto.up;
    document.querySelectorAll('#aSpeed button').forEach(b => b.setAttribute('aria-pressed', b.dataset.v === S.auto.speed));
    $('aRule').textContent = E.STRATEGY[$('aStrat').value].rules.slice(0, 3).join(' ');
  }
  function startAuto() {
    if (busy) return;
    readAutoForm();
    const base = Math.max(0.01, numOr($('aBase').value, 1)), pos = id => (numOr($(id).value) > 0 ? numOr($(id).value) : null);
    const settings = E.settingsOf({
      bankroll: S.balance, table_min: Math.min(MIN_CHIP, base), max_hands: 1e7,
      stop_after: pos('aStop') ? Math.floor(pos('aStop')) : null, loss_limit: pos('aDown'), win_target: pos('aUp'),
    });
    if (S.balance < settings.table_min) refill(true);
    const def = E.STRATEGY[S.auto.key];
    S.pending = zero(); S.undo = []; closeCustom();
    autoRun = { runner: new E.Runner(def.make({ base_bet: base }), settings), def, startBal: S.balance, stop: false };
    hint(`${def.title} is playing. Stop it any time.`);
    SND.click(); setControls(); save();
    autoLoop();
  }
  function autoStatus(bet) {
    const a = autoRun, r = a.runner, d = E.round2(r.bal - a.startBal);
    $('aStatus').innerHTML = `Hand <b class="num">${int(r.hands + 1)}</b>: <b class="num">${usdA(bet.amount)}</b> on <b>${E.SIDE_NAMES[bet.side]}</b>. This run: <b class="num ${cls(d)}">${usd(d, 2, true)}</b>`;
  }
  async function autoLoop() {
    const a = autoRun;
    while (autoRun === a && !a.stop) {
      const speed = S.auto.speed;
      if (speed === 'turbo') {
        const t0 = performance.now();
        let h = null, end = null, last = null, net = 0;
        while (performance.now() - t0 < 14) {
          const bet = a.runner.prepare();
          if (typeof bet === 'string') { end = bet; break; }
          h = {}; E.deal(shoe, h);
          net = a.runner.settle(bet, h.outcome, h).net;
          record(h, bet.amount, net, bet.side);
          last = bet;
        }
        if (h) {
          showFlat(h); verdictFor(h, net, last.amount);
          const bets = zero(); bets[last.side] = last.amount;
          showView({ bets, outcome: h.outcome, won: h.outcome, pays: payoutsFor(bets, h.outcome).pays });
          renderAll();
          $('aStatus').innerHTML = `Turbo: hand <b class="num">${int(a.runner.hands)}</b>, this run <b class="num ${cls(a.runner.bal - a.startBal)}">${usd(a.runner.bal - a.startBal, 2, true)}</b>`;
        }
        if (end) return finishAuto(end);
        await new Promise(r => requestAnimationFrame(r));
        continue;
      }
      const bet = a.runner.prepare();
      if (typeof bet === 'string') return finishAuto(bet);
      const bets = zero(); bets[bet.side] = bet.amount;
      showView({ bets, dropSide: bet.side }); autoStatus(bet); renderFsBets(bets);
      if (speed === 'watch') SND.chip();
      await wait(speed === 'watch' ? 450 : 40);
      if (autoRun !== a || a.stop) break;
      let h = {};
      if (speed === 'watch') { await maybeShuffle(S.prefs.pace); E.deal(shoe, h); await runDeal(h, S.prefs.pace); }
      else { E.deal(shoe, h); showFlat(h); }
      const { net } = a.runner.settle(bet, h.outcome, h);
      record(h, bet.amount, net, bet.side);
      verdictFor(h, net, bet.amount);
      const pays = payoutsFor(bets, h.outcome).pays;
      showView({ bets, outcome: h.outcome, pays, anim: speed === 'watch', won: h.outcome }, 800);
      if (speed === 'watch') settleSounds(net, bet.amount, pays); else SND.blip(net > 0);
      renderAll();
      await wait(speed === 'watch' ? 1100 : 170);
    }
    if (autoRun === a) finishAuto('you');
  }
  function finishAuto(why) {
    const a = autoRun;
    if (!a) return;
    const r = a.runner, d = E.round2(r.bal - a.startBal);
    const text = why === 'you' ? 'You stopped it' : why === 'broke' || why === 'short' ? 'Out of money' : (E.END_REASONS[why] || why);
    let extra = '';
    autoRun = null;
    if ((why === 'broke' || why === 'short') && refill()) extra = ` Balance refilled to ${usdA(S.start)} and a fresh shoe shuffled.`;
    else if (why !== 'you') (d >= 0 ? SND.win(false) : SND.lose());
    $('aStatus').innerHTML = `<b>${esc(text)}</b> after <b class="num">${hands(r.hands)}</b>: <b class="num ${cls(d)}">${usd(d, 2, true)}</b>. Biggest bet <span class="num">${usdA(r.biggest)}</span>.${extra}`;
    if (why !== 'you') setVerdict(text, `${hands(r.hands)} of ${a.def.title}`, usd(d, 2, true), '', cls(d));
    hint(extra ? `Out of money: your balance is back to ${usdA(S.start)} with a fresh shoe.` : 'Autoplay finished. Bet by hand or start it again.');
    setControls(); renderAll(); save();
  }

  // ------------------------------------------------------------ panels
  function setControls() {
    const auto = !!autoRun, lock = busy || auto, pend = total(S.pending);
    $('bUndo').disabled = lock || !S.undo.length;
    $('bClear').disabled = lock || !pend;
    $('bRebet').disabled = lock || !S.lastBets || pend > 0;
    $('bDouble').disabled = lock || !(pend > 0 || S.lastBets);
    $('bDeal').disabled = lock;
    $('bDeal').textContent = busy ? 'Dealing…' : auto ? 'Autoplay' : 'Deal';
    document.querySelectorAll('#chips .chip').forEach(c => { c.disabled = auto; });
    $('aGo').textContent = auto ? 'Stop autoplay' : 'Start autoplay';
    $('aGo').className = 'btn ' + (auto ? 'stop' : 'gold');
    for (const id of ['aStrat', 'aBase', 'aStop', 'aDown', 'aUp', 'startBal']) $(id).disabled = auto;
    document.querySelectorAll('#balPresets button, #fBal button').forEach(b => { b.disabled = lock; });
    $('betArea').classList.toggle('locked', lock);
  }
  function pl() { return S.stats.net; }
  function renderBalance() {
    for (const id of ['topBal', 'balBig', 'fsBal']) $(id).textContent = usd(S.balance);
    const p = pl();
    const refills = S.refills ? ` Refilled ${S.refills} time${S.refills === 1 ? '' : 's'} (${usdA(S.topped)} added back).` : '';
    $('balChg').innerHTML = (p === 0 ? `Even so far, starting from ${usdA(S.start)}.` : `<span class="num ${cls(p)}">${usd(p, 2, true)}</span> overall, starting from ${usdA(S.start)}.`) + refills;
    $('fsPL').innerHTML = `Profit and loss <b class="num ${cls(p)}">${usd(p, 2, true)}</b>${S.refills ? ` <span class="dim">(${S.refills} refill${S.refills === 1 ? '' : 's'})</span>` : ''}`;
  }
  function renderStats() {
    const st = S.stats, per = st.wagered ? 100 * st.net / st.wagered : 0;
    const items = [['Hands', int(st.hands)], ['Profit and loss', `<span class="${cls(st.net)}">${usd(st.net, 2, true)}</span>`],
      ['Total bet', usdA(st.wagered)], ['Per $100 bet', st.wagered ? `<span class="${cls(per)}">${usd(per, 2, true)}</span>` : '–'],
      ['Won / lost / push', `${int(st.wins)} / ${int(st.losses)} / ${int(st.pushes)}`], ['Biggest bet', st.biggest ? usdA(st.biggest) : '–'],
      ['Longest losing run', int(st.longest)], ['Refills', int(S.refills)]];
    $('stats').innerHTML = items.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join('');
    $('fsStats').innerHTML = [items[0], items[2], items[4], items[3]].map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join('');
    $('balNote').textContent = st.hands ? hands(st.hands) : '';
  }
  function renderLog() {
    const row = l => (l.refill
      ? `<tr class="refill"><td colspan="5">Out of money: refilled ${usdA(l.add)} back to ${usdA(l.bal)}, new shoe</td></tr>`
      : `<tr><td>${int(l.n)}</td><td><span class="dot ${l.o}">${l.o}</span>${l.pt}–${l.bt}</td><td>${usdA(l.bet)} ${esc(l.sides || '')}</td><td class="${cls(l.net)}">${l.net ? usdA(l.net, true) : 'push'}</td><td>${usdA(l.bal)}</td></tr>`);
    $('log').tBodies[0].innerHTML = S.log.slice(0, 12).map(row).join('') || '<tr><td colspan="5" class="empty">No hands yet.</td></tr>';
    const li = l => (l.refill
      ? `<li class="refill">Refilled ${usdA(l.add)}, balance back to ${usdA(l.bal)}, new shoe</li>`
      : `<li><span class="r"><span class="n">${int(l.n)}</span></span><span class="r"><span class="dot ${l.o}">${l.o}</span>${E.SIDE_NAMES[l.o]} ${Math.max(l.pt, l.bt)}–${Math.min(l.pt, l.bt)}<span class="dim">&nbsp;· ${usdA(l.bet)} ${esc(l.sides || '')}</span></span><span class="m ${cls(l.net)}">${l.net ? usd(l.net, 2, true) : 'push'}<small>${usd(l.bal)}</small></span></li>`);
    $('fsLog').innerHTML = S.log.slice(0, 40).map(li).join('') || '<li class="empty">No hands yet.</li>';
    $('fsCount').textContent = S.stats.hands ? hands(S.stats.hands) : '';
  }
  function renderFsBets(bets) {
    const b = bets || (view.bets && !view.outcome ? view.bets : S.pending);
    $('fsBets').innerHTML = SIDES.map(s => `<div class="${s}">${E.SIDE_NAMES[s]}<b>${b[s] ? usdA(b[s]) : '–'}</b></div>`).join('');
  }
  function renderRoads() {
    const t = R.tally(S.road);
    T.drawBig($('sideBig'), S.road, 20);
    if (document.body.classList.contains('fs')) T.drawBig($('fsBig'), S.road, 18);
    $('tally').innerHTML = ['B', 'P', 'T'].map(k => `<span><i style="background:var(--${k.toLowerCase()})"></i>${E.SIDE_NAMES[k]} <b class="num">${t[k]}</b></span>`).join('');
    $('shoeInfo').textContent = `${shoe.remaining} cards left`;
    $('shoeLeft').textContent = shoe.remaining;
    const last = S.road.slice(-9);
    $('fabMini').innerHTML = Array.from({ length: 9 }, (_, i) => `<i style="background:${last[i] ? T.RC[last[i].o] : '#e4ddcb'}"></i>`).join('');
    $('fabCount').textContent = S.road.length;
    if ($('roadsDlg').open) renderRoadsDialog();
  }
  let askSide = null, askTimer = 0;
  function renderRoadsDialog() {
    const e = S.road, t = R.tally(e), n = Math.max(1, t.n);
    const share = k => (t.n ? ` <span class="dim">${Math.round(100 * t[k] / n)}%</span>` : '');
    $('roadsSub').textContent = `This shoe: ${hands(t.n)}, ${shoe.remaining} cards left`;
    const cnt = (icon, v, label) => `<span title="${label}">${icon}<b>${v}</b></span>`;
    $('rStats').innerHTML = cnt(T.token('B'), t.B, 'Banker wins') + share('B') + cnt(T.token('P'), t.P, 'Player wins') + share('P') + cnt(T.token('T'), t.T, 'Ties') + share('T')
      + cnt(T.token('B', 20, 'bp'), t.bp, 'Banker pairs') + cnt(T.token('P', 20, 'pp'), t.pp, 'Player pairs')
      + `<span class="dim">Naturals <b>${t.nat}</b></span>`
      + `<span class="dim">Streak <b>${t.streakSide ? `${E.SIDE_NAMES[t.streakSide]} ×${t.streak}` : '–'}</b></span>`;
    const askBtn = side => {
      const a = R.ask(e, side);
      return `<button type="button" class="askb" data-ask="${side}" aria-pressed="${askSide === side}" title="Show what each road adds if ${E.SIDE_NAMES[side]} wins next">${T.token(side, 24)}<span><span class="long">${E.SIDE_NAMES[side]} </span>Ask</span><span class="icons">${T.askIcon(1, a.bigEye, 14)}${T.askIcon(2, a.small, 14)}${T.askIcon(3, a.cockroach, 14)}</span></button>`;
    };
    $('rAsk').innerHTML = askBtn('B') + askBtn('P');
    $('sbKey').textContent = $('sBoard').classList.contains('stack')
      ? 'Top: bead plate. Then the big road, the big eye boy, and the small road beside the cockroach pig.'
      : 'Left: bead plate. Right: the big road, the big eye boy under it, then the small road beside the cockroach pig.';
    drawBoards();
    T.drawStrip($('bRow'), e, innerWidth < 600 ? 22 : 26);
  }
  function drawBoards() {
    T.drawScoreboard({ wrap: $('sBoard'), bead: $('bBead'), big: $('bBig'), eye: $('bEye'), small: $('bSmall'), roach: $('bRoach'), pair: $('sbPair') }, S.road, askSide);
  }
  function showAsk(side) {
    clearTimeout(askTimer);
    askSide = askSide === side ? null : side;
    document.querySelectorAll('#rAsk .askb').forEach(b => b.setAttribute('aria-pressed', b.dataset.ask === askSide));
    drawBoards();
    SND.click();
    if (askSide) askTimer = setTimeout(() => { askSide = null; if ($('roadsDlg').open) renderRoadsDialog(); }, 3800);
  }
  function openRoads() {
    const d = $('roadsDlg');
    if (d.open) return;
    try { d.showModal(); } catch (err) { d.setAttribute('open', ''); }
    SND.open();
    requestAnimationFrame(() => renderRoadsDialog());
  }

  function drawBalance() {
    const fig = $('balFig'), W = fig.clientWidth, H = fig.clientHeight;
    if (!W) return;
    const svg = mkSvg(fig), m = { l: 56, r: 12, t: 14, b: 24 };
    const xs = S.hx, ys = S.hy, x1 = Math.max(10, xs[xs.length - 1]);
    if (xs.length < 2) { svg.innerHTML = `<text x="${W / 2}" y="${H / 2}" text-anchor="middle">Your balance is drawn here after the first hand.</text>`; return; }
    let lo = S.start, hi = S.start;
    for (const v of ys) { if (v < lo) lo = v; if (v > hi) hi = v; }
    if (hi - lo < 10) { lo -= 5; hi += 5; }
    const yt = ticks(lo, hi, 3); lo = Math.min(lo, yt[0]); hi = Math.max(hi, yt[yt.length - 1]);
    const X = v => m.l + v / x1 * (W - m.l - m.r), Y = v => m.t + (hi - v) / (hi - lo) * (H - m.t - m.b);
    let g = '';
    for (const v of yt) g += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="#24453a"/><text x="${m.l - 8}" y="${Y(v) + 4}" text-anchor="end">${tickUsd(v, yt.step)}</text>`;
    g += `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(S.start)}" y2="${Y(S.start)}" stroke="#d9b75e" stroke-dasharray="4 4" opacity=".7"/>`;
    for (const v of ticks(0, x1, W < 400 ? 3 : 5)) g += `<text x="${X(v)}" y="${H - 6}" text-anchor="middle">${int(v)}</text>`;
    S.refillAt.forEach((hnd, i) => { g += `<line x1="${X(hnd)}" x2="${X(hnd)}" y1="${m.t}" y2="${H - m.b}" stroke="#e5584a" stroke-dasharray="3 3" opacity=".7"/>${i === S.refillAt.length - 1 ? `<text x="${Math.min(X(hnd) + 4, W - 50)}" y="${m.t + 4}">refill</text>` : ''}`; });
    const pts = downsample(xs, ys, 0, x1, W);
    const d = pts.map((p, i) => `${i ? 'L' : 'M'}${X(p.x).toFixed(1)},${Y(p.y).toFixed(1)}`).join('');
    g += `<path d="${d}L${X(pts[pts.length - 1].x).toFixed(1)},${Y(lo)}L${X(pts[0].x).toFixed(1)},${Y(lo)}Z" fill="rgba(217,183,94,.12)"/><path d="${d}" fill="none" stroke="#d9b75e" stroke-width="2" stroke-linejoin="round"/>`;
    g += `<line id="balX" y1="${m.t}" y2="${H - m.b}" stroke="#f4eedb" opacity="0"/><rect x="${m.l}" y="0" width="${W - m.l - m.r}" height="${H}" fill="transparent"/>`;
    svg.innerHTML = g;
    const hit = svg.lastChild, cross = svg.querySelector('#balX');
    hit.addEventListener('pointermove', ev => {
      const r = svg.getBoundingClientRect(), hand = (ev.clientX - r.left - m.l) / (W - m.l - m.r) * x1;
      let k = 0;
      while (k < xs.length - 1 && xs[k + 1] <= hand) k++;
      cross.setAttribute('x1', X(xs[k])); cross.setAttribute('x2', X(xs[k])); cross.setAttribute('opacity', '.4');
      showTip(ev, `Hand ${int(xs[k])}<br><b class="num">${usd(ys[k])}</b>`);
    });
    hit.addEventListener('pointerleave', () => { cross.setAttribute('opacity', '0'); hideTip(); });
  }

  function renderChips() {
    $('chips').innerHTML = T.RACK.map(v => `<button class="chip" type="button" role="radio" aria-checked="${!S.chipCustom && v === S.chip}" aria-label="$${v} chip" data-v="${v}">${T.chipSVG(v)}</button>`).join('')
      + `<button class="chip" type="button" role="radio" aria-checked="${S.chipCustom}" aria-label="Custom chip${S.custom ? ', ' + usdA(S.custom) : ''}" data-v="custom" title="Custom chip: any amount">${T.chipSVG(S.custom, true)}</button>`;
  }
  function renderAll() { renderBalance(); renderStats(); renderLog(); renderRoads(); renderFsBets(); drawBalance(); setControls(); }

  // ------------------------------------------------------------ custom chip
  function openCustom(focus) {
    const p = $('customPop');
    p.hidden = false;
    $('customVal').value = S.custom || '';
    $('customQuick').innerHTML = [2, 3, 15, 20].map(v => `<button type="button" class="pill" data-v="${v}">${usdA(v)}</button>`).join('')
      + `<button type="button" class="pill" data-v="half">Half balance</button><button type="button" class="pill" data-v="all">All in</button>`;
    if (focus) $('customVal').focus();
  }
  function closeCustom() { $('customPop').hidden = true; }
  function useCustom(v) {
    v = E.round2(v);
    if (!(v >= 0.01)) { hint('Enter a chip value of at least $0.01.'); return; }
    S.custom = v; S.chipCustom = true;
    closeCustom(); renderChips(); SND.chip();
    hint(`Custom ${usdA(v)} chip ready. Tap Player, Banker or Tie.`);
    save();
  }

  // ------------------------------------------------------------ full screen
  function setFs(on) {
    document.body.classList.toggle('fs', on);
    $('fsBtn').setAttribute('aria-pressed', on);
    $('fsBtn').querySelector('use').setAttribute('href', on ? '#icShrink' : '#icExpand');
    $('fsBtn').querySelector('span').textContent = on ? 'Exit full screen' : 'Full screen';
    const el = document.documentElement;
    try {
      if (on && el.requestFullscreen && !document.fullscreenElement) el.requestFullscreen().catch(() => {});
      if (!on && document.fullscreenElement) document.exitFullscreen().catch(() => {});
    } catch (e) { /* the page still fills the window */ }
    SND.click();
    requestAnimationFrame(() => { drawTable(); renderRoads(); renderLog(); });
  }
  document.addEventListener('fullscreenchange', () => {
    if (!document.fullscreenElement && document.body.classList.contains('fs')) setFs(false);
  });

  // ------------------------------------------------------------ sound controls
  function syncSound() {
    const on = S.prefs.sound;
    SND.setOn(on); SND.setVolume(S.prefs.vol);
    for (const id of ['topSound', 'sndBtn', 'fsSound']) {
      const b = $(id);
      b.setAttribute('aria-pressed', on);
      b.setAttribute('aria-label', on ? 'Sound on, click to mute' : 'Sound off, click to turn on');
      b.querySelector('use').setAttribute('href', on ? '#icSound' : '#icMute');
    }
    $('vol').value = S.prefs.vol;
    document.querySelectorAll('#pace button').forEach(b => b.setAttribute('aria-pressed', b.dataset.v === S.prefs.pace));
  }

  // ------------------------------------------------------------ events
  $('chips').addEventListener('click', e => {
    const b = e.target.closest('.chip');
    if (!b || b.disabled) return;
    if (b.dataset.v === 'custom') {
      if (!S.custom || S.chipCustom) { if ($('customPop').hidden) openCustom(true); else closeCustom(); }
      if (S.custom) S.chipCustom = true;
    } else { S.chip = +b.dataset.v; S.chipCustom = false; closeCustom(); }
    SND.chip(); renderChips(); setControls(); save();
  });
  $('customPop').addEventListener('submit', e => { e.preventDefault(); useCustom(numOr($('customVal').value, 0)); });
  $('customQuick').addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b) return;
    const v = b.dataset.v === 'half' ? Math.floor(S.balance * 50) / 100 : b.dataset.v === 'all' ? S.balance : +b.dataset.v;
    useCustom(v);
  });
  const area = $('betArea');
  area.addEventListener('click', e => { const b = e.target.closest('.band'); if (b) addChip(b.dataset.side); });
  area.addEventListener('keydown', e => { const b = e.target.closest('.band'); if (b && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); addChip(b.dataset.side); } });
  $('bUndo').onclick = () => {
    const a = S.undo.pop();
    if (a) S.pending[a[0]] = E.round2(Math.max(0, S.pending[a[0]] - a[1]));
    SND.slide(); showView({ bets: S.pending });
    hint(total(S.pending) ? `${usdA(total(S.pending))} on the table.` : 'Bets cleared.');
    afterBetChange();
  };
  $('bClear').onclick = () => { SND.slide(); setPending(zero(), 'Bets cleared.'); S.undo = []; setControls(); };
  $('bRebet').onclick = () => {
    const b = S.lastBets;
    if (!b) return;
    const t = total(b);
    if (t > S.balance + 1e-9) { hint(`Rebet needs ${usdA(t)}; you have ${usd(S.balance)}.`); SND.blip(false); return; }
    SND.chips(3); setPending(Object.assign({}, b), `Rebet: ${usdA(t)} on the table. Deal when ready.`);
  };
  $('bDouble').onclick = () => {
    const base = total(S.pending) > 0 ? S.pending : S.lastBets;
    if (!base) return;
    const next = { P: E.round2(base.P * 2), B: E.round2(base.B * 2), T: E.round2(base.T * 2) };
    if (total(next) > S.balance + 1e-9) { hint(`Doubling needs ${usdA(total(next))}; you have ${usd(S.balance)}.`); SND.blip(false); return; }
    SND.chips(5); setPending(next, `Doubled: ${usdA(total(next))} on the table. Deal when ready.`);
  };
  $('bDeal').onclick = () => { SND.click(); dealManual(); };
  function startOver(amount) {
    if (autoRun || busy) return;
    const v = Math.round(amount * 100) / 100;
    if (!(v >= 1)) { hint('Enter a starting balance of at least $1.'); return; }
    Object.assign(S, { balance: v, start: v, refills: 0, topped: 0, hx: [0], hy: [v], refillAt: [], stats: blankStats(), log: [], pending: zero(), undo: [], lastBets: null });
    resetShoe(true);
    showView({ bets: S.pending });
    $('startBal').value = v;
    $('aStatus').textContent = "Plays the table's shoe with your demo balance.";
    hint(`New demo balance: ${usd(v)} and a freshly shuffled shoe. Place your bets.`);
    SND.chips(6); setTimeout(() => SND.shuffle(), 450);
    renderAll(); save();
  }
  /* Shuffle a new shoe without touching the balance, profit and loss or hand history. */
  $('bShoe').onclick = () => {
    if (autoRun || busy) return;
    resetShoe(true);
    showView({ bets: S.pending });
    SND.shuffle();
    hint(`Fresh shoe: 8 decks shuffled, ${shoe.burned} cards burned. Your balance and profit and loss are unchanged.`);
    renderAll(); save();
  };
  $('fBal').addEventListener('submit', e => { e.preventDefault(); startOver(numOr($('startBal').value, 0)); });
  $('balPresets').innerHTML = [25, 50, 100, 250].map(v => `<button type="button" class="pill" data-v="${v}">${usdA(v)}</button>`).join('');
  $('balPresets').addEventListener('click', e => { const b = e.target.closest('button'); if (b) startOver(+b.dataset.v); });
  const opts = E.STRATEGIES.map(s => `<option value="${s.key}">${esc(s.title)}${s.key === 'alt-martingale' ? ' (yours)' : ''}</option>`).join('');
  $('aStrat').innerHTML = opts; $('sStrat').innerHTML = opts;
  $('aGo').onclick = () => { if (autoRun) { autoRun.stop = true; SND.click(); } else startAuto(); };
  $('aSpeed').addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; S.auto.speed = b.dataset.v; SND.click(); writeAutoForm(); save(); });
  ['aStrat', 'aBase', 'aStop', 'aDown', 'aUp'].forEach(id => $(id).addEventListener('change', () => { readAutoForm(); writeAutoForm(); save(); }));
  $('pace').addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; S.prefs.pace = b.dataset.v; SND.click(); syncSound(); save(); });
  for (const id of ['topSound', 'sndBtn', 'fsSound']) $(id).addEventListener('click', () => { S.prefs.sound = !S.prefs.sound; syncSound(); if (S.prefs.sound) SND.chip(); save(); });
  $('vol').addEventListener('input', () => { S.prefs.vol = +$('vol').value; SND.setVolume(S.prefs.vol); });
  $('vol').addEventListener('change', () => { SND.chip(); save(); });
  $('fsBtn').onclick = () => setFs(!document.body.classList.contains('fs'));
  $('fsExit').onclick = () => setFs(false);
  document.addEventListener('click', e => { if (e.target.closest('[data-roads]')) openRoads(); });
  $('roadsClose').onclick = () => $('roadsDlg').close();
  $('roadsDlg').addEventListener('click', e => { if (e.target === $('roadsDlg')) $('roadsDlg').close(); });
  $('roadsDlg').addEventListener('close', () => { SND.slide(); clearTimeout(askTimer); askSide = null; });
  $('rAsk').addEventListener('click', e => { const b = e.target.closest('[data-ask]'); if (b) showAsk(b.dataset.ask); });
  // drag the boards sideways with a mouse to look back through the shoe (touch scrolls natively)
  document.querySelectorAll('.sbx, .board').forEach(el => {
    let x0 = 0, s0 = 0, id = null;
    el.addEventListener('pointerdown', e => { if (e.pointerType !== 'mouse' || e.button) return; id = e.pointerId; x0 = e.clientX; s0 = el.scrollLeft; el.setPointerCapture(id); el.classList.add('drag'); });
    el.addEventListener('pointermove', e => { if (e.pointerId === id) el.scrollLeft = s0 - (e.clientX - x0); });
    const end = e => { if (e.pointerId === id) { id = null; el.classList.remove('drag'); } };
    el.addEventListener('pointerup', end); el.addEventListener('pointercancel', end);
  });
  document.querySelectorAll('.tabs a').forEach(a => a.addEventListener('click', () => SND.click()));
  document.addEventListener('pointerdown', () => SND.unlock(), { once: true });
  document.addEventListener('keydown', e => {
    if (location.hash === '#simulate' || $('roadsDlg').open || e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.target.closest('input, select, textarea, [contenteditable]')) return;
    const k = e.key.toLowerCase();
    const press = id => { const b = $(id); if (b && !b.disabled) { e.preventDefault(); b.click(); } };
    if (k === ' ' && !e.target.closest('button, .band')) press('bDeal');
    else if (k === 'd') press('bDouble');
    else if (k === 'r') press('bRebet');
    else if (k === 'u') press('bUndo');
    else if (k === 'c') press('bClear');
    else if (k === 'f') { e.preventDefault(); setFs(!document.body.classList.contains('fs')); }
    else if (k === 'escape' && document.body.classList.contains('fs')) setFs(false);
  });

  // ------------------------------------------------------------ routing and boot
  function route() {
    const sim = location.hash === '#simulate';
    if (sim && document.body.classList.contains('fs')) setFs(false);
    $('view-play').hidden = sim; $('view-sim').hidden = !sim;
    $('roadsFab').hidden = sim;
    $(sim ? 'tabSim' : 'tabPlay').setAttribute('aria-current', 'page');
    $(sim ? 'tabPlay' : 'tabSim').removeAttribute('aria-current');
    hideTip();
    if (sim && !Lab.sim.started) { Lab.sim.started = true; Lab.sim.runSim(); }
    requestAnimationFrame(() => { if (sim) Lab.sim.redraw(); else { drawTable(); drawBalance(); renderRoads(); } });
  }
  addEventListener('hashchange', route);
  let resizeT = 0;
  const ro = new ResizeObserver(() => {
    clearTimeout(resizeT);
    resizeT = setTimeout(() => { drawTable(); drawBalance(); renderRoads(); Lab.sim.redraw(); }, 60);
  });
  ['betArea', 'balFig', 'sideBig', 'histFig', 'pathFig', 'sBoard'].forEach(id => ro.observe($(id)));

  function boot(data) {
    let ok = restore(data);
    if (!ok) ok = restore(load(KEY));
    $('startBal').value = S.start;
    syncSound(); writeAutoForm(); renderChips();
    Lab.sim.writeSimForm(S.sim);
    if (S.lastHand && S.lastHand.pc) {
      showFlat(S.lastHand);
      setVerdict('Place your bets', 'Last hand: ' + (S.lastHand.outcome === 'T' ? 'Tie' : E.SIDE_NAMES[S.lastHand.outcome] + ' won') + ` ${Math.max(S.lastHand.pt, S.lastHand.bt)} to ${Math.min(S.lastHand.pt, S.lastHand.bt)}`, '', '');
    } else if (S.fresh) {
      setVerdict('New shoe', 'Freshly shuffled. Place your bets', '', '');
    } else {
      // a posed opening hand from the shoe, with no money on it
      const h = {}; E.deal(shoe, h);
      S.road.push({ o: h.outcome, pp: h.pc[0] % 13 === h.pc[1] % 13, bp: h.bc[0] % 13 === h.bc[1] % 13, nat: h.pc.length === 2 && h.bc.length === 2 && (h.pt >= 8 || h.bt >= 8) });
      S.lastHand = { pc: h.pc, bc: h.bc, pt: h.pt, bt: h.bt, outcome: h.outcome };
      showFlat(h);
      setVerdict(h.outcome === 'T' ? 'Tie' : E.SIDE_NAMES[h.outcome] + ' wins', `${Math.max(h.pt, h.bt)} to ${Math.min(h.pt, h.bt)}. Opening hand, no bets`, '', h.outcome);
    }
    showView({ bets: S.pending });
    renderAll();
    route();
  }
  const hot = window.claude && window.claude.hot;
  if (hot && hot.snapshot) hot.snapshot(() => snapshot());
  if (hot && hot.ready) hot.ready(boot); else boot((hot && hot.data) || {});
})();
