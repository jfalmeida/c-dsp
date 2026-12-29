// Decoder check: node tests/dec.js. About 30 s. It also reads two files saved by the official plugin, if they are beside dsp_lab.py: factory.xml (untouched configuration) and tune.xml (any tuning)
const fs=require('fs');
const K=new Function(fs.readFileSync(__dirname+'/../src/core.js','utf8')+fs.readFileSync(__dirname+'/examples.js','utf8')+';return{oldTune,newBase,factory,blank,fromXML,image,decode,matches,frames,params,peq,xo,pk,fx,XT,PT,F3,unpeq,unxo,off}')();
const hexf=c=>[...K.frames(c)].map(([k,u])=>k+':'+Buffer.from(u).toString('hex')).join('|');
function score(c,d){let raw=0,par=0,tot=0;const F=(p,q,pe)=>{tot++;if(p.raw&&!q.raw)raw++;if(p.t===q.t&&p.f===q.f&&(!pe||p.g===q.g&&(p.q===q.q||!q.g&&q.t!=='APF')))par++};
 d.outs.forEach((o,i)=>{o.peq.forEach((p,j)=>F(p,c.outs[i].peq[j],1));F(o.hp,c.outs[i].hp);F(o.lp,c.outs[i].lp)});d.ins.forEach((o,i)=>{F(o.hp,c.ins[i].hp);F(o.lp,c.ins[i].lp)});return{tot,par,raw}}
const cs={oldTune:K.oldTune(),newBase:K.newBase(),factory:K.factory()};
for(const[n,f]of[['userxml','tune.xml'],['defxml','factory.xml']]){const p=__dirname+'/../'+f;if(fs.existsSync(p))cs[n]=K.fromXML(fs.readFileSync(p,'utf8'));else console.log('not checked, there is no',f)}
for(const[n,c]of Object.entries(cs)){const m=K.image(c);for(const[hn,h]of[['blank',K.blank()],['self',c],['other',n==='newBase'?K.oldTune():K.newBase()]]){const t=Date.now(),d=K.decode(m.w,m.by,h),s=d&&score(c,d);
  console.log(n.padEnd(8),'hint',hn.padEnd(6),'frames identical:',d&&hexf(d)===hexf(c),'| filters',s.tot,'same settings',s.par,'raw',s.raw,'|',Date.now()-t,'ms','matches',d&&K.matches(d,m.w,m.by))}}
// random tunings with round values, the kind people type
let R=12345;const rn=()=>(R=Math.imul(R,1103515245)+12345>>>0)/2**32,pick=a=>a[Math.floor(rn()*a.length)],T=Object.keys(K.XT);
let all=0,ok=0,ident=0,rawN=0,tot=0,par=0,ms=0;const badEx=[];
for(let n=0;n<300;n++){const c=K.blank();const rf=()=>pick([()=>pick(K.F3),()=>Math.round(20*2**(rn()*10)),()=>Math.round(200*2**(rn()*6))/10])();
  c.outs.forEach(o=>{o.on=rn()<.8;o.gain=Math.round(rn()*-300)/10;o.delay=Math.floor(rn()*700);o.inv=rn()<.3;o.hp=K.fx(rf(),pick(T),rn()<.3);o.lp=K.fx(rf(),pick(T),rn()<.3);
   o.peq=o.peq.map(()=>rn()<.45?K.pk():K.pk(rf(),Math.round((rn()*30-18)*10)/10,pick([.5,.7,.707,1,1.41,2,3,4.3,5,8,10,Math.round(rn()*1000)/100+.1]),pick(['PK','PK','PK','SL','SH','APF']),rn()<.2))});
  c.ins.forEach(s=>{s.hp=K.fx(rf(),pick(T.filter(t=>K.xo({t,f:100},true,0).length<=2)),rn()<.5);s.lp=K.fx(rf(),pick(T.filter(t=>K.xo({t,f:100},true,0).length<=2)),rn()<.5);s.gain=Math.round(rn()*-120)/10});
  const m=K.image(c),t=Date.now(),d=K.decode(m.w,m.by,K.blank());ms+=Date.now()-t;all++;if(!d)continue;ok++;const id=hexf(d)===hexf(c);if(id)ident++;const s=score(c,d);tot+=s.tot;par+=s.par;rawN+=s.raw;
  if(badEx.length<8)d.outs.forEach((o,i)=>{o.peq.forEach((p,j)=>{const q=c.outs[i].peq[j];if(p.raw||(q.g||q.t==='APF')&&(p.f!==q.f||p.g!==q.g||p.q!==q.q||p.t!==q.t))badEx.push([JSON.stringify(q),JSON.stringify({...p,raw:p.raw&&1})])});for(const k of['hp','lp']){const q=c.outs[i][k],p=o[k];if(p.raw||p.t!==q.t||p.f!==q.f)badEx.push([k,JSON.stringify(q),JSON.stringify({...p,raw:p.raw&&1})])}})}
