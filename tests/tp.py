# Run from the repository root: python3 tests/tp.py  (needs Playwright)
# Every control has a description, and the descriptions show and hide as they should. MISSING lines are controls without one
import os;os.makedirs(os.path.join(os.path.dirname(os.path.abspath(__file__)),'out'),exist_ok=True);PAGE='file://'+os.path.join(os.path.dirname(os.path.abspath(__file__)),'test.html')
import asyncio
from playwright.async_api import async_playwright
MISS="[...document.querySelectorAll(TS)].filter(e=>e.getClientRects().length&&!e.disabled&&!tipFor(e)).map(e=>e.outerHTML.slice(0,110))"
ALL="[...new Set([...document.querySelectorAll(TS)].filter(e=>e.getClientRects().length).map(e=>tipFor(e)))]"
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch();g=await b.new_page(viewport={'width':1200,'height':780},color_scheme='dark');er=[];g.on('pageerror',lambda e:er.append(str(e)));g.set_default_timeout(4000)
    await g.goto(PAGE);await g.wait_for_timeout(300)
    T=lambda x:g.evaluate('x=>__t(x)',x);nav=lambda k:g.click(f'#nav [data-v={k}]');seen=set();n=0
    async def chk(name):
      nonlocal n
      await g.wait_for_timeout(60);m=await T(MISS);a=await T(ALL);seen.update(a);n+=1
      if m:print('MISSING',name,m)
    await chk('listen');await nav('tune');await chk('all');await g.click('[data-k=mko]');await g.click('[data-k=sum]');await g.click('[data-k=ph]');await chk('all opts')
    await g.click('.tabs [data-v=tim]');await chk('tim');await g.click('[data-k=dist]');await chk('dist');await g.click('.t[data-k=dist]')
    await g.click('.spk[data-i="2"]');await chk('xo');await g.click('.more');await chk('xo more');await g.click('.tabs [data-v=eq]');await chk('eq more');await g.click('[data-a=addb]');await chk('eq band');await g.click('.tabs [data-v=lev]');await chk('lev')
    await nav('setup');await g.click('[data-a=comp]');await chk('setup');await nav('tune');await g.click('.spk[data-i="2"]');await g.click('.tabs [data-v=comp]');await chk('comp')
    await nav('signal');await g.click('[data-k=unu]');
    for q in('i0','i6','i8','d0','o0'):await g.click('#w-'+q);await chk('sig '+q)
    print('screens',n,'different descriptions',len(seen),er)
    for t in sorted(seen,key=len)[:3]+sorted(seen,key=len)[-2:]:print(' ',len(t),t)
    # behaviour: hover shows, click hides, keyboard focus shows, long press on touch shows and does not act
    await nav('tune');await g.click('.tabs [data-v=lev]');await g.hover('.spk[data-i="0"]');await g.wait_for_timeout(700);print('hover:',await g.inner_text('#tip'));bx=await g.evaluate("(()=>{const r=document.querySelector('#tip').getBoundingClientRect();return[r.left>=0,r.right<=innerWidth,r.top>=0,r.bottom<=innerHeight]})()");print('inside screen',bx);await g.screenshot(path=os.path.join(os.path.dirname(PAGE[7:]),'out','tip1.png'))
    await g.hover('[data-k=sum]');await g.wait_for_timeout(250);print('next, fast:',await g.inner_text('#tip'));await g.mouse.down();await g.mouse.up();print('hidden after click',await g.is_hidden('#tip'))
    await g.keyboard.press('Tab');await g.wait_for_timeout(100);print('keyboard:',(await g.inner_text('#tip'))[:60]);await g.keyboard.press('Escape');print('esc hides',await g.is_hidden('#tip'))
    await g.click('.spk[data-i="2"]');await g.click('.tabs [data-v=xo]');await T('(C().outs[2].hp.by=false,render(),1)');await g.hover('[data-x=hp] text');await g.wait_for_timeout(700);print('graph:',await g.inner_text('#tip'));await g.screenshot(path=os.path.join(os.path.dirname(PAGE[7:]),'out','tip2.png'))
    c=await b.new_context(viewport={'width':390,'height':800},has_touch=True,is_mobile=True);h=await c.new_page();await h.goto(PAGE);await h.wait_for_timeout(300);await h.tap('#nav [data-v=tune]')
    cdp=await c.new_cdp_session(h);await h.locator('[data-a=nqall]').scroll_into_view_if_needed();await h.wait_for_timeout(200);bx=await h.locator('[data-a=nqall]').bounding_box();X,Y=bx['x']+20,bx['y']+20
    await cdp.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[{'x':X,'y':Y}]});await h.wait_for_timeout(800);await cdp.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]});await h.wait_for_timeout(150)
    print('hold:',await h.inner_text('#tip'),'| acted:',await h.evaluate("__t('nq.size')"));await h.screenshot(path=os.path.join(os.path.dirname(PAGE[7:]),'out','tip3.png'));await h.tap('[data-a=nqall]');print('tap still works:',await h.evaluate("__t('nq.size')"))
    await b.close()
asyncio.run(main())
