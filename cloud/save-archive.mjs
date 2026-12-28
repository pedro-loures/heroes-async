import {createHash,timingSafeEqual} from 'node:crypto'
import {parts} from './parts.mjs'

const reply=(body,status=200)=>Response.json(body,{status,headers:{'Cache-Control':'private, no-store'}})
const hash=value=>createHash('sha256').update(value).digest()
const validSecret=value=>typeof value==='string' && /^[0-9a-f]{64}$/.test(value)

// Index new, append-only revisions in bounded pages. No trigger on game writes, so a
// missing migration or an archive outage cannot break publication or retries.
const sync=`INSERT OR IGNORE INTO save_retention(seq,game,rev,object_key,digest)
 SELECT rowid,game,rev,object_key,digest FROM revisions
 WHERE rowid>(SELECT coalesce(max(seq),0) FROM save_retention)
   AND rev>0 AND object_key<>'empty'
   AND EXISTS (SELECT 1 FROM save_parts s WHERE s.object_key=revisions.object_key AND offset_bytes=0)
 ORDER BY rowid LIMIT 100`

const source='save_retention q JOIN revisions r ON r.game=q.game AND r.rev=q.rev'

// Archive-only build. No retention cleanup or automatic deletion.
async function maintain(env){
  if(env.SAVE_RETENTION==='archive')await env.DB.prepare(sync).run()
}

const match=`FROM ${source} WHERE q.seq=? AND q.digest=? AND q.object_key=r.object_key
 AND r.digest=q.digest AND q.verified=0`

async function archive(req,env){
  const key=env.SAVE_ARCHIVE_KEY
  if(env.SAVE_RETENTION!=='archive'||!validSecret(key)||
     !timingSafeEqual(hash(req.headers.get('Authorization')||''),hash('Bearer '+key)))return reply({},403)
  const db=env.DB
  if(req.method==='GET'){
    const url=new URL(req.url)
    if(!url.search){
      const {results}=await db.prepare(`SELECT q.seq,q.game,q.rev,q.digest,r.metadata,r.rules
       FROM ${source} WHERE q.verified=0 AND r.object_key=q.object_key AND r.digest=q.digest
       ORDER BY q.seq LIMIT 16`).all()
      return reply(results)
    }
    const seq=Number(url.searchParams.get('seq')),digest=url.searchParams.get('digest')
    if(!Number.isSafeInteger(seq)||seq<=0||!validSecret(digest))return reply({},400)
    const item=await db.prepare('SELECT q.object_key '+match).bind(seq,digest).first()
    if(!item)return reply({},409)
    const data=await parts(db).get(item.object_key)
    if(!data)return reply({},409)
    return new Response(data.body,{headers:{'Content-Type':'application/octet-stream','Cache-Control':'private, no-store'}})
  }
  if(req.method!=='POST'||!req.headers.has('Content-Length')||Number(req.headers.get('Content-Length'))>4096)return reply({},400)
  const rows=await req.json().catch(()=>null)
  if(!Array.isArray(rows)||!rows.length||rows.length>16||
    rows.some(v=>!Number.isSafeInteger(v?.seq)||v.seq<=0||!validSecret(v.digest)))return reply({},400)
  const writes=await db.batch(rows.map(({seq,digest})=>db.prepare(
    'UPDATE save_retention SET verified=1 WHERE seq IN (SELECT q.seq '+match+')'
  ).bind(seq,digest)))
  return reply({confirmed:writes.reduce((n,r)=>n+r.meta.changes,0)})
}

export function withArchive(dispatch){
  return {
    scheduled(event,env,ctx){ctx.waitUntil(maintain(env))},
    async fetch(req,env,ctx){
      const path=new URL(req.url).pathname
      if(path==='/ops/save-archive')return archive(req,env).catch(()=>reply({},503))
      const response=await dispatch(req,env,ctx)
      if(response.ok && req.method==='POST' && (path.endsWith('/turn')||path==='/ops/save-archive') && ctx?.waitUntil)
        ctx.waitUntil(maintain(env).catch(()=>console.warn('Save maintenance deferred')))
      return response
    }
  }
}
