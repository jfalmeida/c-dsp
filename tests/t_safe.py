"""What must not happen, whoever asks: a loud jump of the volume, a change in the wrong preset, a save that did not get there and is taken for good."""
# Run from the repository root: python3 tests/t_safe.py
import os, sys, asyncio, json, signal, subprocess, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT)
if sys.argv[1:] == ['end']:  # the bench, with a DSP that answers through a task of its own, as the real one does. Something is waiting to be saved
    import argparse, dsp_lab as L
    class Slow(L.Fake):
        async def open(self, hub):
            self.q = asyncio.Queue(); self.t = asyncio.ensure_future(self.work())
            await super().open(hub)
        async def work(self):
            while True:
                f, r = await self.q.get(); r.set_result(await super().request(f))
        async def request(self, f):
            r = asyncio.get_running_loop().create_future(); self.q.put_nowait((f, r))
            try: x = await asyncio.wait_for(r, 1)
            except asyncio.TimeoutError: x = None
            if f[1] == 0x13 and x: print('SAVED', flush=True)
            return x
    L.Fake = Slow; first = L.Hub.__init__
    def init(h, *a):
        first(h, *a)
        async def later():
            await h.need(); h.clients.add(1); h.preset = 0; f = L.seal([9, 0x13, 0xC0, 0, 10, 0, 0, 0, 0]); h.unsaved = {f[3:5]: (None, f)}; print('READY', flush=True)
        asyncio.ensure_future(later())
    L.Hub.__init__ = init
    asyncio.run(L.main(argparse.Namespace(mode='fake', reset=False, dirac='/none', no08=False, lag=0, write=False, cap=None, no_echo=False, lan=False, port=8096, idle=10, tcp=5396, no_browser=True)))
    sys.exit()
from playwright.async_api import async_playwright
import dsp_lab as L
bad = 0
def ok(t, x):
    global bad
    bad += not x; print(('ok   ' if x else 'DIFF ') + t)
seal, off = L.seal, lambda a: seal([9, 0x13, 0x80, a >> 8, a & 255, 0, 0, 0, 0])

class Odd(L.Fake):  # what the DSP is asked is kept, and it can be made to answer something else
    def __init__(self): super().__init__(L.Projects(None)); self.got, self.says, self.then = [], None, None
    async def request(self, f):
        self.got.append(f)
        if self.says:
            x = self.says(f)
            if x != 'as it is': return x
        r = await super().request(f)
        if self.then: await self.then(f)
        return r
async def hub():
    d = Odd(); h = L.Hub(d, True, None); await h.need(); d.got.clear(); return d, h
