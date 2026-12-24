"""Dirac: the session saved in each preset, and a Dirac Live project behind the filters. The project here is made up."""
# Run from the repository root: python3 tests/t_dirac.py
import os, sys, struct, subprocess, asyncio, math, cmath, tempfile, json, glob
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); OUT = os.path.join(HERE, 'out'); os.makedirs(OUT, exist_ok=True)
U = lambda n: struct.pack('>I', n)
T = lambda s: U(2 * len(s)) + s.encode('utf-16-be')
FQ = [24000 ** (i / 2047) for i in range(2048)]
def level(c, p, f):  # channel c is flat at -30-c between two corners, 24 dB per octave outside, with a 6 dB hole at 1 kHz in one position
    lo, hi = [(2000, 20000), (200, 3000), (30, 80)][c]
    return -30 - c - 24 * max(0, math.log2(lo / f)) - 24 * max(0, math.log2(f / hi))
def project(names=('Dirac 1', 'Dirac 3', 'Dirac 6'), good=True):
    b = U(10) + T('Projeto \u00e9') + T('Live Desktop') + bytes(40) + T('3.9.7') + U(0) + U(len(names)) + T('miniDSP') + T('C-DSP-8x12-DL')
    b += U(0x12345678) + U(0) + U(len(names)) + struct.pack('>d', 1.0) * (len(names) + 2) + U(len(names)) + b''.join(T(n) for n in names)
    for p in (0, 4, 11):
        for c in range(len(names)):
            v = [level(c, p, f) for f in FQ]
            b += T('measurement::measuredRes_pos%d_ch%d' % (p, c)) + U(0x12345678) + U(1) + U(2048) + struct.pack('>2048d', *FQ) + U(2048 if good else 2047) + struct.pack('>2048d', *v) + U(0xffffffff) + U(0x9abcdef0)
    return b + T('FilterDesign') + bytes(200)
