const $ = s => document.querySelector(s),
  KEY = 'dsp812-v1',
  clone = o => JSON.parse(JSON.stringify(o)),
  clamp = (v, a, b) => Math.min(b, Math.max(a, v)),
  nf = (v, d = 1) => (+(+v).toFixed(d)).toString().replace('-', '−'),
  hz = f => (f >= 1000 ? nf(f / 1000, 2) + ' kHz' : nf(f, 0) + ' Hz'),
  hs = f => (f >= 1000 ? nf(f / 1000, 2) + 'k' : nf(f, 0));
const empt = n => Object.assign(blank(), { name: n }),
  HW = { sub: 0x300, knob: false, rem: 4, off: 3, fw: '', dg: [], dd: [] };
const fresh = () => ({
  v: 2,
  cfg: [antiga(), nova(), empt('Empty 3'), empt('Empty 4')],
  p: 0,
  vol: -24,
  sub: 0,
  mute: false,
  src: 0,
  dirac: true,
  cap: -10,
  guard: 2000,
  tab: 'listen',
  ch: -1,
  sect: 'xo',
  band: 0,
  nb: -1,
  unit: 'ms',
  tb: 'lev',
  side: 'L',
  dst: 1,
  dist: false,
  nd: ['d', 0],
  unu: false,
  more: false,
  lg: false,
  sum: false,
  ph: false,
  mko: false,
  mk: [],
  comp: false,
  mea: [null, null, null, null],
  dfl: [null, null, null, null],
  mon: true,
  ts: [0, 0, 0, 0],
  sg: [0, 0, 0, 0],
  hold: 10,
  host: '',
  hw: { ...HW },
});
let S,
  U = [],
  R = [],
  last = {},
  so = new Set(),
  nq = new Set(),
  cur,
  dev = null,
  ws = null,
  q = [],
  busy = 0,
  log = [],
  lvl = {},
  ask2 = null,
  dl = null,
  full = false;
let dses = [],
  dsN = [],
  dsB = [],
  dsQ = [],
  dfP = -1,
  dfE = '',
  dfT = '',
  dfZ = 0,
  prT = '',
  meaR = [],
  wt = null;
const sKey = p => (dses[p] ? dses[p].n + '|' + dses[p].t + '|' + dses[p].d : ''),
  askS = () => {
    dfE = '';
    dfT = '';
    dfZ = 0;
    dsQ = [0, 59].map(o => 0xf000 | (S.p << 8) | o);
  };
const C = () => S.cfg[S.p],
  col = r => `var(--${r})`,
  bytes = u => [...u].map(x => x.toString(16).padStart(2, '0')).join(' ');
