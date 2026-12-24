# Run from the repository root: python3 tests/t_drop.py
"""The lists have to survive being open while the DSP is polled: open with the mouse, wait, choose with the keyboard."""
import os, sys, subprocess, asyncio
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
ok = lambda t, x: print(('ok   ' if x else 'DIFF ') + t)
async def main():
    q = subprocess.Popen([sys.executable, os.path.join(ROOT, 'dsp_lab.py'), '--reset', '--no-browser', '--port', '8096', '--tcp', '5396', '--dirac', '/none'], env=dict(os.environ, DSP_LAB_PAGE=os.path.join(HERE, 'test.html')), stdout=subprocess.DEVNULL); er = []
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch(); await asyncio.sleep(1.5); g = await b.new_page(viewport={'width': 1200, 'height': 800}); g.on('pageerror', lambda e: er.append(str(e))); g.set_default_timeout(6000)
            await g.goto('http://127.0.0.1:8096'); await g.click('#nav [data-v=dirac]'); await asyncio.sleep(4); T = lambda s: g.evaluate('x=>__t(x)', s)
            async def count(sel):  # how often the options are rebuilt in two seconds of doing nothing
                return await g.evaluate("""s=>new Promise(r=>{let n=0;const o=new MutationObserver(m=>n+=m.length);o.observe(document.querySelector(s),{childList:true,subtree:true,attributes:true});setTimeout(()=>{o.disconnect();r(n)},2000)})""", sel)
            n = await count('#ps'); ok('preset list left alone while nothing changes (rebuilt %d times in 2 s)' % n, n == 0)
            await g.click('#ps'); await asyncio.sleep(1.2); await g.keyboard.press('ArrowDown'); await asyncio.sleep(.4); await g.keyboard.press('Enter'); await asyncio.sleep(1.5)
            if await T("$('#dlg').open"): await g.click('#dy')
            await asyncio.sleep(1); ok('open, wait, choose the next: preset %d' % (await T('S.p') + 1), await T('S.p') == 1 and await g.eval_on_selector('#ps', 'e=>e.value') == '1')
            await T("(S.p=0,mark('n'),C().name='Outro',done(),head(),1)"); ok('a new name does show', 'Outro' in await g.inner_text('#ps'))
            # the lists inside the pages
            await T("(S.tab='tune',S.ch=2,render(),1)"); n = await count('#view select'); ok('speaker type list left alone (%d)' % n, n == 0)
            await T("(S.tab='signal',S.nd=['d',1],render(),1)"); n = await count('#insp select'); ok('connect list left alone (%d)' % n, n == 0)
            print('errors', er); await b.close()
    finally: q.terminate()
asyncio.run(main())
