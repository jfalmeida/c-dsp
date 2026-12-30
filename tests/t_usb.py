# Run from the repository root: python3 tests/t_usb.py
"""The USB link follows the pages: it opens with the first, closes after the last, and what was still to be saved is saved before."""
import os, sys, subprocess, asyncio, json, glob, struct, socket, shutil, stat, tempfile, time
sys.path.insert(0, os.getcwd()); sys.argv = ['x']
from playwright.async_api import async_playwright
from dsp_lab import seal
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, 'out', 'usb.txt'); os.makedirs(os.path.dirname(OUT), exist_ok=True)
env = dict(os.environ, DSP_LAB_PAGE=os.path.join(HERE, 'test.html'))
ok = lambda t, x, *m: print(('ok   ' if x else 'DIFF ') + t, *([] if x else m))
def lab(*a): return subprocess.Popen([sys.executable, '-u', 'dsp_lab.py', *a, '--no-browser', '--idle', '2'], env=env, stdout=open(OUT, 'w'), stderr=subprocess.STDOUT)
def out(): return open(OUT).read()
def usb(): return [x[8:].split(':')[0] for x in out().splitlines() if x.startswith('usb') and x[8:].split(':')[0] in ('on', 'off')]
def rows(who): return [e for e in map(json.loads, open(sorted(glob.glob('logs/*'))[-1])) if e['who'] == who and e['tx']]
STAND = '''#!%s
import asyncio, sys, json, os
sys.path.insert(0, %r); sys.argv = ["x"]
from dsp_lab import Fake, split_frames
import dsp_lab; dsp_lab.STATE = %r
async def main():
    d = Fake(); await d.open(None)
    async def one(r, w):
        while True:
            x = await r.read(300)
            if not x: break
            for f in split_frames(x)[0]:
                y = await d.request(f)
                if y: w.write(y[:max(1, y[0])])   # like the official helper: only as many bytes as the first one says
                d.save()
        w.close()
    s = await asyncio.start_server(one, "127.0.0.1", 5333)
    await asyncio.Event().wait()
asyncio.run(main())
'''
async def main():
    shutil.rmtree('logs', ignore_errors=True); er = []
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page():
            g = await (await b.new_context(viewport={'width': 1200, 'height': 800}, color_scheme='dark')).new_page(); g.on('pageerror', lambda e: er.append(str(e))); g.set_default_timeout(8000)
            await g.goto('http://localhost:8080/'); await g.wait_for_function("/^(Live|Read only)/.test(document.querySelector('#st').textContent)", timeout=15000); return g
        T = lambda g, x: g.evaluate('x=>__t(x)', x)
        gone = lambda g: T(g, "(connect=()=>{},closed=()=>{},ws.onclose=null,ws.close(),1)")   # like a phone that loses the network: no chance to save
        q = lab('fake', '--reset')
        try:
            await asyncio.sleep(1.5); ok('nobody there: USB not opened', usb() == [])
            A = await page(); ok('first page opens it', usb() == ['on']); B = await page(); ok('second page: still one link', usb() == ['on'])
            await T(A, "(S.hold=60,note('set',{hold:60}),mark('x'),C().outs[2].gain=-6.5,done(),1)"); await asyncio.sleep(.6)
            await gone(B); await asyncio.sleep(3); ok('one page left: stays open', usb() == ['on'] and not rows('lab'))
            await gone(A); await asyncio.sleep(1); ok('last page gone: waits a little', usb() == ['on']); await asyncio.sleep(2)
            w = rows('lab'); ok('saves the pending change, then closes', usb() == ['on', 'off'] and len(w) == 2 and w[0]['tx'][2:10] == '13c003%02x' % ((714 + 208) & 255)); print('    ', [x['tx'] for x in w])
            C = await page(); ok('a new page opens it again and finds the change saved', usb() == ['on', 'off', 'on'] and await T(C, 'C().outs[2].gain') == -6.5)
            # quick reload: no close in between
            await C.reload(); await asyncio.sleep(3); ok('reload does not close it', usb()[-1] == 'on' and len(usb()) == 3)
            # solo is not a change to save
            await T(C, "(S.hold=60,A.solo({i:0}),1)"); await asyncio.sleep(.5); n = await T(C, 'C().outs.filter((o,i)=>i&&o.on).length'); await gone(C); await asyncio.sleep(3); w = [x['tx'][4:6] for x in rows('lab')[2:]]; ok('a solo is taken out, and not saved', w == ['a0'] * n and n > 3); D = await page(); ok('  and the next page does not find it', await T(D, 'so.size') == 0 and await T(D, 'C().outs.filter(o=>o.on).length') == n + 1); await gone(D)
            # a client that never answers a ping
            s = socket.create_connection(('127.0.0.1', 8080)); s.send(b'GET /ws HTTP/1.1\r\nHost: localhost:8080\r\nOrigin: http://localhost:8080\r\nSec-WebSocket-Key: x\r\n\r\n'); n = len(usb()); await asyncio.sleep(12); mid = usb()[-1]; await asyncio.sleep(12)
            ok('a client that went silent is dropped', mid == 'on' and 'stopped answering' in out() and usb()[-1] == 'off'); s.close()
        finally: q.send_signal(2); q.wait(8)
        # the real mode, with a stand-in for the official helper that is started and stopped as a program
        d = tempfile.mkdtemp(); h = os.path.join(d, 'helper'); open(h, 'w').write(STAND % (sys.executable, os.getcwd(), os.path.join(d, 'state.json'))); os.chmod(h, 0o755)
        up = lambda: subprocess.run(['pgrep', '-f', h], capture_output=True, text=True).stdout.split()
        cmd = lambda x: subprocess.run(['ps', '-o', 'command=', '-p', str(x)], stdout=subprocess.PIPE, text=True).stdout
        def helpers(): return [x for x in up() if h in cmd(x) and 'dsp_lab.py' not in cmd(x)]
        for write in (False, True):
            q = lab('real', '--helper', h, *(['--write'] if write else []))
            try:
                await asyncio.sleep(1.5); a = len(helpers()); A = await page(); c = len(helpers()); ok('real%s: helper runs only with a page' % (', writing' if write else ''), a == 0 and c == 1)
                await T(A, "(S.hold=60,mark('x'),C().outs[3].gain=-3.5,done(),1)"); await asyncio.sleep(.6)
                if write:
                    await A.click('#nav [data-v=dirac]'); await asyncio.sleep(2.5); t = await A.inner_text('#view'); ok('filters through the helper: says why it cannot', 'cuts the answer short' in t)
                await gone(A); await asyncio.sleep(4); ok('  and stops after it', len(helpers()) == 0 and usb()[-1] == 'off'); ok('  pending change %s' % ('saved' if write else 'not written, read only'), len(rows('lab')) == (2 if write else 0))
                A = await page(); ok('  a new page starts it again', len(helpers()) == 1 and (await T(A, 'C().outs[3].gain') == -3.5) == write)
                subprocess.run(['kill', *helpers()]); await asyncio.sleep(6); ok('  DSP unplugged and back: the page reconnects', len(helpers()) == 1 and (await A.inner_text('#st')).startswith(('Live', 'Read only')), await A.inner_text('#st'), len(helpers())); await A.context.close()
            finally: q.send_signal(2); q.wait(8)
            await asyncio.sleep(.5); ok('  nothing left running', len(helpers()) == 0)
        print('errors', er); await b.close()
asyncio.run(main())
