# Run from the repository root: python3 tests/t_sub.py  (needs factory.xml beside dsp_lab.py, and Playwright)
import os,sys;sys.path.insert(0,os.getcwd());os.makedirs('tests/out',exist_ok=True);os.environ['DSP_LAB_PAGE']=os.path.join(os.path.dirname(os.path.abspath(__file__)),'test.html')
import asyncio,subprocess,sys,time
from playwright.async_api import async_playwright
async def main():
  p=subprocess.Popen([sys.executable,'-u','dsp_lab.py','--no-browser','--reset'],stdout=subprocess.DEVNULL);time.sleep(1.5)
  try:
   async with async_playwright() as pw:
    b=await pw.chromium.launch();er=[];c=await b.new_context(viewport={'width':1200,'height':900},color_scheme='dark');g=await c.new_page();g.on('pageerror',lambda e:er.append(str(e)));g.set_default_timeout(4000);await g.goto('http://localhost:8080/');await g.wait_for_timeout(1500)
    T=lambda x:g.evaluate('x=>__t(x)',x)
    pos="JSON.stringify([...document.querySelectorAll('svg.car g.spk')].map(e=>e.getAttribute('aria-label')+'@'+e.querySelector('.dot').getAttribute('cx')+','+e.querySelector('.dot').getAttribute('cy')).filter(x=>/S|ub/.test(x)))"
    await g.click('#nav [data-v=tune]')
    await T("(change('x',c=>{c.mx[7][8].on=true;c.mx[7][9].on=true}),1)");await g.wait_for_timeout(300);print('Front S / Back S:',await g.evaluate(pos))
    # his case: outputs 5 and 6 into one subwoofer
    await T("(change('x',c=>{c.outs[8].role='none';c.outs[9].role='none';c.outs[4].name='Sub L';c.outs[5].name='Sub R';c.outs[4].role='sub';c.outs[5].role='sub'}),1)");await g.wait_for_timeout(300);print('Sub L / Sub R on 5 and 6:',await g.evaluate(pos),'| pair of 5 is',await T("other(4)"))
    await g.mouse.move(5,5);await g.screenshot(path='tests/out/sb.png');print(er);await b.close()
  finally:p.send_signal(2);p.wait()
asyncio.run(main())