const save = () => {
  try {
    localStorage.setItem(KEY, JSON.stringify(S));
  } catch {}
};
let tt;
const toast = m => {
  $('#toast').textContent = m;
  clearTimeout(tt);
  tt = setTimeout(() => ($('#toast').textContent = ''), 3800);
};
// Speaker types are not in the DSP: keep the current ones when a file has no names, so the tweeter guard still works
const carry = c => {
  c.outs.forEach((o, i) => {
    if (o.role === 'none') o.role = C().outs[i].role;
  });
  return c;
};
const ask = (t, p, y, fn) => {
  $('#dt').textContent = t;
  $('#dp').textContent = p;
  $('#dy').textContent = y;
  ask2 = fn;
  $('#dlg').showModal();
};
$('#dy').onclick = () => {
  const f = ask2;
  ask2 = null;
  $('#dlg').close();
  f?.();
};
$('#dn').onclick = () => $('#dlg').close();
$('#dlg').onclose = () => {
  if (ask2) {
    ask2 = null;
    render();
  }
};
// Link: binary USB frames over WebSocket, one at a time
const live = () => ws?.readyState === 1;
function tx(u, quiet) {
  if (!quiet) {
    log.unshift((live() ? '→ ' : '· ') + bytes(u));
    log.length = Math.min(log.length, 80);
    const l = $('#log');
    if (l) l.textContent = log.join('\n');
  }
  if (live()) {
    q.push(u);
    pump();
  }
}
function pump() {
  if (busy || !q.length || !live()) return;
  ws.send(q.shift());
  busy = setTimeout(() => {
    busy = 0;
    pump();
  }, 250);
}
function rx(u) {
  clearTimeout(busy);
  busy = 0;
  const a = (u[2] << 8) | u[3],
    d = new DataView(u.buffer, u.byteOffset),
    w = i => u[i] | (u[i + 1] << 8);
  let r = 0;
  if (u[1] === 5 && a === 0xffc8 && u[0] >= 20) {
    const t = [0, 1, 2, 3].map(i => d.getUint32(4 + 4 * i));
    if (dts.length < 4) {
      dts = t;
      setTimeout(pull);
    } else if (!q.some(x => x[1] === 4 && x[2] === 255 && x[3] > 199 && x[3] < 216)) {
      const ch = t[S.p] !== dts[S.p],
        go = () => (pl ? 0 : pend || q.some(isW) ? setTimeout(go, 300) : pull(0, true));
      dts = t;
      if (ch && dev) go();
    }
  }
  if (u[1] === 5) {
    if (a === 0xffd8 && u[0] >= 8) {
      const p = u[4] & 3;
      if (p !== S.p && Date.now() - pT > 700 && !q.some(x => x[1] === 0x25)) {
        S.p = p;
        U = [];
        R = [];
        so.clear();
        nq.clear();
        dev = null;
        r = 1;
        clearTimeout(rpT);
        rpT = setTimeout(pull, 250 + 500 * Math.random());
      }
      if (S.src !== u[5]) {
        S.src = u[5];
        r = 1;
      }
      if (cur === S.vol && !q.some(x => x[1] === 0x42)) cur = S.vol = -u[6] / 2;
      S.mute = !!u[7];
      head();
    }
    if (a === 0xffe9) {
      const v = 12 - u[4] / 2;
      if (v !== S.sub && !q.some(x => x[1] === 0x42)) {
        S.sub = v;
        r = 1;
      }
    }
    if (a === 0xffe0) {
      const v = !u[4];
      if (v !== S.dirac && !q.some(x => x[1] === 0x3f)) {
        S.dirac = v;
        r = 1;
      }
    }
    if (a === 0xffa1) {
      S.hw.dsp = u[4];
      r = 1;
    }
    if (a === 0xffe7) {
      const v = w(4) & 0xfff,
        k = !!(w(4) & 0x8000);
      if ((v !== S.hw.sub || k !== S.hw.knob) && !q.some(x => x[1] === 4)) {
        S.hw.sub = v;
        S.hw.knob = k;
        r = 1;
      }
    }
    if (a === 0xff80 && u[0] >= 16) {
      S.hw.rem = w(4) / 10 + 1;
      S.hw.off = w(10) / 10;
      r = 1;
    }
  }
  if (u[1] === 0x31 && u[0] >= 5) {
    S.hw.fw = u[2] + '.' + String(u[3]).padStart(2, '0');
    S.hw.id = u[4];
    r = 1;
  }
  if (u[1] === 5 && a >= 0xf000 && a < 0xf400 && u[0] >= 63) {
    const p = (a >> 8) & 3,
      o = a & 255,
      B = (dsB[p] ??= new Uint8Array(118));
    if (o === 0 || o === 59) {
      B.set(u.subarray(4, 63), o);
      if (o) {
        dses[p] = dsess(B);
        dsN[p] = 1;
        if (p === S.p && S.tab === 'dirac') softR();
      }
    }
  }
  if (wt?.m(u)) {
    const w = wt;
    wt = null;
    w.r(u);
  }
  if (u[1] === 8) pulled(u);
  if (u[1] === 0x14) for (let i = 0; 4 + 4 * i + 4 <= u[0]; i++) lvl[a + i] = d.getFloat32(4 + 4 * i, true);

  if (r) softR();
  pump();
}
const rd = (a, n) => fr(5, a >> 8, a & 255, n),
  wr = (a, ...b) => tx(fr(4, a >> 8, a & 255, ...b));
let bye = false;
function connect() {
  ws?.close();
  try {
    ws = new WebSocket(`ws://${S.host}/ws`);
    ws.binaryType = 'arraybuffer';
  } catch {
    return toast('Could not open the link. This preview blocks it; it works on the page served by the ESP32.');
  }
  ws.onopen = () => {
    dses = [];
    dsN = [];
    dsB = [];
    dsQ = [];
    meaR = [];
    prT = '';
    lsS = '';
    lisB = false;
    mR = [];
    fla = null;
    S.hw.dsp = S.hw.id = 0;
    dev = null;
    q = [];
    busy = 0;
    for (const f of [rd(0xffd8, 4), rd(0xffe9, 1), rd(0xffe0, 1), rd(0xffa1, 1), fr(0x31, 1), rd(0xffe7, 2), rd(0xff80, 12), rd(0xffc8, 16)]) tx(f);
    dts = [];
    stamped.clear();
    clearTimeout(rt);
    render();
  };
  ws.onmessage = e => {
    const u = new Uint8Array(e.data);
    u[0] === 254 ? echo(u.subarray(1)) : u[0] === 253 ? noted(u.subarray(1)) : u[0] === 251 ? tunned(u.subarray(1)) : rx(u);
  };
  ws.onclose = () => {
    pl = null;
    gl = false;
    tn = null;
    tnO = false;
    if (!S) return;
    if (dev && (pend || q.some(isW))) S.ts[S.p] = 0;
    const again = dev || dts.length || rt;
    if (dev && fla) ramB = { p: S.p, f: dev, fl: fla, u: pendF() };
    clearTimeout(cmT);
    uns = false;
    fla = null;
    ws = null;
    q = [];
    dev = frames(C());
    save();
    render();
    if (again && !bye) {
      clearTimeout(rt);
      rt = setTimeout(connect, 2000);
    }
    bye = false;
  };
  ws.onerror = () => rt || toast('No answer from the ESP32 at ' + S.host);
}
// Solo and EQ bypass are listening states: they reach the DSP but never the preset or the .xml
function heard() {
  if (!nq.size) return C();
  const c = clone(C());
  nq.forEach(i =>
    c.outs[i].peq.forEach(p => {
      p.g = 0;
      delete p.raw;
      if (p.t === 'APF') p.t = 'PK';
    }),
  );
  return c;
}
function eff() {
  if (!so.size) return heard();
  const c = clone(heard());
  c.outs.forEach((o, i) => {
    if (!so.has(i)) o.on = false;
  });
  return c;
}
// What plays is in the DSP's working memory, lost when it loses power; the preset is in its flash. Every write can go to one, the
// other or both (bits 20 and 40 of the first address byte; the bypass of a filter always goes to both). So a change is heard at
// once and is saved to the flash when things have stood still for S.hold seconds. Solo and "listen without EQ" never reach the flash.
let fla = null,
  cmT = 0,
  ramB = null,
  uns = false,
  lisB = false,
  mS = [],
  mR = [],
  lsT = 0;
