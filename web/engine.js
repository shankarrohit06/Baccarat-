/* Baccarat engine for the website.
 *
 * The same rules as the Python simulator (baccarat/game.py, simulate.py, strategies/):
 * 8-deck Punto Banco shoe with the burn and a cut card 14 from the end, the real third-card
 * tableau, Banker pays 0.95 to 1, Player 1 to 1, Tie 8 to 1 (Player/Banker bets push on a tie).
 * tests/test_web_engine.py runs this file under Node and checks it against the Python code.
 *
 * Works in the browser (window.Bacc) and in Node (module.exports).
 */
(function (root) {
  'use strict';

  const P = 'P', B = 'B', T = 'T';
  const WIN = 'win', LOSS = 'loss', PUSH = 'push';
  const SIDE_NAMES = { P: 'Player', B: 'Banker', T: 'Tie' };

  // ---- random numbers: cyrb128 hash of a string seeds an sfc32 generator -------------------
  function cyrb128(str) {
    let h1 = 1779033703, h2 = 3144134277, h3 = 1013904242, h4 = 2773480762;
    for (let i = 0, k; i < str.length; i++) {
      k = str.charCodeAt(i);
      h1 = h2 ^ Math.imul(h1 ^ k, 597399067);
      h2 = h3 ^ Math.imul(h2 ^ k, 2869860233);
      h3 = h4 ^ Math.imul(h3 ^ k, 951274213);
      h4 = h1 ^ Math.imul(h4 ^ k, 2716044179);
    }
    h1 = Math.imul(h3 ^ (h1 >>> 18), 597399067);
    h2 = Math.imul(h4 ^ (h2 >>> 22), 2869860233);
    h3 = Math.imul(h1 ^ (h3 >>> 17), 951274213);
    h4 = Math.imul(h2 ^ (h4 >>> 19), 2716044179);
    h1 ^= h2 ^ h3 ^ h4; h2 ^= h1; h3 ^= h1; h4 ^= h1;
    return [h1 >>> 0, h2 >>> 0, h3 >>> 0, h4 >>> 0];
  }

  function rngFrom(seed) {
    let [a, b, c, d] = cyrb128(String(seed));
    const next = function () {
      a |= 0; b |= 0; c |= 0; d |= 0;
      const t = (((a + b) | 0) + d) | 0;
      d = (d + 1) | 0;
      a = b ^ (b >>> 9);
      b = (c + (c << 3)) | 0;
      c = (c << 21) | (c >>> 11);
      c = (c + t) | 0;
      return (t >>> 0) / 4294967296;
    };
    for (let i = 0; i < 12; i++) next();
    return next;
  }

  // ---- cards and the shoe --------------------------------------------------------------------
  // A card is a code 0..51: rank = code % 13 + 1 (1 = ace ... 13 = king), suit = floor(code / 13).
  const VALUE = new Uint8Array(52);
  for (let c = 0; c < 52; c++) { const r = (c % 13) + 1; VALUE[c] = r >= 10 ? 0 : r; }
  const RANKS = ['', 'A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K'];
  const cardRank = c => RANKS[(c % 13) + 1];
  const cardSuit = c => Math.floor(c / 13) % 4;     // 0 spades, 1 hearts, 2 diamonds, 3 clubs

  class Shoe {
    constructor(decks = 8, rand = Math.random, cutCard = 14, burn = true) {
      this.decks = decks;
      this.rand = rand;
      this.cutCard = cutCard;     // reshuffle once this many cards (or fewer) remain
      this.burn = burn;
      this.isStacked = false;
      this.shuffles = 0;
      this.cards = new Uint8Array(52 * decks);
      this.shuffle();
    }

    /* A shoe that deals exactly these baccarat values (0-9) in order and never reshuffles (tests). */
    static stacked(values) {
      const s = Object.create(Shoe.prototype);
      s.cards = Uint8Array.from(values, v => (v === 0 ? 9 : v - 1));
      s.pos = 0; s.cutCard = 0; s.isStacked = true; s.shuffles = 0; s.burned = 0; s.decks = 0;
      return s;
    }

    shuffle() {
      const c = this.cards, n = c.length;
      for (let i = 0; i < n; i++) c[i] = i % 52;
      for (let i = n - 1; i > 0; i--) {
        const j = Math.floor(this.rand() * (i + 1));
        const t = c[i]; c[i] = c[j]; c[j] = t;
      }
      this.pos = 0;
      this.shuffles++;
      this.burned = 0;
      if (this.burn) {                      // burn as many cards as the first card shows (tens burn 10)
        const first = this.cards[this.pos++];
        this.burned = 1 + (VALUE[first] || 10);
        this.pos += VALUE[first] || 10;
      }
    }

    get size() { return this.cards.length; }
    get remaining() { return this.cards.length - this.pos; }
    needsShuffle() { return !this.isStacked && this.cards.length - this.pos <= this.cutCard; }
  }

  function bankerDraws(bt, third) {        // third = -1 when the player stood
    if (third < 0) return bt <= 5;
    if (bt <= 2) return true;
    if (bt === 3) return third !== 8;
    if (bt === 4) return third >= 2 && third <= 7;
    if (bt === 5) return third >= 4 && third <= 7;
    if (bt === 6) return third === 6 || third === 7;
    return false;
  }

  /* Deal one hand and return 'P', 'B' or 'T'. Pass `rec` (an object) to get the cards and totals. */
  function deal(shoe, rec) {
    let shuffled = false;
    if (shoe.needsShuffle()) { shoe.shuffle(); shuffled = true; }
    const c = shoe.cards;
    let i = shoe.pos;
    const p1 = c[i], b1 = c[i + 1], p2 = c[i + 2], b2 = c[i + 3];
    i += 4;
    let pt = (VALUE[p1] + VALUE[p2]) % 10, bt = (VALUE[b1] + VALUE[b2]) % 10;
    let p3 = -1, b3 = -1;
    if (pt < 8 && bt < 8) {                 // no natural: draw by the tableau
      let third = -1;
      if (pt <= 5) { p3 = c[i++]; third = VALUE[p3]; pt = (pt + third) % 10; }
      if (bankerDraws(bt, third)) { b3 = c[i++]; bt = (bt + VALUE[b3]) % 10; }
    }
    shoe.pos = i;
    const outcome = pt > bt ? P : bt > pt ? B : T;
    if (rec) {
      rec.outcome = outcome; rec.pt = pt; rec.bt = bt; rec.shuffled = shuffled;
      rec.pc = p3 >= 0 ? [p1, p2, p3] : [p1, p2];
      rec.bc = b3 >= 0 ? [b1, b2, b3] : [b1, b2];
    }
    return outcome;
  }

  // ---- strategies (one class per file in baccarat/strategies/) ---------------------------------
  const fibUnits = i => { let a = 1, b = 1; for (let k = 0; k < i; k++) [a, b] = [b, a + b]; return a; };

  class AltMartingale {
    constructor({ base_bet = 5, max_doubles = null } = {}) {
      if (max_doubles != null && max_doubles < 1) throw new Error('max_doubles must be at least 1');
      this.base = base_bet; this.maxDoubles = max_doubles; this.reset();
    }
    reset() { this.side = P; this.amount = this.base; this.bankerLosses = 0; }
    next() { return { side: this.side, amount: this.amount }; }
    result(bet, r) {
      if (r === PUSH) return;
      if (r === WIN) { this.bankerLosses = 0; this.side = bet.side === P ? B : P; this.amount = this.base; }
      else if (bet.side === P) { this.bankerLosses = 0; this.side = B; this.amount = this.base; }
      else {
        this.bankerLosses++;
        if (this.maxDoubles != null && this.bankerLosses >= this.maxDoubles) {
          this.bankerLosses = 0; this.side = P; this.amount = this.base;
        } else this.amount *= 2;
      }
    }
  }

  class Martingale {
    constructor({ base_bet = 5 } = {}, side = B) { this.base = base_bet; this.side = side; this.reset(); }
    reset() { this.amount = this.base; }
    next() { return { side: this.side, amount: this.amount }; }
    result(bet, r) { if (r !== PUSH) this.amount = r === LOSS ? this.amount * 2 : this.base; }
  }

  class Flat {
    constructor({ base_bet = 5 } = {}, side = B) { this.base = base_bet; this.side = side; }
    reset() {}
    next() { return { side: this.side, amount: this.base }; }
    result() {}
  }

  class DAlembert {
    constructor({ base_bet = 5 } = {}) { this.base = base_bet; this.reset(); }
    reset() { this.units = 1; }
    next() { return { side: B, amount: this.units * this.base }; }
    result(bet, r) { if (r !== PUSH) this.units = r === LOSS ? this.units + 1 : Math.max(1, this.units - 1); }
  }

  class Fibonacci {
    constructor({ base_bet = 5 } = {}) { this.base = base_bet; this.reset(); }
    reset() { this.step = 0; }
    next() { return { side: B, amount: fibUnits(this.step) * this.base }; }
    result(bet, r) { if (r !== PUSH) this.step = r === LOSS ? this.step + 1 : Math.max(0, this.step - 2); }
  }

  class Paroli {
    constructor({ base_bet = 5 } = {}) { this.base = base_bet; this.reset(); }
    reset() { this.amount = this.base; this.wins = 0; }
    next() { return { side: B, amount: this.amount }; }
    result(bet, r) {
      if (r === PUSH) return;
      if (r === WIN && this.wins < 2) { this.wins++; this.amount *= 2; } else this.reset();
    }
  }

  const UNITS_1326 = [1, 3, 2, 6];
  class OneThreeTwoSix {
    constructor({ base_bet = 5 } = {}) { this.base = base_bet; this.reset(); }
    reset() { this.step = 0; }
    next() { return { side: B, amount: UNITS_1326[this.step] * this.base }; }
    result(bet, r) { if (r !== PUSH) this.step = r === WIN && this.step < 3 ? this.step + 1 : 0; }
  }

  class OscarsGrind {
    constructor({ base_bet = 5 } = {}) { this.base = base_bet; this.reset(); }
    reset() { this.units = 1; this.series = 0; }
    next() { return { side: B, amount: this.units * this.base }; }
    result(bet, r) {
      if (r === PUSH) return;
      if (r === WIN) {
        this.series += this.units;
        if (this.series >= 1) { this.units = 1; this.series = 0; }
        else this.units = Math.min(this.units + 1, 1 - this.series);
      } else this.series -= this.units;
    }
  }

  class FollowTheShoe {
    constructor({ base_bet = 5 } = {}, double = false) { this.base = base_bet; this.double = double; this.reset(); }
    reset() { this.side = B; this.amount = this.base; }
    next() { return { side: this.side, amount: this.amount }; }
    result(bet, r) {
      if (r === PUSH) return;
      this.side = r !== LOSS ? bet.side : bet.side === B ? P : B;
      if (this.double) this.amount = r === LOSS ? this.amount * 2 : this.base;
    }
  }

  const BASE = [{ name: 'base_bet', label: 'Base bet', def: 5, min: 1 }];
  const STRATEGIES = [
    { key: 'alt-martingale', title: 'Alternating martingale', short: 'Your system',
      make: p => new AltMartingale(p),
      params: BASE.concat([{ name: 'max_doubles', label: 'Give up after this many Banker losses', def: null, min: 1, optional: true }]),
      rules: ['Start with the base bet on Player.',
        'Player loses: put the base bet on Banker.',
        'Banker loses: stay on Banker and double the bet until Banker wins.',
        'Any win: switch sides and drop back to the base bet.',
        'Tie: the bet pushes, so repeat it.'] },
    { key: 'banker-martingale', title: 'Banker martingale', short: 'Double on Banker',
      make: p => new Martingale(p, B), params: BASE,
      rules: ['Always bet Banker.', 'After a loss, double the bet.', 'After a win, go back to the base bet.',
        'Tie: the bet pushes, so repeat it.'] },
    { key: 'player-martingale', title: 'Player martingale', short: 'Double on Player',
      make: p => new Martingale(p, P), params: BASE,
      rules: ['Always bet Player.', 'After a loss, double the bet.', 'After a win, go back to the base bet.',
        'Tie: the bet pushes, so repeat it.'] },
    { key: 'flat-banker', title: 'Flat Banker', short: 'Same bet on Banker',
      make: p => new Flat(p, B), params: BASE,
      rules: ['Bet the base amount on Banker every hand.', 'Never change the bet.'] },
    { key: 'flat-player', title: 'Flat Player', short: 'Same bet on Player',
      make: p => new Flat(p, P), params: BASE,
      rules: ['Bet the base amount on Player every hand.', 'Never change the bet.'] },
    { key: 'dalembert', title: "D'Alembert (Banker)", short: '+1 unit after a loss',
      make: p => new DAlembert(p), params: BASE,
      rules: ['Always bet Banker, starting with one base unit.', 'After a loss, add one base unit to the bet.',
        'After a win, take one base unit off the bet (never below one unit).', 'Tie: the bet pushes, so repeat it.'] },
    { key: 'fibonacci', title: 'Fibonacci (Banker)', short: '1, 1, 2, 3, 5, 8 ...',
      make: p => new Fibonacci(p), params: BASE,
      rules: ['Always bet Banker; bet units follow 1, 1, 2, 3, 5, 8, 13, ...',
        'After a loss, move one step forward in the sequence.',
        'After a win, move two steps back (not before the first unit).', 'Tie: the bet pushes, so repeat it.'] },
    { key: 'paroli', title: 'Paroli (Banker)', short: 'Double after a win',
      make: p => new Paroli(p), params: BASE,
      rules: ['Always bet Banker, starting with the base bet.', 'After a win, double the bet.',
        'After 3 wins in a row, take the profit and go back to the base bet.',
        'After any loss, go back to the base bet.', 'Tie: the bet pushes, so repeat it.'] },
    { key: 'one-three-two-six', title: '1-3-2-6 (Banker)', short: 'Units 1, 3, 2, 6 on wins',
      make: p => new OneThreeTwoSix(p), params: BASE,
      rules: ['Always bet Banker, with units 1, 3, 2, 6 on consecutive wins.',
        'After a win, move on to the next number in the sequence.',
        'After a loss, or after winning the 6, go back to 1 unit.', 'Tie: the bet pushes, so repeat it.'] },
    { key: 'oscars-grind', title: "Oscar's Grind (Banker)", short: 'Grind out +1 unit',
      make: p => new OscarsGrind(p), params: BASE,
      rules: ['Always bet Banker. Each series aims for +1 unit; start at 1 unit.', 'After a loss, keep the same bet.',
        'After a win, raise the bet by 1 unit, but never more than needed to finish the series at +1 unit.',
        'When the series reaches +1 unit or more, start a new series at 1 unit.',
        'Tie: the bet pushes, so repeat it.'] },
    { key: 'follow-the-shoe', title: 'Follow the shoe', short: 'Bet the last winner',
      make: p => new FollowTheShoe(p, false), params: BASE,
      rules: ['Start with the base bet on Banker.',
        'Bet the same flat amount on whichever side (Player or Banker) won the last non-tie hand.',
        'Tie: the bet pushes, so repeat it.'] },
    { key: 'follow-martingale', title: 'Follow the shoe martingale', short: 'Last winner, double on loss',
      make: p => new FollowTheShoe(p, true), params: BASE,
      rules: ['Start with the base bet on Banker.',
        'Bet on whichever side (Player or Banker) won the last non-tie hand.',
        'After a loss, double the bet; after a win, go back to the base bet.',
        'Tie: the bet pushes, so repeat it.'] },
  ];
  const STRATEGY = Object.fromEntries(STRATEGIES.map(s => [s.key, s]));

  // ---- table rules, payouts and walk-away rules (simulate.py) -----------------------------------
  const DEFAULTS = {
    bankroll: 1000, table_min: 5, table_max: null, commission: 0.05, tie_pays: 8, decks: 8,
    max_hands: 100000, when_short: 'all-in', stop_after: null, stop_style: 'next-win',
    loss_streak_stop: null, loss_limit: null, win_target: null,
  };
  const settingsOf = o => Object.assign({}, DEFAULTS, o || {});
  const hasRules = s => !!(s.stop_after || s.loss_streak_stop || s.loss_limit != null || s.win_target != null);
  /* Python's round(x, 2): the exact binary value rounded to cents, exact half-cents to even. */
  function round2(x) {
    const y = x * 100, r = Math.round(y);
    if (Math.abs(Math.abs(y - r) - 0.5) > 1e-6) return r / 100;    // nowhere near a half cent
    if (Number.isInteger(x * 8)) {                                  // an exact half cent
      const f = Math.floor(y);
      return (f % 2 === 0 ? f : f + 1) / 100;
    }
    return Number(x.toFixed(2));                                    // toFixed uses the exact value
  }

  function payout(side, amount, outcome, s) {
    if (side === T) return outcome === T ? amount * s.tie_pays : -amount;
    if (outcome === T) return 0;
    if (outcome === side) return side === B ? amount * (1 - s.commission) : amount;
    return -amount;
  }

  function walkAway(s, handsPlayed, lastWon, streak, bal) {
    if (s.stop_after && handsPlayed >= s.stop_after && (s.stop_style === 'exact' || lastWon)) return 'stopped';
    if (s.loss_streak_stop && streak >= s.loss_streak_stop) return 'loss_streak';
    const profit = round2(bal - s.bankroll);
    if (s.loss_limit != null && profit <= -s.loss_limit) return 'loss_limit';
    if (s.win_target != null && profit >= s.win_target) return 'win_target';
    return null;
  }

  const END_REASONS = {
    broke: 'Ran out of money',
    short: "Couldn't cover the next bet",
    walked: 'Strategy walked away',
    stopped: 'Walked away at the stop hand',
    loss_streak: 'Walked away after a losing run',
    loss_limit: 'Walked away at the loss limit',
    win_target: 'Walked away at the win target',
    max_hands: 'Still playing at the hand limit',
  };
  const END_CODES = Object.keys(END_REASONS);
  const BUSTED = new Set(['broke', 'short']);

  /* One session, one hand at a time: prepare() picks the bet (or says why the session is over),
     settle() pays it. runSession() loops it; the website's table drives it hand by hand. */
  class Runner {
    constructor(strategy, settings) {
      this.st = strategy;
      this.s = settings;
      this.st.reset();
      this.table = { bankroll: settings.bankroll, start_bankroll: settings.bankroll, hand_no: 0, last: null };
      this.bal = settings.bankroll;
      this.streak = 0; this.lastWon = false; this.rulesOn = hasRules(settings);
      this.wins = 0; this.losses = 0; this.pushes = 0;
      this.wagered = 0; this.biggest = 0; this.longest = 0;
      this.peak = settings.bankroll; this.peakHand = 0;
    }
    get hands() { return this.table.hand_no; }
    prepare() {
      const s = this.s, bal = this.bal;
      if (this.table.hand_no >= s.max_hands) return 'max_hands';
      if (bal < s.table_min - 1e-9) return 'broke';
      if (this.rulesOn) {
        const why = walkAway(s, this.table.hand_no, this.lastWon, this.streak, bal);
        if (why) return why;
      }
      const bet = this.st.next(this.table);
      if (!bet) return 'walked';
      let amount = Math.max(bet.amount, s.table_min);
      if (s.table_max) amount = Math.min(amount, s.table_max);
      if (amount > bal + 1e-9) {
        if (s.when_short === 'stop') return 'short';
        amount = bal;
      }
      return { side: bet.side, amount };
    }
    settle(bet, outcome, hand) {
      const net = payout(bet.side, bet.amount, outcome, this.s);
      const result = net > 0 ? WIN : net < 0 ? LOSS : PUSH;
      this.bal = round2(this.bal + net);
      const t = this.table;
      t.bankroll = this.bal; t.hand_no++; t.last = outcome;
      this.st.result(bet, result, hand || { outcome }, t);
      this.lastWon = result === WIN;
      this.wagered += bet.amount;
      if (bet.amount > this.biggest) this.biggest = bet.amount;
      if (result === WIN) { this.wins++; this.streak = 0; }
      else if (result === LOSS) { this.losses++; this.streak++; if (this.streak > this.longest) this.longest = this.streak; }
      else this.pushes++;
      if (this.bal > this.peak) { this.peak = this.bal; this.peakHand = t.hand_no; }
      return { net, result };
    }
  }

  /* opts: {seed} or {shoe}; {path: true} records the bankroll after every hand. */
  function runSession(strategy, settings, opts = {}) {
    const s = settingsOf(settings);
    const shoe = opts.shoe || new Shoe(s.decks, rngFrom(opts.seed));
    const r = new Runner(strategy, s);
    const path = opts.path ? [s.bankroll] : null;
    let end;
    for (;;) {
      const bet = r.prepare();
      if (typeof bet === 'string') { end = bet; break; }
      r.settle(bet, deal(shoe, null), null);
      if (path) path.push(r.bal);
    }
    return {
      hands: r.hands, final: r.bal, end, wagered: r.wagered, biggest: r.biggest,
      longest: r.longest, wins: r.wins, losses: r.losses, pushes: r.pushes,
      peak: r.peak, peakHand: r.peakHand, path,
    };
  }

  /* Collects many sessions and summarises them the way summarize() in simulate.py does. */
  class Study {
    constructor(n, settings) {
      this.cap = n; this.n = 0; this.s = settingsOf(settings);
      this.final = new Float64Array(n);       // result relative to the starting bankroll
      this.hands = new Float64Array(n);
      this.wagered = new Float64Array(n);
      this.end = new Uint8Array(n);
      this.totalHands = 0; this.biggest = 0; this.longest = 0;
    }
    add(r) {
      const i = this.n++;
      this.final[i] = r.final - this.s.bankroll;
      this.hands[i] = r.hands;
      this.wagered[i] = r.wagered;
      this.end[i] = END_CODES.indexOf(r.end);
      this.totalHands += r.hands;
      if (r.biggest > this.biggest) this.biggest = r.biggest;
      if (r.longest > this.longest) this.longest = r.longest;
    }
    summary() {
      const n = this.n;
      if (!n) return null;
      let sum = 0, sq = 0, ahead = 0, behind = 0, wag = 0, busted = 0, winSum = 0, lossSum = 0, hsum = 0;
      const reasons = {};
      for (let i = 0; i < n; i++) {
        const f = this.final[i];
        sum += f; sq += f * f; wag += this.wagered[i]; hsum += this.hands[i];
        if (f > 0) { ahead++; winSum += f; } else if (f < 0) { behind++; lossSum += f; }
        const why = END_CODES[this.end[i]];
        reasons[why] = (reasons[why] || 0) + 1;
        if (BUSTED.has(why)) busted++;
      }
      const mean = sum / n;
      const sd = n > 1 ? Math.sqrt(Math.max(0, (sq - n * mean * mean) / (n - 1))) : 0;
      const hands = this.hands.slice(0, n).sort();
      const q = p => { const k = (n - 1) * p, lo = Math.floor(k), hi = Math.min(lo + 1, n - 1); return hands[lo] + (hands[hi] - hands[lo]) * (k - lo); };
      return {
        sessions: n, mean, se: sd / Math.sqrt(n), sd,
        ahead, aheadPct: 100 * ahead / n, behindPct: 100 * behind / n,
        winMean: ahead ? winSum / ahead : 0, lossMean: behind ? lossSum / behind : 0,
        busted, bustedPct: 100 * busted / n, reasons,
        handsMedian: q(0.5), handsMean: hsum / n, handsP10: q(0.1), handsP90: q(0.9), handsMax: hands[n - 1],
        wageredMean: wag / n, per100: wag ? 100 * sum / wag : 0, edgePct: wag ? -100 * sum / wag : 0,
        biggest: this.biggest, longest: this.longest, totalHands: this.totalHands,
      };
    }
  }

  const api = {
    P, B, T, WIN, LOSS, PUSH, SIDE_NAMES, VALUE, cardRank, cardSuit,
    rngFrom, Shoe, bankerDraws, deal, payout, walkAway, hasRules, round2,
    STRATEGIES, STRATEGY, DEFAULTS, settingsOf, END_REASONS, BUSTED, Runner, runSession, Study,
  };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.Bacc = api;
})(typeof self !== 'undefined' ? self : this);
