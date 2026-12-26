# Run from the repository root: python3 tests/t_slow.py
"""Three pages at once on a DSP as slow as the real one (28 ms per question). All of them have to get the preset, and it is read once."""
import os, sys, json, glob, time, asyncio, subprocess, tempfile, shutil
from playwright.async_api import async_playwright
D = tempfile.mkdtemp(); bad = []; HERE = os.getcwd()
def ok(t, x, *m): print(('ok   ' if x else 'DIFF ') + t, *([] if x else m)); x or bad.append(t)
for f in ('dsp_lab.py', 'factory.xml'): shutil.copy(f, D)
q = subprocess.Popen([sys.executable, '-u', 'dsp_lab.py', '--no-browser', '--lag', '28', '--port', '8093', '--tcp', '5393'], cwd=D, env=dict(os.environ, DSP_LAB_PAGE=HERE + '/tests/test.html'), stdout=subprocess.DEVNULL)
def reads(): return sum(1 for l in open(glob.glob(D + '/logs/*')[-1]) if json.loads(l)['tx'][2:6] == '0801' and 'from the copy' not in json.loads(l)['note'])
async def main():
    await asyncio.sleep(1.5); er = []
    async with async_playwright() as p:
        b = await p.chromium.launch(); P = []
        async def page():
            g = await (await b.new_context(viewport={'width': 1200, 'height': 760})).new_page(); g.on('pageerror', lambda e: er.append(str(e))); g.T = lambda x: g.evaluate('x=>__t(x)', x); return g
        async def live(g, s=15):
            t = time.time()
            while time.time() - t < s:
                if (await g.inner_text('#st')).startswith('Live') and await g.evaluate("document.querySelector('#wait').hidden"): return round(time.time() - t, 1)
                await asyncio.sleep(.05)
        P = [await page() for _ in range(3)]
        await asyncio.gather(*(g.goto('http://localhost:8093/') for g in P)); t = await asyncio.gather(*(live(g) for g in P)); print('     opened in', t, 'readings', reads())
        ok('three pages open at once', None not in t and max(t) < 8, t); ok('  and it was read once', reads() == 1, reads())
        n = reads(); await P[0].T('(A.preset({i:2}),1)'); await asyncio.sleep(.3); ok('while it reads, nothing can be changed', not await P[0].evaluate("document.querySelector('#wait').hidden") and await P[0].is_disabled('#ps'))
        await asyncio.sleep(1.5); t = await asyncio.gather(*(live(g) for g in P)); print('     new preset in', t, '+ 1.8 s'); ok('all follow to a preset never read', None not in t and await P[1].T('S.p') == 2 and await P[2].T('S.p') == 2, t); ok('  read once', reads() - n == 1, reads() - n)
        n = reads(); s = time.time(); await P[1].T('(A.preset({i:0}),1)'); await asyncio.sleep(.1); await live(P[1]); s = time.time() - s; print('     back in %.1f s' % s); ok('back to one already read: quick', s < 2.5, s); await asyncio.sleep(2); ok('  not read again', reads() == n, reads() - n)
        await P[0].T('(A.preset({i:2}),1)'); await asyncio.sleep(4)  # a preset without made-up Dirac filters: reading those takes hundreds of questions
        g = await page(); await g.goto('http://localhost:8093/'); s = await live(g); print('     a new page in', s); ok('a page that comes later: quick', s is not None and s < 3, s); ok('no page errors', not er, er); await b.close()
try: asyncio.run(main())
finally: q.terminate()
sys.exit(len(bad))
