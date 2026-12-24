const {K}=require('./dec.js');
let R=777;const rn=()=>(R=Math.imul(R,1103515245)+12345>>>0)/2**32,pick=a=>a[Math.floor(rn()*a.length)],T=Object.keys(K.XT);
const rf=()=>pick([()=>pick(K.F3),()=>Math.round(20*2**(rn()*10)),()=>Math.round(200*2**(rn()*6))/10])();
let n=0,exact=0,approx=0,raw=0,same=0;const ex=[];
for(let i=0;i<40000;i++){const t=pick(['PK','PK','SL','SH','APF']),p={t,f:rf(),q:pick([.5,.7,.707,1,1.41,2,3,4.3,5,8,10,+(rn()*10+.1).toFixed(2)]),g:t==='APF'?0:+((rn()*30-18).toFixed(1))||1};
 const k=K.peq(p).map(Math.fround),d=K.unpeq(k,null);n++;const o=d.raw?99:K.off(K.peq(d),k);if(d.raw)raw++;else if(o===0)exact++;else approx++;if(!d.raw&&d.t===p.t&&d.f===p.f&&d.q===p.q&&d.g===p.g)same++;
 else if(ex.length<14&&(d.raw||o>0||rn()<.02))ex.push(JSON.stringify(p)+' -> '+JSON.stringify({...d,raw:d.raw&&1})+' off '+o)}
console.log('PEQ',n,'exact coefficients',exact,'within 8 steps',approx,'raw',raw,'| same settings',same);ex.forEach(x=>console.log('  ',x));
n=exact=approx=raw=same=0;const ex2=[];
for(let i=0;i<40000;i++){const hp=rn()<.5,slots=pick([2,4]),t=pick(T.filter(t=>K.xo({t,f:100},hp,0).length<=slots)),p={t,f:rf()},Kk=K.xo(p,hp,slots).map(b=>b.map(Math.fround)),d=K.unxo(Kk,hp,null);n++;
 const o=d.raw?99:K.off(K.xo(d,hp,slots).flat(),Kk.flat());if(d.raw)raw++;else if(o===0)exact++;else approx++;if(!d.raw&&d.t===p.t&&d.f===p.f)same++;else if(ex2.length<10)ex2.push(JSON.stringify(p)+(hp?' HP':' LP')+slots+' -> '+JSON.stringify({...d,raw:d.raw&&1})+' off '+o)}
console.log('XO ',n,'exact coefficients',exact,'within 8 steps',approx,'raw',raw,'| same settings',same);ex2.forEach(x=>console.log('  ',x));
