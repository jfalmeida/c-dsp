const resized = new ResizeObserver(() => S && draw());
resized.observe($('#view'));
// Simulated meters: mean energy per channel with pink noise
let bas = {};
function base() {
  const c = C(),
    B = {},
    lin = x => 10 ** (x / 10);
  c.ins.forEach((s, i) => (B[680 + i] = c.rt[i].some(x => x.on) || (s.on && c.rt[8].some(x => x.on)) ? -14 : -99));
  for (let o = 0; o < 8; o++) {
    let e = 0;
    c.rt.forEach((r, i) => {
      if (r[o].on && (i === 8 || B[680 + i] > -90)) e += lin(-20 + r[o].gain + (i === 8 ? -3 : 0));
    });
    B[1960 + o] = e ? db(e) : -99;
    B[1968 + o] = B[1960 + o];
  }
  c.outs.forEach((o, i) => {
    const f = path(c, i);
    if (!f) return (B[700 + i] = -99);
    let s = 0;
    for (let k = 0; k < 181; k += 6) s += 10 ** (f(FR[k]) / 10);
    B[700 + i] = db(s / 31) - 1;
  });
  bas = B;
}
// Needles with weight: about 0.3 s to get there and a little past it, as in a VU meter. They stop when the page is left
const ndl = [0, 1].map(() => ({ x: -37, s: 0, hot: 0 }));
let vuf = false,
  kn = null,
  nda = 0,
  ndt = 0;
function needles() {
  if (!nda) ndt = 0, (nda = requestAnimationFrame(sway));
}
function sway(t) {
  const G = document.querySelectorAll('[data-vu]');
  if (!G.length) return (nda = 0);
  nda = requestAnimationFrame(sway);
  const dt = Math.min(0.05, ndt ? (t - ndt) / 1000 : 0),
    now = Date.now() / 1000;
  ndt = t;
  G.forEach(e => {
    const k = +e.dataset.vu,
      n = ndl[k],
      i = S.vu[k],
      fake = bas[680 + i] + 9 * Math.abs(Math.sin(now * 3.4 + k * 0.3)) ** 5 - 6 + 3 * Math.sin(now * 1.3 + k),
      raw = live() ? lvl[680 + i] : lost ? -120 : fake,
      d = Number.isFinite(raw) ? raw : -120,
      to = clamp(deg(clamp(d, -120, 6)), -37, 35);
    for (let j = 0; j < 4; j++) {
      n.s += ((to - n.x) * 169 - n.s * 21) * (dt / 4);
      n.x += n.s * (dt / 4);
    }
    if (n.x < -39) (n.x = -39), (n.s = 0);
    if (n.x > 36) (n.x = 36), (n.s = 0);
    if (Number.isFinite(raw) && raw > -1) n.hot = now + 1;
    e.style.transform = `rotate(${n.x.toFixed(2)}deg)`;
    document.querySelector(`[data-vl="${k}"]`)?.classList.toggle('on', now < n.hot);
  });
}
let turn = 0,
  tk = 0,
  idle = 0;
