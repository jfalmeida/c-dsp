# Run from the repository root: python3 tests/t_meta.py  (needs factory.xml beside dsp_lab.py, and Playwright)
import os,sys;sys.path.insert(0,os.getcwd());os.makedirs('tests/out',exist_ok=True);os.environ['DSP_LAB_PAGE']=os.path.join(os.path.dirname(os.path.abspath(__file__)),'test.html')
import asyncio,subprocess,sys,time
from playwright.async_api import async_playwright
async def main():
  def lab(*a):
    p=subprocess.Popen([sys.executable,'-u','dsp_lab.py','--no-browser',*a],stdout=subprocess.DEVNULL);time.sleep(1.5);return p
  p=lab('--reset')
  try:
   async with async_playwright() as pw:
    b=await pw.chromium.launch();er=[]
    async def page(w=1200,h=780):
      c=await b.new_context(viewport={'width':w,'height':h},color_scheme='dark');g=await c.new_page();g.on('pageerror',lambda e:er.append(str(e)));g.set_default_timeout(4000);await g.goto('http://localhost:8080/');await g.wait_for_timeout(1500);return g
    T=lambda g,x:g.evaluate('x=>__t(x)',x);V="JSON.stringify([C().name,C().outs[0].name,C().outs[10].name,C().outs[10].role,C().outs[4].lq,C().ins[0].name,S.cfg[1].outs[0].name,S.hold])"
    A=await page();B=await page(390,800)
    print('start A',await T(A,V));print('      B',await T(B,V))
    await T(A,"(mark('x'),C().outs[0].name='Tweet L',C().outs[10].name='Center',C().outs[10].role='mid',C().outs[4].lq=-1,C().ins[0].name='Left in',C().name='Winter',S.cfg[1].outs[0].name='T2',done(),render(),1)");await A.wait_for_timeout(600)
    print('A renames: A',await T(A,V));print('           B',await T(B,V),'| B header',await B.evaluate("document.querySelector('#ps').selectedOptions[0].text"))
    C=await page();print('a page with nothing stored opens: C',await T(C,V))
    await T(B,"(mark('x'),C().outs[1].name='Tweet R',done(),render(),1)");await B.wait_for_timeout(600);print('B renames one: A sees',await T(A,"C().outs[1].name"),'C sees',await T(C,"C().outs[1].name"))
    # set a band to 0 dB with a frequency on A; a fresh page must show the same frequency
    await T(A,"(mark('x'),C().outs[2].peq[4]=pk(432,0,3.3),done(),1)");await A.wait_for_timeout(600);D=await page();print('band at 0 dB kept its frequency on a new page:',await T(D,"JSON.stringify(C().outs[2].peq[4])"))
    await A.click('#nav [data-v=setup]');await A.fill('#hold','25');await A.press('#hold','Tab');await A.wait_for_timeout(500);print('save delay set to 25 on A: others',await T(B,'S.hold'),await T(C,'S.hold'),await T(D,'S.hold'))
    await T(A,"(mark('x'),C().outs[0].gain=-3,done(),1)");await A.wait_for_timeout(400);await A.click('#nav [data-v=listen]');await A.click('#nav [data-v=setup]');await A.wait_for_timeout(200);await A.screenshot(path='tests/out/m1.png');print('setup shows save button:',await A.evaluate("!!document.querySelector('[data-a=savenow]')"),repr(await A.inner_text('#st')));await A.click('[data-a=savenow]');await A.wait_for_timeout(500);print('after Save now:',repr(await A.inner_text('#st')),await A.evaluate("!!document.querySelector('[data-a=savenow]')"))
    # bridge restarts with nothing kept: the pages give it the names again
    p.send_signal(2);p.wait();p=lab();await A.wait_for_timeout(4500);E=await page();print('bridge restarted, new page E:',await T(E,V),er);await b.close()
  finally:p.send_signal(2);p.wait()
asyncio.run(main())
