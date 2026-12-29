const FS = 48000,
  DEG = Math.PI / 180;
const ROLES = { tw: 'Tweeter', mid: 'Midrange', wf: 'Woofer', rear: 'Rear fill', sub: 'Subwoofer', none: 'Unused' };
const XT = {
  LR_2: 'LR 12',
  LR_4: 'LR 24',
  LR_8: 'LR 48',
  BW_1: 'BW 6',
  BW_2: 'BW 12',
  BW_3: 'BW 18',
  BW_4: 'BW 24',
  BW_5: 'BW 30',
  BW_6: 'BW 36',
  BW_7: 'BW 42',
  BW_8: 'BW 48',
  BS: 'Bessel 12',
};
// The slopes that fit an input filter, which has room for two biquads (an output has room for four)
const XI = Object.fromEntries(['LR_2', 'LR_4', 'BW_1', 'BW_2', 'BW_3', 'BW_4', 'BS'].map(k => [k, XT[k]]));
// ISO 1/3-octave centres, used by the frequency - and + buttons
const F3 = [
  10, 12.5, 16, 20, 25, 31.5, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000, 2500, 3150, 4000, 5000, 6300,
  8000, 10000, 12500, 16000, 20000,
];
const next3 = (f, up) => (up ? (F3.find(x => x > f + 0.01) ?? 20000) : (F3.findLast(x => x < f - 0.01) ?? 10));
const PT = { PK: 'Peak', SL: 'Low shelf', SH: 'High shelf', APF: 'All pass' };
// The Q a band starts with, by shape. A shelf with a high Q overshoots by several dB
const Q0 = { PK: 4.3, SL: 0.7, SH: 0.7, APF: 0.7 };
// Coefficients [b0,b1,b2,a1,a2] with a1 and a2 negated, as the DSP expects them
function peq({ t, f, q, g, raw }) {
  if (raw) return raw;
  if (!g && t !== 'APF') return [1, 0, 0, 0, 0];
  const w = (2 * Math.PI * f) / FS,
    c = Math.cos(w),
    A = 10 ** (g / 40),
    al = Math.sin(w) / (2 * q);
  let b0, b1, b2, a0, a1, a2;
  if (t === 'APF') {
    b0 = 1 - al;
    b1 = -2 * c;
    b2 = 1 + al;
    a0 = 1 + al;
    a1 = -2 * c;
    a2 = 1 - al;
  } else if (t === 'PK') {
    b0 = 1 + al * A;
    b1 = -2 * c;
    b2 = 1 - al * A;
    a0 = 1 + al / A;
    a1 = -2 * c;
    a2 = 1 - al / A;
  } else {
    const s = t === 'SL' ? 1 : -1,
      r = 2 * Math.sqrt(A) * al;
    b0 = A * (A + 1 - s * (A - 1) * c + r);
    b1 = s * 2 * A * (A - 1 - s * (A + 1) * c);
    b2 = A * (A + 1 - s * (A - 1) * c - r);
    a0 = A + 1 + s * (A - 1) * c + r;
    a1 = -s * 2 * (A - 1 + s * (A + 1) * c);
    a2 = A + 1 + s * (A - 1) * c - r;
  }
  return [b0 / a0, b1 / a0, b2 / a0, -a1 / a0, -a2 / a0];
}
function o1(f, hp) {
  const k = Math.tan((Math.PI * f) / FS),
    n = 1 / (1 + k);
  return hp ? [n, -n, 0, (1 - k) * n, 0] : [k * n, k * n, 0, (1 - k) * n, 0];
}
// Bessel uses sin(w*sqrt(3)/2) exactly like the official plugin, so coefficients match
function o2(f, q, hp) {
  const w = (2 * Math.PI * f) / FS,
    c = Math.cos(w),
    al = q ? Math.sin(w) / (2 * q) : Math.sin((w * Math.sqrt(3)) / 2),
    a0 = 1 + al,
    b = (hp ? 1 + c : 1 - c) / 2 / a0;
  return [b, hp ? -2 * b : 2 * b, b, (2 * c) / a0, -(1 - al) / a0];
}
function bwq(n) {
  const r = [];
  for (let i = 0; i < n >> 1; i++) r.push(1 / (2 * Math.cos(((2 * i + 1 + (n % 2)) * Math.PI) / (2 * n))));
  return r;
}
function xo({ t, f, raw }, hp, slots) {
  if (raw) return raw.slice(0, slots || raw.length);
  let r;
  if (t === 'BS') r = [o2(f, 0, hp)];
  else {
    const [k, n] = t.split('_'),
      N = +n;
    if (k === 'LR') r = N === 2 ? [o1(f, hp), o1(f, hp)] : bwq(N / 2).flatMap(q => [o2(f, q, hp), o2(f, q, hp)]);
    else r = [...(N % 2 ? [o1(f, hp)] : []), ...bwq(N).map(q => o2(f, q, hp))];
  }
  while (r.length < slots) r.push([1, 0, 0, -0, -0]);
  return slots ? r.slice(0, slots) : r;
}
function H(c, f) {
  const w = (2 * Math.PI * f) / FS,
    x = Math.cos(w),
    y = -Math.sin(w),
    x2 = x * x - y * y,
    y2 = 2 * x * y;
  const nr = c[0] + c[1] * x + c[2] * x2,
    ni = c[1] * y + c[2] * y2,
    dr = 1 - c[3] * x - c[4] * x2,
    di = -c[3] * y - c[4] * y2;
  return (nr * nr + ni * ni) / (dr * dr + di * di);
}
const fx = (f, t, by = true) => ({ f, t, by }),
  pk = (f = 1000, g = 0, q = 0.707, t = 'PK', by = false) => ({ t, f, q, g, by });
