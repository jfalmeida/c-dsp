# Builds ../index.html (the app, one file) and ../tests/test.html (same, with a hook for the tests). Run it from this folder: python3 make.py
import re
u=open('ui.js').read()
def r(s,a,x,n=1):
  assert s.count(a)==n,(s.count(a),a[:100]); return s.replace(a,x)
pre=u[:u.index('const num=(p,l,st')]
a=u.index('function chart(id');ch=u[a:u.index('function draw(){')].rstrip()
post=u[u.index('const ro=new ResizeObserver'):]
v=open('views.js').read()
# state
pre=r(pre,"tab:'drive',sig:'ins',ch:-1,sect:'eq',adv:false,band:0,inp:0,cx:[0,0],sys:'conn',unit:'ms',ov:'cons',show:[0,2,4,9],sum:false,ph:false,mko:false,mk:[],comp:false","tab:'listen',ch:-1,sect:'xo',band:0,nb:-1,unit:'ms',tb:'lev',side:'L',dst:1,dist:false,nd:['d',0],unu:false,more:false,lg:false,sum:false,ph:false,mko:false,mk:[],comp:false")
i=pre.index('// Groups: A to E');j=pre.index('\n',pre.index('const gcards='));pre=pre[:i]+pre[j+1:]
# chart: filled curve and draggable crossover flags
ch=r(ch,"function chart(id,lo,hi,step,cs,nodes){","function chart(id,lo,hi,step,cs,nodes,xs){")
ch=r(ch,"if(c.l){let k=0;","if(c.fl)g+=`<path d=\"M${p.map(q=>q[0].toFixed(1)+' '+q[1].toFixed(1)).join('L')}L${w-Z} ${h}L${L} ${h}Z\" fill=\"${c.c}\" opacity=\".13\"/>`;if(c.l){let k=0;")
ch=r(ch,";s.innerHTML=g}",";(xs||[]).forEach(([k,X])=>{const q=x(clamp(X.f,20,20000)),d=k==='hp'?-1:1,t=clamp(q+(d<0?-74:0),L,w-Z-74);g+=`<g data-x=\"${k}\" class=\"xh\"><line x1=\"${q}\" x2=\"${q}\" y1=\"${T}\" y2=\"${h-B}\"/><rect x=\"${t}\" y=\"${h-B-34}\" width=\"74\" height=\"34\"/><rect x=\"${q-24}\" y=\"${T}\" width=\"48\" height=\"${h-B-T}\" class=\"hit\"/><text x=\"${t+37}\" y=\"${h-B-12}\" text-anchor=\"middle\">${k==='hp'?'HP':'LP'} ${hs(X.f)}</text></g>`});s.innerHTML=g+(xs?'':'')}")
ch=r(ch,"(nodes||[]).forEach","const nd=g.length;(nodes||[]).forEach")
ch=ch.replace('width="${w-L-Z}" height="${h-T-B}"/></clipPath>','width="${w-L-Z}" height="${h-T-B}"/></clipPath>')
ch=r(ch,'font-weight:600">${n.i+1}</text></g>`','font-weight:600"></text></g>`');v=r(v,"CHART\n",ch+"\n")
# meters
i=post.index("setInterval(()=>{if(!S||document.hidden)return;const E=");j=post.index("const hwv=")
post=post[:i]+"""let turn=0;setInterval(()=>{if(!S||document.hidden)return;const E=document.querySelectorAll('[data-m],[data-g]'),cm=$('#cmv');if(live()&&q.length<2){const a=cm?[[688,12]]:S.tab==='signal'?[[680,8],[700,12],[1968,8]]:E.length?[[700,12]]:[];if(a.length){const[x,n]=a[turn++%a.length];tx(fr(0x14,x>>8,x&255,n),true)}tx(rd(0xffd8,4),true)}
 if(cm&&live()){const v=lvl[688+S.ch];cm.textContent=v===undefined?'–':v.toFixed(2)}const t=Date.now()/1000,b=.6+.4*Math.abs(Math.sin(t*3.4))**6;E.forEach(e=>{const g=e.dataset.g,a=+(e.dataset.m||g),o=a-700,out=o>=0&&o<12,sb=out&&S.hw.sub>>o&1?S.sub:0,v=live()?(lvl[a]??-99):out&&(S.mute||so.size&&!so.has(o))?-99:bas[a]+(out?cur+sb:0)+8*Math.log10(b*(.75+.25*Math.random())),k=clamp(g?(v+80)/56:(v+72)/60,0,1).toFixed(3);e.style.transform=g?`scale(${k})`:`scaleX(${k})`})},120);
"""+post[j:]
# actions
i=post.index("go(d){");j=post.index(" vol(d){")
post=post[:i]+"""go(d){S[d.k]=d.k==='dst'?+d.v:d.v;toast('');if(d.k==='tab'){$('#view').scrollTop=0;if(d.v==='tune')S.ch=-1}save();render()},unit(){S.unit=S.unit==='cm'?'ms':'cm';save();render()},
 ch(d){const i=+d.i,top=S.ch<0||S.tab!=='tune';S.ch=i;S.nb=-1;const o=C().outs[i];if(!used(o,S.band))S.band=Math.max(0,o.peq.findIndex((p,j)=>used(o,j)));toast('');if(top||innerWidth<900){S.tab='tune';render();$('#view').scrollTop=0}if(so.size===1){so=new Set([i]);sync()}save();render()},all12(){S.ch=-1;toast('');save();render();$('#view').scrollTop=0},
 node(d){S.nd=[d.k,+d.i];if(d.go){S.tab='signal';$('#view').scrollTop=0}save();render();if(innerWidth<900)$('#insp').scrollIntoView({block:'start'})},pair(d){set(d.k,+d.v);render()},sub(d){S.sub=clamp(S.sub+ +d.d,-24,12);sv();save();head()},clr(){so.clear();nq.clear();sync();render()},tolink(){S.tab='setup';save();render();$('#view').scrollTop=0},
 band(d){S.band=+d.i;S.sect='eq';save();render()},addb(){const o=C().outs[S.ch],j=o.peq.findIndex((p,j)=>!used(o,j));if(j<0)return;S.band=S.nb=j;change('addb',c=>{for(const i of[S.ch,o.lq])if(i>=0)c.outs[i].peq[j]=pk(1000,0,1.41)})},
"""+post[j:]
post=r(post,"set(d.k,+(+d.c===1?v+ +d.d:v+Math.sign(d.d)).toFixed(4))","set(d.k,+(d.k.endsWith('.delay')?v+Math.sign(d.d)*S.dst:+d.c===1?v+ +d.d:v+Math.sign(d.d)).toFixed(4))")
i=post.index(" gmove(d){");j=post.index(" show(d){")
post=post[:i]+""" gmove(d){const f=d.f,v=+d.d*(f==='delay'?S.dst:.5),m=d.m.split(',').map(i=>C().outs[i]),[lo,hi]=lim[f],x=m.find(o=>o[f]+v<lo||o[f]+v>hi);if(x)return toast(f==='delay'&&v<0?`${x.name} is almost at 0 ms. Delay the other side instead.`:`${x.name} is at its limit, so the group did not move.`);mark(f+d.m);m.forEach(o=>o[f]=+(o[f]+v).toFixed(4));done();render()},
"""+post[j:]
i=post.index(" show(d){");j=post.index("flag(d){");post=post[:i]+" "+post[j:]
post=r(post,"bzero(){change(","bzero(){S.nb=-1;change(");post=r(post,"flat(){change(","flat(){S.nb=-1;change(");post=r(post,"toast('EQ flattened. Undo brings it back.')","toast('All bands removed. Undo brings them back.')")
i=post.index(" bydist(){");j=post.index(" subch(d){");post=post[:i]+post[j:]
post=r(post,"change('calc',","S.dist=false;change('calc',")
post=r(post,"i=+$('#rwc').value;","i=S.ch;")
post=r(post,"document.addEventListener('change',e=>{const t=e.target,d=t.dataset;","document.addEventListener('change',e=>{const t=e.target,d=t.dataset;if(t.id==='ps'){const i=t.value;t.value=S.p;t.blur();return A.preset({i})}if(d.add){if(t.value)set(t.value+'.on',true);return render()}")
post=r(post,"(ec|xc|cc|cp)","(ec|cc|cp)");post=r(post,"e.target.closest('[data-n]'))return","e.target.closest('[data-n],[data-x]'))return")
i=post.index("let dr=null;");j=post.index("document.addEventListener('wheel'")
post=post[:i]+"""let dr=null;document.addEventListener('pointerdown',e=>{const n=e.target.closest?.('#ec [data-n],#ec [data-x]');if(!n)return;e.preventDefault();const x=n.dataset.x;if(x)S.sect='xo';else{S.band=+n.dataset.n;S.sect='eq'}render();dr={s:$('#ec'),x}});
document.addEventListener('pointermove',e=>{if(!dr)return;const s=dr.s=$('#ec'),r=s.getBoundingClientRect(),m=s._m,o=C().outs[S.ch];let f=20*1000**clamp((e.clientX-r.left-m.L)/m.w,0,1);if(dr.x){const p=`outs.${S.ch}.${dr.x}.f`;if(dr.x==='hp'&&o.role==='tw'&&o.hp.f>=S.guard)f=Math.max(f,S.guard);last.t=last.p===p?Date.now():0;set(p,+f.toPrecision(3));const i=document.getElementById(pid(p));if(i)i.value=get(C(),p);return}
 const p=`outs.${S.ch}.peq.${S.band}`,k='drag'+S.band;last={p:last.p===k?p+'.f':last.p,t:last.p===k?Date.now():0};set(p+'.f',+f.toPrecision(3));last={p:p+'.g',t:last.p===p+'.f'?Date.now():last.t};S.nb=S.band;set(p+'.g',Math.round((m.hi-(e.clientY-r.top-m.T)/m.h*(m.hi-m.lo))*2)/2);last={p:k,t:Date.now()};for(const x of['f','g']){const i=document.getElementById(pid(p+'.'+x));if(i)i.value=get(C(),p+'.'+x)}});
for(const x of['pointerup','pointercancel'])document.addEventListener(x,()=>{if(dr){dr=null;drt=Date.now();last={};render()}});
"""+post[j:]
post=r(post,"document.addEventListener('keydown',e=>{","document.addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&e.target.closest?.('.spk')){e.preventDefault();return A.ch(e.target.closest('.spk').dataset)}")
post=r(post,"S.hw={...HW,...S.hw};","S.hw={...HW,...S.hw};S.tab={drive:'listen',outs:'tune'}[S.tab]||S.tab;if(!V[S.tab]||S.tab==='one')S.tab='listen';if(!['xo','eq','lev','comp'].includes(S.sect))S.sect='xo';S.nb=-1;S.dist=false;S.dst=S.dst===5?5:1;")
post=r(post,"if(t.id==='sub'){","if(t.classList.contains('ttl'))t.style.width=(t.value.length+1)*.6+'em';if(t.id==='sub'){")
post=r(post,"&&!/^(localhost|127\\.)/.test(location.host))connect()",")connect()")
pre=r(pre,"if(a===0xffa1){S.hw.fw=nf(u[4]/100,2);r=1}","if(a===0xffa1){S.hw.dsp=u[4];r=1}")
pre=r(pre," if(u[1]===0x14)"," if(u[1]===0x31&&u[0]>=5){S.hw.fw=u[2]+'.'+String(u[3]).padStart(2,'0');S.hw.id=u[4];r=1}\n if(u[1]===0x14)")
pre=r(pre,"rd(0xffa1,1),","rd(0xffa1,1),fr(0x31,1),")
pre=r(pre,"function sendAll(){","const okDsp=()=>[97,98,255].includes(S.hw.dsp)&&[11,25].includes(S.hw.id);\nfunction sendAll(){if(!okDsp())return toast(S.hw.dsp?`Not sent: this is not a C-DSP 8x12 DL (DSP version ${S.hw.dsp}, hardware ${S.hw.id||'unknown'}).`:'Not sent: the DSP has not said which model it is. Check the connection.');")
pre=r(pre,"ws.onopen=()=>{dev=null;","ws.onopen=()=>{S.hw.dsp=S.hw.id=0;dev=null;")
v=r(v,"`<p class=\"note\">Firmware ${h.fw}</p>`","`<p class=\"note\">Firmware ${h.fw}, DSP version ${h.dsp}</p>`")

