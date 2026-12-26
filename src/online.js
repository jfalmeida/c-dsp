// Setup, Online access. The settings live in the bridge, which tells every local page how it is going (FB + JSON). The password goes there once and never comes back
let tn = null,
  tnE = '',
  tnO = false;
function tunned(u) {
  let m;
  try {
    m = JSON.parse(new TextDecoder().decode(u));
  } catch {
    return;
  }
  // Whether the bridge has the DSP
  if ('dsp' in m) {
    const was = dm;
    ro = !!m.ro;
    dm = m.dirac || '';
    if (dm) dmE = '';
    waking = !!was && !dm; // the bridge is taking the DSP back
    if (up) ended();
    away = waking ? '' : 'dsp';
    if (m.dsp) return begin();
    return was !== dm ? render() : head();
  }
  // Dirac mode could not start, or ended badly
  if (m.said) {
    const t =
      {
        fake: 'Dirac Live needs the real DSP. This one is simulated.',
        ro: 'This bench only reads. Start it with --write.',
        plugin: 'The official plugin is connected. Close it first.',
        cut: 'Dirac Live ended while it was writing. The last filter may be incomplete: export it again.',
      }[m.said] || 'Dirac Live did not start. ' + (m.why || '');
    toast(t);
    if (m.said === 'cut' || m.said === 'fail') dmE = t;
    return S.tab === 'dirac' ? softR() : 0;
  }
  if (!('on' in m)) return;
  tn = m;
  tnE = m.err || '';
  if (tnE)
    toast(
      {
        url: 'This does not look like the address of a server.',
        short: 'The password needs at least 10 characters.',
        pw: 'Choose a password first.',
      }[tnE] || 'Not saved.',
    );
  if (m.on) tnO = false;
  if (S.tab === 'setup') softR();
}
const tunTx = o => {
  const j = new TextEncoder().encode(JSON.stringify(o)),
    b = new Uint8Array(j.length + 1);
  b[0] = 0xfb;
  b.set(j, 1);
  if (ws?.readyState === 1) ws.send(b);
};
function tunV(sec) {
  if (ON)
    return sec(
      'Online access',
      'This page came through the server on the internet.',
      '<p class="note">The address and the password are changed in the app opened on the local network. A new password signs out every browser.</p><div class="row"><button class="b" data-a="out" data-tip="This browser will need the password again.">Sign out of this browser</button></div>',
    );
  const on = tn && (tn.on || tnO);
  let b = '<p class="note">Connect on the local network to set this.</p>';
  if (tn)
    b = `<div class="pick">${[
      ['', 'Local only', 'Only devices on the same network open the app.'],
      ['1', 'Local and online', 'The app also opens from the internet, with a password. The local address keeps working.'],
    ]
      .map(([v, t, h]) => `<button data-a="tun" data-v="${v}" data-tip="${h}" aria-pressed="${!!on === !!v}">${t}</button>`)
      .join(
        '',
      )}</div>${on ? `<form id="tf" class="tunf"><div class="f"><label for="tu">Server address</label><input id="tu" value="${esc(tn.host)}" placeholder="c-dsp.your-name.workers.dev" inputmode="url" autocapitalize="off" autocomplete="off" spellcheck="false" data-tip="The address Cloudflare gave to your server."></div><div class="f"><label for="tp">Password</label><input id="tp" maxlength="80" placeholder="${tn.set ? 'Set. Type a new one to change it' : 'At least 10 characters'}" autocapitalize="off" autocomplete="off" spellcheck="false" data-tip="Choose it here. A browser that comes from the internet asks for it once."></div><button class="b pri" type="submit" data-tip="Saves the address and the password in the car, and connects.">Save</button></form>` : ''}<p class="note" role="status">${!tn.on ? (on ? 'Not online yet.' : '') : { on: `Online at <strong>${esc(tn.host)}</strong>. ${tn.n ? `${tn.n} page${tn.n > 1 ? 's' : ''} open from there.` : 'No page open from there.'}`, wait: 'Connecting to the server.', key: 'The server does not accept this password. Type the one you chose the first time.', many: 'Too many wrong passwords. It tries again by itself.', other: 'Another device with the same password is online in place of this one. This one comes back when it leaves.', none: 'The server does not answer. Check the address and the internet connection.' }[tn.st] || ''}</p>`;
  return sec(
    'Online access',
    'Opens the app from any network, through a server on the internet. The browser in the Tesla needs this, because it refuses local addresses.',
    b,
  );
}
document.addEventListener('submit', e => {
  if (e.target.id !== 'tf') return;
  e.preventDefault();
  const u = $('#tu').value.trim(),
    pw = $('#tp').value.trim();
  document.activeElement?.blur();
  tunTx({ on: true, url: u, pw });
});
