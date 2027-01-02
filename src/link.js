const $ = s => document.querySelector(s),
  KEY = 'dsp812-v1',
  clone = o => JSON.parse(JSON.stringify(o)),
  clamp = (v, a, b) => Math.min(b, Math.max(a, v)),
  nf = (v, d = 1) => (+(+v).toFixed(d)).toString().replace('-', '−'),
  hz = f => (f >= 1000 ? nf(f / 1000, 2) + ' kHz' : nf(f, 0) + ' Hz'),
  hs = f => (f >= 1000 ? nf(f / 1000, 2) + 'k' : nf(f, 0));
const HW = { sub: 0x300, knob: false, rem: 4, off: 3, fw: '', dg: [], dd: [] };
// BR: this page came from a bridge, here or on the internet, so there is a DSP to wait for. Without one the app is a simulation
const BR = document.documentElement.dataset.online !== undefined || location.protocol === 'http:';
// What is on each input and output until somebody says otherwise in Setup. The warning about a tweeter needs to know which they are
const INS = [['in F L', 'Front L'], ['In F R', 'Front R'], ['In R L', 'Rear L'], ['In R R', 'Rear R']],
  OUTS = [['Tw L', 'tw'], ['Tw R', 'tw'], ['Mid L', 'mid'], ['Mid R', 'mid'], ['Wf L', 'wf'], ['Wf R', 'wf'], ['RF L', 'rear'], ['RF R', 'rear'], ['Front S', 'sub'], ['Back S', 'sub']];