setInterval(() => {
  if (!S) return;
  const free = !q.length && !fly.some(x => !x.poll);
  if (dsQ.length && live() && dev && !pl && free && okDsp()) dsQ.splice(0).forEach(a => tx(rd(a, 59), true));
  else if (free && !pend) autoD();
  // The bridge answers every parcel, even when the DSP does not. If one stays without an answer, the link is dead
  if (fly.length && Date.now() - fly[0].t > 8000) return closed(ws);
  if (pl && !pl.qt && !pl.bg) $('#st').textContent = 'Reading';
  if (gl && live() && !dev && !pl && okDsp() && ++tk % 40 === 0) pull(0, false, true);
  // Connected to a DSP that was still starting and did not say what it is
  if (live() && !dev && !pl && (!okDsp() || dts.length < 4) && free && ++tk % 8 === 0) for (const f of hello()) tx(f, true);
  if (total) {
    const w = [...fly.flatMap(x => x.b), ...q].filter(isW).length;
    $('#st').textContent = w ? `Sending ${Math.round(100 - (100 * w) / total)}%` : 'Live';
    if (!w) total = 0;
  }
  if (document.hidden) return;
  // Left alone: let go of the DSP. Not while listening to a solo or without EQ, because that ends when the page leaves, nor with work to finish.
  // What is not saved yet is saved first
  // Watching the needles is using the page, for half an hour
  const wat = S.tab === 'meters' && Date.now() - used_ < 1800000;
  if (S.nap && !wat && live() && Date.now() - used_ > S.nap * 1000 && !so.size && !nq.size && !pl && !pend && !q.length && !fly.some(x => !x.poll) && !$('#dlg')?.open) return uns ? commit() : sleep();
  const E = document.querySelectorAll('[data-m],[data-g]'),
    cm = $('#cmv');
  // Left alone for a while: through the server, once a second is enough
  if (live() && !fly.some(x => x.poll) && !(ON && !wat && Date.now() - used_ > 300000 && ++idle % 8)) {
    const l = [rd(0xffd8, 4), rd(0xffe9, 1)];
    const a = cm
      ? [[688, 12]]
      : S.tab === 'meters'
        ? [[680, 8]]
        : S.tab === 'signal'
        ? [
            [680, 8],
            [700, 12],
            [1968, 8],
          ]
        : E.length
          ? [[700, 12]]
          : [];
    if (a.length) {
      const [x, n] = a[turn++ % a.length];
      l.push(fr(0x14, x >> 8, x & 255, n));
    }
    if (dev && ++tk % 8 === 0)
      for (const [x, n] of [
        [0xffc8, 16],
        [0xffe0, 1],
        [0xffe7, 2],
      ])
        l.push(rd(x, n));
    ship(l, true);
  }
  if (cm && live()) {
    const v = lvl[688 + S.ch];
    cm.textContent = v === undefined ? '–' : v.toFixed(2);
  }
  const t = Date.now() / 1000,
    b = 0.6 + 0.4 * Math.abs(Math.sin(t * 3.4)) ** 6;
  E.forEach(e => {
    const g = e.dataset.g,
      a = +(e.dataset.m || g),
      o = a - 700,
      out = o >= 0 && o < 12,
      sb = out && (S.hw.sub >> o) & 1 ? S.sub : 0,
      v = live()
        ? (lvl[a] ?? -99)
        : out && (S.mute || (so.size && !so.has(o)))
          ? -99
          : bas[a] + (out ? cur + sb : 0) + 8 * Math.log10(b * (0.75 + 0.25 * Math.random())),
      k = clamp(g ? (v + 80) / 56 : (v + 72) / 60, 0, 1).toFixed(3);
    e.style.transform = g ? `scale(${k})` : `scaleX(${k})`;
  });
}, 120);
// Which outputs the subwoofer level moves, and what the knob does: one word in the DSP
const wrHw = () => {
  const v = S.hw.sub | (S.hw.knob ? 0x8000 : 0);
  wr(0xffe7, v & 255, v >> 8);
};
function grp(ids, f, v) {
  const m = ids.split(',').map(i => C().outs[i]),
    [lo, hi] = lim[f],
    x = m.find(o => o[f] + v < lo || o[f] + v > hi);
  if (!v) return render();
  if (x) {
    render();
    return toast(
      f === 'delay' && v < 0 ? `${x.name} is almost at 0 ms. Delay the others instead.` : `${x.name} is at its limit, so the group did not move.`,
    );
  }
  mark(f + ids);
  m.forEach(o => (o[f] = +(o[f] + v).toFixed(4)));
  done();
  render();
}
const A = {
  async out() {
    await fetch('logout', { method: 'POST' }).catch(() => {});
    location.replace('signin');
  },
  tun(d) {
    if (!d.v) {
      tnO = false;
      if (tn?.on) tunTx({ on: false });
      return render();
    }
    if (tn?.on) return;
    if (tn?.set && tn.host) return tunTx({ on: true });
    tnO = true;
    render();
    $('#tu')?.focus();
  },
  fwo(d) {
    fwW = fwW === d.v ? '' : d.v;
    fwM = '';
    render();
    $('#ff input')?.focus();
  },
  go(d) {
    S[d.k] = d.k === 'dst' ? +d.v : d.v;
    toast('');
    if (d.k === 'tab') {
      $('#view').scrollTop = 0;
      if (d.v === 'tune') S.ch = -1;
    }
    save();
    render();
  },
  unit() {
    S.unit = S.unit === 'cm' ? 'ms' : 'cm';
    save();
    render();
  },
  xo1(d) {
    S.sect = 'xo';
    A.ch(d);
  },
  ch(d) {
    const i = +d.i,
      top = S.ch < 0 || S.tab !== 'tune';
    S.ch = i;
    nbs.clear();
    const o = C().outs[i];
    if (!used(o, S.band))
      S.band = Math.max(
        0,
        o.peq.findIndex((p, j) => used(o, j)),
      );
    toast('');
    if (top || innerWidth < 900) {
      S.tab = 'tune';
      render();
      $('#view').scrollTop = 0;
    }
    if (so.size === 1) {
      so = new Set([i]);
      sync();
    }
    save();
    render();
  },
  all12() {
    S.ch = -1;
    toast('');
    save();
    render();
    $('#view').scrollTop = 0;
  },
  node(d) {
    S.nd = [d.k, +d.i];
    if (d.go) {
      S.tab = 'signal';
      $('#view').scrollTop = 0;
    }
    save();
    render();
    if (innerWidth < 900) $('#insp').scrollIntoView({ block: 'start' });
  },
  pair(d) {
    set(d.k, +d.v);
    render();
  },
  sub(d) {
    S.sub = clamp(S.sub + +d.d, Math.min(-24, S.sub), 12);
    sv();
    save();
    head();
  },
  clr() {
    so.clear();
    nq.clear();
    sync();
    render();
  },
  nomea() {
    S.mea[S.p] = { t: Date.now() };
    note('d' + S.p, S.mea[S.p]);
    save();
    render();
  },
  seed(d) {
    S.tab = 'dirac';
    save();
    render();
    const e = $('#dc' + d.i);
    e ? e.closest('section').scrollIntoView({ block: 'start' }) : ($('#view').scrollTop = 0);
  },
  savenow() {
    commit();
    render();
  },
  wake() {
    wake();
  },
  md() {
    const o = risky(C());
    ask(
      'Measure with Dirac Live?',
      `${fw ? `The computer has to be on the network ${fw.ssid}. After Start, run there, in the dirac folder: ./dirac.sh ${fw.ip} open. Dirac Live then` : 'Dirac Live opens on the computer and'} gets the DSP. Until you close it or press Stop, this app only shows. Preset ${S.p + 1} is in use now. The test signal does not follow the volume limit of this app, so start low.${o ? ` Check ${o.name} first. ${why(o)}` : ''}`,
      'Start',
      () => {
        if (dev && fla) {
          sync0();
          commit();
        }
        dmE = '';
        tunTx({ dirac: true });
      },
    );
  },
  mdoff() {
    tunTx({ dirac: false });
  },
  tolink() {
    if (dm) return A.go({ k: 'tab', v: 'dirac' });
    if (asleep) return wake();
    if (live() && !dev) return gl ? golive() : 0;
    if (live() && uns) return commit();
    S.tab = 'setup';
    save();
    render();
    $('#view').scrollTop = 0;
  },
  band(d) {
    S.band = +d.i;
    S.sect = 'eq';
    save();
    render();
  },
  addb() {
    const o = C().outs[S.ch],
      j = o.peq.findIndex((p, j) => !used(o, j) && !nbs.has(j));
    if (j < 0) return;
    S.band = j;
    nbs.add(j);
    change('addb', c => {
      for (const i of [S.ch, o.lq]) if (i >= 0) c.outs[i].peq[j] = pk(1000, 0, Q0.PK);
    });
  },
  vufull() {
    vuf = !vuf;
    render();
  },
  xtc() {
    const x = xtP();
    if (!x || xtB || !S.dirac) return;
    if (pend) sync0();
    xtB = true;
    q.push(Object.assign(Uint8Array.from([250, 1, S.p, +!x.on]), { raw: true })); // in the same line as the writes
    pump();
    render();
  },
  vuin(d) {
    S.vu[d.k] = (S.vu[d.k] + 1) % 8;
    save();
    render();
  },
  vol(d) {
    setVol(S.vol + +d.d);
  },
  mute() {
    S.mute = !S.mute;
    if (S.mute) hush = false; // muted by hand: the end of the reading does not bring the sound back
    tx(fr(0x17, +S.mute));
    save();
    head();
  },
  dirac() {
    S.dirac = !S.dirac;
    tx(fr(0x3f, +!S.dirac));
    save();
    render();
  },
  src(d) {
    S.src = +d.i;
    tx(fr(0x34, S.src));
    save();
    render();
  },
  preset(d, c) {
    const i = +d.i;
    if (i === S.p) return;
    // Does this browser know what the DSP has there? If not, what it would warn about is not what would play
    const known = !live() || (S.ts[i] && S.ts[i] === dts[i] && S.sg[i] === sig(S.cfg[i])),
      go = () => {
        if (live() && dev && fla) {
          sync0();
          commit();
        }
        so.clear();
        nq.clear();
        if (!known && !S.mute && !hush) {
          hush = S.mute = true;
          tx(fr(0x17, 1));
        }
        after = c ? { p: i, c } : null;
        tx(fr(0x25, i, 2)); // 2: load it, and answer when it is done. With 0 the DSP only changes the number, and goes on playing the old one
        S.p = i;
        U = [];
        R = [];
        fla = null;
        dev = live() ? null : frames(C());
        base();
        save();
        render();
        pull();
      },
      t = known && !c && risky(S.cfg[i]);
    t ? ask(`Check ${t.name} in that preset`, `${why(t)} With no series capacitor, that can burn a tweeter.`, 'Switch anyway', go) : go();
  },
  step(d) {
    const v = get(C(), d.k);
    if (d.k.endsWith('.f')) {
      set(d.k, next3(v, +d.d > 0));
      return render();
    }
    set(d.k, +(d.k.endsWith('.delay') ? v + Math.sign(d.d) * S.dst : +d.c === 1 ? v + +d.d : v + Math.sign(d.d)).toFixed(4));
    render();
  },
  tog(d) {
    set(d.k, !get(C(), d.k));
    render();
  },
  solo(d) {
    const i = d.i === undefined ? S.ch : +d.i;
    so.has(i) ? so.delete(i) : so.add(i);
    sync();
    head();
    render();
  },
  nq() {
    nq.has(S.ch) ? nq.delete(S.ch) : nq.add(S.ch);
    sync();
    render();
  },
  nqall() {
    if (nq.size) nq.clear();
    else C().outs.forEach((o, i) => nq.add(i));
    sync();
    render();
  },
  gmove(d) {
    grp(d.ids, d.f, +d.d * (d.f === 'delay' ? S.dst : 0.5));
  },
  flag(d) {
    S[d.k] = !S[d.k];
    save();
    render();
  },
  mclr() {
    S.mk = [];
    save();
    render();
  },
  bzero() {
    nbs.clear();
    change('z', c => {
      for (const i of [S.ch, c.outs[S.ch].lq]) if (i >= 0) c.outs[i].peq[S.band] = pk();
    });
  },
  flat() {
    nbs.clear();
    change('flat', c => {
      for (const i of [S.ch, c.outs[S.ch].lq]) if (i >= 0) c.outs[i].peq = newOut('').peq;
    });
    toast('All bands removed. Undo brings them back.');
  },
  bq(d) {
    const t = $(d.k.endsWith('.lp') ? '#bq2' : '#bq').value,
      B = parseBq(t),
      n = +d.n;
    if (!B.length || B.length > n) return toast(`Paste 1${n > 1 ? ' to ' + n : ''} complete biquad${n > 1 ? 's' : ''} (b0, b1, b2, a1, a2).`);
    while (B.length < n) B.push([1, 0, 0, 0, 0]);
    const go = () =>
      guarded(
        'bq',
        c => {
          for (const p of [d.k + '.x', mate(d.k + '.x')]) if (p) get(c, p.replace(/\.x$/, '')).raw = n === 1 ? B[0] : clone(B);
        },
        'Apply anyway',
      );
    // miniDSP wants a1 and a2 with the sign opposite to the one in books. The wrong one is another filter, often a loud one
    if (B.some(x => x[3] || x[4]) && B.every(book))
      return ask(
        'Sign of a1 and a2',
        'These coefficients seem to have a1 and a2 as in books. The DSP needs them with the opposite sign, as REW exports them for miniDSP.',
        'Change the sign and apply',
        () => {
          B.forEach(x => ((x[3] = -x[3]), (x[4] = -x[4])));
          B.every(stable) ? go() : toast('Refused: with the sign changed, at least one biquad is unstable.');
        },
      );
    if (!B.every(stable)) return toast('Refused: at least one biquad is unstable.');
    go();
  },
  undo() {
    hist(U, R);
  },
  redo() {
    hist(R, U);
  },
  conn() {
    if (BR) return live() ? sleep() : wake();
    if (live()) {
      bye = true;
      return closed(ws);
    }
    if (lost) {
      lost = false;
      clearTimeout(rt);
      rt = 0;
      const w = ws;
      ws = null;
      w?.close();
      return render();
    }
    if ($('#host')) S.host = $('#host').value.trim() || 'minidsp.local';
    if (!$('#host')) lost = true;
    save();
    connect();
  },
  all: sendAll,
  comp() {
    S.comp = !S.comp;
    if (!S.comp) {
      if (S.sect === 'comp') S.sect = 'eq';
      // Connected, only the preset in use can be written. One that has a compressor on shows them again
      const n = (live() ? [C()] : S.cfg).some(c => c.outs.some(o => o.comp.on));
      if (!live()) S.cfg.forEach((c, i) => i !== S.p && c.outs.forEach(o => (o.comp.on = false)));
      if (C().outs.some(o => o.comp.on)) change('comp', c => c.outs.forEach(o => (o.comp.on = false)));
      if (n) toast(live() ? 'Compressors of this preset turned off.' : 'All compressors turned off.');
    }
    save();
    render();
  },
  subch(d) {
    S.hw.sub ^= 1 << +d.i;
    wrHw();
    save();
    render();
  },
  knob(d) {
    S.hw.knob = !!d.v;
    wrHw();
    save();
    render();
  },
  learn(d) {
    tx(fr(0x35, +d.i, 1));
    toast('Now press the button on your remote.');
  },
  calc() {
    const O = C().outs.filter(o => o.dist > 0);
    if (O.length < 2) return toast('Enter at least two distances.');
    const m = Math.max(...O.map(o => o.dist));
    S.dist = false;
    change('calc', () => O.forEach(o => (o.delay = clamp(Math.round(((m - o.dist) / 34.3) * 48), 0, 960))));
    toast('Delays calculated. Undo brings the old ones back.');
  },
  async xml() {
    const data = toXML(C()),
      filename = (C().name.replace(/[^\p{L}\d _-]/gu, '') || 'preset') + '.xml';
    if (dl) return dl.save({ filename, data }).catch(() => toast('The file was not saved.'));
    if (self.claude) return toast('Saving is not available here. Use Copy .xml.');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([data], { type: 'text/xml' }));
    a.download = filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 60000);
  },
  async copyx() {
    try {
      await navigator.clipboard.writeText(toXML(C()));
      toast('.xml copied.');
    } catch {
      toast('The browser did not allow copying.');
    }
  },
  cp(d) {
    const i = +d.i,
      c = clone(C());
    c.name = (c.name + ' copy').slice(0, 24);
    ask(
      `Replace preset ${i + 1}?`,
      live()
        ? `The DSP changes to preset ${i + 1}, and "${S.cfg[i].name}" is replaced by a copy of "${C().name}". You stay in the copy.`
        : `"${S.cfg[i].name}" is replaced by a copy of "${C().name}" in this app.`,
      'Replace',
      () => {
        if (live()) return A.preset({ i }, c);
        S.cfg[i] = c;
        S.own[i] = 1;
        U = [];
        R = [];
        save();
        render();
      },
    );
  },
  rst() {
    const c = blank();
    setMeta(c, metaOf(C())); // the speakers are still the same
    c.name = 'Factory default';
    c.rt[6][0].on = c.rt[7][1].on = true; // the digital input too, as the plugin saves it on a DSP with nothing changed. There the outputs are open; here they are muted
    ask(
      'Go back to the factory default?',
      `"${C().name}" loses its filters, delays, levels and routing, and every output is muted. The filter of Dirac Live stays. You can undo it.`,
      'Factory default',
      () => change('rst', () => (S.cfg[S.p] = c)),
    );
  },
  rew() {
    const r = rew($('#rw').value),
      i = S.ch,
      skip = r.skip;
    if (!r.length) return toast(skip.length ? `Nothing imported. The DSP has no equivalent for: ${skip.join(', ')}.` : 'No REW filters found in that text.');
    while (r.length < 10) r.push(pk());
    const P = r.map(p => ({ ...p, f: clamp(p.f, 10, 20000), g: clamp(p.g, -16, 16), q: clamp(p.q, 0.5, 50) }));
    change('rew', c => {
      for (const j of [i, c.outs[i].lq]) if (j >= 0) c.outs[j].peq = clone(P);
    });
    toast(`${r.used} of ${r.used + skip.length} filters applied to ${C().outs[i].name}.${skip.length ? ` Not imported: ${skip.join(', ')}.` : ''}`);
  },
};
// With the DSP away, or with a bench that only reads, looking around works and changing does not. The network and the firmware of the ESP32 do not need the DSP
const LOOK = new Set(['go', 'vuin', 'vufull', 'unit', 'ch', 'all12', 'node', 'seed', 'tolink', 'wake', 'mdoff', 'band', 'flag', 'mclr', 'conn', 'xml', 'copyx', 'tun', 'out', 'fwo']);
const stop = any => {
  const w = locked();
  if (!w || (any && !lost && !ro && !asleep)) return false; // any: also while the preset is being read
  if ($('#wait').hidden) toast(w); // the notice already says it
  return true;
};
const ANY = new Set(['mute']);
document.addEventListener('click', e => {
  const b = e.target.closest('[data-a]');
  if (b && !b.disabled && (LOOK.has(b.dataset.a) || !stop(ANY.has(b.dataset.a)))) A[b.dataset.a](b.dataset);
});
document.addEventListener('input', e => {
  const t = e.target;
  if (/^(vol|sub)$/.test(t.id) && stop()) return head();
  if (t.id === 'vol') setVol(+t.value);
  if (t.classList.contains('ttl')) t.style.width = (t.value.length + 1) * 0.6 + 'em';
  if (t.id === 'sub') {
    S.sub = +t.value;
    sv();
    save();
    head();
  }
});
document.addEventListener('change', e => {
  const t = e.target,
    d = t.dataset;
  if (+$('#view').dataset.of !== S.p && $('#view').contains(t)) return; // typed for a preset that is not the one in use any more
  if (t.id !== 'host' && !t.closest('#tf,#ff') && stop()) {
    t.blur();
    if (t.id === 'ps') t.value = S.p;
    return render();
  }
  if (t.id === 'ps') {
    const i = t.value;
    t.value = S.p;
    t.blur();
    return A.preset({ i });
  }
  if (d.add) {
    if (t.value) set(t.value + '.on', true);
    return render();
  }
  const nv = parseFloat(t.value);
  if (/^(cap|hold|nap|guard)$/.test(t.id) && isNaN(nv)) return later(); // nothing typed: the old limit stays
  if (t.id === 'cap') {
    S.cap = clamp(Math.floor(-Math.abs(nv) * 2) / 2, -40, 0); // 12 can only mean -12, and the DSP goes in steps of half a dB
    if (S.vol > S.cap) setVol(S.cap);
    setS();
    render();
  }
  if (t.id === 'hold') {
    S.hold = clamp(Math.round(nv), 0, 600);
    setS();
    if (dev) plan(true);
    render();
  }
  if (t.id === 'nap') {
    S.nap = nv > 0 ? clamp(Math.round(nv), 10, 3600) : 0;
    setS();
    render();
  }
  if (t.id === 'guard') {
    S.guard = clamp(nv, 500, 10000);
    setS();
    render();
  }
  if (d.h) {
    if (isNaN(nv)) return later();
    const k = d.h,
      v = clamp(nv, k === 'rem' ? 4 : 0, 6553);
    S.hw[k] = +v.toFixed(1);
    const w = Math.round((k === 'rem' ? v - 1 : v) * 10);
    wr(k === 'rem' ? 0xff80 : 0xff86, w & 255, w >> 8);
    save();
    render();
  }
  if (d.copy === 'xo' && t.value !== '') {
    const j = +t.value,
      put2 = c => {
        const s = c.outs[S.ch],
          m = c.outs[j].lx;
        for (const k of [j, m])
          if (k >= 0 && k !== S.ch) {
            c.outs[k].hp = clone(s.hp);
            c.outs[k].lp = clone(s.lp);
          }
      };
    t.value = '';
    return guarded('copyx', put2, 'Copy anyway', () => toast('Crossover copied to ' + C().outs[j].name + '.'));
  }
  if (d.copy && t.value !== '') {
    const j = +t.value;
    change('copy', c => {
      c.outs[j].peq = clone(c.outs[S.ch].peq);
      const m = c.outs[j].lq;
      if (m >= 0 && m !== S.ch) c.outs[m].peq = clone(c.outs[j].peq);
    });
    toast('EQ copied to ' + C().outs[j].name + '.');
  }
  if (t.id === 'fd' && t.files[0]) {
    const f = t.files[0],
      p = S.p;
    toast('Reading the project.');
    return f
      .arrayBuffer()
      .then(b => {
        setMeas(p, { k: sKey(p), s: f.lastModified || 0, ...dproj(b) });
        render();
        toast('');
      })
      .catch(x => {
        render();
        toast(x.message);
      });
  }
  if (t.id === 'fx' && t.files[0])
    t.files[0]
      .text()
      .then(x => {
        const c = carry(fromXML(x)),
          r = risky(c);
        c.name = t.files[0].name.replace(/\.xml$/i, '').slice(0, 24);
        const go = () => {
          change('open', () => (S.cfg[S.p] = c));
          if (c.outs.some(o => o.comp.on)) {
            S.comp = true;
            save();
            render();
          }
          toast(`Opened in preset ${S.p + 1}.`);
        };
        r ? ask(`Check ${r.name} in this file`, `${why(r)} With no series capacitor, that can burn a tweeter.`, 'Open anyway', go) : go();
      })
      .catch(x => toast(x.message));
  if (!d.p) return;
  {
    const m = /^outs\.(\d+)\.name$/.exec(d.p),
      o = m && C().outs[m[1]],
      nv = m && (t.value.trim() || o.name),
      nr = m ? role(nv) : 'none';
    if (m && nr !== 'none' && nr !== o.role && role(o.name) === o.role) {
      return guarded(
        'ren',
        c => {
          c.outs[m[1]].name = nv;
          c.outs[m[1]].role = nr;
        },
        'Change anyway',
        () => toast(`${nv} is now a ${ROLES[nr].toLowerCase()}. The type is next to the name and in Setup.`),
      );
    }
  }
  if (d.t === 'string' || (t.tagName === 'SELECT' && d.t !== 'number')) {
    const m = /^outs\.(\d+)\.role$/.exec(d.p);
    set(d.p, t.value.trim() || get(C(), d.p));
    if (m && !fed(+m[1]) && t.value !== 'none' && C().outs[m[1]].role === t.value) toast(`${C().outs[m[1]].name} has no source yet, so it is not shown in the car. Connect it in Signal.`);
  }
  else {
    let v = nv / (+d.c || 1);
    if (d.p.endsWith('.dist')) v = clamp(v, 0, 1000);
    if (d.p.endsWith('.delay')) v = Math.round(v);
    set(d.p, v);
  }
  later();
});
// The decimal comma. Chrome drops it from a number field when its own language uses a point, and 1,5 would become 15
const comma = (1.1).toLocaleString(navigator.language).includes(',');
document.addEventListener('beforeinput', e => {
  if (comma || e.target.type !== 'number' || !e.data?.includes(',')) return;
  e.preventDefault();
  document.execCommand('insertText', false, e.data.replace(',', '.'));
});
document.addEventListener('paste', e => {
  if (e.target.type !== 'number') return;
  e.preventDefault();
  const v = parseFloat(e.clipboardData.getData('text').trim().replace('−', '-').replace(',', '.'));
  if (!isNaN(v)) document.execCommand('insertText', false, comma ? String(v).replace('.', ',') : String(v));
});
let drt = 0;
document.addEventListener('click', e => {
  const s = e.target.closest?.('svg.ch');
  if (!s || !S.mko || !s._m || !/^(ec|cc|cp)$/.test(s.id) || Date.now() - drt < 350 || e.target.closest('[data-n],[data-x]')) return;
  const m = s._m,
    x = (e.clientX - s.getBoundingClientRect().left - m.L) / m.w;
  if (x < 0 || x > 1) return;
  const n = S.mk.findIndex(f => Math.abs(Math.log(f / 20) / Math.log(1000) - x) * m.w < 16);
  if (n >= 0) S.mk.splice(n, 1);
  else if (S.mk.length > 5) return toast('Six markers at most.');
  else S.mk.push(+(20 * 1000 ** x).toPrecision(3));
  S.mk.sort((a, b) => a - b);
  save();
  render();
});
// Dragging a point or a crossover on the graph. It moves by what the finger moved, so nothing jumps when it is touched, and a crossover only
// starts once the finger went sideways: a swipe up or down scrolls the page
let dr = null;
document.addEventListener('pointerdown', e => {
  const n = e.target.closest?.('#ec [data-n],#ec [data-x]');
  if (!n || (dr && !e.isPrimary)) return; // one finger at a time
  if (stop()) return e.preventDefault();
  const x = n.dataset.x,
    o = C().outs[S.ch];
  if (!x) {
    e.preventDefault();
    S.band = +n.dataset.n;
    S.sect = 'eq';
  }
  const b = x ? o[x] : o.peq[S.band],
    // the lowest a tweeter that follows this drag may go without being asked: the limit in Setup, or where it is if somebody accepted less
    tw = x === 'hp' ? [S.ch, o.lx].filter(i => i >= 0 && roleOf(C(), i) === 'tw').map(i => Math.min(S.guard, C().outs[i].hp.f)) : [];
  dr = { ptr: e.pointerId, x, X: e.clientX, Y: e.clientY, f: b.f, g: b.g, min: Math.max(20, ...tw), go: false };
  if (!x) render();
});
document.addEventListener('pointermove', e => {
  if (dr?.ptr !== e.pointerId) return;
  const dx = e.clientX - dr.X,
    dy = e.clientY - dr.Y;
  if (!dr.go) {
    if (dr.x ? Math.abs(dx) < 7 : Math.hypot(dx, dy) < 4) return;
    dr.go = true;
    if (e.pointerType === 'touch') dr.X += Math.sign(dx) * 7;
  }
  const m = $('#ec')?._m;
  if (!m) return;
  const f = clamp(dr.f * 1000 ** ((e.clientX - dr.X) / m.w), dr.min, 20000);
  if (dr.x) {
    const p = `outs.${S.ch}.${dr.x}.f`;
    last.t = last.p === p ? Date.now() : 0;
    set(p, +f.toPrecision(3), 1);
    const i = document.getElementById(pid(p));
    if (i) i.value = get(C(), p);
    return;
  }
  const p = `outs.${S.ch}.peq.${S.band}`,
    k = 'drag' + S.band;
  last = { p: last.p === k ? p + '.f' : last.p, t: last.p === k ? Date.now() : 0 };
  set(p + '.f', +f.toPrecision(3));
  last = { p: p + '.g', t: last.p === p + '.f' ? Date.now() : last.t };
  nbs.add(S.band);
  set(p + '.g', Math.round((dr.g - (dy / m.h) * (m.hi - m.lo)) * 2) / 2);
  last = { p: k, t: Date.now() };
  for (const x of ['f', 'g']) {
    const i = document.getElementById(pid(p + '.' + x));
    if (i) i.value = get(C(), p + '.' + x);
  }
});
for (const x of ['pointerup', 'pointercancel'])
  document.addEventListener(x, e => {
    if (dr?.ptr === e.pointerId) {
      if (dr.go) drt = Date.now();
      dr = null;
      last = {};
      render();
    }
  });
