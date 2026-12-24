# Run from the repository root: python3 tests/t_two.py  (needs factory.xml beside dsp_lab.py, and Playwright)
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
  async with async_playwright() as pw:
    b=await pw.chromium.launch();er=[]
    async def page(w,h):
      c=await b.new_context(viewport={'width':w,'height':h});g=await c.new_page();g.on('pageerror',lambda e:er.append(str(e)));g.set_default_timeout(5000);await g.goto('http://localhost:8080/');await g.wait_for_timeout(1200);return g
    A=await page(1200,780);B=await page(390,800)
    T=lambda g,x:g.evaluate('x=>__t(x)',x);V="JSON.stringify([C().outs[0].gain,C().outs[0].on,C().outs[0].hp.f,C().outs[0].hp.t,C().outs[2].peq[0].g,C().outs[4].delay,S.sub,S.dirac,C().outs.filter(o=>o.on).length,U.length])"
    print('start  A',await A.inner_text('#st'),await T(A,V));print('       B',await B.inner_text('#st'),await T(B,V))
    async def both(lbl,wait=2200):
      await A.wait_for_timeout(wait);a,bb=await T(A,V),await T(B,V);print(lbl.ljust(34),'same' if a[:-3]==bb[:-3] else 'DIFFERENT','| A',a,'| B',bb,'| writes',len(W()))
    await A.click('#nav [data-v=tune]');await B.click('#nav [data-v=tune]')
    for i in range(3):await A.click('[data-k="outs.0.gain"][data-d="0.5"]')
    await both('A: tweeter gain +1.5')
    await T(A,"(mark('x'),C().outs[0].hp=fx(2500,'LR_4',false),C().outs[2].peq[0]=pk(1200,-3.5,2),C().outs[4].delay=300,done(),render(),1)");await both('A: crossover, EQ band, delay')
    await T(B,"(mark('x'),C().outs[0].gain=-9,C().outs[0].on=false,done(),render(),1)");await both('B: gain and mute on the phone')
    await T(B,"(mark('x'),C().outs[0].on=true,done(),render(),1)");await both('B: unmute')
    await A.click('[aria-label="Solo Tw L"]');await both('A: solo Tw L (listening only)');print('   B sees outputs on:',await T(B,"C().outs.filter(o=>o.on).length"),'A preset outputs on:',await T(A,"C().outs.filter(o=>o.on).length"),'A solo',await T(A,'[...so].join()'))
    await T(B,"(mark('x'),C().outs[9].gain=-11,done(),render(),1)");await both('B: sub gain while A solos');print('   A still solo:',await T(A,'[...so].join()'),'A preset outputs on',await T(A,"C().outs.filter(o=>o.on).length"),'A sub gain',await T(A,'C().outs[9].gain'))
    await A.click('[aria-label="Solo Tw L"]');await both('A: solo off');print('   outputs on A/B:',await T(A,"C().outs.filter(o=>o.on).length"),await T(B,"C().outs.filter(o=>o.on).length"))
    await T(A,"(S.sub=-3,sv(),save(),render(),1)");await both('A: subwoofer level -3');n=len(W())
    await A.wait_for_timeout(5000);print('idle 5 s: new writes',len(W())-n,'errors',er);await b.close()
  p.send_signal(2);p.wait()
asyncio.run(main())
