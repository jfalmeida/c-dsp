// Setup, Online access. The settings live in the bridge, which tells every local page how it is going (FB + JSON). The password goes there once and never comes back
let tn = null,
  tnE = '',
  tfK = null, // the form of the online access with something typed in it: it stays until the bridge takes it
  tfS = false, // sent, no answer yet
  tnO = false,
  fw = null, // the ESP32: version, network, local address. dsp_lab.py has none
  fwW = '', // the form that is open: wifi or file
  fwM = '',
  fwP = null; // an update on its way: { p: 0 to 100, or null while it is not known, t: what is going on }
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
        over: `Dirac Live ended: ${m.why}.`,
        cut: 'Dirac Live ended while it was writing. The last filter may be incomplete: export it again.',
      }[m.said] || 'Dirac Live did not start. ' + (m.why || '');
    toast(t);
    if (['cut', 'fail', 'over'].includes(m.said)) dmE = t;
    return S.tab === 'dirac' ? softR() : 0;
  }
  if (m.fw) fw = m;
  if (!('on' in m)) return m.fw && S.tab === 'setup' ? softR() : 0;
  tn = m;
  tnE = m.err || '';
  if (tfS && !tnE) tfK = null;
  tfS = false;
  if (tnE)
    toast(
      {
        url: 'This does not look like the address of a server.',
        short: 'The password needs at least 10 characters.',
        pw: 'Choose a password first.',
        old: 'That is not the password in use. Nothing was changed.',
      }[tnE] || 'Not saved.',
    );
  if (m.on) tnO = false;
  if (S.tab === 'setup') softR();
}
const tunTx = o => {
  if (ws?.readyState === 1) ws.send(tagged(0xfb, o));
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
      )}</div>${on ? `<form id="tf" class="tunf"><div class="f"><label for="tu">Server address</label><input id="tu" value="${esc(tn.host)}" placeholder="c-dsp.your-name.workers.dev" inputmode="url" autocapitalize="off" autocomplete="off" spellcheck="false" data-tip="The address Cloudflare gave to your server."></div><div class="f"><label for="tp">Password</label><input id="tp" maxlength="80" placeholder="${tn.set ? 'Set. Type a new one to change it' : 'At least 10 characters'}" autocapitalize="off" autocomplete="off" spellcheck="false" data-tip="Choose it here. A browser that comes from the internet asks for it once."></div>${tn.set ? '<div class="f"><label for="to">Password in use</label><input id="to" type="password" maxlength="80" autocapitalize="off" autocomplete="off" data-tip="Only to change the address or the password."></div>' : ''}<button class="b pri" type="submit" data-tip="Saves the address and the password in the car, and connects.">Save</button></form>` : ''}<p class="note" role="status">${!tn.on ? (on ? 'Not online yet.' : '') : { on: `Online at <strong>${esc(tn.host)}</strong>. ${tn.n ? `${tn.n} page${tn.n > 1 ? 's' : ''} open from there.` : 'No page open from there.'}`, wait: 'Connecting to the server.', key: 'The server does not accept this password. Type the one you chose the first time.', many: 'Too many wrong passwords. It tries again by itself.', other: 'Another device with the same password is online in place of this one. This one comes back when it leaves.', none: 'The server does not answer. Check the address and the internet connection.' }[tn.st] || ''}</p>`;
  return sec(
    'Online access',
    'Opens the app from any network, through a server on the internet. The browser in the Tesla needs this, because it refuses local addresses.',
    b,
  );
}
// How far the update is. Drawn alone, so the form with the file stays as it is
function fwBar() {
  for (const b of document.querySelectorAll('[data-a=fwo],#ff button')) b.disabled = !!fwP; // one at a time
  const e = $('#fwp');
  if (!e) return;
  e.hidden = !fwP;
  if (!fwP) return;
  const b = e.querySelector('progress');
  if (fwP.p === null) b.removeAttribute('value');
  else b.value = fwP.p;
  e.querySelector('span').textContent = fwP.t;
}
// fetch does not say how much was sent
const fwUp = (file, pw) =>
  new Promise((ok, no) => {
    const x = new XMLHttpRequest();
    x.open('POST', 'update');
    x.setRequestHeader('X-Pass', encodeURIComponent(pw));
    x.upload.onprogress = e => {
      const p = e.total ? Math.floor((e.loaded / e.total) * 100) : 0;
      fwP = p < 100 ? { p, t: `Sending ${p}%` } : { p, t: 'Sent 100%. Checking the file.' };
      fwBar();
    };
    x.onload = () => ok(x.responseText);
    x.onerror = x.onabort = no;
    x.send(file);
  });
// Setup, This device. Only with the ESP32: its network, its firmware and what it remembers of its faults
function fwV(sec) {
  if (!fw) return '';
  const sig = fw.rssi ? (fw.rssi > -60 ? ', strong signal' : fw.rssi > -72 ? ', fair signal' : ', weak signal') : '',
    pw = tn?.set
      ? '<div class="f"><label for="fp">Password of the online access</label><input id="fp" type="password" maxlength="80" autocapitalize="off" autocomplete="off"></div>'
      : '',
    forms = {
      wifi: `<form id="ff" data-v="wifi" class="tunf"><div class="f"><label for="fn">Network</label><input id="fn" maxlength="32" required value="${esc(fw.ssid)}" autocapitalize="off" autocomplete="off" spellcheck="false"></div><div class="f"><label for="fk">Password of the network</label><input id="fk" type="password" maxlength="63" autocapitalize="off" autocomplete="off"></div>${pw}<button class="b pri" type="submit">Change</button></form><p class="note">Only 2.4 GHz networks. If the device cannot join it in a minute, it opens its own network, "DSP control", to choose again.</p>`,
      file: `<form id="ff" data-v="file" class="tunf"><div class="f"><label for="fu">File dsp-control.bin</label><input id="fu" type="file" accept=".bin" required></div>${pw}<button class="b pri" type="submit"${fwP ? ' disabled' : ''}>Update</button></form><p class="note">Keep it on for two minutes after the update. If the new version does not get to the network, or the power goes before that, the one before comes back.</p>`,
    };
  return sec(
    'This device',
    'The box in the car that joins the app to the DSP.',
    `<p class="note">Version ${esc(fw.fw)}. Network <strong>${esc(fw.ssid)}</strong>${sig}.${fw.ip ? ` On that network, the app is at <strong>http://${esc(fw.ip)}</strong>` : ''}</p>${ON ? '<p class="note">The network and the firmware are changed there.</p>' : `<div class="row"><button class="b" data-a="fwo" data-v="wifi" aria-expanded="${fwW === 'wifi'}"${fwP ? ' disabled' : ''}>Change network</button><button class="b" data-a="fwo" data-v="file" aria-expanded="${fwW === 'file'}"${fwP ? ' disabled' : ''}>Update</button><a class="b" href="log" target="_blank" data-tip="The last messages with the DSP and the last faults, to find out what went wrong.">Open the log</a></div>${forms[fwW] || ''}<div id="fwp"${fwP ? '' : ' hidden'}><progress max="100" aria-label="Update"${fwP && fwP.p !== null ? ` value="${fwP.p}"` : ''}></progress><span class="note">${fwP ? fwP.t : ''}</span></div><p class="note" role="status" id="fm">${esc(fwM)}</p>`}`,
  );
}
async function fwSend(f) {
  const pw = ($('#fp')?.value || '').trim().normalize('NFC'),
    file = $('#fu')?.files[0],
    btn = f.querySelector('button'),
    label = btn.textContent,
    say = t => {
      fwM = t;
      if (S.tab === 'setup') render();
    };
  btn.disabled = true;
  btn.textContent = 'Sending';
  if (file) {
    fwM = $('#fm').textContent = '';
    fwP = { p: 0, t: 'Sending 0%' };
    fwBar();
  }
  let t;
  try {
    const up = body => fetch('update', { method: 'POST', body, headers: { 'X-Pass': encodeURIComponent(pw) } }),
      no = file && (await up('?').catch(() => up('?'))); // the password first: a refusal in the middle of a file can get lost
    if (file) t = no.status === 403 ? await no.text() : await fwUp(file, pw);
    else t = await (await fetch('wifi', { method: 'POST', body: JSON.stringify({ ssid: $('#fn').value.trim(), pass: $('#fk').value, pw }) })).text();
  } catch {
    t = 'It did not get there. Try again.';
  }
  if (t !== 'ok') {
    // What was typed stays
    fwP = null;
    fwBar();
    btn.disabled = false;
    btn.textContent = label;
    fwM = t;
    if ($('#fm')) $('#fm').textContent = t;
    return;
  }
  fwW = '';
  if (!file) return say('Saved. The device now changes network. Open the app there, with the same address or a new one.');
  const t0 = Date.now(),
    tick = () => {
      fwP = { p: null, t: `Restarting. ${Math.round((Date.now() - t0) / 1000)} s` };
      fwBar();
    },
    iv = setInterval(tick, 1000);
  tick();
  say('Updated. The device is starting again, and this page opens again by itself. Keep the power on.');
  // The page comes from the firmware, so it is new too
  for (let i = 0; i < 40; i++) {
    await new Promise(r => setTimeout(r, i ? 3000 : 10000));
    if (await fetch('.', { cache: 'no-store', signal: AbortSignal.timeout(2500) }).then(r => r.ok, () => false)) return location.reload();
  }
  clearInterval(iv);
  fwP = null;
  say('The device did not come back yet. If it does not in five minutes, it returns to the version before.');
}
document.addEventListener('submit', e => {
  if (e.target.id === 'ff') {
    e.preventDefault();
    return fwSend(e.target);
  }
  if (e.target.id !== 'tf') return;
  e.preventDefault();
  const u = $('#tu').value.trim(),
    pw = $('#tp').value.trim().normalize('NFC');
  const old = ($('#to')?.value || '').trim().normalize('NFC');
  document.activeElement?.blur();
  tfS = true;
  tunTx({ on: true, url: u, pw, old });
});
document.addEventListener('input', e => (tfK = e.target.closest?.('#tf') || tfK));
