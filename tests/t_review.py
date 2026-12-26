# Run from the repository root: python3 tests/t_review.py   (needs factory.xml beside dsp_lab.py, and Playwright)
"""What the review of 24/12/2026 found, each as it was reproduced. The bench runs in here, behind a network with a delay that can be cut, and
"knob" changes the simulated DSP behind everybody's back, as the wired knob and the remote do."""
import os, sys, asyncio, json, struct, tempfile, time, math
sys.path.insert(0, os.getcwd()); sys.argv = ['x']; HERE = os.path.dirname(os.path.abspath(__file__)); D = tempfile.mkdtemp()
os.environ['DSP_LAB_PAGE'] = os.path.join(HERE, 'test.html'); os.environ['DSP_LAB_TUNNEL'] = os.path.join(D, 'tunnel.json')
import dsp_lab
from dsp_lab import Fake, Hub, Projects, Real, seal
from playwright.async_api import async_playwright
dsp_lab.STATE, dsp_lab.LOGS, dsp_lab.LEARNED = (os.path.join(D, x) for x in ('state.json', 'logs', 'learned.json'))
OUT = os.path.join(HERE, 'out'); os.makedirs(OUT, exist_ok=True); PORT, SLOW = 8071, 8072; bad, er = [], []
only = os.environ.get('ONLY')
def ok(t, x, *m): print(('ok   ' if x else 'DIFF ') + t, *([] if x else m)); x or bad.append(t)
f32 = lambda b: round(struct.unpack('<f', b)[0], 2)
class Net:
    delay, links = 0, set()
    async def one(s, r, w):
        r2, w2 = await asyncio.open_connection('127.0.0.1', PORT); s.links |= {w, w2}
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
                    d = await a.read(65536); q.put_nowait((time.time() + s.delay, d))
                    if not d: break
            except ConnectionError: b.close()
            await x
        await asyncio.gather(go(r, w2), go(r2, w), return_exceptions=True)
    def cut(s):
        for w in list(s.links): w.transport.abort()
        s.links = set()
async def until(f, t=8):
    e = time.time() + t
    while time.time() < e:
        x = f()
        if asyncio.iscoroutine(x): x = await x
        if x: return x
        await asyncio.sleep(.04)
    return False
