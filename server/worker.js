// The meeting point on the internet. The bridge in the car (the ESP32, or dsp_lab.py) and the pages both connect to it, from inside their own networks.
// It checks who comes in, counts the pages and passes messages on. It does not know what they mean: every rule about the DSP is in the bridge,
// so the app behaves the same here and on the local network.
//
//   GET  /car    WebSocket of the bridge. "Authorization: Bearer <key>". The first bridge to arrive sets the key. The newest one keeps the place,
//                and with "X-Polite: 1" it only comes in if there is none (409).
//   POST /login  {"k": "<key>"}. Answers with a cookie that lasts a year.
//   POST /logout Takes the cookie away.
//   GET  /me     200 with a good cookie, 401 without.
//   GET  /ws     WebSocket of a page. Needs the cookie.
//
// The key is PBKDF2-SHA256 of the password, 50000 rounds, salt "c-dsp <host>", in hex. Pages and bridge work it out: the password never comes here.
// Binary messages to and from the bridge start with 2 bytes, the number of the page. Text messages:
//   server to bridge  {"pages": [numbers]}, {"key": "ok"}      bridge to server  {"key": "<new key>"}
//   server to page    {"car": true|false}                      anyone            "ping", answered with "pong"
import { DurableObject } from 'cloudflare:workers';

