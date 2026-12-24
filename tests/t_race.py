# Run from the repository root: python3 tests/t_race.py  (needs factory.xml beside dsp_lab.py, and Playwright)
import os,sys;sys.path.insert(0,os.getcwd());os.makedirs('tests/out',exist_ok=True);os.environ['DSP_LAB_PAGE']=os.path.join(os.path.dirname(os.path.abspath(__file__)),'test.html')
import asyncio,subprocess,sys,time,json,glob
from playwright.async_api import async_playwright
async def main():
  import shutil;shutil.rmtree('logs',ignore_errors=True)
  p=subprocess.Popen([sys.executable,'-u','dsp_lab.py','--no-browser','--reset'],stdout=subprocess.DEVNULL);time.sleep(1.5)
  async with async_playwright() as pw:
    b=await pw.chromium.launch();er=[];P=[]
    for w,h in((1200,780),(390,800),(900,700)):
      c=await b.new_context(viewport={'width':w,'height':h});g=await c.new_page();g.on('pageerror',lambda e:er.append(str(e)));g.set_default_timeout(5000);await g.goto('http://localhost:8080/');P.append(g)
    await P[0].wait_for_timeout(3000)
    T=lambda g,x:g.evaluate('x=>__t(x)',x)
    async def state(lbl):
      r=[]
      for g in P:r.append((await g.inner_text('#st'),await T(g,'S.p+1'),await g.evaluate("document.querySelector('#dlg').open"),await T(g,"C().outs[0].gain")))
      print(lbl.ljust(40),r)
    await state('3 pages opened at once')
    bad=0
    for k in range(6):
      await P[1].click('[data-a=preset][data-i="%d"]'%((k+1)%2))
      if await P[1].evaluate("document.querySelector('#dlg').open"):
        if k==1:print('   guard on the phone:',await P[1].inner_text('#dt'))
        await P[1].click('#dy')
      await P[0].wait_for_timeout(2500)
      if await P[1].evaluate("document.querySelector('#dlg').open"):await P[1].click('#dy')  # a preset not seen before, with the tweeters open: it asks before it plays
      await P[0].wait_for_timeout(1000)
      for g in P:
        if await g.inner_text('#st')!='Live' or await g.evaluate("document.querySelector('#dlg').open") or await T(g,'S.p')!=(k+1)%2:bad+=1
    await state('after 6 preset changes on the phone');print('pages not live, wrong preset or asking:',bad)
    await asyncio.gather(*[g.reload() for g in P]);await P[0].wait_for_timeout(4000);await state('all reloaded together')
    print(er);await b.close()
  p.send_signal(2);p.wait()
asyncio.run(main())
