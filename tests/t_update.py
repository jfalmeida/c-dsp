# Run from the repository root: python3 tests/t_update.py  (needs Playwright)
# Setup, This device, Update: the bar goes from 0 to 100%, then "Restarting" until the device is back, and the page opens again. The same with the DSP away, which it does not need. DIFF lines are faults
import os,re,asyncio,tempfile
from playwright.async_api import async_playwright
H=os.path.dirname(os.path.abspath(__file__));O=H+'/out';os.makedirs(O,exist_ok=True);PORT=8097;bad=0
def ok(t,x,*m):
  global bad;bad+=not x;print('ok  'if x else'DIFF',t,*(()if x else m),flush=True)
# Stands in for the ESP32: the page, and /update with the answers of esp32/main/net.c. The page is told of the device by hand, and that the DSP is there
async def serve(r,w):
  try:
    h=(await r.readuntil(b'\r\n\r\n')).decode();n=int((re.search(r'(?i)content-length: (\d+)',h)or[0,0])[1]);c,x='200 OK',b'ok'
    if h.startswith('POST /update'):
      if 'x-pass: correct%20horse' not in h.lower():c,x='403 Forbidden',b'That is not the password of the online access.'
      elif n<1000:c,x='400 Bad Request',b'This is not a firmware file.'
      else:
        d=await r.readexactly(n)
        if d[0]!=0xE9:c,x='400 Bad Request',b'This is not a firmware file for this device.'
        await asyncio.sleep(.5)
    elif h.startswith('GET / '):x=open(H+'/test.html','rb').read()
    else:c,x='404 Not Found',b''
    w.write(f'HTTP/1.1 {c}\r\nContent-Length: {len(x)}\r\nContent-Type: text/html; charset=utf-8\r\nConnection: close\r\n\r\n'.encode()+x);await w.drain()
  except(EOFError,OSError):pass
  finally:w.close()
