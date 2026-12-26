# Run from the repository root: QEMU=<qemu-system-xtensa> python3 tests/t_emu.py   (build esp32/build-emu first: see esp32/host/emu.c)
"""The real firmware in the emulator of the ESP32-S3, with the app in front and the simulated DSP behind. It shows what a computer hides: stacks, memory,
the network code of the ESP32, its flash. Not here: Wi-Fi, USB and the true times.
The two cores take turns (thread=single): in parallel, the emulator itself falls over when the flash is written while the other core reads the clock."""
import os, sys, asyncio, random, re, socket, struct, subprocess, tempfile, time
sys.path.insert(0, os.getcwd()); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from playwright.async_api import async_playwright
import t_esp as E
from t_esp import ok, until
B = 'esp32/build-emu/'; D = tempfile.mkdtemp(); FL = os.path.join(D, 'flash.bin'); LOG = os.path.join(E.O, 'emu.txt')
def image():
    x = bytearray(b'\xff' * (16 << 20))
    for at, f in ((0, 'bootloader/bootloader.bin'), (0x8000, 'partition_table/partition-table.bin'), (0x89000, 'ota_data_initial.bin'), (0x90000, 'dsp-control.bin')): d = open(B + f, 'rb').read(); x[at:at + len(d)] = d
    open(FL, 'wb').write(x)
