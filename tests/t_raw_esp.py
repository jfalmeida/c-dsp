# Run from the repository root, with the bridge built (see t_esp.py): python3 tests/t_raw_esp.py
"""Dirac mode of the ESP32: the DSP given to a computer through a TCP port, and taken back. The computer here speaks as dirac/usbnet.c does."""
import sys, os, asyncio, random
sys.path[:0] = [os.getcwd(), os.path.dirname(os.path.abspath(__file__))]
from playwright.async_api import async_playwright
import t_esp as E
from t_esp import ok, until, seal
W = lambda n, v=0: seal([9, 0x13, 0xA0, 3, n, v, 0, 0, 0]); R = seal([5, 5, 0xFF, 0xA1, 1])
class Mac:
    async def dial(self, port=5335):
        try: self.r, self.w = await asyncio.open_connection('127.0.0.1', port)
        except OSError: return 'closed'
        self.w.write(b'CDSP-USB 1\n'); return (await asyncio.wait_for(self.r.readline(), 8)).decode().strip()
    def put(self, f): self.w.write(bytes(f).ljust(64, b'\0'))
    async def ask(self, f): self.put(f); return await asyncio.wait_for(self.r.readexactly(64), 3)
    async def over(self, t=5):
        try:
            while await asyncio.wait_for(self.r.read(640), t): pass
            return True
        except asyncio.TimeoutError: return False
        except OSError: return True