// The volume and subwoofer bars. A mouse goes to where it clicks. A finger moves the level by what it slides sideways: a touch or a swipe to scroll
// changes nothing, so the volume cannot go to the end of the bar by accident. ptr: the finger that has it, because another one may touch the screen
let bar = null;
// The knob of Meters turns with the finger, from where it is, and the volume only goes to the DSP when it is let go. Touching it moves nothing.
// near: too close to the middle, where a small movement would be a big turn
const kang = (e, k = '#vuk') => {
  const b = $(k).getBoundingClientRect(),
    x = e.clientX - b.left - b.width / 2,
    y = e.clientY - b.top - b.height / 2;
  return { a: (Math.atan2(y, x) * 180) / Math.PI, near: Math.hypot(x, y) < b.width * 0.12 };
};
document.addEventListener('pointerdown', e => {
  if (kn || !e.target.closest?.('#vuk') || e.button || stop()) return;
  e.preventDefault();
  const k = kang(e);
  kn = { a: k.near ? null : k.a, v: S.vol, lo: Math.min(-60, S.vol), id: e.pointerId, go: false };
});
document.addEventListener('pointermove', e => {
  if (!kn || e.pointerId !== kn.id || !$('#vuk')) return;
  const k = kang(e);
  if (k.near) return (kn.a = null);
  if (kn.a !== null) {
    kn.v = clamp(kn.v + ((((k.a - kn.a + 540) % 360) - 180) * 60) / 270, kn.lo, S.cap);
    kn.go = true;
    knob();
  }
  kn.a = k.a;
});
for (const x of ['pointerup', 'pointercancel'])
  document.addEventListener(x, e => {
    if (!kn || e.pointerId !== kn.id) return;
    const { v, go } = kn,
      to = Math.round(v * 2) / 2,
      r = $('#vol');
    kn = null;
    if (x === 'pointerup' && go && to !== S.vol && $('#vuk')) {
      r.value = to;
      r.dispatchEvent(new Event('input', { bubbles: true }));
    }
    knob();
  });
