# Run from the repository root: python3 tests/t_lis.py  (needs factory.xml beside dsp_lab.py, and Playwright)
import os,sys;sys.path.insert(0,os.getcwd());os.makedirs('tests/out',exist_ok=True);os.environ['DSP_LAB_PAGE']=os.path.join(os.path.dirname(os.path.abspath(__file__)),'test.html')
import asyncio,subprocess,sys,time,json,glob
from playwright.async_api import async_playwright
sys.argv=['x']
from dsp_lab import is_write
def W():
  L=[json.loads(x) for x in open(sorted(glob.glob('logs/*'))[-1])];return [e['tx'] for e in L if e['who']=='app' and e['tx'] and is_write(bytes.fromhex(e['tx']))]
async def main():
  import shutil;shutil.rmtree('logs',ignore_errors=True)
  p=subprocess.Popen([sys.executable,'-u','dsp_lab.py','--no-browser','--reset'],stdout=subprocess.DEVNULL);time.sleep(1.5)
  try:
   async with async_playwright() as pw:
    b=await pw.chromium.launch();er=[]
    async def page(w,h):
      c=await b.new_context(viewport={'width':w,'height':h});g=await c.new_page();g.on('pageerror',lambda e:er.append(str(e)));g.set_default_timeout(4000);await g.goto('http://localhost:8080/');await g.wait_for_timeout(1500);await g.click('#nav [data-v=tune]');return g
    A=await page(1200,780);B=await page(1200,780);T=lambda g,x:g.evaluate('x=>__t(x)',x)
    SOLO="document.querySelector('[aria-label=\"Solo Tw L\"]').getAttribute('aria-pressed')";NQ="document.querySelector('[data-a=nqall]').getAttribute('aria-checked')||document.querySelector('[data-a=nqall]').getAttribute('aria-pressed')"
    async def show(lbl,*pages):
      await A.wait_for_timeout(500);r=[]
      for g in pages or (A,B):r.append((await g.evaluate(SOLO),await g.evaluate(NQ),await T(g,"C().outs.filter(o=>o.on).length"),await T(g,"C().outs[0].peq.filter(p=>p.by).length"),await g.inner_text('#st')))
      print(lbl.ljust(36),'solo button, no-EQ switch, speakers on in preset, bands off:',r,'| DSP writes',len(W()))
    await T(A,"(mark('x'),C().outs[0].peq[0]=pk(3000,4,2),C().outs[1].peq[0]=pk(3000,4,2),done(),render(),1)");await show('start')
    await A.click('[aria-label="Solo Tw L"]');await show('A: solo Tw L')
    await B.click('[aria-label="Solo Tw L"]');await show('B: takes the solo off')
    await B.click('[data-a=nqall]');await show('B: listen without EQ')
    C=await page(390,800);await show('a third page opens now',A,B,C)
    await A.click('[data-a=nqall]');await show('A: EQ back on',A,B,C)
    await A.click('[aria-label="Solo Tw L"]');await A.wait_for_timeout(400);await A.click('#nav [data-v=listen]');await A.click('[data-a=preset][data-i="1"]');await A.wait_for_timeout(300)
    if await A.evaluate("document.querySelector('#dlg').open"):await A.click('#dy')
    await A.wait_for_timeout(2000);await A.click('[data-a=preset][data-i="0"]');await A.wait_for_timeout(300)
    if await A.evaluate("document.querySelector('#dlg').open"):await A.click('#dy')
    await A.wait_for_timeout(2500);await A.click('#nav [data-v=tune]');await show('solo, then preset 2 and back to 1',A,B,C)
    n=len(W());await A.wait_for_timeout(3000);print('idle writes',len(W())-n,er);await b.close()
  finally:p.send_signal(2);p.wait()
asyncio.run(main())
