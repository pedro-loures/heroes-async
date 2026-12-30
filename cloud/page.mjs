import {notificationScript} from './notifications.mjs'
import {chatPanel,chatScript} from './chat-panel.mjs'
import {form,setup} from './setup.mjs'
import hota from './hota.json'
import {style} from './lobby-style.mjs'
import {artwork} from './lobby-art.mjs'
// Update this version when cutting a release. The label and release link share it.
const releaseVersion='2.0.2'
const repositoryUrl='https://github.com/pedro-loures/heroes-async'
const releaseUrl=repositoryUrl+'/releases/tag/alphamigos-'+releaseVersion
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
<p id="intro">Use the same account as the desktop app.</p>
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
<details><summary>Settings · Notifications</summary>
<p>Keep this lobby open. Background tabs may be delayed. Select Test sound to enable audio. New chat alerts appear once until the chat is read.</p>
<div id="alertOptions"></div></details><p id="alertStatus" role="status"></p>
<div id="alertStack" role="status" style="position:fixed;right:1rem;bottom:1rem;z-index:100"></div>
<section id="games"></section>
<section id="installer"><h3 id="installHeading">Get the app</h3>
<p id="guidance" role="status"></p><div id="recommended"></div>
<p class="help" id="oneDriveGuide"><a style="color:#f5d38a" href="https://github.com/pedro-loures/heroes-async/blob/main/docs/onedrive/README.md" target="_blank" rel="noopener noreferrer">How to install with a OneDrive link</a></p></section>
<footer style="margin:18px 0 28px;border-top:1px solid #977946;padding-top:14px">
<details id="alternatives"><summary style="cursor:pointer;color:#f5d38a">Other downloads</summary>
<div id="otherFiles" style="padding-top:10px">
<div id="windowsFiles"><h3>Windows · 64-bit</h3>
<button id="download">Download Windows setup</button>
<details class="help"><summary style="cursor:pointer;color:#f5d38a">Read more</summary>
<p class="help"><a style="color:#f5d38a" href="/web/windows-setup/source" download>Download engine source (ZIP)</a> The combined modified VCMI build is distributed under GPLv3. Individual components retain their own license terms and exceptions. See third-party/sources.txt in the ZIP for library sources.</p>
<p class="help">Windows 64-bit · alphamigos (unsigned) · Game files sold separately</p>
<p class="help">Keep your internet connection on during setup. It downloads 11 MB from Python.org for Windows support.</p>
<p class="help">For Horn of the Abyss, everyone needs the same map and VCMI HotA 1.8.005. Use Options → Mods in the Windows app, then choose New game → Horn of the Abyss or Join game.</p>
<p class="help">The hero window commander icon uses <a href="https://opengameart.org/content/fantasy-class-icons" target="_blank" rel="noopener noreferrer">Fantasy Class Icons</a> by Clint Bellanger, <a href="https://creativecommons.org/licenses/by/3.0/" target="_blank" rel="noopener noreferrer">CC BY 3.0</a>. Heroes Async ships the icon unchanged from <a href="https://github.com/vcmi/vcmi-assets/blob/develop/AUTHORS" target="_blank" rel="noopener noreferrer">VCMI</a>.</p>
<p class="help">VCMI Team · <a href="https://github.com/vcmi/vcmi-assets" target="_blank" rel="noopener noreferrer">VCMI Project asset sources and contributors</a> · <a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noopener noreferrer">CC BY-SA 4.0</a>. Ubuntu replaces the timer warning sound, omits seven tutorial videos, and normalizes text line endings. This credit covers VCMI Project assets only. Third-party files retain their own terms.</p>
</details>
<progress id="progress" hidden></progress><div id="downloadState" role="status"></div></div>
<div id="linuxFiles"><h3>Linux · Ubuntu 26.04</h3>
<p class="help">Experimental Ubuntu build. Choose Options → Send a bug report or suggestion.</p>
<button id="linuxDownload" disabled>Download Linux app (.deb)</button>
<p class="help" id="linuxHelp">Checking availability…</p>
<p class="help"><a style="color:#f5d38a" href="/web/linux-setup/source" download>Download Linux source (ZIP)</a> The combined modified VCMI build is distributed under GPLv3. Individual components retain their own license terms and exceptions. See notices/README.txt in the ZIP for component notices.</p>
<p class="help">The hero window commander icon uses <a href="https://opengameart.org/content/fantasy-class-icons" target="_blank" rel="noopener noreferrer">Fantasy Class Icons</a> by Clint Bellanger, <a href="https://creativecommons.org/licenses/by/3.0/" target="_blank" rel="noopener noreferrer">CC BY 3.0</a>. Heroes Async ships the icon unchanged from <a href="https://github.com/vcmi/vcmi-assets/blob/develop/AUTHORS" target="_blank" rel="noopener noreferrer">VCMI</a>.</p>
<p class="help">VCMI Team · <a href="https://github.com/vcmi/vcmi-assets" target="_blank" rel="noopener noreferrer">VCMI Project asset sources and contributors</a> · <a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noopener noreferrer">CC BY-SA 4.0</a>. Ubuntu replaces the timer warning sound, omits seven tutorial videos, and normalizes text line endings. This credit covers VCMI Project assets only. Third-party files retain their own terms.</p>
<progress id="linuxProgress" hidden></progress><div id="linuxState" role="status"></div></div>
</div></details></footer>
</section>
<footer role="contentinfo" aria-label="Alphamigos release" style="display:flex;flex-wrap:wrap;justify-content:center;gap:.35em .55em;margin:1rem 0 0">
<span>Alphamigos ${releaseVersion}</span><span aria-hidden="true">·</span>
<a style="color:var(--gold)" href="${repositoryUrl}" target="_blank" rel="noopener noreferrer">GitHub</a><span aria-hidden="true">·</span>
<a style="color:var(--gold)" href="${releaseUrl}" target="_blank" rel="noopener noreferrer">Changelog</a>
</footer></main>
${chatPanel}
<script>
const el=id=>document.getElementById(id),colors=['Red','Blue','Tan','Green','Orange','Purple','Teal','Pink']
${artwork}
let register=false,epoch=0,refreshId=0,lastState=''
const joinChatOnly=true
${notificationScript}
${chatScript}
function reset(){
 alerts.reset();closeThread();unread.clear()
 epoch++;lastState='';el('account').reset()
 el('dashboard').hidden=true;el('entry').hidden=false;el('games').replaceChildren()
 el('setup').hidden=true;el('join').hidden=true;el('code').value=''
}
async function api(path,body,engineId){
 const headers={'Content-Type':'application/json'};if(engineId)headers['X-HA-Engine-Id']=engineId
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
 const prefix=g.room?.pending?.includes(g.seat)?'setup:':''
 const hash=await sha(new TextEncoder().encode(prefix+[g.game,g.seat,g.rev].join(':')))
 return 'heroesasync://play/'+hash
}
function suggestedDevice(nav){
 const ua=nav.userAgent||'',platform=nav.userAgentData?.platform||nav.platform||''
 if(/iPhone|iPad|iPod|iOS/i.test(ua+' '+platform)||(/Mac/i.test(platform)&&nav.maxTouchPoints>1))return 'iPhone or iPad'
 if(/Android/i.test(ua+' '+platform))return 'Android'
 if(/CrOS|Chrome OS/i.test(ua+' '+platform))return 'ChromeOS'
 for(const hint of [platform,ua]){
  if(/Windows|Win32|Win64/i.test(hint))return 'Windows'
  if(/Mac/i.test(hint))return 'macOS'
  if(/Linux/i.test(hint))return 'Linux'
 }
 return ''
}
const device=suggestedDevice(navigator)
const desktop=device==='Windows'||device==='Linux'
if(desktop){
 const files=el(device==='Linux'?'linuxFiles':'windowsFiles')
 files.querySelector('h3').hidden=true
 el('recommended').append(files)
 if(device==='Windows')el('download').after(el('oneDriveGuide'))
}
el('getApp').textContent=desktop?'Get '+device+' app':'Downloads'
function showDevice(opening=false){
 el('installHeading').textContent=desktop?(device==='Linux'?'Linux · Ubuntu 26.04':'Windows · 64-bit'):(device||'Choose your device')
 el('guidance').textContent=desktop?
  (opening?'Choose Open Heroes Async if prompted. ':'')+'Install the app, choose your Heroes III files and sign in with the same account. Return to My games to finish setup or play.':
  (device?'There is no app for '+device+' yet. ':'')+'You can manage games here. See Other downloads below to install on another computer.'
 for(const link of el('games').querySelectorAll('.play')){
  if(device==='Windows')link.href=link.dataset.turn
  else link.removeAttribute('href')
  link.setAttribute('role',device==='Windows'?'link':'button')
  if(link.dataset.setup){
   link.textContent=device==='Windows'?'Finish setup':'Finish setup on Windows'
   continue
  }
  link.textContent=device==='Windows'?'Play on this PC':device==='Linux'?'How to play on Linux':'View player options'
 }
}
function offerSetup(opening){
 showDevice(opening&&device==='Windows')
 if(!desktop)el('alternatives').open=true
 el('installer').scrollIntoView({block:'nearest'})
}
let checkedLinux=-1
async function checkLinux(){
 if(checkedLinux===epoch)return
 const id=checkedLinux=epoch
 el('linuxDownload').disabled=true
 try{
  const m=await(await api('/linux-setup/manifest')).json()
  if(id!==epoch)return
  if(!m.sha256||!m.parts)throw Error()
  el('linuxDownload').disabled=false
  el('linuxHelp').textContent='For x86-64 PCs. Save the .deb in Downloads. Open it with App Center and choose Install. Open Heroes Async and select your turn in My games.'
 }catch{
  if(id===epoch)el('linuxHelp').textContent='Linux download unavailable. Check again later.'
 }
}
async function download(linux=false){
 const prefix=linux?'/linux-setup/':'/windows-setup/'
 const filename=linux?'heroes-async-linux.deb':'Heroes-Async-Online-Setup.exe'
 const btn=el(linux?'linuxDownload':'download'),bar=el(linux?'linuxProgress':'progress'),note=el(linux?'linuxState':'downloadState'),session=epoch
 btn.disabled=true;bar.hidden=false;bar.removeAttribute('value');note.textContent='Preparing setup…'
 try{
  const meta=await(await api(prefix+'manifest')).json()
  if(!Number.isInteger(meta.bytes)||meta.bytes<1||meta.bytes>256*1024*1024||meta.parts!==Math.ceil(meta.bytes/16777216))throw Error('Invalid setup details.')
  const data=new Uint8Array(meta.bytes)
  bar.max=meta.bytes
  for(let i=0;i<meta.parts;i++){
   if(epoch!==session)return
   const part=new Uint8Array(await(await api(prefix+i)).arrayBuffer())
   const start=i*16777216
   if(part.length!==Math.min(16777216,meta.bytes-start))throw Error('Incomplete setup. Please retry.')
   data.set(part,start);bar.value=start+part.length
   note.textContent=Math.round(bar.value/1048576)+' of '+Math.round(meta.bytes/1048576)+' MB'
  }
  if(await sha(data)!==meta.sha256)throw Error('The setup download changed. Please retry.')
  if(epoch!==session)return
  const a=document.createElement('a');a.download=filename
  a.href=URL.createObjectURL(new Blob([data],{type:'application/octet-stream'}));a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),60000)
  note.textContent='Verified. Open '+filename+' in Downloads.'
 }catch(e){note.textContent=e.message+' Check your connection and try again.'}
 finally{btn.disabled=false;bar.hidden=true}
}
async function refresh(background=false){
 const seq=++refreshId,session=epoch
 const state=await(await api('/games')).json()
 if(session!==epoch||seq!==refreshId)return
 alerts.observe(state)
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
  const mixed=g.room?.modSet&&g.room.modSet!==${JSON.stringify(hota.modSet)}
  const title=hotaTitles[name]||(name.startsWith('map-')?name.slice(4,12):name)
  const prefix=mixed?'Modded game · ':hotaTitles[name]?'HotA · ':g.room?.scenario?'Local map · ':''
  add(line,'h2',prefix+title)
  if(!waiting)add(line,'small',g.soloDefeat?'Defeat':done?'Match complete':active?'Your turn':'Waiting for '+colors[g.active])
  add(box,'p','Day '+g.day+' · You are '+colors[g.seat]+' · Game '+g.game.slice(0,8))
  if(g.room?.humans.length!==1){
   const button=add(box,'button',unread.has(g.game)?'Chat · New messages':'Chat',()=>openThread(g))
   button.dataset.thread=g.game
  }
  alerts.mute(box,g.game)
  if(g.room){
   const {humans,choices,pending=[]}=g.room
   const seats=add(box,'div','');seats.className='seats'
   for(const s of (maps.find(m=>m.name===name)?.seats||g.room.scenario?.seats||humans)){
    const i=humans.indexOf(s),seat=add(seats,'div','')
    seat.className='seat';seat.dataset.seat=s
    add(seat,'small',colors[s])
    add(seat,'b',i<0?'AI':s===g.seat?'You':pending.includes(s)?'Setting up':choices[i]?'Joined':'Open')
   }
   if(choices.includes(null)){
    const count=choices.filter(c=>!c).length-pending.length
    if(pending.includes(g.seat)){
     add(box,'h3','Your colour is reserved')
     add(box,'p','Open Heroes Async on Windows with this account. Select this game and choose Finish setup to pick your faction, hero and bonus. Everyone must finish setup before play starts.')
     const finish=add(box,'a','Finish setup')
     finish.className='play';finish.dataset.setup='1';finish.dataset.turn=links[index];finish.tabIndex=0
     finish.onclick=()=>{
      offerSetup(true)
      if(device!=='Windows'){
       el('alternatives').open=true
       el('guidance').textContent='Finish this reserved seat on a Windows PC using the same account. Find Windows setup under Other downloads.'
      }
     }
     finish.onkeydown=e=>{if(!finish.hasAttribute('href')&&['Enter',' '].includes(e.key)){e.preventDefault();finish.click()}}
    }else if(pending.length)add(box,'p','Waiting for setup in the app · '+pending.map(s=>colors[s]).join(', '))
    if(!count)continue
    add(box,'h3','Waiting for '+count+' more player'+(count===1?'':'s'))
    const field=add(add(box,'label','Share this invitation privately with your friends'),'input','')
    field.readOnly=true;field.value=g.game;field.onclick=()=>field.select()
    continue
   }
  }
  if(!['ha-r006','ha-r001'].includes(g.engineId)){
   add(box,'p','We cannot confirm this game version. Your save is safe. Contact the host before playing.')
   continue
  }
  if(!done&&g.active===g.seat){
   const play=add(box,'a','Play on this PC')
   play.className='play';play.dataset.turn=links[index];play.tabIndex=0
   play.onclick=()=>offerSetup(true)
   play.onkeydown=e=>{if(!play.hasAttribute('href')&&['Enter',' '].includes(e.key)){e.preventDefault();offerSetup(false)}}
  }
  if(done)add(box,'button','Final save',async()=>{
   const r=await api(path+'archive',undefined,g.engineId)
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
 showDevice();checkLinux()
}
function busy(value){
 for(const b of document.querySelectorAll('#entry button'))b.disabled=value
}
el('switch').onclick=()=>{
 register=!register
 el('notice').textContent=''
 el('heading').textContent=register?'Create account':'Sign in'
 el('intro').textContent=register?'Choose a password with at least 8 characters.':'Use the same account as the desktop app.'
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
el('download').onclick=()=>download(false)
el('linuxDownload').onclick=()=>download(true)
el('getApp').onclick=()=>offerSetup(false)
el('showJoin').onclick=()=>{el('setup').hidden=true;el('join').hidden=!el('join').hidden;if(!el('join').hidden)el('code').focus()}
el('refresh').onclick=act(refresh)
let checking=false
async function checkTurns(){
 if(checking||el('dashboard').hidden||!el('setup').hidden||!el('join').hidden)return
 checking=true
 try{await refresh(true)}catch(e){el('notice').textContent=e.message}
 finally{checking=false}
}
setInterval(checkTurns,30000)
document.addEventListener('visibilitychange',()=>{if(!document.hidden)checkTurns()})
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
