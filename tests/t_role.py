# Run from the repository root: python3 tests/t_role.py  (needs factory.xml beside dsp_lab.py, and Playwright)
import os,sys;sys.path.insert(0,os.getcwd());os.makedirs('tests/out',exist_ok=True);os.environ['DSP_LAB_PAGE']=os.path.join(os.path.dirname(os.path.abspath(__file__)),'test.html')
import asyncio,subprocess,sys,time
from playwright.async_api import async_playwright
async def main():
  p=subprocess.Popen([sys.executable,'-u','dsp_lab.py','--no-browser','--reset'],stdout=subprocess.DEVNULL);time.sleep(1.5)
  try:
   async with async_playwright() as pw:
    b=await pw.chromium.launch();er=[]
    async def page(w=1200,h=900):
      c=await b.new_context(viewport={'width':w,'height':h},color_scheme='dark');g=await c.new_page();g.on('pageerror',lambda e:er.append(str(e)));g.set_default_timeout(4000);await g.goto('http://localhost:8080/');await g.wait_for_timeout(1500);return g
    T=lambda g,x:g.evaluate('x=>__t(x)',x)
    A=await page();B=await page(390,800)
    R="JSON.stringify(C().outs.map(o=>o.name+':'+o.role))"
    print('start',await T(A,R))
    # speaker view of output 7
    await A.click('#nav [data-v=tune]');await T(A,"(A.ch({i:6}),1)");await A.wait_for_timeout(300)
    print('scale',await A.evaluate("(()=>{const m=document.querySelector('#ec')._m;return [m.lo,m.hi]})()"),'| type shown',await A.evaluate("document.querySelector('.rs').selectedOptions[0].text"),'| note',await A.evaluate("document.querySelector('.inn')?.innerText||''"))
    await A.screenshot(path='tests/out/r1.png')
    await A.fill('.ttl','Sub L');await A.press('.ttl','Tab');await A.wait_for_timeout(700)
    print('renamed RF L to Sub L:',await T(A,"C().outs[6].name+':'+C().outs[6].role"),'| toast',repr(await A.inner_text('#toast')),'| B',await T(B,"C().outs[6].name+':'+C().outs[6].role"))
    await A.select_option('.rs','wf');await A.wait_for_timeout(600);print('type set to woofer by hand:',await T(A,"C().outs[6].role"),'B',await T(B,"C().outs[6].role"))
    await A.fill('.ttl','Rear S');await A.press('.ttl','Tab');await A.wait_for_timeout(600);print('then renamed to Rear S (type was set by hand, stays):',await T(A,"C().outs[6].name+':'+C().outs[6].role"))
    # setup
    await A.click('#nav [data-v=setup]');await A.wait_for_timeout(200)
    await A.select_option('#sc-outs-7-role','sub');await A.wait_for_timeout(600);print('setup: output 8 to subwoofer:',await T(A,"C().outs[7].role"),'B',await T(B,"C().outs[7].role"))
    await T(A,"(change('x',c=>{for(const i of[0,1])c.outs[i].hp=fx(3150,'LR_4',false)}),1)");await A.wait_for_timeout(300)
    await A.select_option('#sc-outs-9-role','tw');await A.wait_for_timeout(400);print('setup: output 10 (on, no high-pass) to tweeter: dialog',await A.evaluate("document.querySelector('#dlg').open"),repr(await A.inner_text('#dt')));await A.click('#dn');await A.wait_for_timeout(300);print('  after No:',await T(A,"C().outs[9].role"),'| select shows',await A.evaluate("document.querySelector('#sc-outs-9-role').value"))
    await A.evaluate("document.querySelector('.spk').scrollIntoView({block:'center'})");await A.mouse.move(5,5);await A.wait_for_timeout(200);await A.screenshot(path='tests/out/r2.png')
    await B.click('#nav [data-v=setup]');await B.evaluate("document.querySelector('.spk').scrollIntoView({block:'start'})");await B.wait_for_timeout(200);await B.screenshot(path='tests/out/r3.png')
    # woofer: fed through an input with a high-pass
    await A.click('#nav [data-v=tune]');await T(A,"(A.ch({i:4}),1)");await A.wait_for_timeout(300);print('Wf L note:',await A.evaluate("document.querySelector('.inn')?.innerText||''"));await A.mouse.move(5,5);await A.screenshot(path='tests/out/r4.png')
    pass
    await T(B,"(S.tab='tune',A.ch({i:9}),1)");await B.wait_for_timeout(300);print('sub note (phone):',await B.evaluate("document.querySelector('.inn')?.innerText||''"));await B.screenshot(path='tests/out/r5.png')
    print('errors',er);await b.close()
  finally:p.send_signal(2);p.wait()
asyncio.run(main())
