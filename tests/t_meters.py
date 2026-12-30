# Run from the repository root: python3 tests/t_meters.py  (needs Playwright)
# The Meters page: the needles follow the inputs of the DSP, each dial its own, and the page fits. DIFF lines are faults
import os,math,asyncio
from playwright.async_api import async_playwright
H=os.path.dirname(os.path.abspath(__file__));os.makedirs(H+'/out',exist_ok=True)
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch();er=[];bad=0
    for w,h in((1180,820),(1920,1080),(1180,600),(390,844)):
      g=await b.new_page(viewport={'width':w,'height':h},color_scheme='dark');g.on('pageerror',lambda e:er.append(str(e)));g.set_default_timeout(4000)
      await g.goto('file://'+H+'/test.html');await g.wait_for_timeout(300);T=lambda x:g.evaluate('x=>__t(x)',x)
      await g.click('#nav [data-v=meters]');await g.mouse.move(w-5,h//2);await g.wait_for_timeout(1500)
      await g.screenshot(path=f'{H}/out/meters_{w}x{h}.png')
      A=lambda:g.evaluate("()=>[...document.querySelectorAll('[data-vu]')].map(e=>+e.style.transform.match(/-?[\\d.]+/)[0])")
      def ck(l,ok,s):
        nonlocal bad;bad+=not ok;print('ok  'if ok else'DIFF',w,l,s if ok is False or not isinstance(s,str) else '')
      for x,y in((-20,-20),(-3,-30),(-120,-120)):
        await T(f"(bas[680]={x},bas[681]={y},1)");await g.wait_for_timeout(1300);ck(f'simulated {x} {y}',len(await A())==2,await A())
      await g.click('.dial[data-k="1"]');ck('next input',await T('S.vu.join()')=='0,2',await T('S.vu.join()'))
      await g.click('[data-k=vur][data-v="20"]');ck('scale',await T('S.vur')==20,await g.locator('.dial').first.inner_text())
      ck('buttons inside',await g.evaluate("()=>{const c=document.querySelector('.amp').getBoundingClientRect();return[...document.querySelectorAll('.amp button')].every(e=>{const r=e.getBoundingClientRect();return r.left>=c.left&&r.right<=c.right&&r.bottom<=c.bottom})}"),'')
      q=await g.evaluate("()=>{const r=document.querySelector('#vuk').getBoundingClientRect();document.querySelector('#vuk').scrollIntoView();const q=document.querySelector('#vuk').getBoundingClientRect();return[q.left+q.width/2,q.top+q.height/2,q.width*.3]}");v0=await T('S.vol')
      await g.mouse.move(q[0],q[1]-q[2]);await g.mouse.down();ck('touching the knob changes nothing',await T('S.vol')==v0,'')
      K=lambda:g.evaluate("()=>parseFloat(document.querySelector('#vuk').style.getPropertyValue('--a'))");a=[await K()]
      for i in range(1,9):
        x=math.pi/2*i/8;await g.mouse.move(q[0]-q[2]*math.sin(x),q[1]-q[2]*math.cos(x));a.append(await K())
      ck('the knob goes with the finger',all(abs(m-n-11.25)<1 for m,n in zip(a,a[1:])),a);ck('and the volume waits',await T('S.vol')==v0 and await T('cur')==v0,await T('S.vol'));ck('the number is where it will be',await g.inner_text('#vuv')=='\u221244 dB',await g.inner_text('#vuv')+'!')
      await g.mouse.up();v1=await T('S.vol');ck('a quarter turn back is 20 dB',abs(v0-v1-20)<=1,[v0,v1])
      await g.click('[data-a=vufull]');await g.wait_for_timeout(200);await g.screenshot(path=f'{H}/out/meters_full_{w}x{h}.png');ck('full screen',not await g.is_visible('#nav'),'');await g.click('[data-a=vufull]');ck('and back',await g.is_visible('#nav'),'')
      await g.evaluate("()=>document.querySelector('[data-a=mute]').click()");await g.wait_for_timeout(1600);ck('mute puts the light out',await g.evaluate("()=>+getComputedStyle(document.querySelector('.dim')).opacity>.8"),'');await g.screenshot(path=f'{H}/out/meters_mute_{w}x{h}.png')
      ck('width',await g.evaluate('document.documentElement.scrollWidth<=innerWidth'),'')
      await g.click('#nav [data-v=listen]');await g.wait_for_timeout(200);ck('stops when the page is left',await T('nda')==0,'')
      await g.close()
    # with the bench: the levels come from the DSP
    import subprocess,sys,time
    L=subprocess.Popen([sys.executable,'dsp_lab.py'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
      await asyncio.sleep(2);g=await b.new_page(viewport={'width':1180,'height':820},color_scheme='dark');g.on('pageerror',lambda e:er.append(str(e)))
      await g.goto('http://localhost:8080');await g.wait_for_timeout(4000);await g.click('#nav [data-v=meters]');v=[]
      for i in range(20):
        await g.wait_for_timeout(100);v.append(await g.evaluate("()=>+document.querySelector('[data-vu]').style.transform.match(/-?[\\d.]+/)[0]"))
      ok=max(v)-min(v)>2 and max(v)>-35;bad+=not ok;print('ok  'if ok else'DIFF','bench',await g.inner_text('#st'),min(v),max(v));print(await g.inner_text('#vu .note >> nth=0'))
      await g.screenshot(path=H+'/out/meters_bench.png')
    finally:L.kill()
    print('faults',bad,'errors',er);await b.close()
asyncio.run(main())