const PAGES = 8, BIG = 60000, QUIET = 20000, WRONG = 5, WAIT = 15 * 60000, YEAR = 365 * 86400;
const enc = new TextEncoder(), hex = b => [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join('');
const sha = async s => hex(await crypto.subtle.digest('SHA-256', enc.encode(s)));
const say = (status, o = {}, headers = {}) => Response.json(o, { status, headers: { 'Cache-Control': 'no-store', ...headers } });
const isKey = k => typeof k === 'string' && /^[0-9a-f]{64}$/.test(k);

export default {
  async fetch(req, env) {
    if (!['/car', '/login', '/logout', '/me', '/ws'].includes(new URL(req.url).pathname)) return new Response('Nothing here.', { status: 404 });
    return env.CAR.get(env.CAR.idFromName('car'), { locationHint: 'weur' }).fetch(req);
  },
};

export class Car extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.kv = ctx.storage;
    ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair('ping', 'pong'));
  }

  async fetch(req) {
    const url = new URL(req.url), path = url.pathname, up = req.headers.get('Upgrade') === 'websocket';
    const from = (req.headers.get('CF-Connecting-IP') || 'local').toLowerCase(), ip = from.includes(':') ? from.split(':').slice(0, 4).join(':') : from;
    if (path === '/car') return up ? this.bridge(req, 'car ' + ip) : say(426);  // counted apart: wrong passwords typed on a page do not keep the car out
    if (path === '/me') return say((await this.inside(req)) ? 200 : 401);
    // Another site must not be able to use the cookie of someone who is signed in here
    let origin = '';
    try { origin = new URL(req.headers.get('Origin')).host; } catch {}
    if (origin !== url.host) return say(403);
    if (path === '/login') return req.method === 'POST' ? this.login(req, ip) : say(405);
    if (path === '/logout') return req.method === 'POST' ? say(200, {}, { 'Set-Cookie': '__Host-dsp=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=Strict' }) : say(405);
    if (!up) return say(426);
    if (!(await this.inside(req))) return say(401);
    return this.page();
  }

  // ---- Who comes in
  // One try. It is counted before it is judged, so that many at the same time count as many. A bridge left somewhere with an old password sends the
  // same wrong key again and again: that is not guessing, and it must not keep out the good bridge behind the same phone
  async judge(ip, k) {
    const h = isKey(k) ? await sha(k) : '',
      id = 'f:' + ip,
      f = await this.kv.get(id),
      now = Date.now(),
      n = f && now - f.t < WAIT ? f.n : 0;
    if (n >= WRONG && f.h !== h) return 429;
    if (n >= WRONG || (n && f.h === h)) return 401;
    await this.kv.put(id, { n: n + 1, t: now, h });
    if (h !== (await this.kv.get('key'))) {
      const all = await this.kv.list({ prefix: 'f:' });
      if (all.size > 200) await this.kv.delete([...all].filter(([, v]) => now - v.t > WAIT).map(([k]) => k).slice(0, 128));
      return 401;
    }
    await this.kv.delete(id);
    return 200;
  }
  async setKey(k) {
    await this.kv.put({ key: await sha(k), sign: hex(crypto.getRandomValues(new Uint8Array(32))) });
    // What was wrong with the key before may be the right one now: the new password typed a moment too soon, or a bridge on its way to another address
    const f = [...(await this.kv.list({ prefix: 'f:' })).keys()];
    while (f.length) await this.kv.delete(f.splice(0, 128));
  }
  async mac(text) {
    const k = await crypto.subtle.importKey('raw', enc.encode(await this.kv.get('sign')), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
    return hex(await crypto.subtle.sign('HMAC', k, enc.encode(text)));
  }
  async inside(req) {
    const m = /(?:^|;\s*)__Host-dsp=(\d+)\.([0-9a-f]{64})/.exec(req.headers.get('Cookie') || '');
    return !!m && +m[1] > Date.now() / 1000 && !!(await this.kv.get('key')) && (await sha(await this.mac(m[1]))) === (await sha(m[2]));
  }
  async login(req, ip) {
    let k;
    try { k = (await req.json()).k; } catch {}
    if (!(await this.kv.get('key'))) return say(409);
    const v = await this.judge(ip, k);
    if (v !== 200) return say(v);
    const end = String(Math.floor(Date.now() / 1000) + YEAR);
    return say(200, {}, { 'Set-Cookie': `__Host-dsp=${end}.${await this.mac(end)}; Path=/; Max-Age=${YEAR}; Secure; HttpOnly; SameSite=Strict` });
  }

  // ---- The bridge
  async bridge(req, ip) {
    const k = (req.headers.get('Authorization') || '').replace(/^Bearer /, '');
    if (!isKey(k)) return say(401);
    if (!(await this.kv.get('key'))) await this.setKey(k);
    else {
      const v = await this.judge(ip, k);
      if (v !== 200) return say(v === 401 ? 403 : v);
    }
    this.sweep();
    if (req.headers.get('X-Polite') && this.live('car').length) return say(409);
    for (const w of this.ctx.getWebSockets('car')) this.drop(w, 4000, 'another bridge took its place');
    const [a, b] = Object.values(new WebSocketPair());
    this.ctx.acceptWebSocket(b, ['car']);
    b.serializeAttachment({ t: Date.now() });
    this.tellCar();
    this.tellPages();
    return new Response(null, { status: 101, webSocket: a });
  }

  // ---- The pages
  async page() {
    this.sweep();
    const on = this.live('page');
    if (on.length >= PAGES) return say(503);
    let id;
    do id = 1 + crypto.getRandomValues(new Uint16Array(1))[0] % 65534; while (on.some(w => w.deserializeAttachment().id === id));
    const [a, b] = Object.values(new WebSocketPair());
    this.ctx.acceptWebSocket(b, ['page']);
    b.serializeAttachment({ id, t: Date.now() });
    b.send(JSON.stringify({ car: this.live('car').length > 0 }));
    this.tellCar();
    if (!(await this.kv.getAlarm())) await this.kv.setAlarm(Date.now() + 10000);
    return new Response(null, { status: 101, webSocket: a });
  }

  live(tag) { return this.ctx.getWebSockets(tag).filter(w => w.readyState === WebSocket.OPEN && !w.deserializeAttachment()?.gone); }
  drop(w, code, why) {
    w.serializeAttachment({ ...w.deserializeAttachment(), gone: true });
    try { w.close(code, why); } catch {}
  }
  tellCar() {
    const m = JSON.stringify({ pages: this.live('page').map(w => w.deserializeAttachment().id) });
    for (const w of this.live('car')) w.send(m);
  }
  tellPages() {
    const m = JSON.stringify({ car: this.live('car').length > 0 });
    for (const w of this.live('page')) w.send(m);
  }
  // Whoever loses the network does not say goodbye. Both sides ask "ping" every few seconds: who stopped is dropped
  sweep() {
    const out = { car: 0, page: 0 };
    for (const tag of ['car', 'page']) for (const w of this.live(tag)) {
      const t = Math.max(w.deserializeAttachment().t, +(this.ctx.getWebSocketAutoResponseTimestamp(w) || 0));
      if (Date.now() - t > QUIET) { this.drop(w, 4002, 'went silent'); out[tag]++; }
    }
    if (out.page) this.tellCar();
    if (out.car) this.tellPages();
  }
  async alarm() {
    this.sweep();
    if (this.live('page').length) await this.kv.setAlarm(Date.now() + 10000);
  }

  // ---- What passes through. Nothing is kept for later: with no bridge, what a page sends is lost and the page is told
  async webSocketMessage(w, m) {
    if (w.deserializeAttachment()?.gone) return;
    const car = this.ctx.getTags(w).includes('car');
    if (typeof m === 'string') {
      if (!car) return;
      let k;
      try { k = JSON.parse(m).key; } catch {}
      if (!isKey(k)) return;
      await this.setKey(k);
      for (const p of this.live('page')) this.drop(p, 4001, 'the password changed');
      w.send('{"key":"ok"}');
      return this.tellCar();
    }
    if (m.byteLength > BIG) return;
    if (car) {
      if (m.byteLength < 3) return;
      const id = new DataView(m).getUint16(0);
      this.live('page').find(p => p.deserializeAttachment().id === id)?.send(m.slice(2));
      return;
    }
    const [to] = this.live('car');
    if (!to) return w.send('{"car":false}');
    const o = new Uint8Array(m.byteLength + 2);
    new DataView(o.buffer).setUint16(0, w.deserializeAttachment().id);
    o.set(new Uint8Array(m), 2);
    to.send(o);
  }
  async webSocketClose(w, code) {
    this.left(w);
    try { w.close(code >= 1000 && code < 5000 && ![1004, 1005, 1006, 1015].includes(code) ? code : 1000); } catch {}
  }
  async webSocketError(w) { this.left(w); }
  left(w) {
    if (w.deserializeAttachment()?.gone) return;
    w.serializeAttachment({ ...w.deserializeAttachment(), gone: true });
    if (this.ctx.getTags(w).includes('car')) this.tellPages(); else this.tellCar();
  }
}
