# Run from the repository root: python3 tests/t_online.py   (needs wrangler, the local Cloudflare simulator: npm i wrangler, and WRANGLER=<path to node_modules/.bin/wrangler>)
"""Online access: the bench goes out to the server, pages come in through it with the password: the app, and the one that measures the link. Everything here is local."""
import os, sys, subprocess, asyncio, json, glob, shutil, tempfile, time, urllib.request, urllib.error, hashlib, signal
sys.path.insert(0, os.getcwd()); sys.argv = ['x']
from playwright.async_api import async_playwright
from dsp_lab import seal
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, 'out'); os.makedirs(OUT, exist_ok=True)
D = tempfile.mkdtemp(); TUN = os.path.join(D, 'tunnel.json'); PORT, SLOW, LAB = 8787, 8788, 8098; HOST = 'localhost:%d' % SLOW; DELAY = .04
env = dict(os.environ, DSP_LAB_PAGE=os.path.join(HERE, 'test.html'), DSP_LAB_TUNNEL=TUN)
bad = []
def ok(t, x, more=''): print(('ok   ' if x else 'DIFF ') + t, more); x or bad.append(t)
def lab(*a): return subprocess.Popen([sys.executable, '-u', 'dsp_lab.py', *a, '--no-browser', '--idle', '2', '--port', str(LAB), '--tcp', '5398', '--dirac', '/tmp/none'], env=env, stdout=open(os.path.join(OUT, 'online.txt'), 'a'), stderr=subprocess.STDOUT)
def out(): return open(os.path.join(OUT, 'online.txt')).read()
def server(): return subprocess.Popen([os.environ.get('WRANGLER', 'wrangler'), 'dev', '--port', str(PORT), '--persist-to', os.path.join(D, 'state')], env=dict(os.environ, CI='1', WRANGLER_SEND_METRICS='false'), stdout=open(os.path.join(OUT, 'wrangler.txt'), 'a'), stderr=subprocess.STDOUT, start_new_session=True)
def stop(q): os.killpg(q.pid, signal.SIGINT); q.wait(20)
key = lambda pw: hashlib.pbkdf2_hmac('sha256', pw.encode(), ('c-dsp ' + HOST).encode(), 50000).hex()
def http(path, data=None, host=HOST, **h):
    try: r = urllib.request.urlopen(urllib.request.Request('http://%s%s' % (host, path), data=data, headers=h), timeout=10); return r.status, dict(r.headers)
    except urllib.error.HTTPError as e: return e.code, dict(e.headers)
async def web(path, data=None, **h): return await asyncio.get_running_loop().run_in_executor(None, lambda: http(path, data, **h))
login = lambda pw, **h: web('/login', json.dumps({'k': key(pw)}).encode(), **dict({'Origin': 'http://' + HOST}, **h))
def rows(): return [json.loads(l) for f in sorted(glob.glob('logs/2*'))[-1:] for l in open(f)]
class Slow:
    old = set()
    """A network that takes DELAY each way, and that can be cut."""
    links, up, dead = set(), True, False  # dead: takes everything and passes nothing on, like a phone that changes network
    async def one(s, r, w):
        if not s.up: return w.close()
        try: r2, w2 = await asyncio.open_connection('localhost', PORT)
        except OSError: return w.close()
        s.links |= {w, w2}; old = s.old
        old |= {(r, w2), (r2, w)}
        async def go(a, b):
            q = asyncio.Queue()
            async def put():
                while True:
                    t, d = await q.get(); await asyncio.sleep(max(0, t - time.time()))
                    if not d: return b.close()
                    b.write(d)
            x = asyncio.ensure_future(put())
            try:
                while True:
                    d = await a.read(65536)
                    if s.dead and (a, b) in old: await asyncio.sleep(1e5)
                    q.put_nowait((time.time() + DELAY, d))
                    if not d: break
            except ConnectionError: b.close()
            await x
        await asyncio.gather(go(r, w2), go(r2, w), return_exceptions=True)
    def cut(s):
        for w in list(s.links): w.transport.abort()
        s.links = set()
async def until(f, t=20):
    e = time.time() + t
    while time.time() < e:
        try:
            x = f()
            if asyncio.iscoroutine(x): x = await x
        except Exception as z:  # the page is on its way to another one
            if 'context' not in str(z): raise
            x = False
        if x: return x
        await asyncio.sleep(.1)
    return False
