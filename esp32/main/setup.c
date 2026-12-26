/* The page of the ESP32's own network: one form, no pictures, for a phone */
const char setup_html[] =
"<!DOCTYPE html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>DSP control</title><style>"
":root{color-scheme:light dark}body{font:17px/1.45 system-ui,sans-serif;max-width:26em;margin:0 auto;padding:24px 18px}h1{font-size:1.5em;margin:0 0 .3em}"
"label{display:block;margin:18px 0 4px;font-weight:600}input,select,button{font:inherit;width:100%;box-sizing:border-box;padding:12px;border-radius:8px;border:1px solid #888}"
"button{margin-top:26px;background:#111;color:#fff;border:0;font-weight:600}@media(prefers-color-scheme:dark){button{background:#eee;color:#111}}small{display:block;opacity:.75;margin-top:4px}"
"details{margin-top:24px}#m{min-height:3em;margin-top:18px}</style>"
"<h1>DSP control</h1>Choose the network the car uses, such as the hotspot of your phone."
"<form id=f><label for=n>Network</label><select id=n><option value=''>Looking for networks</select><input id=s placeholder='Name of the network' maxlength=32 autocapitalize=off autocomplete=off hidden style='margin-top:8px'>"
"<label for=p>Password of the network</label><input id=p type=password maxlength=63 autocapitalize=off autocomplete=off>"
"<details><summary>Online access (optional)</summary><small>The browser of a Tesla needs it, because it refuses local addresses.</small><label for=h>Address of the server</label><input id=h placeholder='c-dsp.your-name.workers.dev' autocapitalize=off autocomplete=off inputmode=url>"
"<label for=w>Password for the online access</label><input id=w type=password autocapitalize=off autocomplete=off><small>At least 10 characters. If the server is already in use, the same as before.</small></details>"
"<button>Connect</button></form><p id=m role=status></p>"
"<small>This network has no password, so do this at home and not in a busy place. It goes away as soon as a network is chosen.</small>"
"<script>const $=i=>document.getElementById(i),O=(v,t)=>{const o=document.createElement('option');o.value=v;o.textContent=t;$('n').append(o)};"
"const scan=()=>fetch('/scan').then(r=>r.json()).then(L=>{if(!L.length)return setTimeout(scan,2000);$('n').textContent='';L.forEach(x=>O(x,x));O('','Another one')}).catch(()=>setTimeout(scan,2000));scan();"
"$('n').onchange=()=>$('s').hidden=!!$('n').value;"
"$('f').onsubmit=async e=>{e.preventDefault();$('m').textContent='Saving.';const r=await fetch('/wifi',{method:'POST',body:JSON.stringify({ssid:$('n').value||$('s').value,pass:$('p').value,host:$('h').value.trim(),pw:$('w').value.trim().normalize('NFC')})}).catch(()=>null);"
"const t=r?await r.text():'No answer. Try again.';$('m').textContent=t==='ok'?'Saved. The device now joins that network, and this one goes away. If it cannot join, this network comes back in about a minute.':t}</script></html>";
