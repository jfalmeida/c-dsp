# Run from the repository root: python3 tests/t_mode.py
"""Dirac mode: the bridge saves, gives the DSP away to another program, and takes it back. The program here is a stand-in: it only writes a log like the real one."""
import os, sys, asyncio, json, glob, subprocess, stat, time
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); O = os.path.join(HERE, 'out'); os.makedirs(O, exist_ok=True); OUT = os.path.join(O, 'mode.txt')
LOG = os.path.join(os.getcwd(), 'dirac', 'build', 'usb.log'); os.makedirs(os.path.dirname(LOG), exist_ok=True)
STAND, HOW = os.path.join(O, 'stand.py'), os.path.join(O, 'how')
open(STAND, 'w').write('''#!%s
import time, sys
how, log = open(%r).read(), open(%r, "w")
def w(c): log.write("%%.3f -> command %%s, 9 bytes\\n" %% (time.time(), c)); log.flush()
if how == "fail": print("minidsp_dirac is already running.", flush=True); sys.exit(1)
print("usbnet: connected to the DSP through here", flush=True)
t = time.time()
while True:
    time.sleep(.1); s = time.time() - t; w("05")
    if how == "write" and s < 5: w("13")
    if how == "cut" and s > 1:
        w("13"); sys.exit(1)
    if how == "close" and s > 2: sys.exit(0)
''' % (sys.executable, HOW, LOG)); os.chmod(STAND, 0o755)
bad = 0
def ok(t, x, *m):
    global bad; bad += not x; print(('ok   ' if x else 'DIFF ') + t, *([] if x else m))
rows = lambda: [e for e in map(json.loads, open(sorted(glob.glob('logs/*'))[-1])) if e['tx']]
alive = lambda: subprocess.run(['pgrep', '-f', STAND], capture_output=True).stdout
async def main():
    env = dict(os.environ, DSP_LAB_PAGE=os.path.join(HERE, 'test.html'), DSP_LAB_DIRAC=STAND)
    q = subprocess.Popen([sys.executable, '-u', 'dsp_lab.py', 'fake', '--reset', '--no-browser'], env=env, stdout=open(OUT, 'w'), stderr=subprocess.STDOUT); er = []
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch()
            async def page(live=True):
                g = await (await b.new_context(viewport={'width': 1200, 'height': 800}, color_scheme='dark')).new_page(); g.on('pageerror', lambda e: er.append(str(e))); g.set_default_timeout(9000)
                await g.goto('http://localhost:8080/')
                if live: await st(g, 'Live')
                return g
            st = lambda g, x: g.wait_for_function("x=>document.querySelector('#st').textContent===x", arg=x, timeout=15000)
            T = lambda g, x: g.evaluate('x=>__t(x)', x)
            async def start(g, how):
                open(HOW, 'w').write(how); await T(g, "A.go({k:'tab',v:'dirac'}),1"); await g.click('[data-a=md]'); await g.click('#dy')
            await asyncio.sleep(1.5); A, B = await page(), await page()
            await T(A, "(S.hold=60,note('set',{hold:60}),mark('x'),C().outs[2].gain=-6.5,done(),1)"); await asyncio.sleep(.5)
            await start(A, 'write'); await st(A, 'Dirac Live'); await st(B, 'Dirac Live'); await A.wait_for_function("document.querySelector('#wait').textContent.includes('is using')")
            await A.screenshot(path=os.path.join(O, 'mode_on.png'))
            r = rows(); ok('saved before giving the DSP away', any(e['tx'][2:4] == '13' and e['tx'][4:6] == 'c0' for e in r), [e['tx'] for e in r[-5:]])
            n = len(rows()); await T(A, "A.vol({d:-1}),1"); await A.click('#hm'); await asyncio.sleep(.5); ok('nothing reaches the DSP meanwhile', len(rows()) == n)
            ok('changes are refused', 'Dirac Live' in await T(A, 'locked()'))
            D = await page(False); await st(D, 'Dirac Live'); ok('a page opened meanwhile is told', True)
            t = time.time(); await B.click('#wait [data-a=mdoff]'); await A.wait_for_function("document.querySelector('#wait').textContent.includes('Stopping')")
            await st(A, 'Live'); s = time.time() - t; ok('Stop waited for the writes', s > 2, s); await st(B, 'Live'); await st(D, 'Live'); ok('the program is gone', not alive())
            r = rows()[n:]; ok('first thing: end of the test signal', r[0]['tx'][:6] == '03451c', r[0]); ok('the preset is read again from the DSP', any(e['tx'][2:4] == '08' for e in r))
            ok('the change is there', await T(A, 'C().outs[2].gain') == -6.5)
            await start(A, 'close'); await st(B, 'Dirac Live'); await st(A, 'Live'); ok('closing Dirac Live ends it, no complaint', await T(A, 'dmE') == '')
            await start(A, 'cut'); await A.wait_for_function("__t('dmE')"); ok('a cut is reported', 'incomplete' in await T(A, 'dmE'), await T(A, 'dmE')); await st(A, 'Live')
            ok('and stays on the page', 'incomplete' in await A.inner_text('#view')); await A.screenshot(path=os.path.join(O, 'mode_cut.png'))
            await start(A, 'fail'); await A.wait_for_function("__t('dmE').includes('did not start')"); ok('a failure says why', 'already running' in await T(A, 'dmE')); await st(A, 'Live')
            await start(A, 'long'); await A.wait_for_function("document.querySelector('#wait').textContent.includes('is using')")
            m = await (await b.new_context(viewport={'width': 390, 'height': 800}, color_scheme='dark')).new_page(); await m.goto('http://localhost:8080/'); await st(m, 'Dirac Live'); await asyncio.sleep(.8); await m.screenshot(path=os.path.join(O, 'mode_phone.png'))
            q.send_signal(2); q.wait(25); ok('Ctrl+C takes the program with it', not alive())
            await b.close()
    finally:
        q.kill(); subprocess.run(['pkill', '-f', STAND])
    ok('no page errors', not er, er); ok('no bridge errors', 'ERROR' not in open(OUT).read() and 'Traceback' not in open(OUT).read(), open(OUT).read()[-1500:])
    sys.exit(bad > 0)
asyncio.run(main())
