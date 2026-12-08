/* Sound effects, synthesised with the Web Audio API (no audio files to load).
   Browsers only allow sound after a click or tap, so the first one unlocks it. */
(function () {
  'use strict';
  let ctx = null, master = null, noiseBuf = null, on = true, vol = 0.7;

  function boot() {
    if (!on) return null;
    try {
      if (!ctx) {
        const AC = window.AudioContext || window.webkitAudioContext;
        if (!AC) return null;
        ctx = new AC();
        master = ctx.createGain();
        master.gain.value = vol;
        const comp = ctx.createDynamicsCompressor();
        master.connect(comp);
        comp.connect(ctx.destination);
        noiseBuf = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate);
        const d = noiseBuf.getChannelData(0);
        for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
      }
      if (ctx.state === 'suspended') ctx.resume();
      return ctx;
    } catch (e) { return null; }
  }

  function env(g, t, peak, attack, dur) {
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(peak, t + attack);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
  }
  function noise(t, dur, o) {
    const s = ctx.createBufferSource(); s.buffer = noiseBuf;
    const f = ctx.createBiquadFilter(); f.type = o.type || 'bandpass';
    f.frequency.setValueAtTime(o.freq || 2000, t);
    if (o.to) f.frequency.exponentialRampToValueAtTime(o.to, t + dur);
    f.Q.value = o.q || 1;
    const g = ctx.createGain(); env(g, t, o.gain || 0.2, o.attack || 0.004, dur);
    s.connect(f); f.connect(g); g.connect(master);
    s.start(t, Math.random() * 0.6); s.stop(t + dur + 0.05);
  }
  function tone(t, freq, dur, o = {}) {
    const osc = ctx.createOscillator(); osc.type = o.type || 'sine';
    osc.frequency.setValueAtTime(freq, t);
    if (o.to) osc.frequency.exponentialRampToValueAtTime(o.to, t + dur);
    const g = ctx.createGain(); env(g, t, o.gain || 0.15, o.attack || 0.005, dur);
    osc.connect(g); g.connect(master); osc.start(t); osc.stop(t + dur + 0.05);
  }
  const play = fn => (...args) => { const c = boot(); if (c) { try { fn(c.currentTime + 0.01, ...args); } catch (e) { /* ignore */ } } };

  // a clay chip landing: two short bright partials and a click
  function clack(t, k = 1, g = 1) {
    tone(t, 2650 * k, 0.06, { type: 'triangle', gain: 0.10 * g, attack: 0.001 });
    tone(t + 0.002, 4100 * k, 0.045, { gain: 0.06 * g, attack: 0.001 });
    noise(t, 0.025, { type: 'highpass', freq: 4500, gain: 0.10 * g, attack: 0.001 });
  }
  const chord = (t, notes, step, gain) => notes.forEach((f, i) => {
    tone(t + i * step, f, 0.6, { gain, attack: 0.008 });
    tone(t + i * step, f * 2, 0.3, { type: 'triangle', gain: gain * 0.2 });
  });

  const S = {
    chip: play(t => { const k = 0.94 + Math.random() * 0.12; clack(t, k); clack(t + 0.05 + Math.random() * 0.02, k * 1.05, 0.45); }),
    chips: play((t, n = 4) => { for (let i = 0; i < n; i++) clack(t + i * 0.055 + Math.random() * 0.015, 0.9 + Math.random() * 0.2, 0.7); }),
    slide: play(t => noise(t, 0.2, { type: 'bandpass', freq: 1800, to: 900, q: 0.7, gain: 0.08, attack: 0.02 })),
    deal: play(t => {
      noise(t, 0.22, { type: 'bandpass', freq: 3400, to: 1500, q: 0.6, gain: 0.15, attack: 0.04 });
      noise(t + 0.2, 0.05, { type: 'lowpass', freq: 600, gain: 0.12, attack: 0.002 });
    }),
    flip: play(t => { noise(t, 0.06, { type: 'highpass', freq: 2500, gain: 0.16, attack: 0.002 }); tone(t + 0.01, 140, 0.07, { gain: 0.06 }); }),
    shuffle: play(t => {
      for (let i = 0; i < 28; i++) noise(t + i * 0.042 + Math.random() * 0.01, 0.04, { type: 'bandpass', freq: 2400 + Math.random() * 1600, q: 1.2, gain: 0.08, attack: 0.002 });
      noise(t + 1.3, 0.18, { type: 'lowpass', freq: 500, gain: 0.15, attack: 0.005 });
    }),
    win: play((t, big) => chord(t, big ? [523.25, 659.25, 783.99, 1046.5, 1318.5] : [659.25, 783.99, 1046.5], 0.085, 0.09)),
    lose: play(t => { tone(t, 311.1, 0.3, { type: 'triangle', gain: 0.10 }); tone(t + 0.16, 233.1, 0.5, { type: 'triangle', gain: 0.10 }); }),
    push: play(t => { tone(t, 587.3, 0.2, { gain: 0.06 }); tone(t + 0.13, 587.3, 0.25, { gain: 0.05 }); }),
    click: play(t => tone(t, 1500, 0.035, { type: 'triangle', gain: 0.05, attack: 0.001 })),
    blip: play((t, good) => tone(t, good ? 880 : 330, 0.09, { type: 'triangle', gain: 0.035 })),
    broke: play(t => [392, 349.2, 311.1, 261.6].forEach((f, i) => tone(t + i * 0.17, f, 0.45, { type: 'triangle', gain: 0.09 }))),
    done: play(t => { tone(t, 784, 0.25, { gain: 0.06 }); tone(t + 0.1, 1175, 0.4, { gain: 0.05 }); }),
    open: play(t => noise(t, 0.16, { type: 'bandpass', freq: 900, to: 2600, q: 0.8, gain: 0.06, attack: 0.03 })),
  };
  S.setOn = v => { on = !!v; if (ctx) { if (on) ctx.resume(); else ctx.suspend(); } };
  S.isOn = () => on;
  S.setVolume = v => { vol = v; if (master) master.gain.value = v; };
  S.volume = () => vol;
  S.unlock = () => { boot(); };
  window.Sound = S;
})();
