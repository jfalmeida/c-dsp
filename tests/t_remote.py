# Run from the repository root: python3 tests/t_remote.py  (needs factory.xml beside dsp_lab.py, and Playwright)
# A preset, volume, mute or Dirac change made on the wired knob or with the infrared remote: no page sent it, and the bridge says nothing (--no-echo)
import os,sys;sys.path.insert(0,os.getcwd());os.environ['DSP_LAB_PAGE']=os.path.join(os.path.dirname(os.path.abspath(__file__)),'test.html')
import asyncio,subprocess,time,socket
from playwright.async_api import async_playwright
from dsp_lab import seal
def knob(*b):
  s=socket.create_connection(('127.0.0.1',5333),3);s.sendall(seal([len(b)+1,*b]));s.settimeout(1);r=s.recv(99).hex();s.close();return r
async def main():
  p=subprocess.Popen([sys.executable,'-u','dsp_lab.py','--no-browser','--reset','--no-echo'],stdout=subprocess.DEVNULL);time.sleep(1.5)
  try:
   async with async_playwright() as pw:
    b=await pw.chromium.launch();g=await b.new_page();er=[];g.on('pageerror',lambda e:er.append(str(e)));await g.goto('http://localhost:8080/');await g.wait_for_timeout(1800)
    T=lambda x:g.evaluate('x=>__t(x)',x);st="JSON.stringify([S.p+1,C().name,cur,S.mute,S.dirac,$('#st').textContent])"
    async def see(n,cond,*f):
      t=time.time();r=knob(*f)
      while time.time()-t<8 and not await T(cond):await g.wait_for_timeout(50)
      print(f'{n:28} answer {r:8} page follows in {time.time()-t:.1f} s',await T(st))
    print('start',await T(st))
    await see('preset 2 on the knob',"S.p===1&&!!dev",0x25,1,0);await see('preset 1 on the knob',"S.p===0&&!!dev",0x25,0,0)
    await see('volume -30',"cur===-30",0x42,60);await see('mute',"S.mute===true",0x17,1);await see('Dirac switch',"S.dirac===!%s"%(await T('S.dirac') and 'true' or 'false'),0x3f,1)
    print('a command the firmware does not have:',knob(0xa1,255,0,0,8));print('errors',er);await b.close()
  finally:p.send_signal(2);p.wait()
asyncio.run(main())
