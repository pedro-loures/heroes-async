import catalog from './maps.json'
import hota from './hota.json'
export const maps=catalog
const prefix='vcmi-1.7.5-6901839-async1-core-vcmi-sequential-battleAI:'
const empty='e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'
const json=(v,status=200)=>Response.json(v,{status,headers:{'Cache-Control':'no-store'}})
const fail=(error,status=400)=>json({error},status)
// Only send a content identity and bounded gameplay restrictions. Both
// desktops rederive them from their own bytes before launching a turn.
function scenario(room){
  if(Object.hasOwn(hota.maps,room.map)){
    const m=hota.maps[room.map]
    if(room.modSet!==hota.modSet || room.scenario?.expansion!=='hota' ||
       JSON.stringify(room.scenario.seats)!==JSON.stringify(m.seats))return null
    return {...m,digest:room.map.slice(4),expansion:'hota'}
  }
  const pilot=maps.find(m=>m.name===room.map)
  if(pilot)return room.scenario===undefined?pilot:null
  if(typeof room.map!=='string'||!/^map-[0-9a-f]{64}$/.test(room.map))return null
  const digest=room.map.slice(4),m=room.scenario
  if(!m||maps.some(p=>p.digest===digest)||
    typeof m.heroSeats!=='string'||!/^[0-9a-f]{288}$/.test(m.heroSeats)||
    Object.keys(m).sort().join()!=='ai,excluded,fixed,heroSeats,human,loss,masks,seats,teams,victory')return null
  const range=(n,min,max)=>Number.isInteger(n)&&n>=min&&n<=max
  const ordered=(xs,max)=>Array.isArray(xs)&&xs.length<=max+1&&
    xs.every((x,i)=>range(x,0,max)&&(!i||x>xs[i-1]))
  if(!ordered(m.seats,7)||!ordered(m.human,7)||!ordered(m.ai,7)||!ordered(m.excluded,143)||
    !m.human.length||[...m.human,...m.ai].some(s=>!m.seats.includes(s))||
    m.seats.some(s=>!m.human.includes(s)&&!m.ai.includes(s)))return null
  for(const [key,min,max] of [['masks',1,511],['teams',0,7],['fixed',-1,155]]){
    if(!Array.isArray(m[key])||m[key].length!==m.seats.length||!m[key].every(n=>range(n,min,max)))return null
  }
  if((m.victory!==255&&!range(m.victory,0,10))||(m.loss!==255&&!range(m.loss,0,2)))return null
  return {...m,digest}
}
// Rules are compared byte for byte on return. Keep a stable order for the
// immutable scenario fields, independent of the creator's JSON key order.
function newRoom(body){
  const room={map:body.map,humans:body.humans}
  if(Object.hasOwn(hota.maps,body.map)){
    room.scenario={expansion:'hota',seats:hota.maps[body.map].seats}
  }else if(body.scenario){
    const {seats,human,ai,masks,excluded,fixed,teams,victory,loss,heroSeats}=body.scenario
    room.scenario={seats,human,ai,masks,excluded,fixed,teams,victory,loss,heroSeats}
  }
  if(body.modSet!==undefined)room.modSet=body.modSet
  room.choices=body.humans.map(()=>null)
  return room
}
export function roster(rules){
  const raw=rules.split('|v2:')[1]
  if(!raw)return {humans:[0,1,5],seats:[0,1,5,6]}
  const setup=JSON.parse(raw)
  return {...setup,seats:scenario(setup).seats}
}
function valid(map,humans){
  return map && Array.isArray(humans) && humans.length>=1 && humans.length<=8 &&
    humans.every((s,i)=>(map.human||map.seats).includes(s)&&(!i||s>humans[i-1])) &&
    map.seats.every(s=>humans.includes(s)||(map.ai||map.seats).includes(s))
}
function choose(room,seat,choice){
  const map=scenario(room)
  if(!valid(map,room.humans)||!room.humans.includes(seat)||!Array.isArray(choice)||
    choice.length!==3||!choice.every(Number.isInteger))return false
  const [town,hero,bonus]=choice,mask=map.masks[map.seats.indexOf(seat)]
  if(town < -1||town>(map.expansion?10:8)||bonus < -1||bonus>2||(town===-1?bonus===2:!(mask&(1<<town))))return false
  const fixed=map.fixed?.[map.seats.indexOf(seat)]??-1
  if(hero!==-1&&hero!==fixed&&(fixed!==-1||map.fixed?.includes(hero)))return false
  if(hero!==-1&&(hero<0||(map.expansion?hero>255||town===-1:Math.floor(hero/16)!==town||map.excluded.includes(hero))||room.choices.some(c=>c?.[1]===hero)))return false
  if(hero!==-1&&map.heroSeats&&!(parseInt(map.heroSeats.slice(hero*2,hero*2+2),16)&(1<<seat)))return false
  const pos=room.humans.indexOf(seat)
  if(room.choices[pos])return false
  room.choices[pos]=choice
  return true
}
function seed(room){
  const ready=room.choices.every(Boolean)
  const baseline=room.modSet===undefined&&room.map==='Arrogance'&&room.humans.join()==='0,1,5'&&room.choices.every(c=>c?.every(x=>x===-1))
  const rules=ready?prefix+scenario(room).digest+(baseline?'':'|v2:'+JSON.stringify(room)):'waiting'
  return {room,rules,seat:null,day:1,next:ready?room.humans[0]:null,winner:null,reports:[],digest:empty}
}
export async function lobby(req,db,player,path){
  if(path==='/games'&&req.method==='GET'){
    const {results}=await db.prepare(`SELECT m.game,m.seat,r.rev,r.active,r.day,seed.metadata,r.metadata AS latest FROM members m
      JOIN revisions seed ON seed.game=m.game AND seed.rev=0 JOIN revisions r ON r.game=m.game
      WHERE m.player=? AND r.rev=(SELECT MAX(rev) FROM revisions WHERE game=m.game) ORDER BY m.rowid DESC LIMIT 50`).bind(player).all()
    return json({player,games:results.map(({metadata,latest,...game})=>({...game,room:JSON.parse(metadata).room,
      ...(game.active===null && JSON.parse(latest).soloDefeat===true?{soloDefeat:true}:{})}))})
  }
  if(req.method!=='POST')return fail('POST required',405)
  if(Number(req.headers.get('Content-Length'))>2048)return fail('Too large',413)
  const body=await req.json().catch(()=>null)
  if(!body)return fail('Missing game settings')
  const {seat,choice}=body
  if(path==='/games'){
    const game=crypto.randomUUID()
    if(body.modSet!==undefined&&(typeof body.modSet!=='string'||!/^[0-9a-f]{64}$/.test(body.modSet)))return fail('Invalid mod set identity.')
    if(!valid(scenario(body),body.humans))return fail('Select 1–8 available human colours in turn order.')
    const room=newRoom(body)
    if(!choose(room,seat,choice))return fail('Invalid seat or starting options.')
    const initial=seed(room)
    await db.batch([db.prepare('INSERT INTO members VALUES(?,?,?)').bind(game,seat,player),
      db.prepare('INSERT INTO revisions VALUES(?,0,?,1,?,?,?,?,?,?,?)').bind(game,initial.next,initial.rules,player,'seed','seed','empty',empty,JSON.stringify(initial))])
    return json({game},201)
  }
  const game=body.code
  if(typeof game!=='string'||!/^[0-9a-f-]{36}$/.test(game))return fail('Invalid game code.')
  const before=await db.prepare("SELECT metadata FROM revisions WHERE game=? AND rev=0 AND rules='waiting'").bind(game).first()
  if(!before)return fail('Game unavailable or already started.',409)
  const {room}=JSON.parse(before.metadata)
  if(path==='/invite')return json(room)
  if(room.modSet!==undefined&&body.modSet!==room.modSet)return fail('Matching mod versions required.',409)
  if(room.scenario&&body.digest!==room.map.slice(4))return fail('Matching map version required.',409)
  if(!choose(room,seat,choice))return fail('Seat or hero unavailable. Check the code again.',409)
  const next=seed(room)
  // Both statements compare the same previous room. A racing join must retry against fresh choices.
  const writes=await db.batch([
    db.prepare(`INSERT OR IGNORE INTO members SELECT game,?,? FROM revisions WHERE game=? AND rev=0 AND metadata=?`)
      .bind(seat,player,game,before.metadata),
    db.prepare(`UPDATE revisions SET metadata=?,rules=?,active=? WHERE game=? AND rev=0 AND metadata=?
      AND EXISTS (SELECT 1 FROM members WHERE game=? AND seat=? AND player=?)`)
      .bind(JSON.stringify(next),next.rules,next.next,game,before.metadata,game,seat,player)])
  if(!writes.every(w=>w.meta.changes===1))return fail('Already joined or roster changed. Check the code again.',409)
  return json({game,ready:next.next!==null})
}