const sameF = (a, b) => !!a && !!b && a.length === b.length && a.every((x, i) => x === b[i]),
  sameM = (A, B) => {
    if (!A || !B || A.size !== B.size) return false;
    for (const [k, u] of A) if (!sameF(u, B.get(k))) return false;
    return true;
  };
const flg = (u, x) => {
    const v = u.slice();
    v[2] = x;
    let s = 0;
    for (let i = 0; i < v.length - 1; i++) s += v[i];
    v[v.length - 1] = s & 255;
    return v;
  },
  isB = k => k.endsWith('b');
let svS = '[[],[]]';
function toSave() {
  const f = [],
    n = [],
    x = (u, b) => bytes(flg(u, b)).replace(/ /g, '');
  if (dev && fla)
    for (const [k, u] of frames(C()))
      if (!isB(k)) {
        if (uns && !sameF(fla.get(k), u)) f.push(x(u, 0xc0));
        if ((so.size || nq.size) && !sameF(dev.get(k), u)) n.push(x(u, 0xa0));
      }
  const s = JSON.stringify([f, n]);
  if (s !== svS) {
    svS = s;
    note('sav', { p: S.p, f, u: n });
  }
}
function pendF(m) {
  if (!fla) return false;
  m = m || frames(C());
  for (const [k, u] of m) if (!isB(k) && !sameF(fla.get(k), u)) return true;
  return false;
}
function plan(own) {
  clearTimeout(cmT);
  uns = live() && !!dev && pendF();
  if (uns) cmT = setTimeout(commit, Math.max(0.2, S.hold) * 1000 + (own ? 0 : 800 + 1500 * Math.random()));
  if (own) toSave();
  head();
}
function commit(direct) {
  clearTimeout(cmT);
  if (!live() || !dev || !fla) return;
  const m = frames(C());
  let n = 0;
  for (const [k, u] of m) {
    if (isB(k) || sameF(fla.get(k), u)) continue;
    const f = flg(u, 0xc0);
    if (direct === true)
      try {
        ws.send(f);
      } catch {}
    else tx(f, true);
    fla.set(k, u);
    n++;
  }
  uns = false;
  if (n) toSave();
  if (n && direct !== true) stamp();
  keep();
  head();
  if (S.tab === 'setup') softR();
}
for (const x of ['pagehide', 'visibilitychange'])
  addEventListener(x, () => {
    if ((x === 'pagehide' || document.hidden) && live() && dev && fla) {
      sync0();
      commit(true);
    }
  });
function note(k, v) {
  if (live())
    try {
      ws.send(Uint8Array.from([253, ...new TextEncoder().encode(JSON.stringify({ k, v }))]));
    } catch {}
}
// Names, speaker types, pairs, distances and the frequency of bands at 0 dB are not in the DSP: the bridge keeps them for every page
const metaOf = c => ({
  n: c.name,
  i: c.ins.map(s => [s.name, s.dn, s.lh, s.ll]),
  o: c.outs.map(o => [o.name, o.role, o.dist || 0, o.lq, o.lx, o.peq.map(p => (!p.g && p.t !== 'APF' && !p.raw ? [p.t, p.f, p.q] : 0))]),
});
function setMeta(c, v) {
  c.name = v.n;
  v.i.forEach((x, k) => {
    const s = c.ins[k];
    if (s) [s.name, s.dn, s.lh, s.ll] = x;
  });
  v.o.forEach((x, k) => {
    const o = c.outs[k];
    if (!o) return;
    [o.name, o.role, o.dist, o.lq, o.lx] = x;
    (x[5] || []).forEach((z, j) => {
      const b = o.peq[j];
      if (z && b && !b.g && b.t !== 'APF' && !b.raw) [b.t, b.f, b.q] = z;
    });
  });
}
const pub = p => {
  if (live() && dev) note('m' + p, { t: S.cfg[p].mt || 0, ...metaOf(S.cfg[p]) });
};
function meta() {
  S.cfg.forEach((c, p) => {
    const s = JSON.stringify(metaOf(c));
    if (mS[p] === undefined) mS[p] = s;
    else if (s !== mS[p]) {
      mS[p] = s;
      c.mt = Date.now();
      pub(p);
    }
  });
}
let sq;
function sync0() {
  clearTimeout(sq);
  pend = false;
  meta();
  if (live() && !dev) return;
  const n = frames(eff());
  if (!live()) {
    dev = n;
    return;
  }
  if (!fla) fla = new Map(dev);
  said();
  const m = frames(C());
  let big = 0,
    w = 0;
  for (const [k, u] of n) if (!sameF(dev.get(k), u)) big++;
  const now = !(S.hold > 0) || big > 40;
  for (const [k, u] of n) {
    const r = !sameF(dev.get(k), u),
      p = m.get(k);
    if (isB(k)) {
      if (r) {
        tx(u);
        fla.set(k, p);
        w++;
      }
      continue;
    }
    const f = now && !sameF(fla.get(k), p);
    if (r && f && sameF(u, p)) {
      tx(u);
      fla.set(k, p);
      w++;
    } else {
      if (r) tx(flg(u, 0xa0));
      if (f) {
        tx(flg(p, 0xc0));
        fla.set(k, p);
        w++;
      }
    }
  }
  dev = n;
  if (w) {
    const p = S.p;
    clearTimeout(stT);
    stT = setTimeout(() => {
      if (live() && dev && p === S.p) {
        stamp();
        keep();
      }
    }, 300);
  }
  plan(true);
  keep();
}
function sync() {
  clearTimeout(sq);
  pend = true;
  said();
  sq = setTimeout(sync0, 60);
}
const okDsp = () => [97, 98, 255].includes(S.hw.dsp) && [11, 25].includes(S.hw.id);
// Live link, the way the official plugin does it: each preset has a stamp in the DSP. Same stamp and same tuning here: live at once
let dts = [],
  stamped = new Set(),
  pend = false,
  pT = 0,
  total = 0,
  rt = 0;
