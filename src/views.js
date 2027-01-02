// Controls
const num = (p, l, st, un = '', d = 1, sc = 1) => `<div class="f"><label for="${pid(p)}">${l}</label>${stp(p, l, st, un, d, sc)}</div>`;
const stp = (p, name, st, un = '', d = 1, sc = 1, l = esc(name)) =>
  `<div class="num"><button data-a="step" data-k="${p}" data-d="${-st}" data-c="${sc}" aria-label="Decrease ${l}">−</button><span><input id="${pid(p)}" type="number" inputmode="decimal" step="any" data-p="${p}" data-c="${sc}" value="${+(get(C(), p) * sc).toFixed(d)}" aria-label="${l}">${un ? `<small>${un}</small>` : ''}</span><button data-a="step" data-k="${p}" data-d="${st}" data-c="${sc}" aria-label="Increase ${l}">+</button></div>`;
const swt = (on, l, a) => `<button class="sw" role="switch" aria-checked="${!!on}" ${a}><i></i>${l}</button>`;
const tog = (p, l, neg) => swt(neg ? !get(C(), p) : get(C(), p), l, `data-a="tog" data-k="${p}"`);
const sel = (p, l, o) => {
  const v = get(C(), p),
    id = pid(p);
  return `<div class="f"><label for="${id}">${l}</label><select id="${id}" data-p="${p}" data-t="${typeof v}">${Object.entries(o)
    .map(([k, t]) => `<option value="${k}"${String(v) === k ? ' selected' : ''}>${esc(t)}</option>`)
    .join('')}</select></div>`;
};
const txt = (p, l, n = 8) =>
  `<div class="f"><label for="${pid(p)}">${l}</label><input id="${pid(p)}" maxlength="${n}" data-p="${p}" data-t="string" value="${esc(get(C(), p))}" autocomplete="off" spellcheck="false"></div>`;
const tabs = (k, o) =>
  `<div class="tabs" role="tablist">${o.map(([v, t]) => `<button role="tab" aria-selected="${S[k] === v}" data-a="go" data-k="${k}" data-v="${v}">${t}</button>`).join('')}</div>`;
const pick = (k, o, l) =>
  `<div class="pick" role="group" aria-label="${l}">${o.map(([v, t]) => `<button data-a="go" data-k="${k}" data-v="${v}" aria-pressed="${S[k] === v}">${t}</button>`).join('')}</div>`;
const rng = (id, v, a, b, l) =>
  `<span class="trk"><input type="range" id="${id}" min="${a}" max="${b}" step=".5" value="${v}" style="--p:${clamp(((v - a) / (b - a)) * 100, 0, 100)}%" aria-label="${l}"></span>`;
const flag = (k, t) => swt(S[k], t, `data-a="flag" data-k="${k}"`);
const lk = (p, l, A) => {
  const i = +p.split('.')[1],
    o = { '-1': 'No other channel' };
  A.forEach((x, j) => j !== i && (o[j] = x.name));
  return sel(p, l, o);
};
const roles = o =>
  Object.entries(ROLES)
    .map(([k, t]) => `<option value="${k}"${o.role === k ? ' selected' : ''}>${t}</option>`)
    .join('');
const others = (id, l, k) =>
  `<div class="f"><label for="${id}">${l}</label><select id="${id}" data-copy="${k}"><option value="">Choose a speaker</option>${C()
    .outs.map((y, j) => (j === S.ch ? '' : `<option value="${j}">${esc(y.name)}</option>`))
    .join('')}</select></div>`;
const bqb = (p, B, n, id = 'bq', w = '') =>
  `<div class="f"><label for="${id}">${w ? `${w} coefficients` : 'Coefficients'} for miniDSP at 48 kHz, up to ${n} biquad${n > 1 ? 's' : ''}</label><textarea id="${id}" spellcheck="false">${showBq(B)}</textarea><button class="b" data-a="bq" data-k="${p}" data-n="${n}">Apply coefficients</button></div>`;
const xf = (p, t, extra = '') => {
  const x = get(C(), p);
  return `<div class="col ${x.by ? 'off' : ''}">${tog(p + '.by', t, 1)}${x.raw ? '<p class="note">Uses custom coefficients. Change the frequency or slope to go back to a standard filter.</p>' : ''}<div class="flds">${num(p + '.f', 'Frequency', 1, 'Hz')}${sel(p + '.t', 'Slope, dB per octave', p.startsWith('ins') ? XI : XT)}</div>${extra}</div>`;
};
const inName = i => (i === 8 ? 'Bass sum' : C().ins[i].dn);
const NAV = [
  ['listen', 'Listen', '<path d="M4 14a8 8 0 0 1 16 0"/><path d="M4 14v4h3v-5H4M20 14v4h-3v-5h3"/>'],
  ['tune', 'Tune', '<path d="M3 17c4 0 4-10 8-10s4 6 10 6"/><circle cx="11" cy="7" r="2.6"/>'],
  ['dirac', 'Dirac', '<path d="M3 12c1.500-7 3.500-7 5 0s3.500 7 5 0c.8-3 1.600-3 2.500 0H21"/>'],
  [
    'signal',
    'Signal',
    '<circle cx="5" cy="6" r="2.4"/><circle cx="5" cy="18" r="2.4"/><circle cx="19" cy="12" r="2.4"/><path d="M7.400 6.500C13 7 12 12 16.500 12M7.400 17.500C13 17 12 12 16.500 12"/>',
  ],
  ['meters', 'Meters', '<path d="M3 18a9 9 0 0 1 18 0"/><path d="M12 18l4.500-6.500"/><circle cx="12" cy="18" r="1.200"/>'],
  ['setup', 'Setup', '<path d="M4 7h9M19 7h1M4 17h1M11 17h9"/><circle cx="16" cy="7" r="2.600"/><circle cx="8" cy="17" r="2.600"/>'],
];
// The car: where each output sits, from its speaker type and side
const KIND = [
    ['tw', 'Tweeters', 'Tw'],
    ['mid', 'Midrange', 'Mid'],
    ['wf', 'Woofers', 'Wf'],
    ['rear', 'Rear fill', 'RF'],
    ['sub', 'Subwoofers', 'Sub'],
  ],
  POS = {
    tw: [
      [44, 186],
      [216, 186],
    ],
    mid: [
      [82, 142],
      [178, 142],
    ],
    wf: [
      [47, 250],
      [213, 250],
    ],
    rear: [
      [66, 372],
      [194, 372],
    ],
    sub: [
      [130, 156],
      [130, 456],
    ],
  };