n = 0
def emu():
    global n; n += 1; f = '%s.%d' % (LOG, n); open(f, 'w')
    return subprocess.Popen([os.environ.get('QEMU', 'qemu-system-xtensa'), '-display', 'none', '-monitor', 'none', '-serial', 'file:' + f, '-machine', 'esp32s3', '-m', '8M', '-accel', 'tcg,thread=single', '-drive', 'file=%s,if=mtd,format=raw' % FL,
        '-nic', 'user,model=open_eth,hostfwd=tcp:127.0.0.1:%d-:80,hostfwd=tcp:127.0.0.1:5335-:5334' % E.PORT], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
def said(): return ''.join(open('%s.%d' % (LOG, i + 1), errors='replace').read() for i in range(n))
async def main():
    for x in (E.PORT, 5334, 5335):
        if not socket.socket().connect_ex(('127.0.0.1', x)): sys.exit('port %d is taken: something of a test before is still running' % x)
    image(); U = E.Usb(); srv = await asyncio.start_server(U.serve, '127.0.0.1', 5334); q = emu()
    async with async_playwright() as p:
        b = await p.chromium.launch(); T = lambda g, x: g.evaluate('x=>__t(x)', x); live = lambda g, t=60: until(lambda: g.evaluate("(document.querySelector('#st')?.textContent||'').startsWith('Live')"), t)
        async def page(): g = await (await b.new_context(viewport={'width': 1200, 'height': 800})).new_page(); await until(lambda: opens(g), 60); return g
        async def fresh(g):
            try: return await g.evaluate('window.old!==1')
            except Exception: return False
        async def opens(g):
            try: await g.goto('http://localhost:%d/' % E.PORT); return True
            except Exception: await asyncio.sleep(1)
        try:
            ok('it starts and gets to the network', await until(lambda: 'on the network' in said(), 60)); await asyncio.sleep(1)
            t = time.time(); A = await page(); ok('the app opens and reads the DSP', await live(A)); print('     %.1f s, in the emulator' % (time.time() - t)); C = await page(); ok('a second page', await live(C))
            await T(A, "(S.hold=2,note('set',{hold:2,cap:-12,t:Date.now()}),set('outs.2.gain',-6.5),1)"); ok('a change plays, the other page follows, and it is saved', await until(lambda: U.plays(E.G(2)) == -6.5, 10) and await until(lambda: T(C, 'C().outs[2].gain===-6.5'), 10) and await until(lambda: U.flash(E.G(2)) == -6.5, 15))
            await C.close(); await asyncio.sleep(4) # with two pages, one may read the preset again, and what waits is saved before any reading
            await T(A, "(S.hold=60,note('set',{hold:60,cap:-12,t:Date.now()+2}),1)")
            def death(): q.kill(); U.d.ram.clear()
            U.on_death = death; U.die_after = 3 # before the changes: here an answer can be late, and then they are saved early
            for i in range(6): await T(A, "(set('outs.%d.gain',%d),1)" % (i + 6, -10 - i))
            await until(lambda: U.plays(E.G(11)) == -15, 10); await asyncio.sleep(1)
            await asyncio.sleep(6); await T(A, "(commit(),1)"); ok('power cut while saving', await until(lambda: q.poll() is not None, 90)); U.die_after = None; q.kill(); q.wait(); half = sum(U.flash(E.G(i + 6)) <= -10 for i in range(6)); ok('  half was saved', 0 < half < 6, half)
            await A.close(); q = emu(); await until(lambda: open('%s.%d' % (LOG, n), errors='replace').read().count('on the network'), 60); await asyncio.sleep(1); A = await page(); ok('  with the power back, the rest is saved', await live(A) and await until(lambda: [U.flash(E.G(i + 6)) for i in range(6)] == [-10 - i for i in range(6)], 10), [U.flash(E.G(i + 6)) for i in range(6)])
            ok('  the settings were kept', await until(lambda: T(A, 'S.cap===-12'), 5)); c, x = await asyncio.to_thread(E.get, '/log'); ok('/log', c == 200 and b'a save cut by the power was finished' in x and b'start number 2' in x, x[:500])
            await T(A, "(tunTx({on:true,url:'nowhere.invalid',pw:'correct horse'}),1)"); ok('the key of a password is made', await until(lambda: T(A, "tn.set&&tn.st==='none'"), 90), await T(A, 'JSON.stringify(tn)'))
            from t_raw_esp import Mac, R, W; m = Mac(); await T(A, "(tunTx({dirac:true}),1)"); ok('Dirac mode: it waits for the computer', await until(lambda: A.evaluate("document.querySelector('#wait').textContent.includes('Waiting for the computer')"), 20)); await asyncio.sleep(1); ok('  which gets the DSP', await m.dial() == 'OK'); t = time.time()
            for i in range(200): await m.ask(R if i % 3 else W(i % 100))
            print('     %.1f ms for a question, in the emulator' % ((time.time() - t) * 5)); await asyncio.sleep(6); await T(A, "(tunTx({dirac:false}),1)"); ok('  and gives it back', await m.over(20) and await live(A, 40))
            rnd = random.Random(3); H = b'GET /ws HTTP/1.1\r\nHost: a\r\nOrigin: http://a\r\nSec-WebSocket-Key: x\r\nUpgrade: websocket\r\n\r\n'; ws = lambda d: b'\x82' + (bytes([128 | len(d)]) if len(d) < 126 else bytes([254]) + struct.pack('>H', len(d))) + bytes(4) + d
            for i in range(25):
                r, w = await asyncio.open_connection('127.0.0.1', E.PORT); w.write(rnd.choice([H, rnd.randbytes(3000)])); await asyncio.sleep(.15)
                for _ in range(6): w.write(ws(rnd.choice([b'\xfc', b'\xfd', b'\xfb', b'']) + rnd.randbytes(rnd.randrange(1, 300))))
                await asyncio.sleep(.05); w.close()
            ok('rubbish does not bring it down', await live(A, 20) and 'Backtrace' not in said())
            new = open(B + 'dsp-control.bin', 'rb').read(); O = 'http://localhost:%d' % E.PORT; c, x = await asyncio.to_thread(E.get, '/update', new[:300000] + bytes(100) + new[300100:], Origin=O, X_Pass='correct%20horse'); ok('a damaged firmware is refused', c == 400 and b'damaged' in x, c, x)
            c, x = await asyncio.to_thread(E.get, '/update', new, Origin=O); ok('without the password too', c == 403, c, x); k = said().count('Loaded app from partition at offset 0x390000')
            c, x = await asyncio.to_thread(E.get, '/update', new, Origin=O, X_Pass='correct%20horse'); ok('a good one goes in', (c, x) == (200, b'ok'), c, x); ok('  and it starts from the other place', await until(lambda: said().count('offset 0x390000') > k, 40)); ok('  the page is back', await live(A, 60)); ok('  with all it knew', await T(A, 'S.cap') == -12)
            last = lambda: re.findall(r'Loaded app from partition at offset (0x\w+)', said())[-1]
            async def again(): nonlocal q; q.kill(); q.wait(); q = emu(); return await until(lambda: 'on the network' in open('%s.%d' % (LOG, n), errors='replace').read(), 60)
            await A.evaluate("(__t(\"(S.tab='setup',fwW='',render(),1)\"))"); x = await A.inner_text('#view'); ok('Setup shows the device', 'Version 0.' in x and 'Emulator' in x and 'http://10.0.2.15' in x, x[:300]); await A.locator('text=This device').scroll_into_view_if_needed()
            await A.click('[data-a=fwo][data-v=file]'); await A.set_input_files('#fu', B + 'dsp-control.bin'); await A.fill('#fp', 'wrong password'); await A.screenshot(path=os.path.join(E.O, 'device.png')); await A.click('#ff button'); ok('  a wrong password is refused, and the file stays chosen', await until(lambda: A.evaluate("document.querySelector('#fm').textContent.includes('not the password')&&document.querySelector('#fu').files.length===1"), 150), await A.inner_text('#fm'))
            await A.evaluate('window.old=1'); k = len(re.findall('rst:', said())); await A.fill('#fp', 'correct horse'); await A.click('#ff button'); ok('  another update waits until the last one proved itself', await until(lambda: said().count('this version stays') or A.evaluate("document.querySelector('#fm').textContent.includes('Try again in a minute')"), 150), await A.inner_text('#fm')); await until(lambda: said().count('this version stays') == 1, 150); await until(lambda: A.evaluate("window.old!==1||!document.querySelector('#ff button')||!document.querySelector('#ff button').disabled"), 150)
            if len(re.findall('rst:', said())) == k: await A.click('#ff button')
            ok('  the update from the page', await until(lambda: len(re.findall('rst:', said())) > k, 200) and await until(lambda: fresh(A), 90) and await live(A, 30), await A.inner_text('#fm'))
            ok('a new version that stops before it proved itself: the one before comes back', await again() and last() == '0x390000', last())
            await live(A, 60); c, x = await asyncio.to_thread(E.get, '/update', new, Origin=O, X_Pass='correct%20horse'); ok('the update once more', c == 200 and await until(lambda: last() == '0x90000', 40)); await until(lambda: said().count('this version stays') == 2, 150); ok('  after a minute on the network it stays', await again() and last() == '0x90000', last())
        finally: q.kill(); await b.close(); srv.close()
    x = said(); ok('no fault', not re.search(r'Backtrace|abort\(\)|Guru|stack overflow|ERROR', x), re.findall(r'.*(?:Backtrace|abort\(\)|Guru|overflow|ERROR).*', x)[:4])
    m = re.findall(r'free: inside (\d+) \(least (\d+)\), PSRAM (\d+)', x); print('     memory inside: least', min(int(i[1]) for i in m), 'PSRAM least', min(int(i[2]) for i in m)); print('     stacks, least room:', dict(re.findall(r'dsp: (\w[\w ]*?)\s+[XRBSD]\s+\d+\s+(\d+)', x[x.rfind('free: inside'):]))); sys.exit(E.bad > 0)
if __name__ == "__main__": asyncio.run(main())