i=pre.index("function sendAll(){");j=pre.index("\n",i)
pre=pre[:i]+"""// Live link, the way the official plugin does it: each preset has a stamp in the DSP. Same stamp and same tuning here: live at once
let dts=[],stamped=new Set(),pend=false,pT=0,total=0,rt=0;const sig=c=>{let h=2166136261;for(const u of frames(c).values())for(const b of u)h=Math.imul(h^b,16777619);return h>>>0};
const isW=u=>![5,0x14,0x31].includes(u[1]),keep=()=>{if(so.size||nq.size)S.ts[S.p]=0;else{S.ts[S.p]=dts[S.p]||0;S.sg[S.p]=sig(C())}save()};
function stamp(){const t=1+Math.floor(Math.random()*1e8);dts[S.p]=t;stamped.add(S.p);tx(fr(4,255,200+4*S.p,t>>>24&255,t>>>16&255,t>>>8&255,t&255),true)}
function adopt(){if(!live()||dev||!okDsp()||dts.length<4)return;if(S.ts[S.p]&&S.ts[S.p]===dts[S.p]&&S.sg[S.p]===sig(C())){dev=frames(C());toast('Live: every change goes straight to the DSP.');render()}else golive()}
function golive(){if($('#dlg').open)return;sendAll()}
function sendAll(){if(!okDsp())return toast(S.hw.dsp?`Not sent: this is not a C-DSP 8x12 DL (DSP version ${S.hw.dsp}, hardware ${S.hw.id||'unknown'}).`:'Not sent: the DSP has not said which model it is. Check the connection.');
 ask(`Send "${C().name}" to the DSP?`,`Preset ${S.p+1} in the DSP has a different tuning, and this one replaces it. After that every change is live, and the app reconnects by itself without asking.`,'Send and go live',()=>{const m=S.mute;so.clear();nq.clear();S.mute=true;tx(fr(0x17,1));const n=frames(C());for(const u of n.values())tx(u,true);dev=n;stamp();if(!m){S.mute=false;tx(fr(0x17,0))}total=q.length;log.unshift(n.size+' frames sent');keep();render()})}"""+pre[j:]
i=pre.index("let sq;function sync(){");j=pre.index("\n",i)
pre=pre[:i]+"""let sq;function sync(){clearTimeout(sq);pend=true;sq=setTimeout(()=>{pend=false;if(live()&&!dev)return;const n=frames(eff()),D=[];if(dev)for(const[k,u]of n){const o=dev.get(k);if(!o||bytes(o)!==bytes(u))D.push(u)}if(D.length&&live()&&!stamped.has(S.p))stamp();D.forEach(u=>tx(u));dev=n;if(live())keep()},60)}"""+pre[j:]
pre=r(pre,"if(p!==S.p){S.p=p;dev=null;r=1}","if(p!==S.p&&Date.now()-pT>700&&!q.some(x=>x[1]===0x25)){S.p=p;U=[];R=[];so.clear();nq.clear();dev=null;r=1;setTimeout(adopt)}")
pre=r(pre,"if(u[1]===5){","if(u[1]===5&&a===0xffc8&&u[0]>=20){for(let i=0;i<4;i++)dts[i]=d.getUint32(4+4*i);setTimeout(adopt)}\n if(u[1]===5){")
pre=r(pre,"rd(0xff80,12)])tx(f);toast('Connected. No filter is changed until you press Send all.');","rd(0xff80,12),rd(0xffc8,16)])tx(f);dts=[];stamped.clear();clearTimeout(rt);")
pre=r(pre,"ws.onclose=()=>{ws=null;dev=null;if(S)render()}","ws.onclose=()=>{if(!S)return;if(dev&&(pend||q.some(isW)))S.ts[S.p]=0;const again=dev||dts.length||rt;ws=null;q=[];dev=frames(C());save();render();if(again&&!bye){clearTimeout(rt);rt=setTimeout(connect,2000)}bye=false}")
pre=r(pre,"function connect(){","let bye=false;function connect(){")
pre=r(pre,"ws.onerror=()=>toast(","ws.onerror=()=>rt||toast(")
pre=r(pre,"comp:false,host:''","comp:false,ts:[0,0,0,0],sg:[0,0,0,0],host:''")
post=r(post,"S.p=i;so.clear();nq.clear();dev=live()?null:frames(C());tx(fr(0x25,i,0));base();save();render()}","S.p=i;U=[];R=[];so.clear();nq.clear();pT=Date.now();dev=live()?null:frames(C());tx(fr(0x25,i,0));base();save();render();adopt()}")
post=r(post,"tolink(){","tolink(){if(live()&&!dev)return golive();")
post=r(post,"conn(){if(live())return ws.close();","conn(){if(live()){bye=true;return ws.close()}")
post=r(post,"let turn=0;setInterval(()=>{if(!S||document.hidden)return;","let turn=0;setInterval(()=>{if(!S)return;if(total){const w=q.filter(isW).length;$('#st').textContent=w?`Sending ${Math.round(100-100*w/total)}%`:'Live';if(!w)total=0}if(document.hidden)return;")
v=r(v,"live()?dev?'Live':'Not synced':'Simulation'","live()?dev?'Live':'Go live':rt?'Reconnecting':'Simulation'")
v=r(v,"'Connected, but the DSP still has its own tuning. Send yours to start.'","'Connected, but the DSP has a different tuning. Send yours to go live.'")