async def main():
  D=tempfile.mkdtemp();er=[]
  go=lambda:asyncio.start_server(serve,'127.0.0.1',PORT)
  open(D+'/good.bin','wb').write(b'\xe9'+bytes(1200000));open(D+'/other.bin','wb').write(bytes(1200000));q=await go()
  try:
    async with async_playwright() as p:
      b=await p.chromium.launch();g=await b.new_page(viewport={'width':1180,'height':820});g.on('pageerror',lambda e:er.append(str(e)));g.set_default_timeout(8000)
      dev="(lost=false,fw={fw:'0.0.0',ssid:'Test',ip:'127.0.0.1',rssi:-50},tn={on:false,set:true,st:'off',host:'',n:0},render(),1)"
      await g.add_init_script('window.WebSocket=class{close(){}send(){}}');await g.goto('http://localhost:%d/'%PORT);await g.click('#nav [data-v=setup]');await g.evaluate('x=>__t(x)',dev);await g.evaluate("()=>__t(\"(fwW='file',render(),1)\")")
      ok('no bar before',not await g.is_visible('#fwp'));btn=g.locator('#ff button')
      await g.set_input_files('#fu',D+'/good.bin');await g.fill('#fp','wrong horse');await btn.click();await g.wait_for_function("document.querySelector('#fm').textContent.includes('not the password')")
      ok('a wrong password: no bar, and the file stays chosen',not await g.is_visible('#fwp')and await g.evaluate("document.querySelector('#fu').files.length===1"));await g.fill('#fp','correct horse')
      await g.set_input_files('#fu',D+'/other.bin');await g.evaluate("()=>document.querySelector('#fm').textContent=''");await btn.click();await g.wait_for_function("document.querySelector('#fm').textContent!==''")
      m=await g.inner_text('#fm');ok('what is not a firmware is refused, and the bar goes',not await g.is_visible('#fwp')and await btn.is_enabled(),m);print('    ',m)
      c=await g.context.new_cdp_session(g);await c.send('Network.enable');await c.send('Network.emulateNetworkConditions',{'offline':False,'latency':0,'downloadThroughput':-1,'uploadThroughput':300000})
      await g.evaluate("()=>{window.old=1;window.seen=[];new MutationObserver(()=>{const t=document.querySelector('#fwp span')?.textContent;t&&t!==seen.at(-1)&&seen.push(t)}).observe(document.body,{subtree:true,childList:true,characterData:true})}")
      await g.set_input_files('#fu',D+'/good.bin');await btn.click();await g.wait_for_function("+document.querySelector('#fwp progress').value>=40")
      ok('while it is sent, no second one',not await btn.is_enabled()and await g.is_disabled('[data-a=fwo][data-v=wifi]'));ok('the bar is wide enough to read',await g.evaluate("document.querySelector('#fwp progress').offsetWidth>=300"));await g.screenshot(path=O+'/update_sending.png')
      await g.click('#nav [data-v=listen]');await g.click('#nav [data-v=setup]');ok('the bar is there after another page',await g.is_visible('#fwp')and await g.is_disabled('#ff button'))
      await g.wait_for_function("document.querySelector('#fwp span').textContent.startsWith('Restarting')",timeout=20000);q.close();await g.wait_for_timeout(1200);await g.screenshot(path=O+'/update_restarting.png')
      s=await g.evaluate('seen');n=[int(x)for t in s for x in re.findall(r'^Sending (\d+)%',t)];ok('the numbers only go up, in many steps',n==sorted(n)and len(n)>5 and n[-1]>80,s);print('    ',s)
      ok('the bar of the restart has no number',await g.evaluate("document.querySelector('#fwp progress').position===-1"));ok('the page waits',await g.evaluate('window.old===1'))
      q=await go();await g.wait_for_function('window.old===undefined',timeout=25000);ok('the page opened again',True);await g.wait_for_selector('#nav');ok('no bar after',not await g.is_visible('#fwp'))
      # with the DSP away
      g=await b.new_page(viewport={'width':1180,'height':820});g.on('pageerror',lambda e:er.append(str(e)));g.set_default_timeout(8000);await g.add_init_script('window.WebSocket=class{close(){}send(){}}')
      await g.goto('http://localhost:%d/'%PORT);await g.click('#nav [data-v=setup]');await g.evaluate('x=>__t(x)',dev.replace('lost=false',"lost=true,waking=false,away='dsp'"));ok('DSP offline',await g.inner_text('#st')=='DSP offline',await g.inner_text('#st'))
      await g.click('[data-a=fwo][data-v=wifi]');await g.fill('#fn','Other');await g.press('#fn','Tab');await g.wait_for_timeout(700);ok('  the network can be typed',await g.input_value('#fn')=='Other')
      await g.click('[data-a=fwo][data-v=file]');await g.set_input_files('#fu',D+'/good.bin');await g.fill('#fp','correct horse');await g.press('#fp','Tab');await g.wait_for_timeout(700)
      ok('  the file and the password stay',await g.evaluate("[document.querySelector('#fu').files.length,document.querySelector('#fp').value].join()")=='1,correct horse')
      ok('  and do not look locked',await g.evaluate("[...document.querySelectorAll('#ff input,[data-a=fwo]')].every(e=>getComputedStyle(e).opacity==='1')"));await g.screenshot(path=O+'/update_offline.png')
      c=await g.evaluate('()=>__t("S.cap")');await g.evaluate("()=>{const e=document.querySelector('#cap');e.value=33;e.dispatchEvent(new Event('change',{bubbles:true}))}");ok('  what is of the DSP stays locked',await g.evaluate('()=>__t("S.cap")')==c)
      await g.click('#ff button');await g.wait_for_function("document.querySelector('#fwp span').textContent.startsWith('Restarting')",timeout=20000);ok('  the update goes',True)
      await b.close()
  finally:q.close()
  print('faults',bad,'errors',er)
asyncio.run(main())
