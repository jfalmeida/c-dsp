# Run from the repository root: IDF_PATH=... python3 tests/t_save.py   (after t_esp.py, which says how the rest works)
"""What a save leaves in the DSP when something goes wrong: a write without an answer, the power cut, a preset changed by something else meanwhile.
And who can change the password. The ESP32 on this computer, spoken to directly, and then the page."""
import os, sys, asyncio, hashlib, json, shutil, struct
sys.path.insert(0, os.getcwd()); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from playwright.async_api import async_playwright
import t_esp as E
from t_esp import ok, until
from dsp_lab import seal, Fake
fl = lambda x: struct.pack('<f', x); on = struct.pack('<i', 2); off = struct.pack('<i', 1)
W = lambda a, v, k=0xC0: seal([9, 0x13, k, *a.to_bytes(2, 'big'), *v]); ST = lambda p, *b: seal([8, 4, 0xFF, 0xC8 + 4 * p, *b])
G = E.G; O = lambda n: 712 + 104 * n
class Usb(E.Usb):
    """refuse: addresses whose writes get no answer and are not made"""
    def __init__(self):
        super().__init__(); self.refuse = set(); usb = self; real = self.d.request
        async def request(f):
            if f[1] in (0x13, 0x30, 0x19) and (f[3] << 8 | f[4]) in usb.refuse: return None
            return await real(f)
        self.d.request = request
class Page:
    async def open(self):
        self.r, self.w = await asyncio.open_connection('127.0.0.1', E.PORT); self.n = 0
        self.w.write(b'GET /ws HTTP/1.1\r\nHost: a\r\nOrigin: http://a\r\nSec-WebSocket-Key: x\r\nUpgrade: websocket\r\n\r\n'); await self.r.readuntil(b'\r\n\r\n')
        while (await self.msg())[:13] != b'\xfb{"dsp": true': pass
        return self
    async def msg(self):
        a, n = await self.r.readexactly(2); n = struct.unpack('>H', await self.r.readexactly(2))[0] if n == 126 else n; return await self.r.readexactly(n)
    def say(self, d): self.w.write(bytes([130]) + (bytes([128 | len(d)]) if len(d) < 126 else bytes([254]) + struct.pack('>H', len(d))) + bytes(4) + d)
    async def parcel(self, *fs, p=0):
        """the answer to each frame, None where there was none"""
        self.n += 1; self.say(bytes([0xFC, 0, self.n, p]) + b''.join(fs))
        while (y := await asyncio.wait_for(self.msg(), 40))[:3] != bytes([0xFC, 0, self.n]): pass
        out, i = [], 3
        while i < len(y): out.append(y[i + 1:i + 1 + y[i]] or None); i += 1 + y[i]
        return out
    async def tun(self, **v):
        self.say(b'\xfb' + json.dumps(v).encode())
        while True:
            y = await asyncio.wait_for(self.msg(), 40)
            if y[:1] != b'\xfb' or b'"host"' not in y: continue
            y = json.loads(y[1:].decode())
            if 'err' in y or y['on'] == v['on']: return y
