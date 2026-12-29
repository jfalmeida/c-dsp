// frames an outside program (the plugin) would send to change a few things in the ODR tuning
const fs=require('fs'),K=new Function(fs.readFileSync(__dirname+'/../src/core.js','utf8')+fs.readFileSync(__dirname+'/examples.js','utf8')+';return{oldTune,frames,pk,fx}')();
const a=K.oldTune(),b=K.oldTune();b.outs[0].gain=-7.5;b.outs[2].peq[3]=K.pk(2500,-4.5,2.2);b.outs[0].hp=K.fx(3150,'LR_4',false);b.outs[4].lp.by=true;b.outs[5].peq[9]=K.pk(63,6,.7,'SL');b.outs[9].delay=123;b.outs[3].peq[0]=K.pk(4000,3,1,'SH',true);
const A=K.frames(a),B=K.frames(b),out=[];for(const[k,u]of B)if(Buffer.from(u).toString('hex')!==Buffer.from(A.get(k)).toString('hex'))out.push(Buffer.from(u).toString('hex'));console.log(JSON.stringify(out))