i=post.index(" gmove(d){");j=post.index("\n",i)
post=post[:i]+""" gmove(d){grp(d.ids,d.f,+d.d*(d.f==='delay'?S.dst:.5))},"""+post[j:]
i=post.index("const A={")
post=post[:i]+"""function grp(ids,f,v){const m=ids.split(',').map(i=>C().outs[i]),[lo,hi]=lim[f],x=m.find(o=>o[f]+v<lo||o[f]+v>hi);if(!v)return render();if(x){render();return toast(f==='delay'&&v<0?`${x.name} is almost at 0 ms. Delay the others instead.`:`${x.name} is at its limit, so the group did not move.`)}mark(f+ids);m.forEach(o=>o[f]=+(o[f]+v).toFixed(4));done();render()}
"""+post[i:]

# The DSP is the truth: read the preset from its flash (command 08) on connect and on every preset change
pre=r(pre,"function golive(){if($('#dlg').open)return;sendAll()}","""// The DSP keeps each preset in its flash, and command 08 reads it back: section 1 is the 1976 values, section 2 the bypassed filters.
// So the preset shown is always the one in the DSP. Sending everything is left for a DSP that does not answer, or holds no preset.
let pl=null,gl=false;
function pull(n=0){if(!live())return;if(!okDsp()){gl=true;return head()}gl=false;dev=null;pl={s:1,b:[],need:7+4*NW,at:-1,t:Date.now(),n};tx(fr(8,1,59),true);head()}
function repull(){const n=(pl?.n||0)+1;pl=null;if(n>2){gl=true;adopt();return render()}pull(n)}
function pulled(u){if(!pl)return;const n=u[0]-5,at=u[2]<<16|u[3]<<8|u[4];if(n<1||!at||pl.at>=0&&at!==pl.at)return repull();
 for(let i=0;i<n;i++)pl.b.push(u[5+i]);pl.at=at+n;pl.t=Date.now();
 if(pl.s===2&&pl.need===3&&pl.b.length>=3){pl.need=pl.b[1]<<8|pl.b[2];if(pl.b[0]!==5||pl.need<3||pl.need>3000)return repull()}
 if(pl.b.length<pl.need)return tx(fr(8,128|pl.s,Math.min(59,pl.need-pl.b.length)),true);
 if(pl.s===1){pl.w=Uint8Array.from(pl.b.slice(7,pl.need));pl.s=2;pl.b=[];pl.need=3;pl.at=-1;return tx(fr(8,2,59),true)}
 const by=new Map();for(let i=3;i+2<pl.need;i+=3)by.set(pl.b[i+1]<<8|pl.b[i+2],pl.b[i]>127);const w=pl.w;pl=null;got(w,by)}
function got(w,by){const L=S.lis;if(L&&L[0]===S.p&&!so.size&&!nq.size){so=new Set(L[1]);nq=new Set(L[2]);if(!matches(eff(),w,by)){so.clear();nq.clear()}}
 if(matches(eff(),w,by)){dev=frames(eff());toast('Live. This is the tuning in the DSP.')}
 else{const c=decode(w,by,C());if(!c){gl=true;adopt();return render()}const diff=sig(c)!==sig(C());so.clear();nq.clear();
  if(diff){U.push([S.p,JSON.stringify(C())]);if(U.length>60)U.shift();R=[];last={}}S.cfg[S.p]=c;dev=frames(c);
  toast(diff?'Read from the DSP. The copy kept here was different: Undo, on the Tune page, brings it back.':'Live. This is the tuning in the DSP.')}
 keep();base();save();render()}
function golive(){if($('#dlg').open)return;sendAll()}""")
assert pre.count("setTimeout(adopt)")==2;pre=pre.replace("setTimeout(adopt)","setTimeout(pull)")
pre=r(pre,"if(u[1]===0x14)for(","if(u[1]===8)pulled(u);\n if(u[1]===0x14)for(")
pre=r(pre,"ws.onclose=()=>{if(!S)return;","ws.onclose=()=>{pl=null;gl=false;if(!S)return;")
pre=r(pre,"const isW=u=>![5,0x14,0x31].includes(u[1])","const isW=u=>![5,8,0x14,0x31].includes(u[1])")
pre=r(pre,"keep=()=>{if(so.size||nq.size)S.ts[S.p]=0;","keep=()=>{S.lis=so.size||nq.size?[S.p,[...so],[...nq]]:null;if(so.size||nq.size)S.ts[S.p]=0;")
pre=r(pre,"toast('Live: every change goes straight to the DSP.');render()}else golive()}","toast('Live: every change goes straight to the DSP.');render()}else{toast('Could not read the preset from the DSP.');golive()}}")
post=r(post,"base();save();render();adopt()}","base();save();render();pull()}")
post=r(post,"tolink(){if(live()&&!dev)return golive();","tolink(){if(live()&&!dev)return gl?golive():0;")
post=r(post,"let turn=0;setInterval(()=>{if(!S)return;","let turn=0;setInterval(()=>{if(!S)return;if(pl){$('#st').textContent='Reading '+Math.round(pl.s===1?94*pl.b.length/pl.need:94+6*Math.min(1,pl.b.length/Math.max(pl.need,480)))+'%';if(Date.now()-pl.t>700)repull()}")
v=r(v,"live()?dev?'Live':'Go live':rt?'Reconnecting':'Simulation'","live()?dev?'Live':gl?'Go live':'Reading':rt?'Reconnecting':'Simulation'")
v=r(v,"'Connected. Changes reach the DSP as you make them.'","'Connected. This preset was read from the DSP, and changes reach it as you make them.'")
v=r(v,"'Connected, but the DSP has a different tuning. Send yours to go live.'","gl?'Connected, but the preset could not be read from the DSP. Send yours to go live.':'Reading the preset from the DSP.'")

# Several pages on one DSP: whoever changes the tuning writes a new stamp, and the others see it and read the preset again
pre=r(pre,"let pl=null,gl=false;","let pl=null,gl=false,stT=0;")
pre=r(pre,"{for(let i=0;i<4;i++)dts[i]=d.getUint32(4+4*i);setTimeout(pull)}","{const t=[0,1,2,3].map(i=>d.getUint32(4+4*i));if(dts.length<4){dts=t;setTimeout(pull)}else if(!q.some(x=>x[1]===4&&x[2]===255&&x[3]>199&&x[3]<216)){const ch=t[S.p]!==dts[S.p],go=()=>pl?0:pend||q.some(isW)?setTimeout(go,300):pull(0,true);dts=t;if(ch&&dev)go()}}")
pre=r(pre,"function pull(n=0){if(!live())return;if(!okDsp()){gl=true;return head()}gl=false;dev=null;pl={s:1,b:[],need:7+4*NW,at:-1,t:Date.now(),n};","function pull(n=0,qt=false){if(!live())return;if(!okDsp()){gl=true;return head()}if(!qt){gl=false;dev=null}pl={s:1,b:[],need:7+4*NW,at:-1,t:Date.now(),n,qt};")
pre=r(pre,"function repull(){const n=(pl?.n||0)+1;pl=null;if(n>2){gl=true;adopt();return render()}pull(n)}","function repull(){const n=(pl?.n||0)+1,qt=pl?.qt;pl=null;if(n>2){if(qt)return;gl=true;adopt();return render()}pull(n,qt)}")
pre=r(pre,"const w=pl.w;pl=null;got(w,by)}","const w=pl.w,qt=pl.qt;pl=null;got(w,by,qt)}")
i=pre.index("function got(w,by){");j=pre.index("function golive(){")
pre=pre[:i]+"""function got(w,by,qt){const L=S.lis;if(L&&L[0]===S.p&&!so.size&&!nq.size){so=new Set(L[1]);nq=new Set(L[2]);if(!matches(eff(),w,by)){so.clear();nq.clear()}}
 let diff=false;if(!matches(eff(),w,by)){const c=decode(w,by,C());if(!c){if(qt)return;gl=true;adopt();return render()}const old=C();S.cfg[S.p]=c;
  // Solo and "listen without EQ" are in the DSP as well: take them out again, so they do not end up in the preset
  if(so.size||nq.size){const k=JSON.parse(JSON.stringify(c));k.outs.forEach((x,i)=>{if(so.size&&!so.has(i))x.on=old.outs[i].on;if(nq.has(i))x.peq.forEach((p,j)=>p.by=old.outs[i].peq[j].by)});S.cfg[S.p]=k;if(!matches(eff(),w,by)){S.cfg[S.p]=c;so.clear();nq.clear()}}
  diff=sig(C())!==sig(old);if(diff&&!qt){U.push([S.p,JSON.stringify(old)]);if(U.length>60)U.shift();R=[];last={}}}
 dev=frames(eff());keep();base();save();if(!qt)toast(diff?'Read from the DSP. The copy kept here was different: Undo, on the Tune page, brings it back.':'Live. This is the tuning in the DSP.');
 if(!qt||diff&&!$('#view').contains(document.activeElement))render()}
"""+pre[j:]
pre=r(pre,"if(D.length&&live()&&!stamped.has(S.p))stamp();D.forEach(u=>tx(u));","D.forEach(u=>tx(u));if(D.length&&live()){const p=S.p;clearTimeout(stT);stT=setTimeout(()=>{if(live()&&dev&&p===S.p){stamp();keep()}},500)}")
pre=r(pre,"if(a===0xffe9){S.sub=12-u[4]/2;r=1}if(a===0xffe0){S.dirac=!u[4];r=1}","if(a===0xffe9){const v=12-u[4]/2;if(v!==S.sub&&!q.some(x=>x[1]===0x42)){S.sub=v;r=1}}if(a===0xffe0){const v=!u[4];if(v!==S.dirac&&!q.some(x=>x[1]===0x3f)){S.dirac=v;r=1}}")
pre=r(pre,"if(a===0xffe7){S.hw.sub=w(4)&0xfff;S.hw.knob=!!(w(4)&0x8000);r=1}","if(a===0xffe7){const v=w(4)&0xfff,k=!!(w(4)&0x8000);if((v!==S.hw.sub||k!==S.hw.knob)&&!q.some(x=>x[1]===4)){S.hw.sub=v;S.hw.knob=k;r=1}}")
post=r(post,"let turn=0;setInterval(","let turn=0,tk=0;setInterval(")
post=r(post,"tx(rd(0xffd8,4),true)}","tx(rd(0xffd8,4),true);if(dev&&++tk%8===0)for(const[x,n]of[[0xffc8,16],[0xffe9,1],[0xffe0,1],[0xffe7,2]])tx(rd(x,n),true)}")

