# Run from the repository root: python3 tests/fn.py  (needs tune.xml or factory.xml beside dsp_lab.py, and Playwright)
# The controls of the app, on a big screen and on a phone, with a made-up DSP inside the page
import os;os.makedirs(os.path.join(os.path.dirname(os.path.abspath(__file__)),'out'),exist_ok=True);PAGE='file://'+os.path.join(os.path.dirname(os.path.abspath(__file__)),'test.html')
import asyncio,struct
XML=next(f for f in(os.path.join(os.path.dirname(PAGE[7:]),'..',n)for n in('tune.xml','factory.xml'))if os.path.exists(f))
from playwright.async_api import async_playwright
got=[]
def reply(m):
  got.append(m);assert sum(m[:-1])&255==m[-1] and len(m)==m[0]+1
  a=m[2]<<8|m[3]if len(m)>4 else 0;R=lambda d:bytes([4+len(d),m[1],m[2],m[3]])+d+b'\0'
  if m[1]==5:return R({0xffd8:bytes([0,0,48,0]),0xffe9:bytes([24]),0xffe0:b'\0',0xffa1:bytes([98]),0xffe7:bytes([0,3]),0xffc8:bytes(16),0xff80:bytes([30,0,0,0,0,0,30,0,0,0,0,0])}.get(a,bytes(m[4])))
  if m[1]==0x14:return R(struct.pack(f'<{m[4]}f',*[-20-i for i in range(m[4])]))
  if m[1]==0x31:return bytes([5,0x31,2,11,11,0])
  return b'' if m[1]==8 else b'\1'  # this one cannot be read back
def srv(ws):
  def on(m):
    m=bytes(m)
    if m[0]in(0xfd,0xfb):return
    if m[0]==0xf8:got.append(bytes([3,0x42,m[2],0]));return ws.send(bytes([0xf8,1,m[2]]))
    assert m[0]==0xfc;o=m[:3];i=4
    while i<len(m):r=reply(m[i:i+m[i]+1]);o+=bytes([len(r)])+r;i+=m[i]+1
    ws.send(o)
  ws.on_message(on);ws.send(b'\xfb{"dsp":true,"ro":false}')