async def main():
    open(E.OUT, 'w'); er = []; U = E.Usb(); srv = await asyncio.start_server(U.serve, '127.0.0.1', 5334); q = E.bridge()
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch(); T = lambda g, x: g.evaluate('x=>__t(x)', x); st = lambda g: g.evaluate("document.querySelector('#st').textContent"); wait = lambda g: g.evaluate("document.querySelector('#wait').textContent")
            live = lambda g, t=20: until(lambda: g.evaluate("document.querySelector('#st').textContent.startsWith('Live')"), t)
            async def page():
                g = await (await b.new_context(viewport={'width': 1200, 'height': 800})).new_page(); g.on('pageerror', lambda e: er.append(str(e))); await until(lambda: opens(g)); return g
            async def opens(g):
                try: await g.goto('http://localhost:%d/' % E.PORT); return True
                except Exception: return False
            async def start(g): await T(g, "(A.go({k:'tab',v:'dirac'}),1)"); await g.click('[data-a=md]'); x = await g.inner_text('#dlg'); await g.click('#dy'); return x
            A, B = await page(), await page(); ok('live', await live(A) and await live(B)); m = Mac(); ok('the port is closed out of the mode', await m.dial() == 'closed')
            await T(A, "(S.hold=60,note('set',{hold:60,cap:-12,t:Date.now()}),set('outs.2.gain',-6.5),1)"); await until(lambda: U.plays(E.G(2)) == -6.5); await asyncio.sleep(.5)
            x = await start(A); ok('it says what to run', './dirac.sh 127.0.0.1 open' in x, x); ok('both pages wait for the computer', await until(lambda: wait(A), 5) and await until(lambda: st(B), 5) and 'Waiting for the computer' in await wait(B), await wait(B)); await asyncio.sleep(.8); await A.screenshot(path=os.path.join(E.O, 'raw_wait.png'))
            ok('saved before giving the DSP away', U.flash(E.G(2)) == -6.5); ok('and the DSP let go', await until(lambda: U.w is None)); ok('no copy is kept', not [f for f in os.listdir(E.K) if f[0] == 's' and len(f) == 2], os.listdir(E.K))
            r, w = await asyncio.open_connection('127.0.0.1', 5335); w.close(); r, w = await asyncio.open_connection('127.0.0.1', 5335); w.write(b'GET / HTTP/1.1\r\n\r\n'); await asyncio.sleep(.5); w.close(); ok('one that only knocks, or is something else, does not count', 'Waiting' in await wait(A))
            ok('the computer gets the DSP', await m.dial() == 'OK'); ok('  the pages say so', await until(lambda: B.evaluate("document.querySelector('#wait').textContent.includes('is using')"))); m2 = Mac(); x = await m2.dial(); ok('  only one computer', x.startswith('NO another'), x)
            n = len(U.got); rnd = random.Random(1); good = 0
            for i in range(300): f = seal([5, 5, 0xFF, rnd.choice([0xA1, 0xD8, 0xDA, 0xC8]), 1]); y = await m.ask(f); good += y[:2] == b'\x05\x05' or y[1] == 5
            ok('300 questions, 300 answers, nothing changed on the way', good == 300 and len(U.got) - n == 300, good, len(U.got) - n)
            m.w.write(b''.join(bytes(W(i)).ljust(64, b'\0') for i in range(40))); x = b''
            while len(x) < 40 * 64: x += await asyncio.wait_for(m.r.read(4096), 5)
            ok('many at once, cut anywhere by the network', len(x) == 40 * 64)
            n = len(U.got); await T(A, "(ws.send(new Uint8Array([3,0x42,60,0x81])),1)"); await asyncio.sleep(.4); ok('nothing of the pages gets to the DSP meanwhile', len(U.got) == n)
            c, x = E.get('/update', b'\xe9' + bytes(5000), Origin='http://localhost:%d' % E.PORT); ok('no update meanwhile', c == 409, c, x)
            C = await page(); ok('a page opened meanwhile is told', await until(lambda: C.evaluate("document.querySelector('#wait').textContent.includes('is using')")))
            t = asyncio.get_event_loop().time(); stopped = False
            async def writes():
                for i in range(25): await m.ask(W(i)); await asyncio.sleep(.1)
                return asyncio.get_event_loop().time()
            k = asyncio.ensure_future(writes()); await asyncio.sleep(.3); await B.click('#wait [data-a=mdoff]'); ok('Stop waits for the export', await until(lambda: A.evaluate("document.querySelector('#wait').textContent.includes('Stopping')"))); t = await k; ok('  all of it went in', await m.over()); d = asyncio.get_event_loop().time() - t; ok('  1.5 s after the last write', 1.2 < d < 2.5, d)
            i = len(U.got); ok('the pages are back', await live(A) and await live(B) and await live(C)); g = [f[1] for f in U.got]; ok('  the test signal is ended, and the preset read again', 0x45 in g and 8 in g[g.index(0x45):]); ok('  no complaint', await T(A, 'dmE') == ''); ok('  the port is closed', await m.dial() == 'closed'); ok('  the change is there', await T(A, 'C().outs[2].gain') == -6.5)
            await start(A); await until(lambda: wait(A)); await asyncio.sleep(.5); await m.dial(); await m.ask(W(1)); m.w.close(); await asyncio.sleep(1); ok('the computer goes while writing: it is waited for', 'Live' != await st(A)); ok('  then it is over, and the page says it', await live(A, 20) and 'incomplete' in await T(A, 'dmE'), await T(A, 'dmE'))
            await start(A); await until(lambda: wait(A)); await asyncio.sleep(.5); await m.dial(); await m.ask(W(1)); m.w.close(); await asyncio.sleep(1); ok('a drop of the Wi-Fi: it comes back', await m.dial() == 'OK'); await m.ask(R); await asyncio.sleep(1.7); m.w.close(); ok('  and ends well', await live(A, 20) and await T(A, 'dmE') == '', await T(A, 'dmE'))
            for bad in (0x11, 0x24):
                await start(A); await until(lambda: wait(A)); await asyncio.sleep(.5); await m.dial(); n = len(U.got); m.put(seal([4, bad, 1, 2])); ok('%02X is refused, and ends it' % bad, await m.over() and await live(A) and not any(f[1] == bad for f in U.got) and 'could damage' in await T(A, 'dmE'), await T(A, 'dmE'))
            await start(A); await until(lambda: wait(A)); await asyncio.sleep(.5); await m.dial(); await m.ask(R); U.dead = True; U.cut(); ok('the DSP goes: the computer is told', await m.over()); await asyncio.sleep(1); U.dead = False; ok('  and the page', await live(A) and 'went away' in await T(A, 'dmE'), await T(A, 'dmE'))
            await start(A); await until(lambda: wait(A)); await asyncio.sleep(.5); U.dead = True; x = await m.dial(); ok('no DSP: it says so, and waits', x.startswith('NO there is no'), x); U.dead = False; ok('  until there is', await m.dial() == 'OK'); await A.click('#wait [data-a=mdoff]'); ok('  Stop', await live(A))
            await start(A); await until(lambda: wait(A)); await A.click('#wait [data-a=mdoff]'); ok('Stop before the computer comes', await live(A)); ok('  no complaint', await T(A, 'dmE') == '')
            await b.close()
    finally: q.kill(); srv.close()
    x = open(E.OUT).read(); ok('no page errors', not er, er); ok('no memory errors', 'Sanitizer' not in x and 'runtime error' not in x, x[x.find('ERROR'):][:2500]); sys.exit(E.bad > 0)
if __name__ == "__main__": asyncio.run(main())