# The DSP has one read position, so two pages reading at once trip over each other. The flash address in every answer shows it:
# start again after a random wait. And the DSP is the truth: the app never offers by itself to overwrite it
pre=r(pre,"let pl=null,gl=false,stT=0;","let pl=null,gl=false,stT=0,rpT=0;")
pre=r(pre,"function pull(n=0,qt=false){if(!live())return;if(!okDsp()){gl=true;return head()}if(!qt){gl=false;dev=null}pl={s:1,b:[],need:7+4*NW,at:-1,t:Date.now(),n,qt};",
          "function pull(n=0,qt=false,bg=false){clearTimeout(rpT);if(!live())return;if(!okDsp()){gl=true;return head()}if(!qt){if(!bg)gl=false;dev=null}pl={s:1,b:[],need:7+4*NW,at:-1,t:Date.now(),n,qt,bg};")
pre=r(pre,"function repull(){const n=(pl?.n||0)+1,qt=pl?.qt;pl=null;if(n>2){if(qt)return;gl=true;adopt();return render()}pull(n,qt)}",
          "function repull(k=1){const n=(pl?.n||0)+k,qt=pl?.qt,bg=pl?.bg;pl=null;clearTimeout(rpT);if(n>7){if(qt)rpT=setTimeout(()=>pl||!dev||pull(0,true),2000+2000*Math.random());else if(!bg){gl=true;adopt();render()}return}rpT=setTimeout(()=>pull(n,qt,bg),100+400*Math.random()*n)}")
pre=r(pre,"if(n<1||!at||pl.at>=0&&at!==pl.at)return repull();","if(n<1||!at)return repull(4);if(pl.at>=0&&at!==pl.at)return repull();")
pre=r(pre,"if(pl.b[0]!==5||pl.need<3||pl.need>3000)return repull()}","if(pl.b[0]!==5||pl.need<3||pl.need>3000)return repull(4)}")
pre=r(pre,"if(!c){if(qt)return;gl=true;adopt();return render()}","if(!c){if(qt||pl?.bg)return;gl=true;adopt();return render()}")
pre=r(pre,"dev=frames(eff());keep();base();save();if(!qt)toast(","dev=frames(eff());if(gl){gl=false;if($('#dlg').open)$('#dlg').close()}keep();base();save();if(!qt)toast(")
pre=r(pre,"dev=null;r=1;setTimeout(pull)}","dev=null;r=1;clearTimeout(rpT);rpT=setTimeout(pull,250+500*Math.random())}")
pre=r(pre,"render()}else{toast('Could not read the preset from the DSP.');golive()}}","render()}else{gl=true;toast('The preset could not be read from the DSP yet. Still trying.');render()}}")
post=r(post,"if(Date.now()-pl.t>700)repull()}","if(Date.now()-pl.t>700)repull(3)}if(gl&&live()&&!dev&&!pl&&okDsp()&&++tk%40===0)pull(0,false,true);")
post=r(post,"$('#st').textContent='Reading '+","if(!pl.qt&&!pl.bg)$('#st').textContent='Reading '+")
v=r(v,"gl?'Connected, but the preset could not be read from the DSP. Send yours to go live.':'Reading the preset from the DSP.'","gl?'Connected, but the preset could not be read from the DSP. The app keeps trying. To replace what the DSP has, send this preset.':'Reading the preset from the DSP.'")

# Other pages on the same DSP. The bridge passes on a copy of every write, marked with FE in front: apply it to the picture of the
# DSP kept here and work out the settings again, with no reading. A bridge that does not do this still works, through the stamp.
pre=r(pre,"function golive(){if($('#dlg').open)return;sendAll()}","""let eq=[],eT=0,needR=false;
// Do not redraw under a field being typed in or a point being dragged: do it when that ends
function softR(){const e=document.activeElement;if(dr||e&&$('#view').contains(e)&&/^(INPUT|SELECT|TEXTAREA)$/.test(e.tagName)&&!/^(checkbox|radio|file|range)$/.test(e.type))needR=true;else{needR=false;render()}}
for(const x of['focusout','pointerup'])document.addEventListener(x,()=>needR&&setTimeout(()=>needR&&softR(),60));
function echo(f){const c=f[1];if(c===4&&f[2]===255&&f[3]>199&&f[3]<216&&f[0]>=8){dts[f[3]-200>>2]=(f[4]<<24|f[5]<<16|f[6]<<8|f[7])>>>0;return}
 if(c===0x13||c===0x30||c===0x19){eq.push(f.slice());clearTimeout(eT);eT=setTimeout(echoed,30);return}
 if(c===7&&f[2]===2){clearTimeout(rpT);rpT=setTimeout(()=>pl||!dev||pull(0,true),500);return}
 if(c===0x12||c===6||c===7)return;tx(rd(0xffd8,4),true);for(const[x,n]of[[0xffe9,1],[0xffe0,1],[0xffe7,2]])tx(rd(x,n),true)}
function echoed(){if(!eq.length||!dev)return void(eq=[]);if(pend||pl||q.some(isW)){clearTimeout(eT);eT=setTimeout(echoed,120);return}const E=eq,m=image(eff());eq=[];
 for(const f of E){const a=f[3]<<8|f[4];if(f[1]===0x19)m.by.set(a,f[2]>127);else{const o=f[1]===0x13?5:7,n=f[1]===0x13?f[0]-5:20;for(let i=0;i<n&&4*a+i<m.w.length;i++)m.w[4*a+i]=f[o+i]}}got(m.w,m.by,true)}
function golive(){if($('#dlg').open)return;sendAll()}""")
pre=r(pre,"ws.onmessage=e=>rx(new Uint8Array(e.data));","ws.onmessage=e=>{const u=new Uint8Array(e.data);u[0]===254?echo(u.subarray(1)):rx(u)};")
pre=r(pre,"if(r&&!$('#view').contains(document.activeElement))render();pump()}","if(r)softR();pump()}")
pre=r(pre,"if(!qt||diff&&!$('#view').contains(document.activeElement))render()}","if(!qt)render();else if(diff)softR()}")
pre=r(pre,"if(live()&&dev&&p===S.p){stamp();keep()}},500)}","if(live()&&dev&&p===S.p){stamp();keep()}},300)}")

# Solo and "listen without EQ" are not in the DSP as such: the pages tell each other, in a note the bridge passes on (FD in front)
pre=r(pre,"let eq=[],eT=0,needR=false;","""let eq=[],eT=0,needR=false,lsS='';
function said(){if(!live()||!dev)return;const v=[S.p,[...so].sort((a,b)=>a-b),[...nq].sort((a,b)=>a-b)],s=JSON.stringify(v);if(s===lsS)return;lsS=s;try{ws.send(Uint8Array.from([253,...new TextEncoder().encode(JSON.stringify({k:'lis',v}))]))}catch{}}
function noted(u){let m;try{m=JSON.parse(new TextDecoder().decode(u))}catch{return}const v=m.v;if(m.k!=='lis'||!Array.isArray(v)||!Array.isArray(v[1])||!Array.isArray(v[2]))return;lsS=JSON.stringify(v);
 if(v[0]!==S.p)return;const on=v[1].length||v[2].length;if(!dev){S.lis=on?v:null;return}so=new Set(v[1]);nq=new Set(v[2]);S.lis=on?v:null;save();head();softR()}""")