const sd = (o, i) => (/(^|[^a-z])(r|right)$/i.test(o.name) ? 1 : /(^|[^a-z])(l|left)$/i.test(o.name) ? 0 : i % 2);
// An output that no Dirac channel feeds plays nothing: it is left out of the car and of Tune, and Signal is where it gets connected
const fed = i => C().mx.some(r => r[i].on);
// P: the outputs of each type, two by two (left, right), as many pairs as it takes; -1 is an empty place. X: the ones with no type
function lay() {
  const P = {},
    X = [];
  C().outs.forEach((o, i) => {
    if (!fed(i)) return;
    if (o.role === 'none') return X.push(i);
    const a = (P[o.role] ??= []),
      k = o.role === 'sub' ? (/front/i.test(o.name) ? 0 : /back|rear|trunk/i.test(o.name) ? 1 : sd(o, i)) : sd(o, i);
    let j = a.findIndex((v, n) => v < 0 && n % 2 === k);
    if (j < 0) j = a.indexOf(-1);
    if (j < 0) j = a.push(-1, -1) - 2 + k;
    a[j] = i;
  });
  return { P, X };
}
const other = i => {
  for (const a of Object.values(lay().P)) {
    const k = a.indexOf(i);
    if (k >= 0) return a[k ^ 1];
  }
  return -1;
};
// Where each output is drawn. A subwoofer is in the boot unless its name says front; the boot takes four side by side. Who finds its place taken gets the nearest free one
function spots(P) {
  const at = {},
    c = C(),
    free = (x, y, d) => Object.values(at).every(([a, b]) => Math.hypot(a - x, b - y) >= d),
    front = i => /front/i.test(c.outs[i].name),
    boot = (P.sub || []).filter(i => i >= 0 && !front(i)),
    n = Math.min(4, boot.length),
    late = [];
  for (const [r] of KIND)
    (P[r] || []).forEach((i, k) => {
      if (i < 0) return;
      const b = r === 'sub' ? boot.indexOf(i) : -1,
        p = b >= 0 ? [130 + 48 * ((b % 4) - (n - 1) / 2), 456] : r === 'sub' ? POS.sub[0] : POS[r][k % 2];
      k > 1 && r !== 'sub' ? late.push([i, p]) : free(...p, 44) ? (at[i] = p) : late.push([i, p]);
    });
  for (const [i, [x, y]] of late) {
    let best = [x, y],
      m = Infinity;
    for (const d of [46, 42, 0]) {
      for (let v = 96; v <= 456; v += 4)
        for (let u = 54; u <= 206; u += 4) {
          const q = Math.hypot(u - x, v - y);
          if (q < m && free(u, v, d)) [best, m] = [[u, v], q];
        }
      if (m < Infinity) break;
    }
    at[i] = best;
  }
  return at;
}
function car() {
  const { P } = lay(),
    at = spots(P),
    c = C();
  return `<svg class="car" viewBox="0 0 260 520" role="group" aria-label="Speakers in the car"><path class="body" d="M130 12C84 12 54 22 44 52 36 78 34 112 33 152L31 384c0 50 5 86 21 104 20 18 48 22 78 22s58-4 78-22c16-18 21-54 21-104l-2-232c-1-40-3-74-11-100C206 22 176 12 130 12Z"/><path class="body" d="M34 170l-17 7c-3 2-3 12 0 13l16-3M226 170l17 7c3 2 3 12 0 13l-16-3"/><path class="cab" d="M60 126Q130 96 200 126L212 200 212 400Q206 428 192 436 130 446 68 436 54 428 48 400L48 200Z"/><path class="gl" d="M60 126Q130 96 200 126L192 172Q130 154 68 172Z"/><path class="gl" d="M68 436Q130 446 192 436L184 408Q130 414 76 408Z"/><g class="seat"><rect x="72" y="222" width="50" height="78" rx="14"/><rect x="138" y="222" width="50" height="78" rx="14"/><rect x="80" y="296" width="34" height="14" rx="7"/><rect x="146" y="296" width="34" height="14" rx="7"/><rect x="66" y="326" width="128" height="62" rx="16"/></g><circle class="whl" cx="97" cy="202" r="15"/>
${KIND.flatMap(([r, , s]) =>
  (P[r] || []).map(i => {
    if (i < 0) return '';
    const o = c.outs[i],
      [x, y] = at[i],
      q = o.on && (!so.size || so.has(i));
    return `<g class="spk ${q ? '' : 'mu'} ${S.tab === 'tune' && S.ch === i ? 'sel' : ''}" style="--c:${col(r)}" data-a="ch" data-i="${i}" role="button" tabindex="0" aria-label="${esc(o.name)}${o.on ? '' : ', muted'}"><circle class="glow" cx="${x}" cy="${y}" r="44" data-g="${700 + i}"/><circle class="hit" cx="${x}" cy="${y}" r="26"/><circle class="dot" cx="${x}" cy="${y}" r="20"/><text x="${x}" y="${y + 5}">${s}</text></g>`;
  }),
).join('')}</svg>`;
}
// What plays in the DSP now, whoever put it there
const warn = () => {
  const o = BR && !live() && !S.own[S.p] ? null : risky(C());
  return o ? `<p class="wrn" role="status"><strong>Check ${esc(o.name)}.</strong> ${why(o)} <button class="t" data-a="ch" data-i="${C().outs.indexOf(o)}">Show it</button></p>` : '';
};
// The needles. A dial goes by amplitude, as a real one: the loud end takes most of the arc. d is in dB, and 0 is the loudest the DSP takes
const deg = d => -37 + 69 * 10 ** (d / 40);
// Everything over the picture goes by the pixels of the photo it was cut from: AX, AY is the corner of amp.webp in them, 1112 x 712 its size
const AX = 24,
  AY = 236,
  spot = (x, y, w, h) => `left:${(((x - AX) / 1112) * 100).toFixed(2)}%;top:${(((y - AY) / 712) * 100).toFixed(2)}%;width:${((w / 1112) * 100).toFixed(2)}%;height:${((h / 712) * 100).toFixed(2)}%`;
