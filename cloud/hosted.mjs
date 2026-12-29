// Private Stage A. Each account can choose one colour per game.
import relay from './worker.mjs'
import {parts} from './parts.mjs'
import page from './page.mjs'
import {lobby,roster} from './rooms.mjs'
const json=(body,status=200)=>Response.json(body,{status,headers:{'Cache-Control':'no-store'}})
const digest=async s=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s))),v=>v.toString(16).padStart(2,'0')).join('')
async function serve(req,env){
  const url=new URL(req.url),db=env.DB
  if(url.pathname==='/' && req.method==='GET')return new Response(page,{headers:{
    'Content-Type':'text/html;charset=utf-8','Cache-Control':'no-store','Referrer-Policy':'no-referrer',
    'X-Content-Type-Options':'nosniff',
    'Content-Security-Policy':"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
  }})
  const key=req.headers.get('Authorization')?.match(/^Bearer ([a-f0-9]{64})$/)?.[1]
  if(!key)return json({error:'Account key required'},401)
  if(req.method==='POST' && req.headers.get('Origin')!==url.origin)return json({error:'Invalid origin'},403)
  const who=await db.prepare('SELECT player FROM identities WHERE token_hash=? AND expires>unixepoch()').bind(await digest(key)).first()
  if(!who)return json({error:'Invalid or expired account key'},403)
  const linux=url.pathname.match(/^\/linux-setup\/(manifest|source|[0-9]{1,2})$/)
  if(linux && req.method==='GET'){
    if(!env.ASSETS)return json({error:'Linux download unavailable.'},503)
    const name=linux[1]==='source'?'source.zip':linux[1]==='manifest'?'manifest.json':'part-'+linux[1]+'.bin'
    const asset=await env.ASSETS.fetch(new URL('/linux-'+name,url.origin).href)
    if(asset.status!==200)return json({error:'Linux download unavailable.'},503)
    if(linux[1]==='source')return new Response(asset.body,{headers:{
      'Content-Type':'application/zip','Content-Disposition':'attachment; filename="Heroes-Async-Linux-Source.zip"',
      'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'}})
    return new Response(asset.body,{headers:{'Content-Type':linux[1]==='manifest'?'application/json':'application/octet-stream','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'}})
  }
  const part=url.pathname.match(/^\/windows-setup\/(manifest|source|[0-9]{1,2})$/)
  if(part && req.method==='GET'){
    if(!env.ASSETS)return json({error:'Windows setup is not available yet.'},503)
    const filename=part[1]==='source'?'engine-source.zip':part[1]==='manifest'?'manifest.json':'part-'+part[1]+'.bin'
    const asset=await env.ASSETS.fetch(new URL('/'+filename,url.origin).href)
    if(asset.status!==200)return json({error:'Windows setup is temporarily unavailable.'},503)
    if(part[1]==='source')return new Response(asset.body,{headers:{
      'Content-Type':'application/zip','Content-Disposition':'attachment; filename="Heroes-Async-Engine-Source.zip"',
      'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'}})
    return new Response(asset.body,{headers:{'Content-Type':filename.endsWith('.json')?'application/json':'application/octet-stream',
      'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'}})
  }
  if(['/games','/invite','/join'].includes(url.pathname))return lobby(req,db,who.player,url.pathname,env.webLobby===true)
  return relay.fetch(req,{DB:db,SAVES:parts(db),roster})
}
export default {async fetch(req,env){
  try{return await serve(req,env)}catch{return json({error:'Lobby unavailable. Keep your file and retry.'},503)}
}}