pre=r(pre,"u[0]===254?echo(u.subarray(1)):rx(u)};","u[0]===254?echo(u.subarray(1)):u[0]===253?noted(u.subarray(1)):rx(u)};")
i=pre.index("let sq;function sync(){");j=pre.index("\n",i);old=pre[i:j]
assert old.startswith("let sq;function sync(){clearTimeout(sq);pend=true;sq=setTimeout(()=>{pend=false;if(live()&&!dev)return;") and old.endswith("},60)}"),old[-80:]
body=old[len("let sq;function sync(){clearTimeout(sq);pend=true;sq=setTimeout(()=>{"):-len("},60)}")]
pre=pre[:i]+"let sq;function sync0(){clearTimeout(sq);"+body.replace("if(live()&&!dev)return;","if(live()&&!dev)return;said();",1)+"}\nfunction sync(){clearTimeout(sq);pend=true;said();sq=setTimeout(sync0,60)}"+pre[j:]
pre=r(pre,"dev=frames(eff());if(gl){gl=false;if($('#dlg').open)$('#dlg').close()}keep();","dev=frames(eff());if(gl){gl=false;if($('#dlg').open)$('#dlg').close()}if(!qt&&(so.size||nq.size))said();keep();")
pre=r(pre,"ws.onopen=()=>{","ws.onopen=()=>{lsS='';")
# a preset must not be left with a solo in it
post=r(post,"const go=()=>{S.p=i;U=[];R=[];so.clear();nq.clear();pT=Date.now();","const go=()=>{if(so.size||nq.size){so.clear();nq.clear();if(live()&&dev)sync0()}S.p=i;U=[];R=[];pT=Date.now();")

# The note also says what is underneath a solo or a "no EQ" (which speakers are on, which bands are off), so a page that opens
# in the middle of one can show the preset as it really is
pre=r(pre,"function said(){if(!live()||!dev)return;const v=[S.p,[...so].sort((a,b)=>a-b),[...nq].sort((a,b)=>a-b)],s=JSON.stringify(v);","const lisV=()=>{const c=C(),a=[...so].sort((x,y)=>x-y),b=[...nq].sort((x,y)=>x-y);return a.length||b.length?[S.p,a,b,c.outs.reduce((m,o,i)=>m|o.on<<i,0),b.map(i=>c.outs[i].peq.reduce((m,p,j)=>m|p.by<<j,0))]:[S.p,[],[]]};\nfunction said(){if(!live()||!dev)return;const v=lisV(),s=JSON.stringify(v);")
pre=r(pre,"if(!dev){S.lis=on?v:null;return}so=new Set(v[1]);nq=new Set(v[2]);S.lis=on?v:null;save();head();softR()}","if(!dev){S.lis=on?v:null;return}so=new Set(v[1]);nq=new Set(v[2]);under(C(),v);S.lis=on?v:null;save();head();softR()}\nfunction under(c,v){if(v.length<5)return;c.outs.forEach((x,i)=>{if(v[1].length&&!v[1].includes(i))x.on=!!(v[3]>>i&1);const n=v[2].indexOf(i);if(n>=0&&v[4][n]!==undefined)x.peq.forEach((p,j)=>p.by=!!(v[4][n]>>j&1))})}")
pre=r(pre,"keep=()=>{S.lis=so.size||nq.size?[S.p,[...so],[...nq]]:null;","keep=()=>{S.lis=so.size||nq.size?lisV():null;")
i=pre.index("function got(w,by,qt){");j=pre.index("let eq=[],eT=0,needR=false,lsS='';")
pre=pre[:i]+"""function got(w,by,qt){const L=S.lis&&S.lis[0]===S.p?S.lis:null;if(L&&!so.size&&!nq.size){so=new Set(L[1]);nq=new Set(L[2]);if(!matches(eff(),w,by)){so.clear();nq.clear()}}
 let diff=false;if(!matches(eff(),w,by)){const c=decode(w,by,C());if(!c){if(qt||pl?.bg)return;gl=true;adopt();return render()}const old=C(),mine=so.size||nq.size,v=mine?lisV():L;S.cfg[S.p]=c;
  // A solo or a "no EQ" is in the DSP as mutes and bands off. If what was read fits one, put back what is underneath: this page
  // knows it, or the note from the page that started it says so. Otherwise those mutes are simply the preset
  if(v&&v.length>4&&(!v[1].length||c.outs.every((x,i)=>v[1].includes(i)||!x.on))&&v[2].every(i=>c.outs[i].peq.every(p=>p.by))){under(c,v);so=new Set(v[1]);nq=new Set(v[2])}else{so.clear();nq.clear()}
  diff=sig(C())!==sig(old);if(diff&&!qt){U.push([S.p,JSON.stringify(old)]);if(U.length>60)U.shift();R=[];last={}}}
 dev=frames(eff());if(gl){gl=false;if($('#dlg').open)$('#dlg').close()}if(!qt&&(so.size||nq.size))said();keep();base();save();if(!qt)toast(diff?'Read from the DSP. The copy kept here was different: Undo, on the Tune page, brings it back.':'Live. This is the tuning in the DSP.');
 if(!qt)render();else if(diff)softR()}
"""+pre[j:]

# ---- Two memories in the DSP, and what the pages share that is not in it ----
pre=r(pre,"function heard(){if(!nq.size)return C();const c=clone(C());nq.forEach(i=>c.outs[i].peq.forEach(p=>p.by=true));return c}",
 "function heard(){if(!nq.size)return C();const c=clone(C());nq.forEach(i=>c.outs[i].peq.forEach(p=>{p.g=0;delete p.raw;if(p.t==='APF')p.t='PK'}));return c}")
i=pre.index("let sq;function sync0(){");j=pre.index("\n",i)
pre=pre[:i]+"""// What plays is in the DSP's working memory, lost when it loses power; the preset is in its flash. Every write can go to one, the
// other or both (bits 20 and 40 of the first address byte; the bypass of a filter always goes to both). So a change is heard at
// once and is saved to the flash when things have stood still for S.hold seconds. Solo and "listen without EQ" never reach the flash.
let fla=null,cmT=0,ramB=null,uns=false,lisB=false,mS=[],mR=[],lsT=0;
const sameF=(a,b)=>!!a&&!!b&&a.length===b.length&&a.every((x,i)=>x===b[i]),sameM=(A,B)=>{if(!A||!B||A.size!==B.size)return false;for(const[k,u]of A)if(!sameF(u,B.get(k)))return false;return true};
const flg=(u,x)=>{const v=u.slice();v[2]=x;let s=0;for(let i=0;i<v.length-1;i++)s+=v[i];v[v.length-1]=s&255;return v},isB=k=>k.endsWith('b');
function pendF(m){if(!fla)return false;m=m||frames(C());for(const[k,u]of m)if(!isB(k)&&!sameF(fla.get(k),u))return true;return false}
function plan(own){clearTimeout(cmT);uns=live()&&!!dev&&pendF();if(uns)cmT=setTimeout(commit,Math.max(.2,S.hold)*1000+(own?0:800+1500*Math.random()));head()}
function commit(direct){clearTimeout(cmT);if(!live()||!dev||!fla)return;const m=frames(C());let n=0;
 for(const[k,u]of m){if(isB(k)||sameF(fla.get(k),u))continue;const f=flg(u,0xc0);if(direct===true)try{ws.send(f)}catch{}else tx(f,true);fla.set(k,u);n++}
 uns=false;if(n&&direct!==true)stamp();keep();head();if(S.tab==='setup')softR()}
for(const x of['pagehide','visibilitychange'])addEventListener(x,()=>{if((x==='pagehide'||document.hidden)&&live()&&dev&&fla){sync0();commit(true)}});
function note(k,v){if(live())try{ws.send(Uint8Array.from([253,...new TextEncoder().encode(JSON.stringify({k,v}))]))}catch{}}
// Names, speaker types, pairs, distances and the frequency of bands at 0 dB are not in the DSP: the bridge keeps them for every page
const metaOf=c=>({n:c.name,i:c.ins.map(s=>[s.name,s.dn,s.lh,s.ll]),o:c.outs.map(o=>[o.name,o.role,o.dist||0,o.lq,o.lx,o.peq.map(p=>!p.g&&p.t!=='APF'&&!p.raw?[p.t,p.f,p.q]:0)])});
function setMeta(c,v){c.name=v.n;v.i.forEach((x,k)=>{const s=c.ins[k];if(s)[s.name,s.dn,s.lh,s.ll]=x});v.o.forEach((x,k)=>{const o=c.outs[k];if(!o)return;[o.name,o.role,o.dist,o.lq,o.lx]=x;(x[5]||[]).forEach((z,j)=>{const b=o.peq[j];if(z&&b&&!b.g&&b.t!=='APF'&&!b.raw)[b.t,b.f,b.q]=z})})}
const pub=p=>{if(live()&&dev)note('m'+p,{t:S.cfg[p].mt||0,...metaOf(S.cfg[p])})};
function meta(){S.cfg.forEach((c,p)=>{const s=JSON.stringify(metaOf(c));if(mS[p]===undefined)mS[p]=s;else if(s!==mS[p]){mS[p]=s;c.mt=Date.now();pub(p)}})}
let sq;function sync0(){clearTimeout(sq);pend=false;meta();if(live()&&!dev)return;const n=frames(eff());if(!live()){dev=n;return}if(!fla)fla=new Map(dev);
 said();const m=frames(C());let big=0,w=0;for(const[k,u]of n)if(!sameF(dev.get(k),u))big++;const now=!(S.hold>0)||big>40;
 for(const[k,u]of n){const r=!sameF(dev.get(k),u),p=m.get(k);if(isB(k)){if(r){tx(u);fla.set(k,p);w++}continue}const f=now&&!sameF(fla.get(k),p);
  if(r&&f&&sameF(u,p)){tx(u);fla.set(k,p);w++}else{if(r)tx(flg(u,0xa0));if(f){tx(flg(p,0xc0));fla.set(k,p);w++}}}
 dev=n;if(w){const p=S.p;clearTimeout(stT);stT=setTimeout(()=>{if(live()&&dev&&p===S.p){stamp();keep()}},300)}plan(true);keep()}"""+pre[j:]