const dial = k => {
  const i = S.vu[k],
    at = (d, r) => {
      const a = (deg(d) * Math.PI) / 180;
      return [r * Math.sin(a), -r * Math.cos(a)].map(x => x.toFixed(1));
    },
    arc = (a, b, r) => `M${at(a, r)}A${r} ${r} 0 0 1 ${at(b, r)}`,
    n = esc(C().ins[i].name);
  // The glass is 458 x 191 in the units of the drawing; the needle turns about a point well below it
  return `<button class="dial" style="${spot(k ? 663.5 : 168.5, 482, 332.5, 138.7)}" data-a="vuin" data-k="${k}" aria-label="Meter ${k ? 'right' : 'left'}: input ${i + 1}, ${n}. Change input"><svg viewBox="-229 -410 458 191" aria-hidden="true"><path class="ln" d="${arc(-60, -6, 340)}"/><path class="hot" d="${arc(-6, 0.4, 342)}"/>${[-40, -30, -20, -15, -10, -6, -3, 0]
    .map(d => {
      const [t, w] = at(d, 366);
      return `<path class="${d < -6 ? 'ln' : 'ln r'}" d="M${at(d, 340)}L${at(d, 353)}"/>${d === -15 || d === -30 ? '' : `<text class="${d < -6 ? '' : 'r'}" x="${t}" y="${+w + 5}">${d}</text>`}`;
    })
    .join('')}${[-35, -25, -22.5, -17.5, -12.5, -11.2, -9, -8, -7, -5, -4, -2, -1].map(d => `<path class="ln ${d < -6 ? 'th' : 'th r'}" d="M${at(d, 340)}L${at(d, 347)}"/>`).join('')}<text class="u" y="-303">dB</text><text class="who" y="-252">${i + 1}   ${n}</text></svg><svg class="nl" viewBox="-229 -410 458 191" aria-hidden="true"><g class="ndl" data-vu="${k}"><path class="sh" d="M5 0L3 -354"/><path d="M0 0V-358"/></g></svg><i class="dim"></i></button><i class="lamp" data-vl="${k}" style="${spot(k ? 618.5 : 533.5, 548.5, 12, 6)}"></i>`;
};
const pdeg = i => -60 + 40 * i; // where the left knob points for each preset
const V = {
  meters() {
    needles();
    const key = (x, y, w, h, a, on, t, l, c = '') => `<button class="key${c}" style="${spot(x - w / 2, y, w, h)}" ${a} aria-pressed="${on}" aria-label="${l}"><i></i>${t}</button>`,
      // The presets go around the knob on the left, whose mark points at the one in use
      pos = i => [277.3 + 80 * Math.sin((pdeg(i) * Math.PI) / 180), 842 - 80 * Math.cos((pdeg(i) * Math.PI) / 180) - 17],
      x = xtP();
    return `<div id="vu"><button class="ful" data-a="vufull" aria-pressed="${vuf}" aria-label="Only the amplifier on the screen"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${vuf ? 'M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5' : 'M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5'}"/></svg></button><div class="amp"><div class="ph">${dial(0)}${dial(1)}<div class="vv" id="vuv" style="${spot(503, 640, 160, 60)}"></div><i class="pw" style="${spot(579.5, 713, 7, 7)}"></i><div class="kn rk" id="vup" style="${spot(229.3, 794, 96, 96)};--a:${pdeg(S.p)}deg"><i></i></div><span class="cap" style="${spot(810.8, 744, 150, 18)}">Volume</span><div class="kn" id="vuk" style="${spot(810.8, 767, 150, 150)}"><svg viewBox="0 0 150 150" aria-hidden="true">${Array.from({ length: 31 }, (_, j) => `<path transform="rotate(${-135 + j * 9} 75 75)" d="M75 ${j % 5 ? 4 : 1}V8"/>`).join('')}</svg><i></i></div><input type="range" id="vol" min="-60" max="${S.cap}" step=".5" value="${S.vol}" aria-label="Volume"></div><div class="bt"><span class="cap" style="${spot(187, 724, 180, 18)}">Preset</span>${S.cfg.map((x, i) => key(...pos(i), 44, 34, `data-a="preset" data-i="${i}"`, i === S.p, i + 1, `Preset ${i + 1}, ${esc(x.name)}`, ' nb')).join('')}${x ? key(885.8, 655, 72, 52, `data-a="xtc"${S.dirac && !xtB ? '' : ' disabled'}`, x.on, 'XTC', 'Crosstalk cancelling') : ''}</div></div><p class="note">${live() ? 'The needles follow the inputs of the DSP, before the volume.' : 'Made-up movement: the DSP is not connected.'} Tap a dial to choose its input. The knobs are the preset and the volume: they change when you let go.</p></div>`;
  },
  listen() {
    const c = C();
    return `<div id="ls"><section class="ctl"><div class="big" id="bv"></div><div class="fad"><button data-a="vol" data-d="-1" aria-label="Volume down 1 dB">−</button>${rng('vol', S.vol, -60, S.cap, 'Volume')}<button data-a="vol" data-d="1" aria-label="Volume up 1 dB">+</button></div><p class="note">Stops at ${nf(S.cap)} dB, the limit you set.${live() || lost ? '' : ' <strong>This is a simulation: nothing is sent to the DSP, and the glow is made up.</strong>'}</p>${warn()}
<div class="row sp sub"><h2>Subwoofer</h2><strong id="sv"></strong></div><div class="fad s"><button data-a="sub" data-d="-1" aria-label="Subwoofer down 1 dB">−</button>${rng('sub', S.sub, -24, 12, 'Subwoofer level')}<button data-a="sub" data-d="1" aria-label="Subwoofer up 1 dB">+</button></div>
<div class="pre">${S.cfg.map((x, i) => `<button data-a="preset" data-i="${i}" aria-pressed="${i === S.p}"><b>${i + 1}</b>${esc(x.name)}</button>`).join('')}</div><div>${swt(S.dirac, 'Dirac Live', 'data-a="dirac"')}</div></section><section class="stage">${car()}<p class="note">Glow shows what each speaker is playing. Tap one to tune it.</p></section></div>`;
  },
  tune() {
    if (S.ch >= 0 && !fed(S.ch)) S.ch = -1;
    const { X } = lay(),
      c = C(),
      one = S.ch >= 0,
      hid = c.outs.filter((o, i) => !fed(i)).length;
    return `<div id="tn" class="${one ? 'one' : ''}"><aside class="stage"><button class="all" data-a="all12" aria-pressed="${!one}">All speakers</button>${car()}${X.length ? `<div class="ext"><span class="note">Not in the car map</span><div>${X.map(i => `<button data-a="ch" data-i="${i}" aria-pressed="${S.ch === i}">${esc(c.outs[i].name)}</button>`).join('')}</div></div>` : ''}${hid ? `<p class="note hid">${hid === 1 ? '1 output has' : hid + ' outputs have'} no source, so ${hid === 1 ? 'it is' : 'they are'} not shown. <button class="t" data-a="go" data-k="tab" data-v="signal">Connect in Signal</button></p>` : ''}</aside><section class="work">${one ? this.one() : this.whole()}</section></div>`;
  },
  whole() {
    const { P } = lay(),
      c = C(),
      T = S.tb === 'tim',
      b = (m, d, t, l) => `<button data-a="gmove" data-ids="${m}" data-f="${T ? 'delay' : 'gain'}" data-d="${d}" aria-label="${l}">${t}</button>`,
      mv = (m, l) => (m.length ? `<div class="num mv">${b(m, -1, '−', l + ' down')}${b(m, 1, '+', l + ' up')}</div>` : ''),
      L = k => ['tw', 'mid', 'wf'].flatMap(r => (P[r] || []).filter((i, j) => i >= 0 && j % 2 === k));
    const cell = i => {
      if (i < 0) return '<div class="cell"></div>';
      const o = c.outs[i],
        p = 'outs.' + i;
      return `<div class="cell ${o.on ? '' : 'mu'} ${o.role === 'sub' || P[o.role].length > 2 ? 'sb2' : ''}"><div><button class="nm" data-a="ch" data-i="${i}">${esc(o.name)}</button>${T ? (S.dist ? `<div class="num one"><span><input id="d${i}" type="number" inputmode="decimal" data-p="${p}.dist" min="0" max="1000" value="${o.dist || 0}" aria-label="Distance to ${esc(o.name)}"><small>cm</small></span></div>` : S.unit === 'cm' ? stp(p + '.delay', o.name + ' delay', 1, 'cm', 1, 34.3 / 48) : stp(p + '.delay', o.name + ' delay', 1, 'ms', 2, 1 / 48)) : stp(p + '.gain', o.name + ' level', 0.5, 'dB')}${T ? `<button class="k" data-a="tog" data-k="${p}.inv" aria-pressed="${o.inv}" aria-label="Invert ${esc(o.name)}">Ø</button>` : `<button class="k m" data-a="tog" data-k="${p}.on" aria-pressed="${!o.on}" aria-label="Mute ${esc(o.name)}">M</button><button class="k" data-a="solo" data-i="${i}" aria-pressed="${so.has(i)}" aria-label="Solo ${esc(o.name)}">S</button>`}</div></div>`;
    };
    return `<div class="row sp"><h1>All speakers<small class="pn">Preset ${S.p + 1}, ${esc(c.name)}</small></h1><div class="row opt">${flag('sum', 'Sum')}${flag('ph', 'Phase')}${flag('mko', 'Markers')}${pick(
      'side',
      [
        ['L', 'Left'],
        ['R', 'Right'],
        ['A', 'Both'],
      ],
      'Side shown',
    )}</div></div>${warn()}<svg class="ch" id="cc" role="img" aria-label="Filter curves of every speaker"></svg>${S.ph ? '<h3>Phase, degrees</h3><svg class="ch lo" id="cp" role="img" aria-label="Phase curves"></svg>' : ''}${S.mko ? `<div class="row"><span class="note">Tap the graph to add or remove a marker.</span>${S.mk.length ? '<button class="t" data-a="mclr">Clear markers</button>' : ''}</div>` : ''}<div class="scx"><table id="mkv"></table></div>
<div class="row sp bar">${tabs('tb', [
      ['lev', 'Levels'],
      ['tim', 'Timing'],
    ])}<div class="row">${
      T
        ? S.dist
          ? '<button class="b" data-a="calc">Work out delays</button><button class="t" data-a="flag" data-k="dist">Cancel</button>'
          : `${pick(
              'dst',
              [
                [1, 'Fine'],
                [5, 'Coarse'],
              ],
              'Step size',
            )}${pick(
              'unit',
              [
                ['ms', 'ms'],
                ['cm', 'cm'],
              ],
              'Unit',
            )}<button class="t" data-a="flag" data-k="dist">Use distances</button>`
        : swt(nq.size, 'Listen without EQ', 'data-a="nqall"')
    }</div></div>
${T && S.dist ? '<p class="note">Measure from each speaker to the point between your ears. The farthest gets no delay. Leave 0 to keep a speaker as it is.</p>' : ''}
<div class="tbl"><div class="tr hd"><span></span><div>${T && !S.dist ? `<b>Left side</b>${mv(L(0), 'Left side')}` : '<b>Left</b>'}</div><div>${T && !S.dist ? `<b>Right side</b>${mv(L(1), 'Right side')}` : '<b>Right</b>'}</div><span>${S.dist && T ? '' : 'Together'}</span></div>${KIND.filter(
      ([r]) => P[r],
    )
      .flatMap(([r, n]) =>
        // One row for each pair. The buttons of the first row move all of that type
        P[r].flatMap((i, k) => {
          if (k % 2) return [];
          const q = [i, P[r][k + 1]],
            u = q.filter(j => j >= 0);
          return `<div class="tr${k ? ' nx' : ''}" style="--c:${col(r)}"><h3>${k ? '' : n + xsum(u[0])}</h3>${r === 'sub' && u.length < 2 ? cell(u[0]).replace('class="cell', 'class="cell mid1') : cell(q[0]) + cell(q[1])}<div class="tg">${
            k || (S.dist && T)
              ? ''
              : mv(
                  P[r].filter(j => j >= 0),
                  n,
                )
          }</div></div>`;
        }),
      )
      .join('')}</div><p class="note">The curves are worked out from the filters, not measured. ${T ? '' : 'M mutes, S solos.'}</p>`;
  },
  one() {
    const i = S.ch,
      o = C().outs[i],
      p = 'outs.' + i,
      m = other(i),
      mn = m >= 0 ? esc(C().outs[m].name) : '',
      L = S.sect === 'eq' ? 'lq' : S.sect === 'xo' ? 'lx' : '',
      l = L ? o[L] : -1,
      t = l >= 0 ? l : m;
    return `<button class="back" data-a="all12">All speakers</button><div class="row sp hdr" style="--c:${col(o.role)}"><div class="row"><input class="ttl" id="${pid(p + '.name')}" maxlength="8" data-p="${p}.name" data-t="string" value="${esc(o.name)}" style="width:${(o.name.length + 1) * 0.6}em" aria-label="Speaker name" autocomplete="off" spellcheck="false"><select class="rs" id="${pid(p + '.role')}" data-p="${p}.role" data-t="string" aria-label="Speaker type">${roles(o)}</select><span class="note">Output ${i + 1}</span>${m >= 0 ? `<button class="t" data-a="ch" data-i="${m}">Go to ${mn}</button>` : ''}</div><div class="row"><button class="b" data-a="solo" aria-pressed="${so.has(i)}">Solo</button><button class="b red" data-a="tog" data-k="${p}.on" aria-pressed="${!o.on}">${o.on ? 'Mute' : 'Muted'}</button></div></div>
<svg class="ch" id="ec" role="img" aria-label="Filter curve. Drag the points to change it."></svg>${(() => {
      const m = inS(C(), i);
      return m && m.b.length
        ? `<p class="note inn">The grey dashed line is the ${m.j < 8 ? 'high-pass of ' + esc(C().ins[m.j].name) : 'low-pass of ' + esc(C().ins[m.j % 8].name) + ' on its way to the bass sum'}, which feeds this speaker. <button class="t" data-a="node" data-k="i" data-i="${m.j % 8}" data-go="1">Change it in Signal</button></p>`
        : '';
    })()}${this.meaN(i)}<div class="scx"><table id="mkv"></table></div>
<div class="row sp bar">${tabs('sect', [['xo', 'Crossover'], ['eq', 'EQ'], ['lev', 'Level and time'], ...(S.comp ? [['comp', 'Compressor']] : [])])}<div class="row">${S.sect === 'eq' ? swt(nq.has(i), 'Listen without EQ', 'data-a="nq"') : ''}${L && t >= 0 ? swt(l >= 0, 'Same as ' + esc(C().outs[t].name), `data-a="pair" data-k="${p}.${L}" data-v="${l >= 0 ? -1 : t}"`) : ''}</div></div>${this['e_' + S.sect](o, p, i)}`;
  },
  dirac() {
    const M = meaP(),
      F = dflP(),
      s = dses[S.p],
      L = live() && dev,
      D = useD().filter(d => M?.c[d] || F?.v[d]),
      who = d =>
        C()
          .mx[d].map((x, j) => (x.on ? C().outs[j].name : ''))
          .filter(Boolean)
          .join(' + '),
      ln = (w, d) => `<svg viewBox="0 0 44 10" aria-hidden="true"><path d="M1 5H43" stroke-width="${w}"${d ? ' stroke-dasharray="6 5"' : ''}/></svg>`;
    const st = dm
      ? { start: fw ? 'Dirac Live opens when the computer connects.' : 'Dirac Live opens on the computer in a moment.', on: 'Measure and export in Dirac Live, on the computer. When you finish, close it or press Stop, and the new filter is read from the DSP.' }[dm] || 'Dirac Live is stopping.'
      : !L
        ? 'Connect the DSP to see the filter of this preset.'
        : !dsN[S.p]
          ? 'Reading.'
          : !s
            ? 'This preset has no Dirac filter.'
            : dfP >= 0
              ? `Reading the filter, <span id="dpr">${dfP}%</span>`
              : dfE
                ? esc(dfE)
                : s.odd
                  ? 'This preset has a Dirac filter saved in a way this app does not know.'
                  : 'Last Dirac session: ' + sesT(s) + (s.d ? '. ' + esc(s.d) : '') + '.';
    const miss =
      !M && (s || !L)
        ? `<div class="mis"><p>${F ? 'Only the filter is drawn. ' : ''}What the microphone measured is not in the DSP. It is in the Dirac Live project, on the computer where you ran Dirac${L && prT ? ', and none was found for this preset' : ''}.</p>${lost ? '' : '<label class="b" for="fd">Open the Dirac project<input type="file" id="fd" accept=".liveproject"></label>'}</div>`
        : '';
    return `<div class="row sp"><h1>Dirac</h1>${swt(S.dirac, 'Dirac Live', 'data-a="dirac"')}</div><p class="note">${st}</p>${dmE ? `<p class="wrn" role="status">${esc(dmE)}</p>` : ''}${L && !ro ? '<div class="row"><button class="b" data-a="md">Measure with Dirac Live</button></div>' : ''}${miss}
${D.length ? `<div class="leg">${M ? `<span>${ln(1.5)}Measured</span>` : ''}${F ? `<span>${ln(2, 1)}Dirac filter</span>` : ''}${M && F ? `<span>${ln(4)}Expected result</span>` : ''}</div><div class="dgr">${D.map(d => `<section style="--c:${dcol(d)}"><div class="row sp"><h2>${esc(who(d))}</h2><span class="note">Dirac ${d + 1}</span></div><svg class="ch" id="dc${d}" role="img" aria-label="${esc(who(d))}: ${[M?.c[d] ? 'measured' : '', F?.v[d] ? 'Dirac filter' : '', M?.c[d] && F?.v[d] ? 'expected result' : ''].filter(Boolean).join(', ')}"></svg>${F?.g[d] != null ? `<p class="note">Level ${F.g[d] > 0 ? '+' : ''}${nf(F.g[d])} dB and delay ${nf(F.d[d] / 48, 2)} ms, set by the calibration.</p>` : ''}</section>`).join('')}</div>` : ''}
${M ? `<p class="note">${oldM() ? '<strong>The filter in the DSP is newer than this measurement.</strong> If you only redid the filter, all is well. If you measured again, open the project again. ' : ''}Measured with the filters the DSP had that day: ${meaT(M)} If you change crossovers or EQ, measure again. The expected result is the measurement plus the filter, worked out here.${S.dirac ? '' : ' Dirac is off now, so what you hear is the measured line.'}</p><div class="row"><label class="t" for="fd">Open another project<input type="file" id="fd" accept=".liveproject"></label><button class="t" data-a="nomea">Remove the measurement</button></div>` : ''}`;
  },
  meaN(i) {
    const m = mea(C(), i);
    if (!m) return '';
    const w = C()
      .mx[m.d].map((x, j) => (x.on && j !== i ? C().outs[j].name : ''))
      .filter(Boolean);
    return `<p class="note inn">${S.mon ? `The thin line is what the microphone measured for Dirac ${m.d + 1}${w.length ? ', which also feeds ' + esc(w.join(' and ')) : ''}. It has in it the filters the DSP had that day.` : 'There is a measurement of this speaker.'} <button class="t" data-a="flag" data-k="mon" aria-pressed="${!!S.mon}">${S.mon ? 'Hide it' : 'Show it'}</button></p>`;
  },
  more(h) {
    return `<button class="t more" data-a="flag" data-k="more" aria-expanded="${S.more}">${S.more ? 'Fewer options' : 'More options'}</button>${S.more ? `<div class="mor">${h}<div class="f"><span class="lb">On the graph</span>${flag('mko', 'Markers')}${S.mko && S.mk.length ? '<button class="t" data-a="mclr">Clear markers</button>' : ''}</div></div>` : ''}`;
  },
  e_xo(o, p) {
    return `<div class="two">${xf(p + '.hp', 'High-pass')}${xf(p + '.lp', 'Low-pass')}</div>${this.more(`${others('cpx', 'Copy this crossover once to', 'xo')}${lk(p + '.lx', 'Same crossover as', C().outs)}${bqb(p + '.hp', xo(o.hp, true, 4), 4, 'bq', 'High-pass')}${bqb(p + '.lp', xo(o.lp, false, 4), 4, 'bq2', 'Low-pass')}`)}`;
  },
  e_eq(o, p) {
    const b = S.band,
      x = o.peq[b],
      k = p + '.peq.' + b,
      ok = used(o, b) || nbs.has(b);
    return `<div class="bnd" style="--c:${col(o.role)}">${o.peq
      .map((y, j) => [y, j])
      .filter(([y, j]) => used(o, j) || nbs.has(j))
      .sort((x, y) => x[0].f - y[0].f)
      .map(
        ([y, j]) =>
          `<button data-a="band" data-i="${j}" aria-pressed="${j === b}" class="${y.by ? 'by' : ''}"><b>${y.raw ? 'Custom' : hs(y.f)}</b>${y.raw ? '' : y.t === 'APF' ? 'all-pass' : (y.g > 0 ? '+' : '') + nf(y.g)}</button>`,
      )
      .join(
        '',
      )}${o.peq.some((y, j) => !used(o, j) && !nbs.has(j)) ? '<button class="add" data-a="addb">Add a band</button>' : ''}</div>${ok ? `<div class="flds">${num(k + '.f', 'Frequency', 1, 'Hz')}${num(k + '.g', 'Gain', 0.5, 'dB')}${num(k + '.q', 'Q', 0.1, '', 2)}${sel(k + '.t', 'Shape', PT)}</div><div class="row">${tog(k + '.by', 'Band on', 1)}<button class="t" data-a="bzero">Remove band</button></div>` : `<p class="note">${o.peq.some((y, j) => used(o, j)) ? 'Tap a band to change it.' : 'This speaker has no EQ. Add a band, then drag its point on the graph.'}</p>`}${this.more(`${others('cpq', 'Copy this EQ once to', 'peq')}${lk(p + '.lq', 'Same EQ as', C().outs)}<div class="f"><label for="rw">Filters exported from REW</label><textarea id="rw" placeholder="Filter 1: ON PK Fc 63.0 Hz Gain -5.0 dB Q 4.00" spellcheck="false"></textarea><button class="b" data-a="rew">Replace EQ with these</button></div>${ok ? bqb(k, [peq(x)], 1) : ''}<div class="f"><span class="lb">Start again</span><button class="b" data-a="flat">Remove all bands</button></div>`)}`;
  },
  e_lev(o, p) {
    return `<div class="flds">${num(p + '.gain', 'Level', 0.5, 'dB')}${S.unit === 'cm' ? num(p + '.delay', 'Delay as distance', 1, 'cm', 1, 34.3 / 48) : num(p + '.delay', 'Delay', 1, 'ms', 2, 1 / 48)}${sel(p + '.role', 'Speaker type', ROLES)}</div><div class="row">${tog(p + '.inv', 'Inverted polarity')}<span class="note">${S.unit === 'cm' ? nf(o.delay / 48, 2) + ' ms' : nf((o.delay / 48) * 34.3) + ' cm of air'}</span><button class="t" data-a="unit">Show in ${S.unit === 'cm' ? 'ms' : 'cm'}</button></div>`;
  },
  e_comp(o, p) {
    return `${tog(p + '.comp.on', 'Compressor')}<div class="flds">${num(p + '.comp.th', 'Threshold', 1, 'dB')}${num(p + '.comp.ratio', 'Ratio, x to 1', 0.5)}${num(p + '.comp.knee', 'Knee', 1, 'dB')}${num(p + '.comp.at', 'Attack', 5, 'ms', 0)}${num(p + '.comp.rt', 'Release', 10, 'ms', 0)}${num(p + '.comp.mk', 'Make-up gain', 0.5, 'dB')}</div><p>Meter: <strong id="cmv">${live() ? '–' : 'needs the DSP'}</strong></p><p class="note">Experimental: the official plugin hides it. To test, play steady pink noise, set threshold to −60 and ratio to 10, then turn it on. If the level does not drop, the DSP ignores it.</p>`;
  },
  signal() {
    const c = C(),
      A = S.unu,
      U = [
        c.ins.map((x, i) => x.on || c.rt[i].some(y => y.on)),
        c.mx.map((r, d) => r.some(y => y.on) || c.rt.some(q => q[d].on)),
        c.outs.map((o, i) => c.mx.some(r => r[i].on)),
      ],
      n = (k, i, t, m, cl = '') =>
        `<button id="w-${k}${i}" data-a="node" data-k="${k}" data-i="${i}" aria-pressed="${S.nd[0] === k && S.nd[1] === i}" style="--c:${cl || 'var(--dim)'}">${esc(t)}<i class="mt">${m ? `<b data-m="${m}"></b>` : ''}</i></button>`;
    return `<div class="row sp"><h1>Signal</h1><div class="row">${flag('unu', 'Show unused')}${swt(S.dirac, 'Dirac Live', 'data-a="dirac"')}</div></div><div id="sg"><div class="wire"><svg id="wr" aria-hidden="true"></svg><div>${
      [
        ['Analog in', 0, 6, ''],
        ['Digital in', 6, 8, ['TOSLINK', 'SPDIF'][S.src] || ''],
      ]
        .map(([t, a, b, e]) => {
          const h = c.ins
            .slice(a, b)
            .map((x, k) => (A || U[0][a + k] ? n('i', a + k, x.name, 680 + a + k) : ''))
            .join('');
          return h ? `<h3>${t}${e ? ` <small>${e}</small>` : ''}</h3>${h}` : '';
        })
        .join('') || '<h3>Inputs</h3>'
    }</div><div class="bs"><h3>Bass</h3>${n('i', 8, 'Bass sum', 0, 'var(--sub)')}</div><div><h3>Dirac</h3>${c.mx.map((r, d) => (A || U[1][d] ? n('d', d, 'Dirac ' + (d + 1), 1968 + d, dcol(d)) : '')).join('')}</div><div><h3>Speakers</h3>${c.outs.map((o, i) => (A || U[2][i] ? n('o', i, o.name, 700 + i, col(o.role)) : '')).join('')}</div></div><section class="insp" id="insp">${this['n_' + S.nd[0]](S.nd[1])}</section></div>`;
  },
  wrow(p, t) {
    const x = get(C(), p);
    return `<div class="wr"><span>${esc(t)}</span>${stp(p + '.gain', t + ' gain', 0.5, 'dB')}<button class="k" data-a="tog" data-k="${p}.inv" aria-pressed="${x.inv}" aria-label="Invert ${esc(t)}">Ø</button><button class="k" data-a="tog" data-k="${p}.on" aria-label="Disconnect ${esc(t)}">×</button></div>`;
  },
  wset(h, L, id) {
    const on = L.filter(([p]) => get(C(), p).on),
      off = L.filter(([p]) => !get(C(), p).on);
    return `<h3>${h}</h3>${on.map(([p, t]) => this.wrow(p, t)).join('') || '<p class="note">Nothing connected.</p>'}${off.length ? `<select id="${id}" data-add="1" aria-label="${h}: connect"><option value="">Connect…</option>${off.map(([p, t]) => `<option value="${p}">${esc(t)}</option>`).join('')}</select>` : ''}`;
  },
  n_i(i) {
    const c = C();
    if (i === 8)
      return `<h2>Bass sum</h2><p class="note">Adds the inputs below into one bass signal.</p>${c.ins.map((s, j) => (s.on ? `<div class="wr"><span>${esc(s.name)}</span>${stp(`ins.${j}.gain`, s.name + ' to bass', 0.5, 'dB')}<button class="k" data-a="tog" data-k="ins.${j}.on" aria-label="Disconnect ${esc(s.name)}">×</button></div>` : '')).join('') || '<p class="note">Nothing connected.</p>'}<select data-add="1" id="abs" aria-label="Connect an input"><option value="">Connect…</option>${c.ins.map((s, j) => (s.on ? '' : `<option value="ins.${j}">${esc(s.name)}</option>`)).join('')}</select>${this.wset(
        'Goes to',
        c.rt[8].map((x, d) => [`rt.8.${d}`, 'Dirac ' + (d + 1)]),
        'a8',
      )}`;
    const s = c.ins[i],
      p = 'ins.' + i,
      q = i ^ 1,
      qn = esc(c.ins[q].name);
    return `<h2>${esc(s.name)}</h2><p class="note">${i < 6 ? 'Analog' : 'Digital'} input ${i + 1}</p>${i > 5 ? `<div class="f"><span class="lb">Inputs 7 and 8 come from</span><div class="pick">${['TOSLINK', 'SPDIF'].map((t, k) => `<button data-a="src" data-i="${k}" aria-pressed="${S.src === k}">${t}</button>`).join('')}</div></div>` : ''}<div class="flds">${txt(p + '.name', 'Name')}${txt(p + '.dn', 'Name after the filter')}</div>${this.wset(
      'Goes to',
      c.rt[i].map((x, d) => [`rt.${i}.${d}`, 'Dirac ' + (d + 1)]),
      'ai',
    )}<svg class="ch lo" id="ic" role="img" aria-label="Input filters"></svg>${xf(p + '.hp', 'High-pass to the speakers', swt(s.lh >= 0, 'Same as ' + (s.lh >= 0 ? esc(c.ins[s.lh].name) : qn), `data-a="pair" data-k="${p}.lh" data-v="${s.lh >= 0 ? -1 : q}"`))}<div class="col">${tog(p + '.on', 'Send to the bass sum')}</div>${s.on ? `${num(p + '.gain', 'Level into the bass sum', 0.5, 'dB')}${xf(p + '.lp', 'Low-pass to the bass sum', swt(s.ll >= 0, 'Same as ' + (s.ll >= 0 ? esc(c.ins[s.ll].name) : qn), `data-a="pair" data-k="${p}.ll" data-v="${s.ll >= 0 ? -1 : q}"`))}` : ''}`;
  },
  n_d(d) {
    const c = C();
    return `<h2>Dirac ${d + 1}</h2><p class="note">${dflP()?.g[d] != null ? `The calibration set this channel to ${nf(dflP().g[d])} dB and ${nf(dflP().d[d] / 48, 2)} ms. They stay even with Dirac off.` : 'The gain and delay that the calibration adds stay even with Dirac off.'} <button class="t" data-a="seed" data-i="${d}">What Dirac measured and applied</button></p>${this.wset(
      'Comes from',
      c.rt.map((r, i) => [`rt.${i}.${d}`, inName(i)]),
      'af',
    )}${this.wset(
      'Goes to',
      c.outs.map((o, i) => [`mx.${d}.${i}`, o.name]),
      'at',
    )}`;
  },
  n_o(i) {
    const o = C().outs[i];
    return `<h2>${esc(o.name)}</h2><p class="note">Output ${i + 1}, ${ROLES[o.role].toLowerCase()}${o.on ? '' : ', muted'}</p>${this.wset(
      'Comes from',
      C().mx.map((r, d) => [`mx.${d}.${i}`, 'Dirac ' + (d + 1)]),
      'ao',
    )}<button class="b" data-a="ch" data-i="${i}">Tune this speaker</button>`;
  },
  setup() {
    const c = C(),
      h = S.hw,
      sec = (t, n, b) => `<section class="sec"><div><h2>${t}</h2><p class="note">${n}</p></div><div class="sb">${b}</div></section>`,
      nf2 = (id, l, v, u, a = '') =>
        `<div class="f"><label for="${id}">${l}</label><div class="num one"><span><input id="${id}" type="number" inputmode="decimal" value="${v}" ${a}><small>${u}</small></span></div></div>`;
    return `<h1>Setup</h1>
${sec('Connection', live() ? (dev ? 'Connected. This preset was read from the DSP, and changes reach it as you make them.' : gl ? 'Connected, but the preset could not be read from the DSP. The app keeps trying. To replace what the DSP has, send this preset.' : 'Reading the preset from the DSP.') : asleep ? 'Paused, to leave the DSP free. Press Reconnect to change anything.' : lost ? 'The DSP is not there. Nothing can be changed until it is back, and the app keeps trying.' : 'Not connected. Everything works as a simulation.', `<div class="row">${BR ? '' : `<input id="host" value="${esc(S.host)}" placeholder="minidsp.local" autocapitalize="off" spellcheck="false" aria-label="ESP32 address">`}${BR && !live() && !asleep ? '' : `<button class="b pri" data-a="conn">${live() ? (BR ? 'Pause' : 'Disconnect') : asleep ? 'Reconnect' : lost ? 'Stop trying' : 'Connect'}</button>`}${live() && gl && !dev ? `<button class="b" data-a="all">Send preset ${S.p + 1} to the DSP</button>` : ''}</div>${h.fw ? `<p class="note">Firmware ${h.fw}, DSP version ${h.dsp}</p>` : ''}`)}
${tunV(sec)}
${fwV(sec)}
${sec(
  'Preset ' + (S.p + 1),
  'Files are the ones the official plugin opens and saves.',
  `${txt('name', 'Name', 24)}<div class="row"><label class="b" for="fx">Open .xml<input type="file" id="fx" accept=".xml,text/xml"></label><button class="b" data-a="xml">Save .xml</button><button class="b" data-a="copyx">Copy .xml</button></div><div class="f"><span class="lb">Copy it over preset</span><div class="row">${[
    0, 1, 2, 3,
  ]
    .filter(i => i !== S.p)
    .map(i => `<button class="b" data-a="cp" data-i="${i}">${i + 1}, ${esc(S.cfg[i].name)}</button>`)
    .join(
      '',
    )}</div></div><div class="row"><button class="b" data-a="rst">Factory default, muted</button></div>`,
)}
${sec(
  'Speakers',
  'What is connected to each output in this preset. The type sets the colour and the place in the car, and a tweeter gets its high-pass protected. The DSP does not keep names or types: the app does, and shares them with the other pages.',
  `<div class="spk">${c.outs
    .map(
      (o, i) =>
        `<div style="--c:${col(o.role)}"><span class="note"><i></i>Output ${i + 1}</span><input id="s${pid('outs.' + i + '.name')}" maxlength="8" data-p="outs.${i}.name" data-t="string" value="${esc(o.name)}" aria-label="Name of output ${i + 1}" autocomplete="off" spellcheck="false"><select id="s${pid('outs.' + i + '.role')}" data-p="outs.${i}.role" data-t="string" aria-label="Type of output ${i + 1}">${roles(o)}</select></div>`,
    )
    .join('')}</div>`,
)}
${sec('Saving', 'A change is heard at once. It is written to the memory of the DSP when nothing has changed for this long, so that dragging a point does not write there dozens of times. With 0, every change is written at once, as the official plugin does. Until it is written, a change is lost if the DSP loses power.', `<div class="flds">${nf2('hold', 'Save after', S.hold, 's')}</div><div class="row" id="svr" ${uns ? '' : 'hidden'}><span class="note">There are changes not saved yet.</span><button class="b" data-a="savenow">Save now</button></div>`)}
${sec('Pause', 'A page that nobody touches for this long lets go of the DSP and only shows. Reconnect brings it back. With 0 it never does. A page that is out of sight, or on a locked phone, always lets go after about 30 seconds. A solo, or listening without EQ, keeps the page connected.', `<div class="flds">${nf2('nap', 'Pause after', S.nap, 's')}</div>`)}
${sec('Limits', 'The app does not go past these. They are the same on every page.', `<div class="flds">${nf2('cap', 'Loudest volume', S.cap, 'dB')}${nf2('guard', 'Lowest tweeter high-pass', S.guard, 'Hz')}</div>`)}
${sec(
  'Subwoofer control',
  'Which outputs the subwoofer level moves, and what the knob in the car does.',
  `<div class="chs">${c.outs.map((o, i) => `<button data-a="subch" data-i="${i}" aria-pressed="${!!((h.sub >> i) & 1)}">${esc(o.name)}</button>`).join('')}</div><div class="f"><span class="lb">The knob changes</span><div class="pick">${[
    ['', 'Volume'],
    ['1', 'Subwoofer level'],
  ]
    .map(([v, t]) => `<button data-a="knob" data-v="${v}" aria-pressed="${h.knob === !!v}">${t}</button>`)
    .join('')}</div></div>`,
)}
${sec('Power', 'Needs the REMOTE MODE switch in position 2.', `<div class="flds">${nf2('h-rem', 'Amplifiers on after', h.rem, 's', 'data-h="rem" min="4" step=".1"')}${nf2('h-off', 'DSP off after', h.off, 's', 'data-h="off" min="0" step=".1"')}</div>`)}
${sec(
  'Infrared remote',
  live() ? 'Choose a function, then press the button on your remote, pointed at the knob.' : 'Connect the DSP to teach it a remote.',
  `<div class="row">${[
    ['Mute', 1],
    ['Volume up', 2],
    ['Volume down', 3],
    ['TOSLINK', 4],
    ['SPDIF', 5],
    ['Preset 1', 7],
    ['Preset 2', 8],
    ['Preset 3', 9],
    ['Preset 4', 10],
    ['Dirac', 12],
  ]
    .map(([t, n]) => `<button class="b" data-a="learn" data-i="${n}" ${live() ? '' : 'disabled'}>${t}</button>`)
    .join('')}</div>`,
)}
${sec('Compressors', 'Not in the official plugin, so we do not know if the DSP applies them. Hiding them turns them all off.', swt(S.comp, 'Show compressors', 'data-a="comp"'))}`;
  },
};
// Dirac sessions read from the DSP, and the measurement of the Dirac channel that feeds a speaker, moved so that its middle level (the median) is 0 dB where the speaker plays: inside its crossover and no more than 15 dB under its peak
const day = t => new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }),
  sesT = s => (s.odd ? 'Has a Dirac filter, saved in a way this app does not know' : esc(s.n || 'No name') + (s.t ? ', ' + day(s.t) : '')),
  meaT = m => `${esc(m.n || 'Dirac project')}${m.s ? ', ' + day(m.s) : ''}, ${m.p} position${m.p > 1 ? 's' : ''}.`;
