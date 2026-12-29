import {maps} from './rooms.mjs'
import labels from './hero-labels.json'
export const form=`
<section id="setup" hidden>
<article>
<small id="mode">Create a game</small>
<div id="host"><label>Map<select id="map"></select></label>
<p>Choose one colour to play solo or up to eight for a group. The computer plays the other colours.</p>
<div id="slots"></div></div>
<h2 id="summary"></h2>
<div class="grid">
<label>Your colour<select id="colour"></select></label>
<label>Faction<select id="town"></select></label>
<label>Starting hero<select id="hero"></select></label>
<label>Bonus<select id="bonus"></select></label>
</div>
<p id="first"></p><p id="requirements" hidden></p>
<button id="save">Create game</button><button id="cancel">Cancel</button>
</article></section>`
export const setup=`
const maps=${JSON.stringify(maps)},towns=['Castle','Rampart','Tower','Inferno','Necropolis','Dungeon','Stronghold','Fortress','Conflux',null,'Cove','Factory','Bulwark']
const heroLabels=${JSON.stringify(labels)}
let invite=null,code=''
function choices(id,rows){
 const select=el(id)
 select.replaceChildren(...rows.map(([value,text])=>new Option(text,value)))
}
choices('map',maps.map(m=>[m.name,m.name]))
function current(){
 if(invite?.setup){
  const {kind,map,title}=invite.setup
  if(kind==='classic')return {...map,name:map.name||'Classic map · '+invite.map.slice(4,12)}
  return {name:kind==='hota'?'HotA · '+title:'Modded game',seats:invite.scenario?.seats||maps.find(m=>m.name===invite.map)?.seats||invite.humans}
 }
 return maps.find(m=>m.name===(invite?.map||el('map').value))}
function humans(){return invite?.humans||Array.from(el('slots').querySelectorAll(':checked'),n=>Number(n.value))}
function slots(){
 const m=current()
 el('slots').replaceChildren()
 m.seats.forEach((s,i)=>{
  const label=add(el('slots'),'label',''),box=add(label,'input','')
  box.type='checkbox';box.value=s;box.checked=i<3;box.onchange=roster
  label.append(colors[s])
 })
 roster()
}
function roster(){
 const seats=humans(),open=seats.filter((s,i)=>!invite?.choices[i]&&!invite?.pending?.includes(s))
 el('summary').textContent=current().name+' · '+seats.length+' human · '+(current().seats.length-seats.length)+' AI'
 el('first').textContent=!seats.length?'Choose your colour.':seats.length===1?'Solo · '+colors[seats[0]]:'Human turn order · '+seats.map(s=>colors[s]).join(' → ')
 el('save').disabled=!seats.length||!open.length
 if(!open.length)el('first').textContent='All colours have been taken.'
 choices('colour',open.map(s=>[s,colors[s]]));factions()
}
function factions(){
 const seat=+el('colour').value,p=invite?.setup?.players?.[seat]
 if(invite?.setup?.kind==='mods'||!el('colour').value)return
 const m=current(),mask=p?p.factions.reduce((bits,t)=>bits|(1<<t),0):m.masks[m.seats.indexOf(seat)]
 const rows=towns.map((t,i)=>[i,t]).filter(([i])=>mask&(1<<i))
 if(rows.length!==1)rows.unshift([-1,'Map default'])
 choices('town',rows);heroes()
}
function heroes(){
 const t=+el('town').value,rows=[[-1,'Map default']]
 const seat=+el('colour').value,m=current(),p=invite?.setup?.players?.[seat]
 if(p){
  for(const [id,town,name] of p.heroes)if(town===t)rows.push([id,name])
 }else if(t>=0){
  const fixed=m.fixed?.[m.seats.indexOf(seat)]??-1
  for(let id=t*16;id<t*16+16;id++){
   if(fixed!==-1||m.fixed?.includes(id)||m.excluded.includes(id)||invite?.choices.some(c=>c?.[1]===id))continue
   if(m.heroSeats&&!(parseInt(m.heroSeats.slice(id*2,id*2+2),16)&(1<<seat)))continue
   rows.push([id,heroLabels[id]])
  }
 }
 choices('hero',rows)
 choices('bonus',[[-1,'Random'],[0,'Artifact'],[1,'Gold'],[2,'Resources']].filter(([b])=>(b!==2||t>=0)&&(b!==0||p?.artifact!==false)))
}
function show(room){
 invite=room;el('host').hidden=!!room;el('setup').hidden=false
 el('mode').textContent=room?'Private invitation':'New match'
 el('save').textContent=room?'Join game':'Create game'
 const mods=room?.setup?.kind==='mods'
 for(const id of ['town','hero','bonus'])el(id).parentElement.hidden=mods
 el('requirements').hidden=!room
 el('requirements').textContent=mods?'This game uses mods. Join now to reserve your colour. Then open Heroes Async and choose Finish setup to pick your faction, hero and bonus.':
  room?.setup?.kind==='hota'?'Choose here now. To play, the app needs the same map and Horn of the Abyss version as the host.':
  'You can join now. The app will check your map before you play.'
 if(room)roster();else slots()
}
el('map').onchange=slots;el('colour').onchange=factions;el('town').onchange=heroes
el('create').onclick=()=>{if(el('join'))el('join').hidden=true;show(null)}
el('cancel').onclick=()=>el('setup').hidden=true
el('check').onclick=act(async()=>{
 el('setup').hidden=true
 const value=el('code').value.trim().toLowerCase()
 const room=await(await api('/invite',JSON.stringify({code:value,browser:true,engineIds:['ha-r006','ha-r001']}))).json()
 if(!room.setup)throw new Error('Refresh the lobby and check the invitation again.')
 code=value;show(room)
})
el('save').onclick=act(async()=>{
 const body={engineId:invite?.engineId||'ha-r006',seat:+el('colour').value}
 if(invite)body.browser=true
 if(invite?.setup?.kind!=='mods')body.choice=['town','hero','bonus'].map(id=>+el(id).value)
 el('save').disabled=true
 try{
  await api(invite?'/join':'/games',JSON.stringify({...body,...(invite?{code}:{map:current().name,humans:humans()})}))
  el('setup').hidden=true;el('code').value='';if(el('join'))el('join').hidden=true;await refresh()
 }finally{el('save').disabled=false}
})
`
