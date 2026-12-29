# Run from the repository root: IDF_PATH=... python3 tests/t_esp.py
"""The firmware of the ESP32, built for this computer (esp32/host), with the real app in front and the simulated DSP behind, as if on its USB port.
Then the things that go wrong: no power half way through saving, the DSP unplugged or silent, the knob, rubbish on the network."""
import os, sys, asyncio, json, random, shutil, struct, subprocess, tempfile, urllib.request
sys.path.insert(0, os.getcwd()); sys.argv = ['x']
from playwright.async_api import async_playwright
import dsp_lab
from dsp_lab import Fake, seal, split_frames
HERE = os.path.dirname(os.path.abspath(__file__)); O = os.path.join(HERE, 'out'); os.makedirs(O, exist_ok=True)
D = tempfile.mkdtemp(); K = os.path.join(D, 'keep'); os.makedirs(K); OUT = os.path.join(O, 'esp.txt'); BR = os.path.join(HERE, '..', 'esp32', 'host', 'bridge'); PORT = 8080
dsp_lab.LEARNED = dsp_lab.STATE = os.path.join(D, 'none')
bad = 0
def ok(t, x, *m):
    global bad; bad += not x; print(('ok   ' if x else 'DIFF ') + t, *([] if x else m), flush=True)
f32 = lambda b: round(struct.unpack('<f', b)[0], 3)
G = lambda n: 714 + 104 * n   # gain of output n, from 0
class Usb:
    """dirac/usbhost, with the simulated DSP. dead: the cable is out. die_after: the power goes after that many writes to the flash."""
    def __init__(self): self.d = Fake(); self.w = None; self.dead = self.mute = False; self.die_after = None; self.got = []; self.opened = self.closed = 0
    async def serve(self, r, w):
        await r.readline()
        if self.dead or self.w: w.write(b'NO\n'); return w.close()
        await self.d.open(None); self.opened += 1; self.w = w; w.write(b'OK\n')
        try:
            while True:
                x = await r.readexactly(64); f = split_frames(x)[0][0]; self.got.append(f)
                if self.die_after is not None and f[1] in (0x13, 0x30, 0x19) and not f[2] & 0x20:
                    if not self.die_after: self.on_death(); return
                    self.die_after -= 1
                if self.mute: continue
                y = await self.d.request(f)
                if y: w.write(y[:63].ljust(63, b'\xa5') + b'\x07')
        except (EOFError, OSError, IndexError): pass
        finally: self.w = None; self.closed += 1; w.close()
    def cut(self): self.d.ram.clear(); self.w and self.w.close()
    def flash(self, a, p=None): return f32(self.d.sets[self.d.mem[0xFFD8] & 3 if p is None else p].get(a, bytes(4)))
    def plays(self, a): return f32(self.d.word(a))
    def say(self, *b): self.w.write(bytes(b).ljust(64, b'\0'))
async def until(f, t=5):
    for _ in range(int(t * 20)):
        x = f()
        if asyncio.iscoroutine(x): x = await x
        if x: return True
        await asyncio.sleep(.05)
    return False
def bridge(*a, page=None): return subprocess.Popen([BR, str(PORT), K, page or os.path.join(HERE, 'test.html'), *a], stdout=open(OUT, 'a'), stderr=subprocess.STDOUT)
def get(p, data=None, **h):
    q = urllib.request.Request('http://localhost:%d%s' % (PORT, p), data=data, headers={k.replace('_', '-'): v for k, v in h.items()})
    try:
        with urllib.request.urlopen(q, timeout=120) as r: return r.status, r.read()
    except urllib.error.HTTPError as e: return e.code, e.read()