console.log('random',all,'decoded',ok,'frames byte-identical',ident,'| filters',tot,'same settings',par,'raw',rawN,'| avg',(ms/all).toFixed(1),'ms');badEx.slice(0,8).forEach(x=>console.log('  ',x.join('  ->  ')));
// garbage must be refused
console.log('erased flash refused:',K.decode(new Uint8Array(7904).fill(255),new Map(),K.blank())===null,'zeros refused:',K.decode(new Uint8Array(7904),new Map(),K.blank())===null)
// one filter at a time, thousands of them
R=777;const rf=()=>pick([()=>pick(K.F3),()=>Math.round(20*2**(rn()*10)),()=>Math.round(200*2**(rn()*6))/10])();
let n=0,exact=0,approx=0,raw=0,same=0;const ex=[];
for(let i=0;i<40000;i++){const t=pick(['PK','PK','SL','SH','APF']),p={t,f:rf(),q:pick([.5,.7,.707,1,1.41,2,3,4.3,5,8,10,+(rn()*10+.1).toFixed(2)]),g:t==='APF'?0:+((rn()*30-18).toFixed(1))||1};
 const k=K.peq(p).map(Math.fround),d=K.unpeq(k,null);n++;const o=d.raw?99:K.off(K.peq(d),k);if(d.raw)raw++;else if(o===0)exact++;else approx++;if(!d.raw&&d.t===p.t&&d.f===p.f&&d.q===p.q&&d.g===p.g)same++;
 else if(ex.length<14&&(d.raw||o>0||rn()<.02))ex.push(JSON.stringify(p)+' -> '+JSON.stringify({...d,raw:d.raw&&1})+' off '+o)}
console.log('PEQ',n,'exact coefficients',exact,'within 8 steps',approx,'raw',raw,'| same settings',same);ex.forEach(x=>console.log('  ',x));
n=exact=approx=raw=same=0;const ex2=[];
for(let i=0;i<40000;i++){const hp=rn()<.5,slots=pick([2,4]),t=pick(T.filter(t=>K.xo({t,f:100},hp,0).length<=slots)),p={t,f:rf()},Kk=K.xo(p,hp,slots).map(b=>b.map(Math.fround)),d=K.unxo(Kk,hp,null);n++;
 const o=d.raw?99:K.off(K.xo(d,hp,slots).flat(),Kk.flat());if(d.raw)raw++;else if(o===0)exact++;else approx++;if(!d.raw&&d.t===p.t&&d.f===p.f)same++;else if(ex2.length<10)ex2.push(JSON.stringify(p)+(hp?' HP':' LP')+slots+' -> '+JSON.stringify({...d,raw:d.raw&&1})+' off '+o)}
console.log('XO ',n,'exact coefficients',exact,'within 8 steps',approx,'raw',raw,'| same settings',same);ex2.forEach(x=>console.log('  ',x));