async def bench():
    d, h = await hub()
    for c in (0x11, 0x24): await h.handle('plugin', seal([3, c, 0]), lambda x: None)
    ok('11 and 24 do not get to the DSP, from the plugin port either', not [f for f in d.got if f[1] in (0x11, 0x24)])
    srv = await asyncio.start_server(h.plugin, '127.0.0.1', 5396)
    async def tcp(x):
        r, w = await asyncio.open_connection('127.0.0.1', 5396); w.write(x)
        try: y = await asyncio.wait_for(r.read(100), 1)
        except (asyncio.TimeoutError, ConnectionError): y = b''
        w.close(); await asyncio.sleep(.1); return y
    d.got.clear(); await tcp(b'POST / HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 4\r\nUser-Agent: ' + b'x' * 400 + b'\r\n\r\n' + bytes(300) + seal([3, 0x42, 0]) + bytes(300)); ok('a web page cannot move the volume through the plugin port', not d.got)
    ok('  the plugin still can ask', len(await tcp(seal([5, 5, 0xFF, 0xDA, 1]))) > 4)
    await tcp(seal([2, 5])); ok('a frame too short does not keep the USB taken', not h.clients); srv.close()
    # a save the DSP refuses
    d, h = await hub(); await h.one('app', seal([5, 5, 0xFF, 0xD8, 1])); f = seal([9, 0x13, 0xC0, 0, 10, 0, 0, 0, 0]); h.unsaved = {f[3:5]: ('p', f)}
    for no in (b'\xff', b'\0'):
        d.says = lambda x: no if x[1] == 0x13 else 'as it is'
        rep, w = await h.one('app', f, 'p'); ok('refused with %s: it still waits to be saved, and nobody is told it was' % no.hex(), rep == no and w is None and h.unsaved)
    d.says = None; await h.one('app', f, 'q'); ok('  accepted: it does not wait any more', not h.unsaved)
    # which preset
    d, h = await hub(); await h.one('app', seal([5, 5, 0xFF, 0xD8, 1])); out = []; put = lambda *fs, p=0: h.batch('app', bytes([0xFC, 0, 1, p]) + b''.join(fs), out.append)
    d.says = lambda x: None if x[1:4] == b'\x05\xff\xd8' else 'as it is'; d.got.clear(); await put(off(712))
    ok('no answer about the preset in use: nothing is written', not [x for x in d.got if x[1] == 0x13] and out[-1][3:] == b'\0')
    d.says = None; await put(off(712)); ok('  with the answer it is', out[-1][3:] == b'\1\1')
    d, h = await hub(); await h.one('app', seal([5, 5, 0xFF, 0xD8, 1])); out.clear(); done = []
    async def other(x):
        if x[1] == 8 and not done: done.append(1); asyncio.ensure_future(h.handle('app', seal([4, 0x25, 1, 2]), lambda x: None))
    d.then = other; await put(seal([4, 8, 1, 58]), off(712)); ok('another page changes the preset during a reading: the write is not made in it', out[-1][-2:] == b'\1\xfe' and not [x for x in d.got if x[1] == 0x13])
    d, h = await hub(); done.clear()
    async def knob(x):  # between the two halves
        if x[1] == 8 and x[2] == 129 and not done and len(h.fill['b'][1]) + 58 >= 7 + 4 * 1976: done.append(1); d.then = None; await L.Fake.request(d, seal([4, 0x25, 1, 2]))
    d.then = knob; await h.load(); ok('the knob changes the preset during a reading: no copy with half of each', done and 0 not in h.copies)
    # limits
    await h.need(); h.notes['set'] = b'\xfd' + json.dumps({'v': {'cap': -10.3}}).encode(); a = getattr(h, 'loudest', lambda: int(-2 * h.limit()))(); h.notes['set'] = b'\xfd{"v":{"cap":false}}'; ok('volume limit: -10.3 is not passed, and nonsense is -10', a == 21 and h.limit() == -10)