const sig = c => {
  let h = 2166136261;
  for (const u of frames(c).values()) for (const b of u) h = Math.imul(h ^ b, 16777619);
  return h >>> 0;
};
const isW = u => ![5, 8, 0x14, 0x31, 0x38, 0x39, 0x3d].includes(u[1]),
  keep = () => {
    S.lis = so.size || nq.size ? lisV() : null;
    if (uns || so.size || nq.size) S.ts[S.p] = 0;
    else {
      S.ts[S.p] = dts[S.p] || 0;
      S.sg[S.p] = sig(C());
    }
    save();
  };
function stamp() {
  const t = 1 + Math.floor(Math.random() * 1e8);
  dts[S.p] = t;
  stamped.add(S.p);
  tx(fr(4, 255, 200 + 4 * S.p, (t >>> 24) & 255, (t >>> 16) & 255, (t >>> 8) & 255, t & 255), true);
}
function adopt() {
  if (!live() || dev || !okDsp() || dts.length < 4) return;
  if (S.ts[S.p] && S.ts[S.p] === dts[S.p] && S.sg[S.p] === sig(C())) {
    dev = frames(C());
    fla = new Map(dev);
    toast('Live: every change goes straight to the DSP.');
    render();
  } else {
    gl = true;
    toast('The preset could not be read from the DSP yet. Still trying.');
    render();
  }
}
// The DSP keeps each preset in its flash, and command 08 reads it back: section 1 is the 1976 values, section 2 the bypassed filters.
// So the preset shown is always the one in the DSP. Sending everything is left for a DSP that does not answer, or holds no preset.
let pl = null,
  gl = false,
  stT = 0,
  rpT = 0;
