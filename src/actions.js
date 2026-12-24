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
let turn = 0,
  tk = 0;
setInterval(() => {
  if (!S) return;
  const free = !q.length && !fly.length;
  if (dsQ.length && live() && dev && !pl && free && okDsp()) dsQ.splice(0).forEach(a => tx(rd(a, 59), true));
  else if (free && !pend) autoD();
  // The bridge answers every parcel, even when the DSP does not. If one stays without an answer, the link is dead
  if (fly.length && Date.now() - fly[0].t > 8000) return ws.close();
  if (pl && !pl.qt && !pl.bg) $('#st').textContent = 'Reading';
  if (gl && live() && !dev && !pl && okDsp() && ++tk % 40 === 0) pull(0, false, true);
  if (total) {
    const w = [...fly.flatMap(x => x.b), ...q].filter(isW).length;
    $('#st').textContent = w ? `Sending ${Math.round(100 - (100 * w) / total)}%` : 'Live';
    if (!w) total = 0;
  }
  if (document.hidden) return;
  const E = document.querySelectorAll('[data-m],[data-g]'),
    cm = $('#cmv');
  if (live() && !q.length && !fly.length) {
    const a = cm
      ? [[688, 12]]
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
      tx(fr(0x14, x >> 8, x & 255, n), true);
    }
    tx(rd(0xffd8, 4), true);
    if (dev && ++tk % 8 === 0)
      for (const [x, n] of [
        [0xffc8, 16],
        [0xffe9, 1],
        [0xffe0, 1],
        [0xffe7, 2],
      ])
        tx(rd(x, n), true);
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
const hwv = () => S.hw.sub | (S.hw.knob ? 0x8000 : 0);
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
  ch(d) {
    const i = +d.i,
      top = S.ch < 0 || S.tab !== 'tune';
    S.ch = i;
    S.nb = -1;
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
    S.sub = clamp(S.sub + +d.d, -24, 12);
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
  tolink() {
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
      j = o.peq.findIndex((p, j) => !used(o, j));
    if (j < 0) return;
    S.band = S.nb = j;
    change('addb', c => {
      for (const i of [S.ch, o.lq]) if (i >= 0) c.outs[i].peq[j] = pk(1000, 0, 1.41);
    });
  },
  vol(d) {
    setVol(S.vol + +d.d);
  },
  mute() {
    S.mute = !S.mute;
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
  preset(d) {
    const i = +d.i;
    if (i === S.p) return;
    const go = () => {
      if (live() && dev && fla) {
        sync0();
        commit();
      }
      so.clear();
      nq.clear();
      S.p = i;
      U = [];
      R = [];
      pT = Date.now();
      fla = null;
      dev = live() ? null : frames(C());
      tx(fr(0x25, i, 0));
      base();
      save();
      render();
      pull();
    };
    const r = risky(S.cfg[i]);
    r ? ask('Tweeter unprotected in this preset', `${r.name} has its high-pass off, custom or below ${hz(S.guard)}.`, 'Switch anyway', go) : go();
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
  unsolo() {
    so.clear();
    sync();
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
    S.nb = -1;
    change('z', c => {
      for (const i of [S.ch, c.outs[S.ch].lq]) if (i >= 0) c.outs[i].peq[S.band] = pk();
    });
  },
  flat() {
    S.nb = -1;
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
    if (!B.every(stable)) return toast('Refused: at least one biquad is unstable. Check the sign of a1 and a2.');
    while (B.length < n) B.push([1, 0, 0, 0, 0]);
    const go = () =>
      change('bq', c => {
        for (const p of [d.k + '.x', mate(d.k + '.x')]) if (p) get(c, p.replace(/\.x$/, '')).raw = n === 1 ? B[0] : clone(B);
      });
    const o = C().outs[S.ch];
    o.role === 'tw' && d.k.endsWith('.hp') ? ask('Custom tweeter high-pass', guardMsg(), 'Apply anyway', go) : go();
  },
  undo() {
    hist(U, R);
  },
  redo() {
    hist(R, U);
  },
  conn() {
    if (live()) {
      bye = true;
      return ws.close();
    }
    if (lost) {
      // stop waiting for the DSP and use the app as a simulation
      lost = false;
      clearTimeout(rt);
      rt = 0;
      const w = ws;
      ws = null;
      w?.close();
      return render();
    }
    S.host = $('#host').value.trim() || 'minidsp.local';
    save();
    connect();
  },
  all: sendAll,
  comp() {
    S.comp = !S.comp;
    if (!S.comp) {
      if (S.sect === 'comp') S.sect = 'eq';
      const n = S.cfg.some(c => c.outs.some(o => o.comp.on));
      S.cfg.forEach((c, i) => i !== S.p && c.outs.forEach(o => (o.comp.on = false)));
      if (C().outs.some(o => o.comp.on)) change('comp', c => c.outs.forEach(o => (o.comp.on = false)));
      if (n) toast('All compressors turned off.');
    }
    save();
    render();
  },
  subch(d) {
    S.hw.sub ^= 1 << +d.i;
    const v = hwv();
    wr(0xffe7, v & 255, v >> 8);
    save();
    render();
  },
  knob(d) {
    S.hw.knob = !!d.v;
    const v = hwv();
    wr(0xffe7, v & 255, v >> 8);
    save();
    render();
  },
  learn(d) {
    tx(fr(0x35, +d.i, 1));
    toast('Now press the button on your remote.');
  },
  calc() {
    const O = C().outs.filter(o => o.on && o.dist > 0);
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
    const i = +d.i;
    ask(`Replace preset ${i + 1}?`, `"${S.cfg[i].name}" is replaced by a copy of "${C().name}" in this app.`, 'Replace', () => {
      const c = clone(C());
      c.name = (c.name + ' copy').slice(0, 24);
      S.cfg[i] = c;
      U = [];
      R = [];
      save();
      render();
    });
  },
  rst(d) {
    const c = { a: antiga, n: nova, v: blank, f: () => carry(factory()) }[d.w]();
    ask(
      'Reset this preset?',
      `"${C().name}" becomes "${c.name}". You can undo it.${d.w === 'f' ? ' Outputs 1 and 2 (your tweeters) get the full range with no high-pass. Do not use it with the amplifiers on.' : ''}`,
      'Reset',
      () => change('rst', () => (S.cfg[S.p] = c)),
    );
  },
  rew() {
    const r = rew($('#rw').value),
      i = S.ch;
    if (!r.length) return toast('No REW filters found in that text.');
    while (r.length < 10) r.push(pk());
    const P = r.map(p => ({ ...p, f: clamp(p.f, 10, 20000), g: clamp(p.g, -16, 16), q: clamp(p.q, 0.5, 50) }));
    change('rew', c => {
      for (const j of [i, c.outs[i].lq]) if (j >= 0) c.outs[j].peq = clone(P);
    });
    toast('Filters applied to ' + C().outs[i].name + '.');
  },
};
// With the DSP away, or with a bench that only reads, looking around works and changing does not
const LOOK = new Set(['go', 'unit', 'ch', 'all12', 'node', 'seed', 'tolink', 'band', 'flag', 'mclr', 'conn', 'xml', 'copyx', 'tun']);
const stop = () => {
  const w = locked();
  if (w) toast(w);
  return !!w;
};
document.addEventListener('click', e => {
  const b = e.target.closest('[data-a]');
  if (b && !b.disabled && (LOOK.has(b.dataset.a) || !stop())) A[b.dataset.a](b.dataset);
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
  if (!/^(host|tu|tp)$/.test(t.id) && stop()) {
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
  if (t.id === 'cap') {
    S.cap = clamp(+t.value || 0, -40, 0);
    if (S.vol > S.cap) setVol(S.cap);
    save();
    render();
  }
  if (t.id === 'hold') {
    S.hold = clamp(Math.round(+t.value || 0), 0, 600);
    note('set', { hold: S.hold });
    save();
    if (dev) plan(true);
    render();
  }
  if (t.id === 'guard') {
    S.guard = clamp(+t.value || 2000, 500, 10000);
    save();
    render();
  }
  if (d.h) {
    const k = d.h,
      v = clamp(+t.value || 0, k === 'rem' ? 4 : 0, 6553);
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
      },
      y = clone(C()),
      go = () => {
        change('copyx', put2);
        toast('Crossover copied to ' + C().outs[j].name + '.');
      };
    put2(y);
    t.value = '';
    return risky(y) && !risky(C()) ? ask('Tweeter unprotected', guardMsg(), 'Copy anyway', go) : go();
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
        r ? ask('Tweeter unprotected in this file', `${r.name} has its high-pass off, custom or below ${hz(S.guard)}.`, 'Open anyway', go) : go();
      })
      .catch(x => toast(x.message));
  if (!d.p) return;
  {
    const m = /^outs\.(\d+)\.name$/.exec(d.p),
      o = m && C().outs[m[1]],
      nv = m && (t.value.trim() || o.name),
      nr = m ? role(nv) : 'none';
    if (m && nr !== 'none' && nr !== o.role && role(o.name) === o.role) {
      const go = () => {
          change('ren', c => {
            c.outs[m[1]].name = nv;
            c.outs[m[1]].role = nr;
          });
          toast(`${nv} is now a ${ROLES[nr].toLowerCase()}. The type is next to the name and in Setup.`);
        },
        y = clone(C());
      y.outs[m[1]].role = nr;
      return risky(y) && !risky(C()) ? ask('Tweeter unprotected', guardMsg(), 'Change anyway', go) : go();
    }
  }
  if (d.t === 'string' || (t.tagName === 'SELECT' && d.t !== 'number')) set(d.p, t.value.trim() || get(C(), d.p));
  else {
    let v = parseFloat(t.value) / (+d.c || 1);
    if (d.p.endsWith('.delay')) v = Math.round(v);
    set(d.p, v);
  }
  render();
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
let dr = null;
document.addEventListener('pointerdown', e => {
  const n = e.target.closest?.('#ec [data-n],#ec [data-x]');
  if (!n) return;
  e.preventDefault();
  if (stop()) return;
  const x = n.dataset.x;
  if (x) S.sect = 'xo';
  else {
    S.band = +n.dataset.n;
    S.sect = 'eq';
  }
  render();
  dr = { s: $('#ec'), x };
});
document.addEventListener('pointermove', e => {
  if (!dr) return;
  const s = (dr.s = $('#ec')),
    r = s.getBoundingClientRect(),
    m = s._m,
    o = C().outs[S.ch];
  let f = 20 * 1000 ** clamp((e.clientX - r.left - m.L) / m.w, 0, 1);
  if (dr.x) {
    const p = `outs.${S.ch}.${dr.x}.f`;
    if (dr.x === 'hp' && o.role === 'tw' && o.hp.f >= S.guard) f = Math.max(f, S.guard);
    last.t = last.p === p ? Date.now() : 0;
    set(p, +f.toPrecision(3));
    const i = document.getElementById(pid(p));
    if (i) i.value = get(C(), p);
    return;
  }
  const p = `outs.${S.ch}.peq.${S.band}`,
    k = 'drag' + S.band;
  last = { p: last.p === k ? p + '.f' : last.p, t: last.p === k ? Date.now() : 0 };
  set(p + '.f', +f.toPrecision(3));
  last = { p: p + '.g', t: last.p === p + '.f' ? Date.now() : last.t };
  S.nb = S.band;
  set(p + '.g', Math.round((m.hi - ((e.clientY - r.top - m.T) / m.h) * (m.hi - m.lo)) * 2) / 2);
  last = { p: k, t: Date.now() };
  for (const x of ['f', 'g']) {
    const i = document.getElementById(pid(p + '.' + x));
    if (i) i.value = get(C(), p + '.' + x);
  }
});
for (const x of ['pointerup', 'pointercancel'])
  document.addEventListener(x, () => {
    if (dr) {
      dr = null;
      drt = Date.now();
      last = {};
      render();
    }
  });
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
  if ((e.key === 'Enter' || e.key === ' ') && e.target.closest?.('.spk')) {
    e.preventDefault();
    return A.ch(e.target.closest('.spk').dataset);
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z' && !/INPUT|TEXTAREA/.test(e.target.tagName)) {
    e.preventDefault();
    if (!stop()) e.shiftKey ? A.redo() : A.undo();
  }
});
// State saved by the first version: bands were in reverse order and links covered EQ and crossover together
function migrate(s) {
  if (s?.v !== 1) return s;
  const n = { 'ODR (antiga)': 'ODR (old tune)', 'Base nova': 'New base', 'Vazio 3': 'Empty 3', 'Vazio 4': 'Empty 4', Vazio: 'Empty' };
  s.cfg.forEach(c => {
    c.name = n[c.name] || c.name;
    c.ins.forEach((x, i) => {
      x.dn = c.dn?.[i] || `Input${i + 1}d`;
      x.lh = x.ll = -1;
    });
    c.outs.forEach(o => {
      o.peq.reverse();
      o.lq = o.lx = o.link ?? -1;
      delete o.link;
    });
    delete c.dn;
  });
  return { ...fresh(), cfg: s.cfg, p: s.p, vol: s.vol, cap: s.cap, guard: s.guard, host: s.host };
}
function boot(h) {
  let s = null;
  try {
    s = h?.v ? h : JSON.parse(localStorage.getItem(KEY));
  } catch {}
  try {
    s = migrate(s);
  } catch {
    s = null;
  }
  S = { ...fresh(), ...(s?.cfg ? s : {}) };
  S.hw = { ...HW, ...S.hw };
  S.tab = { drive: 'listen', outs: 'tune' }[S.tab] || S.tab;
  if (!V[S.tab] || S.tab === 'one') S.tab = 'listen';
  if (!['xo', 'eq', 'lev', 'comp'].includes(S.sect)) S.sect = 'xo';
  S.nb = -1;
  S.dist = false;
  S.dst = S.dst === 5 ? 5 : 1;
  if (S.sect === 'comp' && !S.comp) S.sect = 'eq';
  if (!S.host && location.protocol === 'http:') S.host = location.host;
  S.vol = cur = Math.min(S.vol, S.cap);
  if (!(S.hold >= 0)) S.hold = 10;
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
  mS = S.cfg.map(c => JSON.stringify(metaOf(c)));
  dev = frames(C());
  base();
  render();
  if (ON || location.protocol === 'http:') connect();
}
window.claude?.hot?.snapshot?.(() => S);
window.claude?.hot?.ready ? window.claude.hot.ready(boot) : boot(window.claude?.hot?.data);
window.claude
  ?.use?.('downloads')
  .then(d => (dl = d))
  .catch(() => {});