function mea(c, n) {
  const E = meaP();
  if (!E) return null;
  const d = c.mx
    .map((r, k) => [k, r[n]])
    .filter(([k, x]) => x.on && E.c[k])
    .sort((a, b) => b[1].gain - a[1].gain)[0]?.[0];
  if (d === undefined) return null;
  const V = E.c[d],
    B = [...inB(c, n), ...outC(c.outs[n], false)],
    w = MF.map(f => mag(B, f)),
    mw = Math.max(...w);
  let O = V.map((v, i) => [v, w[i]])
    .filter(x => x[1] > mw / 4)
    .sort((a, b) => a[0] - b[0]);
  const pk = O[O.length - 1][0];
  O = O.filter(x => x[0] > pk - 150);
  let h = O.reduce((s, x) => s + x[1], 0) / 2,
    z = 0;
  for (const [v, q] of O) {
    z = v;
    if ((h -= q) <= 0) break;
  }
  return { d, f: f => (lerpF(V, f) - z) / 10 };
}
// Bands added on this screen that are still at 0 dB: shown until the speaker on screen changes
const nbs = new Set();
const used = (o, j) => {
    const p = o.peq[j];
    return !!p && (!!p.g || !!p.raw || p.t === 'APF');
  },
  dcol = d => {
    const i = C().mx[d].findIndex(x => x.on);
    return i < 0 ? 'var(--dim)' : col(C().outs[i].role);
  };