async def main():
    open(E.OUT, 'w'); er = []; U = Usb(); srv = await asyncio.start_server(U.serve, '127.0.0.1', 5334); q = E.bridge(); await asyncio.sleep(1); J = os.path.join(E.K, 'j0')
    U.d.mem[0xFFD8] = 0; f = lambda n: U.flash(G(n), 0)
    async def again():
        """the power goes and comes back: what was only playing is lost"""
        nonlocal q; q.kill(); q.wait(); U.d.ram.clear(); U.w and U.w.close(); await asyncio.sleep(.4); q = E.bridge(); await asyncio.sleep(.8); return await Page().open()
    try:
        P = await Page().open(); READ = seal([4, 8, 1, 58])
        r = await P.parcel(W(G(1), fl(-3)), W(G(2), fl(-4)), W(G(3), fl(-5)), ST(0, 1, 1, 1, 1)); ok('a save', r == [b'\1'] * 4 and [f(1), f(2), f(3)] == [-3, -4, -5], r); ok('  leaves nothing to do', not os.path.exists(J))
        U.refuse = {G(2)}; r = await P.parcel(W(G(1), fl(-6)), W(G(2), fl(-7)), W(G(3), fl(-8)), ST(0, 1, 1, 1, 2)); ok('one write gets no answer', r == [b'\1', None, b'\1', b'\1'], r); ok('  only that one is left to do', os.path.exists(J) and os.path.getsize(J) == 4 + 10, os.path.exists(J) and os.path.getsize(J))
        U.refuse = set(); P = await again(); ok('the power comes back: it is finished', await until(lambda: f(2) == -7) and [f(1), f(3)] == [-6, -8], [f(1), f(2), f(3)]); ok('  and forgotten', await until(lambda: not os.path.exists(J)))
        # ---- a newer value, saved alone, wins over what was left undone
        U.refuse = {G(2)}; await P.parcel(W(G(1), fl(-1)), W(G(2), fl(-20))); U.refuse = set(); r = await P.parcel(W(G(2), fl(-2))); ok('saved later, alone', r == [b'\1'] and f(2) == -2); ok('  the old one is forgotten', not os.path.exists(J))
        P = await again(); await asyncio.sleep(.5); ok('  and does not come back with the power', f(2) == -2 and f(1) == -1, f(2))
        # ---- another program changed the preset meanwhile
        U.refuse = {G(2)}; await P.parcel(W(G(1), fl(-9)), W(G(2), fl(-10)), ST(0, 1, 1, 1, 3)); U.refuse = set(); q.kill(); q.wait(); await U.d.request(W(G(2), fl(-1.5))); await U.d.request(ST(0, 9, 9, 9, 9))
        P = await again(); await asyncio.sleep(.5); ok('changed by something else: left as it is', f(2) == -1.5, f(2)); ok('  and the list is thrown away', not os.path.exists(J))
        # ---- a whole tuning goes as 80 (saved and playing). The power goes half way
        U.on_death = lambda: q.kill(); U.die_after = 3; P.say(bytes([0xFC, 0, 99, 0]) + b''.join(W(G(n), fl(-30 - n), 0x80) for n in range(8))); ok('power cut in the middle of a whole tuning', await until(lambda: q.poll() is not None)); U.die_after = None; x = [f(n) for n in range(8)]
        P = await again(); ok('  half of it was there, and the rest is finished', x[7] != -37 and await until(lambda: [f(n) for n in range(8)] == [-30 - n for n in range(8)]), x, [f(n) for n in range(8)])
        # ---- an output only starts to play if its filters got there
        await P.parcel(W(O(4), off, 0x80), W(O(5), off, 0x80)); st = lambda n: U.d.sets[0].get(O(n))
        U.refuse = {800}; r = await P.parcel(W(800, fl(.5), 0x80), W(O(4), on, 0x80)); ok('its filter did not get there: the output stays off', r == [None, None] and st(4) == off, r, st(4)); r = await P.parcel(W(O(5), on, 0x80)); ok('  nor in the next message', r == [None] and st(5) == off, r)
        U.refuse = set(); r = await P.parcel(READ, W(800, fl(.5), 0x80), W(O(4), on, 0x80)); ok('  after reading the preset again, it can', r[1:] == [b'\1', b'\1'] and st(4) == on, r)
        # finished after a power cut: the output last, whatever the order it came in
        await P.parcel(W(O(4), off, 0x80), READ); U.d.ram.clear(); U.got = []; U.die_after = 0; P.say(bytes([0xFC, 0, 98, 0]) + W(O(4), on, 0x80) + W(G(4), fl(-11), 0x80) + W(800, fl(.25), 0x80)); await until(lambda: q.poll() is not None); U.die_after = None; U.got = []
        P = await again(); await until(lambda: st(4) == on); x = [g[3] << 8 | g[4] for g in U.got if g[1] == 0x13]; ok('finishing a cut save: what plays goes last', x == [G(4), 800, O(4)], x)
        # ---- the password
        key = lambda pw, h: hashlib.pbkdf2_hmac('sha256', pw.encode(), ('c-dsp ' + h).encode(), 50000).hex().encode(); H = 'a.example'
        r = await P.tun(on=True, url=H, pw='first of them'); ok('the first password asks for nothing', r['set'] and 'err' not in r, r); r = await P.tun(on=True, url=H, pw='second of them'); ok('  nor the second, while the server took none', 'err' not in r, r)
        q.kill(); q.wait(); open(os.path.join(E.K, 'tun'), 'wb').write(struct.pack('?100s65s65s100s65s', False, H.encode(), key('correct horse', H), b'', b'', b'')); P = await again(); t = lambda: open(os.path.join(E.K, 'tun'), 'rb').read(); a = t()
        for n, v in (('no password in use', {}), ('a wrong one', {'old': 'wrong horse'})):
            r = await P.tun(on=True, url=H, pw='another horse', **v); ok('a new password with %s: refused' % n, r.get('err') == 'old' and t() == a, r)
        r = await P.tun(on=True, url='b.example', pw='another horse'); ok('  another address too', r.get('err') == 'old' and t() == a, r); r = await P.tun(on=True, url=H, pw='another horse', old=' correct horse '); ok('  with the one in use: changed', 'err' not in r and key('another horse', H) in t(), r)
        r = await P.tun(on=False); ok('  switched off without it', r['on'] is False and 'err' not in r, r)
        # ---- a site that gives its own name to this address
        S = lambda h: E.get('/', Host=h)[0]; ok('a name that a site can have: no', S('evil.example') == 403 and S('dsp-control.evil.example:80') == 403 and S('1.2.3.4.evil.example') == 403); ok('  an address, or a name of the local network: yes', all(S(h) == 200 for h in ('192.168.1.20', '10.0.0.2:80', 'localhost:%d' % E.PORT, 'dsp-control', 'dsp-control.local')))
        # ---- the page
        P.w.close()
        async with async_playwright() as p:
            b = await p.chromium.launch(); g = await b.new_page(); g.on('pageerror', lambda e: er.append(str(e))); T = lambda x: g.evaluate('x=>__t(x)', x); await g.goto('http://localhost:%d/' % E.PORT); live = lambda t=15: until(lambda: g.evaluate("document.querySelector('#st').textContent.startsWith('Live')"), t); ok('the page is live', await live())
            await T("(S.hold=60,note('set',{hold:60,cap:-12,t:Date.now()}),1)"); await P_mute(T, True); await until(lambda: T('!q.length&&!fly.length')); await T('(commit(),1)'); await until(lambda: T('!q.length&&!fly.length')); U.got = []
            await P_mute(T, False); await T("(set('outs.4.gain',-7),1)"); await until(lambda: U.plays(G(4)) == -7); await T('(commit(),1)'); await until(lambda: f(4) == -7 and st(4) == on)
            x = [g_[3] << 8 | g_[4] for g_ in U.got if g_[1] == 0x13 and not g_[2] & 0x20]; ok('saving in the page: what plays goes last', len(x) > 1 and x[-1] == O(4) and x.count(O(4)) == 1, x)
            for refuse in ({G(9)}, set()):
                U.refuse = refuse; await until(lambda: T('live()&&!!dev&&!q.length&&!fly.length')); await T('(S.mute=false,tx(fr(0x17,0)),1)'); await until(lambda: U.d.mem[0xFFDB] == 0); U.got = []; await T('(sendAll(),1)'); await g.click('#dy'); mute = lambda: U.d.mem[0xFFDB]
                ok('a whole tuning is sent muted', await until(lambda: mute() == 1)); await asyncio.sleep(6)
                w = [i for i, x in enumerate(U.got) if x[1] in (0x13, 0x30, 0x19)]; z = [i for i, x in enumerate(U.got) if x[1] == 0x17 and x[2] == 0]
                if refuse: ok('  one write without an answer: it stays muted', mute() == 1 and not z, mute(), z)
                else: ok('  all of it confirmed: the sound comes back, after the last write', mute() == 0 and len(z) == 1 and z[0] > w[-1], mute(), z, w[-1:])
            await g.click('#nav [data-v=setup]'); await g.click('[data-a=tun][data-v="1"]'); await g.wait_for_selector('#to')
            for old, want in (('wrong horse', False), ('another horse', True)):
                a = t(); await g.fill('#tp', 'a third horse'); await g.fill('#to', old); await g.click('#tf button'); await asyncio.sleep(2); ok('the form in Setup, with %s password in use: %s' % (('a wrong', 'refused'), ('the right', 'changed'))[want], (key('a third horse', H) in t()) == want and (want or t() == a))
            await b.close()
    finally: q.kill()
    x = open(E.OUT).read(); ok('no memory errors', 'Sanitizer' not in x and 'runtime error' not in x, x[x.find('ERROR'):][:2500]); ok('no page errors', not er, er[:3]); srv.close(); sys.exit(E.bad > 0)
async def P_mute(T, m): await T("(set('outs.4.on',%s),1)" % ('false' if m else 'true'))
if __name__ == "__main__": asyncio.run(main())