// The one on the left does the same with the presets: it stops at the nearest one, and changes to it when it is let go
let kp = null;
document.addEventListener('pointerdown', e => {
  if (kn || kp || !e.target.closest?.('#vup') || e.button || stop()) return;
  e.preventDefault();
  const k = kang(e, '#vup');
  kp = { a: k.near ? null : k.a, d: pdeg(S.p), p: S.p, id: e.pointerId };
});
const near = d => clamp(Math.round((d - pdeg(0)) / 40), 0, 3);
function pknob(d, i) {
  $('#vup')?.style.setProperty('--a', d.toFixed(1) + 'deg');
  document.querySelectorAll('.nb').forEach(b => b.setAttribute('aria-pressed', +b.dataset.i === i));
}
document.addEventListener('pointermove', e => {
  if (!kp || e.pointerId !== kp.id || !$('#vup')) return;
  const k = kang(e, '#vup');
  if (k.near) return (kp.a = null);
  if (kp.a !== null) kp.d = clamp(kp.d + ((k.a - kp.a + 540) % 360) - 180, pdeg(0), pdeg(3));
  kp.a = k.a;
  pknob(kp.d, near(kp.d));
});
for (const x of ['pointerup', 'pointercancel'])
  document.addEventListener(x, e => {
    if (!kp || e.pointerId !== kp.id) return;
    const { d, p } = kp;
    kp = null;
    pknob(pdeg(S.p), S.p);
    if (x === 'pointerup' && p === S.p && near(d) !== p && $('#vup') && !stop()) A.preset({ i: near(d) }); // p: another page may have changed it meanwhile
  });
