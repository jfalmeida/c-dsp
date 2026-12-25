# Run from the repository root: python3 tests/t_pull.py  (needs factory.xml beside dsp_lab.py, and Playwright)
import os,sys;sys.path.insert(0,os.getcwd());os.makedirs('tests/out',exist_ok=True);os.environ['DSP_LAB_PAGE']=os.path.join(os.path.dirname(os.path.abspath(__file__)),'test.html')
import asyncio,subprocess,sys,time,json,glob,socket
from playwright.async_api import async_playwright
sys.argv=['x']
from dsp_lab import is_write
def lab(*a):
  p=subprocess.Popen([sys.executable,'-u','dsp_lab.py','--no-browser',*a],stdout=open('tests/out/out.txt','a'),stderr=subprocess.STDOUT);time.sleep(1.5);return p
def end(p):p.send_signal(2);p.wait(5)
def W():
  L=[json.loads(x) for x in open(sorted(glob.glob('logs/*'))[-1])];return [e['tx'] for e in L if e['who']=='app' and e['tx'] and is_write(bytes.fromhex(e['tx']))]
def plugin(frames):
  s=socket.create_connection(('127.0.0.1',5333));s.settimeout(2)
  for h in frames:s.send(bytes.fromhex(h));s.recv(100)
  s.close()
async def main():
  import shutil;shutil.rmtree('logs',ignore_errors=True);p=lab('--reset')
  async with async_playwright() as pw:
    b=await pw.chromium.launch();c=await b.new_context(viewport={'width':1200,'height':780});g=await c.new_page();er=[];g.on('pageerror',lambda e:er.append(str(e)));g.set_default_timeout(5000)
    T=lambda x:g.evaluate('x=>__t(x)',x);st=lambda:g.inner_text('#st');dlg=lambda:g.evaluate("document.querySelector('#dlg').open")
    V="JSON.stringify([C().outs[0].name,C().outs[0].gain,C().outs[0].hp,C().outs[2].peq[3],C().outs[4].lp.by,C().outs[5].peq[9],C().outs[9].delay,C().outs[3].peq[0]])"
    t=time.time();await g.goto('http://localhost:8080/')
    for i in range(60):
      await g.wait_for_timeout(50)
      if await st()=='Live':break
    print('1 first connect: %s in %.2fs | dialog %s | writes %d | toast: %s'%(await st(),time.time()-t,await dlg(),len(W()),await g.inner_text('#toast')))
    print('  DSP had factory, app now shows',await T(V))
    await g.click('#nav [data-v=tune]');print('  a new browser has nothing to undo:','ok' if await g.is_disabled('#bu') else 'DIFF');await T("(change('x',()=>(S.cfg[S.p]=oldTune())),1)");await g.wait_for_timeout(3500);print('2 the old copy sent: writes',len(W()),await st(),'| out1',await T("JSON.stringify([C().outs[0].gain,C().outs[0].hp])"))
    n=len(W());await g.reload();await g.wait_for_timeout(1500);print('3 reload:',await st(),'dialog',await dlg(),'new writes',len(W())-n,'toast:',await g.inner_text('#toast'),'| undo left',await T('U.length'))
    await g.goto('about:blank');plugin(json.loads(subprocess.check_output(['node','tests/ext.js'])));await g.goto('http://localhost:8080/');await g.wait_for_timeout(1500)
    print('4 after an outside change:',await st(),'new writes',len(W())-n,'toast:',await g.inner_text('#toast'));print('  ',await T(V))
    await g.click('#nav [data-v=tune]');await g.wait_for_timeout(300);await g.screenshot(path='tests/out/p4.png')
    await g.click('#nav [data-v=listen]');await g.click('[data-a=preset][data-i="1"]');await g.wait_for_timeout(1500);await g.is_visible('#dy') and await g.click('#dy');await g.wait_for_timeout(200);print('5 preset 2:',await st(),'writes since',[x for x in W()[n:]],'out1 gain/on',await T("JSON.stringify([C().name,C().outs[0].gain,C().outs[0].on,C().outs[0].hp])"))
    await g.click('[data-a=preset][data-i="0"]');await g.wait_for_timeout(1500);await g.is_visible('#dy') and await g.click('#dy');await g.wait_for_timeout(200);print('  back to 1:',await st(),await T("JSON.stringify([C().outs[0].gain,C().outs[0].hp])"),'writes',W()[n:])
    n=len(W());await g.click('#nav [data-v=tune]');await g.click('[aria-label="Solo Tw L"]');await g.wait_for_timeout(500);k=len(W())-n;await g.reload();await g.wait_for_timeout(1500);print('6 solo, then reload:',await st(),'solo kept',await T('[...so].join()'),'outputs on in preset',await T("C().outs.filter(o=>o.on).length"),'writes for solo',k,'after reload',len(W())-n-k)
    await g.click('#nav [data-v=tune]');await g.click('[aria-label="Solo Tw L"]');await g.wait_for_timeout(500)
    end(p);await g.wait_for_timeout(600);x=await T('C().outs[0].gain');await g.click('[data-k="outs.0.gain"][data-d="0.5"]');print('7 offline:',await st(),'| refused' if await T('C().outs[0].gain')==x and 'offline' in await g.inner_text('#toast') else 'DIFF accepted');p=lab();await g.wait_for_timeout(4000)
    print('  DSP back:',await st(),'gain',await T('C().outs[0].gain'),'toast:',await g.inner_text('#toast'),'writes',len(W()),'ok' if await T('C().outs[0].gain')==x and not W() else 'DIFF');await g.click('[data-k="outs.0.gain"][data-d="0.5"]');await g.click('[data-a=undo]');await g.wait_for_timeout(500);print('  undo:',await T('C().outs[0].gain'),'writes',W())
    end(p);p=lab('--no08','--reset');await g.reload();await g.wait_for_timeout(3500);print('8 DSP that cannot be read:',await st(),'dialog',await dlg(),await g.inner_text('#dt') if await dlg() else '',er);await b.close()
  end(p)
asyncio.run(main())