async def say_is(g, x): return await g.evaluate("document.querySelector('#st').textContent") == x
async def main():
    d = Fake(); hub = Hub(d, True, 0); hub.idle = 1.5; hub.projects = Projects(None); net = Net(); print_, sys.stdout = sys.stdout, sys.stdout
    web = await asyncio.start_server(hub.web, '127.0.0.1', PORT); slow = await asyncio.start_server(net.one, '127.0.0.1', SLOW)
    dsp_lab.print = lambda *a, **k: None  # the bench talks a lot
    ram, flash = lambda a: f32(d.word(a)), lambda a, p=None: f32(d.sets[d.mem[0xFFD8] & 3 if p is None else p][a])
    G1, HP1 = 714, 796  # gain and first high-pass coefficient of output 1, a tweeter
    def knob(preset=None, vol=None):
        if preset is not None: d.ram = {}; d.mem[0xFFD8] = preset
        if vol is not None: d.mem[0xFFDA] = int(-2 * vol)
    vol = lambda: -d.mem[0xFFDA] / 2
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(port=PORT, ctx=None, **k):
            c = ctx or await b.new_context(**dict(dict(viewport={'width': 1180, 'height': 780}, color_scheme='dark'), **k)); g = await c.new_page(); g.on('pageerror', lambda e: er.append(str(e))); g.set_default_timeout(5000)
            await g.goto('http://127.0.0.1:%d/' % port); await live(g); return g
        live = lambda g, t=10: until(lambda: g.evaluate("document.querySelector('#st').textContent.startsWith('Live')"), t)
        T = lambda g, x: g.evaluate('x=>__t(x)', x)
        toast = lambda g: g.inner_text('#toast')
        yes = lambda g: until(lambda: g.is_visible('#dy'), 1.5)
        async def close(*P):
            for g in P: await g.context.close()
            await until(lambda: not hub.is_open, 6)
        async def seed(g):  # two presets with safe tweeters, saved
            for i in (1, 0):
                await T(g, 'A.preset({i:%d})' % i); await asyncio.sleep(.5); await yes(g) and await g.click('#dy'); await live(g); await T(g, "(change('s',()=>(S.cfg[S.p]=newBase(),C().name='P'+(S.p+1))),1)"); await asyncio.sleep(.5)
            await T(g, "(S.hold=30,note('set',{hold:30}),commit(),1)"); await asyncio.sleep(.4)
        A = await page(); await seed(A); base = flash(G1)
        # ---- volume
        d.mem[0xFFDA] = 100; await until(lambda: T(A, 'S.vol===-50')); await T(A, '(setVol(-20),1)'); await asyncio.sleep(.5); knob(vol=-70); await asyncio.sleep(1.2); ok('the knob stops a volume that is going up', vol() == -70 and await T(A, 'S.vol') == -70, vol())
        knob(vol=-30); await until(lambda: T(A, 'S.vol===-30')); await T(A, "(knob_=1,A.vol({d:1}),1)") if False else None
        net.delay = .1; B = await page(SLOW); await until(lambda: T(B, 'S.vol===-30')); knob(vol=-60); await B.locator('[data-a=vol][data-d="1"]').last.click(); await asyncio.sleep(1); ok('+ just after the knob went down does not bring the volume back', vol() == -60 and await until(lambda: T(B, 'S.vol===-60'), 2), vol())
        knob(vol=-30); await until(lambda: T(B, 'S.vol===-30')); knob(vol=-60); await B.click('[data-a=sub][data-d="-1"]'); await asyncio.sleep(.8); ok('the subwoofer level does not carry an old volume', vol() == -60, vol())
        n = vol(); await T(B, '(setVol(-40),1)'); ok('a normal change gets there', await until(lambda: vol() == -40, 4)); await close(B); net.delay = 0
        # ---- presets
        X = await page(SLOW); net.delay = .1; g1 = flash(G1, 1); knob(preset=1); await T(X, "(set('outs.0.gain',C().outs[0].gain+3),1)"); await asyncio.sleep(.3); ok('a change made as the knob goes to another preset does not land there', ram(G1) == g1 and flash(G1, 1) == g1, ram(G1)); ok('  and the page follows', await until(lambda: T(X, 'S.p===1&&!!dev'), 4)); knob(preset=0); await until(lambda: T(X, 'S.p===0&&!!dev'), 4); await until(lambda: T(A, 'S.p===0&&!!dev'), 4)
        await X.click('#nav [data-v=tune]'); await T(X, "(set('outs.0.hp.f',900),1)"); ok('a tweeter under its limit asks', await yes(X)); knob(preset=1); ok('  and the question goes away when the preset changes', await until(lambda: X.is_hidden('#dlg'), 3)); knob(preset=0); await until(lambda: T(X, 'S.p===0&&!!dev'), 4); await until(lambda: T(A, 'S.p===0&&!!dev'), 4); net.delay = 0
        await X.fill('#c-outs-0-gain', '-1'); knob(preset=1); await until(lambda: T(X, 'S.p===1&&!!dev'), 4); await asyncio.sleep(.5); ok('a value half typed does not land in the other preset', ram(G1) == g1 and flash(G1, 1) == g1, ram(G1)); knob(preset=0); await until(lambda: T(X, 'S.p===0&&!!dev'), 4); await until(lambda: T(A, 'S.p===0&&!!dev'), 4)
        # ---- while the Dirac filter is read
        d.lag = .004; await T(X, "(S.dfl=[null,null,null,null],dfT='',1)"); r = await until(lambda: T(X, 'dfP>0'), 5); knob(preset=1); ok('reading the Dirac filter does not hide a change of preset', r and await until(lambda: T(X, 'S.p===1'), 1.5), r); knob(preset=0); await until(lambda: T(X, 'S.p===0&&!!dev'), 4); await until(lambda: T(A, 'S.p===0&&!!dev'), 4); d.lag = 0
        # ---- changes not saved yet, and other pages
        await asyncio.sleep(1.5); await until(lambda: T(A, 'S.p===0&&!!dev&&!pl')); await until(lambda: T(X, 'S.p===0&&!!dev&&!pl'))
        f0 = flash(G1); await T(A, "(set('outs.0.gain',-20),1)"); await asyncio.sleep(.3); ok('plays, not saved', ram(G1) == -20 and flash(G1) == f0, ram(G1), flash(G1), f0, base, await T(A, 'S.hold')); Y = await page(); ok('a page opened now sees what plays', await T(Y, 'C().outs[0].gain') == -20 and flash(G1) == -20); ok('  and the first page knows it is saved', await until(lambda: T(A, '!uns'), 2))
        await T(A, "(set('outs.0.gain',-4),1)"); await asyncio.sleep(.3); await T(A, '(connect=()=>{},closed=()=>{},ws.onclose=null,ws.close(),1)'); await T(Y, "(change('n',()=>(S.cfg[S.p]=newBase(),C().outs[0].gain=-22)),1)"); await asyncio.sleep(.5); await close(X, Y, A); ok('what a lost page left to save does not come back over something newer', flash(G1) == -22, flash(G1))
        A = await page(); await T(A, "(set('outs.0.gain',-9),1)"); await asyncio.sleep(.2); await T(A, '(connect=()=>{},closed=()=>{},ws.onclose=null,ws.close(),1)'); C = await page(); await T(C, "(set('outs.1.gain',-8),1)"); await asyncio.sleep(.2); await T(C, '(connect=()=>{},closed=()=>{},ws.onclose=null,ws.close(),1)'); await close(A, C); ok('two pages gone, both changes saved', (flash(G1), flash(G1 + 104)) == (-9, -8), (flash(G1), flash(G1 + 104)))
        # ---- the link is cut
        net.delay = .15; A = await page(SLOW); await T(A, "(set('outs.0.hp.f',8000),1)"); await asyncio.sleep(1); h8 = f32(d.word(HP1)); await T(A, '(A.undo(),1)'); await asyncio.sleep(.02); net.cut(); await asyncio.sleep(.3); await live(A, 12); await asyncio.sleep(1)
        want = await T(A, "xo(C().outs[0].hp,true,4)[0][0]"); ok('after a cut the page shows what plays', abs(struct.unpack('<f', d.word(HP1))[0] - want) < 1e-6, h8, want); ok('  and it is what is saved', d.word(HP1) == d.sets[0][HP1])
        await T(A, '(A.solo({i:0}),1)'); await until(lambda: struct.unpack('<i', d.word(712 + 208))[0] == 1); await T(A, '(A.solo({i:0}),1)'); net.cut(); await asyncio.sleep(.3); await live(A, 12); await asyncio.sleep(1); s = await T(A, 'so.size'); ok('  a solo too', (struct.unpack('<i', d.word(712 + 208))[0] == 1) == bool(s), s)
        await T(A, '(so.clear(),nq.clear(),sync(),1)'); await asyncio.sleep(1)
        flips = await T(A, "(()=>{window.fl=[];let l=0;setInterval(()=>{if(so.size!==l){l=so.size;fl.push(l)}},5);A.solo({i:0});setTimeout(()=>A.solo({i:0}),250);return 1})()"); await asyncio.sleep(2); ok('solo on and off does not flicker on a slow link', await A.evaluate('fl') == [1, 0], await A.evaluate('fl')); await close(A); net.delay = 0
        # ---- undo, two pages
        A, C = await page(), await page(); await T(A, "(set('outs.4.gain',-3),1)"); await asyncio.sleep(.4); await T(C, "(set('outs.0.gain',-11),1)"); await asyncio.sleep(.5); g4 = await T(A, 'JSON.parse(U[U.length-1][1]).outs[4].gain'); await T(A, '(A.undo(),1)'); await asyncio.sleep(.5); ok('undo takes back only what this page did', (ram(G1), ram(714 + 416)) == (-11, g4), (ram(G1), ram(714 + 416), g4))
        await T(A, "(set('outs.0.gain',-12),1)"); await T(C, "(set('outs.0.gain',-8),1)"); await asyncio.sleep(1); a, c = await T(A, 'C().outs[0].gain'), await T(C, 'C().outs[0].gain'); ok('the same value changed on two pages at once: both show what plays', a == c == ram(G1), a, c, ram(G1))
        await T(C, "(()=>{const o=echo;echo=u=>{o(u);echo=o;set('outs.0.gain',-7)}})()"); await T(A, "(set('outs.0.gain',-13),1)"); await asyncio.sleep(1); a, c = await T(A, 'C().outs[0].gain'), await T(C, 'C().outs[0].gain'); ok('  also when one arrives just after the other page was touched', a == c == ram(G1) == -7, a, c, ram(G1)); await close(C)
        await A.reload(); await live(A); N = await page(); await N.click('#nav [data-v=tune]'); ok('a new browser has no example to undo to', await N.is_disabled('#bu')); await close(N)
        # ---- tweeters
        ok('a 2 kHz, 12 dB per octave high-pass is let through, and less is not', await T(A, "(()=>{const o=clone(C().outs[0]),r=(f,t)=>{const c=clone(C());c.outs[0].hp=fx(f,t,false);return !!(risky(c)&&risky(c).name===o.name)};return [r(2000,'LR_2'),r(1990,'LR_2'),r(2000,'BW_1')].join()})()") == 'false,true,true')
        await T(A, '(S.guard=5000,1)')
        await A.click('#nav [data-v=tune]'); await T(A, '(A.ch({i:2}),1)'); await T(A, "(S.more=true,render(),1)"); h0 = await T(A, 'JSON.stringify(C().outs[0])'); await A.select_option('#c-outs-2-lx', '0'); ok('giving the crossover of a midrange to a tweeter asks', await yes(A)); await A.click('#dn'); ok('  and nothing changed', await T(A, 'JSON.stringify(C().outs[0])') == h0)
        await T(A, '(A.ch({i:0}),1)'); await T(A, "(S.more=true,render(),1)"); await A.select_option('#c-outs-0-lx', '2'); await asyncio.sleep(.3); q1 = await yes(A); ok('same as: what is on screen goes to the other', not q1 and await T(A, 'JSON.stringify(C().outs[2].hp)') == await T(A, 'JSON.stringify(C().outs[0].hp)') and await T(A, 'JSON.stringify(C().outs[0].hp)') == json.dumps(json.loads(h0)['hp'], separators=(',', ':'))); await T(A, "(set('outs.0.lx',-1),1)")
        await T(A, "(S.sect='eq',A.ch({i:6}),1)"); await A.click('button.add'); await A.click('button.add'); await A.click('button.add'); ok('three taps on Add a band give three bands', await A.locator('.bnd [data-a=band]').count() == 3); sh = f"#c-outs-6-peq-{await T(A, 'S.band')}-t"; qq = []
        for t in ('SL', 'SH', 'APF', 'PK'):
            await A.select_option(sh, t); await asyncio.sleep(.2); qq += [await T(A, 'C().outs[6].peq[S.band].q'), float((await A.input_value(sh[:-1] + 'q')).replace(',', '.'))]
        ok('changing the shape sets its Q, in the preset and on screen', qq == [.7] * 6 + [4.3] * 2, qq)
        await T(A, "(S.sect='xo',1)")
        await T(A, "(set('outs.0.lx',-1),set('outs.0.hp.f',3000),1)"); await yes(A); await A.click('#dy'); await T(A, "(set('outs.0.hp.f',1000),1)"); ok('one yes is not a yes for ever', await yes(A)); await A.click('#dn'); await T(A, "(set('outs.1.hp.by',true),1)"); ok('  nor for the other tweeter', await yes(A)); await A.click('#dn'); await T(A, "(set('outs.0.hp.t','BW_1'),1)"); ok('6 dB per octave asks too', await yes(A)); await A.click('#dn'); await T(A, "(set('outs.0.hp.f',5000),1)")
        await T(A, "(A.cp({i:3}),1)"); await A.click('#dy'); ok('copy over another preset: written in the DSP', await until(lambda: T(A, 'S.p===3&&!!dev&&!pl'), 5) and await until(lambda: flash(G1, 3) == flash(G1, 0), 4) and abs(f32(d.sets[3][HP1]) - await T(A, 'xo(C().outs[0].hp,true,4)[0][0]')) < .01 and flash(G1, 3) == await T(A, 'C().outs[0].gain'), f32(d.sets[3][HP1]), flash(G1, 3)); ok('  and it plays', await until(lambda: d.mem[0xFFDB] == 0, 3) and not await T(A, 'S.mute'))
        d.sets[2].update({a: v for a, v in dsp_lab.FACTORY.items()}); await T(A, '(A.preset({i:2}),1)'); ok('a preset nobody looked at, with the tweeters open: muted, and asks', await until(lambda: A.is_visible('#dy'), 4) and d.mem[0xFFDB] == 1, await A.inner_text('#dlg')); await A.click('#dn'); await T(A, '(A.preset({i:0}),A.mute(),1)'); await live(A); await asyncio.sleep(.5)
        if await T(A, 'S.mute'): await T(A, '(A.mute(),1)')
        # ---- fields and touches
        await A.click('#nav [data-v=tune]'); await T(A, '(A.all12(),1)'); await A.fill('#c-outs-0-gain', '-7'); await A.click('[data-k="outs.1.gain"][data-d="0.5"]'); g2 = await T(A, 'C().outs[1].gain'); await asyncio.sleep(.2); ok('the first tap after typing counts', await T(A, 'C().outs[0].gain') == -7 and g2 != -8, g2)
        await A.focus('#c-outs-0-gain'); await A.keyboard.press('Control+a'); await A.keyboard.type('-4,5'); await A.keyboard.press('Enter'); ok('a decimal comma', await T(A, 'C().outs[0].gain') == -4.5, await T(A, 'C().outs[0].gain'))
        await A.click('#nav [data-v=setup]'); c0 = await T(A, 'S.cap'); await A.fill('#cap', ''); await A.keyboard.press('Tab'); ok('an empty limit keeps the old one', await T(A, 'S.cap') == c0); await A.fill('#cap', '12'); await A.keyboard.press('Tab'); ok('  and 12 is taken as -12', await T(A, 'S.cap') == -12); await A.fill('#cap', '-10'); await A.keyboard.press('Tab'); await close(A)
        knob(vol=-40); M = await page(viewport={'width': 390, 'height': 800}, has_touch=True, is_mobile=True); cdp = await M.context.new_cdp_session(M)
        async def swipe(x, y, dx, dy, n=12):
            await cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y}]})
            for i in range(1, n + 1): await cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': x + dx * i / n, 'y': y + dy * i / n}]}); await asyncio.sleep(.02)
            await cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []}); await asyncio.sleep(.9)
        await until(lambda: T(M, 'S.vol===-40')); r = await M.locator('.trk').first.bounding_box(); X0, Y0 = r['x'] + r['width'] * .9, r['y'] + r['height'] / 2
        await swipe(X0, Y0, 0, -120); ok('phone: a swipe over the volume scrolls and changes nothing', vol() == -40, vol()); await M.evaluate("document.querySelector('#view').scrollTop=0"); await M.touchscreen.tap(X0, Y0); await asyncio.sleep(.6); ok('  nor does a touch', vol() == -40, vol()); await swipe(X0, Y0, -60, 0); ok('  sliding sideways moves it from where it was', -60 < vol() < -42, vol())
        await M.click('#nav [data-v=tune]'); await T(M, "(change('x',c=>{c.outs[2].hp=fx(315,'LR_4',false);c.outs[2].peq[0]=pk(315,-4,2);c.outs[2].lx=-1;c.outs[2].lq=-1}),S.sect='eq',A.ch({i:2}),1)"); await asyncio.sleep(.3)
        await M.evaluate("document.querySelector('#ec').scrollIntoView({block:'center'})"); q = await M.locator('#ec [data-n="0"] circle').nth(1).bounding_box(); x, y = q['x'] + q['width'] / 2, q['y'] + q['height'] / 2; await swipe(x, y, 50, 30); r = await T(M, '[C().outs[2].hp.f,C().outs[2].peq[0].f,C().outs[2].peq[0].g]'); ok('an EQ point over a crossover line: the point moves', r[0] == 315 and r[1] > 330 and r[2] < -4, r)
        await M.click('.tabs [data-v=xo]'); await M.evaluate("document.querySelector('#ec').scrollIntoView({block:'center'})"); q = await M.locator('#ec [data-x=hp] line').bounding_box(); await swipe(q['x'], q['y'] + 20, 4, -90); ok('a swipe over the crossover changes nothing', await T(M, 'C().outs[2].hp.f') == 315); await M.evaluate("document.querySelector('#ec').scrollIntoView({block:'center'})"); q = await M.locator('#ec [data-x=hp] line').bounding_box(); await swipe(q['x'] + 15, q['y'] + 20, 60, 0); f = await T(M, 'C().outs[2].hp.f'); ok('  sideways it follows the finger', 400 < f < 1500, f)
        await close(M)
        # ---- the real DSP says things nobody asked, and can be late
        R = Real('x'); R.w = type('W', (), {'is_closing': lambda s: False, 'write': lambda s, f: sent.append(f)})(); R.hub = hub; sent = []; R.r = asyncio.StreamReader(); t = asyncio.ensure_future(R.read()); say = lambda *x: R.r.feed_data(bytes(x))
        q = asyncio.ensure_future(R.request(seal([9, 0x13, 0xA0, 2, 0xCA, 0, 0, 0, 0]))); await asyncio.sleep(.05); say(8, 5, 0xFF, 0xD8, 1, 0, 60, 0); await asyncio.sleep(.05); a = q.done(); say(1); ok('a notice is not the answer to a write', not a and await q == b'\1')
        q = asyncio.ensure_future(R.request(seal([5, 5, 0xFF, 0xE9, 1]))); await asyncio.sleep(.05); say(5, 5, 0xFF, 0xD8, 0); await asyncio.sleep(.05); a = q.done(); say(5, 5, 0xFF, 0xE9, 24); ok('  nor is the answer to another read', not a and (await q)[4] == 24)
        q = asyncio.ensure_future(R.request(seal([9, 0x13, 0xA0, 2, 0xCA, 0, 0, 0, 0]))); ok('no answer in time', await q is None); sent.clear(); q = asyncio.ensure_future(R.request(seal([9, 0x13, 0xA0, 3, 0x32, 0, 0, 0, 0]))); await asyncio.sleep(.05); say(1); await asyncio.sleep(.05); say(5, 5, 0xFF, 0xA1, 98); await asyncio.sleep(.05); a = q.done(); say(1); ok('  and one that comes late is not given to the next write', not a and await q == b'\1' and [f[1] for f in sent] == [5, 0x13]); t.cancel()
        # ---- a page left alone
        for c in list(b.contexts): await c.close()
        await until(lambda: not hub.pages, 6); knob(0); A = await page(); await T(A, "(S.hold=10,set('outs.6.gain',-3),1)"); f0 = flash(714 + 624); await A.evaluate("Object.defineProperty(document,'hidden',{get:()=>true,configurable:true});document.dispatchEvent(new Event('visibilitychange',{bubbles:true}))")
        ok('phone locked right after a change: saved, with its stamp', await until(lambda: flash(714 + 624) == -3, 3) and f0 != -3 and await until(lambda: T(A, '!q.length'), 3), flash(714 + 624)); await A.evaluate("delete document.hidden;document.dispatchEvent(new Event('visibilitychange',{bubbles:true}))")
        C = await page(); await A.click('#nav [data-v=setup]'); await A.fill('#nap', '10'); await A.press('#nap', 'Enter'); ok('the pause is the same on every page', await until(lambda: T(C, 'S.nap===10'), 3))
        await A.fill('#cap', '-15'); await A.press('#cap', 'Enter'); await A.fill('#guard', '2500'); await A.press('#guard', 'Enter'); ok('the limits are the same on every page', await until(lambda: T(C, 'S.cap===-15&&S.guard===2500'), 3)); hub.notes.pop('set'); E = await page(); ok('  a bridge that forgot them: the new page has its own', await T(E, 'S.cap===-10&&S.guard===2000')); await A.reload(); await live(A); ok('  and gets them from a page that knows', await until(lambda: T(E, 'S.cap===-15&&S.guard===2500'), 5)); await E.close(); await A.click('#nav [data-v=setup]')
        ok('no button to send a preset that is already there', await A.locator('[data-a=all]').count() == 0)
        await T(C, "(A.solo({i:2}),1)"); say = lambda g: g.evaluate("document.querySelector('#st').textContent"); await asyncio.sleep(12)
        ok('left alone with a solo on, the pages stay', (await say(A)).startswith('Live') and (await say(C)).startswith('Live')); await T(C, "(A.clr(),1)"); await C.close()
        await A.click('[data-a=wake]') if (await say(A)) == 'Paused' else await A.click('.sec h2 >> nth=0'); await live(A); await T(A, "(S.hold=600,set('outs.6.gain',-4),1)"); ok('left alone, a page lets go', await until(lambda: say_is(A, 'Paused'), 14), await say(A)); ok('  after saving what was not saved', flash(714 + 624) == -4, flash(714 + 624)); ok('  and the USB is let go', await until(lambda: not hub.pages, 4))
        await A.screenshot(path=os.path.join(OUT, 'paused.png')); t = time.time(); await A.click('.sec h2 >> nth=0'); await asyncio.sleep(1.5); ok('  a touch does not', await say(A) == 'Paused'); await A.click('[data-a=wake]'); ok('  Reconnect brings it back', await live(A, 5), await say(A)); print('     back after %.1f s' % (time.time() - t)); await T(A, "(S.nap=120,1)")
        print('errors', er); await b.close()
    web.close(); slow.close(); net.cut()
    print('ALL OK' if not bad and not er else 'PROBLEMS: %s' % bad)
asyncio.run(main())
