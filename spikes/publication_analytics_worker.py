# SPDX-FileCopyrightText: 2026 Antonín Mička
# SPDX-License-Identifier: MPL-2.0
"""Anonymous aggregate collector; no visitor identity crosses the browser boundary."""
import json

CLIENT = r'''(()=>{
if(window.__fpwVisitCollector)return;window.__fpwVisitCollector=true;
let busy=false;
const day=()=>{const p=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Prague',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date()).map(x=>[x.type,x.value]));return p.year+'-'+p.month+'-'+p.day;};
async function record(){
 if(busy||navigator.doNotTrack==='1')return;
 const prefix='fpw-visits:'+day()+':',site=prefix+'site',page=prefix+location.pathname;
 let visit=true,view=true;try{visit=!sessionStorage.getItem(site);view=!sessionStorage.getItem(page);}catch(_){}
 if(!visit&&!view)return;busy=true;
 try{const response=await fetch('/_analytics/visit',{method:'POST',credentials:'omit',cache:'no-store',keepalive:true,headers:{'Content-Type':'application/json'},body:JSON.stringify({path:location.pathname,visit,page:view}),signal:AbortSignal.timeout(5000)});
  if(response.status===204)try{if(visit)sessionStorage.setItem(site,'1');if(view)sessionStorage.setItem(page,'1');}catch(_){}
 }catch(_){}finally{busy=false;}
}
record();window.addEventListener('pageshow',record);document.addEventListener('visibilitychange',()=>{if(!document.hidden)record();});
})();'''

WORKER = r'''
function visitConfig(env,host){
 try{const c=JSON.parse(env.FPW_VISITS_CONFIG||'null');return c&&c.version===1&&/^[0-9a-f-]{36}:[0-9a-f-]{36}$/.test(c.scope)&&Array.isArray(c.hosts)&&c.hosts.includes(host)?c:null;}catch(_){return null;}
}
function visitResponse(status){return new Response(null,{status,headers:{'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'}});}
async function visitEndpoint(request,env,host,config){
 const url=new URL(request.url);if(!url.pathname.startsWith('/_analytics/'))return null;
 if(!config)return visitResponse(404);
 if(url.pathname==='/_analytics/client.js'&&request.method==='GET')return new Response(__CLIENT__,{headers:{'Content-Type':'application/javascript; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'}});
 if(url.pathname!=='/_analytics/visit')return visitResponse(404);
 if(request.method!=='POST')return visitResponse(405);
 if(request.headers.get('Origin')&&request.headers.get('Origin')!==url.origin)return visitResponse(403);
 if(!env.FPW_VISITS_DB)return visitResponse(503);
 if(!(request.headers.get('Content-Type')||'').startsWith('application/json'))return visitResponse(415);
 try{
  if(env.PUBLIC_API_RATE_LIMITER&&!(await env.PUBLIC_API_RATE_LIMITER.limit({key:'visit:'+ (request.headers.get('CF-Connecting-IP')||'unknown')})).success)return visitResponse(429);
  const reader=request.body?.getReader();if(!reader)return visitResponse(400);
  let size=0,chunks=[];for(;;){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>1024){await reader.cancel();return visitResponse(413);}chunks.push(value);}
  const bytes=new Uint8Array(size);let offset=0;for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.length;}
  const value=JSON.parse(new TextDecoder().decode(bytes));
  if(!value||Object.keys(value).sort().join(',')!=='page,path,visit'||typeof value.path!=='string'||value.path.length>512||!/^\/[A-Za-z0-9/_.~-]*$/.test(value.path)||value.path.includes('..')||value.path.startsWith('/_')||typeof value.visit!=='boolean'||typeof value.page!=='boolean'||!value.visit&&!value.page)return visitResponse(400);
  const path=value.path==='/index.html'?'/':value.path;
  const assetUrl=new URL('/'+host+(path==='/'?'/index.html':path),url.origin);
  const asset=await env.ASSETS.fetch(new Request(assetUrl));
  if(asset.status!==200||!(asset.headers.get('Content-Type')||'').toLowerCase().startsWith('text/html'))return visitResponse(400);
  if(asset.body)await asset.body.cancel();
  const p=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Prague',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date()).map(x=>[x.type,x.value]));const day=p.year+'-'+p.month+'-'+p.day;
  const sql='INSERT INTO fpw_publication_visits(scope,hostname,day,path,visits,pageviews) VALUES(?,?,?,?,?,?) ON CONFLICT(scope,hostname,day,path) DO UPDATE SET visits=visits+excluded.visits,pageviews=pageviews+excluded.pageviews';
  const statements=[];if(value.visit)statements.push(env.FPW_VISITS_DB.prepare(sql).bind(config.scope,host,day,'',1,0));
  if(value.page)statements.push(env.FPW_VISITS_DB.prepare(sql).bind(config.scope,host,day,path,0,1));
  const results=await env.FPW_VISITS_DB.batch(statements);if(!results.every(r=>r.success))return visitResponse(503);
  return visitResponse(204);
 }catch(_){return visitResponse(503);}
}
'''.replace('__CLIENT__', json.dumps(CLIENT))