// A preset nobody has read yet: no tuning, everything muted. of: the names somebody already gave it
function unread(p, of) {
  const c = blank();
  c.name = 'Preset ' + (p + 1);
  INS.forEach(([name, dn], i) => Object.assign(c.ins[i], { name, dn, lh: i ^ 1, ll: i ^ 1 }));
  OUTS.forEach(([name, role], i) => Object.assign(c.outs[i], { name, role, lq: i < 6 ? i ^ 1 : -1, lx: i < 8 ? i ^ 1 : -1 }));
  if (of) setMeta(c, metaOf(of));
  c.mt = of?.mt || 0;
  return c;
}
const blind = () => BR && !live() && !S.own.some(Boolean); // nothing here came from a DSP
const fresh = () => ({
  v: 2,
  cfg: [0, 1, 2, 3].map(p => unread(p)),
  p: 0,
  vol: -24,
  sub: 0,
  mute: false,
  src: 0,
  dirac: true,
  cap: -10,
  guard: 2000,
  tab: 'listen',
  vu: [0, 1],
  ch: -1,
  sect: 'xo',
  band: 0,
  unit: 'ms',
  tb: 'lev',
  side: 'L',
  dst: 1,
  dist: false,
  nd: ['d', 0],
  unu: false,
  more: false,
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
  own: [0, 0, 0, 0], // presets that were read from the DSP or changed in this browser
  hold: 10,
  nap: 120, // seconds without a touch until the page lets go of the DSP. 0: never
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
  lvl = {},
  ask2 = null,
  dl = null;
let dses = [],
  dsN = [],
  dsB = [],
  dsQ = [],
  dfP = -1,
  dfE = '',
  dfT = '',
  dfZ = 0,
  prT = '',
  meaR = [];
const sKey = p => (dses[p] ? dses[p].n + '|' + dses[p].t + '|' + dses[p].d : ''),
  askS = () => {
    dfE = '';
    dfT = '';
    dfZ = 0;
    dsQ = [0, 59].map(o => 0xf000 | (S.p << 9) | o);
  };
const C = () => S.cfg[S.p],
  col = r => `var(--${r})`,
  bytes = u => [...u].map(x => x.toString(16).padStart(2, '0')).join(' ');
// The browser's own copy, written at most three times a second
let svT = 0;
const store = () => {
    clearTimeout(svT);
    svT = 0;
    try {
      localStorage.setItem(KEY, JSON.stringify(S));
    } catch {}
  },
  save = () => (svT = svT || setTimeout(store, 300));
for (const x of ['pagehide', 'visibilitychange']) addEventListener(x, () => svT && store());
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
  if (!$('#dlg').open) $('#dlg').showModal();
};
$('#dy').onclick = () => {
  const f = ask2;
  ask2 = null;
  $('#dlg').close();
  if (!locked()) f?.();
};
$('#dn').onclick = () => $('#dlg').close();
$('#dlg').onclose = () => {
  // the event comes a moment later: by then another question may be open
  if (ask2 && !$('#dlg').open) {
    ask2 = null;
    render();
  }
};
// Link: USB frames over a WebSocket. All that is waiting goes in one numbered parcel (FC, number, frames); the bridge runs it in a row and answers
// once, with the reply to each frame. So a far bridge costs one trip, not one per frame. Two parcels may be on the way at the same time: a tap does
// not wait for the answer to a meter. ON: this page came from the server on the internet (docs/online-access.md)
const ON = document.documentElement.dataset.online !== undefined;
let up = false, // the bridge is there, and the DSP with it
  lost = ON, // it was there, or should be: nothing can be changed until it is back
  away = '', // online: who is missing, the car or the DSP
  ro = false, // the bridge only reads
  dm = '', // Dirac Live has the DSP: start, on, end. The bridge says so
  dmE = '', // how the last time went, if not well
  fly = [],
  seq = 0,
  missed = false;
const live = () => up && ws?.readyState === 1;
// Frames on the way or waiting that match: what the DSP says about something is old if this page has just changed it
const has = f => fly.some(x => x.b.some(f)) || q.some(f);
// A write that makes an output play goes after all the others: by then it has its filters. In order of address it would play for a moment without them
const opens = u => u[1] === 0x13 && u[0] === 9 && u[5] === 2 && !(u[6] | u[7] | u[8]) && ((u[3] << 8) | u[4]) >= 712 && ((u[3] << 8) | u[4]) < 1960 && (((u[3] << 8) | u[4]) - 712) % 104 === 0;
const ordered = m => [...[...m].filter(x => !opens(x[1])), ...[...m].filter(x => opens(x[1]))];
let fails = 0; // writes the DSP did not say yes to
const isW = u => !u.raw && ![5, 8, 0x14, 0x31, 0x38, 0x39, 0x3d].includes(u[1]);
function tx(u) {
  if (!live()) return void u.cb?.(null);
  if (bound(u)) {
    const cb = u.cb;
    u = u.slice(); // the same frame can be waiting for another preset
    u.p = S.p;
    if (cb) u.cb = cb;
    // What another page wrote there a moment ago and is still to be shown here: this one comes after it and wins
    if (eq.length) eq = eq.map(f => left(f, [u])).filter(Boolean);
  }
  // A newer value of the same thing takes the place of one that has not left yet
  const n = u[1] === 0x42 ? 2 : u[1] === 0x13 || u[1] === 0x30 ? 5 : 0;
  if (n) q = q.filter(x => x[0] !== u[0] || x.p !== u.p || !u.subarray(1, n).every((b, i) => b === x[i + 1]));
  q.push(u);
  pump();
}
// Writes that belong to one preset. The bridge makes them only if the DSP is still on that one: the knob may have changed it a moment ago
const bound = u => u[1] === 0x13 || u[1] === 0x30 || u[1] === 0x19 || (u[1] === 4 && u[3] >= 0xc8 && u[3] <= 0xd7);
// all: the page is about to go, so nothing waits for the answers
function pump(all) {
  while (live() && q.length && (all || q[0].raw || fly.filter(x => !x.poll).length < 2)) {
    if (q[0].raw) {
      ws.send(q.shift());
      continue;
    }
    let n = 0,
      w = 0,
      p;
    while (n < q.length && n < 200 && (w += isW(q[n])) <= 40) {
      const u = q[n];
      if (u.raw) break;
      if (u.p !== undefined) {
        if (p !== undefined && p !== u.p) break;
        p = u.p;
      }
      n++;
      if (u[1] === 0x25) break; // what comes after is for the new preset
    }
    ship(q.splice(0, n));
  }
}
function ship(b, poll) {
  seq = (seq + 1) & 65535;
  const n = seq,
    m = new Uint8Array(4 + b.reduce((a, u) => a + u.length, 0));
  m.set([252, n >> 8, n & 255, b.find(u => u.p !== undefined)?.p ?? 255]);
  let i = 4;
  for (const u of b) {
    m.set(u, i);
    i += u.length;
  }
  fly.push({ n, b, poll, t: Date.now() });
  ws.send(m);
}
function parcel(u) {
  const n = (u[1] << 8) | u[2],
    x = fly[0];
  if (!x || x.n !== n) return;
  let i = 3,
    other = false; // the DSP is on another preset, and these writes were not made
  while (x.b.length) {
    const f = x.b.shift(),
      l = u[i] || 0,
      a = l ? u.slice(i + 1, i + 1 + l) : null;
    i += 1 + l;
    if (l === 1 && a[0] === 254) {
      other = true;
      continue;
    }
    f.cb?.(a);
    if (bound(f) && !(a?.length === 1 && a[0] === 1)) fails++;
    if (a) rx(a);
    else if (f[1] === 8 && pl) repull(4);
    else if (isW(f)) missed = true;
    if (!fly.length) return;
  }
  fly.shift();
  // A write without an answer: what the DSP has is not known any more, so ask it
  if (missed && !fly.length && !q.some(isW)) {
    missed = false;
    if (dev && okDsp()) pull();
  }
  if (other && live()) ship([rd(0xffd8, 4)]);
  pump();
}
function rx(u) {
  const a = (u[2] << 8) | u[3],
    d = new DataView(u.buffer, u.byteOffset),
    w = i => u[i] | (u[i + 1] << 8);
  let r = 0;
  if (u[1] === 5 && a === 0xffc8 && u[0] >= 20) {
    const t = [0, 1, 2, 3].map(i => d.getUint32(4 + 4 * i));
    if (dts.length < 4) {
      dts = t;
      setTimeout(pull);
    } else if (!has(x => x[1] === 4 && x[2] === 255 && x[3] > 199 && x[3] < 216)) {
      const ch = t[S.p] !== dts[S.p],
        go = () => (pl ? 0 : pend || has(isW) ? setTimeout(go, 300) : pull(0, true));
      dts = t;
      if (ch && dev) go();
    }
  }
  if (u[1] === 5) {
    if (a === 0xffd8 && u[0] >= 8) {
      const p = u[4] & 3;
      if (p !== S.p && !has(x => x[1] === 0x25)) {
        leave();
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
      if (S.src !== u[5] && !has(x => x[1] === 0x34)) {
        S.src = u[5];
        r = 1;
      }
      if (!volF) {
        if (cur !== -u[6] / 2) volC = Date.now();
        cur = -u[6] / 2;
        // Standing still for a second and not where this page sent it: another page sent it somewhere else
        if (volT === null || volT === cur || Date.now() - volC > 1000) {
          S.vol = cur;
          volT = null;
        }
      }
      if (!has(x => x[1] === 0x17)) S.mute = !!u[7];
      head();
    }
    if (a === 0xffe9) {
      const v = 12 - u[4] / 2;
      if (v !== S.sub && !has(x => x[1] === 0x42)) {
        S.sub = v;
        r = 1;
      }
    }
    if (a === 0xffe0) {
      const v = !u[4];
      if (v !== S.dirac && !has(x => x[1] === 0x3f)) {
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
      if ((v !== S.hw.sub || k !== S.hw.knob) && !has(x => x[1] === 4)) {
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
  if (u[1] === 5 && a >= 0xf000 && a < 0xf800 && u[0] >= 63) {
    const p = (a >> 9) & 3,
      o = a & 511,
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
  if (u[1] === 8) pulled(u);
  if (u[1] === 0x14) for (let i = 0; 4 + 4 * i + 4 <= u[0]; i++) lvl[a + i] = d.getFloat32(4 + 4 * i, true);
  if (r) softR();
}
const rd = (a, n) => fr(5, a >> 8, a & 255, n),
  wr = (a, ...b) => tx(fr(4, a >> 8, a & 255, ...b));
let bye = false,
  beat = 0,
  lastIn = 0,
  wait = 2000;
function connect() {
  clearTimeout(rt);
  rt = 0;
  if (ON) {
    // a request can hang for minutes when the network changes under it
    const a = new AbortController(),
      t = setTimeout(() => a.abort(), 8000);
    return fetch('me', { cache: 'no-store', signal: a.signal }).finally(() => clearTimeout(t)).then(
      r => (r.ok ? open_('wss://' + location.host + '/ws') : r.status === 401 ? location.replace('signin') : again()),
      again,
    );
  }
  open_(`ws://${S.host}/ws`);
}
function again() {
  clearTimeout(rt);
  if (asleep) return;
  rt = setTimeout(connect, wait);
  if (ON) wait = Math.min(10000, wait * 1.5);
  head();
}
// What happens when the link ends, whether the browser says so or this page gives it up: on a dead network the browser takes a minute to notice
function closed(w, code) {
  if (w !== ws) return;
  clearInterval(beat);
  clearTimeout(opening);
  ws = null;
  away = dm = '';
  const was = up || rt || lost;
  try {
    w.close();
  } catch {}
  if (up) ended();
  if (bye) lost = bye = false;
  else if (ON && code === 4001) return location.replace('signin');
  else if (was && !asleep) again();
  render();
}
let opening = 0,
  asleep = false;
// A page that nobody sees lets go of the DSP after a while, so that the USB can be closed, and comes back when it is looked at
document.addEventListener('visibilitychange', () => {
  clearTimeout(nap);
  if (document.hidden)
    nap = setTimeout(() => {
      if (ws || rt || lost) sleep(); // also between two tries: it would come back with nobody looking
    }, 30000);
  else wake();
});
function sleep() {
  asleep = true;
  clearTimeout(rt);
  closed(ws);
}
function wake() {
  used_ = Date.now();
  if (!asleep || document.hidden) return;
  asleep = false;
  waking = true;
  connect();
  head();
}
// Any touch counts as use. A page that let go comes back with Reconnect, or when it is looked at again after being out of sight
for (const x of ['pointerdown', 'keydown', 'wheel']) addEventListener(x, () => (used_ = Date.now()), { capture: true, passive: true });
let used_ = Date.now(),
  waking = false;
let nap = 0;
function open_(url) {
  if (asleep) return;
  if (ws) {
    const o = ws;
    ws = null;
    o.close();
  }
  let w;
  try {
    w = ws = new WebSocket(location.protocol === 'http:' ? url.replace('wss:', 'ws:') : url);
    w.binaryType = 'arraybuffer';
  } catch {
    return toast('Could not open the link. This preview blocks it; it works on the page served by the ESP32.');
  }
  clearTimeout(opening);
  opening = setTimeout(() => closed(w), 10000);
  w.onopen = () => {
    clearTimeout(opening);
    lastIn = Date.now();
    if (!ON) return head();
    // The server drops who stays quiet, and this page drops a server that does not answer
    clearInterval(beat);
    beat = setInterval(() => (Date.now() - lastIn > 15000 ? closed(w) : w.readyState === 1 && w.send('ping')), 5000);
  };
  w.onmessage = e => {
    if (w !== ws) return;
    lastIn = Date.now();
    if (typeof e.data === 'string') {
      if (e.data === 'pong') return;
      if (!JSON.parse(e.data).car) {
        away = 'car';
        dm = '';
        if (up) ended();
        else head();
      } else if (!up) {
        away = 'dsp';
        head();
      }
      return;
    }
    const u = new Uint8Array(e.data);
    if (u[0] === 251) tunned(u.subarray(1));
    else if (!up) return;
    else if (u[0] === 252) parcel(u);
    else if (u[0] === 254) echo(u.subarray(1));
    else if (u[0] === 253) noted(u.subarray(1));
    else if (u[0] === 248) volume(u);
    else if (u[0] === 250) crosstalk(u.subarray(1));
    else rx(u);
  };
  w.onclose = e => closed(w, e.code);
  w.onerror = () => lost || toast('No answer from the ESP32 at ' + S.host);
}
const hello = () => [rd(0xffd8, 4), rd(0xffe9, 1), rd(0xffe0, 1), rd(0xffa1, 1), fr(0x31, 1), rd(0xffe7, 2), rd(0xff80, 12), rd(0xffc8, 16)];
// The DSP is there (the bridge says so, FB): forget what was known of it and ask
function begin() {
  up = true;
  waking = false;
  lost = false;
  away = '';
  wait = 2000;
  dses = [];
  dsN = [];
  dsB = [];
  dsQ = [];
  meaR = [];
  prT = '';
  lsS = '';
  lisB = false;
  setR = false;
  mR = [];
  fla = null;
  S.hw.dsp = S.hw.id = 0;
  dev = null;
  q = [];
  fly = [];
  missed = false;
  hush = false;
  after = null;
  xt = null;
  xtB = false;
  volF = 0;
  volT = null;
  lsM = [];
  again_ = false;
  S.lis = null; // a solo is there only if the bridge says so
  q.push(...hello());
  pump();
  dts = [];
  stamped.clear();
  render();
}
// It is gone. Nothing is kept to send later: what counts is what the DSP has when it is back
function ended() {
  up = false;
  lost = true;
  pl = null;
  gl = false;
  tn = null;
  tnO = false;
  ro = false;
  total = 0;
  if (dev && (pend || has(isW))) S.ts[S.p] = 0;
  if (dev && fla) ramB = { p: S.p, f: dev, fl: fla, u: pendF() };
  clearTimeout(cmT);
  clearTimeout(sq);
  clearTimeout(stT);
  clearTimeout(rpT);
  pend = false;
  uns = false;
  fla = null;
  const w = [...fly.flatMap(x => x.b), ...q];
  q = [];
  fly = [];
  w.forEach(f => f.cb?.(null));
  if ($('#dlg').open) $('#dlg').close(); // a question asked before is not about what will be there after
  dev = frames(C());
  volF = 0;
  volT = null;
  S.vol = cur;
  save();
  render();
}
// Why nothing can be changed now, or ''
const locked = () =>
  dm
    ? { start: 'Dirac Live is starting.', on: 'Dirac Live is using the DSP. Press Stop to change anything here.' }[dm] || 'Dirac Live is stopping.'
    : asleep
      ? 'Paused. Press Reconnect first.'
      : waking && lost && !away
        ? 'Connecting again. Try in a moment.'
        : lost
          ? ON && away !== 'dsp'
            ? 'The car is offline.'
            : 'The DSP is offline.'
          : !live()
            ? ''
            : ro
              ? 'This bench only reads. Start it with --write.'
              : !dev && !gl
                ? 'Still reading the preset from the DSP.'
                : '';
// The preset is about to change under this page: what is open belongs to the old one
function leave() {
  if (uns) toast(`The preset was changed outside the app. The last changes to preset ${S.p + 1} were not saved in the DSP.`);
  if ($('#dlg').open) $('#dlg').close();
  dr = null;
  needR = false;
  clearTimeout(cmT);
  clearTimeout(sq);
  clearTimeout(stT);
  pend = uns = false;
  after = null;
  $('#view').dataset.of = -1; // a field being typed in does not count any more (see the change event)
  document.activeElement?.closest?.('#view') && document.activeElement.blur();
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
const sameF = (a, b) => (a === b && !!a) || (!!a && !!b && a.length === b.length && a.every((x, i) => x === b[i])),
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
// What goes to the bridge as text: one byte that says what it is, and JSON
const tagged = (n, o) => Uint8Array.from([n, ...new TextEncoder().encode(JSON.stringify(o))]);
let svS = '[[],[]]';
function toSave() {
  const f = [],
    n = [],
    x = (u, b) => bytes(flg(u, b)).replace(/ /g, '');
  if (dev && fla)
    for (const [k, u] of ordered(frames(C())))
      if (!isB(k)) {
        if (uns && !sameF(fla.get(k), u)) f.push(x(u, 0xc0));
        if ((so.size || nq.size) && !sameF(dev.get(k), u)) n.push(x(u, 0xa0));
      }
  const s = JSON.stringify([f, n]);
  if (s !== svS) {
    svS = s;
    // in the same line as the writes: it must not arrive before the ones it talks about
    q.push(Object.assign(tagged(253, { k: 'sav', v: { p: S.p, f, u: n } }), { raw: true }));
    pump();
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
function commit() {
  clearTimeout(cmT);
  if (!live() || !dev || !fla) return;
  const m = frames(C());
  let n = 0;
  for (const [k, u] of ordered(m)) {
    if (isB(k) || sameF(fla.get(k), u)) continue;
    tx(flg(u, 0xc0), true);
    fla.set(k, u);
    n++;
  }
  uns = false;
  if (n) {
    toSave();
    stamp();
  }
  keep();
  head();
  if (S.tab === 'setup') softR();
}
for (const x of ['pagehide', 'visibilitychange'])
  addEventListener(x, () => {
    if ((x === 'pagehide' || document.hidden) && live() && dev && fla && !ro) {
      sync0();
      commit();
      pump(true);
    }
  });
function note(k, v) {
  if (live())
    try {
      ws.send(tagged(253, { k, v }));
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
  for (const [k, u] of ordered(n)) {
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
  total = 0,
  rt = 0;
const sig = c => {
  let h = 2166136261;
  for (const u of frames(c).values()) for (const b of u) h = Math.imul(h ^ b, 16777619);
  return h >>> 0;
};
const keep = () => {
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
// 58 bytes at a time, not 59: the DSP counts its reports in the 64th byte, over whatever was there.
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
  pl = { s: 1, b: [], need: 7 + 4 * NW, at: -1, n, qt, bg, e: edits };
  for (let o = 0; o < pl.need; o += 58) tx(fr(8, o ? 129 : 1, Math.min(58, pl.need - o)), true);
  tx(fr(8, 2, 58), true);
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
  if (pl.s === 2 && pl.need === 3 && pl.b.length >= 3) {
    pl.need = (pl.b[1] << 8) | pl.b[2];
    if (pl.b[0] !== 5 || pl.need < 3 || pl.need > 3000) return repull(4);
    for (let o = pl.b.length; o < pl.need; o += 58) tx(fr(8, 130, Math.min(58, pl.need - o)), true);
  }
  if (pl.b.length < pl.need) return;
  if (pl.s === 1) {
    pl.w = Uint8Array.from(pl.b.slice(7, pl.need));
    pl.s = 2;
    pl.b = [];
    pl.need = 3;
    pl.at = -1;
    return;
  }
  const by = new Map();
  for (let i = 3; i + 2 < pl.need; i += 3) by.set((pl.b[i + 1] << 8) | pl.b[i + 2], pl.b[i] > 127);
  const w = pl.w,
    { qt, bg, e } = pl;
  pl = null;
  if (qt && (e !== edits || pend || has(isW))) {
    // something was changed here while this was being read: it is already old
    clearTimeout(rpT);
    rpT = setTimeout(() => pl || !dev || pull(0, true), 400);
    return;
  }
  got(w, by, qt, bg);
}
// w and by are what the flash holds for this preset
function got(w, by, qt, bg) {
  const old = C(),
    rb = !qt && ramB && ramB.p === S.p ? ramB : null;
  ramB = null;
  let c = old,
    diff = false,
    mine = false;
  if (!matches(old, w, by)) {
    c = decode(w, by, old);
    if (!c) {
      if (qt || bg) return;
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
  // Undo can bring back the copy of this browser, if it ever had one
  const keepOld = diff && !qt && S.own[S.p];
  if (keepOld) {
    undoable(S.p, JSON.stringify(old), JSON.stringify(c));
    last = {};
  }
  // The DSP keeps no names
  if (diff && !S.own[S.p] && !c.mt) c.name = 'Preset ' + (S.p + 1);
  S.own[S.p] = 1;
  // Speakers do not move when the preset changes: one where nobody said what is on each output takes the types and names of another
  const typed = S.cfg.find(x => x !== old && x.outs.some(o => o.role !== 'none'));
  if (typed && c.outs.every(o => o.role === 'none'))
    c.outs.forEach((o, i) => {
      o.role = typed.outs[i].role;
      if (/^Output\d+$/.test(o.name)) o.name = typed.outs[i].name;
    });
  S.cfg[S.p] = c;
  if (c.outs.some(o => o.comp.on)) S.comp = true; // never one working out of sight
  fla = mine ? rb.fl : frames(c);
  if (!qt) {
    const L = lisB && S.lis && S.lis[0] === S.p ? S.lis : null;
    so = new Set(L ? L[1] : []);
    nq = new Set(L ? L[2] : []);
  }
  // The working memory cannot be read. The bridge saves what was only playing before it lets a page read the flash, so the two are the same but for a
  // solo or a "no EQ", which it tells (note lis)
  dev = frames(eff());
  if (mine) for (const [k, u] of frames(C())) if (!isB(k) && !sameF(fla.get(k), u)) dev.set(k, fla.get(k));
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
    if (!setR && S.setT) pubS();
    for (let p = 0; p < 4; p++) {
      // The names of a preset that nobody has read or named are not worth keeping
      if ((S.own[p] || S.cfg[p].mt) && (mR[p] === undefined || (S.cfg[p].mt || 0) > mR[p])) pub(p);
      if (S.mea[p] && !meaR[p]) note('d' + p, S.mea[p]);
    }
    askS();
  }
  base();
  save();
  if (again_) {
    again_ = false;
    clearTimeout(rpT);
    rpT = setTimeout(() => pl || !dev || pull(0, true), 100);
  }
  if (!qt)
    toast(
      keepOld ? `Preset ${S.p + 1} was changed since this page last had it. This is what is in the DSP now. Undo brings back the old one.` : 'Live. This is the tuning in the DSP.',
    );
  if (!qt) render();
  else if (diff) softR();
  if (qt) return;
  // Copy over another preset: it is written now that the DSP is on it
  const x = after;
  after = null;
  if (x && x.p === S.p) {
    change('copy', () => (S.cfg[S.p] = x.c));
    toast(`Copied to preset ${S.p + 1}, which is the one in use now.`);
  }
  if (hush) {
    hush = false;
    const t = risky(C()),
      on = () => {
        S.mute = false;
        tx(fr(0x17, 0));
        head();
      };
    if (t) ask(`Check ${t.name} in this preset`, `${why(t)} With no series capacitor, that can burn a tweeter. The sound is muted.`, 'Play anyway', on);
    else on();
  }
}
let after = null, // {p, c}: what to write in a preset once the DSP has changed to it
  hush = false; // muted for a change to a preset that this browser has not seen: it plays when its tweeters are known to be safe
let again_ = false, // read once more when the reading under way ends
  eq = [],
  eT = 0,
  needR = false,
  lsS = '',
  lsM = []; // solo notes sent and not back yet: the bridge returns every note to everyone, in one order
const lisV = () => [S.p, [...so].sort((x, y) => x - y), [...nq].sort((x, y) => x - y)];
// Crosstalk cancelling. The bridge keeps two sets of filters for a preset that has it, and says which one the DSP has (FA, JSON): p, and if there is a
// pair, on, t (which pair) and d (the two channels of the sides and the two crossed). Changing is work of the bridge: FA, 1, preset, on
let xt = null, // the last that it said
  xtB = false; // asked to change, not answered yet
const xtP = () => (live() && dev && xt?.p === S.p && typeof xt.on === 'boolean' ? xt : null),
  // Which filters these are, for who keeps a drawing of them. null: not known yet
  xtK = () => (xt?.p === S.p ? (typeof xt.on === 'boolean' ? xt.t + (xt.on ? '+' : '-') : '') : null);
function crosstalk(u) {
  let m;
  try {
    m = JSON.parse(new TextDecoder().decode(u));
  } catch {
    return;
  }
  if (typeof m.p !== 'number' || 'kept' in m) return;
  xt = m;
  xtB = false;
  if (m.why) toast(m.why);
  softR();
}
// Saving, Pause and Limits are the same on every page. The bridge passes them on, and the newest wins: a page that was away with newer ones says so
let setR = false;
const pubS = () => note('set', { hold: S.hold, nap: S.nap, cap: S.cap, guard: S.guard, t: S.setT });
function setS() {
  S.setT = Date.now();
  pubS();
  save();
}
function said() {
  if (!live() || !dev) return;
  const v = lisV(),
    s = JSON.stringify(v);
  if (s === lsS) return;
  lsS = s;
  lsM.push(s);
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
    setR = true;
    if ((v.t || 0) < (S.setT || 0)) return pubS();
    S.setT = v.t || 0;
    let ch = false;
    for (const [n, lo, hi] of [['hold', 0, 600], ['nap', 0, 3600], ['cap', -40, 0], ['guard', 500, 10000]])
      if (typeof v[n] === 'number' && v[n] >= lo && v[n] <= hi && v[n] !== S[n]) {
        S[n] = v[n];
        ch = true;
      }
    save();
    if (!ch) return;
    if (dev) plan();
    head();
    softR();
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
    meta(); // a name changed here a moment ago is newer than this
    mR[p] = v.t || 0;
    if ((v.t || 0) >= (c.mt || 0)) {
      setMeta(c, v);
      if (BR && !v.t && !S.own[p]) c.name = 'Preset ' + (p + 1); // the name of an example, kept by an older version of this app
      c.mt = v.t || 0;
      mS[p] = JSON.stringify(metaOf(c));
      save();
      head();
      softR();
    } else pub(p);
    return;
  }
  if (k !== 'lis' || !Array.isArray(v) || !Array.isArray(v[1]) || !Array.isArray(v[2])) return;
  const s = JSON.stringify(v);
  if (lsM[0] === s) lsM.shift();
  if (lsM.length) return; // a newer one of mine is on its way, and it will be the last word
  lsS = s;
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
// Do not redraw under a finger, a field being typed in or a point being dragged: a button that is replaced between press and release does nothing.
// It is done when that ends
let ptr = false;
document.addEventListener('pointerdown', () => (ptr = true), true);
for (const x of ['pointerup', 'pointercancel', 'blur']) window.addEventListener(x, () => (ptr = false), true);
const later = () => (ptr ? (needR = true) : render());
function softR() {
  const e = document.activeElement;
  if (dr || ptr || $('#ff') || (e && $('#view').contains(e) && /^(INPUT|SELECT|TEXTAREA)$/.test(e.tagName) && !/^(checkbox|radio|file|range)$/.test(e.type)))
    needR = true;
  else {
    needR = false;
    render();
  }
}
for (const x of ['focusout', 'pointerup']) document.addEventListener(x, () => needR && setTimeout(() => needR && softR(), 60));
// Writes of another page, one or more frames
function echo(u) {
  for (let i = 0; i < u.length && u[i]; i += u[i] + 1) echo1(u.subarray(i, i + u[i] + 1));
}
// What is left of a write of another page when these of mine come after it: all, only what it saves, only what it plays, or nothing
function left(f, L) {
  const c = f[1],
    mine = L.filter(u => u[1] === c && u[3] === f[3] && u[4] === f[4]);
  if (!mine.length) return f;
  if (c === 0x19) return null;
  const plays = mine.some(u => !(u[2] & 0x40)),
    saves = mine.some(u => !(u[2] & 0x20));
  if (plays && saves) return null;
  if (plays) return f[2] & 0x20 ? null : flg(f, 0xc0);
  return f[2] & 0x40 ? null : flg(f, 0xa0);
}
function echo1(f) {
  const c = f[1];
  if (c === 4 && f[2] === 255 && f[3] > 199 && f[3] < 216 && f[0] >= 8) {
    dts[(f[3] - 200) >> 2] = ((f[4] << 24) | (f[5] << 16) | (f[6] << 8) | f[7]) >>> 0;
    return;
  }
  if (c === 0x13 || c === 0x30 || c === 0x19) {
    // Reading the preset just now: what was read may be older than this
    if (!dev) return void (again_ = true);
    // The bridge does things in order. If a write of mine to the same place has no answer yet, it comes after this one and wins
    f = left(f.slice(), [...fly.flatMap(x => x.b), ...q]);
    if (!f) return;
    eq.push(f);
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
  if (pend || pl || has(isW)) {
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
  // par 2: worked out with the biquads after the FIR. The ones kept by older versions are wrong
  dflP = () => {
    const F = S.dfl[S.p];
    return F?.par === 2 && (!dsN[S.p] || !live() || (F.k === sKey(S.p) && (xtK() === null || (F.x ?? '') === xtK()))) ? F : null;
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
    w = k + p + D + xtK();
  if (dfT !== w && !(F && D.every(d => F.k === k && F.r.includes(d))) && Date.now() > dfZ) {
    dfT = w;
    return void dread();
  }
  if (prT !== k + p && (!meaP() || oldM()) && !ON && location.protocol === 'http:' && location.host === S.host) {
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
// Ask several things at once, and wait for all the answers
const rqs = async l => {
  const a = await Promise.all(l.map(f => new Promise(r => tx(Object.assign(f, { cb: r }), true))));
  if (a.some(x => !x)) throw Error('');
  return a;
};
async function dread() {
  const p = S.p,
    k = sKey(p),
    x = xtK(),
    D = useD(),
    R = { k, x, par: 2, r: D, v: Array(8).fill(null), g: Array(8).fill(null), d: Array(8).fill(null) };
  let n = 0,
    all = D.length * 62;
  dfP = 0;
  dfE = '';
  if (S.tab === 'dirac') softR();
  const get4 = async (a, k) => {
    const pos = await rqs((k > 1 ? [a, a + k - 1] : [a]).map(a => fr(0x38, a >> 8, a & 255))),
      s = (pos[0][4] << 16) | (pos[0][5] << 8) | pos[0][6];
    if (k > 1 && ((pos[1][4] << 16) | (pos[1][5] << 8) | pos[1][6]) !== s + 4 * (k - 1))
      throw Error('The filter is not where this app expects it, so it is not shown.');
    const b = new Uint8Array(4 * k),
      O = Array.from({ length: Math.ceil(k / 14) }, (_, i) => 56 * i);
    while (O.length) {
      if (S.p !== p) throw Error('');
      const l = O.splice(0, 48),
        size = o => Math.min(56, 4 * k - o),
        A = await rqs(l.map(o => fr(0x3d, ((s + o) >> 16) & 255, ((s + o) >> 8) & 255, (s + o) & 255, size(o))));
      l.forEach((o, i) => {
        if (A[i].length < 5 + size(o)) throw Error('');
        b.set(A[i].subarray(5, 5 + size(o)), o);
      });
      n += l.length;
      const P = Math.min(99, Math.round((100 * n) / all));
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
      const [u] = await rqs([fr(0x39, d)]);
      if (u.length < 10)
        throw Error('The filter cannot be read with --helper: the program of the official plugin cuts the answer short.');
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
    const [u] = await rqs([rd(0xffd8, 1)]);
    if ((u[4] & 3) !== p || S.p !== p || (x !== null && xtK() !== x)) throw Error('');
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
// After everything was sent: the sound comes back only when the DSP has said yes to all of it
function sound(p) {
  if (!live() || S.p !== p) return;
  if (pend || has(isW)) return void setTimeout(() => sound(p), 100);
  if (fails) return toast('The DSP did not confirm everything, so it stays muted. Send it again.');
  S.mute = false;
  tx(fr(0x17, 0));
  head();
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
      fails = 0;
      for (const [, u] of ordered(n)) tx(u, true);
      dev = n;
      fla = new Map(n);
      uns = false;
      stamp();
      if (!m) sound(S.p);
      total = q.length;
      keep();
      render();
    },
  );
}
// Volume. The page tells the bridge from where to where (F8, from, to), and the bridge goes up in small steps. If the volume is not where the page
// thinks, the knob has just moved it: nothing is done, and the answer (F8, 0, volume) puts the page right. volT: where it is going, volF: answers to come
// volC: when it last moved
let volT = null,
  volF = 0,
  volC = 0;
const half = v => Math.round(-2 * v);
function setVol(v) {
  const from = S.vol;
  S.vol = clamp(Math.round(v * 2) / 2, -72, S.cap);
  if (live() && S.vol !== from) {
    volT = S.vol;
    volF++;
    ws.send(Uint8Array.from([248, half(from), half(S.vol)]));
  }
  save();
  head();
}
function volume(u) {
  const v = u[2] === 255 ? cur : -u[2] / 2;
  if (volF) volF--;
  volC = Date.now();
  if (u[1]) {
    if (!volF) S.vol = volT = v; // the bridge may have a limit of its own
  } else {
    volF = 0;
    volT = null;
    S.vol = cur = v;
  }
  save();
  head();
}
// The subwoofer level goes with the volume in one command: FF asks the bridge to leave the volume as it is
const sv = () => tx(fr(0x42, live() ? 255 : half(cur), subByte(S.sub)));
// Simulation: the same slow way up
setInterval(() => {
  if (!S || live() || cur === S.vol) return;
  cur = cur < S.vol ? Math.min(S.vol, cur + (cur < -40 ? 6 : cur < -25 ? 3 : 1.5)) : S.vol;
  head();
}, 50);
// Editing
const get = (o, p) => p.split('.').reduce((a, k) => a[k], o),
  put = (o, p, v) => {
    const k = p.split('.'),
      l = k.pop();
    k.reduce((a, x) => a[x], o)[l] = v;
  };
// Protection of the tweeters. A tweeter that plays needs a high-pass at S.guard or above, of 12 dB per octave or more; pasted coefficients are measured.
// The speakers are the same in every preset, so an output with no type here has the type it has in another one
const roleOf = (c, i) => (c.outs[i].role !== 'none' ? c.outs[i].role : (S.cfg.map(x => x.outs[i].role).find(x => x !== 'none') ?? 'none'));
function cover(c, i) {
  const o = c.outs[i],
    h = o.hp;
  if (!o.on || roleOf(c, i) !== 'tw') return Infinity;
  if (h.by) return 0;
  if (h.raw) return db(mag(h.raw, S.guard / 2)) < -9 && db(mag(h.raw, S.guard / 4)) < -20 ? Infinity : 1;
  return h.t === 'BW_1' ? h.f / 10 : h.f >= S.guard ? Infinity : h.f;
}
const why = o =>
  `It ${o.hp.by ? 'has no high-pass' : o.hp.raw ? 'has a high-pass of its own that lets too much bass through' : `has its high-pass at ${hz(o.hp.f)}, ${XT[o.hp.t]}`}. The limit is ${hz(S.guard)} and 12 dB per octave (Setup, Limits).`;
const risky = c => c.outs.find((o, i) => cover(c, i) < Infinity);
// The first tweeter that would be less protected in b than it is in a
const worse = (a, b) => b.outs.find((o, i) => cover(b, i) < Infinity && cover(b, i) < cover(a, i) - 1e-9);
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
    const c = JSON.stringify(C());
    undoable(S.p, c, c);
  }
  last = { p, t };
  S.own[S.p] = 1;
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
const guardMsg = o => `The high-pass of ${o ? o.name : 'a tweeter'} would be off, below ${hz(S.guard)}, or weaker than 12 dB per octave. That can burn a tweeter with no series capacitor.`;
function set(p, v, ok) {
  const k = p.split('.').pop(),
    c = C(),
    old = get(c, p);
  if (typeof old === 'number' && !/^l[qxhl]$|dist/.test(k)) {
    if (!isFinite(v)) return render();
    if (lim[k]) v = clamp(v, ...lim[k]);
  }
  if (v === old) return;
  const t = clone(c);
  apply(t, p, v);
  const w = !ok && worse(c, t);
  if (w)
    return ask('Tweeter unprotected', guardMsg(w), 'Change anyway', () => {
      set(p, v, 1);
      render();
    });
  mark(p);
  S.cfg[S.p] = t;
  done();
}
// One change, with what it brings: the linked channel gets the same
function apply(c, p, v) {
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
      // What is on screen goes to the other one. Only when this one has nothing and the other has something is it the other way round
      const none = o => (f === 'lq' ? !o.peq.some((p, j) => used(o, j)) : cp.every(x => o[x].by)),
        [to, from] = none(A[i]) && !none(A[v]) ? [i, v] : [v, i];
      cp.forEach(x => (A[to][x] = clone(A[from][x])));
    }
  } else
    for (const x of ps) {
      if (/\.peq\.\d+\.t$/.test(x)) {
        const o = get(c, x.slice(0, -2));
        if (Q0[v] !== Q0[o.t]) o.q = Q0[v];
      }
      put(c, x, v);
      if (/\.(f|g|q|t)$/.test(x)) {
        const o = get(c, x.replace(/\.\w+$/, ''));
        delete o.raw;
      }
    }
}
let edits = 0;
function done(old) {
  edits++;
  if (!old && U.length) U[U.length - 1][2] = JSON.stringify(C());
  base();
  save();
  sync();
  head();
  drawn = drawn || requestAnimationFrame(draw); // once per frame of the screen, however many changes
}
function change(k, fn) {
  mark(k + Date.now());
  fn(C());
  done();
  render();
}
// The same, asking first if it leaves a tweeter with less protection
function guarded(k, fn, yes, then) {
  const t = clone(C()),
    p = S.p;
  fn(t);
  const w = worse(C(), t),
    go = () => {
      if (S.p !== p) return;
      change(k, fn); // on what is there now: another page may have changed something while this one was asking
      then?.();
    };
  w ? ask('Tweeter unprotected', guardMsg(w), yes, go) : go();
}
// Undo takes back what this page changed, and leaves what other pages did meanwhile. Each step keeps the preset before and after
const undoable = (p, a, b) => {
  U.push([p, a, b]);
  if (U.length > 60) U.shift();
  R = [];
};
function back(now, from, to) {
  if (JSON.stringify(from) === JSON.stringify(to)) return now;
  const box = x => x && typeof x === 'object';
  if (![now, from, to].every(box) || Array.isArray(from) !== Array.isArray(to) || (Array.isArray(from) && (from.length !== to.length || now.length !== to.length)))
    return clone(to ?? null) ?? undefined;
  const o = Array.isArray(now) ? [...now] : { ...now };
  for (const k of new Set([...Object.keys(from), ...Object.keys(to)])) {
    const v = back(now[k], from[k], to[k]);
    if (v === undefined) delete o[k];
    else o[k] = v;
  }
  return o;
}
function hist(A, B) {
  const x = A[A.length - 1];
  if (!x) return;
  const was = () => back(C(), JSON.parse(x[2]), JSON.parse(x[1])),
    go = () => {
      if (S.p !== x[0]) return; // the preset changed while this was asking, and the steps of the other one are gone
      const c = was();
      A.pop();
      B.push([x[0], x[2], x[1]]);
      S.cfg[S.p] = c;
      last = {};
      done(true);
      render();
    },
    t = worse(C(), was());
  t ? ask('Tweeter unprotected', guardMsg(t), 'Undo anyway', go) : go();
}
// Controls
const pid = p => 'c-' + p.replace(/\W/g, '-');
