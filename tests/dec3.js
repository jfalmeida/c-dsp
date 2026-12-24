const {K}=require('./dec.js');
let R=12345;const rn=()=>(R=Math.imul(R,1103515245)+12345>>>0)/2**32,pick=a=>a[Math.floor(rn()*a.length)],T=Object.keys(K.XT);let shown=0;
for(let n=0;n<300;n++){const c=K.blank();const rf=()=>pick([()=>pick(K.F3),()=>Math.round(20*2**(rn()*10)),()=>Math.round(200*2**(rn()*6))/10])();
 c.outs.forEach(o=>{o.on=rn()<.8;o.gain=Math.round(rn()*-300)/10;o.delay=Math.floor(rn()*700);o.inv=rn()<.3;o.hp=K.fx(rf(),pick(T),rn()<.3);o.lp=K.fx(rf(),pick(T),rn()<.3);
  o.peq=o.peq.map(()=>rn()<.45?K.pk():K.pk(rf(),Math.round((rn()*30-18)*10)/10,pick([.5,.7,.707,1,1.41,2,3,4.3,5,8,10,Math.round(rn()*1000)/100+.1]),pick(['PK','PK','PK','SL','SH','APF']),rn()<.2))});
 c.ins.forEach(s=>{s.hp=K.fx(rf(),pick(T.filter(t=>K.xo({t,f:100},true,0).length<=2)),rn()<.5);s.lp=K.fx(rf(),pick(T.filter(t=>K.xo({t,f:100},true,0).length<=2)),rn()<.5);s.gain=Math.round(rn()*-120)/10});
 const m=K.image(c),d=K.decode(m.w,m.by,K.blank()),A=K.frames(c),B=K.frames(d);
 for(const[k,u]of A){const v=B.get(k);if(Buffer.from(u).toString('hex')!==Buffer.from(v).toString('hex')&&shown++<6){const a=parseInt(k),P=K.params(c).filter(p=>p.a<=a&&a<p.a+(p.k==='b'?5*p.v.length:1))[0];console.log(k,P.n,JSON.stringify(P.x||P.v),Buffer.from(u).toString('hex'),Buffer.from(v).toString('hex'))}}}