function pull(n = 0, qt = false, bg = false) {
  clearTimeout(rpT);
  if (!live()) return;
  if (!okDsp()) {
    gl = true;
    return head();
  }
  if (!qt) {
    if (!bg) gl = false;
    dev = null;
  }
  pl = { s: 1, b: [], need: 7 + 4 * NW, at: -1, t: Date.now(), n, qt, bg };
  tx(fr(8, 1, 59), true);
  head();
}
function repull(k = 1) {
  const n = (pl?.n || 0) + k,
    qt = pl?.qt,
    bg = pl?.bg;
  pl = null;
  clearTimeout(rpT);
  if (n > 7) {
    if (qt) rpT = setTimeout(() => pl || !dev || pull(0, true), 2000 + 2000 * Math.random());
    else if (!bg) {
      gl = true;
      adopt();
      render();
    }
    return;
  }
  rpT = setTimeout(() => pull(n, qt, bg), 100 + 400 * Math.random() * n);
}
function pulled(u) {
  if (!pl) return;
  const n = u[0] - 5,
    at = (u[2] << 16) | (u[3] << 8) | u[4];
  if (n < 1 || !at) return repull(4);
  if (pl.at >= 0 && at !== pl.at) return repull();
  for (let i = 0; i < n; i++) pl.b.push(u[5 + i]);
  pl.at = at + n;
  pl.t = Date.now();
  if (pl.s === 2 && pl.need === 3 && pl.b.length >= 3) {
    pl.need = (pl.b[1] << 8) | pl.b[2];
    if (pl.b[0] !== 5 || pl.need < 3 || pl.need > 3000) return repull(4);
  }
  if (pl.b.length < pl.need) return tx(fr(8, 128 | pl.s, Math.min(59, pl.need - pl.b.length)), true);
  if (pl.s === 1) {
    pl.w = Uint8Array.from(pl.b.slice(7, pl.need));
    pl.s = 2;
    pl.b = [];
    pl.need = 3;
    pl.at = -1;
    return tx(fr(8, 2, 59), true);
  }
  const by = new Map();
  for (let i = 3; i + 2 < pl.need; i += 3) by.set((pl.b[i + 1] << 8) | pl.b[i + 2], pl.b[i] > 127);
  const w = pl.w,
    qt = pl.qt;
  pl = null;
  got(w, by, qt);
}
// w and by are what the flash holds for this preset
function got(w, by, qt) {
  const old = C(),
    rb = !qt && ramB && ramB.p === S.p ? ramB : null;
  ramB = null;
  let c = old,
    diff = false,
    mine = false;
  if (!matches(old, w, by)) {
    c = decode(w, by, old);
    if (!c) {
      if (qt || pl?.bg) return;
      gl = true;
      adopt();
      return render();
    }
    // The link dropped with changes not saved yet, and nobody touched the flash meanwhile: carry on from where this page was
    if (rb && rb.u && sameM(rb.fl, frames(c))) {
      c = old;
      mine = true;
    } else diff = sig(c) !== sig(old);
  }
  if (diff && !qt) {
    U.push([S.p, JSON.stringify(old)]);
    if (U.length > 60) U.shift();
    R = [];
    last = {};
  }
  S.cfg[S.p] = c;
  fla = mine ? rb.fl : frames(c);
  if (!qt) {
    const L = S.lis && S.lis[0] === S.p ? S.lis : null;
    so = new Set(L ? L[1] : []);
    nq = new Set(L ? L[2] : []);
  }
  // The working memory cannot be read. It is taken to hold what the pages last put there; where that is in doubt, it is written again
  if (qt) dev = frames(eff());
  else if (mine) {
    dev = frames(eff());
    for (const [k, u] of frames(C())) if (!isB(k) && !sameF(fla.get(k), u)) dev.set(k, fla.get(k));
  } else dev = rb ? rb.f : lisB ? frames(eff()) : frames(C());
  if (gl) {
    gl = false;
    if ($('#dlg').open) $('#dlg').close();
  }
  if (qt) {
    plan();
    keep();
  } else {
    sync0();
    said();
    for (let p = 0; p < 4; p++) {
      if (mR[p] === undefined || (S.cfg[p].mt || 0) > mR[p]) pub(p);
      if (S.mea[p] && !meaR[p]) note('d' + p, S.mea[p]);
    }
    askS();
  }
  base();
  save();
  if (!qt)
    toast(
      diff ? 'Read from the DSP. The copy kept here was different: Undo, on the Tune page, brings it back.' : 'Live. This is the tuning in the DSP.',
    );
  if (!qt) render();
  else if (diff) softR();
}
let eq = [],
  eT = 0,
  needR = false,
  lsS = '';
