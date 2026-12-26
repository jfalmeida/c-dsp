# Run from the repository root: python3 tests/t_raw.py
"""The real mode over raw USB, with a stand-in for dirac/usbhost and a simulated DSP behind it: whole reports, junk after each answer, a counter at the end.
The Dirac filters have to arrive and be drawn, with their gain and delay."""
import os, sys, asyncio, json, glob, subprocess, tempfile, time
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); O = os.path.join(HERE, 'out'); os.makedirs(O, exist_ok=True); OUT = os.path.join(O, 'raw.txt')
D = tempfile.mkdtemp(); H = os.path.join(D, 'usbhost'); BUSY = os.path.join(D, 'busy')
open(H, 'w').write('''#!%s
import asyncio, sys, os
sys.path.insert(0, %r); sys.argv = ["x"]
import dsp_lab; from dsp_lab import Fake, split_frames
dsp_lab.STATE = %r
async def main():
    d = Fake(); await d.open(None); n = 0
    async def one(r, w):
        nonlocal n
        assert await r.readline() == b"CDSP-USB 1\\n"
        if os.path.exists(%r):
            w.write(b"NO another program has the DSP: close the plugin\\n"); return w.close()
        w.write(b"OK\\n")
        try:
            while True:
                x = await r.readexactly(64)
                for f in split_frames(x)[0][:1]:
                    y = await d.request(f)
                    if y:
                        n = n + 1 & 255; w.write(y[:63].ljust(63, b"\\xa5") + bytes([n])); d.save()
        except (EOFError, OSError): pass
        w.close()
    s = await asyncio.start_server(one, "127.0.0.1", 5334); await asyncio.Event().wait()
asyncio.run(main())
''' % (sys.executable, os.getcwd(), os.path.join(D, 'state.json'), BUSY)); os.chmod(H, 0o755)
bad = 0
def ok(t, x, *m):
    global bad; bad += not x; print(('ok   ' if x else 'DIFF ') + t, *([] if x else m))
async def main():
    er = []; open(BUSY, 'w'); env = dict(os.environ, DSP_LAB_PAGE=os.path.join(HERE, 'test.html'), DSP_LAB_USBHOST=H)
    q = subprocess.Popen([sys.executable, '-u', 'dsp_lab.py', 'real', '--write', '--no-browser', '--dirac', D], env=env, stdout=open(OUT, 'w'), stderr=subprocess.STDOUT)
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch(); g = await (await b.new_context(viewport={'width': 1200, 'height': 900}, color_scheme='dark')).new_page(); g.on('pageerror', lambda e: er.append(str(e)))
            T = lambda x: g.evaluate('x=>__t(x)', x); live = lambda: g.wait_for_function("document.querySelector('#st').textContent==='Live'", timeout=15000)
            await asyncio.sleep(1.5); await g.goto('http://localhost:8080/'); await asyncio.sleep(3); ok('says why the DSP cannot be used', 'another program has the DSP' in open(OUT).read())
            os.remove(BUSY); await live(); ok('connects when it is free', True)
            await T("(S.hold=0,mark('x'),C().outs[3].gain=-3.5,done(),1)"); await asyncio.sleep(1); await g.reload(); await live(); ok('a write is there after reading again', await T('C().outs[3].gain') == -3.5)
            await T("A.go({k:'tab',v:'dirac'}),1"); await g.wait_for_function("__t('!!dflP() && dfP < 0')", timeout=20000)
            F = json.loads(await T('JSON.stringify(dflP())')); D_ = await T('useD()'); ok('every filter in use arrives', all(F['v'][d] for d in D_), dict(F, v=0), await T('dfE'))
            ok('with gain and delay', all(F['g'][d] is not None and F['d'][d] is not None for d in D_), F['g'], F['d']); await asyncio.sleep(.5); await g.screenshot(path=os.path.join(O, 'raw.png'))
            await T("A.go({k:'tab',v:'setup'}),1"); i = g.locator('div.spk input').first; await i.fill(''); await i.press_sequentially('Tw A'); ok('a space can be typed in the name of a speaker', await i.input_value() == 'Tw A', await i.input_value())
            await b.close()
        q.send_signal(2); q.wait(20); ok('nothing left running', not subprocess.run(['pgrep', '-f', H], capture_output=True).stdout)
    finally:
        q.kill(); subprocess.run(['pkill', '-f', H])
    x = open(OUT).read(); ok('no errors', not er and 'Traceback' not in x and 'ERROR' not in x and 'not asked' not in x, er, x[-1500:]); sys.exit(bad > 0)
asyncio.run(main())
