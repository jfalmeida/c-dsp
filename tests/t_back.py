# Run from the repository root: python3 tests/t_back.py
"""The back button stays in the app, and the bridge follows the volume limit set in the app."""
import os, sys, json, asyncio
sys.path.insert(0, os.getcwd()); sys.argv = ['x']
import dsp_lab
from dsp_lab import Fake, Hub, Real, seal
from playwright.async_api import async_playwright
bad = []
def ok(t, x, *m): print(('ok   ' if x else 'DIFF ') + t, *([] if x else m)); x or bad.append(t)
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); g = await (await b.new_context(viewport={'width': 412, 'height': 800})).new_page(); er = []; g.on('pageerror', lambda e: er.append(str(e)))
        await g.goto('about:blank'); await g.goto('file://' + os.path.abspath('tests/test.html')); T = lambda x: g.evaluate('x=>window.__t ? __t(x) : eval(x)', x); at = lambda: T('__t("place()")')
        tap = lambda v: g.click(f'#nav [data-v={v}]')
        await tap('listen'); n0 = await T('history.length'); await tap('tune'); await T('__t("S.ch=2,render()")'); await T('__t("S.ch=4,render()")'); await tap('setup'); ok('screens opened', await at() == ['setup', -1], await at())
        await tap('setup'); ok('the same screen again adds nothing', await T('history.length') - n0 == 3, await T('history.length') - n0)
        for w in (['tune', 4], ['tune', -1], ['listen', -1]):
            await g.go_back(); await g.wait_for_timeout(80); ok('back to %s' % w, await at() == w, await at())
        await g.go_forward(); await g.wait_for_timeout(80); ok('forward', await at() == ['tune', -1], await at())
        await g.go_back(); await g.go_back(); await g.wait_for_timeout(100); ok('then it leaves', g.url == 'about:blank', g.url); ok('no page errors', not er, er); await b.close()
    class R(Real):
        def __init__(s): s.f = Fake(); s.got = []
        async def request(s, f): s.got.append(f); return await s.f.request(f)
    for cap, note, want in ((None, None, -10), (None, 0, 0), (None, -25, -25), (-15, 0, -15), (None, 'x', -10), (None, 12, -10)):
        h = Hub(R(), True, cap); h.limit()
        if note is not None: h.notes['set'] = b'\xfd' + json.dumps({'k': 'set', 'v': {'cap': note, 't': 1}}).encode()
        await h.one('app', seal([3, 0x42, 0])); ok('limit: --cap %s, app %s' % (cap, note), h.dsp.got[-1][2] == -2 * want, h.dsp.got[-1].hex())
asyncio.run(main()); sys.exit(len(bad))