const newOut = (n, role = 'none') => ({
  name: n,
  role,
  on: false,
  gain: 0,
  delay: 0,
  inv: false,
  dist: 0,
  lq: -1,
  lx: -1,
  comp: { on: false, th: -30, ratio: 4, knee: 20, at: 40, rt: 100, mk: 0 },
  peq: Array.from({ length: 10 }, () => pk()),
  hp: fx(1000, 'LR_8'),
  lp: fx(1000, 'LR_8'),
});
const cell = (on = false, gain = 0, inv = false) => ({ on, gain, inv });
function blank() {
  return {
    name: 'Empty',
    ins: Array.from({ length: 8 }, (_, i) => ({
      name: 'Input' + (i + 1),
      dn: 'Input' + (i + 1) + 'd',
      on: true,
      gain: 0,
      hp: fx(100, 'LR_4'),
      lp: fx(100, 'LR_4', false),
      lh: -1,
      ll: -1,
    })),
    rt: Array.from({ length: 9 }, (_, i) => Array.from({ length: 8 }, (_, o) => cell(i === o))),
    mx: Array.from({ length: 8 }, (_, i) => Array.from({ length: 12 }, (_, o) => cell(i === o))),
    outs: Array.from({ length: 12 }, (_, i) => newOut('Output' + (i + 1))),
  };
}
// Configuration -> DSP addresses. k: i integer, f float, b biquads. ins[].on/gain is the send into Bass Mgt, not an input mute
function params(c) {
  const P = [],
    W = (a, n, k, v) => P.push({ a, n, k, v }),
    st = v => (v ? 2 : 1);
  const X = (a, n, x, hp, s) =>
    P.push({ a, n, k: 'b', by: x.by, v: xo(x, hp, s), x, ty: x.t === 'BS' ? (hp ? 'BSHPF' : 'BSLPF') : x.t.replace('_', hp ? 'HPF_' : 'LPF_') });
  c.ins.forEach((s, i) => {
    W(i, `BM_DGain_${i + 1}_status`, 'i', st(s.on));
    W(8 + i, `BM_DGain_${i + 1}`, 'f', s.gain);
    X(232 + 20 * i, `BPF_${13 + i}_1`, s.lp, false, 2);
    X(242 + 20 * i, `BPF_${21 + i}_5`, s.hp, true, 2);
  });
  c.rt.forEach((r, i) =>
    r.forEach((x, o) => {
      const a = 8 * i + o,
        n = `BM_Mixer_${i + 1}_${o + 1}`;
      W(16 + a, n + '_status', 'i', st(x.on));
      W(88 + a, n, 'f', x.gain);
      W(160 + a, n + '_pol', 'i', +x.inv);
    }),
  );
  c.mx.forEach((r, i) =>
    r.forEach((x, o) => {
      const a = 12 * i + o,
        n = `Out_Mixer_${i}_${o}`;
      W(392 + a, n + '_status', 'i', st(x.on));
      W(488 + a, n, 'f', x.gain);
      W(584 + a, n + '_pol', 'i', +x.inv);
    }),
  );
  c.outs.forEach((o, i) => {
    const a = 712 + 104 * i,
      n = i + 1,
      m = o.comp;
    W(a, `DGain_${n}_0_status`, 'i', st(o.on));
    W(a + 1, `COMP_${n}_0_status`, 'i', m.on ? 2 : 3);
    W(a + 2, `DGain_${n}_0`, 'f', o.gain);
    [
      ['threshold', 'th'],
      ['gain', 'mk'],
      ['ratio', 'ratio'],
      ['knee', 'knee'],
      ['atime', 'at'],
      ['rtime', 'rt'],
    ].forEach(([x, y], j) => W(a + 3 + j, `COMP_${n}_0_${x}`, 'f', m[y]));
    W(a + 9, `Delay_${n}_0`, 'i', o.delay);
    W(a + 13, `polarity_out_${n}_0`, 'i', +o.inv);
    o.peq.forEach((p, j) => P.push({ a: a + 14 + 5 * (9 - j), n: `PEQ_${n}_${10 - j}`, k: 'b', by: p.by, v: [peq(p)], x: p, ty: p.t }));
    X(a + 64, `BPF_${n}_1`, o.lp, false, 4);
    X(a + 84, `BPF_${n}_5`, o.hp, true, 4);
  });
  return P.sort((x, y) => x.a - y.a);
}
function fr(...b) {
  const u = Uint8Array.from([b.length + 1, ...b, 0]);
  let s = 0;
  for (let i = 0; i < u.length - 1; i++) s += u[i];
  u[u.length - 1] = s & 255;
  return u;
}
const f32 = v => [...new Uint8Array(new Float32Array([v]).buffer)],
  i32 = v => [...new Uint8Array(new Int32Array([v]).buffer)];
