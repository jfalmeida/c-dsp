# Run from the repository root: python3 tests/t_many.py  (needs Playwright)
# Any number of outputs of one type: each one is in the car, at a place of its own, and in the table. DIFF lines are faults
import os,json,asyncio
from playwright.async_api import async_playwright
H=os.path.dirname(os.path.abspath(__file__));os.makedirs(H+'/out',exist_ok=True)
SEE="""()=>{const q=s=>[...document.querySelectorAll(s)];const c=q('.spk').map(e=>{const d=e.querySelector('.dot');return[+d.getAttribute('cx'),+d.getAttribute('cy')]});let m=999;c.forEach((a,i)=>c.slice(i+1).forEach(b=>m=Math.min(m,Math.hypot(a[0]-b[0],a[1]-b[1]))));const n=s=>q(s).map(e=>+e.dataset.i+1).sort((a,b)=>a-b).join();return[n('.spk'),n('.tbl .nm'),q('.ext button').length,m,document.documentElement.scrollWidth<=innerWidth]}"""
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch();er=[];bad=0
    for w,h in((1200,1000),(390,844)):
      g=await b.new_page(viewport={'width':w,'height':h},color_scheme='dark');g.on('pageerror',lambda e:er.append(str(e)));g.set_default_timeout(4000)
      await g.goto('file://'+H+'/test.html');await g.wait_for_timeout(300);T=lambda x:g.evaluate('x=>__t(x)',x)
      await g.click('#nav [data-v=setup]')
      for i in(8,9,10,11):await T("(change('x',c=>{c.outs[%d].role='none'}),1)"%i)
      await g.wait_for_timeout(200);await g.select_option('#sc-outs-10-role','sub');await g.wait_for_timeout(200)
      t=await g.inner_text('#toast');print('no source:',t);bad+='no source' not in t
      if 'no source' not in t:print('DIFF no notice')
      await g.click('#nav [data-v=tune]');await T("(change('x',c=>{for(const i of [8,9,10,11])c.mx[i%8][i].on=true}),1)")
      A=','.join(map(str,range(1,13)))
      for l,js in(('4 subs',"for(const i of [8,9,10,11]){c.outs[i].name='Output'+(i+1);c.outs[i].role='sub'}"),('two in front',"c.outs[8].name='Front 1';c.outs[9].name='Front 2'"),('Mid R as woofer',"c.outs[3].role='wf'"),*[('12 '+r,"c.outs.forEach(o=>o.role='%s')"%r)for r in('tw','mid','wf','rear','sub')]):
        await T("(change('x',c=>{%s}),1)"%js);await g.wait_for_timeout(120)
        for tb in('lev','tim'):
          await g.click('.tabs [data-v=%s]'%tb);await g.wait_for_timeout(60);s=await g.evaluate(SEE);ok=s[0]==A and s[1]==A and s[2]==0 and s[3]>=42 and s[4]
          print('ok  'if ok else'DIFF',w,l,tb,s);bad+=not ok
        pr=await T("JSON.stringify(C().outs.map((o,i)=>other(i)))");pr=json.loads(pr)
        if any(j>=0 and pr[j]!=i for i,j in enumerate(pr)):print('DIFF pairs',pr);bad+=1
        await g.screenshot(path=f'{H}/out/many_{w}_{l.replace(" ","_")}.png',full_page=True)
    print('faults',bad,'errors',er);await b.close()
asyncio.run(main())
