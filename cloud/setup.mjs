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
<p id="first"></p>
<button id="save">Create game</button><button id="cancel">Cancel</button>
</article></section>`
export const setup=`
const maps=${JSON.stringify(maps)},towns=['Castle','Rampart','Tower','Inferno','Necropolis','Dungeon','Stronghold','Fortress','Conflux']
const heroLabels=${JSON.stringify(labels)}
let invite=null,code=''
function choices(id,rows){
 const select=el(id)
 select.replaceChildren(...rows.map(([value,text])=>new Option(text,value)))
}
choices('map',maps.map(m=>[m.name,m.name]))
function current(){return maps.find(m=>m.name===(invite?.map||el('map').value))}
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
 const seats=humans(),open=seats.filter((s,i)=>!invite?.choices[i])
 el('summary').textContent=current().name+' · '+seats.length+' human · '+(current().seats.length-seats.length)+' AI'
 el('first').textContent=!seats.length?'Choose your colour.':seats.length===1?'Solo · '+colors[seats[0]]:'Human turn order · '+seats.map(s=>colors[s]).join(' → ')
 el('save').disabled=!seats.length||!open.length
 choices('colour',open.map(s=>[s,colors[s]]));factions()
}
function factions(){
 const m=current(),mask=m.masks[m.seats.indexOf(+el('colour').value)]
 const rows=towns.map((t,i)=>[i,t]).filter(([i])=>mask&(1<<i))
 if(rows.length>1)rows.unshift([-1,'Map default'])
 choices('town',rows);heroes()
}
function heroes(){
 const t=+el('town').value,rows=[[-1,'Map default']]
 if(t>=0)for(let id=t*16;id<t*16+16;id++){
  if(!current().excluded.includes(id)&&!invite?.choices.some(c=>c?.[1]===id))rows.push([id,heroLabels[id]])
 }
 choices('hero',rows)
 choices('bonus',[[-1,'Random'],[0,'Artifact'],[1,'Gold'],[2,'Resources']].filter(([b])=>b!==2||t>=0))
}
function show(room){
 invite=room;el('host').hidden=!!room;el('setup').hidden=false
 el('mode').textContent=room?'Private invitation':'New match'
 el('save').textContent=room?'Join game':'Create game'
 if(room)roster();else slots()
}
el('map').onchange=slots;el('colour').onchange=factions;el('town').onchange=heroes
el('create').onclick=()=>{if(el('join'))el('join').hidden=true;show(null)}
el('cancel').onclick=()=>el('setup').hidden=true
el('check').onclick=act(async()=>{
 el('setup').hidden=true
 const value=el('code').value.trim().toLowerCase()
 const room=await(await api('/invite',JSON.stringify({code:value}))).json()
 if(room.scenario)throw new Error('Open Heroes Async and choose Join game to check your installed map.')
 code=value;show(room)
})
el('save').onclick=act(async()=>{
 const body={seat:+el('colour').value,choice:['town','hero','bonus'].map(id=>+el(id).value)}
 el('save').disabled=true
 try{
  await api(invite?'/join':'/games',JSON.stringify({...body,...(invite?{code}:{map:current().name,humans:humans()})}))
  el('setup').hidden=true;el('code').value='';if(el('join'))el('join').hidden=true;await refresh()
 }finally{el('save').disabled=false}
})
`
