const reply=(data,status=200)=>Response.json(data,{status,headers:{'Cache-Control':'private, no-store'}})
const invalid=()=>reply({error:'Enter a message of up to 1,000 characters.'},400)

export async function chat(req,db,player,game,params){
  if(!game && req.method==='GET'){
    const {results}=await db.prepare(`SELECT m.game FROM members m
      LEFT JOIN chat_reads r ON r.game=m.game AND r.player=m.player
      WHERE m.player=? AND EXISTS (SELECT 1 FROM chat_messages c
        WHERE c.game=m.game AND c.id>coalesce(r.seen,0) AND c.seat<>m.seat)`).bind(player).all()
    return reply(results.map(row=>row.game))
  }
  // Resolve names from the game's roster. Never return email domains or trust a supplied name.
  const {results:roster}=await db.prepare(`SELECT m.seat,m.player=? AS own,
    CASE WHEN instr(a.email,'@')>1 THEN substr(a.email,1,instr(a.email,'@')-1) END AS username
    FROM members m LEFT JOIN accounts a ON a.player=m.player
    WHERE m.game=? AND EXISTS (SELECT 1 FROM members WHERE game=m.game AND player=?)`)
    .bind(player,game,player).all()
  const member=roster.find(row=>row.own)
  if(!member)return reply({error:'Only players in this game can use its chat.'},403)
  if(req.method==='GET'){
    const names=new Map(roster.map(row=>[row.seat,row.username||('Player '+(row.seat+1))]))
    function page(rows,older=false){
      return reply({username:names.get(member.seat),older,
        messages:rows.map(row=>({...row,username:names.get(row.seat)}))})
    }
    const after=Number(params.get('after'))
    if(Number.isSafeInteger(after)&&after>0){
      const {results}=await db.prepare(`SELECT id,seat,body,sent FROM chat_messages
        WHERE game=? AND id>? ORDER BY id LIMIT 50`).bind(game,after).all()
      return page(results)
    }
    const before=params.get('before')
    const {results}=await db.prepare(`SELECT id,seat,body,sent FROM chat_messages
      WHERE game=? AND id<? ORDER BY id DESC LIMIT 51`).bind(game,Number(before)||Number.MAX_SAFE_INTEGER).all()
    return page(results.slice(0,50).reverse(),results.length>50)
  }
  if(req.method!=='POST')return reply({error:'Unknown action.'},405)
  if(Number(req.headers.get('content-length'))>8192)return invalid()
  const data=await req.json().catch(()=>null)
  if(Number.isSafeInteger(data?.seen)){
    await db.prepare(`INSERT INTO chat_reads SELECT game,?,id FROM chat_messages WHERE game=? AND id=?
      ON CONFLICT(game,player) DO UPDATE SET seen=max(seen,excluded.seen)`).bind(player,game,data.seen).run()
    return reply({ok:true})
  }
  const body=typeof data?.body==='string'?data.body.trim():''
  if(!body||body.length>1000||typeof data.nonce!=='string'||!/^[a-f0-9-]{36}$/.test(data.nonce))return invalid()
  await db.prepare('INSERT INTO chat_messages(game,seat,nonce,body) VALUES(?,?,?,?) ON CONFLICT(game,seat,nonce) DO NOTHING')
    .bind(game,member.seat,data.nonce,body).run()
  const saved=await db.prepare('SELECT id FROM chat_messages WHERE game=? AND seat=? AND nonce=?')
    .bind(game,member.seat,data.nonce).first()
  return reply({ok:true,id:saved.id})
}
