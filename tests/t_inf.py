# Run from the repository root: python3 tests/t_inf.py  (needs factory.xml beside dsp_lab.py, and Playwright)
import os,sys;sys.path.insert(0,os.getcwd());os.makedirs('tests/out',exist_ok=True);os.environ['DSP_LAB_PAGE']=os.path.join(os.path.dirname(os.path.abspath(__file__)),'test.html')
import asyncio,subprocess,sys,time
from playwright.async_api import async_playwright
async def main():
  p=subprocess.Popen([sys.executable,'-u','dsp_lab.py','--no-browser','--reset'],stdout=subprocess.DEVNULL);time.sleep(1.5)
  try:
   async with async_playwright() as pw:
    b=await pw.chromium.launch();er=[]
    async def page(w=1200,h=900):
      c=await b.new_context(viewport={'width':w,'height':h},color_scheme='dark');g=await c.new_page();g.on('pageerror',lambda e:er.append(str(e)));g.set_default_timeout(4000);await g.goto('http://localhost:8080/');await g.wait_for_timeout(1500);return g
    T=lambda g,x:g.evaluate('x=>__t(x)',x)
    A=await page();B=await page(390,800)
    await T(A,"(change('x',c=>{c.outs[0].hp=fx(3150,'LR_4',false);c.outs[0].peq[0]=pk(5000,-4,2);c.ins[0].hp=fx(400,'LR_4',false);c.ins[0].lp=fx(80,'LR_4',false);c.rt[7][7].on=false;c.rt[8][7].on=true;c.outs[7].name='Sub';c.outs[7].role='sub';c.outs[7].lp=fx(80,'LR_4',false)}),1)");await A.wait_for_timeout(800)
    await A.click('#nav [data-v=tune]');await T(A,"(A.ch({i:0}),1)");await A.wait_for_timeout(300);await A.mouse.move(5,5)
    print('Tw L:',await A.evaluate("document.querySelector('.inn')?.innerText||''"));await A.screenshot(path='tests/out/i1.png')
    print(' curve at 400 Hz (input HP 400 LR24 = -6, output HP 3150):',await T(A,"(()=>{const c=C(),B=[...inB(c,0),...outC(c.outs[0])];return [db(mag(inB(c,0),400)).toFixed(1),db(mag(B,3150)).toFixed(1)]})()"))
    await A.click('.inn button');await A.wait_for_timeout(300);print(' link goes to',await T(A,"S.tab+' '+JSON.stringify(S.nd)"))
    await T(B,"(S.tab='tune',A.ch({i:7}),1)");await B.wait_for_timeout(400);print('Sub (phone):',await B.evaluate("document.querySelector('.inn')?.innerText||''"));await B.screenshot(path='tests/out/i2.png')
    await T(A,"(S.tab='tune',A.ch({i:7}),1)");await A.wait_for_timeout(300);await A.mouse.move(5,5);await A.screenshot(path='tests/out/i3.png')
    print('errors',er);await b.close()
  finally:p.send_signal(2);p.wait()
asyncio.run(main())