const lisV = () => [S.p, [...so].sort((x, y) => x - y), [...nq].sort((x, y) => x - y)];
function said() {
  if (!live() || !dev) return;
  const v = lisV(),
    s = JSON.stringify(v);
  if (s === lsS) return;
  lsS = s;
  note('lis', v);
}
function noted(u) {
  let m;
  try {
    m = JSON.parse(new TextDecoder().decode(u));
  } catch {
    return;
  }
  const v = m.v,
    k = m.k;
  if (!v) return;
  if (k === 'set') {
    if (v.hold >= 0 && v.hold <= 600 && v.hold !== S.hold) {
      S.hold = v.hold;
      save();
      if (dev) plan();
      softR();
    }
    return;
  }
  if (/^d[0-3]$/.test(k)) {
    const p = +k[1],
      o = S.mea[p];
    meaR[p] = true;
    if ((v.t || 0) < (o?.t || 0)) note(k, o);
    else if ((v.t || 0) > (o?.t || 0) && (v.c === undefined || okMea(v))) {
      S.mea[p] = v;
      save();
      if (p === S.p) softR();
    }
    return;
  }
  if (/^m[0-3]$/.test(k)) {
    const p = +k[1],
      c = S.cfg[p];
    if (!Array.isArray(v.o) || !Array.isArray(v.i)) return;
    mR[p] = v.t || 0;
    if ((v.t || 0) >= (c.mt || 0)) {
      setMeta(c, v);
      c.mt = v.t || 0;
      mS[p] = JSON.stringify(metaOf(c));
      save();
      head();
      softR();
    } else pub(p);
    return;
  }
  if (k !== 'lis' || !Array.isArray(v) || !Array.isArray(v[1]) || !Array.isArray(v[2])) return;
  lsS = JSON.stringify(v);
  if (v[0] !== S.p) return;
  const on = v[1].length || v[2].length;
  if (!dev) {
    S.lis = on ? v : null;
    lisB = true;
    return;
  }
  so = new Set(v[1]);
  nq = new Set(v[2]);
  S.lis = on ? v : null;
  save();
  head();
  softR();
  // The page that sent this puts it in the DSP, and its writes arrive here as copies. If they do not, this page does it
  clearTimeout(lsT);
  lsT = setTimeout(() => {
    if (live() && dev && !pend) sync0();
  }, 500);
}
// Do not redraw under a field being typed in or a point being dragged: do it when that ends
function softR() {
  const e = document.activeElement;
  if (dr || (e && $('#view').contains(e) && /^(INPUT|SELECT|TEXTAREA)$/.test(e.tagName) && !/^(checkbox|radio|file|range)$/.test(e.type)))
    needR = true;
  else {
    needR = false;
    render();
  }
}
for (const x of ['focusout', 'pointerup']) document.addEventListener(x, () => needR && setTimeout(() => needR && softR(), 60));
function echo(f) {
  const c = f[1];
  if (c === 4 && f[2] === 255 && f[3] > 199 && f[3] < 216 && f[0] >= 8) {
    dts[(f[3] - 200) >> 2] = ((f[4] << 24) | (f[5] << 16) | (f[6] << 8) | f[7]) >>> 0;
    return;
  }
  if (c === 0x13 || c === 0x30 || c === 0x19) {
    eq.push(f.slice());
    clearTimeout(eT);
    eT = setTimeout(echoed, 30);
    return;
  }
  if (c === 7 && f[2] === 2) {
    clearTimeout(rpT);
    rpT = setTimeout(() => pl || !dev || pull(0, true), 500);
    return;
  }
  if (c === 0x12 || c === 6 || c === 7) return;
  tx(rd(0xffd8, 4), true);
  for (const [x, n] of [
    [0xffe9, 1],
    [0xffe0, 1],
    [0xffe7, 2],
  ])
    tx(rd(x, n), true);
}
function echoed() {
  if (!eq.length || !dev || !fla) return void (eq = []);
  if (pend || pl || q.some(isW)) {
    clearTimeout(eT);
    eT = setTimeout(echoed, 120);
    return;
  }
  const E = eq,
    was = sig(C());
  eq = [];
  const put = (m, f) => {
    const a = (f[3] << 8) | f[4];
    if (f[1] === 0x19) m.by.set(a, f[2] > 127);
    else {
      const o = f[1] === 0x13 ? 5 : 7,
        n = f[1] === 0x13 ? f[0] - 5 : 20;
      for (let i = 0; i < n && 4 * a + i < m.w.length; i++) m.w[4 * a + i] = f[o + i];
    }
  };
  // What another page saved to the flash is the preset
  const F = E.filter(f => f[1] === 0x19 || !(f[2] & 0x20));
  if (F.length) {
    const m = image(C());
    F.forEach(f => put(m, f));
    if (!matches(C(), m.w, m.by)) {
      const c = decode(m.w, m.by, C());
      if (c) S.cfg[S.p] = c;
    }
    const M = frames(C());
    for (const f of F) {
      const a = (f[3] << 8) | f[4];
      if (f[1] === 0x19) {
        const u = M.get(a + 'b');
        u && fla.set(a + 'b', u);
      } else
        for (let k = 0; k < (f[1] === 0x13 ? (f[0] - 5) / 4 : 5); k += f[1] === 0x13 ? 1 : 5) {
          const u = M.get(a + k + '');
          u && fla.set(a + k + '', u);
        }
    }
  }
  // What it put in the working memory is what plays: a change to the preset still to be saved, unless it is someone's solo or "no EQ"
  const W = E.filter(f => f[1] === 0x19 || !(f[2] & 0x40));
  if (W.length) {
    const m = image(eff());
    W.forEach(f => put(m, f));
    if (!matches(eff(), m.w, m.by)) {
      const c = decode(m.w, m.by, C()),
        o = C();
      if (c) {
        if (so.size)
          c.outs.forEach((x, i) => {
            if (!so.has(i)) x.on = o.outs[i].on;
          });
        nq.forEach(i => (c.outs[i].peq = o.outs[i].peq));
        S.cfg[S.p] = c;
      }
    }
  }
  dev = frames(eff());
  plan();
  keep();
  base();
  save();
  if (sig(C()) !== was) softR();
}
const useD = () => [0, 1, 2, 3, 4, 5, 6, 7].filter(d => C().mx[d].some(x => x.on));
// What is known of this preset. A filter can be exported again from the same measurement (another target, other limits), so a measurement of an
// earlier session stays, and the page says that the filter is newer
const meaP = () => (S.mea[S.p]?.c ? S.mea[S.p] : null),
  oldM = () => {
    const v = meaP(),
      k = sKey(S.p);
    return !!(v && live() && k && v.k && v.k !== k);
  },
  dflP = () => {
    const F = S.dfl[S.p];
    return F && (!dsN[S.p] || !live() || F.k === sKey(S.p)) ? F : null;
  };