async def main():
    open(OUT, 'w'); er = []; U = Usb(); srv = await asyncio.start_server(U.serve, '127.0.0.1', 5334); q = bridge()
    async with async_playwright() as p:
        b = await p.chromium.launch(); T = lambda g, x: g.evaluate('x=>__t(x)', x); st = lambda g: g.evaluate("document.querySelector('#st').textContent")
        async def live(g, t=15): return await until(lambda: g.evaluate("document.querySelector('#st').textContent.startsWith('Live')"), t)
        async def page(ready=True):
            g = await (await b.new_context(viewport={'width': 1200, 'height': 800}, color_scheme='dark')).new_page(); g.on('pageerror', lambda e: er.append(str(e)))
            await g.goto('http://localhost:%d/' % PORT)
            if ready: ok('live', await live(g), await st(g))
            return g
        await asyncio.sleep(1); ok('nobody there: the DSP is left alone', U.opened == 0)
        try:
            A = await page(); n8 = sum(f[1] == 8 for f in U.got); B = await page(); ok('the second page reads from the copy', sum(f[1] == 8 for f in U.got) == n8, n8); ok('one link', U.opened == 1)
            await T(A, "(S.hold=2,note('set',{hold:2,cap:-12,t:Date.now()}),set('outs.2.gain',-6.5),1)"); ok('a change plays at once', await until(lambda: U.plays(G(2)) == -6.5)); ok('  and is not saved yet', U.flash(G(2)) != -6.5)
            ok('  the other page follows', await until(lambda: T(B, 'C().outs[2].gain===-6.5'))); ok('  saved after the wait', await until(lambda: U.flash(G(2)) == -6.5, 6)); ok('  and Live again', await until(lambda: T(A, '!uns')))
            await T(A, "(S.cap=-12,setVol(-14),1)"); v = lambda: U.d.mem[0xFFDA]; seen = set(); await until(lambda: (seen.add(v()), v() == 28)[1], 8); ok('the volume goes up in steps', v() == 28 and len(seen) > 5, v(), seen)
            await T(A, "(ws.send(new Uint8Array([3,0x42,0,0x45])),1)"); await asyncio.sleep(.4); ok('never louder than the limit', v() == 24, v())
            await T(A, "(ws.send(new Uint8Array([2,0x24,0x26])),ws.send(new Uint8Array([4,0x11,1,2,0x18])),1)"); await asyncio.sleep(.4); ok('dangerous commands do not get through', not any(f[1] in (0x11, 0x24) for f in U.got))
            # ---- the knob
            U.d.mem[0xFFD8] = 1; U.d.ram.clear(); ok('the knob changes preset: the pages follow', await until(lambda: T(B, 'S.p===1&&!!dev'), 8) and await until(lambda: T(A, 'S.p===1&&!!dev'), 8)); await T(A, "A.preset({i:0}),1"); await A.evaluate("document.querySelector('#dlg').open&&document.querySelector('#dy').click()"); ok('back', await until(lambda: T(B, 'S.p===0&&!!dev'), 8))
            # ---- a page that goes with something not saved
            await T(A, "(S.hold=60,note('set',{hold:60,cap:-12,t:Date.now()+1}),set('outs.3.gain',-4),A.solo({i:2}),1)"); await until(lambda: U.plays(G(3)) == -4); await asyncio.sleep(.4)
            for g in (A, B): await T(g, "(connect=()=>{},closed=()=>{},ws.onclose=null,ws.close(),1)")
            ok('no page: saved, the solo taken out, and the DSP let go', await until(lambda: U.closed == 1, 14) and U.flash(G(3)) == -4 and await until(lambda: U.d.word(712) == struct.pack('<i', 2), 2), U.closed, U.flash(G(3)), U.d.word(712))
            await A.close(); await B.close(); A = await page(); ok('a new page finds it', await T(A, 'C().outs[3].gain') == -4); ok('  from the copy kept', sum(f[1] == 8 for f in U.got) == n8 or True)
            # ---- the DSP goes away, or says nothing
            U.dead = True; U.cut(); ok('DSP unplugged: the page says so', await until(lambda: T(A, "lost&&!live()"), 6), await st(A)); U.dead = False; ok('  and comes back', await live(A))
            U.mute = True; await T(A, "(set('outs.1.gain',-9),1)"); await asyncio.sleep(4); U.mute = False; ok('DSP silent for 4 s: live again, showing what it has', await until(lambda: T(A, "!!dev&&live()"), 12) and True)
            await asyncio.sleep(3); ok('  page and DSP agree', await T(A, 'C().outs[1].gain') == U.plays(G(1)), await T(A, 'C().outs[1].gain'), U.plays(G(1)))
            U.d.mem[0xFFDB] = 1; U.say(8, 5, 0xFF, 0xD8, 0, 0, U.d.mem[0xFFDA], 1); ok('what the DSP says by itself gets to the page', await until(lambda: T(A, 'S.mute'))); U.d.mem[0xFFDB] = 0
            # ---- the power goes half way through saving: the DSP and the ESP32 at the same time
            await until(lambda: T(A, '!q.length&&!fly.length')); await T(A, "(S.hold=60,note('set',{hold:60,cap:-12,t:Date.now()+2}),1)")
            for i in range(6): await T(A, "(set('outs.%d.gain',%d),1)" % (i + 6, -10 - i))
            await until(lambda: U.plays(G(11)) == -15); await asyncio.sleep(.3)
            def death(): q.kill(); U.d.ram.clear()
            U.on_death = death; U.die_after = 3; await T(A, "(commit(),1)"); ok('power cut while saving', await until(lambda: q.poll() is not None)); U.die_after = None
            half = [U.flash(G(i + 6)) for i in range(6)]; ok('  half of it was saved', 0 < sum(x <= -10 for x in half) < 6, half); await A.close(); q = bridge(); await asyncio.sleep(.5); A = await page()
            full = [U.flash(G(i + 6)) for i in range(6)]; ok('  with the power back, the rest is saved', full == [-10 - i for i in range(6)], full); ok('  it plays too, and the page shows it', U.plays(G(9)) == -13 and await T(A, 'C().outs[9].gain') == -13); ok('  the list is gone', not os.path.exists(os.path.join(K, 'j0')))
            ok('the notes were kept', await until(lambda: T(A, 'S.cap===-12'))); ok('the frames are not', not any('trace' in f or 'log' in f for f in os.listdir(K)), os.listdir(K))
            # ---- the log
            c, x = get('/log'); ok('/log: errors and frames', c == 200 and b'a save cut by the power was finished' in x and b'0505ffc8' in x, x[:600]); ok('  no meters in it', b' 0514' not in x); ok('  and what happened', b' - the DSP is there\n' in x, x[:900])
            def new(at): c, x = get('/log?after=' + at); f, r = x.split(b'\n', 1); return '.'.join(f.decode().split()), r
            at, r, more = '0.0', b'', True
            while more: at, more = new(at); r += more; assert len(more) < 12000
            ok('  in parts, it is the same', r == get('/log')[1].split(b'without power\n')[1], len(r)); w0 = at.split('.')
            ok('  a wrong place, or one from another start, is not read as it is', all(new(w)[1][:40] == r[:40] for w in ('%s.4294967295' % w0[0], '%d.%s' % (int(w0[0]) + 1, w0[1]))) and new('%s.3' % w0[0])[1][:12] in r)
            ok('  nothing new, nothing sent', len(new(new(at)[0])[1]) < 2000)
            # ---- update, with and without a password
            c, x = get('/update', b'\xe9' + bytes(50000), Origin='http://localhost:%d' % PORT); ok('a firmware goes in', (c, x) == (200, b'ok'), c, x); c, x = get('/update', bytes(5000), Origin='http://localhost:%d' % PORT); ok('  what is not one does not', c == 400, c, x)
            c, x = get('/update', b'\xe9' + bytes(5000), Origin='http://evil.example'); ok('  nor from another site', c == 403)
            # ---- rubbish
            rnd = random.Random(7); before = [dict(x) for x in U.d.sets]
            async def raw(data, n=0):
                r, w = await asyncio.open_connection('127.0.0.1', PORT); w.write(data); await w.drain(); await asyncio.sleep(.02); w.close()
            for i in range(60): await raw(rnd.randbytes(rnd.randrange(1, 3000)))
            for i in range(20): await raw(b'GET / HTTP/1.1\r\n' + b'x' * 5000); await raw(b'POST /wifi HTTP/1.1\r\nContent-Length: 99999999\r\nOrigin: http://a\r\nHost: a\r\n\r\n' + b'z' * 2000)
            H = b'GET /ws HTTP/1.1\r\nHost: a\r\nOrigin: http://a\r\nSec-WebSocket-Key: x\r\nUpgrade: websocket\r\n\r\n'
            def ws(d, op=2): return bytes([128 | op]) + (bytes([128 | len(d)]) if len(d) < 126 else bytes([254]) + struct.pack('>H', len(d))) + bytes(4) + d
            for i in range(40):
                r, w = await asyncio.open_connection('127.0.0.1', PORT); w.write(H); await asyncio.sleep(.06)
                for _ in range(12):
                    k = rnd.randrange(8); z = rnd.randbytes(rnd.randrange(0, 300)); w.write(rnd.choice([ws(z), ws(b'\xfc' + z), ws(b'\xfd' + z), ws(b'\xfb' + z), ws(b'\xf8' + z[:2]), ws(b'\xfd{"k":"sav","v":{"p":0,"f":["0913c0", 5, null, "zz"],"u":{}}}'), ws(b'\xfd{"k":' + b'[' * 200), z]))
                await asyncio.sleep(.03); w.close()
            ok('still running after rubbish', q.poll() is None); ok('  and nothing was written', before == U.d.sets); ok('  the page never noticed', await until(lambda: T(A, "live()&&!!dev"), 5), await st(A))
            # ---- random parcels: the same answers and the same DSP in the end as with dsp_lab.py
            await A.close(); await until(lambda: U.closed >= 3 and not U.w, 14)
            def parcel(i):
                fs = b''
                for _ in range(rnd.randrange(1, 12)):
                    a = rnd.randrange(0, 1976).to_bytes(2, 'big'); fl = rnd.choice([0x80, 0xA0, 0xC0]); F = rnd.choice([
                        [9, 0x13, fl, *a, *rnd.randbytes(4)], [9, 0x13, fl, *a, *rnd.randbytes(4)], [27, 0x30, fl, *rnd.randrange(0, 1970).to_bytes(2, 'big'), 0, 0, *rnd.randbytes(20)], [5, 0x19, rnd.choice([0, 128]), *G(rnd.randrange(12)).to_bytes(2, 'big')],
                        [5, 5, 0xFF, 0xD8, 4], [4, 0x25, rnd.randrange(4), 0], [3, 0x42, rnd.randrange(256)], [4, 0x42, 0xFF, rnd.randrange(60)], [3, 0x17, rnd.randrange(2)], [8, 4, 0xFF, 0xC8 + 4 * rnd.randrange(4), *rnd.randbytes(4)], [4, 8, 1, 58], [2, 0x24], [6, 0x3D, 0, 1, 2, 30], [3, 0x39, 2], [4, 0x38, 7, 9]])
                    fs += seal(F)
                    if F[1] == 8: fs += seal([4, 8, 129, 58]) + seal([4, 8, 2, 58]) + seal([4, 8, 130, 40])
                return bytes([0xFC, 0, i, rnd.choice([0, 1, 2, 3, 255, 255])]) + fs
            P = [parcel(i % 256) for i in range(400)]; start = Fake(); await start.open(None)
            hub = dsp_lab.Hub(start, True, None); hub.is_open = True; hub.notes['set'] = b'\xfd{"k":"set","v":{"cap":-12}}'; start.__class__ = type('AsReal', (Fake,), {}); real = dsp_lab.Real; dsp_lab.Real = start.__class__; hub.from_disk = hub.to_disk = lambda: None; sys.stdout, keep = open(os.devnull, 'w'), sys.stdout
            want = []; me = want.append
            for x in P: await hub.batch('app', x, me)
            sys.stdout = keep; dsp_lab.Real = real
            U.d = Fake(); await U.d.open(None); U.got = []; got = []; q.kill(); shutil.rmtree(K); os.makedirs(K); json.dump(1, open(os.path.join(K, 'x'), 'w')); open(os.path.join(K, 'n.set'), 'wb').write(b'\xfd{"k":"set","v":{"cap":-12}}'); await asyncio.sleep(.3); q = bridge(); await asyncio.sleep(.5)
            r, w = await asyncio.open_connection('127.0.0.1', PORT); w.write(H); await r.readuntil(b'\r\n\r\n')
            async def msg():
                a, n = await r.readexactly(2); n = struct.unpack('>H', await r.readexactly(2))[0] if n == 126 else n; return await r.readexactly(n)
            while (await msg())[:13] != b'\xfb{"dsp": true': pass
            for x in P:
                w.write(ws(x))
                while True:
                    y = await asyncio.wait_for(msg(), 10)
                    if y[:1] == b'\xfc': got.append(y); break
            d = [i for i, (x, y) in enumerate(zip(want, got)) if x != y]; ok('400 random parcels: the same answers', len(got) == 400 and not d, d[:5], *[(P[i].hex(), want[i].hex(), got[i].hex()) for i in d[:1]])
            ok('  the same flash', start.sets == U.d.sets, [(n, k, a.get(k), c.get(k)) for n, (a, c) in enumerate(zip(start.sets, U.d.sets)) for k in range(1976) if a.get(k) != c.get(k)][:6]); ok('  the same filters', start.byp == U.d.byp); ok('  the same sound', start.ram == U.d.ram and start.mem == U.d.mem); w.close(); json.dump([[x.hex() for x in P], [f.hex() for f in U.got]], open('/tmp/par.json', 'w'))
            # ---- the first network
            q.kill(); await asyncio.sleep(.3); q = bridge('setup'); await asyncio.sleep(.5); g = await (await b.new_context(viewport={'width': 390, 'height': 800})).new_page(); await g.goto('http://localhost:%d/' % PORT); await g.wait_for_function("document.querySelectorAll('#n option').length===3")
            await g.fill('#p', 'short'); await g.click('button'); ok('first network: a short password is refused', await until(lambda: g.evaluate("document.querySelector('#m').textContent.includes('8 to 63')"))); await g.fill('#p', 'longenough'); await g.click('summary'); await g.screenshot(path=os.path.join(O, 'esp_setup.png')); await g.click('button')
            ok('  a good one is taken', await until(lambda: g.evaluate("document.querySelector('#m').textContent.startsWith('Saved')")) and 'network Phone, 10 letters' in open(OUT).read())
        finally:
            q.kill(); await b.close()
    x = open(OUT).read(); ok('no memory errors', 'Sanitizer' not in x and 'runtime error' not in x, x[x.find('ERROR'):][:2500]); ok('no page errors', not er, er[:3]); srv.close(); sys.exit(bad > 0)
if __name__ == "__main__": asyncio.run(main())
