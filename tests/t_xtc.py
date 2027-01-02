# Run from the repository root: IDF_PATH=... python3 tests/t_xtc.py [esp | lab]   (without one: both)
"""Crosstalk cancelling: the two sets of filters kept by the bridge, and the key in the Meters page that changes from one to the other. With the two bridges,
the one of the ESP32 (esp32/host) and dsp_lab.py, and the simulated DSP behind, as if on USB. Then what can go wrong: the power at any moment, a DSP that
refuses, filters that somebody else wrote, Dirac off, the remote."""
import os, sys, asyncio, json, struct, subprocess, tempfile, time
WHICH = [a for a in sys.argv[1:] if a in ('esp', 'lab')] or ['esp', 'lab']
sys.path.insert(0, os.getcwd()); sys.argv = ['x']
from playwright.async_api import async_playwright
import dsp_lab
from dsp_lab import Fake, seal, split_frames
HERE = os.path.dirname(os.path.abspath(__file__)); O = os.path.join(HERE, 'out'); os.makedirs(O, exist_ok=True); PORT = 8080
bad = 0
def ok(t, x, *m):
    global bad; bad += not x; print(('ok   ' if x else 'DIFF ') + t, *([] if x else m), flush=True)
W = lambda b: b[3] << 8 | b[4]
class Usb:
    """The simulated DSP on the USB. die: the power goes after that many writes of filters. refuse: writes to these addresses are not taken."""
    def __init__(self): self.d = Fake(); self.w = None; self.die = None; self.knob = 0; self.deaf = 0; self.refuse = range(0); self.got = []; self.on_death = None
    def turn(self, p): self.d.mem[0xFFD8] = p; self.d.play = p; self.d.ram = {**self.d.dirac(p), **self.d.sets[p]}   # the knob: another preset, and what was in its flash plays
    async def serve(self, r, w):
        await r.readline()
        if self.w: w.write(b'NO\n'); return w.close()
        await self.d.open(None); self.w = w; w.write(b'OK\n')
        try:
            while True:
                f = split_frames(await r.readexactly(64))[0][0]; self.got.append((time.time(), f))
                if self.knob and f[1] == 0x13 and W(f) > 1975:
                    self.knob -= 1
                    if not self.knob: self.turn(1)
                if self.die is not None and f[1] in (0x13, 0x17, 4):
                    if not self.die: self.die = None; self.on_death(); return
                    self.die -= 1
                if f[1:3] == b'\x17\0' and time.time() < self.deaf: continue   # does not take the sound back
                y = b'\xff' if f[1] == 0x13 and W(f) in self.refuse else await self.d.request(f)
                if y: w.write(y[:63].ljust(63, b'\xa5') + b'\x07')
        except (EOFError, OSError, IndexError): pass
        finally: self.w = None; w.close()
    def flash(self, a, p=0): return self.d.sets[p].get(a) or (self.d.dirac(p).get(a) if a > 1975 else None) or bytes(4)
    def plays(self, a): return self.d.word(a)
async def until(f, t=6):
    for _ in range(int(t * 40)):
        x = f()
        if asyncio.iscoroutine(x): x = await x
        if x: return True
        await asyncio.sleep(.025)
    return False
SIDE, CROSS = (0, 1), (3, 4)
GATES = [16 + 8 * i + c + k for k in (72, 144, 0) for i, c in zip((0, 1), CROSS)]   # the input of each crossed channel: gain, polarity, open
FILTERS = [(1976 + 833 * d + o, n) for d in SIDE for o, n in ((683, 150),)] + [(1976 + 833 * d + o, n) for d in SIDE for o, n in ((3, 1), (6, 1), (43, 640))]   # the biquads first
I, F = lambda x: struct.pack('<i', x), lambda x: struct.pack('<f', x)
def pair(U, t=1234, p=0):
    off = {a + k: U.flash(a + k, p) for a, n in FILTERS for k in range(n)}; off.update({a: F(0) for a in GATES[:2]} | {a: I(0) for a in GATES[2:4]} | {a: I(1) for a in GATES[4:]})
    on = {a: F(round(.3 * __import__('math').sin(a), 4)) for a in off if a > 1975}; on.update({a + k: F(-3.5) for a, n in FILTERS if n == 1 for k in (0,)}); on.update({1976 + 833 * d + 6: I(40) for d in SIDE})
    on.update({a: F(-1) for a in GATES[:2]} | {a: I(0) for a in GATES[2:4]} | {a: I(2) for a in GATES[4:]})
    b = bytes([1, *SIDE, *CROSS]) + struct.pack('<I', t)
    for a, n in FILTERS + [(a, 1) for a in GATES]: b += struct.pack('>HH', a, n) + b''.join(off[a + k] for k in range(n)) + b''.join(on[a + k] for k in range(n))
    return b, off, on