function setMeas(p, v) {
  S.mea[p] = { t: Date.now(), ...v };
  S.mon = true;
  note('d' + p, S.mea[p]);
  save();
  softR();
}
// Run while nothing else is waiting: first the filters, then the measurement
function autoD() {
  const p = S.p,
    k = sKey(p);
  if (!live() || !dev || pl || !dsN[p] || dfP >= 0 || dsQ.length) return;
  if (!dses[p] || dses[p].odd) return;
  const F = dflP(),
    D = useD(),
    w = k + p + D;
  if (dfT !== w && !(F && D.every(d => F.k === k && F.r.includes(d))) && Date.now() > dfZ) {
    dfT = w;
    return void dread();
  }
  if (prT !== k + p && (!meaP() || oldM()) && location.protocol === 'http:' && location.host === S.host) {
    prT = k + p;
    fetch('dirac?' + new URLSearchParams({ n: dses[p].n, t: dses[p].t }))
      .then(r => (r.ok ? r.arrayBuffer().then(b => [b, +r.headers.get('X-Saved') || 0]) : null))
      .then(x => {
        if (x && sKey(p) === k) setMeas(p, { k, s: x[1], ...dproj(x[0]) });
        else if (S.tab === 'dirac') softR();
      })
      .catch(() => {});
  }
}
async function rq(f, m) {
  for (let k = 0; k < 4; k++) {
    if (!live()) break;
    const u = await new Promise(r => {
      const w = (wt = { m, r });
      tx(f, true);
      setTimeout(() => {
        if (wt === w) {
          wt = null;
          r(null);
        }
      }, 900);
    });
    if (u) return u;
  }
  throw Error('');
}
async function dread() {
  const p = S.p,
    k = sKey(p),
    D = useD(),
    R = { k, r: D, v: Array(8).fill(null), g: Array(8).fill(null), d: Array(8).fill(null) };
  let n = 0,
    all = D.length * 62;
  dfP = 0;
  dfE = '';
  if (S.tab === 'dirac') softR();
  const at = a =>
    rq(fr(0x38, a >> 8, a & 255), u => u[1] === 0x38 && u[2] === a >> 8 && u[3] === (a & 255)).then(u => (u[4] << 16) | (u[5] << 8) | u[6]);
  const get4 = async (a, k) => {
    const s = await at(a);
    if (k > 1 && (await at(a + k - 1)) !== s + 4 * (k - 1)) throw Error('The filter is not where this app expects it, so it is not shown.');
    const b = new Uint8Array(4 * k);
    for (let o = 0; o < 4 * k; o += 56) {
      if (S.p !== p) throw Error('');
      const x = s + o,
        c = Math.min(56, 4 * k - o),
        u = await rq(
          fr(0x3d, (x >> 16) & 255, (x >> 8) & 255, x & 255, c),
          u => u[1] === 0x3d && ((u[2] << 16) | (u[3] << 8) | u[4]) === x && u.length >= 5 + c,
        );
      b.set(u.subarray(5, 5 + c), o);
      const P = Math.min(99, Math.round((100 * ++n) / all));
      if (P !== dfP) {
        dfP = P;
        const e = $('#dpr');
        if (e) e.textContent = P + '%';
      }
    }
    return new DataView(b.buffer);
  };
  try {
    for (const d of D) {
      const u = await rq(fr(0x39, d), u => u[1] === 0x39);
      if (u.length < 10)
        throw Error('The filter cannot be read through the test bench: the helper of the official plugin cuts the answer short. It needs the ESP32.');
      const h = i => (u[i] << 8) | u[i + 1],
        nt = h(2),
        af = h(4),
        ni = h(6),
        ai = h(8);
      if (!nt || nt > 4096 || ni > 64) throw Error('The DSP gave sizes that make no sense for the filter, so it is not shown.');
      const F = await get4(af, nt),
        fir = Array.from({ length: nt }, (_, i) => F.getFloat32(4 * i, true)),
        I = ni ? await get4(ai, 5 * ni) : null,
        iir = Array.from({ length: ni }, (_, i) => [0, 1, 2, 3, 4].map(k => I.getFloat32(20 * i + 4 * k, true)));
      if ([...fir, ...iir.flat()].some(x => !(Math.abs(x) < 1e4))) throw Error('What the DSP gave does not look like a filter, so it is not shown.');
      R.v[d] = fir.some(x => x) ? dresp(fir, iir).map(x => +x.toFixed(2)) : null;
      const g = (await get4(1979 + 833 * d, 1)).getFloat32(0, true),
        t = (await get4(1982 + 833 * d, 1)).getInt32(0, true);
      if (Math.abs(g) < 100 && t >= 0 && t < 48000) {
        R.g[d] = +g.toFixed(2);
        R.d[d] = t;
      }
    }
    // All of it is read for the preset in use: make sure the knob did not change it meanwhile
    const u = await rq(rd(0xffd8, 1), u => u[1] === 5 && u[2] === 0xff && u[3] === 0xd8);
    if ((u[4] & 3) !== p || S.p !== p) throw Error('');
    S.dfl[p] = R;
    save();
  } catch (x) {
    dfE = x.message;
    if (!dfE) {
      dfT = '';
      dfZ = Date.now() + 5000;
    }
  }
  dfP = -1;
  if (S.tab === 'dirac' || S.tab === 'signal') softR();
}
function golive() {
  if ($('#dlg').open) return;
  sendAll();
}
function sendAll() {
  if (!okDsp())
    return toast(
      S.hw.dsp
        ? `Not sent: this is not a C-DSP 8x12 DL (DSP version ${S.hw.dsp}, hardware ${S.hw.id || 'unknown'}).`
        : 'Not sent: the DSP has not said which model it is. Check the connection.',
    );
  ask(
    `Send "${C().name}" to the DSP?`,
    `Preset ${S.p + 1} in the DSP has a different tuning, and this one replaces it. After that every change is live, and the app reconnects by itself without asking.`,
    'Send and go live',
    () => {
      const m = S.mute;
      so.clear();
      nq.clear();
      S.mute = true;
      tx(fr(0x17, 1));
      const n = frames(C());
      for (const u of n.values()) tx(u, true);
      dev = n;
      fla = new Map(n);
      uns = false;
      stamp();
      if (!m) {
        S.mute = false;
        tx(fr(0x17, 0));
      }
      total = q.length;
      log.unshift(n.size + ' frames sent');
      keep();
      render();
    },
  );
}
const sv = () => tx(fr(0x42, Math.round(-2 * cur), subByte(S.sub)));
function setVol(v) {
  S.vol = clamp(Math.round(v * 2) / 2, -72, S.cap);
  save();
  head();
}
setInterval(() => {
  if (!S || cur === S.vol) return;
  cur = cur < S.vol ? Math.min(S.vol, cur + 1.5) : S.vol;
  sv();
  head();
}, 90);
// Editing
const get = (o, p) => p.split('.').reduce((a, k) => a[k], o),
  put = (o, p, v) => {
    const k = p.split('.'),
      l = k.pop();
    k.reduce((a, x) => a[x], o)[l] = v;
  };
