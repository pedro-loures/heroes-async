import {createHash,timingSafeEqual} from 'node:crypto'

const digest=s=>createHash('sha256').update(s).digest()
const empty=status=>new Response(null,{status,headers:{'Cache-Control':'no-store'}})
const relay=env=>env.LIVE_REPORTS.get(env.LIVE_REPORTS.idFromName('archive'))

// Only reachable via the internal binding. Never store an event or await delivery.
export class LiveReports {
  constructor(state){this.state=state}
  async fetch(req){
    if(req.headers.get('Upgrade')?.toLowerCase()==='websocket'){
      const [client,server]=Object.values(new WebSocketPair())
      for(const old of this.state.getWebSockets())old.close(1000,'Replaced')
      this.state.acceptWebSocket(server)
      return new Response(null,{status:101,webSocket:client})
    }
    const socket=this.state.getWebSockets().find(s=>s.readyState===1)
    if(!socket || Date.now()-(socket.deserializeAttachment()?.ready||0)>75000)return empty(204)
    const report=await req.text()
    if(socket.readyState===1)socket.send(report)
    return empty(204)
  }
  webSocketMessage(socket,data){
    if(data!=='ready')return socket.close(1008,'Unsupported')
    socket.serializeAttachment({ready:Date.now()})
    socket.send('ok')
  }
  webSocketClose(socket){socket.close(1000,'Closed')}
  webSocketError(socket){socket.close(1011,'Connection lost')}
}

async function connect(req,env){
  const secret=env.DIAGNOSTIC_EXPORT_KEY
  if(!env.LIVE_REPORTS || !/^[a-f0-9]{64}$/.test(secret||'') ||
     !timingSafeEqual(digest(req.headers.get('Authorization')||''),digest('Bearer '+secret)))
    return empty(403)
  if(req.method!=='GET'||req.headers.get('Upgrade')?.toLowerCase()!=='websocket')return empty(400)
  return relay(env).fetch('https://internal/connect',{headers:{Upgrade:'websocket'}})
}

export function withDiagnostics(dispatch){
  return {async fetch(req,env,ctx){
    const path=new URL(req.url).pathname
    if(path==='/ops/diagnostics')return connect(req,env).catch(()=>empty(503))
    const action=path.match(/^\/matches\/[a-z0-9-]{1,48}\/(turn|chat)$/)?.[1]
    const flag=req.headers.get('X-HA-Diagnostics')
    if(!action || req.method!=='POST' || !env.LIVE_REPORTS || !ctx?.waitUntil ||
       !['win1','win1-recovery','linux1','linux1-recovery'].includes(flag))return dispatch(req,env)
    const start=Date.now()
    const bytes=Number(req.headers.get('Content-Length'))
    const response=await dispatch(req,env)
    if(response.ok || [400,409].includes(response.status)){
      try{
        const latency=[100,500,2000,10000,Infinity].findIndex(n=>Date.now()-start<n)
        const size=action==='chat'?0:[65536,524288,2097152,Infinity].findIndex(n=>bytes<n)+1
        const body=JSON.stringify({id:crypto.randomUUID(),received:Math.floor(Date.now()/1000),
          action,status:response.status,latency,size,recovery:Number(flag.endsWith('-recovery')),version:1})
        ctx.waitUntil(relay(env).fetch('https://internal/event',{method:'POST',body}).catch(()=>{}))
      }catch{/* Missing or exhausted diagnostics must not cause a game retry. */}
    }
    return response
  }}
}