W=lambda:[x.hex() for x in got if x[1]in(0x13,0x30,0x19)]
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch()
    for nm,w,h in(('tesla',1200,780),('phone',390,800)):
      c=await b.new_context(viewport={'width':w,'height':h});g=await c.new_page();er=[];g.on('pageerror',lambda e:er.append(str(e)));g.set_default_timeout(4000)
      await g.route_web_socket('ws://minidsp.local/ws',srv);await g.goto(PAGE);await g.wait_for_timeout(300)
      await g.evaluate("__t('(S.cfg=[oldTune(),newBase(),blank(),blank()],render(),1)')")
      T=lambda x:g.evaluate('x=>__t(x)',x);nav=lambda k:g.click(f'#nav [data-v={k}]')
      async def drag(q,dx,dy=0):
        await g.locator(q).first.scroll_into_view_if_needed();x=await g.locator(q).first.bounding_box();X,Y=x['x']+x['width']/2,x['y']+x['height']/2
        await g.mouse.move(X,Y);await g.mouse.down();await g.mouse.move(X+dx,Y+dy,steps=8);await g.mouse.up();await g.wait_for_timeout(80)
      print('==',nm);await nav('tune');await g.click('.spk[data-i="2"]')
      u0=await T('U.length');await drag('[data-x=hp] rect:not(.hit)',-40);print('hp drag',await T('[C().outs[2].hp.f,C().outs[3].hp.f,U.length]'),u0);await g.click('#bu');print('undo',await T('[C().outs[2].hp.f,C().outs[3].hp.f]'))
      await g.fill('#c-outs-2-hp-f','121');await g.press('#c-outs-2-hp-f','Tab');print('typed',await T('C().outs[2].hp.f'));await g.click('[data-k="outs.2.hp.f"][data-d="1"]');print('plus',await T('C().outs[2].hp.f'));await g.click('#bu')
      await g.click('.tabs [data-v=eq]');await g.click('[data-a=addb]');u0=await T('U.length');await drag('[data-n="4"] circle:nth-child(2)',30,-20);print('eq drag',await T('[C().outs[2].peq[4],C().outs[3].peq[4].f,U.length]'),u0);await g.click('[data-a=bzero]');print('removed',await T('C().outs[2].peq[4].g'))
      await T('A.ch({i:0})');await g.click('.tabs [data-v=xo]');await drag('[data-x=hp] rect:not(.hit)',-90);print('tweeter guard',await T('C().outs[0].hp.f'),await T('S.guard'))
      await g.click('.tabs [data-v=xo]');await g.fill('#c-outs-0-hp-f','900');await g.press('#c-outs-0-hp-f','Tab');print('dialog',await g.inner_text('#dt'));await g.click('#dn');print(await T('C().outs[0].hp.f'))
      await T('A.all12()');await g.click('.tabs [data-v=tim]');a=await T('C().outs.map(o=>o.delay)');await g.click('[data-a=gmove][aria-label="Left side up"]');z=await T('C().outs.map(o=>o.delay)');print('left side',[y-x for x,y in zip(a,z)])
      await g.click('[data-k=dst][data-v="5"]');await g.click('[data-a=gmove][aria-label="Right side up"]');q=await T('C().outs.map(o=>o.delay)');print('right coarse',[y-x for x,y in zip(z,q)])
      await g.click('[data-k=dist]');
      for i,v in((0,120),(1,150)):await g.fill(f'#d{i}',str(v));await g.press(f'#d{i}','Tab')
      await g.click('[data-a=calc]');print('distances',await T('C().outs.slice(0,2).map(o=>o.delay)'));await g.click('.tabs [data-v=lev]')
      a=await T('C().outs.map(o=>o.gain)');await g.click('[aria-label="Rear fill down"]');z=await T('C().outs.map(o=>o.gain)');print('rear together',[y-x for x,y in zip(a,z)])
      await g.click('[aria-label="Solo Tw L"]');await g.click('[aria-label="Solo Mid L"]');await g.click('[data-a=nqall]');print('chip',await g.inner_text('#lst'));await g.click('#lst');print(await g.is_hidden('#lst'))
      await nav('signal');await g.click('#w-d1');await g.select_option('#at','mx.1.10');print('route',await T('C().mx[1][10].on'));await g.click('[aria-label="Disconnect Output11"]');print(await T('C().mx[1][10].on'))
      await g.click('#w-i8');await g.select_option('#abs','ins.4');print('bass',await T('C().ins[4].on'));print('round trip',await T("(()=>{const x=toXML(C());return toXML(fromXML(x))===x})()"))
      await nav('setup');await T("(change('x',()=>(S.cfg[S.p]=newBase())),1)");await g.set_input_files('#fx',XML);await g.wait_for_timeout(1200);
      if await T("$('#dlg').open"):await g.click('#dy')
      print('opened',await T('[C().name,C().outs[0].hp.f]'))
      if nm=='tesla':
        await g.click('[data-a=conn]');await g.wait_for_timeout(7000);print('asks by itself',await T("$('#dlg').open"));print('status',await g.inner_text('#st'),'writes before send',len(W()));got.clear()
        await g.click('[data-a=all]');await g.click('#dy');await g.wait_for_timeout(2600);print('sent',len(W()),'first mute',got[0].hex(),await g.inner_text('#st'));got.clear()
        await nav('tune');await g.click('[data-k="outs.0.gain"][data-d="0.5"]');await g.wait_for_timeout(300);print('gain',W());got.clear();await g.click('[data-a=nqall]');await g.wait_for_timeout(700);print('no EQ frames',len(W()));got.clear();await g.click('#lst');await g.wait_for_timeout(600)
        got.clear();await nav('listen');await g.click('[data-a=sub][data-d="-1"]');await g.click('[data-a=vol][data-d="1"]>>nth=-1');await g.wait_for_timeout(400);print('vol',[x.hex() for x in got if x[1]==0x42]);await nav('signal');await g.wait_for_timeout(400);print('meters',sorted({x[2]<<8|x[3] for x in got if x[1]==0x14}),await g.inner_text('.insp .note'))
      print(er)
    await b.close()
asyncio.run(main())