const risky = c => c.outs.find(o => o.role === 'tw' && o.on && (o.hp.by || o.hp.raw || o.hp.f < S.guard));
const lim = {
  gain: [-72, 12],
  delay: [0, 960],
  f: [10, 20000],
  g: [-16, 16],
  q: [0.5, 50],
  th: [-90, 0],
  ratio: [1, 50],
  knee: [0, 40],
  at: [15, 100],
  rt: [15, 1000],
  mk: [0, 12],
};
function mark(p) {
  const t = Date.now();
  if (!(last.p === p && t - last.t < 900)) {
    U.push([S.p, JSON.stringify(C())]);
    if (U.length > 60) U.shift();
    R = [];
  }
  last = { p, t };
}
const mate = p => {
  const c = C();
  let m = /^outs\.(\d+)\.(peq|hp|lp)\./.exec(p);
  if (m) {
    const l = c.outs[m[1]][m[2] === 'peq' ? 'lq' : 'lx'];
    return l >= 0 ? p.replace(/^outs\.\d+/, 'outs.' + l) : '';
  }
  m = /^ins\.(\d+)\.(hp|lp)\./.exec(p);
  if (m) {
    const l = c.ins[m[1]][m[2] === 'hp' ? 'lh' : 'll'];
    return l >= 0 ? p.replace(/^ins\.\d+/, 'ins.' + l) : '';
  }
  return '';
};
const guardMsg = () => `The high-pass would be off, custom or below ${hz(S.guard)}. That can burn a tweeter with no series capacitor.`;
function set(p, v, ok) {
  const k = p.split('.').pop(),
    c = C(),
    old = get(c, p);
  if (typeof old === 'number' && !/^l[qxhl]$|dist/.test(k)) {
    if (!isFinite(v)) return render();
    if (lim[k]) v = clamp(v, ...lim[k]);
  }
  if (v === old) return;
  if (!ok) {
    const t = clone(c);
    put(t, p, v);
    if (risky(t) && !risky(c))
      return ask('Tweeter unprotected', guardMsg(), 'Change anyway', () => {
        set(p, v, 1);
        render();
      });
  }
  mark(p);
  const ps = [p, mate(p)].filter(Boolean),
    L = /^(outs|ins)\.(\d+)\.(lq|lx|lh|ll)$/.exec(p);
  if (L) {
    const A = c[L[1]],
      i = +L[2],
      f = L[3];
    A.forEach((o, j) => {
      if (o[f] === i || o[f] === v) o[f] = -1;
    });
    A[i][f] = v;
    if (v >= 0) {
      A[v][f] = i;
      const cp = { lq: ['peq'], lx: ['hp', 'lp'], lh: ['hp'], ll: ['lp'] }[f];
      cp.forEach(x => (A[v][x] = clone(A[i][x])));
    }
  } else
    for (const x of ps) {
      put(c, x, v);
      if (/\.(f|g|q|t)$/.test(x)) {
        const o = get(c, x.replace(/\.\w+$/, ''));
        delete o.raw;
      }
    }
  done();
}
function done() {
  base();
  save();
  sync();
  head();
  draw();
}
function change(k, fn) {
  mark(k + Date.now());
  fn(C());
  done();
  render();
}
function hist(A, B) {
  const x = A.pop();
  if (!x) return;
  B.push([x[0], JSON.stringify(S.cfg[x[0]])]);
  S.p = x[0];
  S.cfg[x[0]] = JSON.parse(x[1]);
  last = {};
  done();
  render();
}
// Controls
const pid = p => 'c-' + p.replace(/\W/g, '-');
