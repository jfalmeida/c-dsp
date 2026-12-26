// Descriptions. Hover with a mouse, Tab with a keyboard, or press and hold on a touchscreen
const plays = o => {
  const a = o.hp.by ? '' : o.hp.raw ? 'custom' : hz(o.hp.f),
    b = o.lp.by ? '' : o.lp.raw ? 'custom' : hz(o.lp.f);
  return a && b ? `plays from ${a} to ${b}` : a ? `plays from ${a} up` : b ? `plays up to ${b}` : 'plays the full range';
};
const spkTip = i => {
  const o = C().outs[i];
  return `${o.name}: ${ROLES[o.role].toLowerCase()}, output ${i + 1}. ${o.on ? `Level ${nf(o.gain)} dB, ${plays(o)}.` : 'Muted.'}`;
};
const TA = {
  seed: 'Opens the Dirac page, where this channel is drawn: measured, filter and expected result.',
  undo: 'Takes back the last change made in this browser to this preset. What other pages changed stays.',
  redo: 'Puts back the change you just undid.',
  mute: 'Silences every output of the DSP. Tap again to bring the sound back.',
  clr: 'You are hearing a solo or a bypassed EQ, which is only for comparing. Tap to hear the full system again.',
  all12: 'Every speaker together: their curves, levels and timing.',
  md: 'Gives the DSP to Dirac Live, to measure in the car with the microphone. What is not saved yet is saved first.',
  mdoff: 'Ends Dirac Live. If it is writing a filter, this waits for the end.',
  dirac: 'Dirac Live room correction. Off plays without the correction filters, to compare. The gain and delay from the calibration stay on.',
  nqall: 'Bypasses the EQ of every speaker so you can compare. It only changes what you hear: the preset stays as it is.',
  nq: 'Bypasses the EQ of this speaker so you can compare. It only changes what you hear: the preset stays as it is.',
  solo: 'Solo: you hear only this speaker. Tap Solo on others to add them. It is not saved in the preset.',
  unsolo: 'Stops the solo.',
  mclr: 'Removes every marker from the graphs.',
  calc: 'Works out each delay from the distances, so that sound from every speaker reaches you together.',
  addb: 'Adds an EQ band at 1 kHz with Q 4.3. Then drag its point on the graph, or type its values.',
  bzero: 'Removes this band. Undo brings it back.',
  flat: 'Removes every EQ band of this speaker. Undo brings them back.',
  rew: 'Replaces the EQ of this speaker with the pasted filters, up to 10. Undo brings the old EQ back.',
  bq: 'Uses these coefficients instead of the standard filter. Unstable filters are refused.',
  all: 'Writes the whole preset to the DSP. After that, every change is live.',
  xml: 'Saves this preset as a file the official miniDSP plugin can open.',
  copyx: 'Copies the same file as text, for when the browser cannot save files.',
  comp: 'Adds a Compressor page to each speaker. The official plugin hides this feature, so it may do nothing.',
  unit: 'Switches delays between milliseconds and the same distance in centimetres of air.',
  learn: 'Teaches the DSP a button of your infrared remote for this function.',
  xo1: 'The crossover of this speaker: where its high-pass and low-pass are. Tap to change it.',
  nomea: 'Takes the measurements out of the app. The Dirac Live project is not changed.',
  tolink: '',
  conn: '',
  node: '',
  ch: '',
  go: '',
  flag: '',
  step: '',
  tog: '',
  pair: '',
  gmove: '',
  preset: '',
  vol: '',
  sub: '',
  band: '',
  cp: '',
  rst: '',
  subch: '',
  knob: '',
  src: '',
};
const TP = [
  [/^outs\.\d+\.name$/, 'Name of this speaker, up to 8 characters. Tap to change it.'],
  [/^ins\.\d+\.name$/, 'Name of this input, up to 8 characters.'],
  [
    /^outs\.\d+\.role$/,
    'What is connected to this output. It sets the colour and the place in the car, and the high-pass of a tweeter is protected by the limit in Setup.',
  ],
  [/\.dn$/, 'Name of the signal after the input filter. The official plugin shows it in its Routing tab.'],
  [/^name$/, 'Name of this preset in the app.'],
  [/^outs\.\d+\.gain$/, 'Level of this speaker. To balance, lower the loud speakers instead of raising the quiet ones.'],
  [/^ins\.\d+\.gain$/, 'How much of this input goes into the bass sum.'],
  [/^(rt|mx)\..*gain$/, 'Gain of this connection.'],
  [/\.delay$/, 'Delay. A speaker closer to you needs more delay, so that every sound reaches you together. Up to 20 ms.'],
  [/\.dist$/, 'Distance from this speaker to the point between your ears, in centimetres.'],
  [/\.(hp|lp)\.f$/, 'Frequency where the filter starts to cut, from 10 Hz to 20 kHz. Type any value.'],
  [/peq\.\d+\.f$/, 'Centre frequency of this band. Type any value.'],
  [/\.g$/, 'Boost or cut of this band, from −16 to +16 dB. Cuts are safer than boosts.'],
  [/\.q$/, 'Width of the band. A higher Q is narrower: 0.7 is wide, 4 is narrow.'],
  [
    /\.(hp|lp)\.t$/,
    'Type and steepness of the filter. LR is Linkwitz-Riley, BW is Butterworth. The number is dB per octave: higher cuts faster. LR 24 is the usual choice.',
  ],
  [/peq\.\d+\.t$/, 'Peak acts around one frequency. A shelf raises or lowers everything below or above it. All pass changes only the phase.'],
  [/\.role$/, 'What this output drives. It sets its colour, its place in the car and the tweeter protection.'],
  [/\.lx$/, 'Copies this crossover to the speaker you choose, and from then on they change together. If this one has no crossover, it takes the other one instead.'],
  [/\.lq$/, 'Copies this EQ to the speaker you choose, and from then on they change together. If this one has no EQ, it takes the other one instead.'],
  [/comp\.th$/, 'Level above which the compressor starts to turn the sound down.'],
  [/comp\.ratio$/, 'How hard it turns down. At 4, a signal 4 dB over the threshold comes out 1 dB over.'],
  [/comp\.knee$/, 'How gradually the compression starts around the threshold.'],
  [/comp\.at$/, 'How fast it reacts when the sound gets loud.'],
  [/comp\.rt$/, 'How fast it lets go when the sound gets quiet again.'],
  [/comp\.mk$/, 'Gain added after compression, to make up for the level lost.'],
];
const TI = {
  st: () =>
    live()
      ? dev
        ? uns
          ? 'Connected. The last changes play already and are saved in the DSP a few seconds after you stop. Tap to save them now.'
          : 'Connected. The preset shown was read from the DSP, and every change is sent as you make it.'
        : gl
          ? 'Connected, but the preset could not be read from the DSP. The app keeps trying. Tap to send this preset instead, which replaces what the DSP has.'
          : 'Reading the preset from the DSP.'
      : lost
        ? 'The app is not reaching the DSP, and keeps trying. Until then nothing can be changed. Tap to open the connection settings.'
        : 'Simulation: nothing is sent to the DSP. Tap to open the connection settings.',
  ps: () => 'The DSP keeps four presets. Choosing one loads that tuning in the DSP.',
  hv: () => 'Master volume. 0 dB is the loudest.',
  vol: () => `Master volume. Drag it, or use − and +. It rises gradually and stops at ${nf(S.cap)} dB, the limit set in Setup.`,
  sub: () => 'Subwoofer level, on top of the volume. It moves only the outputs chosen in Setup.',
  host: () => 'Address of the ESP32 on your phone hotspot. Usually minidsp.local.',
  cap: () => 'The volume never goes above this. It protects your ears and speakers from a slip of the finger.',
  guard: () => 'The app asks before a tweeter high-pass is turned off or set below this frequency.',
  'h-rem': () => 'Seconds between the car waking the DSP and the DSP turning the amplifiers on. Avoids the pop at start. At least 4.',
  'h-off': () => 'Seconds the DSP stays on after the car turns the remote signal off.',
  rw: () => 'Paste the text from REW: in its EQ window, choose Export filter settings as text.',
  bq: () => 'Biquad coefficients, for filters the app does not offer. Paste them in the miniDSP format.',
  bq2: () => 'Biquad coefficients, for filters the app does not offer. Paste them in the miniDSP format.',
  cpx: () => 'Copies the crossover to another speaker once. Later changes are not copied.',
  cpq: () => 'Copies the EQ to another speaker once. Later changes are not copied.',
};
const TG = {
  tab: {
    listen: 'Everyday use: volume, subwoofer level and presets.',
    tune: 'Tuning: the crossover, EQ, level and delay of each speaker.',
    dirac: 'What Dirac Live measured in this preset, the filter it applies and the expected result.',
    signal: 'Wiring: which input feeds which speaker.',
    setup: 'Connection, files, limits and hardware options.',
  },
  side: {
    L: 'Shows the left speakers and the subwoofers.',
    R: 'Shows the right speakers and the subwoofers.',
    A: 'Shows both sides. Right speakers are drawn with a thinner line.',
  },
  tb: { lev: 'Level, mute and solo of each speaker.', tim: 'Delay and polarity of each speaker.' },
  sect: {
    xo: 'The range this speaker plays: its high-pass and low-pass filters.',
    eq: 'Up to 10 bands to correct the response of this speaker.',
    lev: 'Level, delay, polarity and speaker type.',
    comp: 'Experimental compressor of this output.',
  },
  dst: {
    1: 'Each tap moves the delay 0.02 ms, about 7 mm of air. The smallest step the DSP has.',
    5: 'Each tap moves the delay 0.1 ms, about 3.5 cm of air.',
  },
  unit: { ms: 'Shows delays in milliseconds.', cm: 'Shows delays as the distance sound travels in that time.' },
};
const TF = {
  mon: 'Draws what the microphone measured behind the filters of the speaker, to see what the EQ has to correct.',
  sum: 'Adds a line with all the shown speakers summed: filters, levels and polarity. It takes the delays as making them arrive together at your ears, so changing a delay does not move it. A dip where two speakers overlap means their filters partly cancel there.',
  ph: 'Adds a graph with the phase of each speaker, from the filters and polarity.',
  mko: 'Lets you tap a graph to pin a frequency and read each curve at that point.',
  unu: 'Also shows inputs, Dirac channels and outputs with nothing connected.',
  more: 'Copying to other speakers, links, REW import and raw coefficients.',
  dist: 'Type the distance from each speaker to your head and let the app work out the delays.',
  lg: 'Shows each USB message sent to the DSP, for finding problems.',
};
function tipFor(e) {
  const d = e.dataset;
  const a = d.a,
    k = d.k || '',
    p = d.p || '',
    up = +d.d > 0;
  if (d.tip) return d.tip;
  if (TI[e.id]) return TI[e.id]();
  if (d.x) return `${d.x === 'hp' ? 'High-pass' : 'Low-pass'} of this speaker. Drag sideways to move its frequency.`;
  if (d.n) return 'EQ band. Drag sideways for frequency, up and down for gain. The mouse wheel changes its width.';
  if (e.matches('label[for=fd]'))
    return 'Opens a project saved by Dirac Live, to see what the microphone measured behind the filters of each speaker. Only the averages are kept. The file is not changed or sent anywhere.';
  if (e.matches('label.b')) return 'Opens a file saved by the official miniDSP plugin into this preset.';
  if (d.add) return 'Adds a connection.';
  if (d.h) return TI[e.id]?.() || '';
  if (a === 'tolink') return TI.st();
  if (a === 'conn')
    return live()
      ? 'Closes the link to the ESP32. The DSP keeps playing with its current tuning.'
      : lost
        ? 'Stops waiting for the DSP. You can try everything, and nothing is sent.'
      : 'Connects to the ESP32, which talks to the DSP over USB. If the DSP already has this tuning you are live at once; if not, it asks before sending.';
  if (a === 'ch') return spkTip(+d.i) + (e.matches('.spk,.ext button,.nm') ? ' Tap to tune it.' : ' Opens its tuning.');
  if (a === 'go') return TG[k]?.[d.v] || '';
  if (a === 'flag') return TF[k] || '';
  if (a === 'node') {
    const i = +d.i;
    return k === 'i'
      ? i === 8
        ? 'Bass sum: the inputs mixed into one bass signal, usually for the subwoofer. Tap to choose what goes in.'
        : `${C().ins[i].name}: ${i < 6 ? 'analog' : 'digital'} input ${i + 1}. Tap to see where it goes and its filters.`
      : k === 'd'
        ? `Dirac channel ${i + 1}. Dirac Live corrects 8 channels, between the inputs and the speakers. Tap to see its connections.`
        : spkTip(i) + ' Tap to see what feeds it.';
  }
  if (a === 'step') {
    const s = k.split('.').pop();
    return s === 'f'
      ? `${up ? 'Next' : 'Previous'} standard frequency, in steps of 1/3 octave. Type in the field for any other value.`
      : s === 'delay'
        ? `${up ? 'Later' : 'Earlier'} by one step: 0.02 ms on Fine, 0.1 ms on Coarse.`
        : s === 'q'
          ? `Makes the band ${up ? 'narrower' : 'wider'}.`
          : s === 'g'
            ? `${up ? 'Raises' : 'Lowers'} this band by 0.5 dB.`
            : /gain|mk/.test(s)
              ? `${up ? 'Raises' : 'Lowers'} it by 0.5 dB.`
              : `${up ? 'Raises' : 'Lowers'} the value by one step.`;
  }
  if (a === 'tog') {
    const c = /^(rt|mx)\./.test(k),
      K = e.classList.contains('k');
    return /\.hp\.by$/.test(k)
      ? 'High-pass filter: removes what is below its frequency, so a speaker does not get bass it cannot play.'
      : /\.lp\.by$/.test(k)
        ? 'Low-pass filter: removes what is above its frequency.'
        : /peq\.\d+\.by$/.test(k)
          ? 'Turns only this band off or on. Its values are kept.'
          : /comp\.on$/.test(k)
            ? 'Turns the compressor of this output on or off.'
            : /\.inv$/.test(k)
              ? c
                ? 'Inverts the polarity of this connection.'
                : 'Inverts the polarity (180°). Try it if the sound gets thin where two speakers overlap.'
              : c
                ? 'Removes this connection.'
                : /^ins\./.test(k)
                  ? K
                    ? 'Takes this input out of the bass sum.'
                    : 'Sends this input to the bass sum, the mix that usually feeds the subwoofer.'
                  : 'Mutes this speaker. Tap again to unmute it.';
  }
  if (a === 'pair') {
    const s = k.split('.').pop(),
      w = s === 'lx' ? 'crossover' : s === 'lq' ? 'EQ' : s === 'lh' ? 'high-pass' : 'low-pass';
    return `Copies this ${w} to the other, and from then on they change together. If this one has none, it takes the other one. Turn it off to tune each side on its own.`;
  }
  if (a === 'gmove')
    return d.f === 'delay'
      ? /side/.test(e.getAttribute('aria-label'))
        ? `Moves the whole ${/Left/.test(e.getAttribute('aria-label')) ? 'left' : 'right'} side ${up ? 'later' : 'earlier'} by one step. The speakers of that side stay aligned with each other. Use it to centre the stage.`
        : `Moves both ${up ? 'later' : 'earlier'} by one step and keeps the difference between them.`
      : `${up ? 'Raises' : 'Lowers'} both by 0.5 dB and keeps the difference between them.`;
  if (a === 'preset') return `Preset ${+d.i + 1}, ${S.cfg[d.i].name}. Loads this tuning in the DSP.`;
  if (a === 'vol') return `Volume ${up ? 'up' : 'down'} by 1 dB.`;
  if (a === 'sub') return `Subwoofer level ${up ? 'up' : 'down'} by 1 dB.`;
  if (a === 'band') {
    const y = C().outs[S.ch].peq[d.i];
    return y.raw
      ? 'Band with custom coefficients. Tap to see them under More options.'
      : `${PT[y.t]} at ${hz(y.f)}${y.t === 'APF' ? '' : `, ${y.g > 0 ? '+' : ''}${nf(y.g)} dB`}, Q ${nf(y.q, 2)}${y.by ? ', turned off' : ''}. Tap to change it.`;
  }
  if (a === 'cp') return `Replaces preset ${+d.i + 1} with a copy of this one, in the app.`;
  if (a === 'rst')
    return {
      n: 'An unmeasured starting point for your speakers: flat EQ, no delay, tweeters from 5 kHz.',
      a: 'The tune you used with the ODR speakers.',
      v: 'Every output muted and no filters. The safe way to start from nothing.',
      f: 'How the DSP ships: every output open with the full range. Dangerous for tweeters with the amplifiers on.',
    }[d.w];
  if (a === 'subch') return `${C().outs[d.i].name}: ${(S.hw.sub >> d.i) & 1 ? 'moves' : 'does not move'} with the subwoofer level. Tap to change.`;
  if (a === 'knob')
    return d.v ? 'The knob of the wired remote changes only the subwoofer level.' : 'The knob of the wired remote changes the master volume.';
  if (a === 'src') return `Inputs 7 and 8 take their signal from the ${+d.i ? 'coaxial SPDIF' : 'optical TOSLINK'} socket.`;
  if (a && TA[a]) return TA[a];
  if (d.copy) return TI[e.id]?.() || '';
  for (const [r, t] of TP) if (r.test(p)) return t;
  return '';
}
const TS =
    '[data-tip],[data-a],[data-p],[data-x],[data-n],[data-copy],[data-add],[data-h],label.b,label.t,#hv,#vol,#sub,#ps,#host,#cap,#guard,#rw,#bq,#bq2',
  tipEl = $('#tip');