def ws(d): n = len(d); return bytes([130]) + (bytes([128 | n]) if n < 126 else bytes([254]) + struct.pack('>H', n)) + bytes(4) + d
async def hand(d, t=4):
    """as car-tune does: a program on the same network"""
    r, w = await asyncio.open_connection('127.0.0.1', PORT); w.write(b'GET /ws HTTP/1.1\r\nHost: a.local\r\nOrigin: http://a.local\r\nSec-WebSocket-Key: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\n\r\n'); await r.readuntil(b'\r\n\r\n')
    async def go():
        sent = False
        while True:
            _, n = await r.readexactly(2); n = struct.unpack('>H', await r.readexactly(2))[0] if n == 126 else n; m = await r.readexactly(n)
            if m[:13] == b'\xfb{"dsp": true' and not sent: sent = True; w.write(ws(d))
            if m[:1] == b'\xfa' and b'kept' in m: return json.loads(m[1:])['kept']
    try: return await asyncio.wait_for(go(), t)
    except (asyncio.TimeoutError, EOFError): return None
    finally: w.close()
async def trial(kind, b):
    print('== ' + kind); D = tempfile.mkdtemp(); K = os.path.join(D, 'keep'); os.makedirs(K); OUT = os.path.join(O, 'xtc_%s.txt' % kind); open(OUT, 'w'); er = []
    dsp_lab.LEARNED = dsp_lab.STATE = os.path.join(D, 'none'); U = Usb(); srv = await asyncio.start_server(U.serve, '127.0.0.1', 5334); page_ = os.path.join(HERE, 'test.html')
    def bridge():
        c = [os.path.join(HERE, '..', 'esp32', 'host', 'bridge'), str(PORT), K, page_] if kind == 'esp' else [sys.executable, '-u', 'dsp_lab.py', 'real', '--write', '--no-browser', '--port', str(PORT)]
        return subprocess.Popen(c, stdout=open(OUT, 'a'), stderr=subprocess.STDOUT, env=dict(os.environ, DSP_LAB_PAGE=page_, DSP_LAB_USBHOST='/bin/cat', DSP_LAB_PAIRS=K, DSP_LAB_TUNNEL=os.path.join(D, 'tunnel.json')))
    q = bridge(); T = lambda g, x: g.evaluate('x=>__t(x)', x)
    async def page(w=1180, h=820):
        for _ in range(100):
            try: (await asyncio.open_connection('127.0.0.1', PORT))[1].close(); break
            except OSError: await asyncio.sleep(.05)
        g = await (await b.new_context(viewport={'width': w, 'height': h}, color_scheme='dark')).new_page(); g.on('pageerror', lambda e: er.append(str(e))); g.set_default_timeout(6000); await g.goto('http://localhost:%d/' % PORT)
        await g.click('#nav [data-v=meters]'); ok('live', await until(lambda: T(g, 'live()&&!!dev'), 20)); return g
    key = lambda g: g.evaluate("()=>{const e=document.querySelector('[data-a=xtc]');return e?e.getAttribute('aria-pressed')+(e.disabled?' grey':''):''}")
    shows = lambda g, s, t=8: until(lambda: is_(key(g), s), t)
    async def is_(x, s): return await x == s
    def has(s, f): return [a for a in s if f(a) != s[a]]
    async def key_in(g): return await key(g) in ('true', 'false')
    idle = lambda: U.d.mem[0xFFDB] == 0
    try:
        A = await page(); await asyncio.sleep(1); ok('no pair: no key', await key(A) == '')
        P, off, on = pair(U); was = dict(U.d.sets[0])
        for t, x in (('cut short', P[:-3]), ('a channel twice', bytes([1, 0, 0, 3, 4]) + P[5:]), ('another address', P[:9] + struct.pack('>H', 712) + P[11:]), ('not a number', P[:13] + b'\0\0\xc0\x7f' + P[17:]), ('empty pair', P[:9]), ('an output', P + struct.pack('>HH', 712, 1) + I(1) + I(2))): ok('refused: ' + t, await hand(b'\xfa\2\0' + x) is False)
        ok('  preset 9 too', await hand(b'\xfa\2\x09' + P) is False); ok('a good one is kept', await hand(b'\xfa\2\0' + P) is True); ok('the key is there, and off', await shows(A, 'false'), await key(A)); ok('  nothing was written', U.d.sets[0] == was)
        B = await page(390, 844); ok('another page has it too', await shows(B, 'false')); await B.screenshot(path=os.path.join(O, 'xtc_phone.png')); await A.screenshot(path=os.path.join(O, 'xtc_off.png'))
        miss = await T(A, "[...document.querySelectorAll(TS)].filter(e=>e.getClientRects().length&&!e.disabled&&!tipFor(e)).map(e=>e.outerHTML.slice(0,90)).join()"); ok('  with a description', not miss, miss)
        # ---- on
        U.got = []; t0 = time.time(); await A.click('[data-a=xtc]'); ok('pressed: on, in both pages', await shows(A, 'true') and await shows(B, 'true')); await asyncio.sleep(1)
        ok('  it plays', not has(on, U.plays), has(on, U.plays)[:5]); ok('  it is saved', not has(on, U.flash), has(on, U.flash)[:5]); ok('  nothing else changed', {a: v for a, v in U.d.sets[0].items() if a not in on and v != was.get(a, bytes(4))} == {})
        g = [(t, f) for t, f in U.got if f[1] in (0x13, 0x17)]; m = [i for i, (t, f) in enumerate(g) if f[1] == 0x17]; ok('  muted only while what plays changes', len(m) == 2 and m[0] == 0 and g[0][1][2] == 1 and g[m[1]][1][2] == 0 and all(f[2] == 0xA0 for _, f in g[1:m[1]]) and all(f[2] == 0x40 for _, f in g[m[1] + 1:]), m, len(g))
        last = max(t for t, f in g[1:m[1]] if W(f) > 1975 and (W(f) - 1976) % 833 > 682); ok('  0.2 s muted after the last biquad', g[m[1]][0] - last >= .199, g[m[1]][0] - last)
        bq = [f for _, f in g[1:m[1]] if W(f) > 1975 and (W(f) - 1976) % 833 > 682]; ok('  the biquads are emptied first, and go whole', len(bq) == 60 and not any(any(f[5:f[0]]) for f in bq[:30]) and all((W(f) - 1976 - 683) % 833 % 5 == 0 and (f[0] - 5) % 20 == 0 for f in bq), len(bq))
        ok('  the crossed channels open last', [W(f) for _, f in g[1:m[1]]][-6:] == GATES and min(W(f) for _, f in g[1:m[1] - 6]) > 1975); print('     %d writes muted, %.0f ms here; %d after' % (m[1] - 1, 1000 * (g[m[1]][0] - g[0][0]), len(g) - m[1] - 1))
        ok('  the pages show the crossed channels open', await until(lambda: T(A, 'C().rt[0][3].on&&C().rt[1][4].on')) and await until(lambda: T(B, 'C().rt[0][3].on&&C().rt[1][4].on'))); ok('  and nothing to save', not await T(A, 'uns') and not await T(B, 'uns')); ok('  one stamp more', U.d.mem[0xFFC8:0xFFCC] != bytes(4))
        await A.screenshot(path=os.path.join(O, 'xtc_on.png')); C = await page(); ok('a page that arrives later knows', await shows(C, 'true')); await C.close()
        # ---- Dirac off: the crossed ones would play one side in the other
        gate = lambda f: [f(a)[0] for a in GATES[4:]]
        await T(A, '(A.dirac(),1)'); ok('Dirac off: the key is grey', await shows(A, 'true grey') and await shows(B, 'true grey')); ok('  the crossed ones do not play, and that is not saved', await until(lambda: gate(U.plays) == [1, 1]) and gate(U.flash) == [2, 2])
        fs = [f for _, f in U.got]; z = max(i for i, f in enumerate(fs) if f[1] == 0x3F); ok('  closed before Dirac goes', W([x for x in fs[:z] if x[1] == 0x13][-1]) in GATES and fs[z][2] == 1)
        await T(A, '(ws.send(Uint8Array.from([250,1,0,0])),1)'); await asyncio.sleep(.5); ok('  asking anyway does nothing', not has(on, U.flash))
        await T(A, '(A.dirac(),1)'); ok('Dirac on: they play again', await until(lambda: gate(U.plays) == [2, 2]) and await shows(A, 'true'))
        U.d.mem[0xFFE0] = 1; ok('Dirac off at the remote: they close', await until(lambda: gate(U.plays) == [1, 1])); U.d.mem[0xFFE0] = 0; ok('  and open', await until(lambda: gate(U.plays) == [2, 2])); await shows(A, 'true')
        # ---- a change that waits to be saved, and mute
        await T(A, "(S.hold=60,note('set',{hold:60,cap:-12,t:Date.now()}),set('outs.2.gain',-6.5),1)"); await until(lambda: U.plays(714 + 208) == F(-6.5)); await A.click('[data-a=xtc]'); ok('off', await shows(A, 'false')); await asyncio.sleep(1)
        ok('  exactly the base, playing and saved', not has(off, U.plays) and not has(off, U.flash), has(off, U.plays)[:4], has(off, U.flash)[:4]); ok('  a change that waited is there', U.flash(714 + 208) == F(-6.5) == U.plays(714 + 208) and await T(A, 'C().outs[2].gain') == -6.5)
        await T(A, '(A.mute(),1)'); await until(lambda: not idle()); U.got = []; await A.click('[data-a=xtc]'); await shows(A, 'true'); await asyncio.sleep(.6); ok('muted by hand: stays muted', not idle() and not any(f[1] == 0x17 for _, f in U.got)); await T(A, '(A.mute(),1)'); await until(idle)
        for i in range(5): await T(A, '(ws.send(Uint8Array.from([250,1,0,%d])),1)' % (i % 2))
        ok('many in a row: the last one counts', await until(lambda: idle() and not has(off, U.flash) and not has(off, U.plays), 12) and await shows(A, 'false'))
        # ---- another preset
        await T(A, '(A.preset({i:1}),1)'); await asyncio.sleep(.4); await T(A, "($('#dlg').open&&$('#dy').click(),1)"); ok('a preset without it: no key', await until(lambda: T(A, 'S.p===1&&!!dev')) and await shows(A, '')); await T(A, '(ws.send(Uint8Array.from([250,1,0,1])),1)'); await asyncio.sleep(.4); ok('  and a late press for the other one does nothing', not has(off, U.flash))
        await T(A, '(A.preset({i:0}),1)'); await asyncio.sleep(.4); await T(A, "($('#dlg').open&&$('#dy').click(),1)"); ok('back: the key again', await shows(A, 'false'))
        # ---- a DSP that says no
        U.refuse = range(2300, 2400); await A.click('[data-a=xtc]'); ok('filters refused: it says so', await until(lambda: T(A, "$('#toast').textContent.includes('did not take')"))); ok('  plays what it had, with sound', not has(off, U.plays) and not has(off, U.flash) and idle() and await shows(A, 'false')); U.refuse = range(0)
        # ---- and one that does not answer when it is time for the sound to come back: it is asked again until it does
        for to, s in (('true', on), ('false', off)):
            U.deaf = time.time() + 5; await A.click('[data-a=xtc]'); ok('no answer to the end of the mute', await until(lambda: not idle())); ok('  the sound comes back later', await until(idle, 12) and time.time() > U.deaf and await shows(A, to) and await until(lambda: not has(s, U.flash) and not has(s, U.plays)))
        for to, s in (('true', on), ('false', off)):
            U.deaf = time.time() + 99; await A.click('[data-a=xtc]'); ok('no answer, and the bridge starts again', await until(lambda: not idle())); await until(lambda: not has(s, U.flash)); await asyncio.sleep(1.5); q.kill(); q.wait(); U.deaf = 0; ok('  still muted', not idle()); q = bridge(); ok('  the sound comes back', await until(idle, 12)); ok('  all there', await until(lambda: shows(A, to), 12) and not has(s, U.flash) and not has(s, U.plays))
        U.deaf = time.time() + 3; await A.click('[data-a=xtc]'); await until(lambda: not idle()); await asyncio.sleep(.8); await T(A, '(S.mute=false,A.mute(),1)'); await asyncio.sleep(4); ok('muted by hand while it waits: it stays muted', not idle()); U.d.mem[0xFFDB] = 0
        await shows(A, 'true'); await until(lambda: not has(on, U.flash)); await A.click('[data-a=xtc]'); await shows(A, 'false'); await until(lambda: not has(off, U.flash))
        # ---- somebody else's filters
        x = seal([9, 0x13, 0x40, *(2100).to_bytes(2, 'big'), *F(.77)]); y = seal([9, 0x13, 0x40, *(2100).to_bytes(2, 'big'), *off[2100]])
        await T(A, '(ws.send(Uint8Array.from(%s)),1)' % list(x)); ok('another filter in the DSP: no key', await shows(A, '')); await T(A, '(ws.send(Uint8Array.from(%s)),1)' % list(y)); ok('  the old one back: the key too', await shows(A, 'false'))
        # ---- the knob away and back while it compares, before any page sees it: the key must come back
        U.d.lag = .003; n0 = len(U.got); ok('kept again', await hand(b'\xfa\2\0' + P) is True); await until(lambda: sum(f[1] == 0x3D for _, f in U.got[n0:]) > 20); U.turn(1); await asyncio.sleep(.08); U.turn(0); U.d.lag = 0; await asyncio.sleep(1.5); ok('  the key is back', await until(lambda: key_in(A), 8), await key(A))
        # ---- the knob goes to another preset meanwhile. What was asked for the first one must never be written in the second
        for n in (30, 150, 200, 260):
            two = dict(U.d.sets[1]); U.knob = n; await T(A, '(A.xtc(),1)'); ok('the knob after %d writes: the other preset is safe' % n, await until(lambda: T(A, 'S.p===1&&!!dev'), 12)); await asyncio.sleep(1.2)
            odd = [a for a in {**U.d.sets[1], **two} if U.d.sets[1].get(a, U.d.dirac(1).get(a)) != two.get(a, U.d.dirac(1).get(a))]; ok('  nothing of the first is left in it', not [a for a in odd if a > 1975], odd[:5]); ok('  it plays what it has, with sound', idle() and not [a for a in U.d.ram if a > 1975 and U.d.ram[a] != U.flash(a, 1)])
            await T(A, '(A.preset({i:0}),1)'); await asyncio.sleep(.4); await T(A, "($('#dlg').open&&$('#dy').click(),1)"); ok('  back in the first: one set, whole', await until(lambda: any(not has(s, U.flash) and not has(s, U.plays) for s in (on, off)) and idle(), 12)); await until(lambda: key_in(A)); await asyncio.sleep(.3)
            if (await key(A)).startswith('true'): await A.click('[data-a=xtc]')
            ok('  and off again', await shows(A, 'false')); await asyncio.sleep(.8)
        # ---- the power, at any moment. both: the DSP too; if not, only the bridge, and the DSP goes on as it was left, muted
        for g in (A, B): await g.close()
        now = False; log = []   # the writes: 1 that mutes, 162 that play, 1 with the sound back, 132 to the flash and the stamp
        for both, n in [(True, 1), (True, 60), (True, 160), (True, 180), (True, 240), (True, 295), (True, 296), (False, 3), (False, 70), (False, 163), (False, 240)]:
            A = await page(); await shows(A, str(now).lower())
            def death():
                q.kill(); q.wait()
                if both: U.d.ram.clear()
            U.on_death = death; U.die = n; await T(A, '(A.xtc(),1)'); dead = await until(lambda: q.poll() is not None); U.die = None; to = [off, on][not now]; old = [off, on][now]
            half = (len(has(to, U.flash)), len(has(old, U.flash))); await A.close(); await asyncio.sleep(.1); q = bridge(); A = await page(); r = await until(lambda: idle() and any(not has(s, U.flash) and not has(s, U.plays) for s in (on, off)), 12); now = not has(on, U.flash)
            log.append((both, n, half)); ok('power cut after %d writes%s: whole again, with sound' % (n, '' if both else ', only the bridge'), dead and r and await shows(A, str(now).lower()), dead, r, half, await key(A)); await A.close()
        ok('  some were really half way', sum(a > 0 < b for _, _, (a, b) in log) >= 3, log)
        if kind == 'esp':   # the car starts again after a cut half way, and nobody opens the app
            A = await page(); await shows(A, str(now).lower()); U.on_death = lambda: (q.kill(), q.wait()); U.die = 60; await T(A, '(A.xtc(),1)'); dead = await until(lambda: q.poll() is not None); U.die = None; await A.close(); mute = not idle(); q = bridge()
            ok('no page open: whole again, and with sound', await until(lambda: idle() and any(not has(s, U.flash) and not has(s, U.plays) for s in (on, off)), 15) and dead and mute, dead, mute, idle()); now = not has(on, U.flash); ok('  and then the USB is let go', await until(lambda: 'let go' in open(OUT).read()[-400:], 15))
        ok('no list left behind', not [k for k in os.listdir(K) if k[0] in 'yh'], os.listdir(K)); A = await page(); ok('forgotten when asked', await hand(b'\xfa\2\0') is True and await shows(A, ''))
    finally: q.kill(); q.wait(); srv.close()
    x = open(OUT).read(); ok('no faults in the bridge', 'Sanitizer' not in x and 'runtime error' not in x and 'Traceback' not in x, x[x.find('Traceback'):][:2000]); ok('no page errors', not er, er[:3]); await A.context.close()
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for k in WHICH: await trial(k, b)
        await b.close()
    sys.exit(bad > 0)
if __name__ == "__main__": asyncio.run(main())