async def main():
    env = dict(os.environ, DSP_LAB_PAGE=os.path.join(HERE, 'test.html'))
    lab = subprocess.Popen([sys.executable, os.path.join(ROOT, 'dsp_lab.py'), '--reset', '--no-browser', '--port', '8097', '--tcp', '5397'], env=env, stdout=subprocess.DEVNULL)
    er = []; ok = lambda t, x: print(('ok   ' if x else 'DIFF ') + t)
    d = tempfile.mkdtemp(); f = os.path.join(d, 'x.liveproject'); g = os.path.join(d, 'bad.liveproject'); h = os.path.join(d, 'cut.liveproject')
    open(f, 'wb').write(project()); open(g, 'wb').write(os.urandom(300000)); open(h, 'wb').write(project()[:20000])
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch(); await asyncio.sleep(1.5)
            P = []
            for w in ((1200, 800), (390, 800)):
                x = await (await b.new_context(viewport={'width': w[0], 'height': w[1]}, color_scheme='dark')).new_page(); x.on('pageerror', lambda e: er.append(str(e))); x.set_default_timeout(5000)
                await x.goto('http://127.0.0.1:8097'); P.append(x)
            t = lambda x, s: x.evaluate('x=>__t(x)', s)
            await asyncio.sleep(5)
            for x in P:
                await x.click('#nav [data-v=setup]')
            s = await P[0].inner_text('.ses'); print(s.replace('\n', ' | '))
            ok('sessions of the four presets', 'Exemplo, 24 Dec 2025. Inventado' in s and 'Exemplo 2, 24 Dec 2025' in s and s.count('No Dirac filter saved') == 2)
            for bad in (g, h):
                await P[0].set_input_files('#fd', bad); await asyncio.sleep(.5)
                ok('refuses ' + os.path.basename(bad), 'No measurements' in await P[0].inner_text('#toast') and not await t(P[0], 'S.mea'))
            await P[0].set_input_files('#fd', f); await asyncio.sleep(1)
            ok('opened', 'Projeto é: 3 channels measured in 3 positions' in await P[0].inner_text('#view'))
            ok('channels by name', await t(P[0], 'S.mea.c.map((x,i)=>x?i:-1).filter(i=>i>=0).join()') == '0,2,5')
            ok('levels', await t(P[0], 'S.mea.c[2].filter((v,i)=>MF[i]>250&&MF[i]<2500).every(v=>Math.abs(v+310)<2)'))
            ok('every control has a description', await t(P[0], "[...document.querySelectorAll(TS)].filter(e=>e.getClientRects().length&&!e.disabled&&!tipFor(e)).length") == 0)
            ok('the other page has it', 'Projeto é' in await P[1].inner_text('#view'))
            # the filters, read back from the DSP: against the same filters worked out here
            await P[0].click('[data-a=dread]'); await P[0].wait_for_function("document.querySelectorAll('#dc path').length>2", timeout=30000)
            V = await t(P[0], 'dfl[S.p]'); f = [20 * 1000 ** (i / 120) for i in range(121)]; worst = 0
            sys.path.insert(0, ROOT); from dsp_lab import peak
            for c in range(8):
                if not V['v'][c]: continue
                for k, x in enumerate(f):
                    z = cmath.exp(-2j * math.pi * x / 48000); h = 1 + .1 * z ** 24
                    for q in (peak(60 * 2 ** c, -6, 2), peak(180 * 2 ** min(c, 6), 3, 2)): h *= (q[0] + q[1] * z + q[2] * z * z) / (1 - q[3] * z - q[4] * z * z)
                    worst = max(worst, abs(20 * math.log10(abs(h)) - V['v'][c][k]))
            print('     channels', sum(1 for x in V['v'] if x), 'worst difference %.5f dB' % worst, 'gain', V['g'], 'delay', V['d'])
            ok('filters read back', worst < .02 and V['g'][1] == -.5 and V['d'][1] == 12)
            s = await P[0].inner_text('#view'); ok('says that session and project differ', 'may mix two sessions' in s)
            await P[0].click('[data-a=dch][data-i="2"]'); await P[0].evaluate("document.querySelector('.ses').scrollIntoView({block:'start'})"); await asyncio.sleep(.3); await P[0].screenshot(path=os.path.join(OUT, 'dirac_view0.png'))
            await P[1].click('[data-a=dread]'); await P[1].wait_for_function("document.querySelectorAll('#dc path').length>2", timeout=30000); await P[1].evaluate("document.querySelector('.ses').scrollIntoView({block:'start'})"); await asyncio.sleep(.3); await P[1].screenshot(path=os.path.join(OUT, 'dirac_view1.png'))
            ok('every control has a description, Dirac view', await t(P[0], "[...document.querySelectorAll(TS)].filter(e=>e.getClientRects().length&&!e.disabled&&!tipFor(e)).length") == 0)
            await t(P[0], "(S.tab='signal',S.nd=['d',1],render(),1)"); ok('gain and delay in Signal', 'set this channel to −0.5 dB and 0.25 ms' in await P[0].inner_text('#insp')); await P[0].click('[data-a=seed]'); await asyncio.sleep(.3); ok('and from there to the graph', await t(P[0], "S.tab+S.dch+!!$('#dc')") == 'setup1true')
            n = await t(P[0], 'C().mx[2].findIndex(x=>x.on)')
            for i, x in enumerate(P):
                await t(x, 'A.ch({i:%d})' % n); await asyncio.sleep(.3); await x.screenshot(path=os.path.join(OUT, 'dirac%d.png' % i))
            m = await t(P[0], '(()=>{const m=mea(C(),%d);return[m.d,m.f(800),m.f(100)]})()' % n); print('   ', m)
            ok('drawn near 0 dB where the speaker plays', m[0] == 2 and abs(m[1]) < 1.5 and m[2] < -15)
            await P[0].click('[data-k=mon]'); ok('hide', 'There is a measurement' in await P[0].inner_text('#view'))
            y = await (await b.new_context()).new_page(); await y.goto('http://127.0.0.1:8097'); await asyncio.sleep(4)
            ok('a page opened later has it too', await t(y, 'S.mea?.n') == 'Projeto é')
            await P[1].click('#nav [data-v=setup]'); await P[1].screenshot(path=os.path.join(OUT, 'dirac_setup.png'), full_page=True)
            await P[1].click('[data-a=nomea]'); await asyncio.sleep(.5)
            ok('removed in every page', not await t(P[0], 'S.mea.c') and not await t(y, 'S.mea.c'))
            log = sorted(glob.glob(os.path.join(ROOT, 'logs', '*.jsonl')))[-1]
            W = [e['tx'] for e in map(json.loads, open(log)) if e['who'] == 'app' and e['tx'] and int(e['tx'][2:4], 16) not in (5, 8, 0x14, 0x31, 0x38, 0x39, 0x3d)]
            ok('nothing written to the DSP', not W); print('    writes', W[:5])
            print('errors', er)
    finally:
        lab.terminate()
asyncio.run(main())
