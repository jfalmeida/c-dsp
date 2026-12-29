# Run from the repository root: IDF_PATH=... WRANGLER=... python3 tests/t_esp_online.py   (after t_esp.py, which says how the rest works)
"""The firmware of the ESP32, built for this computer, going out to the server (wrangler, the local Cloudflare simulator)."""
import os, sys, asyncio, json, shutil, signal, subprocess, tempfile, time
sys.path.insert(0, os.getcwd()); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from playwright.async_api import async_playwright
import t_esp as E
from t_esp import ok, until
S = 'localhost:8787'; W = tempfile.mkdtemp()
async def main():
    open(E.OUT, 'w'); U = E.Usb(); srv = await asyncio.start_server(U.serve, '127.0.0.1', 5334); q = E.bridge()
    sv = subprocess.Popen([os.environ.get('WRANGLER', 'wrangler'), 'dev', '--port', '8787', '--persist-to', W], env=dict(os.environ, CI='1', WRANGLER_SEND_METRICS='false'), stdout=open(os.path.join(E.O, 'wrangler.txt'), 'w'), stderr=subprocess.STDOUT, start_new_session=True)
    async def up():
        try: w = (await asyncio.open_connection('localhost', 8787))[1]; w.close(); return True
        except OSError: return False
    try:
        await until(up, 60); await asyncio.sleep(2)
        async with async_playwright() as p:
            b = await p.chromium.launch(); T = lambda g, x: g.evaluate('x=>__t(x)', x); st = lambda g: g.evaluate("document.querySelector('#st')?.textContent||''"); live = lambda g, t=25: until(lambda: g.evaluate("(document.querySelector('#st')?.textContent||'').startsWith('Live')"), t)
            async def new(u): g = await (await b.new_context(viewport={'width': 1200, 'height': 800})).new_page(); await g.goto(u); return g
            async def sign(g, pw): await g.wait_for_url('**/signin*'); await g.fill('#pw', pw); await g.click('#in button')
            A = await new('http://localhost:%d/' % E.PORT); ok('local page live', await live(A)); ok('  it shows the version', await T(A, "tn.fw") == '0.3.0')
            async def put(host, pw, old=''): await T(A, "(tunTx({on:true,url:%s,pw:%s,old:%s}),1)" % (json.dumps(host), json.dumps(pw), json.dumps(old)))
            await put(S, 'short'); ok('a short password is refused', await until(lambda: T(A, "tnE==='short'"))); await put('not an address', 'long enough yes'); ok('and a bad address', await until(lambda: T(A, "tnE==='url'")))
            await put('https://%s/' % S, ' correct horse '); ok('goes online', await until(lambda: T(A, "tn.st==='on'"), 20), await T(A, 'tn.st')); x = b''.join(open(os.path.join(E.K, f), 'rb').read() for f in os.listdir(E.K)); ok('  the password is not kept', b'horse' not in x)
            ok('  nor in the log', not any(k in E.get('/log')[1] for k in (b'horse', b'Bearer')))
            G = await new('http://%s/' % S); await sign(G, 'correct horse'); t = time.time(); ok('a page from the internet', await live(G), await st(G)); print('     %.1f s' % (time.time() - t))
            await T(A, "(S.hold=1,note('set',{hold:1,cap:-10,t:Date.now()}),1)"); await G.click('#nav [data-v=tune]'); g0 = await T(A, 'C().outs[0].gain'); await G.click('[data-k="outs.0.gain"][data-d="0.5"]')
            ok('  it changes the DSP, and the local page follows', await until(lambda: T(A, 'C().outs[0].gain===%g' % (g0 + .5))) and U.plays(E.G(0)) == g0 + .5); ok('  saved', await until(lambda: U.flash(E.G(0)) == g0 + .5, 14))
            await G.evaluate("new Promise(r=>{const w=new WebSocket('ws://'+location.host+'/ws');w.onopen=()=>{w.send(Uint8Array.from([0xfb,...new TextEncoder().encode('{\"on\":false}')]));setTimeout(()=>{w.close();r()},500)}})"); ok('  it cannot change the settings', await T(A, 'tn.on')); ok('Setup counts it', await until(lambda: T(A, 'tn.n===1')))
            c, x = E.get('/update', b'\xe9' + bytes(5000), Origin='http://localhost:%d' % E.PORT); ok('update without the password: no', c == 403); c, x = E.get('/update', b'\xe9' + bytes(5000), Origin='http://localhost:%d' % E.PORT, X_Pass='correct%20horse'); ok('  with it: yes', c == 200, c, x)
            q.kill(); ok('car gone: the page is told', await until(lambda: G.evaluate("document.querySelector('#st').textContent==='Car offline'"), 30)); q = E.bridge(); ok('  and it is back by itself', await live(G, 40)); ok('local page too', await live(A, 20))
            await put(S, 'another horse', 'correct horse'); ok('new password: the old page signs in again', await until(lambda: 'signin' in G.url, 15)); await sign(G, 'another horse'); ok('  and it works', await live(G))
            K2 = tempfile.mkdtemp(); shutil.copy(os.path.join(E.K, 'tun'), K2); q2 = subprocess.Popen([E.BR, '8099', K2, os.path.join(E.HERE, 'test.html')], stdout=subprocess.DEVNULL); ok('a second bridge takes the place, and the first says so', await until(lambda: T(A, "tn.st==='other'"), 20)); q2.kill(); ok('  the first comes back when the other leaves', await until(lambda: T(A, "tn.st==='on'"), 60))
            await b.close()
    finally:
        q.kill(); os.killpg(sv.pid, signal.SIGINT); sv.wait(20)
    x = open(E.OUT).read(); ok('no memory errors', 'Sanitizer' not in x and 'runtime error' not in x, x[x.find('ERROR'):][:2500]); srv.close(); sys.exit(E.bad > 0)
asyncio.run(main())
