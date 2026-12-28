import {chatPanel,chatScript} from './chat-panel.mjs'
import {form,setup} from './setup.mjs'
import hota from './hota.json'
import {style} from './lobby-style.mjs'
import {artwork} from './lobby-art.mjs'
export default `<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Heroes Async · Private games</title><style>${style}</style>
<header><div class="brand">Heroes Async</div>
<details id="appearance"><summary>Game artwork</summary>
<p>Use your Heroes III menu on this browser. The artwork stays on this device.</p>
<input id="artFolder" type="file" webkitdirectory multiple hidden>
<button id="selectArt">Choose Heroes III folder</button><button id="clearArt" hidden>Remove artwork</button>
<div id="artStatus" role="status"></div></details></header>
<main>
<div role="status" id="notice"></div>
<section id="entry">
<div class="sign"><small>Private lobby</small><h1 id="heading">Sign in</h1>
<p id="intro">Use the same account as the Windows app.</p>
<form id="account" method="post">
<label>Email<input id="email" name="email" autocomplete="username" type="email" required maxlength="254" placeholder="you@example.com"></label>
<label>Password<input id="password" name="password" type="password" autocomplete="current-password" required minlength="8" maxlength="256"></label>
<button id="submit" class="primary">Sign in</button></form>
<button class="text" id="switch">Create an account</button>
</div></section>
<section id="dashboard" hidden>
<div class="top"><div><small>Private lobby</small><h1 id="title">My games</h1></div><nav><button id="showJoin">Join game</button><button class="primary" id="create">New game</button></nav></div>
<div id="controls"><div class="actions"><button id="refresh">Refresh</button><button id="getApp">Get Windows app</button><button id="exit">Sign out</button></div>
<section id="join" hidden><label>Game invitation<input id="code" autocomplete="off" placeholder="Paste an invitation"></label><button id="check">Check invitation</button></section>
${form}</div>
<section id="games"></section>
<section id="installer"><h3 id="installHeading">Windows player</h3>
<p id="guidance">Play turns in the Windows app. If it’s missing or an older version doesn’t open, run the latest setup and choose your Heroes III game files. Sign in with the same account on this PC.</p>
<button id="download">Download Windows setup</button>
<p class="help"><a href="/web/windows-setup/source" download>Download engine source (ZIP)</a> · Modified VCMI under GPLv3. Library sources are listed in third-party/sources.txt inside the ZIP.</p>
<p class="help">Windows 64-bit · alphamigos (unsigned) · Game files sold separately</p>
<p class="help">Keep your internet connection on during setup. It downloads 11 MB from Python.org for Windows support.</p>
<p class="help">For Horn of the Abyss, everyone needs the same map and VCMI HotA 1.8.005. Use Mods in the Windows app, then choose New game → Horn of the Abyss or Join game.</p>
<progress id="progress" hidden></progress><div id="downloadState" role="status"></div></section>
</section></main>
${chatPanel}
<script>
const el=id=>document.getElementById(id),colors=['Red','Blue','Tan','Green','Orange','Purple','Teal','Pink']
${artwork}
let register=false,epoch=0,refreshId=0,lastState=''
${chatScript}
function reset(){
 closeThread();unread.clear()
 epoch++;lastState='';el('account').reset()
 el('dashboard').hidden=true;el('entry').hidden=false;el('games').replaceChildren()
 el('setup').hidden=true;el('join').hidden=true;el('code').value=''
}
async function api(path,body){
 const headers={'Content-Type':'application/json'}
 const r=await fetch('/web'+path,{method:body===undefined?'GET':'POST',headers,body,redirect:'error',cache:'no-store'})
 if(!r.ok){
  if(!path.startsWith('/account/')&&(r.status===401||r.status===403&&path==='/games'&&!body)){
   reset();throw Error('Sign in again to see your games.')
  }
  throw Error((await r.json().catch(()=>({}))).error||'Please retry.')
 }
 return r
}
function act(fn){return async()=>{el('notice').textContent='';try{await fn()}catch(e){el('notice').textContent=e.message}}}
function add(parent,tag,text,fn){
 const node=document.createElement(tag);node.textContent=text;if(fn)node.onclick=act(fn);parent.append(node);return node
}
async function sha(bytes){
 const hash=await crypto.subtle.digest('SHA-256',bytes)
 return Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,'0')).join('')
}
async function turnLink(g){
 const hash=await sha(new TextEncoder().encode([g.game,g.seat,g.rev].join(':')))
 return 'heroesasync://play/'+hash
}
function offerSetup(opening){
 el('installHeading').textContent=opening?'Did the game open?':'Windows player'
 el('guidance').textContent=(opening?'Choose Open Heroes Async if your browser asks. If nothing opens, download and run setup. ':'Download and run setup to install or update the player. ')+
 'Choose your Heroes III files. Sign in with the same account on this PC. Then choose Play on this PC again.'
 el('installer').scrollIntoView({block:'nearest'})
}
async function download(){
 const btn=el('download'),bar=el('progress'),note=el('downloadState'),session=epoch
 btn.disabled=true;bar.hidden=false;bar.removeAttribute('value');note.textContent='Preparing setup…'
 try{
  const meta=await(await api('/windows-setup/manifest')).json()
  if(!Number.isInteger(meta.bytes)||meta.bytes<1||meta.bytes>256*1024*1024||meta.parts!==Math.ceil(meta.bytes/16777216))throw Error('Invalid setup details.')
  const data=new Uint8Array(meta.bytes)
  bar.max=meta.bytes
  for(let i=0;i<meta.parts;i++){
   if(epoch!==session)return
   const part=new Uint8Array(await(await api('/windows-setup/'+i)).arrayBuffer())
   const start=i*16777216
   if(part.length!==Math.min(16777216,meta.bytes-start))throw Error('Incomplete setup. Please retry.')
   data.set(part,start);bar.value=start+part.length
   note.textContent=Math.round(bar.value/1048576)+' of '+Math.round(meta.bytes/1048576)+' MB'
  }
  if(await sha(data)!==meta.sha256)throw Error('The setup download changed. Please retry.')
  if(epoch!==session)return
  const a=document.createElement('a');a.download='Heroes-Async-Online-Setup.exe'
  a.href=URL.createObjectURL(new Blob([data],{type:'application/octet-stream'}));a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),60000)
  note.textContent='Verified. Open Heroes-Async-Online-Setup.exe from your downloads.'
 }catch(e){note.textContent=e.message+' Check your connection and try again.'}
 finally{btn.disabled=false;bar.hidden=true}
}
async function refresh(background=false){
 const seq=++refreshId,session=epoch
 const state=await(await api('/games')).json()
 if(session!==epoch)return
 updateBadges()
 const snapshot=JSON.stringify(state)
 if(background&&snapshot===lastState)return
 const links=await Promise.all(state.games.map(turnLink))
 if(seq!==refreshId||session!==epoch)return
 lastState=snapshot
 el('entry').hidden=true;el('dashboard').hidden=false;el('games').replaceChildren()
 if(!state.games.length)add(el('games'),'p','No games yet. Choose New game or Join game to begin.')
 const hotaTitles=${JSON.stringify(Object.fromEntries(Object.entries(hota.maps).map(([key,m])=>[key,m.title])))}
 for(const [index,g] of state.games.entries()){
  const box=add(el('games'),'article',''),path='/matches/'+g.game+'/',done=g.active===null
  const name=g.room?.map||'Arrogance'
  const waiting=g.room?.choices.includes(null)
  const active=!waiting&&!done&&g.active===g.seat
  box.classList.toggle('active',active)
  const line=add(box,'div','');line.className='gameTitle'
  add(line,'h2',hotaTitles[name]?'HotA · '+hotaTitles[name]:g.room?.scenario?'Local map · '+name.slice(4,12):name)
  if(!waiting)add(line,'small',g.soloDefeat?'Defeat':done?'Match complete':active?'Your turn':'Waiting for '+colors[g.active])
  add(box,'p','Day '+g.day+' · You are '+colors[g.seat]+' · Game '+g.game.slice(0,8))
  if(g.room?.humans.length!==1){
   const button=add(box,'button',unread.has(g.game)?'Chat · New messages':'Chat',()=>openThread(g))
   button.dataset.thread=g.game
  }
  if(g.room){
   const {humans,choices}=g.room
   const seats=add(box,'div','');seats.className='seats'
   for(const s of (maps.find(m=>m.name===name)?.seats||g.room.scenario?.seats||humans)){
    const i=humans.indexOf(s),seat=add(seats,'div','')
    seat.className='seat';seat.dataset.seat=s
    add(seat,'small',colors[s])
    add(seat,'b',i<0?'AI':s===g.seat?'You':choices[i]?'Joined':'Open')
   }
   if(choices.includes(null)){
    const count=choices.filter(c=>!c).length
    add(box,'h3','Waiting for '+count+' more player'+(count===1?'':'s'))
    const field=add(add(box,'label','Share this invitation privately with your friends'),'input','')
    field.readOnly=true;field.value=g.game;field.onclick=()=>field.select()
    continue
   }
  }
  if(!done&&g.active===g.seat){
   const play=add(box,'a','Play on this PC')
   play.className='play';play.href=links[index]
   play.onclick=()=>offerSetup(true)
  }
  if(done)add(box,'button','Final save',async()=>{
   const r=await api(path+'archive')
   if(Number(r.headers.get('X-Revision'))!==g.rev)throw Error('Refresh the game list and try again.')
   const a=document.createElement('a')
   a.download=g.game+'.vsgm1';a.href=URL.createObjectURL(await r.blob())
   a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)
  })
  add(box,'button','History',async()=>{
   const history=await(await api(path+'history')).json();box.querySelector('ol')?.remove()
   const list=add(box,'ol','')
   for(const h of history)add(list,'li','Day '+h.day+' · '+(h.soloDefeat?'Defeat':h.winner!=null?colors[h.winner]+' won':colors[h.next]+' to play')+' · '+h.reports.length+' visible battles')
  })
 }
}
function busy(value){
 for(const b of document.querySelectorAll('#entry button'))b.disabled=value
}
el('switch').onclick=()=>{
 register=!register
 el('notice').textContent=''
 el('heading').textContent=register?'Create account':'Sign in'
 el('intro').textContent=register?'Choose a password with at least 8 characters.':'Use the same account as the Windows app.'
 el('submit').textContent=register?'Create account':'Sign in'
 el('switch').textContent=register?'Already registered? Sign in':'Create an account'
 el('password').autocomplete=register?'new-password':'current-password'
 el('password').value=''
 el('email').focus()
}
el('account').onsubmit=e=>{
 e.preventDefault()
 act(async()=>{
  busy(true);epoch++
  try{
   const body=JSON.stringify({email:el('email').value.trim(),password:el('password').value})
   el('password').value=''
   const account=await(await api(register?'/account/register':'/account/login',body)).json()
   if(account.ok!==true)throw Error('Could not sign in. Try again.')
   await refresh()
  }finally{busy(false)}
 })()
}
el('download').onclick=download
el('getApp').onclick=()=>offerSetup(false)
el('showJoin').onclick=()=>{el('setup').hidden=true;el('join').hidden=!el('join').hidden;if(!el('join').hidden)el('code').focus()}
el('refresh').onclick=act(refresh)
let checking=false
async function checkTurns(){
 if(checking||document.hidden||el('dashboard').hidden||!el('setup').hidden||!el('join').hidden)return
 checking=true
 try{await refresh(true)}catch(e){el('notice').textContent=e.message}
 finally{checking=false}
}
setInterval(checkTurns,30000)
document.addEventListener('visibilitychange',checkTurns)
window.addEventListener('focus',checkTurns)
${setup}
el('exit').onclick=act(async()=>{
 await api('/account/logout','{}')
 reset();location.replace('/')
})
busy(true)
refresh().catch(err=>{
 if(err.message!=='Sign in again to see your games.')el('notice').textContent=err.message
}).finally(()=>busy(false))
</script></html>`