pre=r(pre,"keep=()=>{S.lis=so.size||nq.size?lisV():null;if(so.size||nq.size)S.ts[S.p]=0;","keep=()=>{S.lis=so.size||nq.size?lisV():null;if(uns||so.size||nq.size)S.ts[S.p]=0;")
i=pre.index("const lisV=()=>{");j=pre.index("\n",i);pre=pre[:i]+"const lisV=()=>[S.p,[...so].sort((x,y)=>x-y),[...nq].sort((x,y)=>x-y)];"+pre[j:]
i=pre.index("function said(){");j=pre.index("\n",i);pre=pre[:i]+"function said(){if(!live()||!dev)return;const v=lisV(),s=JSON.stringify(v);if(s===lsS)return;lsS=s;note('lis',v)}"+pre[j:]
i=pre.index("function noted(u){");j=pre.index("function under(");k=pre.index("\n",j)
pre=pre[:i]+"""function noted(u){let m;try{m=JSON.parse(new TextDecoder().decode(u))}catch{return}const v=m.v,k=m.k;if(!v)return;
 if(k==='set'){if(v.hold>=0&&v.hold<=600&&v.hold!==S.hold){S.hold=v.hold;save();if(dev)plan();softR()}return}
 if(/^m[0-3]$/.test(k)){const p=+k[1],c=S.cfg[p];if(!Array.isArray(v.o)||!Array.isArray(v.i))return;mR[p]=v.t||0;if((v.t||0)>=(c.mt||0)){setMeta(c,v);c.mt=v.t||0;mS[p]=JSON.stringify(metaOf(c));save();head();softR()}else pub(p);return}
 if(k!=='lis'||!Array.isArray(v)||!Array.isArray(v[1])||!Array.isArray(v[2]))return;lsS=JSON.stringify(v);
 if(v[0]!==S.p)return;const on=v[1].length||v[2].length;if(!dev){S.lis=on?v:null;lisB=true;return}so=new Set(v[1]);nq=new Set(v[2]);S.lis=on?v:null;save();head();softR();
 // The page that sent this puts it in the DSP, and its writes arrive here as copies. If they do not, this page does it
 clearTimeout(lsT);lsT=setTimeout(()=>{if(live()&&dev&&!pend)sync0()},500)}"""+pre[k:]