async def main():
    open(os.path.join(OUT, 'online.txt'), 'w').close(); open(os.path.join(OUT, 'wrangler.txt'), 'w').close(); shutil.rmtree('logs', ignore_errors=True)
    for f in ('measurements.jsonl',): os.path.exists(f) and os.rename(f, f + '.old')
    W, q, net = server(), lab('--reset'), Slow(); er = []; s = await asyncio.start_server(net.one, 'localhost', SLOW)
    async def ready():
        try: return (await web('/me'))[0] == 401
        except OSError: return False
    try:
        ok('server starts, closed to strangers', await until(ready, 60))
        ok('nobody can sign in before the car', (await login('abcdefghij'))[0] == 409)
        async with async_playwright() as p:
            b = await p.chromium.launch()
            async def page(url, size=(1200, 800)):
                g = await (await b.new_context(viewport={'width': size[0], 'height': size[1]}, color_scheme='dark')).new_page(); g.on('pageerror', lambda e: er.append(str(e))); g.set_default_timeout(15000); await g.goto(url); return g
            A = await page('http://localhost:%d/' % LAB); await A.wait_for_function("document.querySelector('#st').textContent.startsWith('Live')"); T = lambda x: A.evaluate('x=>__t(x)', x)
            await A.click('#nav [data-v=setup]'); st = lambda: A.locator('section.sec', has_text='Online access').inner_text()
            ok('local only to start with', await A.get_attribute('[data-a=tun][data-v=""]', 'aria-pressed') == 'true' and not os.path.exists(TUN))
            await A.click('[data-a=tun][data-v="1"]'); await A.fill('#tu', 'https://%s/' % HOST); await A.fill('#tp', 'short'); await A.click('#tf button'); await asyncio.sleep(.4)
            ok('a short password is refused', 'at least 10' in await A.inner_text('#toast') and not os.path.exists(TUN))
            await A.fill('#tu', HOST); await A.fill('#tp', ' correct horse '); await A.screenshot(path=os.path.join(OUT, 'online_form.png')); await A.click('#tf button')
            ok('goes online with the password chosen in the app', await until(lambda: T("tn.st==='on'")), (await st())[-60:])
            t = open(TUN).read(); ok('the password itself is not kept', 'horse' not in t and key('correct horse') in t and oct(os.stat(TUN).st_mode & 0o777) == '0o600')
            ok('  nor told to a local page', 'horse' not in await T('JSON.stringify(tn)') and key('correct horse') not in await T('JSON.stringify(tn)'))
            await A.screenshot(path=os.path.join(OUT, 'online_on.png'))
            # who gets in
            ok('wrong password', (await login('wrong horse'))[0] == 401); ok('another site cannot sign in', (await login('correct horse', Origin='https://evil.example'))[0] == 403)
            c, h = await login('correct horse'); ck = h.get('Set-Cookie', ''); ok('right password', c == 200 and all(x in ck for x in ('__Host-dsp=', 'HttpOnly', 'Secure', 'SameSite=Strict')))
            v = ck.split(';')[0]; ok('cookie works, a changed one does not', (await web('/me', Cookie=v))[0] == 200 and (await web('/me', Cookie=v[:-1] + ('0' if v[-1] != '0' else '1')))[0] == 401 and (await web('/me', Cookie=v.replace('=1', '=2', 1)))[0] == 401)
            up = {'Upgrade': 'websocket', 'Connection': 'Upgrade', 'Sec-WebSocket-Key': 'dGhlIHNhbXBsZSBub25jZQ==', 'Sec-WebSocket-Version': '13'}
            ok('no page link without the cookie, or from another site', (await web('/ws', Origin='http://' + HOST, **up))[0] == 401 and (await web('/ws', Origin='https://evil.example', Cookie=v, **up))[0] == 403)
            ok('another bridge with another password stays out', (await web('/car', Authorization='Bearer ' + key('other password'), **up))[0] == 403 and await T("tn.st") == 'on')
            # a page from the internet
            await A.close(); await until(lambda: 'off: no page' in out()); ok('no page: USB closed, still online', 'usb     off' in out() and out().rstrip().splitlines()[-1].startswith('usb'))
            G = await page('http://%s/' % HOST, (1200, 800)); await G.wait_for_url('**/signin*'); await G.screenshot(path=os.path.join(OUT, 'online_signin.png')); say = lambda: G.inner_text('#st')
            await G.fill('#pw', 'nope nope nope'); await G.click('#in button'); ok('the page says the password is wrong', await until(lambda: G.evaluate("document.querySelector('#st').textContent.includes('not the password')")))
            await G.fill('#pw', 'correct horse'); await G.click('#in button'); t = time.time(); ok('the app opens and reads the preset', await until(lambda: G.evaluate("document.querySelector('#st')?.textContent==='Live'"), 20), '(%.1f s after the password)' % (time.time() - t)); ok('  which opened the USB again', out().count('usb     on') == 2)
            t = time.time(); await G.reload(); await until(lambda: G.evaluate("document.querySelector('#st')?.textContent==='Live'")); t = time.time() - t; ok('  and quickly the next time', t < 3, '(%.1f s)' % t)
            # it controls the DSP, and a local page follows, both ways
            A = await page('http://localhost:%d/' % LAB); await A.wait_for_function("document.querySelector('#st').textContent.startsWith('Live')"); await A.click('#nav [data-v=tune]'); await G.click('#nav [data-v=tune]')
            g0 = await T('C().outs[0].gain'); n = len(rows()); await G.click('[data-k="outs.0.gain"][data-d="0.5"]'); ok('a change made online reaches the DSP and the local page', await until(lambda: T('C().outs[0].gain===%g' % (g0 + .5)), 3), [x['tx'][2:12] for x in rows()[n:] if x['who'] == 'online' and x['tx'][2:4] == '13'])
            await A.click('[data-k="outs.0.gain"][data-d="-0.5"]'); ok('and the other way', await until(lambda: G.evaluate("document.querySelector('#c-outs-0-gain').value==='%g'" % g0), 3))
            await G.click('#nav [data-v=listen]'); await G.click('#hm'); ok('mute', await until(lambda: T('S.mute'), 3)); await asyncio.sleep(1); ok('  does not flicker back', await G.get_attribute('#hm', 'aria-pressed') == 'true'); await G.click('#hm'); await until(lambda: T('!S.mute'), 3)
            await G.click('.pre [data-i="1"]'); ok('another preset, which plays full range on the tweeters: muted, and asks', await until(lambda: G.is_visible('#dlg'), 6) and await until(lambda: T('S.p===1&&!!dev&&S.mute'), 4), await T('[S.p,!!dev,S.mute]')); await G.click('#dy'); ok('  plays after a yes', await until(lambda: T('!S.mute'), 4)); await G.click('.pre [data-i="0"]'); await asyncio.sleep(.2); await G.is_visible('#dy') and await G.click('#dy'); ok('  and back', await until(lambda: T('S.p===0&&!!dev'), 6)); await until(lambda: G.evaluate("document.querySelector('#st').textContent==='Live'"), 6)
            v0 = await T('S.vol'); n = len(rows()); await G.evaluate("document.querySelector('#vol').value=-12;document.querySelector('#vol').dispatchEvent(new Event('input',{bubbles:true}))"); await until(lambda: T('S.vol===-12'), 8); w = [int(x['tx'][4:6], 16) for x in rows()[n:] if x['tx'][2:4] == '42']; ok('the volume goes up in small steps', w[-1] == 24 and all(0 < a - b <= 3 for a, b in zip([-2 * v0] + w, w)), '%d steps' % len(w)); await A.close()
            await G.screenshot(path=os.path.join(OUT, 'online_app.png'))
            await asyncio.sleep(4); m0 = len(rows()); await asyncio.sleep(5); r = (len(rows()) - m0) / 5; print('     frames per second with the page still: %.0f' % r)
            # the network goes and comes back
            g1 = await G.evaluate("document.querySelector('#hv').textContent"); net.up = False; net.cut(); ok('says when the link breaks', await until(lambda: G.evaluate("/ffline|Connecting/.test(document.querySelector('#st').textContent)"), 5), await say()); await G.screenshot(path=os.path.join(OUT, 'online_off.png'))
            n = len(rows()); await G.click('[data-a=vol][data-d="1"] >> visible=true'); await G.click('.pre [data-i="2"]'); ok('  and refuses changes, with the reason', 'offline' in await G.inner_text('#toast') and await G.evaluate("document.querySelector('#hv').textContent") == g1); net.up = True
            ok('comes back by itself', await until(lambda: G.evaluate("document.querySelector('#st').textContent==='Live'"), 40)); await asyncio.sleep(1); ok('  and nothing was kept to send later', not [x for x in rows()[n:] if x['tx'][2:4] in ('42', '25', '13', '30')])
            # a network that dies without a word: the browser would take a minute to notice
            net.dead = True; t = time.time(); ok('silent network: the page locks by itself', await until(lambda: G.evaluate("/ffline|Connecting/.test(document.querySelector('#st').textContent)"), 25), '(after %.0f s)' % (time.time() - t)); net.old = set(); net.dead = False; ok('  and is back soon after', await until(lambda: G.evaluate("document.querySelector('#st').textContent==='Live'"), 60), '(after %.0f s)' % (time.time() - t))
            q.send_signal(2); q.wait(8); ok('car gone: the page is told', await until(lambda: G.evaluate("document.querySelector('#st').textContent==='Car offline'"), 30)); q = lab(); ok('it goes online again by itself after a restart', await until(lambda: G.evaluate("document.querySelector('#st').textContent==='Live'"), 40))
            # commands that the app does not use
            M = await G.context.new_page(); await M.set_viewport_size({'width': 900, 'height': 1100}); await M.goto('http://%s/test' % HOST); ok('the test page measures by itself', await until(lambda: M.evaluate("/enough|slow/.test(document.querySelector('#verdict').textContent)"), 40)); await M.screenshot(path=os.path.join(OUT, 'online_measure.png'), full_page=True)
            await until(lambda: os.path.exists('measurements.jsonl')); await asyncio.sleep(.3); m = json.loads(open('measurements.jsonl').read().splitlines()[-1])['measured']; print('    ', {k: v for k, v in m.items() if k != 'browser'})
            ok('the delay it sees is the one put there', 4000 * DELAY <= m['car']['middle'] < 4000 * DELAY + 60 and 2000 * DELAY <= m['server'] < 2000 * DELAY + 25, '(%d and %d ms)' % (4000 * DELAY, 2000 * DELAY)); ok('the preset comes whole, in one trip', m['preset']['pieces'] == 144 and m['preset']['ms'] < 4000 * DELAY + 600)
            n = len(rows()); await M.evaluate("(()=>{const f=(...b)=>Uint8Array.from([...b,b.reduce((a,x)=>a+x,0)&255]);ws.send(f(3,0x24,1));ws.send(new Uint8Array([0xfc,1,1,255,...f(3,0x11,0),...f(6,4,0xf0,0,1,1)]));const j=new TextEncoder().encode(JSON.stringify({on:false}));ws.send(Uint8Array.from([0xfb,...j]))})()"); await asyncio.sleep(1)
            r = [x for x in rows()[n:] if x['tx'][2:4] in ('24', '11', '04')]; ok('commands that the app does not use are stopped', len(r) == 3 and all(x['rx'] is None and 'STOPPED' in x['note'] for x in r)); ok('  and online it cannot change the settings', json.load(open(TUN))['on'])
            await M.click('#keep'); await asyncio.sleep(3); net.up = False; net.cut(); await asyncio.sleep(2); net.up = True; await until(lambda: M.evaluate("document.querySelector('#st').textContent==='Connected to the car.'"), 40); await asyncio.sleep(2); ok('measuring while driving counts the breaks', await M.evaluate('drive.gaps.length') == 1); await M.screenshot(path=os.path.join(OUT, 'online_drive.png'), full_page=True); await M.click('#keep'); await M.close(); await until(lambda: G.evaluate("document.querySelector('#st').textContent==='Live'"), 40)
            # change of password
            A = await page('http://localhost:%d/' % LAB); await A.wait_for_function("document.querySelector('#st').textContent.startsWith('Live')"); await A.click('#nav [data-v=setup]'); await until(lambda: T("tn.n===1")); await asyncio.sleep(.3); ok('Setup shows the page that is open from outside', '1 page open' in await st())
            await A.fill('#tp', 'another horse'); await A.fill('#to', 'correct horse'); await A.click('#tf button'); ok('new password: the old pages have to sign in again', await until(lambda: 'signin' in G.url) and (await web('/me', Cookie=v))[0] == 401); c2, h2 = await login('another horse'); v2 = h2.get('Set-Cookie', '').split(';')[0]; ok('  with the new one', (await login('correct horse'))[0] == 401 and c2 == 200 and json.load(open(TUN))['next'] is None)
            r = [x[0] for x in await asyncio.gather(*[web('/login', json.dumps({'k': key('guess number %d' % i)}).encode(), host='localhost:%d' % PORT, Origin='http://localhost:%d' % PORT) for i in range(20)])]; ok('20 guesses at once: 5 are looked at', 3 < r.count(401) <= 5 and r.count(401) + r.count(429) == 20, r)
            ok('  and then it waits', (await login('another horse'))[0] == 429); await A.fill('#tu', HOST); await A.click('#tf button'); ok('  but the car still gets in', await until(lambda: T("tn.st==='on'")))
            await A.click('[data-a=tun][data-v=""]'); await until(lambda: T('!tn.on')); ok('local only again', json.load(open(TUN))['on'] is False and await T('live()')); await A.click('[data-a=tun][data-v="1"]'); ok('and online with one tap, nothing to type', await until(lambda: T("tn.st==='on'")))
            # another bridge with the same password, as when the bench is left on with the ESP32 in the car
            TUN2 = os.path.join(D, 'tunnel2.json'); shutil.copy(TUN, TUN2); q2 = subprocess.Popen([sys.executable, '-u', 'dsp_lab.py', '--no-browser', '--port', '8099', '--tcp', '5399', '--dirac', '/tmp/none'], env=dict(env, DSP_LAB_TUNNEL=TUN2), stdout=subprocess.DEVNULL)
            ok('a second bridge takes the place, and the first says so', await until(lambda: T("tn.st==='other'"), 20)); await asyncio.sleep(35); ok('  and they do not fight for it', await T('tn.st') == 'other'); q2.send_signal(2); q2.wait(8); ok('  the first one comes back when the other leaves', await until(lambda: T("tn.st==='on'"), 45))
            # a page that loses the network without a goodbye: its side stays open and silent
            await G.close(); await until(lambda: T('tn.n===0')); await asyncio.sleep(.5)  # the wrong passwords above still block this address, so the page is made with a cookie from before
            z = await asyncio.open_connection('localhost', PORT); z[1].write(('GET /ws HTTP/1.1\r\nHost: %s\r\nOrigin: http://%s\r\nCookie: %s\r\n%s\r\n' % (HOST, HOST, v2, ''.join('%s: %s\r\n' % i for i in up.items()))).encode()); ok('a page opens and goes silent', await until(lambda: T('tn.n===1'))); t = time.time(); ok('it is dropped', await until(lambda: T('tn.n===0'), 45) and time.time() - t > 15, '(after %d s)' % (time.time() - t)); z[1].close()
            # the same server at another address, as when a domain of one's own is added to it: the key depends on the address
            H2 = ('localhost' if HOST.startswith('127') else '127.0.0.1') + HOST[HOST.index(':'):]
            for h in (H2, HOST):
                await A.fill('#tu', h); await A.fill('#tp', 'another horse'); await A.fill('#to', 'another horse'); await A.click('#tf button'); ok('moves to another address of the same server', await until(lambda: T("tn.st==='on'&&tn.host==='%s'" % h), 30) and json.load(open(TUN))['old'] is None and json.load(open(TUN))['next'] is None, open(TUN).read()[:60])
            H = await b.new_context(viewport={'width': 390, 'height': 800}, color_scheme='dark'); g = await H.new_page(); await g.goto('http://localhost:%d/' % LAB); await g.wait_for_timeout(1500); await g.click('#nav [data-v=setup]'); await g.wait_for_timeout(400); await g.locator('#tu').scroll_into_view_if_needed(); await g.screenshot(path=os.path.join(OUT, 'online_phone.png'))
            ok('nothing wider than a phone', await g.evaluate("document.querySelector('#view').scrollWidth<=innerWidth"))
            print('errors', er)
        ok('no error in the bench', 'Traceback' not in out() and 'exception' not in out().lower())
    finally:
        q.poll() is None and (q.send_signal(2), q.wait(8)); s.close(); net.cut(); stop(W); shutil.rmtree(D, ignore_errors=True)
        for f in ('measurements.jsonl',): os.path.exists(f + '.old') and os.replace(f + '.old', f)
    print('ALL OK' if not bad and not er else 'PROBLEMS: %s' % bad)
asyncio.run(main())
