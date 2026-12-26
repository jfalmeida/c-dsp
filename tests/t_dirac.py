"""Dirac: the session saved in each preset, and a Dirac Live project behind the filters. The project here is made up."""
# Run from the repository root: python3 tests/t_dirac.py
import os, sys, struct, subprocess, asyncio, math, cmath, tempfile, json, glob, socket
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT); OUT = os.path.join(HERE, 'out'); os.makedirs(OUT, exist_ok=True)
U = lambda n: struct.pack('>I', n)
T = lambda s: U(2 * len(s)) + s.encode('utf-16-be')
FQ = [24000 ** (i / 2047) for i in range(2048)]
def level(c, p, f):  # channel c is flat at -30-c between two corners, 24 dB per octave outside, with a 6 dB hole at 1 kHz in one position
    lo, hi = [(2000, 20000), (200, 3000), (30, 80)][c]
    return -30 - c - 24 * max(0, math.log2(lo / f)) - 24 * max(0, math.log2(f / hi))
from dsp_lab import Projects, peak, seal
ok = lambda t, x: print(('ok   ' if x else 'DIFF ') + t)
def project(names=('Dirac 1', 'Dirac 3', 'Dirac 6'), good=True, name='Projeto \u00e9'):
    b = U(10) + T(name) + T('Live Desktop') + bytes(40) + T('3.9.7') + U(0) + U(len(names)) + T('miniDSP') + T('C-DSP-8x12-DL')
    b += U(0x12345678) + U(0) + U(len(names)) + struct.pack('>d', 1.0) * (len(names) + 2) + U(len(names)) + b''.join(T(n) for n in names)
    for p in (0, 4, 11):
        for c in range(len(names)):
            v = [level(c, p, f) for f in FQ]
            b += T('measurement::measuredRes_pos%d_ch%d' % (p, c)) + U(0x12345678) + U(1) + U(2048) + struct.pack('>2048d', *FQ) + U(2048 if good else 2047) + struct.pack('>2048d', *v) + U(0xffffffff) + U(0x9abcdef0)
    return b + T('FilterDesign') + bytes(200)