// The knob of Meters: where the finger has it or, let go, where the volume is going. The DSP takes a moment to get there
function knob() {
  if (!$('#vuk')) return;
  const v = kn ? kn.v : S.vol;
  $('#vuv').textContent = kn?.go ? nf(Math.round(v * 2) / 2) + ' dB' : blind() || S.mute ? $('#hv').textContent : nf(v) + ' dB';
  $('#vuk').style.setProperty('--a', (blind() ? -135 : -135 + 270 * clamp((v + 60) / 60, 0, 1)).toFixed(1) + 'deg');
}
// The knob in the car goes lower than the bars here. Then the bar starts at where it is, so that touching it, or "−", never makes it louder
const low = (r, v, a) => (r.min = Math.min(a, v));
// Runs several times a second while connected: it must not touch a list that has not changed, because that closes it if it is open
function head() {
  const sv = $('#svr');
  if (sv) sv.hidden = !uns;
  const v = cur;
  $('#app').dataset.tab = S.tab;
  $('#hv').textContent = blind() ? '–' : S.mute ? 'Muted' : nf(v) + ' dB';
  $('#hm').setAttribute('aria-pressed', S.mute);
  $('#hm').textContent = S.mute ? 'Muted' : 'Mute';
  const st = $('#st');
  st.textContent = dm
    ? 'Dirac Live'
    : live()
      ? dev
        ? ro
          ? 'Read only'
          : uns
            ? 'Live, not saved'
            : 'Live'
        : gl
          ? 'Go live'
          : 'Reading'
      : asleep
        ? 'Paused'
        : lost
          ? { car: 'Car offline', dsp: 'DSP offline' }[away] || (ws ? 'Connecting' : ON ? 'Offline' : 'DSP offline')
          : 'Simulation';
  st.className = dm ? 'wn' : live() ? (dev && !ro ? 'ok' : 'wn') : lost && !asleep ? 'no' : '';
  const ls = [so.size ? 'Solo ' + [...so].map(i => C().outs[i].name).join(', ') : '', nq.size ? 'No EQ' : ''].filter(Boolean).join(', ');
  $('#lst').textContent = ls ? ls + ' ×' : '';
  $('#lst').hidden = !ls;
  // While nothing can be changed: say why, and grey out what does not answer. A bench that only reads says so at the top, and everything can be seen
  {
    const e = $('#wait'),
      w = dm
        ? { start: fw ? `Waiting for the computer. In the dirac folder, run: ./dirac.sh ${fw.ip} open` : 'Starting Dirac Live on the computer.', on: 'Dirac Live is using the DSP. This page only shows.' }[dm] || 'Stopping, as soon as Dirac Live is not writing.'
        : asleep
          ? 'Paused, to leave the DSP free. What you see is from before.'
          : lost && BR && !S.own[S.p]
            ? 'Waiting for the DSP. Its presets show here when it answers.'
            : waking && lost && !away
              ? 'Connecting again.'
              : live() && !dev && !gl
                ? `Reading preset ${S.p + 1} from the DSP.`
                : '';
    e.hidden = !w;
    if (e.firstChild.textContent !== w) e.firstChild.textContent = w;
    e.lastChild.hidden = dm ? dm === 'end' : !asleep;
    e.lastChild.textContent = dm ? 'Stop' : 'Reconnect';
    e.lastChild.dataset.a = dm ? 'mdoff' : 'wake';
    $('#app').classList.toggle('held', !!w);
    $('#ps').disabled = !!w || (lost && !asleep);
  }
  {
    const h = S.cfg.map((x, i) => `<option value="${i}"${i === S.p ? ' selected' : ''}>${i + 1}  ${esc(x.name)}</option>`).join(''),
      e = $('#ps');
    if (e._h !== h) {
      e._h = h;
      e.innerHTML = h;
    }
  }
  $('#bu').disabled = !U.length;
  $('#br').disabled = !R.length;
  $('#app').classList.toggle('full', vuf && S.tab === 'meters');
  if ($('#vuv')) {
    knob();
    low($('#vol'), S.vol, -60);
    $('#vol').value = S.vol;
    $('#vu').classList.toggle('dark', S.mute || (lost && !live()));
  }
  const b = $('#bv');
  if (b) {
    b.innerHTML = blind() ? '–' : S.mute ? 'Muted' : nf(v) + '<small>dB</small>';
    b.className = 'big' + (S.mute ? ' off' : '');
    const r = $('#vol'),
      a = low(r, S.vol, -60);
    if (bar?.id !== 'vol') r.value = S.vol;
    r.style.setProperty('--p', clamp(((S.vol - a) / (S.cap - a)) * 100, 0, 100) + '%');
    $('#sv').textContent = blind() ? '–' : (S.sub > 0 ? '+' : '') + nf(S.sub) + ' dB';
    const s = $('#sub'),
      z = low(s, S.sub, -24);
    if (bar?.id !== 'sub') s.value = S.sub;
    s.style.setProperty('--p', clamp(((S.sub - z) / (12 - z)) * 100, 0, 100) + '%');
  }
}
// The back button of the browser goes back one screen of the app, and only then leaves it. On Tune, one speaker is a screen of its own
const place = () => [S.tab, S.tab === 'tune' && S.ch >= 0 ? S.ch : -1];
function trail() {
  try {
    const k = place(),
      h = history.state?.at;
    if (h && h[0] === k[0] && h[1] === k[1]) return;
    // From one speaker straight to another is the same screen
    if (!h || (h[0] === k[0] && h[1] >= 0 && k[1] >= 0)) history.replaceState({ at: k }, '');
    else history.pushState({ at: k }, '');
  } catch {} // some frames do not allow it
}
addEventListener('popstate', e => {
  const k = e.state?.at;
  if (!k || !V[k[0]]) return;
  if ($('#dlg').open) $('#dlg').close();
  S.tab = k[0];
  if (k[0] === 'tune') S.ch = k[1];
  save();
  render();
  $('#view').scrollTop = 0;
});
function render() {
  trail();
  const m = $('#view'),
    t = m.scrollTop,
    e = document.activeElement,
    d = { ...e?.dataset },
    // what has the focus, to give it back: by id, or by what the button does
    f = e?.id ? e.id !== 'ps' && '#' + e.id : e?.matches?.('#view button,#view [role=button],#nav button') && e.tagName + Object.entries(d).filter(([k]) => !/^(g|n|tip)$/.test(k)).map(([k, v]) => `[data-${k}="${CSS.escape(v)}"]`).join('');
  // A field that is open here is about to disappear: what is half typed in it is not a value yet
  m.dataset.of = -1;
  if (m.contains(e) && /^(INPUT|TEXTAREA)$/.test(e.tagName)) e.blur();
  $('#nav').innerHTML = NAV.map(
    ([k, l, d]) =>
      `<button data-a="go" data-k="tab" data-v="${k}" ${S.tab === k ? 'aria-current="page"' : ''}><svg viewBox="0 0 24 24" aria-hidden="true">${d}</svg>${l}</button>`,
  ).join('');
  const ff = $('#ff');
  m.innerHTML = V[S.tab]();
  if (ff && $('#ff')?.dataset.v === ff.dataset.v) $('#ff').replaceWith(ff); // the file and the passwords stay
  if (tfK && $('#tf') && !$('#to') === !tfK.querySelector('#to')) $('#tf').replaceWith(tfK);
  m.dataset.of = S.p;
  m.scrollTop = t;
  if (f) $(f)?.focus({ preventScroll: true });
  head();
  draw();
}
// The crossover of a row of the table, in a few characters, and a way straight to it
function xsum(i) {
  const o = C().outs[i];
  if (!o) return '';
  const h = !o.hp.by && hs(o.hp.f),
    l = !o.lp.by && hs(o.lp.f);
  return `<button class="xs" data-a="xo1" data-i="${i}" aria-label="Crossover of ${esc(o.name)}">${h && l ? `${h} to ${l}` : h ? 'HP ' + h : l ? 'LP ' + l : 'No crossover'}</button>`;
}
// Charts
const FR = Array.from({ length: 181 }, (_, i) => 20 * 1000 ** (i / 180)),
  TK = [20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000];