let tipT = 0,
  tipAt = 0,
  tipOn = null,
  hold = 0,
  ate = false,
  kb = false,
  hx = 0,
  hy = 0,
  touch = false;
const held = t => {
  showTip(t);
  ate = true;
  clearTimeout(tipT);
  tipT = setTimeout(hideTip, 6000);
};
function showTip(e) {
  const t = e.isConnected && tipFor(e);
  if (!t) return hideTip();
  tipEl.textContent = t;
  tipEl.hidden = false;
  const g = e.closest('svg.ch'),
    r = ((g && e.querySelector('rect:not(.hit),circle:nth-child(2)')) || e).getBoundingClientRect(),
    w = tipEl.offsetWidth,
    h = tipEl.offsetHeight,
    below = g ? r.top - 10 - h < 6 : r.bottom + 10 + h < innerHeight - 6 || r.top - 10 - h < 6;
  tipEl.style.left = clamp(r.left + r.width / 2 - w / 2, 8, innerWidth - w - 8) + 'px';
  tipEl.style.top = (below ? Math.min(r.bottom + 10, innerHeight - h - 6) : r.top - 10 - h) + 'px';
  tipOn = e;
}
function hideTip() {
  clearTimeout(tipT);
  if (!tipEl.hidden) {
    tipEl.hidden = true;
    tipAt = Date.now();
  }
  tipOn = null;
}
document.addEventListener('pointerover', e => {
  if (e.pointerType !== 'mouse' || e.buttons) return;
  const t = e.target.closest?.(TS) || null;
  if (t === tipOn && !tipEl.hidden) return;
  hideTip();
  if (t) {
    tipOn = t;
    tipT = setTimeout(() => showTip(t), Date.now() - tipAt < 500 ? 80 : 500);
  }
});
document.addEventListener(
  'pointerdown',
  e => {
    hideTip();
    clearTimeout(hold);
    ate = false;
    kb = false;
    touch = e.pointerType !== 'mouse';
    if (!touch) return;
    const t = e.target.closest?.(TS);
    hx = e.clientX;
    hy = e.clientY;
    if (t && !t.matches('input,textarea,select,[data-x],[data-n]')) hold = setTimeout(() => held(t), 450);
  },
  true,
);
document.addEventListener(
  'pointermove',
  e => {
    if (Math.abs(e.clientX - hx) + Math.abs(e.clientY - hy) > 12) clearTimeout(hold);
  },
  true,
);
for (const x of ['pointerup', 'pointercancel']) document.addEventListener(x, () => clearTimeout(hold), true);
document.addEventListener(
  'click',
  e => {
    if (ate) {
      ate = false;
      e.stopPropagation();
      e.preventDefault();
    }
  },
  true,
);
document.addEventListener('contextmenu', e => {
  const t = touch && e.target.closest?.(TS);
  if (t && !t.matches('input,textarea,select')) {
    e.preventDefault();
    if (!t.matches('[data-x],[data-n]')) held(t);
  }
});
document.addEventListener(
  'keydown',
  e => {
    if (e.key === 'Tab') kb = true;
    if (e.key === 'Escape') hideTip();
  },
  true,
);
document.addEventListener('focusin', e => {
  const t = e.target.closest?.(TS);
  if (kb && t) showTip(t);
});
document.addEventListener('focusout', hideTip);
$('#view').addEventListener('scroll', hideTip, { passive: true });