async def main():
    d = tempfile.mkdtemp(); f = os.path.join(d, 'x.liveproject'); g = os.path.join(d, 'bad.liveproject'); h = os.path.join(d, 'cut.liveproject')
    open(f, 'wb').write(project()); open(g, 'wb').write(os.urandom(300000)); open(h, 'wb').write(project()[:20000])
    # a folder like the one of Dirac Live: two saved projects and the autosave
    D = os.path.join(d, 'projects'); os.makedirs(os.path.join(D, 'autosave'))
    def put(n, name, when): open(os.path.join(D, n), 'wb').write(project(name=name)); os.utime(os.path.join(D, n), (when, when))
    put('old.liveproject', 'Old', 1700000000); put('car.liveproject', 'Car', 1750000000); put('autosave/C-DSP-8x12-DL.liveproject', 'C-DSP-8x12-DL', 1750003600)
    M = Projects(D); m = lambda n, w: (lambda x: x and os.path.basename(x[0]))(M.match(n, w))
    ok('project by name', m('OLD ', 0) == 'old.liveproject' and m('Car', 1750090000) == 'car.liveproject'); ok('project by time', m('Slot 1', 1750003700) == 'C-DSP-8x12-DL.liveproject'); ok('no project', m('Slot 1', 1760000000) is None and m('Slot 1', 0) is None and Projects(d + '/none').match('Car', 0) is None)
    er = []; b = None
    def lab(*a): return subprocess.Popen([sys.executable, os.path.join(ROOT, 'dsp_lab.py'), '--reset', '--no-browser', '--port', '8097', '--tcp', '5397', *a], env=dict(os.environ, DSP_LAB_PAGE=os.path.join(HERE, 'test.html')), stdout=subprocess.DEVNULL)
    t = lambda x, s: x.evaluate('x=>__t(x)', s)
    async def page(w=1200):
        x = await (await b.new_context(viewport={'width': w, 'height': 800}, color_scheme='dark')).new_page(); x.on('pageerror', lambda e: er.append(str(e))); x.set_default_timeout(8000); await x.goto('http://127.0.0.1:8097'); await x.click('#nav [data-v=dirac]'); return x
    async def preset(x, k):
        await x.select_option('#ps', k); await asyncio.sleep(.2)
        if await t(x, "$('#dlg').open"): await x.click('#dy')  # the factory preset has no high-pass on the tweeters
    lines = lambda x, n: x.wait_for_function("n=>document.querySelectorAll('.dgr path').length===n", arg=n, timeout=30000)
    text = lambda x: x.inner_text('#view')
    async with async_playwright() as p:
        b = await p.chromium.launch(); q = lab('--dirac', D)
        try:
            await asyncio.sleep(1.5); A = await page(); await lines(A, 14)  # 8 filters, 3 measured, 3 results
            s = await text(A); ok('all by itself: measurement, filter and result', 'Last Dirac session: car, 15 Jun 2025' in s and 'Car, 15 Jun 2025, 3 positions' in s and 'Expected result' in s)
            ok('channels by name', await t(A, 'S.mea[0].c.map((x,i)=>x?i:-1).filter(i=>i>=0).join()') == '0,2,5')
            ok('levels', await t(A, 'S.mea[0].c[2].filter((v,i)=>MF[i]>250&&MF[i]<2500).every(v=>Math.abs(v+310)<2)'))
            ok('thick = thin + dashed', await t(A, "(()=>{const V=S.mea[0].c[0].map(x=>x/10),F=S.dfl[0].v[0],y=[...$('#dc0').querySelectorAll('path')].map(p=>p.getAttribute('d').split(/[ML]/).slice(1).map(q=>+q.split(' ')[1]));const m=$('#dc0')._m,u=y.map(a=>a.map(v=>m.hi-(v-m.T)/m.h*(m.hi-m.lo)));return u[0].every((v,i)=>Math.abs(v)>23||Math.abs(u[2][i])>23||Math.abs(v+u[1][i]-u[2][i])<.1)})()"))
            await A.screenshot(path=os.path.join(OUT, 'dirac.png'))
            B = await page(390); await lines(B, 14); await B.screenshot(path=os.path.join(OUT, 'dirac_phone.png')); ok('another page too', True)
            miss = "[...document.querySelectorAll(TS)].filter(e=>e.getClientRects().length&&!e.disabled&&!tipFor(e)).length"
            ok('every control has a description', await t(A, miss) == 0)
            # preset 2: a session with no project on this computer
            await preset(A, '1'); await lines(A, 8); await asyncio.sleep(1.2); s = await text(A); ok('preset 2: other filter, says where the measurement is', 'Example 2' in s and 'Only the filter is drawn' in s and 'none was found' in s and 'Expected result' not in s)
            await A.screenshot(path=os.path.join(OUT, 'dirac_miss.png')); ok('every control has a description, no measurement', await t(A, miss) == 0); await lines(B, 8); ok('the other page follows the preset', True)
            V = await t(A, 'S.dfl[1]'); fq = [20 * 1000 ** (i / 120) for i in range(121)]; worst = 0
            for c in range(8):
                for k, x in enumerate(fq):
                    z = cmath.exp(-2j * math.pi * x / 48000); hh = 1
                    for w in (peak(60 * 2 ** c, -6, 2), peak(180 * 2 ** min(c, 6), 3, 2)): hh *= (w[0] + w[1] * z + w[2] * z * z) / (1 - w[3] * z - w[4] * z * z)
                    hh += .2 * z ** 24
                    worst = max(worst, abs(20 * math.log10(abs(hh)) - V['v'][c][k]))
            ok('filter as worked out here, worst %.4f dB' % worst, worst < .02 and V['g'][1] == -.5 and V['d'][1] == 12)
            for bad in (g, h):
                await A.set_input_files('#fd', bad); await asyncio.sleep(.5); ok('refuses ' + os.path.basename(bad), 'No measurements' in await A.inner_text('#toast') and not await t(A, 'S.mea[1]'))
            await A.set_input_files('#fd', f); await lines(A, 14); await lines(B, 14); ok('opened by hand, in both pages, for this preset only', await t(B, 'S.mea[1].n') == 'Projeto é' and await t(B, 'S.mea[0].n') == 'Car')
            # the filter is exported again, with nothing measured: a new session in the DSP. By name in preset 1, opened by hand in preset 2
            def poke(a, b):
                s = socket.create_connection(('127.0.0.1', 5397)); s.settimeout(2); s.send(seal([4 + len(b), 4, a >> 8, a & 255, *b])); s.recv(99); s.close()
            old = [await t(A, 'S.dfl[%d].k' % k) for k in (0, 1)]
            poke(0xF000, b'\x10\x01\0Car\0Another target\0' + (1760000000).to_bytes(8, 'big')); poke(0xF200, b'\x01Example 3\0Another target\0' + (1760000000).to_bytes(8, 'big'))
            await A.reload(); await lines(A, 14); await asyncio.sleep(1.5); s = await text(A); ok('filter redone: read again by itself', await t(A, 'S.dfl[1].k') != old[1] and 'Example 3, 9 Oct 2025' in s)
            ok('  the measurement stays, and the page says it is older', 'The filter in the DSP is newer than this measurement' in s and 'Expected result' in s and 'Projeto é' in s)
            await preset(A, '0'); await asyncio.sleep(2.5); s = await text(A); ok('  with the project on this computer, nothing to say', 'Car, 9 Oct 2025. Another target' in s and 'newer than' not in s and await t(A, 'S.dfl[0].k') != old[0]); await preset(A, '1'); await lines(A, 14); await lines(B, 14)
            # speaker page and signal
            n = await t(A, 'C().mx[2].findIndex(x=>x.on)'); await t(A, 'A.ch({i:%d})' % n); await asyncio.sleep(.3); m2 = await t(A, '(()=>{const m=mea(C(),%d);return[m.d,m.f(800),m.f(100)]})()' % n)
            ok('behind the filters of the speaker, near 0 dB where it plays', m2[0] == 2 and abs(m2[1]) < 1.5 and m2[2] < -15); await A.click('[data-k=mon]'); ok('  hide', 'There is a measurement' in await text(A))
            await t(A, "(S.tab='signal',S.nd=['d',1],render(),1)"); ok('gain and delay in Signal', 'set this channel to −0.5 dB and 0.25 ms' in await A.inner_text('#insp')); await A.click('[data-a=seed]'); ok('  and from there to the graphs', await t(A, "S.tab") == 'dirac')
            await B.click('[data-a=nomea]'); await lines(A, 8); ok('removed in every page', not await t(A, 'S.mea[1].c'))
            await preset(A, '2'); await asyncio.sleep(1.5); s = await text(A); ok('preset without Dirac', 'This preset has no Dirac filter' in s and 'Open' not in s)
            await A.click('#nav [data-v=setup]'); ok('nothing of Dirac left in Setup', 'Dirac Live' not in await text(A))
            # what was read once is not read again
            await preset(A, '0'); await A.click('#nav [data-v=dirac]'); await lines(A, 14); await asyncio.sleep(1); log = sorted(glob.glob(os.path.join(ROOT, 'logs', '*.jsonl')))[-1]; R = lambda: sum(1 for e in map(json.loads, open(log)) if e['tx'][2:4] == '3d'); n = R(); await A.reload(); await asyncio.sleep(4); ok('not read again on reload', R() == n and await A.locator('.dgr path').count() == 14)
            W = [e['tx'] for e in map(json.loads, open(log)) if e['who'] in ('app', 'lab') and e['tx'] and int(e['tx'][2:4], 16) not in (5, 8, 0x14, 0x31, 0x38, 0x39, 0x3d, 0x25, 0x17)]  # 17: it mutes for a preset that this browser has not seen
            ok('nothing written to the DSP', not W); print('    writes', W[:5])
        finally: q.terminate(); q.wait()
        await A.context.close(); await B.context.close()  # or they would hand their measurements to the next page, as they should
        q = lab('--dirac', os.path.join(d, 'none'))
        try:
            await asyncio.sleep(1.5); A = await page(); await lines(A, 8); await asyncio.sleep(1); ok('computer without Dirac projects', 'none was found' in await text(A))
        finally: q.terminate()
        print('errors', er)
asyncio.run(main())