function chart(id, lo, hi, step, cs, nodes, xs) {
  const s = $('#' + id);
  if (!s) return;
  const w = s.clientWidth,
    h = s.clientHeight,
    L = 34,
    B = 22,
    T = 8,
    Z = 8,
    x = f => L + ((w - L - Z) * Math.log(f / 20)) / Math.log(1000),
    y = d => T + ((h - T - B) * (hi - d)) / (hi - lo);
  s._m = { L, T, w: w - L - Z, h: h - T - B, lo, hi };
  let g = `<defs><clipPath id="c${id}"><rect x="${L}" y="${T}" width="${w - L - Z}" height="${h - T - B}"/></clipPath></defs>`;
  for (let d = Math.ceil(lo / step) * step; d <= hi; d += step)
    g += `<line x1="${L}" x2="${w - Z}" y1="${y(d)}" y2="${y(d)}" stroke="var(--line)" stroke-width="${d ? 1 : 2}"/><text x="${L - 6}" y="${y(d) + 4}" text-anchor="end">${nf(d, 0)}</text>`;
  TK.forEach(f => {
    if (w < 520 && [50, 200, 2000, 5000, 20000].includes(f)) return;
    g += `<line x1="${x(f)}" x2="${x(f)}" y1="${T}" y2="${h - B}" stroke="var(--line)"/><text x="${x(f)}" y="${h - 5}" text-anchor="${f === 20 ? 'start' : f === 20000 ? 'end' : 'middle'}">${f >= 1000 ? f / 1000 + 'k' : f}</text>`;
  });
  g += `<g clip-path="url(#c${id})" fill="none" stroke-linejoin="round">`;
  const lb = [];
  cs.forEach(c => {
    const p = FR.map(f => [x(f), y(clamp(c.f(f), lo - 20, hi + 20))]);
    g += `<path d="${p.map((q, i) => (!i || (c.wr && Math.abs(c.f(FR[i]) - c.f(FR[i - 1])) > 180) ? 'M' : 'L') + q[0].toFixed(1) + ' ' + q[1].toFixed(1)).join('')}" stroke="${c.c}" stroke-width="${c.w || 2.5}" ${c.o ? `opacity="${c.o}"` : ''} ${c.d ? 'stroke-dasharray="6 5"' : ''}/>`;
    if (c.fl)
      g += `<path d="M${p.map(q => q[0].toFixed(1) + ' ' + q[1].toFixed(1)).join('L')}L${w - Z} ${h}L${L} ${h}Z" fill="${c.c}" opacity=".13"/>`;
    if (c.l) {
      let k = 0;
      p.forEach((q, i) => {
        if (q[1] < p[k][1] - 0.3) k = i;
      });
      let e = k;
      while (e < 180 && p[e + 1][1] < p[k][1] + 2) e++;
      lb.push([p[(k + e) >> 1][0], p[k][1], c.l, c.c]);
    }
  });
  g += '</g>';
  const mk = S.mko && /^(ec|cc|cp)$/.test(id) ? S.mk : [];
  mk.forEach(f => {
    g += `<line x1="${x(f)}" x2="${x(f)}" y1="${T}" y2="${h - B}" stroke="var(--ink)" stroke-width="1.5" stroke-dasharray="3 4"/>`;
    cs.forEach(c => {
      if (!c.d && !c.o) {
        const v = c.f(f);
        if (v >= lo && v <= hi) g += `<circle cx="${x(f)}" cy="${y(v)}" r="5" fill="${c.c}" stroke="var(--pan)" stroke-width="2"/>`;
      }
    });
    g += `<text x="${clamp(x(f) + 5, L, w - 54)}" y="${h - B - 7}" style="fill:var(--ink);font-weight:600">${hz(f)}</text>`;
  });
  s.style.cursor = S.mko ? 'crosshair' : '';
  if (id !== 'cp' && $('#mkv'))
    $('#mkv').innerHTML = mk
      .map(
        f =>
          `<tr><th>${hz(f)}</th>${cs
            .filter(c => c.n && !c.o)
            .map(c => `<td><small>${esc(c.n)}</small>${nf(c.f(f))} dB${c.ph ? `<small>${nf(c.ph(f), 0)}°</small>` : ''}</td>`)
            .join('')}</tr>`,
      )
      .join('');
  lb.sort((a, b) => a[0] - b[0]).forEach(
    l =>
      (g += `<text x="${clamp(l[0], L + 24, w - 40)}" y="${clamp(l[1] - 8, T + 12, h - B - 6)}" text-anchor="middle" style="fill:${l[3]};font-weight:600">${esc(l[2])}</text>`),
  );
  (xs || []).forEach(([k, X]) => {
    const q = x(clamp(X.f, 20, 20000)),
      d = k === 'hp' ? -1 : 1,
      t = clamp(q + (d < 0 ? -74 : 0), L, w - Z - 74);
    g += `<g ${S.sect === 'xo' ? `data-x="${k}" class="xh"` : 'data-a="go" data-k="sect" data-v="xo" class="xh no"'}><line x1="${q}" x2="${q}" y1="${T}" y2="${h - B}"/><rect x="${t}" y="${h - B - 34}" width="74" height="34"/>${S.sect === 'xo' ? `<rect x="${q - 24}" y="${T}" width="48" height="${h - B - T}" class="hit"/>` : ''}<text x="${t + 37}" y="${h - B - 12}" text-anchor="middle">${k === 'hp' ? 'HP' : 'LP'} ${hs(X.f)}</text></g>`;
  });
  (nodes || []).forEach(
    n =>
      (g += `<g data-n="${n.i}" style="cursor:grab" opacity="${n.off ? 0.4 : 1}"><circle cx="${x(n.f)}" cy="${y(clamp(n.g, lo, hi))}" r="22" fill="transparent"/><circle cx="${x(n.f)}" cy="${y(clamp(n.g, lo, hi))}" r="13" fill="${n.s ? 'var(--on)' : 'var(--pan)'}" stroke="var(--on)" stroke-width="2.5"/><text x="${x(n.f)}" y="${y(clamp(n.g, lo, hi)) + 5}" text-anchor="middle" style="fill:${n.s ? 'var(--onx)' : 'var(--ink)'};font-weight:600"></text></g>`),
  );
  s.innerHTML = g;
}
// Filter of the input that feeds an output: the high-pass of an input, or its low-pass when it comes through the bass sum. With several sources, the loudest
function inS(c, n) {
  let m = null;
  const T = (g, j, b) => {
    if (!m || g > m.g) m = { g, j, b };
  };
  c.mx.forEach(
    (r, i) =>
      r[n].on &&
      c.rt.forEach((q, j) => {
        if (!q[i].on) return;
        const g = r[n].gain + q[i].gain;
        if (j < 8) {
          const s = c.ins[j];
          T(g, j, s.hp.by ? [] : xo(s.hp, true, 0));
        } else c.ins.forEach((s, k) => s.on && T(g + s.gain, k + 8, s.lp.by ? [] : xo(s.lp, false, 0)));
      }),
  );
  return m;
}
const inB = (c, n) => inS(c, n)?.b || [];
let drawn = 0;
function draw() {
  cancelAnimationFrame(drawn);
  drawn = 0;
  const c = C();
  if (S.tab === 'tune' && S.ch < 0) {
    const e = heard(),
      K = [],
      P = [],
      Z = [];
    c.outs.forEach((o, i) => {
      if (!fed(i)) return;
      const q = S.side === 'A' ? -1 : S.side === 'R' ? 1 : 0;
      if (o.role !== 'sub' && q >= 0 && sd(o, i) !== q) return;
      const z = cplx(e, i),
        zs = S.side === 'A' ? cplx(e, i, true) : z;
      if (!z) return;
      const f = path(e, i),
        ph = q => {
          const [a, b] = z(q);
          return (Math.atan2(b, a) * 180) / Math.PI;
        },
        R2 = S.side === 'A' && sd(o, i) === 1 && o.role !== 'sub';
      Z.push(zs);
      K.push({
        f,
        c: col(o.role),
        l: R2 ? '' : S.side === 'A' && o.role !== 'sub' ? ROLES[o.role] : o.name,
        n: o.name,
        w: R2 ? 2 : 3.5,
        ph: S.ph ? ph : null,
      });
      P.push({ f: ph, c: col(o.role), w: R2 ? 2 : 3, wr: 1 });
    });
    if (S.sum && Z.length > 1)
      K.push({
        f: q => {
          let a = 0,
            b = 0;
          for (const z of Z) {
            const [x, y] = z(q);
            a += x;
            b += y;
          }
          return db(a * a + b * b);
        },
        c: 'var(--ink)',
        w: 3,
        n: 'Sum',
      });
    chart('cc', -24, 24, 12, K);
    if (S.ph) chart('cp', -180, 180, 90, P);
  }
  if (S.tab === 'tune' && S.ch >= 0) {
    const o = c.outs[S.ch],
      K = [];
    c.outs.forEach((x, i) => {
      if (
        i !== S.ch &&
        fed(i) &&
        x.on &&
        x.role !== 'none' &&
        (x.role === 'sub' || o.role === 'sub' || sd(x, i) === sd(o, S.ch)) &&
        !(o.role === 'sub' && sd(x, i) && x.role !== 'sub')
      ) {
        const B = [...inB(c, i), ...outC(x)];
        K.push({ f: f => db(mag(B, f)), c: col(x.role), w: 2, o: 0.4, l: x.name });
      }
    });
    const E = outC(o, true, false),
      I = inB(c, S.ch),
      B = [...I, ...outC(o)];
    if (I.length) K.push({ f: f => db(mag(I, f)), c: 'var(--dim)', w: 2, d: 1, n: 'Input filter' });
    const M = S.mon && mea(c, S.ch);
    if (M) K.push({ f: M.f, c: 'var(--ink)', w: 1.5, n: 'Measured' });
    if (o.peq.some((p, j) => used(o, j) && !p.by)) K.push({ f: f => db(mag(E, f)), c: col(o.role), w: 2, d: 1, n: 'EQ' });
    K.push({ f: f => db(mag(B, f)), c: col(o.role), w: 4, n: o.name, fl: 1 });
    chart(
      'ec',
      -24,
      24,
      6,
      K,
      o.peq
        .map((p, i) => ({ i, f: p.f, g: p.g, off: p.by, s: i === S.band && S.sect === 'eq', r: p.raw, u: used(o, i) || nbs.has(i) }))
        .filter(n => !n.r && n.u && (!n.off || S.sect === 'eq')),
      [
        ['hp', o.hp],
        ['lp', o.lp],
      ].filter(([, x]) => !x.by && !x.raw),
    );
  }
  if (S.tab === 'dirac') {
    const M = meaP(),
      F = dflP();
    useD().forEach(d => {
      if (!$('#dc' + d)) return;
      const m = M?.c[d]?.map(x => x / 10),
        f = F?.v[d],
        k = dcol(d),
        pk = m ? Math.max(...m) : 0,
        B = m ? m.map(x => x > pk - 15) : MF.map(() => true),
        K = [],
        V = m?.map((x, i, A) => x - (A.z ??= medOf(m, B))),
        z = f ? medOf(f, B) : 0,
        W = f?.map(x => x - z);
      // The filter is drawn around 0 dB, and added to the measurement as drawn: thick = thin + dashed, at every frequency
      if (V) K.push({ f: q => lerpF(V, q), c: 'var(--ink)', w: 1.5 });
      if (W) K.push({ f: q => lerpF(W, q), c: k, w: 2, d: 1 });
      if (V && W) K.push({ f: q => lerpF(V, q) + lerpF(W, q), c: k, w: 4 });
      chart('dc' + d, -24, 24, 12, K);
    });
  }
  if (S.tab === 'signal') {
    const w = $('#wr'),
      b = w.getBoundingClientRect(),
      [k, n] = S.nd,
      G = (x, r) => {
        const e = document.getElementById('w-' + x);
        if (!e) return null;
        const q = e.getBoundingClientRect();
        return [(r ? q.right : q.left) - b.left, q.top + q.height / 2 - b.top];
      },
      L = [],
      ln = (x, y, cl, on) => {
        const p = G(x, 1),
          q = G(y, 0);
        if (p && q) {
          const d = (q[0] - p[0]) * 0.5;
          L.push([
            on,
            `<path d="M${p}C${p[0] + d} ${p[1]} ${q[0] - d} ${q[1]} ${q}" stroke="${cl}" stroke-width="${on ? 4 : 2}" opacity="${on ? 1 : 0.35}"/>`,
          ]);
        }
      };
    c.ins.forEach((s, i) => s.on && ln('i' + i, 'i8', 'var(--sub)', k === 'i' && (n === i || n === 8)));
    c.rt.forEach((r, i) =>
      r.forEach((x, d) => x.on && ln('i' + i, 'd' + d, dcol(d), (k === 'i' && n === i) || (k === 'd' && n === d) || (k === 'o' && c.mx[d][n].on))),
    );
    c.mx.forEach((r, d) =>
      r.forEach(
        (x, o) => x.on && ln('d' + d, 'o' + o, col(c.outs[o].role), (k === 'o' && n === o) || (k === 'd' && n === d) || (k === 'i' && c.rt[n][d].on)),
      ),
    );
    w.innerHTML = L.sort((a, b) => a[0] - b[0])
      .map(x => x[1])
      .join('');
    if (k === 'i' && n < 8) {
      const s = c.ins[n],
        a = s.hp.by ? [] : xo(s.hp, true, 0),
        d = s.lp.by ? [] : xo(s.lp, false, 0),
        K = [{ f: f => db(mag(a, f)), c: 'var(--mid)', l: 'Speakers' }];
      if (s.on) K.unshift({ f: f => db(mag(d, f)) + s.gain, c: 'var(--sub)', l: 'Bass' });
      chart('ic', -42, 12, 12, K);
    }
  }
}