const ad = (a, fl = 128) => [fl, a >> 8, a & 255];
// A preset is about 1900 frames and a change touches a few, so the frame of a value that did not change is used again. Copy a frame before
// changing it or putting anything on it
const made = new Map();
function kept(k, v, make) {
  const o = made.get(k);
  if (o && (o[0] === v || (Array.isArray(v) && v.length === o[0].length && v.every((x, i) => x === o[0][i])))) return o[1];
  const u = make();
  made.set(k, [v, u]);
  return u;
}
function frames(c) {
  const M = new Map();
  for (const p of params(c)) {
    if (p.k !== 'b') M.set(p.a + '', kept(p.k + p.a, p.v, () => fr(0x13, ...ad(p.a), ...(p.k === 'i' ? i32(p.v) : f32(p.v)))));
    else {
      p.v.forEach((b, j) => M.set(p.a + 5 * j + '', kept(p.a + 5 * j, b, () => fr(0x30, ...ad(p.a + 5 * j), 0, 0, ...b.flatMap(f32)))));
      M.set(p.a + 'b', kept('b' + p.a, !!p.by, () => fr(0x19, ...ad(p.a, p.by ? 128 : 0))));
    }
  }
  return M;
}
const hex8 = v => {
  const d = new DataView(new ArrayBuffer(4));
  d.setFloat32(0, v);
  return d.getUint32(0).toString(16).padStart(8, '0');
};
const esc = s => String(s).replace(/[&<>"']/g, c => '&#' + c.charCodeAt(0) + ';');
function toXML(c) {
  const L = (n, t) => `  <label name="${n}" text="${encodeURIComponent(t)}"/>\n`;
  let s = `<setting version="1.14">\n  <timestamp>0</timestamp>\n  <dspversion>98</dspversion>\n  <master_mute>0</master_mute>\n`;
  c.ins.forEach((x, i) => (s += L('Input' + (i + 1), x.name)));
  s += `  <label name="Input9" text="Bass Mgt"/>\n`;
  c.outs.forEach((x, i) => (s += L('Output' + (i + 1), x.name)));
  c.ins.forEach((x, i) => (s += L(`Input${i + 1}d`, x.dn)));
  s += `  <label name="Delay_in_ms" text="1"/>\n`;
  const P = params(c),
    z = (n, a) => P.push({ a, n, k: 'i', v: 0 });
  for (let i = 0; i < 8; i++) {
    z(`Meter_In_${i + 1}`, 680 + i);
    z(`Meter_DIRAC_In_${i + 1}`, 1960 + i);
    z(`Meter_DIRAC_Out_${i + 1}`, 1968 + i);
  }
  for (let i = 0; i < 12; i++) {
    z(`Meter_Comp_${i + 1}`, 688 + i);
    z(`Meter_Out_${i + 1}`, 700 + i);
    for (let j = 0; j < 3; j++) z(`Meter_${i + 1}_${j}`, 722 + 104 * i + j);
  }
  P.sort((x, y) => x.a - y.a);
  for (const p of P) {
    if (p.k === 'b') {
      const v = p.v.flat();
      s += `  <filter name="${p.n}" addr="${p.a}">\n    <freq>${p.x.f}</freq>\n    <q>${p.x.q ?? 0}</q>\n    <boost>${p.x.g ?? 0}</boost>\n    <type>${p.ty}</type>\n    <bypass>${+p.by}</bypass>\n    <dec>${v.map(x => x + 0).join()},</dec>\n    <hex>${v.map(hex8).join()},</hex>\n  </filter>\n`;
    } else {
      const d = p.n.startsWith('Delay') ? +(p.v * 0.02083).toFixed(5) : p.v;
      s += `  <item name="${p.n}" addr="${p.a}">\n    <dec>${d}</dec>\n    <hex>${p.k === 'i' ? p.v.toString(16).padStart(8, '0') : hex8(p.v)}</hex>\n  </item>\n`;
    }
  }
  const K = [],
    pair = (L, k, p, z) =>
      L.forEach((o, i) => {
        if (o[k] > i) K.push(`${p}_${i + z}:${p}_${o[k] + z}`);
      });
  pair(c.ins, 'll', 'BPF', 13);
  pair(c.ins, 'lh', 'BPF', 21);
  pair(c.outs, 'lq', 'PEQ', 1);
  pair(c.outs, 'lx', 'BPF', 1);
  return s + `  <link>${K.map(x => x + ',').join('')}</link>\n</setting>\n`;
}
function role(n) {
  n = n.toLowerCase();
  return /^tw|tweet/.test(n)
    ? 'tw'
    : /^mid|méd|med/.test(n)
      ? 'mid'
      : /^wf|woof/.test(n)
        ? 'wf'
        : /^r[ -]?f|rear/.test(n)
          ? 'rear'
          : /sub|( |^)s$/.test(n)
            ? 'sub'
            : 'none';
}
function fromXML(t) {
  if (!/<setting/.test(t) || !/BM_Mixer_1_1/.test(t)) throw Error('This file is not a C-DSP 8x12 DL configuration.');
  // The exact numbers are in <hex>, as 32-bit floats; <dec> is the same, rounded
  const nums = (dec, hex) => {
    const n = dec.split(',').map(parseFloat).filter(x => !isNaN(x)),
      h = (hex || '').split(',').map(x => x.trim()).filter(x => /^[0-9a-f]{8}$/i.test(x)),
      d = new DataView(new ArrayBuffer(4));
    return h.length !== n.length ? n : h.map(x => (d.setUint32(0, parseInt(x, 16)), d.getFloat32(0)));
  };
  const V = {},
    F = {},
    N = {};
  for (const m of t.matchAll(/<label name="(\w+)" text="([^"]*)"/g)) {
    let s = m[2];
    try {
      s = decodeURIComponent(s);
    } catch {}
    N[m[1]] = s.slice(0, 24);
  }
  for (const m of t.matchAll(/<item name="(\w+)" addr="(\d+)">\s*<dec>([^<]*)<\/dec>\s*<hex>([^<]*)</g)) V[m[1]] = [+m[3] || 0, m[4]];
  for (const m of t.matchAll(
    /<filter name="(\w+)"[^>]*>\s*<freq>([^<]*)<\/freq>\s*<q>([^<]*)<\/q>\s*<boost>([^<]*)<\/boost>\s*<type>([^<]*)<\/type>\s*<bypass>(\d)<\/bypass>\s*<dec>([^<]*)<\/dec>\s*(?:<hex>([^<]*))?/g,
  ))
    F[m[1]] = {
      f: +m[2] || 1000,
      q: +m[3] || 0.707,
      g: +m[4] || 0,
      t: m[5],
      by: m[6] === '1',
      d: nums(m[7], m[8]),
    };
  const v = n => V[n]?.[0] ?? 0,
    x = n => {
      const f = F[n];
      if (!f) throw Error('Missing filter ' + n);
      const k = /^BS/.test(f.t) ? 'BS' : f.t.replace(/[LH]PF/, '');
      if (!XT[k]) throw Error('Unsupported filter: ' + f.t);
      const o = fx(f.f, k, f.by);
      return f.d.length ? unxo(five(f.d), /HPF/.test(f.t), o) : o;
    };
  const five = d => Array.from({ length: Math.floor(d.length / 5) }, (_, i) => d.slice(5 * i, 5 * i + 5));
  const c = blank();
  c.ins.forEach((s, i) => {
    s.name = N['Input' + (i + 1)] || s.name;
    s.dn = N[`Input${i + 1}d`] || s.dn;
    s.on = v(`BM_DGain_${i + 1}_status`) === 2;
    s.gain = v(`BM_DGain_${i + 1}`);
    s.lp = x(`BPF_${13 + i}_1`);
    s.hp = x(`BPF_${21 + i}_5`);
  });
  const m = (r, p, z) =>
    r.forEach((q, i) =>
      q.forEach((y, o) => {
        const n = `${p}_${i + z}_${o + z}`;
        y.on = v(n + '_status') === 2;
        y.gain = v(n);
        y.inv = v(n + '_pol') === 1;
      }),
    );
  m(c.rt, 'BM_Mixer', 1);
  m(c.mx, 'Out_Mixer', 0);
  c.outs.forEach((o, i) => {
    const n = i + 1,
      k = `COMP_${n}_0_`;
    o.name = N['Output' + n] || o.name;
    o.role = role(o.name);
    o.on = v(`DGain_${n}_0_status`) === 2;
    o.gain = v(`DGain_${n}_0`);
    o.delay = parseInt(V[`Delay_${n}_0`]?.[1] || '0', 16) || 0;
    o.inv = v(`polarity_out_${n}_0`) === 1;
    o.comp = {
      on: v(k + 'status') === 2,
      th: v(k + 'threshold'),
      ratio: v(k + 'ratio'),
      knee: v(k + 'knee'),
      at: v(k + 'atime'),
      rt: v(k + 'rtime'),
      mk: v(k + 'gain'),
    };
    o.peq = o.peq.map((_, j) => {
      const f = F[`PEQ_${n}_${10 - j}`];
      if (!f || !PT[f.t]) throw Error('Unsupported filter on output ' + n);
      const { d, ...p } = f;
      // What the DSP plays are the coefficients. If they are not what the label says, the settings are worked out from them
      return d.length === 5 ? unpeq(d, p) : p;
    });
    o.lp = x(`BPF_${n}_1`);
    o.hp = x(`BPF_${n}_5`);
  });
  for (const m of (/<link>([^<]*)/.exec(t)?.[1] || '').matchAll(/(PEQ|BPF)_(\d+):\1_(\d+)/g)) {
    const a = +m[2],
      b = +m[3],
      [L, k, z] = m[1] === 'PEQ' ? [c.outs, 'lq', 1] : a < 13 ? [c.outs, 'lx', 1] : a < 21 ? [c.ins, 'll', 13] : [c.ins, 'lh', 21];
    if (L[a - z] && L[b - z]) {
      L[a - z][k] = b - z;
      L[b - z][k] = a - z;
    }
  }
  return c;
}
// Filters exported from REW as text. r.used: how many went in; r.skip: what the DSP has no equivalent for
function rew(t) {
  const r = [],
    skip = [],
    n = s => {
      s = s.replace(/[\s\u00a0\u202f']/g, '');
      if (/,.*\./.test(s)) s = s.replace(/,/g, '');
      return parseFloat(s.replace(',', '.'));
    },
    D = '[+-]?\\d[\\d.,\u00a0\u202f]*';
  for (const m of t.matchAll(/^.*?Filter\s+(\d+):\s*ON\s+(.+)$/gim)) {
    const l = m[2],
      k = /^(PK|PEQ|LSC?|HSC?)\b/i.exec(l)?.[1],
      F = new RegExp(`Fc\\s+(${D})\\s*(k?)Hz`, 'i').exec(l),
      G = new RegExp(`Gain\\s+(${D})\\s*dB`, 'i').exec(l),
      Q = new RegExp(`\\bQ\\s+(${D})`, 'i').exec(l),
      W = new RegExp(`BW\\s*(?:Oct)?\\s+(${D})`, 'i').exec(l),
      name = l.trim().split(/\s{2,}|\s+Fc/)[0];
    if (/^none\b/i.test(l)) continue;
    // a 6 dB shelf is of first order, and the DSP has only the others
    if (!k || !F || !G || /^[LH]S\s*6\s*dB/i.test(l)) {
      skip.push(name);
      continue;
    }
    let f = n(F[1]) * (F[2] ? 1000 : 1);
    // 3,150 Hz is 3150: a comma or a point before three digits, that would otherwise give a frequency nobody can hear
    if (f < 10 && !F[2] && /^\d{1,3}[.,]\d{3}$/.test(F[1].trim())) f *= 1000;
    const w = W && n(W[1]);
    r.push(pk(f, n(G[1]), Q ? n(Q[1]) : w > 0 ? +(2 ** (w / 2) / (2 ** w - 1)).toFixed(3) : 0.707, /^P/i.test(k) ? 'PK' : /^L/i.test(k) ? 'SL' : 'SH'));
  }
  const o = r.filter(p => p.g).slice(0, 10);
  if (r.filter(p => p.g).length > 10) skip.push(`${r.filter(p => p.g).length - 10} more than the 10 bands`);
  o.skip = skip;
  o.used = o.length;
  return o;
}
// Response of one output, and of the whole path from the inputs
const db = p => 10 * Math.log10(p + 1e-12);
function outC(o, pe = true, xv = true) {
  const b = [];
  if (pe)
    o.peq.forEach(p => {
      if (!p.by && (p.g || p.raw || p.t === 'APF')) b.push(peq(p));
    });
  if (xv) {
    if (!o.hp.by) b.push(...xo(o.hp, true, 0));
    if (!o.lp.by) b.push(...xo(o.lp, false, 0));
  }
  return b;
}
const mag = (B, f) => B.reduce((s, c) => s * H(c, f), 1);
function path(c, n) {
  const o = c.outs[n];
  if (!o.on) return null;
  const S = [];
  c.mx.forEach((r, i) => {
    if (!r[n].on) return;
    c.rt.forEach((q, j) => {
      if (!q[i].on) return;
      const g = 10 ** ((r[n].gain + q[i].gain) / 10);
      if (j < 8) {
        const s = c.ins[j];
        S.push([g, s.hp.by ? [] : xo(s.hp, true, 0)]);
      } else
        c.ins.forEach(s => {
          if (s.on) S.push([g * 10 ** (s.gain / 10), s.lp.by ? [] : xo(s.lp, false, 0)]);
        });
    });
  });
  if (!S.length) return null;
  const B = outC(o);
  return f => db(Math.max(...S.map(([g, b]) => g * mag(b, f))) * mag(B, f)) + o.gain;
}
// Complex response of the electrical path of one output: filters, gain and polarity, without delay
// both: the sum of the two sides. The bass sum gets left and right, which play the same bass, so they add up
function cplx(c, n, both) {
  const o = c.outs[n];
  if (!o.on) return null;
  let m = null;
  const S = (g, v, b) => {
    if (!m || g > m.g) m = { g, v, b };
  };
  c.mx.forEach(
    (r, i) =>
      r[n].on &&
      c.rt.forEach((q, j) => {
        if (!q[i].on) return;
        const g = r[n].gain + q[i].gain,
          v = r[n].inv !== q[i].inv;
        if (j < 8) {
          const s = c.ins[j];
          S(g, v, s.hp.by ? [] : xo(s.hp, true, 0));
        } else
          c.ins.forEach((s, k) => {
            const t = c.ins[k ^ 1],
              p = both && t.on && s.on ? 20 * Math.log10(1 + 10 ** (Math.min(0, t.gain - s.gain) / 20)) : 0;
            s.on && S(g + s.gain + p, v, s.lp.by ? [] : xo(s.lp, false, 0));
          });
      }),
  );
  if (!m) return null;
  const B = [...m.b, ...outC(o)],
    A = 10 ** ((m.g + o.gain) / 20) * (m.v !== o.inv ? -1 : 1);
  return f => {
    const w = (2 * Math.PI * f) / FS,
      x = Math.cos(w),
      y = -Math.sin(w),
      X = x * x - y * y,
      Y = 2 * x * y;
    let R = A,
      I = 0;
    for (const k of B) {
      const a = k[0] + k[1] * x + k[2] * X,
        b = k[1] * y + k[2] * Y,
        d = 1 - k[3] * x - k[4] * X,
        e = -k[3] * y - k[4] * Y,
        z = d * d + e * e,
        p = (a * d + b * e) / z,
        q = (b * d - a * e) / z,
        t = R * p - I * q;
      I = R * q + I * p;
      R = t;
    }
    return [R, I];
  };
}
// Same as the file saved by the plugin on a DSP with nothing changed: outputs open, 1:1 routing, no filters
function factory() {
  const c = blank();
  c.name = 'Factory default';
  c.outs.forEach(o => (o.on = true));
  c.rt[6][0].on = c.rt[7][1].on = true;
  return c;
}
function oldTune() {
  const c = blank(),
    O = c.outs;
  c.name = 'ODR (old tune)';
  ['Front L', 'Front R', 'Rear L', 'Rear R'].forEach((n, i) => (c.ins[i].dn = n));
  ['in F L', 'In F R', 'In R L', 'In R R'].forEach((n, i) => (c.ins[i].name = n));
  c.ins.forEach((s, i) => {
    s.on = i < 2;
    s.lp.by = i < 4;
    s.hp = fx(i < 2 ? 80 : i < 4 ? 200 : 100, 'LR_4', i > 3);
    if (i < 4) s.lh = s.ll = i ^ 1;
  });
  c.rt.flat().forEach(x => (x.on = false));
  [
    [0, 0],
    [0, 2],
    [0, 4],
    [1, 1],
    [1, 3],
    [1, 5],
    [8, 6],
  ].forEach(([i, o]) => (c.rt[i][o].on = true));
  c.rt[2][7] = cell(true, -6);
  c.rt[3][7] = cell(true, -6, true);
  c.rt[2][3].gain = c.rt[3][2].gain = -3;
  c.mx.flat().forEach(x => (x.on = false));
  [
    [0, 0],
    [1, 1],
    [2, 2],
    [3, 3],
    [4, 4],
    [5, 5],
    [6, 9],
    [7, 6],
    [7, 7],
  ].forEach(([i, o]) => (c.mx[i][o].on = true));
  [
    ['Tw L', 'tw', -5, 267],
    ['Tw R', 'tw', -5, 198],
    ['Mid L', 'mid', 0, 256],
    ['Mid R', 'mid', 0, 190],
    ['Wf L', 'wf', -7, 225, 1],
    ['Wf R', 'wf', -7, 169],
    ['RF L', 'rear', -14, 576],
    ['RF R', 'rear', -9, 576, 1],
    ['Front S', 'sub', 0, 0],
    ['Back S', 'sub', -13.4, 0, 1],
  ].forEach(([n, r, g, d, v], i) =>
    Object.assign(O[i], { name: n, role: r, gain: g, delay: d, inv: !!v, on: i !== 8, lq: i < 6 ? i ^ 1 : -1, lx: i < 8 ? i ^ 1 : -1 }),
  );
  for (const i of [0, 1]) {
    O[i].hp = fx(2000, 'LR_2', false);
    O[i].lp = fx(20000, 'BS');
    O[i].peq[8] = pk(8000, 2, 4.3);
    O[i].peq[9] = pk(6300, 3, 0.7, 'SH');
  }
  for (const i of [2, 3]) {
    O[i].hp = fx(315, 'LR_4', false);
    O[i].lp = fx(2000, 'LR_2', false);
    O[i].peq.splice(
      5,
      5,
      pk(1000, 0, 0.707, 'PK', true),
      pk(1400, -4, 4.3, 'PK', true),
      pk(1250, 3, 4.3, 'PK', true),
      pk(5500, 5, 0.7, 'SH', true),
      pk(315, 3, 4, 'PK', true),
    );
  }
  for (const i of [4, 5]) {
    O[i].hp = fx(315, 'LR_2');
    O[i].lp = fx(315, 'LR_4', false);
    O[i].peq.splice(8, 2, pk(152, 8, 3.9991712750351422, 'PK', true), pk(90, 13, 0.7, 'SL', true));
  }
  for (const i of [6, 7]) {
    O[i].hp = fx(200, 'LR_4');
    O[i].lp = fx(5000, 'LR_8', false);
  }
  O[6].peq[9] = pk(6000, 6, 0.7, 'SH', true);
  O[8].hp = fx(40, 'LR_4');
  O[8].lp = fx(80, 'LR_4');
  O[8].peq.splice(8, 2, pk(72, -7, 4, 'PK', true), pk(80, 12, 0.7, 'SL', true));
  O[9].lp = fx(80, 'LR_4', false);
  O[9].peq.splice(7, 3, pk(80, -2, 3.9991712750351422, 'PK', true), pk(25, 5, 4, 'PK', true), pk(40, 5, 4));
  O.forEach(o => o.peq.reverse());
  return c;
}
function newBase() {
  const c = oldTune();
  c.name = 'New base';
  c.outs.forEach((o, i) => {
    o.peq = o.peq.map(() => pk());
    o.delay = 0;
    o.inv = i === 7;
    if (o.on) o.gain = o.role === 'tw' ? -15 : -10;
    if (o.role === 'rear') o.on = false;
  });
  for (const i of [0, 1]) c.outs[i].hp = fx(5000, 'LR_4', false);
  for (const i of [2, 3]) c.outs[i].lp = fx(5000, 'LR_4', false);
  return c;
}
// Paste or show biquads the way miniDSP and REW write them
function parseBq(t) {
  const r = [],
    v = {};
  for (const m of t.matchAll(/\b(b0|b1|b2|a1|a2)\s*=\s*(-?[\d.]+(?:e[-+]?\d+)?)/gi)) {
    v[m[1].toLowerCase()] = parseFloat(m[2]);
    if (['b0', 'b1', 'b2', 'a1', 'a2'].every(k => k in v)) {
      r.push([v.b0, v.b1, v.b2, v.a1, v.a2]);
      for (const k in v) delete v[k];
    }
  }
  return r;
}
// a1 and a2 as in books: there the second is positive for any filter that is not extremely wide, and here it is negative
const book = ([, , , a1, a2]) => (Math.abs(a2) > 1e-6 ? a2 > 0 : a1 < 0 || !a1);
const stable = ([, , , a1, a2]) => Math.abs(a2) < 1 && Math.abs(a1) < 1 - a2;
const showBq = B => B.map((c, i) => `biquad${i + 1},\n` + ['b0', 'b1', 'b2', 'a1', 'a2'].map((k, j) => `${k}=${c[j] + 0}`).join(',\n')).join(',\n');
const subByte = d => Math.round((12 - d) * 2);
// ---- Reading a preset back from the DSP ----
// The DSP keeps numbers, not "2000 Hz, LR 24". image() is what a configuration looks like in its memory; decode() goes the other way:
// it looks for the settings that give exactly the stored coefficients, and keeps them as raw biquads when there are none.
const NW = 1976,
  _f = new Float32Array(2),
  _i = new Int32Array(_f.buffer);
const ulp = (x, y) => {
  _f[0] = x;
  _f[1] = y;
  return _f[0] === _f[1] ? 0 : _f[0] !== _f[0] || _f[0] < 0 !== _f[1] < 0 ? 1e9 : Math.abs(_i[0] - _i[1]);
};
const off = (A, B) => {
  if (A.length !== B.length) return 1e9;
  let m = 0;
  for (let i = 0; i < B.length; i++) m = Math.max(m, ulp(A[i], B[i]));
  return m;
};
function image(c) {
  const w = new Uint8Array(4 * NW),
    d = new DataView(w.buffer),
    by = new Map();
  for (const p of params(c)) {
    if (p.k === 'i') d.setInt32(4 * p.a, p.v, true);
    else if (p.k === 'f') d.setFloat32(4 * p.a, p.v, true);
    else {
      p.v.flat().forEach((x, j) => d.setFloat32(4 * (p.a + j), x, true));
      by.set(p.a, !!p.by);
    }
  }
  return { w, by };
}
function matches(c, w, by) {
  const m = image(c);
  for (const p of params(c)) {
    const n = p.k === 'b' ? 5 * p.v.length : 1;
    for (let i = 4 * p.a; i < 4 * (p.a + n); i++) if (m.w[i] !== w[i]) return false;
    if (p.k === 'b' && by.has(p.a) && by.get(p.a) !== !!p.by) return false;
  }
  return true;
}
// Below 300 Hz a 32-bit coefficient cannot tell 29.3 Hz from 29.4 Hz, so nearby tenths are tried as well and the roundest setting wins
const cand = f =>
  [
    ...new Set([
      Math.round(f),
      Math.round(f * 2) / 2,
      Math.round(f * 10) / 10,
      F3.reduce((a, b) => (Math.abs(b - f) < Math.abs(a - f) ? b : a)),
      Math.round(f) - 1,
      Math.round(f) + 1,
      ...(f < 300 ? Array.from({ length: 21 }, (_, i) => +(Math.round(f * 10) / 10 + (i - 10) / 10).toFixed(1)) : []),
      f,
    ]),
  ].filter(x => x > 0 && x < FS / 2);
const dec = x => {
  for (let n = 0; n < 5; n++) if (+x.toFixed(n) === x) return n;
  return 9;
};
const rnd = (x, n) => +x.toFixed(n),
  isId = k => k[0] === 1 && !k[1] && !k[2] && !k[3] && !k[4];
function unpeq(k, h) {
  if (h && (h.raw ? off(h.raw, k) === 0 : off(peq(h), k) <= 1)) return h;
  if (isId(k)) return { t: h && h.t !== 'APF' && PT[h.t] ? h.t : 'PK', f: h?.f || 1000, q: h?.q || 0.707, g: 0, by: !!h?.by };
  const [b0, , b2, c3, c4] = k,
    x = (1 + c4) / (1 - c4),
    r0 = (b0 - b2) / (1 + c4),
    S1 = 1 - c4,
    S2 = c3,
    W = t2 => 2 * Math.atan(Math.sqrt(t2));
  let best = null,
    f0 = 1000;
  // al: the bandwidth term of each filter type, worked out again for every candidate frequency and gain
  const T = {
    PK: { g: 20 * Math.log10(r0), w: W((S1 - S2) / (1 + c3 - c4)), al: (w, A) => x * A },
    APF: { g: 0, w: b2 === 1 ? W((S1 - S2) / (1 + c3 - c4)) : NaN, al: () => x },
    SL: {
      g: 40 * Math.log10(r0),
      w: W((r0 * (S1 - S2)) / (S1 + S2)),
      al: (w, A) => ((1 + c4) * (A + 1 + (A - 1) * Math.cos(w))) / (1 - c4) / (2 * Math.sqrt(A)),
    },
    SH: {
      g: 40 * Math.log10(r0),
      w: W((S1 - S2) / (r0 * (S1 + S2))),
      al: (w, A) => ((1 + c4) * (A + 1 - (A - 1) * Math.cos(w))) / (1 - c4) / (2 * Math.sqrt(A)),
    },
  };
  for (const t in T) {
    const e = T[t],
      fe = (e.w * FS) / (2 * Math.PI);
    if (!(fe > 0 && fe < FS / 2) || e.g !== e.g || Math.abs(e.g) > 60) continue;
    if (t === 'PK') f0 = fe;
    const G =
      t === 'APF' ? [0] : [...new Set([rnd(e.g, 1), rnd(e.g * 2, 0) / 2, rnd(e.g, 2), rnd(e.g + 0.1, 1), rnd(e.g - 0.1, 1), e.g])].filter(g => g);
    for (const f of cand(fe))
      for (const g of G) {
        const w = (2 * Math.PI * f) / FS,
          q0 = Math.sin(w) / (2 * e.al(w, 10 ** (g / 40)));
        if (!(q0 > 0 && q0 < 1e3)) continue;
        for (const q of new Set([rnd(q0, 2), rnd(q0, 1), rnd(q0, 3), rnd(q0, 4), q0])) {
          if (!q) continue;
          const p = { t, f, q, g },
            o = off(peq(p), k);
          if (o > 8) continue;
          const s = o * 20 + dec(q) * 3 + dec(f) * 2 + dec(g) * 6;
          if (!best || s < best.s) best = { o, s, p };
        }
      }
  }
  return best && best.o <= 8 ? { ...best.p, by: !!h?.by } : { t: 'PK', f: Math.round(f0) || 1000, q: 0.707, g: 0, by: !!h?.by, raw: k };
}
function unxo(K, hp, h) {
  const n = K.length,
    fl = K.flat();
  if (h && (h.raw ? off(h.raw.flat(), fl) === 0 : off(xo(h, hp, n).flat(), fl) <= 1)) return h;
  const k = K.find(x => !isId(x));
  let best = null,
    fe = NaN;
  if (k) {
    const [, , b2, c3, c4] = k;
    fe = ((!b2 && !c4 ? Math.atan((1 - c3) / (1 + c3)) : Math.atan(Math.sqrt((1 - c3 - c4) / (1 + c3 - c4)))) * FS) / Math.PI;
  }
  if (fe > 0 && fe < FS / 2)
    for (const f of cand(fe))
      for (const t in XT) {
        const X = xo({ t, f }, hp, n);
        if (X.length !== n) continue;
        const o = off(X.flat(), fl);
        if (o > 8) continue;
        const s = o * 100 + dec(f);
        if (!best || s < best.s) best = { o, s, p: { f, t } };
      }
  return best && best.o <= 8 ? { ...best.p, by: !!h?.by } : { f: Math.round(fe) || h?.f || 1000, t: h?.t || 'LR_4', by: !!h?.by, raw: K };
}
// w: the 1976 words of the preset, little-endian. by: filter address -> bypassed. hint: the copy kept here, for names and for settings the DSP cannot tell apart
function decode(w, by, hint) {
  const d = new DataView(w.buffer, w.byteOffset, w.byteLength),
    I = a => d.getInt32(4 * a, true),
    F = a => d.getFloat32(4 * a, true),
    nice = x => {
      const y = +x.toPrecision(7);
      return Math.fround(y) === x ? y : x;
    };
  const B = (a, n) => Array.from({ length: n }, (_, k) => Array.from({ length: 5 }, (_, j) => F(a + 5 * k + j)));
  let bad = 0;
  const st = a => {
      const v = I(a);
      if (v !== 1 && v !== 2) bad++;
      return v === 2;
    },
    po = a => {
      const v = I(a);
      if (v !== 0 && v !== 1) bad++;
      return v === 1;
    },
    gn = a => {
      const v = F(a);
      if (!(v > -200 && v < 100)) bad++;
      return nice(v);
    },
    bp = (a, o) => {
      if (by.has(a)) o.by = by.get(a);
      return o;
    };
  const c = JSON.parse(JSON.stringify(hint));
  c.ins.forEach((s, i) => {
    s.on = st(i);
    s.gain = gn(8 + i);
    s.lp = bp(232 + 20 * i, unxo(B(232 + 20 * i, 2), false, s.lp));
    s.hp = bp(242 + 20 * i, unxo(B(242 + 20 * i, 2), true, s.hp));
  });
  c.rt.forEach((r, i) =>
    r.forEach((x, o) => {
      const a = 8 * i + o;
      x.on = st(16 + a);
      x.gain = gn(88 + a);
      x.inv = po(160 + a);
    }),
  );
  c.mx.forEach((r, i) =>
    r.forEach((x, o) => {
      const a = 12 * i + o;
      x.on = st(392 + a);
      x.gain = gn(488 + a);
      x.inv = po(584 + a);
    }),
  );
  c.outs.forEach((o, i) => {
    const a = 712 + 104 * i,
      m = o.comp,
      cs = I(a + 1),
      dl = I(a + 9);
    if ((cs !== 2 && cs !== 3) || dl < 0 || dl > 48000) bad++;
    o.on = st(a);
    m.on = cs === 2;
    o.gain = gn(a + 2);
    ['th', 'mk', 'ratio', 'knee', 'at', 'rt'].forEach((k, j) => (m[k] = nice(F(a + 3 + j))));
    o.delay = dl;
    o.inv = po(a + 13);
    o.peq = o.peq.map((p, j) => {
      const x = a + 14 + 5 * (9 - j);
      return bp(x, unpeq(B(x, 1)[0], p));
    });
    o.lp = bp(a + 64, unxo(B(a + 64, 4), false, o.lp));
    o.hp = bp(a + 84, unxo(B(a + 84, 4), true, o.hp));
  });
  return bad ? null : c;
}
// ---- Dirac Live ----
// What Dirac Live wrote in the DSP for one preset: name and description of its project and when. Format 1 starts the name at byte 1, format 16 at byte 3.
// Not seen on a real DSP yet. Null: nothing there. The unit of the date is not known, so it is told by its size
function dsess(b) {
  const v = b[0];
  if (!v || v === 255) return null;
  if (v === 16 && !b[1]) return null; // no zones: the session was deleted in Dirac Live. The name stays behind
  let i = v === 1 ? 1 : v === 16 ? 3 : 0;
  if (!i) return { n: '', d: '', t: 0, odd: true };
  const s = m => {
    const a = [];
    const e = i + m;
    while (i < e && b[i]) a.push(b[i++]);
    i++;
    return new TextDecoder()
      .decode(Uint8Array.from(a))
      .replace(/[\u0000-\u001f\ufffd]/g, '')
      .trim();
  };
  const n = s(33),
    d = s(58);
  let t = 0;
  for (let k = 0; k < 8; k++) t = t * 256 + (b[i + k] ?? 0);
  for (const u of [1, 1e3, 1e6, 1e9]) {
    const x = (t / u) * 1000;
    if (x > 1.2e12 && x < 4e12) return { n, d, t: Math.round(x) };
  }
  return { n, d, t: 0 };
}
// A Dirac Live project (.liveproject), written by Qt: numbers high byte first, texts in UTF-16. It has the response the microphone measured of each
// channel in each position, as 2048 frequencies and 2048 levels. Kept here: the power average of the positions, 1/6 octave wide, 12 points per octave, in tenths of dB
const MN = 121,
  MF = Array.from({ length: MN }, (_, i) => 20 * 1000 ** (i / (MN - 1)));
function dproj(ab) {
  const u = new Uint8Array(ab),
    d = new DataView(ab),
    n = u.length,
    bad = () => Error('No measurements found. Open a .liveproject file saved by Dirac Live.'),
    U = i => {
      if (i < 0 || i + 4 > n) throw bad();
      return d.getUint32(i);
    },
    P = s => {
      const a = new Uint8Array(2 * s.length);
      for (let i = 0; i < s.length; i++) a[2 * i + 1] = s.charCodeAt(i);
      return a;
    };
  const str = i => {
      const L = U(i);
      if (L % 2 || L > 600 || i + 4 + L > n) throw bad();
      let s = '';
      for (let k = 0; k < L; k += 2) s += String.fromCharCode(d.getUint16(i + 4 + k));
      return s;
    },
    find = (p, i) => {
      for (const e = n - p.length; i <= e; i++) {
        if (u[i + 1] !== p[1] || u[i] || u[i + 3] !== p[3]) continue;
        let k = 0;
        while (k < p.length && u[i + k] === p[k]) k++;
        if (k === p.length) return i;
      }
      return -1;
    };
  const pat = P('measurement::measuredRes_pos'),
    S = [],
    pos = new Set();
  let i = 0;
  while ((i = find(pat, i)) >= 4) {
    const s = str(i - 4),
      m = /_pos(\d+)_ch(\d+)$/.exec(s);
    let e = i + 2 * s.length;
    i = e;
    if (!m || U(e) !== 0x12345678) continue;
    const N = U((e += 8));
    if (N < 16 || N > 65536 || e + 8 + 16 * N > n || U(e + 4 + 8 * N) !== N) continue;
    const c = +m[2],
      F = e + 4,
      L = F + 8 * N + 4;
    if (c > 31) continue;
    const B = new Float64Array(MN),
      K = new Uint32Array(MN),
      h = 2 ** (1 / 12);
    for (let k = 0; k < N; k++) {
      const f = d.getFloat64(F + 8 * k),
        v = d.getFloat64(L + 8 * k);
      if (!(f >= 15 && f <= 24000) || !(v > -400 && v < 200)) continue;
      const x = (Math.log(f / 20) / Math.log(1000)) * (MN - 1),
        r = (Math.log(h) / Math.log(1000)) * (MN - 1);
      for (let j = Math.max(0, Math.ceil(x - r)); j <= Math.min(MN - 1, Math.floor(x + r)); j++) {
        B[j] += 10 ** (v / 10);
        K[j]++;
      }
    }
    if (K.some(x => !x)) continue;
    (S[c] ??= []).push(B.map((x, j) => x / K[j]));
    pos.add(+m[1]);
    i = L + 8 * N;
  }
  if (!pos.size) throw bad();
  // Channel names, as set in the official plugin: "Dirac 6" is the sixth even when only three were measured
  let nm = [];
  try {
    const a = find(P('C-DSP-8x12-DL'), 0);
    if (a > 0) {
      const q = a + 26 + 8,
        k = U(q),
        e = q + 4 + 8 * k + 16;
      if (k <= 8 && U(e) === k) {
        let j = e + 4;
        for (let x = 0; x < k; x++) {
          const s = str(j);
          nm.push(s);
          j += 4 + 2 * s.length;
        }
      }
    }
  } catch {
    nm = [];
  }
  let D = nm.map(s => +(/(\d)\s*$/.exec(s)?.[1] || 0) - 1);
  if (!D.length || D.some(x => x < 0 || x > 7) || new Set(D).size < D.length) D = S.map((_, k) => k);
  const c = Array(8).fill(null);
  S.forEach((A, k) => {
    const o = D[k];
    if (A && o >= 0 && o < 8)
      c[o] = Array.from({ length: MN }, (_, j) => Math.round(100 * Math.log10(A.reduce((s, B) => s + B[j], 0) / A.length + 1e-30)));
  });
  if (c.every(x => !x)) throw bad();
  let name = '';
  try {
    name = str(4);
  } catch {}
  return { n: name.slice(0, 40), p: pos.size, c };
}
const okMea = v =>
  !!v &&
  Array.isArray(v.c) &&
  v.c.length === 8 &&
  v.c.some(x => x) &&
  v.c.every(x => x === null || (Array.isArray(x) && x.length === MN && x.every(Number.isFinite)));
// What a Dirac filter does to the level, in dB at the MF frequencies. The FIR is kept first coefficient first, and the biquads (b0 b1 b2 -a1 -a2),
// whose outputs are added, carry on where it ends: they hear the input 640 samples later. Measured at the outputs of a real DSP on 29 December 2026
function dresp(fir, iir) {
  const U = iir.filter(c => c.some(x => x));
  return MF.map(f => {
    const w = (2 * Math.PI * f) / FS,
      c = Math.cos(w),
      s = -Math.sin(w);
    let re = 0,
      im = 0;
    for (let i = fir.length; i--; ) {
      const t = re * c - im * s + fir[i];
      im = re * s + im * c;
      re = t;
    }
    const lc = Math.cos(w * fir.length),
      ls = -Math.sin(w * fir.length);
    for (const [b0, b1, b2, a1, a2] of U) {
      const c2 = c * c - s * s,
        s2 = 2 * s * c,
        nr = b0 + b1 * c + b2 * c2,
        ni = b1 * s + b2 * s2,
        dr = 1 - a1 * c - a2 * c2,
        di = -a1 * s - a2 * s2,
        d = dr * dr + di * di;
      const x = (nr * dr + ni * di) / d,
        y = (ni * dr - nr * di) / d;
      re += x * lc - y * ls;
      im += x * ls + y * lc;
    }
    return 10 * Math.log10(re * re + im * im + 1e-30);
  });
}
const lerpF = (V, f) => {
  const x = Math.min(MN - 1, Math.max(0, (Math.log(f / 20) / Math.log(1000)) * (MN - 1))),
    i = Math.min(MN - 2, Math.floor(x));
  return V[i] + (V[i + 1] - V[i]) * (x - i);
};
const medOf = (V, B) => {
  const a = V.filter((_, i) => B[i]).sort((x, y) => x - y);
  return a.length ? a[a.length >> 1] : 0;
};
