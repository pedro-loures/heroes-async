// Shared data path. Hosted games use the locked roster, legacy local games use the pilot defaults.
const json=(v,status=200)=>Response.json(v,{status,headers:{'cache-control':'private, no-store'}})
const error=(status,message)=>json({error:message},status)
import {current,supported,unknown,upgrade} from './compatibility.mjs'
const bytes=new TextEncoder()
async function hash(data){
  const digest=await crypto.subtle.digest('SHA-256',data)
  return Array.from(new Uint8Array(digest),x=>x.toString(16).padStart(2,'0')).join('')
}
const validSave=data=>data.length>=16 && data.length<=33554432 &&
  [86,67,77,73,134,3,0,0,86,67,77,73,83,86,71].every((v,i)=>data[i]===v)
async function handle(req,{DB,SAVES,roster}){
  const route=new URL(req.url).pathname.match(/^\/matches\/([a-z0-9-]{1,48})\/(turn|archive|history)$/)
  if(!route)return error(404,'Unknown route')
  const [,game,op]=route
  const token=req.headers.get('authorization')?.match(/^Bearer ([a-f0-9]{64})$/)?.[1]
  if(!token)return error(401,'Missing credentials')
  const member=await DB.prepare('SELECT m.player,m.seat FROM members m JOIN identities i ON m.player=i.player WHERE m.game=? AND i.token_hash=? AND i.expires>unixepoch()')
      .bind(game,await hash(bytes.encode(token))).first()
  if(!member)return error(403,'Not a member')
  const {seat,player}=member
  const latest=await DB.prepare('SELECT * FROM revisions WHERE game=? ORDER BY rev DESC LIMIT 1').bind(game).first()
  if(!latest)return error(404,'Missing starting revision')
  if(latest.rules==='waiting')return error(409,'Waiting for invited players')
  const {humans,seats}=roster?roster(latest.rules):{humans:[0,1,5],seats:[0,1,5,6]}
  if(!humans.includes(seat))return error(403,'Not a human seat')
  let engineId
  if(roster && op!=='history'){
    const seed=latest.rev===0?latest:await DB.prepare('SELECT metadata FROM revisions WHERE game=? AND rev=0').bind(game).first()
    engineId=JSON.parse(seed?.metadata??'{}')?.engineId
    if(!supported(engineId))return error(409,unknown)
    if(req.method==='GET'&&req.headers.get('X-HA-Engine-Id')!==engineId)return error(409,upgrade)
  }
  if(req.method==='GET'){
    if(op==='history'){
      const {results}=await DB.prepare('SELECT rev,metadata FROM revisions WHERE game=? ORDER BY rev DESC').bind(game).all()
      return json(results.map(({rev,metadata})=>{
        const m=JSON.parse(metadata)
        if(latest.active!==null)delete m.outcomes
        return {...m,rev,reports:m.reports.filter(b=>[b.attacker,b.defender].includes(seat))}
      }))
    }
    if(op==='archive'?latest.active!==null:latest.active!==seat)return error(403,'Turn unavailable')
    const obj=latest.rev===0 && latest.object_key==='empty'?new Response(new Uint8Array()):await SAVES.get(latest.object_key)
    if(!obj)return error(503,'Save unavailable')
    const data=await obj.arrayBuffer()
    if(await hash(data)!==latest.digest)return error(503,'Damaged object')
    return new Response(data,{headers:{'Content-Type':'application/octet-stream','Cache-Control':'private, no-store',
      ...(roster?{'X-HA-Engine-Id':engineId}:{}),'X-Revision':String(latest.rev),'X-Digest':latest.digest,'X-Rules':latest.rules,'X-Seat':String(seat)}})
  }
  if(req.method!=='POST'||op!=='turn')return error(405,'Unsupported action')
  const size=Number(req.headers.get('Content-Length'))
  if(!size || size>46*1024*1024)return error(413,'Invalid size')
  let m,submission,base,data
  const body=await req.text()
  try{
    const p=JSON.parse(body)
    if(roster && p.meta?.engineId!==engineId){
      // A pre-upgrade request may already be committed. Never store an unmarked turn.
      if(!p.meta || Object.hasOwn(p.meta,'engineId') || p.game!==game || p.meta.seat!==seat ||
         !Number.isSafeInteger(p.base) || p.base<0 || p.base>=latest.rev ||
         typeof p.submission!=='string'||!/^[a-f0-9]{32}$/.test(p.submission))return error(409,upgrade)
      const row=await DB.prepare('SELECT rev,actor,fingerprint FROM revisions WHERE game=? AND submission=?').bind(game,p.submission).first()
      if(!row || row.actor!==player || row.rev!==p.base+1 || row.fingerprint!==await hash(bytes.encode(body)))
        return error(409,upgrade)
      return json({rev:row.rev,receipt:row.fingerprint,engineId})
    }
    m=p.meta;submission=p.submission;base=p.base
    data=Uint8Array.from(atob(p.save),x=>x.charCodeAt(0))
    if(!m || p.game!==game || typeof submission!=='string'|| !/^[a-f0-9]{32}$/.test(submission) ||
      !Number.isSafeInteger(base)||base<0||m.seat!==seat||m.rules!==latest.rules||!Number.isSafeInteger(m.day)||
      !Array.isArray(m.reports)||m.reports.some(b=>!b||!humans.includes(b.attacker)||!humans.includes(b.defender)||b.attacker===b.defender)||
      (m.soloDefeat===true
        ? humans.length!==1||humans[0]!==seat||m.next!==null||m.winner!==null||
          !Array.isArray(m.outcomes)||!m.outcomes.some(o=>o.player===seat&&o.won===false&&o.day===m.day)
        : (m.winner===null?!humans.includes(m.next):(!seats.includes(m.winner)||m.next!==null)))||
      JSON.stringify(m).length>64000 || !validSave(data) || await hash(data)!==m.digest)return error(400,'Invalid result')
  }catch{return error(400,'Unreadable turn')}
  const fingerprint=await hash(bytes.encode(body))
  async function prior(){
    const row=await DB.prepare('SELECT rev,actor,fingerprint FROM revisions WHERE game=? AND submission=?').bind(game,submission).first()
    return row && (row.actor===player && row.fingerprint===fingerprint?json({rev:row.rev}):error(409,'Submission conflict'))
  }
  const previous=await prior()
  if(previous)return previous
  if(latest.rev!==base||latest.active!==seat||m.day<latest.day)return error(409,'Stale or unauthorized turn')
  const key=game+'/'+crypto.randomUUID()
  await SAVES.put(key,data,{sha256:m.digest})
  // A single D1 statement publishes the entire revision. Losing racers only remove their own object.
  const write=await DB.prepare(`INSERT OR IGNORE INTO revisions
    SELECT game,rev+1,?,?,rules,?,?,?,?,?,? FROM revisions
    WHERE game=? AND rev=? AND active=? AND rev=(SELECT MAX(rev) FROM revisions WHERE game=?)`)
    .bind(m.next,m.day,player,submission,fingerprint,key,m.digest,JSON.stringify(m),game,base,seat,game).run()
  if(write.meta.changes===1)return json({rev:base+1})
  await SAVES.delete(key)
  return await prior() || error(409,'Revision already published')
}
export default {async fetch(request,env){
  try{return await handle(request,env)}
  catch{return error(503,'Storage unavailable. Retry the identical request.')}
}}
