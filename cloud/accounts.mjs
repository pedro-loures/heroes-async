// Hosted accounts. The native client keeps its bearer API. Web sessions use an
// origin-bound, HttpOnly cookie so the password and token stay out of links.
import {chat} from './chat.mjs'
import hosted from './hosted.mjs'
import {Buffer} from 'node:buffer'
import {randomBytes,createHash,scryptSync,timingSafeEqual} from 'node:crypto'
const hash=v=>createHash('sha256').update(v).digest('hex')
const reply=(body,status=200)=>Response.json(body,{status,headers:{'Cache-Control':'no-store'}})
const failure=(message,status=400)=>reply({error:message},status)
async function limit(db,name,max){
  const row=await db.prepare(`INSERT INTO account_limits VALUES(?,unixepoch()+600,1)
    ON CONFLICT(bucket) DO UPDATE SET attempts=CASE WHEN expires<=unixepoch() THEN 1 ELSE attempts+1 END,
    expires=CASE WHEN expires<=unixepoch() THEN unixepoch()+600 ELSE expires END RETURNING attempts`)
    .bind(hash(name)).first()
  return row.attempts>max
}
async function authenticate(req,db,path,allowSignup){
  if(req.method!=='POST'||req.headers.get('Origin')!==new URL(req.url).origin)return failure('Request refused.',403)
  if(path==='/account/logout'){
    const key=req.headers.get('Authorization')?.match(/^Bearer ([0-9a-f]{64})$/)?.[1]
    if(!key)return failure('Sign in first.',401)
    await db.prepare('DELETE FROM identities WHERE token_hash=? AND player IN (SELECT player FROM accounts)').bind(hash(key)).run()
    return reply({ok:true})
  }
  if(!['/account/register','/account/login'].includes(path))return failure('Unknown action.',404)
  if(!req.headers.get('Content-Type')?.startsWith('application/json') ||
     !(Number(req.headers.get('Content-Length'))<=4096))return failure('Invalid form.')
  const ip=req.headers.get('CF-Connecting-IP')||'local'
  if(await limit(db,'ip:'+ip,60))return failure('Please wait ten minutes and try again.',429)
  const data=await req.json().catch(()=>null)
  const email=typeof data?.email==='string'?data.email.trim().toLowerCase():''
  if(email.length>254||!/^\S+@[^\s@]+\.[^\s@]+$/.test(email)||email.split('@').length!==2)return failure('Enter a valid email address.')
  const password=data.password
  if(typeof password!=='string'||[...password].length>256||[...password].length<8)return failure('Use a password of 8 to 256 characters.')
  if(await limit(db,'login:'+ip+':'+email,12))return failure('Please wait ten minutes and try again.',429)
  const register=path==='/account/register'
  if(register && !allowSignup)return failure('Registration is closed.',403)
  const row=await db.prepare('SELECT player,salt,verifier FROM accounts WHERE email=?').bind(email).first()
  const salt=row?.salt||randomBytes(16).toString('hex')
  const verifier=scryptSync(password,Buffer.from(salt,'hex'),32,{N:32768,r:8,p:3,maxmem:67108864})
  const player=row?.player||'user-'+crypto.randomUUID()
  if(register){
    if(row)return failure('Cannot create this account. Try signing in.',409)
    const insert=await db.prepare('INSERT OR IGNORE INTO accounts VALUES(?,?,?,?)').bind(player,email,salt,verifier.toString('hex')).run()
    if(!insert.meta.changes)return failure('Cannot create this account. Try signing in.',409)
  }else if(!row||!timingSafeEqual(verifier,Buffer.from(row.verifier,'hex'))){
    return failure('Check your email and password.',401)
  }
  const token=randomBytes(32).toString('hex')
  await db.batch([
    db.prepare('DELETE FROM account_limits WHERE expires<=unixepoch()'),
    db.prepare('DELETE FROM identities WHERE expires<=unixepoch() AND player=?').bind(player),
    db.prepare('INSERT INTO identities VALUES(?,?,unixepoch()+2592000)').bind(hash(token),player)
  ])
  return reply({token},register?201:200)
}
const cookieName='__Host-ha_session'
const sessionCookie=value=>cookieName+'='+value+'; Path=/; Secure; HttpOnly; SameSite=Strict'+(value?'':'; Max-Age=0')
async function browser(req,env,path){
  const origin=new URL(req.url).origin
  if(req.method!=='GET' && req.headers.get('Origin')!==origin)return failure('Request refused.',403)
  const token=req.headers.get('Cookie')?.match(/(?:^|;\s*)__Host-ha_session=([a-f0-9]{64})(?:;|$)/)?.[1]
  const headers=new Headers(req.headers)
  headers.delete('Cookie')
  headers.delete('Authorization')
  if(token)headers.set('Authorization','Bearer '+token)
  const route=path.slice(4)
  if(['/account/register','/account/login','/account/logout'].includes(route)){
    const result=await authenticate(new Request(req,{headers}),env.DB,route,['open','local-test'].includes(env.SIGNUP_MODE))
    if(!result.ok && !(route==='/account/logout' && result.status===401))return result
    const key=route==='/account/logout'?'':(await result.json()).token
    const res=reply({ok:true},result.ok?result.status:200)
    res.headers.set('Set-Cookie',sessionCookie(key))
    return res
  }
  if(!token)return failure('Sign in first.',401)
  // A cookie can only perform the lobby actions below. Turn uploads still
  // require the original client's explicit credential.
  if(chatRoute(route))return serveChat(new Request(req,{headers}),env.DB,route)
  const allowed=req.method==='GET'
    ? /^\/(games|matches\/[a-z0-9-]{1,48}\/(history|archive)|windows-setup\/(manifest|source|[0-9]+))$/
    : /^\/(games|invite|join)$/
  if(!allowed.test(route))return failure('Unknown action.',404)
  const forwarded=new Request(origin+route,req)
  return hosted.fetch(new Request(forwarded,{headers}),env)
}
const chatRoute=path=>path.match(/^\/(?:matches\/([a-z0-9-]{1,48})\/)?chat$/)
async function serveChat(req,db,path){
  const token=req.headers.get('Authorization')?.match(/^Bearer ([a-f0-9]{64})$/)?.[1]
  const user=token && await db.prepare('SELECT player FROM identities WHERE token_hash=? AND expires>unixepoch()').bind(hash(token)).first()
  if(!user)return failure('Sign in first.',401)
  const game=chatRoute(path)[1]
  if(!game && req.method!=='GET')return failure('Unknown action.',405)
  if(req.method==='POST' && req.headers.get('Origin')!==new URL(req.url).origin)return failure('Request refused.',403)
  return chat(req,db,user.player,game,new URL(req.url).searchParams)
}
export default {async fetch(req,env){
  const path=new URL(req.url).pathname
  try{
    if(chatRoute(path))return await serveChat(req,env.DB,path)
    if(path.startsWith('/web/'))return await browser(req,env,path)
    if(!path.startsWith('/account/'))return hosted.fetch(req,env)
    return await authenticate(req,env.DB,path,['open','local-test'].includes(env.SIGNUP_MODE))
  }
  catch{return failure('Accounts are temporarily unavailable. Try again.',503)}
}}