document.addEventListener('pointerdown', e => {
  const b = e.target.closest?.('.trk');
  if (!b || e.button || (bar && !e.isPrimary)) return;
  const r = b.querySelector('input'),
    w = b.getBoundingClientRect();
  if (stop(true)) return;
  bar = { r, id: r.id, ptr: e.pointerId, X: e.clientX, l: w.left, w: w.width, v: +r.value, a: +r.min, b: +r.max, go: e.pointerType === 'mouse' };
  if (bar.go) {
    e.preventDefault();
    r.focus({ preventScroll: true });
    slide(e);
  }
});
function slide(e) {
  const t = bar.b - bar.a,
    v = e.pointerType === 'mouse' ? bar.a + ((e.clientX - bar.l) / bar.w) * t : bar.v + ((e.clientX - bar.X) / bar.w) * t,
    x = clamp(Math.round(v * 2) / 2, bar.a, bar.b);
  if (x === +bar.r.value) return;
  bar.r.value = x;
  bar.r.dispatchEvent(new Event('input', { bubbles: true }));
}
document.addEventListener('pointermove', e => {
  if (bar?.ptr !== e.pointerId) return;
  if (!bar.go) {
    if (Math.abs(e.clientX - bar.X) < 8) return;
    bar.go = true;
    bar.X = e.clientX;
  }
  slide(e);
});
for (const x of ['pointerup', 'pointercancel']) document.addEventListener(x, e => bar?.ptr === e.pointerId && (bar = null));
document.addEventListener(
  'wheel',
  e => {
    const n = e.target.closest?.('#ec [data-n]');
    if (n) {
      e.preventDefault();
      if (stop()) return;
      const p = `outs.${S.ch}.peq.${n.dataset.n}.q`;
      set(p, +(get(C(), p) * (e.deltaY < 0 ? 1.1 : 1 / 1.1)).toFixed(2));
    }
  },
  { passive: false },
);
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && vuf && S.tab === 'meters') return A.vufull();
  if ((e.key === 'Enter' || e.key === ' ') && e.target.closest?.('g.spk')) {
    e.preventDefault();
    return A.ch(e.target.closest('g.spk').dataset);
  }
  if ((e.key === 'Enter' || e.key === ' ') && e.target.id === 'hv') {
    e.preventDefault();
    return e.target.click();
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z' && !/INPUT|TEXTAREA/.test(e.target.tagName)) {
    e.preventDefault();
    if (!stop()) e.shiftKey ? A.redo() : A.undo();
  }
});
function boot(h) {
  let s = null;
  try {
    s = h?.v ? h : JSON.parse(localStorage.getItem(KEY));
  } catch {}
  S = { ...fresh(), ...(s?.v === 2 && s.cfg ? s : {}) };
  delete S.lg;
  S.hw = { ...HW, ...S.hw };
  S.tab = { drive: 'listen', outs: 'tune' }[S.tab] || S.tab;
  if (!V[S.tab] || S.tab === 'one') S.tab = 'listen';
  if (!Array.isArray(S.vu) || S.vu.length !== 2) S.vu = [0, 1];
  delete S.vur;
  if (!['xo', 'eq', 'lev', 'comp'].includes(S.sect)) S.sect = 'xo';
  nbs.clear();
  S.dist = false;
  S.dst = S.dst === 5 ? 5 : 1;
  if (S.sect === 'comp' && !S.comp) S.sect = 'eq';
  if (location.protocol === 'http:') S.host = location.host; // the page comes from the bridge itself
  if (!S.g2) {
    if (S.guard === 5000) S.guard = 2000; // the default for one day
    S.g2 = true;
  }
  if (!Array.isArray(S.own)) S.own = [0, 1, 2, 3].map(i => (S.sg?.[i] ? 1 : 0));
  S.cfg.forEach(c => c.ins.forEach(s => [s.hp, s.lp].forEach(x => XI[x.t] || (x.t = 'LR_4')))); // an input has room for two biquads
  S.vol = cur = Math.min(S.vol, S.cap);
  if (!(S.hold >= 0)) S.hold = 10;
  if (!(S.nap >= 0)) S.nap = 120;
  if (!Array.isArray(S.mea)) {
    const o = S.mea;
    S.mea = [null, null, null, null];
    if (o?.c) S.mea[S.p] = o;
  }
  if (!Array.isArray(S.dfl)) S.dfl = [null, null, null, null];
  {
    const F = fresh().cfg;
    S.cfg.forEach((c, i) => {
      if (c.mt === undefined) c.mt = JSON.stringify(metaOf(c)) === JSON.stringify(metaOf(F[i])) ? 0 : 1;
    });
  }
  // Examples that an older version of this app left in this browser
  if (BR) S.cfg = S.cfg.map((c, p) => (S.own[p] ? c : unread(p, c.mt ? c : null)));
  mS = S.cfg.map(c => JSON.stringify(metaOf(c)));
  dev = frames(C());
  base();
  if (BR) lost = true; // until the DSP is there
  render();
  if (BR) connect();
}
window.claude?.hot?.snapshot?.(() => S);
window.claude?.hot?.ready ? window.claude.hot.ready(boot) : boot(window.claude?.hot?.data);
window.claude
  ?.use?.('downloads')
  .then(d => (dl = d))
  .catch(() => {});