async def page():
    q = subprocess.Popen([sys.executable, os.path.join(ROOT, 'dsp_lab.py'), '--reset', '--no-browser', '--port', '8096', '--tcp', '5396', '--dirac', '/none'], env=dict(os.environ, DSP_LAB_PAGE=os.path.join(HERE, 'test.html')), stdout=subprocess.DEVNULL); er = []
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch(); await asyncio.sleep(1.5)
            async def new(): g = await b.new_page(viewport={'width': 1200, 'height': 800}); g.on('pageerror', lambda e: er.append(str(e))); g.set_default_timeout(8000); await g.goto('http://127.0.0.1:8096'); await g.wait_for_function('()=>__t("!!dev")'); return g
            g = await new(); T = lambda s: g.evaluate('x=>__t(x)', s); fin = "((t,id,x,s)=>(s||document).dispatchEvent(new PointerEvent(t,{pointerId:id,isPrimary:id===1,pointerType:'touch',clientX:x,clientY:300,bubbles:true,cancelable:true})))"
            await g.click('#nav [data-v=listen]'); await T("setVol(-40)"); await asyncio.sleep(.8)
            for i, bar in ((1, 'vol'), (1, 'sub')):
                v = await T('[S.vol,S.sub]'); await T("(%s('pointerdown',1,300,$('#%s')),%s('pointermove',2,900),%s('pointermove',2,1100),%s('pointerup',2,1100),1)" % (fin, bar, fin, fin, fin)); await asyncio.sleep(.3)
                ok('%s: a second finger on the screen does nothing' % bar, await T('[S.vol,S.sub]') == v); await T("%s('pointermove',1,320),%s('pointermove',1,340),%s('pointerup',1,340)" % (fin, fin, fin)); ok('  and the first one moves it', await T('[S.vol,S.sub]') != v)
            await T("(S.sub=-40,sv(),head(),1)"); await g.click('[data-a=sub][data-d="-1"]'); await asyncio.sleep(.5); ok('subwoofer below the bar: "−" does not raise it', await T('S.sub') <= -40)
            await T("setVol(-72)"); await asyncio.sleep(.8); await g.click('#nav [data-v=meters]'); k = await g.evaluate("()=>{const r=document.querySelector('#vuk').getBoundingClientRect();return[r.left+r.width/2,r.top+r.height/2,r.width]}")
            await g.mouse.move(k[0] + k[2] * .4, k[1]); await g.mouse.down(); await g.mouse.move(k[0] + k[2] * .38, k[1] - k[2] * .15, steps=4); await g.mouse.up(); await asyncio.sleep(.5); ok('volume below the knob: turned down, it does not go up', await T('S.vol') <= -72)
            # a name from somebody else's file
            await T("(change('n',c=>c.ins[0].name='\"><img src onerror=XX=1>'),S.tab='signal',S.nd=['i',0],render(),1)")
            for t in ('signal', 'tune', 'setup', 'meters', 'listen', 'dirac'): await T("(S.tab='%s',render(),1)" % t)
            await T("(document.body.insertAdjacentHTML('beforeend','<div id=zz>'+stp('outs.0.gain',C().ins[0].name,1)+'</div>'),1)"); await asyncio.sleep(.3); ok('a name cannot run as code', not await g.evaluate('()=>"XX" in window') and not await g.query_selector('img[onerror]')); await T("($('#zz').remove(),1)")
            # a question open while another page works
            h = await new(); U = lambda s: h.evaluate('x=>__t(x)', s); await T("(S.tab='tune',S.ch=0,render(),change('h',c=>{c.outs[0].role='tw';c.outs[0].hp.by=false;c.outs[0].hp.f=3000}),guarded('t',c=>{c.outs[0].role='tw';c.outs[0].on=true;c.outs[0].hp.by=true;c.outs[0].name='Q'},'Yes'),1)")
            opened = await T("$('#dlg').open"); await U("set('outs.3.gain',-9)"); await asyncio.sleep(1); await g.click('#dy'); await asyncio.sleep(1); ok('a question open: what the other page did meanwhile stays', opened and await T('[C().outs[0].name,C().outs[3].gain]') == ['Q', -9] and await U('C().outs[3].gain') == -9)
            # two pages and the volume
            await T("setVol(-50)"); await asyncio.sleep(.8); await T("setVol(-12)")  # the way up takes a second. Refused while the other page does not know where the volume is, so it tries again
            await U("(window.tv=setInterval(()=>{S.vol!==-49?setVol(-49):volF||clearInterval(window.tv)},40),1)"); await asyncio.sleep(3.5); x = await T('[S.vol,cur]'); y = await U('[S.vol,cur]')
            ok('another page stops the volume on its way up: both show where it is %s %s' % (x, y), x == y == [-49, -49])
            await T("(S.hw.x=1,change('comp',c=>c.outs[2].comp.on=true),S.comp=true,1)"); await asyncio.sleep(1); await T("(S.comp=false,pull(),1)"); await asyncio.sleep(2); ok('a preset with a compressor on shows the compressors', await T('S.comp'))
            await h.close(); await b.close()
    finally: q.terminate(); q.wait(5)
    ok('no errors in the page %s' % er, not er)
def ends():
    for s in ('SIGINT', 'SIGTERM', 'SIGHUP'):
        q = subprocess.Popen([sys.executable, '-u', os.path.abspath(__file__), 'end'], stdout=subprocess.PIPE, text=True)
        for l in q.stdout:
            if 'READY' in l: break
        q.send_signal(getattr(signal, s)); out = q.communicate(timeout=20)[0]; ok('%s: what was waiting is saved before it ends' % s, 'SAVED' in out)
ends(); asyncio.run(bench()); asyncio.run(page()); print('faults', bad)
