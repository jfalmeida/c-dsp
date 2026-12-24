# Run from the repository root: python3 tests/t_fast.py  (needs factory.xml beside dsp_lab.py, and Playwright)
import os,sys;sys.path.insert(0,os.getcwd());os.makedirs('tests/out',exist_ok=True);os.environ['DSP_LAB_PAGE']=os.path.join(os.path.dirname(os.path.abspath(__file__)),'test.html')
import asyncio,subprocess,sys,time,json,glob
from playwright.async_api import async_playwright
sys.argv=['x']
from dsp_lab import is_write
def W():
  L=[json.loads(x) for x in open(sorted(glob.glob('logs/*'))[-1])];return [e['tx'] for e in L if e['who']=='app' and e['tx'] and is_write(bytes.fromhex(e['tx']))]
async def run(*args):
  import shutil;shutil.rmtree('logs',ignore_errors=True)
  p=subprocess.Popen([sys.executable,'-u','dsp_lab.py','--no-browser','--reset',*args],stdout=subprocess.DEVNULL);time.sleep(1.5)
  try:
   async with async_playwright() as pw:
    b=await pw.chromium.launch();er=[]
    async def page(w,h):
      c=await b.new_context(viewport={'width':w,'height':h});g=await c.new_page();g.on('pageerror',lambda e:er.append(str(e)));g.set_default_timeout(4000);await g.goto('http://localhost:8080/');await g.wait_for_timeout(1500);return g
    A=await page(1200,780);B=await page(1200,780);T=lambda g,x:g.evaluate('x=>__t(x)',x)
    async def lag(lbl,act,probe,dom=None):
      before=await T(B,probe);t=time.time();await act()
      for i in range(400):
        if await T(B,probe)!=before:break
        await B.wait_for_timeout(10)
      d=time.time()-t;await B.wait_for_timeout(150);print('  %-44s B follows in %4.0f ms%s'%(lbl,1000*d,'' if dom is None else ' | on screen: '+str(await B.evaluate(dom))))
    # both on the Signal page, input 1 selected, and B with the focus on a button inside the page
    for g in(A,B):
      await g.click('#nav [data-v=signal]');await g.click('.wire button >> nth=0');await g.wait_for_timeout(200)
    print('  B focus inside the page:',await B.evaluate("document.querySelector('#view').contains(document.activeElement)"))
    await lag('routing to Dirac 1: phase',lambda:A.click('[data-k="rt.0.0.inv"]'),"C().rt[0][0].inv","document.querySelector('[data-k=\"rt.0.0.inv\"]').getAttribute('aria-pressed')")
    await lag('routing to Dirac 1: level',lambda:T(A,"(mark('x'),C().rt[0][0].gain=-4.5,done(),render(),1)"),"C().rt[0][0].gain","[...document.querySelectorAll('#view input')].some(e=>e.value==='-4.5')")
    await lag('routing to Dirac 1: disconnect',lambda:A.click('[data-k="rt.0.0.on"]'),"C().rt[0][0].on","!document.querySelector('[data-k=\"rt.0.0.inv\"]')")
    await lag('Dirac Live switch',lambda:A.click('[data-a=dirac]'),"S.dirac","document.querySelector('[data-a=dirac]').getAttribute('aria-checked')||document.querySelector('[data-a=dirac]').getAttribute('aria-pressed')")
    await lag('mute',lambda:A.click('#hm'),"S.mute","document.querySelector('#hm').innerText");await A.click('#hm');await A.wait_for_timeout(300)
    for g in(A,B):await g.click('#nav [data-v=tune]')
    await B.click('[aria-label="Solo Tw L"]');await B.click('[aria-label="Solo Tw L"]');await B.wait_for_timeout(600)
    await lag('speaker gain, one step',lambda:A.click('[data-k="outs.0.gain"][data-d="0.5"]'),"C().outs[0].gain","document.querySelector('#c-outs-0-gain').value")
    await lag('crossover 48 dB/oct (5 writes)',lambda:T(A,"(mark('x'),C().outs[2].hp=fx(400,'LR_8',false),done(),render(),1)"),"C().outs[2].hp.f+C().outs[2].hp.t")
    await lag('EQ band',lambda:T(A,"(mark('x'),C().outs[2].peq[0]=pk(1200,-3.5,2),done(),render(),1)"),"JSON.stringify(C().outs[2].peq[0])")
    await lag('preset',lambda:A.evaluate("__t(\"A.preset({i:1})\")"),"S.p");await A.wait_for_timeout(1500)
    n=len(W());await A.wait_for_timeout(3000);print('  both live:',await A.inner_text('#st'),await B.inner_text('#st'),'| idle writes',len(W())-n,'| errors',er)
    reads=[e for e in map(json.loads,open(sorted(glob.glob('logs/*'))[-1])) if e['tx'][2:6]=='0801'];print('  full preset reads in total:',len(reads));await b.close()
  finally:p.send_signal(2);p.wait()
print('bridge that passes changes on:');asyncio.run(run())
print('plain bridge (stamp only):');asyncio.run(run('--no-echo'))