i=pre.index("function got(w,by,qt){");j=pre.index("let eq=[],eT=0,needR=false,lsS='';")
pre=pre[:i]+"""// w and by are what the flash holds for this preset
function got(w,by,qt){const old=C(),rb=!qt&&ramB&&ramB.p===S.p?ramB:null;ramB=null;let c=old,diff=false,mine=false;
 if(!matches(old,w,by)){c=decode(w,by,old);if(!c){if(qt||pl?.bg)return;gl=true;adopt();return render()}
  // The link dropped with changes not saved yet, and nobody touched the flash meanwhile: carry on from where this page was
  if(rb&&rb.u&&sameM(rb.fl,frames(c))){c=old;mine=true}else diff=sig(c)!==sig(old)}
 if(diff&&!qt){U.push([S.p,JSON.stringify(old)]);if(U.length>60)U.shift();R=[];last={}}S.cfg[S.p]=c;fla=mine?rb.fl:frames(c);
 if(!qt){const L=S.lis&&S.lis[0]===S.p?S.lis:null;so=new Set(L?L[1]:[]);nq=new Set(L?L[2]:[])}
 // The working memory cannot be read. It is taken to hold what the pages last put there; where that is in doubt, it is written again
 if(qt)dev=frames(eff());else if(mine){dev=frames(eff());for(const[k,u]of frames(C()))if(!isB(k)&&!sameF(fla.get(k),u))dev.set(k,fla.get(k))}else dev=rb?rb.f:lisB?frames(eff()):frames(C());
 if(gl){gl=false;if($('#dlg').open)$('#dlg').close()}
 if(qt){plan();keep()}else{sync0();said();for(let p=0;p<4;p++)if(mR[p]===undefined||(S.cfg[p].mt||0)>mR[p])pub(p)}
 base();save();if(!qt)toast(diff?'Read from the DSP. The copy kept here was different: Undo, on the Tune page, brings it back.':'Live. This is the tuning in the DSP.');
 if(!qt)render();else if(diff)softR()}
"""+pre[j:]
i=pre.index("function echoed(){");j=pre.index("function golive(){",i)
pre=pre[:i]+"""function echoed(){if(!eq.length||!dev||!fla)return void(eq=[]);if(pend||pl||q.some(isW)){clearTimeout(eT);eT=setTimeout(echoed,120);return}const E=eq,was=sig(C());eq=[];
 const put=(m,f)=>{const a=f[3]<<8|f[4];if(f[1]===0x19)m.by.set(a,f[2]>127);else{const o=f[1]===0x13?5:7,n=f[1]===0x13?f[0]-5:20;for(let i=0;i<n&&4*a+i<m.w.length;i++)m.w[4*a+i]=f[o+i]}};
 // What another page saved to the flash is the preset
 const F=E.filter(f=>f[1]===0x19||!(f[2]&0x20));if(F.length){const m=image(C());F.forEach(f=>put(m,f));if(!matches(C(),m.w,m.by)){const c=decode(m.w,m.by,C());if(c)S.cfg[S.p]=c}
  const M=frames(C());for(const f of F){const a=f[3]<<8|f[4];if(f[1]===0x19){const u=M.get(a+'b');u&&fla.set(a+'b',u)}else for(let k=0;k<(f[1]===0x13?(f[0]-5)/4:5);k+=f[1]===0x13?1:5){const u=M.get(a+k+'');u&&fla.set(a+k+'',u)}}}
 // What it put in the working memory is what plays: a change to the preset still to be saved, unless it is someone's solo or "no EQ"
 const W=E.filter(f=>f[1]===0x19||!(f[2]&0x40));if(W.length){const m=image(eff());W.forEach(f=>put(m,f));if(!matches(eff(),m.w,m.by)){const c=decode(m.w,m.by,C()),o=C();
  if(c){if(so.size)c.outs.forEach((x,i)=>{if(!so.has(i))x.on=o.outs[i].on});nq.forEach(i=>c.outs[i].peq=o.outs[i].peq);S.cfg[S.p]=c}}}
 dev=frames(eff());plan();keep();base();save();if(sig(C())!==was)softR()}
"""+pre[j:]
pre=r(pre,"ws.onopen=()=>{lsS='';","ws.onopen=()=>{lsS='';lisB=false;mR=[];fla=null;")
pre=r(pre,"const again=dev||dts.length||rt;ws=null;q=[];dev=frames(C());","const again=dev||dts.length||rt;if(dev&&fla)ramB={p:S.p,f:dev,fl:fla,u:pendF()};clearTimeout(cmT);uns=false;fla=null;ws=null;q=[];dev=frames(C());")
pre=r(pre,"const n=frames(C());for(const u of n.values())tx(u,true);dev=n;stamp();","const n=frames(C());for(const u of n.values())tx(u,true);dev=n;fla=new Map(n);uns=false;stamp();")
pre=r(pre,"{dev=frames(C());toast('Live: every change goes straight to the DSP.');render()}","{dev=frames(C());fla=new Map(dev);toast('Live: every change goes straight to the DSP.');render()}")
pre=r(pre,"sg:[0,0,0,0],host:''","sg:[0,0,0,0],hold:10,host:''")
post=r(post,"const go=()=>{if(so.size||nq.size){so.clear();nq.clear();if(live()&&dev)sync0()}S.p=i;U=[];R=[];pT=Date.now();dev=live()?null:frames(C());","const go=()=>{if(live()&&dev&&fla){sync0();commit()}so.clear();nq.clear();S.p=i;U=[];R=[];pT=Date.now();fla=null;dev=live()?null:frames(C());")
post=r(post,"tolink(){if(live()&&!dev)return gl?golive():0;","savenow(){commit();render()},tolink(){if(live()&&!dev)return gl?golive():0;if(live()&&uns)return commit();")
post=r(post,"if(t.id==='guard'){","if(t.id==='hold'){S.hold=clamp(Math.round(+t.value||0),0,600);note('set',{hold:S.hold});save();if(dev)plan(true);render()}if(t.id==='guard'){")
post=r(post,"S.vol=cur=Math.min(S.vol,S.cap);dev=frames(C());base();render();","S.vol=cur=Math.min(S.vol,S.cap);if(!(S.hold>=0))S.hold=10;{const F=fresh().cfg;S.cfg.forEach((c,i)=>{if(c.mt===undefined)c.mt=JSON.stringify(metaOf(c))===JSON.stringify(metaOf(F[i]))?0:1})}mS=S.cfg.map(c=>JSON.stringify(metaOf(c)));dev=frames(C());base();render();")
v=r(v,"st.textContent=live()?dev?'Live':gl?'Go live':'Reading':rt?'Reconnecting':'Simulation';","st.textContent=live()?dev?uns?'Live, not saved':'Live':gl?'Go live':'Reading':rt?'Reconnecting':'Simulation';")
v=r(v,"${sec('Limits',","${sec('Saving','A change is heard at once. It is written to the memory of the DSP when nothing has changed for this long, so that dragging a point does not write there dozens of times. With 0, every change is written at once, as the official plugin does. Until it is written, a change is lost if the DSP loses power.',`<div class=\"flds\">${nf2('hold','Save after',S.hold,'s')}</div><div class=\"row\" id=\"svr\" ${uns?'':'hidden'}><span class=\"note\">There are changes not saved yet.</span><button class=\"b\" data-a=\"savenow\">Save now</button></div>`)}\n${sec('Limits',")
v=r(v,"function head(){const v=cur;","function head(){const sv=$('#svr');if(sv)sv.hidden=!uns;const v=cur;")
# a speaker renamed to another kind of speaker changes type with it, as long as its type was still the one its old name gave
post=r(post,"if(!d.p)return;if(d.t==='string'||","if(!d.p)return;{const m=/^outs\\.(\\d+)\\.name$/.exec(d.p),o=m&&C().outs[m[1]],nv=m&&(t.value.trim()||o.name),nr=m?role(nv):'none';if(m&&nr!=='none'&&nr!==o.role&&role(o.name)===o.role){const go=()=>{change('ren',c=>{c.outs[m[1]].name=nv;c.outs[m[1]].role=nr});toast(`${nv} is now a ${ROLES[nr].toLowerCase()}. The type is next to the name and in Setup.`)},y=clone(C());y.outs[m[1]].role=nr;return risky(y)&&!risky(C())?ask('Tweeter unprotected',guardMsg(),'Change anyway',go):go()}}if(d.t==='string'||")
# ---- Dirac Live. Each preset of the DSP has its own Dirac filter, so everything here goes by preset, and by itself: nothing to press.
# In the DSP: a header (name, date: F000 and on, command 05) and the filters. 39 says where the FIR and the biquads of a channel are, 38 turns an
# address into a place in the flash, 3D reads it. All read only.
# Not in the DSP: what the microphone measured. It is in the Dirac Live project, on the computer. The test bench looks for the one of this session;
# otherwise it is opened by hand. The bridge keeps the averages and gives them to every page (notes d0 to d3).
pre=r(pre,"const C=()=>S.cfg[S.p],","let dses=[],dsN=[],dsB=[],dsQ=[],dfP=-1,dfE='',dfT='',dfZ=0,prT='',meaR=[],wt=null;const sKey=p=>dses[p]?dses[p].n+'|'+dses[p].t+'|'+dses[p].d:'',askS=()=>{dfE='';dfT='';dfZ=0;dsQ=[0,59].map(o=>0xf000|S.p<<8|o)};const C=()=>S.cfg[S.p],")
pre=r(pre,"comp:false,ts:[0,0,0,0]","comp:false,mea:[null,null,null,null],dfl:[null,null,null,null],mon:true,ts:[0,0,0,0]")
pre=r(pre,"const isW=u=>![5,8,0x14,0x31].includes(u[1])","const isW=u=>![5,8,0x14,0x31,0x38,0x39,0x3d].includes(u[1])")
pre=r(pre," if(u[1]===8)pulled(u);"," if(u[1]===5&&a>=0xf000&&a<0xf400&&u[0]>=63){const p=a>>8&3,o=a&255,B=dsB[p]??=new Uint8Array(118);if(o===0||o===59){B.set(u.subarray(4,63),o);if(o){dses[p]=dsess(B);dsN[p]=1;if(p===S.p&&S.tab==='dirac')softR()}}}\n if(wt?.m(u)){const w=wt;wt=null;w.r(u)}\n if(u[1]===8)pulled(u);")
pre=r(pre,"ws.onopen=()=>{lsS='';","ws.onopen=()=>{dses=[];dsN=[];dsB=[];dsQ=[];meaR=[];prT='';lsS='';")
pre=r(pre,"for(let p=0;p<4;p++)if(mR[p]===undefined||(S.cfg[p].mt||0)>mR[p])pub(p)}","for(let p=0;p<4;p++){if(mR[p]===undefined||(S.cfg[p].mt||0)>mR[p])pub(p);if(S.mea[p]&&!meaR[p])note('d'+p,S.mea[p])}askS()}")
pre=r(pre," if(/^m[0-3]$/.test(k)){"," if(/^d[0-3]$/.test(k)){const p=+k[1],o=S.mea[p];meaR[p]=true;if((v.t||0)<(o?.t||0))note(k,o);else if((v.t||0)>(o?.t||0)&&(v.c===undefined||okMea(v))){S.mea[p]=v;save();if(p===S.p)softR()}return}\n if(/^m[0-3]$/.test(k)){")
pre=r(pre,"function golive(){if($('#dlg').open)return;sendAll()}","""const useD=()=>[0,1,2,3,4,5,6,7].filter(d=>C().mx[d].some(x=>x.on));
// What is known of this preset. A filter can be exported again from the same measurement (another target, other limits), so a measurement of an
// earlier session stays, and the page says that the filter is newer
const meaP=()=>S.mea[S.p]?.c?S.mea[S.p]:null,oldM=()=>{const v=meaP(),k=sKey(S.p);return!!(v&&live()&&k&&v.k&&v.k!==k)},dflP=()=>{const F=S.dfl[S.p];return F&&(!dsN[S.p]||!live()||F.k===sKey(S.p))?F:null};
function setMeas(p,v){S.mea[p]={t:Date.now(),...v};S.mon=true;note('d'+p,S.mea[p]);save();softR()}
// Run while nothing else is waiting: first the filters, then the measurement
function autoD(){const p=S.p,k=sKey(p);if(!live()||!dev||pl||!dsN[p]||dfP>=0||dsQ.length)return;if(!dses[p]||dses[p].odd)return;
 const F=dflP(),D=useD(),w=k+p+D;if(dfT!==w&&!(F&&D.every(d=>F.k===k&&F.r.includes(d)))&&Date.now()>dfZ){dfT=w;return void dread()}
 if(prT!==k+p&&(!meaP()||oldM())&&location.protocol==='http:'&&location.host===S.host){prT=k+p;fetch('dirac?'+new URLSearchParams({n:dses[p].n,t:dses[p].t})).then(r=>r.ok?r.arrayBuffer().then(b=>[b,+r.headers.get('X-Saved')||0]):null).then(x=>{if(x&&sKey(p)===k)setMeas(p,{k,s:x[1],...dproj(x[0])});else if(S.tab==='dirac')softR()}).catch(()=>{})}}
async function rq(f,m){for(let k=0;k<4;k++){if(!live())break;const u=await new Promise(r=>{const w=wt={m,r};tx(f,true);setTimeout(()=>{if(wt===w){wt=null;r(null)}},900)});if(u)return u}throw Error('')}
async function dread(){const p=S.p,k=sKey(p),D=useD(),R={k,r:D,v:Array(8).fill(null),g:Array(8).fill(null),d:Array(8).fill(null)};let n=0,all=D.length*62;dfP=0;dfE='';if(S.tab==='dirac')softR();
 const at=a=>rq(fr(0x38,a>>8,a&255),u=>u[1]===0x38&&u[2]===a>>8&&u[3]===(a&255)).then(u=>u[4]<<16|u[5]<<8|u[6]);
 const get4=async(a,k)=>{const s=await at(a);if(k>1&&await at(a+k-1)!==s+4*(k-1))throw Error('The filter is not where this app expects it, so it is not shown.');const b=new Uint8Array(4*k);for(let o=0;o<4*k;o+=56){if(S.p!==p)throw Error('');const x=s+o,c=Math.min(56,4*k-o),u=await rq(fr(0x3d,x>>16&255,x>>8&255,x&255,c),u=>u[1]===0x3d&&(u[2]<<16|u[3]<<8|u[4])===x&&u.length>=5+c);b.set(u.subarray(5,5+c),o);const P=Math.min(99,Math.round(100*++n/all));if(P!==dfP){dfP=P;const e=$('#dpr');if(e)e.textContent=P+'%'}}return new DataView(b.buffer)};
 try{for(const d of D){const u=await rq(fr(0x39,d),u=>u[1]===0x39);if(u.length<10)throw Error('The filter cannot be read through the test bench: the helper of the official plugin cuts the answer short. It needs the ESP32.');
   const h=i=>u[i]<<8|u[i+1],nt=h(2),af=h(4),ni=h(6),ai=h(8);if(!nt||nt>4096||ni>64)throw Error('The DSP gave sizes that make no sense for the filter, so it is not shown.');
   const F=await get4(af,nt),fir=Array.from({length:nt},(_,i)=>F.getFloat32(4*i,true)),I=ni?await get4(ai,5*ni):null,iir=Array.from({length:ni},(_,i)=>[0,1,2,3,4].map(k=>I.getFloat32(20*i+4*k,true)));
   if([...fir,...iir.flat()].some(x=>!(Math.abs(x)<1e4)))throw Error('What the DSP gave does not look like a filter, so it is not shown.');
   R.v[d]=fir.some(x=>x)?dresp(fir,iir).map(x=>+x.toFixed(2)):null;const g=(await get4(1979+833*d,1)).getFloat32(0,true),t=(await get4(1982+833*d,1)).getInt32(0,true);if(Math.abs(g)<100&&t>=0&&t<48000){R.g[d]=+g.toFixed(2);R.d[d]=t}}
  // All of it is read for the preset in use: make sure the knob did not change it meanwhile
  const u=await rq(rd(0xffd8,1),u=>u[1]===5&&u[2]===0xff&&u[3]===0xd8);if((u[4]&3)!==p||S.p!==p)throw Error('');
  S.dfl[p]=R;save()}catch(x){dfE=x.message;if(!dfE){dfT='';dfZ=Date.now()+5000}}dfP=-1;if(S.tab==='dirac'||S.tab==='signal')softR()}
function golive(){if($('#dlg').open)return;sendAll()}""")
post=r(post,"let turn=0,tk=0;setInterval(()=>{if(!S)return;","let turn=0,tk=0;setInterval(()=>{if(!S)return;if(dsQ.length&&live()&&dev&&!pl&&!q.length&&okDsp())tx(rd(dsQ.shift(),59),true);else if(!q.length&&!pend)autoD();")
post=r(post,"savenow(){","nomea(){S.mea[S.p]={t:Date.now()};note('d'+S.p,S.mea[S.p]);save();render()},seed(d){S.tab='dirac';save();render();const e=$('#dc'+d.i);e?e.closest('section').scrollIntoView({block:'start'}):$('#view').scrollTop=0},savenow(){")
post=r(post,"if(t.id==='fx'&&t.files[0])","if(t.id==='fd'&&t.files[0]){const f=t.files[0],p=S.p;toast('Reading the project.');return f.arrayBuffer().then(b=>{setMeas(p,{k:sKey(p),s:f.lastModified||0,...dproj(b)});render();toast('')}).catch(x=>{render();toast(x.message)})}\n if(t.id==='fx'&&t.files[0])")
# measurements used to be one for all presets
post=r(post,"if(!(S.hold>=0))S.hold=10;","if(!(S.hold>=0))S.hold=10;if(!Array.isArray(S.mea)){const o=S.mea;S.mea=[null,null,null,null];if(o?.c)S.mea[S.p]=o}if(!Array.isArray(S.dfl))S.dfl=[null,null,null,null];")

