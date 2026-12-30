# Run from the repository root: python3 tests/t_lab.py  (needs factory.xml beside dsp_lab.py, and Playwright)
import os,sys;sys.path.insert(0,os.getcwd());os.makedirs('tests/out',exist_ok=True);os.environ['DSP_LAB_PAGE']=os.path.join(os.path.dirname(os.path.abspath(__file__)),'test.html')
import asyncio, subprocess, sys, socket, json, glob, os, time, shutil
from playwright.async_api import async_playwright
sys.path.insert(0,'.')
from dsp_lab import seal, split_frames, describe
def cn(host='127.0.0.1'):
  s=socket.create_connection((host,5333),3);s.settimeout(1);return s
def ask(s,*b,pad=0):
  f=seal([len(b)+1,*b]);s.sendall(f+bytes(64-len(f) if pad else 0));return s.recv(200).hex()
async def app(real):
  async with async_playwright() as p:
    b=await p.chromium.launch();g=await b.new_page(viewport={'width':1200,'height':780});er=[];g.on('pageerror',lambda e:er.append(str(e)));g.set_default_timeout(5000)
    await g.goto('http://localhost:8080/');await g.wait_for_timeout(1500);print(' app status',await g.inner_text('#st'))
    print(' after read',await g.inner_text('#st'),await g.inner_text('#hm'),'dialog',await g.evaluate("document.querySelector('#dlg').open"))
    await g.click('#nav [data-v=tune]');await g.click('[data-k="outs.0.gain"][data-d="0.5"]');await g.wait_for_timeout(500);await g.click('#nav [data-v=listen]');await g.wait_for_timeout(600);print(' glow',await g.evaluate("[...document.querySelectorAll('[data-g]')].map(e=>e.style.transform)"))
    await g.locator('[data-a=vol][data-d="1"]').last.click();await g.wait_for_timeout(300);print(' errors',er);await b.close()
async def run(mode,*args):
  shutil.rmtree('logs',ignore_errors=True)
  p=subprocess.Popen([sys.executable,'-u','dsp_lab.py',mode,'--no-browser',*args],stdout=open('tests/out/out.txt','w'),stderr=subprocess.STDOUT);time.sleep(2.5);return p
def end(p):p.send_signal(2);p.wait(5)
async def main():
  print('== fake: plugin start-up sequence');p=await run('fake');s=cn()
  for b in((5,0xff,0xa1,1),(0x31,1),(5,0xff,0xc8,16),(5,0xff,0xd9,1),(5,0xff,0xd8,1),(5,0xff,0xfe,2),(5,0xff,0xe5,1),(5,0xff,0xe0,1),(5,0xff,0xda,2),(5,0xff,0xe9,1),(5,0xff,0xe7,2),(5,0xff,0x80,12),(0x14,0x02,0xa8,8)):print(' ',ask(s,*b))
  import struct
  print('  gain',ask(s,0x13,0x80,2,0xca,*struct.pack('<f',-4.5)),ask(s,0x14,2,0xca,1),'padded',ask(s,0x25,1,1,pad=1),ask(s,0x25,0,0,pad=1))
  s.sendall(seal([3,0x42,40])+seal([3,0x17,0]));time.sleep(.2);print('  two at once',s.recv(99).hex());print('  unknown:',end=' ')
  try:print(ask(s,0x40))
  except Exception as e:print(type(e).__name__)
  await app(False)
  r=subprocess.run(['curl','-s','-o','/dev/null','-w','%{http_code}','-H','Upgrade: websocket','-H','Sec-WebSocket-Key: x','-H','Origin: http://evil.example','http://localhost:8080/ws'],capture_output=True,text=True).stdout;print('  other site:',r)
  end(p);print(open('tests/out/out.txt').read()[:2600]);print('...',len(open('tests/out/out.txt').read().splitlines()),'lines');subprocess.run([sys.executable,'dsp_lab.py','compare'])
  print('== real, with a stand-in for the helper')
  got=[]
  async def helper(r,w):
    from dsp_lab import Fake;d=Fake();await d.open(None)
    while True:
      x=await r.read(200)
      if not x:break
      fs,bad,_=split_frames(x);assert len(fs)==1 and not bad,(len(fs),x.hex());got.append(fs[0]);y=await d.request(fs[0]);w.write(y[:max(1,y[0])] if y else b'\1');await w.drain()
  srv=await asyncio.start_server(helper,'127.0.0.1',5333)
  for a in((),('--write','--lan')):
    got.clear();p=await asyncio.to_thread(subprocess.Popen,[sys.executable,'-u','dsp_lab.py','real','--no-browser','--helper',shutil.which('true'),*a],stdout=open('tests/out/out.txt','w'),stderr=subprocess.STDOUT)
    await asyncio.sleep(2.5);await app(True)
    from dsp_lab import is_write,lan_ip
    ip=lan_ip();
    if ip and not a:
      try:cn(ip);print('DIFF the port of the plugin is open to the network without --lan')
      except OSError:print('  no port for the plugin without --lan')
    elif ip:print('  plugin through LAN ip',await asyncio.to_thread(lambda:ask(cn(ip),5,0xff,0xa1,1)))
    print(a,'reached the DSP: reads',sum(not is_write(f) for f in got),'writes',sum(is_write(f) for f in got),'loudest',min([f[2] for f in got if f[1]==0x42],default=None));p.send_signal(2);await asyncio.sleep(1)
    print('\n'.join(open('tests/out/out.txt').read().splitlines()[:16]))
  print(open('learned.json').read()[:200])
asyncio.run(main())
