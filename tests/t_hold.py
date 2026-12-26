# Run from the repository root: python3 tests/t_hold.py  (needs factory.xml beside dsp_lab.py, and Playwright)
import os,sys;sys.path.insert(0,os.getcwd());os.makedirs('tests/out',exist_ok=True);os.environ['DSP_LAB_PAGE']=os.path.join(os.path.dirname(os.path.abspath(__file__)),'test.html')
import asyncio,subprocess,sys,time,json,glob,socket,struct
from playwright.async_api import async_playwright
sys.argv=['x']
from dsp_lab import is_write,seal
def LOG():return [json.loads(x) for x in open(sorted(glob.glob('logs/*'))[-1])]
def W(kind=None):
  r=[]
  for e in LOG():
    if e['who']=='app' and e['tx']:
      f=bytes.fromhex(e['tx'])
      if is_write(f) and (kind is None or (f[1] in(0x13,0x30) and {0x20:'ram',0x40:'flash',0:'both'}[f[2]&0x60]==kind) or (kind=='byp' and f[1]==0x19)):r.append(e['tx'])
  return r
def dsp(a):
  """what the fake DSP has for address a: (playing, saved)"""
  s=socket.create_connection(('127.0.0.1',5333));s.settimeout(2)
  s.send(seal([5,0x14,a>>8,a&255,1]));ram=s.recv(100)[4:8];buf=b'';s.send(seal([4,8,1,58]));x=s.recv(100);buf+=x[5:]
  while len(buf)<7+4*a+4:
    s.send(seal([4,8,0x81,58]));buf+=s.recv(100)[5:]
  s.close();fl=buf[7+4*a:11+4*a];u=lambda b:round(struct.unpack('<f',b)[0],2) if abs(struct.unpack('<i',b)[0])>100000 else struct.unpack('<i',b)[0]
  return u(ram),u(fl)
async def main():
  import shutil;shutil.rmtree('logs',ignore_errors=True)
  def lab(*a):
    p=subprocess.Popen([sys.executable,'-u','dsp_lab.py','--no-browser',*a],stdout=subprocess.DEVNULL);time.sleep(1.5);return p
  p=lab('--reset')
  try:
   async with async_playwright() as pw:
    b=await pw.chromium.launch();er=[]
    async def page(w=1200,h=780):
      c=await b.new_context(viewport={'width':w,'height':h});g=await c.new_page();g.on('pageerror',lambda e:er.append(str(e)));g.set_default_timeout(4000);await g.goto('http://localhost:8080/');await g.wait_for_timeout(1500);return g
    A=await page();T=lambda g,x:g.evaluate('x=>__t(x)',x)
    await T(A,"(S.hold=3,note('set',{hold:3}),save(),1)");await A.click('#nav [data-v=tune]')
    print('0 connect:',await A.inner_text('#st'),'writes',len(W()))
    for i in range(6):await A.click('[data-k="outs.0.gain"][data-d="0.5"]');await A.wait_for_timeout(120)
    await A.wait_for_timeout(300);print('1 six quick steps of gain: status',repr(await A.inner_text('#st')),'| DSP plays, saved:',dsp(714),'| writes: play-only',len(W('ram')),'save-only',len(W('flash')),'both',len(W('both')))
    B=await page(390,800);print('  a page opened now shows gain',await T(B,"C().outs[0].gain"),'(the saved value, until the save)')
    await A.wait_for_timeout(3800);print('2 after 3 s still: status',repr(await A.inner_text('#st')),'| DSP plays, saved:',dsp(714),'| save-only writes',len(W('flash')),'| the other page now shows',await T(B,"C().outs[0].gain"),repr(await B.inner_text('#st')))
    n=len(W('flash'));await A.click('[aria-label="Solo Tw L"]');await A.wait_for_timeout(5000);print('3 solo held 5 s: Tw R plays, saved (2 = on, 1 = mute):',dsp(712+104),'| new save writes',len(W('flash'))-n,'| B solo button',await T(B,'[...so].join()'),'B preset outputs on',await T(B,"C().outs.filter(o=>o.on).length"))
    await B.click('#nav [data-v=tune]');await B.click('[data-a=nqall]');await B.wait_for_timeout(4500);print('  B: listen without EQ 4 s: bypass writes',len(W('byp')),'save writes',len(W('flash'))-n,'| A switch',await T(A,'nq.size'),'| A bands kept',await T(A,"JSON.stringify(C().outs[0].peq[0])"))
    await A.click('[aria-label="Solo Tw L"]');await B.click('[data-a=nqall]');await A.wait_for_timeout(600);print('  both off: Tw R plays, saved:',dsp(712+104),'A/B listening',await T(A,'so.size+nq.size'),await T(B,'so.size+nq.size'))
    # change, then leave the page before the timer
    await A.click('[data-k="outs.1.gain"][data-d="-0.5"]');await A.wait_for_timeout(300);x=dsp(714+104);await A.goto('about:blank');await A.wait_for_timeout(700);print('4 change, then close the page at once: before',x,'after',dsp(714+104))
    # change on B, B dies without saying goodbye (no pagehide): A is gone too, so nobody saves; a third page is there and takes over
    C=await page();await C.click('#nav [data-v=tune]');await T(B,"(mark('x'),C().outs[2].gain=-6.5,done(),1)");await B.wait_for_timeout(400);x=dsp(714+208);await T(B,"(removeEventListener('pagehide',()=>{}),ws.onclose=null,ws.close(),1)");await C.wait_for_timeout(6500);print('5 page that changed drops its link: before',x,'| after 6 s another page saved it:',dsp(714+208),'C shows',await T(C,'C().outs[2].gain'))
    # the link drops and comes back with something unsaved
    await T(C,"(S.hold=30,1)");await T(C,"(mark('x'),C().outs[3].gain=-2.5,done(),1)");await C.wait_for_timeout(400);x=dsp(714+312);await T(C,"(note('sav',{p:S.p,f:[],u:[]}),1)");await C.wait_for_timeout(200);p.send_signal(2);p.wait();p=lab();await C.wait_for_timeout(4500);print('6 link lost with a change unsaved, DSP restarted meanwhile: before',x,'| back:',repr(await C.inner_text('#st')),'gain kept',await T(C,'C().outs[3].gain'),'DSP plays, saved',dsp(714+312));await T(C,"commit()");await C.wait_for_timeout(500);print('  save now:',dsp(714+312),repr(await C.inner_text('#st')))
    # hold 0 behaves like the plugin
    n1=len(W('both'));await T(C,"(S.hold=0,1)");await C.click('[data-k="outs.0.gain"][data-d="0.5"]');await C.wait_for_timeout(500);print('7 with 0 s:',dsp(714),'single writes that do both',len(W('both'))-n1,repr(await C.inner_text('#st')))
    n=len(W());await C.wait_for_timeout(3000);print('idle writes',len(W())-n,'errors',er);await b.close()
  finally:p.send_signal(2);p.wait()
asyncio.run(main())