# Changes still to be saved, and what takes out a solo, are told to the bridge as well, ready to send: it uses them when the last page goes
pre=r(pre,"function pendF(m){","let svS='[[],[]]';function toSave(){const f=[],n=[],x=(u,b)=>bytes(flg(u,b)).replace(/ /g,'');if(dev&&fla)for(const[k,u]of frames(C()))if(!isB(k)){if(uns&&!sameF(fla.get(k),u))f.push(x(u,0xc0));if((so.size||nq.size)&&!sameF(dev.get(k),u))n.push(x(u,0xa0))}const s=JSON.stringify([f,n]);if(s!==svS){svS=s;note('sav',{p:S.p,f,u:n})}}\nfunction pendF(m){")
pre=r(pre,"if(uns)cmT=setTimeout(commit,Math.max(.2,S.hold)*1000+(own?0:800+1500*Math.random()));head()}","if(uns)cmT=setTimeout(commit,Math.max(.2,S.hold)*1000+(own?0:800+1500*Math.random()));if(own)toSave();head()}")
pre=r(pre," uns=false;if(n&&direct!==true)stamp();keep();"," uns=false;if(n)toSave();if(n&&direct!==true)stamp();keep();")

# Online access: set in Setup, kept by the bridge
pre=r(pre,"u[0]===253?noted(u.subarray(1)):rx(u)}","u[0]===253?noted(u.subarray(1)):u[0]===251?tunned(u.subarray(1)):rx(u)}")
pre=r(pre,"ws.onclose=()=>{pl=null;gl=false;","ws.onclose=()=>{pl=null;gl=false;tn=null;tnO=false;")
post=r(post,"const A={","const A={tun(d){if(!d.v){tnO=false;if(tn?.on)tunTx({on:false});return render()}if(tn?.on)return;if(tn?.set&&tn.host)return tunTx({on:true});tnO=true;render();$('#tu')?.focus()},")
ui=pre+v+open('online.js').read()+post+open('tips.js').read()
import base64
FF=''
for fam,d,ws in(('Barlow','barlow',(400,500,600)),('Barlow Semi Condensed','barlow-semi-condensed',(600,))):
  for w in ws:
    fn='fonts/%s-latin-%d-normal.woff2'%(d,w)
    FF+='@font-face{font-family:"%s";font-weight:%d;font-display:swap;src:url(data:font/woff2;base64,%s) format("woff2")}\n'%(fam,w,base64.b64encode(open(fn,'rb').read()).decode())
css=open('style.css').read();a=css.index(':root{');b=css.index('}',a);D=css[a+6:b].replace('color-scheme:light dark;','');lt=[];dk=[]
for m in re.finditer(r'(--[\w-]+):(light-dark\(([^,]+),([^)]+)\)|[^;]+)',D):
  if m[3]:lt.append(m[1]+':'+m[3]);dk.append(m[1]+':'+m[4])
  else:dk.append(m[1]+':'+m[2])
css=FF+':root{color-scheme:dark;'+';'.join(dk)+'}\n@media(prefers-color-scheme:light){:root:not([data-theme=dark]){color-scheme:light;'+';'.join(lt)+'}}\n:root[data-theme=light]{color-scheme:light;'+';'.join(lt)+'}'+css[b+1:];assert 'light-dark' not in css
body='''<div id="app"><header><button id="st" data-a="tolink" aria-label="Connection"></button><select id="ps" aria-label="Preset"></select><button id="lst" data-a="clr" aria-label="Stop solo and listening without EQ" hidden></button><i class="fx"></i>
<button class="ic" data-a="undo" id="bu" aria-label="Undo"><svg viewBox="0 0 24 24"><path d="M9 7L4 12l5 5M4 12h11a5 5 0 0 1 0 10"/></svg></button><button class="ic" data-a="redo" id="br" aria-label="Redo"><svg viewBox="0 0 24 24"><path d="M15 7l5 5-5 5M20 12H9a5 5 0 0 0 0 10"/></svg></button>
<div class="hvol"><button data-a="vol" data-d="-1" aria-label="Volume down">−</button><span id="hv"></span><button data-a="vol" data-d="1" aria-label="Volume up">+</button></div><button class="b red" data-a="mute" id="hm" aria-pressed="false">Mute</button></header>
<nav id="nav" aria-label="Screens"></nav><main id="view"></main></div>
<div id="toast" role="status"></div><div id="tip" role="tooltip" hidden></div><dialog id="dlg"><h2 id="dt"></h2><p id="dp"></p><div class="row"><button class="b danger" id="dy"></button><button class="b" id="dn">Cancel</button></div></dialog>
'''
h=open('head.html').read()
h=re.sub(r'<link rel="preconnect".*','',h)
h=re.sub(r'<meta name="claude:search" content="[^"]*">','<meta name="claude:search" content="Web app to control a C-DSP 8x12 DL car audio processor. A top view of a car shows every speaker; tap one to change its crossover, 10-band EQ, level and delay by dragging points on a single graph. Also has volume, presets, Dirac, a wiring view for routing, and setup. Made for a car touchscreen and a phone. Also known as a miniDSP controller or DSP equalizer.">',h)
out=h+'<style>\n'+css+'</style></head><body>\n'+body+'<script>\n'+open('core.js').read()+'</script>\n<script>{\n'+ui+'}</script>\n</body></html>\n'
open('../index.html','w').write(out);a="let drt=0;";assert out.count(a)==1
open('../tests/test.html','w').write(out.replace(a,"window.__t=x=>eval(x);"+a))
