import {imaScript} from './ima-wave.mjs'
export const notificationScript=String.raw`${imaScript}
function calendarCue(day){
  return day>1 && (day-1)%28===0?'NEWMONTH':day>1 && (day-1)%7===0?'NEWWEEK':'NEWDAY'
}

function detect(previous,g){
  const open=g.room?.choices?.filter(x=>x===null).length||0
  const playing=g.active!==null, mine=playing&&!open&&g.active===g.seat&&g.room?.humans?.length!==1
  const vacancies=g.room?.choices?.reduce((count,choice,i)=>
    count+Number(choice===null&&g.room.humans[i]!==g.seat),0)??0
  const now={vacancies,rev:g.rev,active:g.active,mine,playing,open,half:mine&&!!g.clock?.halfway}
  const events=[]
  if(previous){
    if(g.rev<previous.rev||open>previous.open||
       (g.rev===previous.rev&&open===previous.open&&g.active!==previous.active))return [previous,events]
    if(mine&&g.rev>previous.rev&&g.rev>0)events.push('turn')
    if(g.rev>previous.rev&&!open&&!playing&&(previous.playing||previous.open))events.push('result')
    if(vacancies<previous.vacancies)events.push('joined')
    if(now.half&&(!previous.half||g.rev!==previous.rev))events.push('half')
  }
  if(previous?.half && g.rev===previous.rev)now.half=true
  return [now,events]
}

async function readSounds(file){
  const count=new DataView(await file.slice(0,4).arrayBuffer()).getUint32(0,true)
  if(count>20000)throw Error()
  const end=4+48*count, index=new DataView(await file.slice(0,end).arrayBuffer())
  const clips=new Map()
  for(let i=4;i<end;i+=48){
    const name=new TextDecoder().decode(new Uint8Array(index.buffer,i,40)).split(/[.\x00]/)[0].toUpperCase()
    if(!['NEWDAY','NEWWEEK','NEWMONTH'].includes(name))continue
    const start=index.getUint32(i+40,true),size=index.getUint32(i+44,true)
    if(start>=end&&size>=44&&size<=2000000&&start+size<=file.size){
      const data=await file.slice(start,start+size).arrayBuffer()
      const header=new DataView(data)
      if(header.getUint32(0)===0x52494646&&header.getUint32(8)===0x57415645)clips.set(name,data)
    }
  }
  if(!clips.size)throw Error()
  return clips
}

function createAlerts(joinChatOnly=false){
  const labels=joinChatOnly?{joined:'Player joined',chat:'New chat'}:{turn:'Your turn',joined:'Player joined',chat:'New chat',half:'Halfway reminder',result:'Match finished'}
  const previous=new Map(),unreadByGame=new Map(),panel=el('alertOptions'),notice=el('alertStatus')
  const rosterBaseline=new Set(),queued=new Map()
  function resetBaseline(id){
    rosterBaseline.delete(id)
    unreadByGame.delete(id)
    for(const [key,alert] of queued){
      if(alert.id===id)queued.delete(key)
    }
  }
  function isMuted(id){
    return prefs.mute.includes(id)||previous.get(id)?.game.alerts===false
  }
  const canPlay=typeof window.AudioContext==='function'
  const popups=new Set()
  let generation=0,storageKey='',prefs,context,clips=new Map()
  function audio(){
    try{
      context??=new AudioContext()
      if(context.state==='suspended')context.resume().catch(()=>{})
    }catch{}
  }
  document.addEventListener('click',audio,{once:true})
  async function sound(day,session=generation){
    if(!canPlay)return
    if(!context||context.state!=='running'){
      notice.textContent='Select Test sound to allow audio in this tab.'
      return
    }
    const clip=day&&clips.get(calendarCue(day))
    if(clip){
      try{
        const source=context.createBufferSource()
        try{source.buffer=await context.decodeAudioData(clip.slice(0))}
        catch{source.buffer=decodeImaWave(context,clip)}
        if(session!==generation)return
        source.connect(context.destination);source.start();return
      }catch{}
    }
    if(session!==generation)return
    const tone=context.createOscillator(),gain=context.createGain(),t=context.currentTime
    tone.frequency.value=740
    gain.gain.setValueAtTime(0,t);gain.gain.linearRampToValueAtTime(.12,t+.015)
    gain.gain.exponentialRampToValueAtTime(.0001,t+.36)
    tone.connect(gain).connect(context.destination);tone.start();tone.stop(t+.4)
  }
  function popup(text,tag){
    if(prefs.desktop&&window.Notification?.permission==='granted'){
      try{
        const item=new Notification(text,{tag,silent:true})
        popups.add(item)
        item.onclose=()=>popups.delete(item)
        return
      }catch{}
    }
    const item=add(el('alertStack'),'button',text)
    item.onclick=()=>item.remove()
    setTimeout(()=>item.remove(),9000)
  }
  function save(){
    try{localStorage.setItem(storageKey,JSON.stringify(prefs))}
    catch{notice.textContent='Changes apply to this tab only. Browser storage is unavailable.'}
  }
  function check(row,label,checked,change){
    const cell=add(row,'label',label),input=document.createElement('input')
    input.type='checkbox';input.checked=checked
    input.setAttribute('aria-label',(row.querySelector('strong')?.textContent||'')+' '+label)
    input.onchange=()=>{audio();change(input.checked);save()}
    cell.prepend(input)
    return input
  }
  function reset(){
    for(const item of popups)item.close()
    popups.clear()
    generation++;storageKey='';previous.clear();unreadByGame.clear();rosterBaseline.clear();queued.clear();clips.clear();panel.replaceChildren()
    notice.textContent='';el('alertStack').replaceChildren()
  }
  function settings(player){
    const key='heroes.alerts.'+player
    if(storageKey===key)return
    reset();storageKey=key
    render()
  }
  window.addEventListener('storage',e=>{
    if(storageKey&&e.key===storageKey){
      const before=storedMute(e.oldValue),after=storedMute(e.newValue)
      for(const id of new Set([...before,...after])){
        if(before.includes(id)!==after.includes(id))resetBaseline(id)
      }
      render()
      for(const input of document.querySelectorAll('[data-mute-game]'))
        input.checked=prefs.mute.includes(input.dataset.muteGame)
    }
  })
  function storedMute(value){
    try{
      const mute=JSON.parse(value)?.mute
      if(Array.isArray(mute))return mute
    }catch{}
    return []
  }
  function render(){
    const key=storageKey
    panel.replaceChildren()
    prefs={mute:[]}
    try{
      const value=JSON.parse(localStorage.getItem(key))
      if(Array.isArray(value?.mute))prefs=value
    }catch{}
    for(const [event,title] of Object.entries(labels)){
      const row=add(panel,'div','');row.className='actions'
      add(row,'strong',title)
      if(!Array.isArray(prefs[event])||prefs[event].length!==2||!prefs[event].every(v=>typeof v==='boolean'))prefs[event]=[true,true]
      check(row,'Sound',canPlay&&prefs[event][0],v=>prefs[event][0]=v).disabled=!canPlay
      check(row,'Pop-up',prefs[event][1],v=>prefs[event][1]=v)
    }
    if(canPlay)add(panel,'button','Test sound',async()=>{
      audio();if(context)await context.resume()
      notice.textContent='';await sound(1)
    })
    const desktop=add(panel,'button','',async()=>{
      let enabled=false
      if(!prefs.desktop){
        try{enabled=await Notification.requestPermission()==='granted'}catch{}
      }
      if(!desktop.isConnected)return
      prefs.desktop=enabled;save();desktopLabel()
      notice.textContent=enabled?'Desktop pop-ups allowed.':'Pop-ups will appear inside the lobby.'
    })
    function desktopLabel(){
      desktop.textContent=prefs.desktop?'Use lobby pop-ups only':'Allow desktop pop-ups'
    }
    desktopLabel()
    if(!canPlay){
      add(panel,'p','This browser cannot play alert sounds. You can still use pop-ups.')
      return
    }
    if(joinChatOnly)return
    const file=add(add(panel,'label','Optional game sounds for this tab - choose Heroes3.snd from Data. The file stays on this device.'),'input','')
    file.type='file';file.accept='.snd'
    file.onchange=async()=>{
      const selected=file.files[0]
      if(!selected)return
      clips.clear()
      try{
        const sounds=await readSounds(selected)
        if(key!==storageKey||!file.isConnected||file.files[0]!==selected)return
        clips=sounds;notice.textContent='Game sounds ready for this tab.'
      }catch{if(file.isConnected)notice.textContent='Could not read game sounds. Using the standard sound.'}
    }
  }
  function deliver(id,event,day=0){
    if(!Object.hasOwn(labels,event)||isMuted(id))return
    const session=generation,now=previous.get(id)
    const unreadAtObservation=unreadByGame.get(id)
    // Joined seats can change at revision zero. Unread is a badge, not a message ID.
    const version=event==='joined'?-now.vacancies:event==='chat'?1:now.rev
    const key=storageKey+'.seen.'+id+'.'+event
    const alert={id,held:false,request}
    queued.set(key,alert)
    function claim(){
      if(queued.get(key)!==alert)return
      const current=previous.get(id)
      if(session!==generation||!current||isMuted(id)||
         event==='chat'&&unreadByGame.get(id)!==unreadAtObservation||
         (event==='turn'||event==='half')&&current.rev!==version){
        queued.delete(key)
        return
      }
      if(current.blocked){
        alert.held=true
        return
      }
      queued.delete(key)
      try{
        const last=localStorage.getItem(key)
        if(last!==null&&Number(last)>=version)return
        localStorage.setItem(key,String(version))
      }catch{} // Storage unavailable. The tab still deduplicates its own observations.
      if(prefs[event][0])sound(day).catch(()=>{})
      if(prefs[event][1])popup(labels[event]+' - '+(current.game.gameName||id.slice(0,8)),event+id)
    }
    function request(){
      if(queued.get(key)!==alert)return
      alert.held=false
      if(navigator.locks)navigator.locks.request(key,claim).catch(()=>{})
      else claim()
    }
    // Give a simultaneously polling foreground lobby first chance at the alert.
    if(document.hidden)setTimeout(request,150)
    else request()
  }
  // The hosted chat badge is a separate request, even on unchanged game lists.
  function chat(ids){
    for(const id of previous.keys()){
      if(isMuted(id))continue
      const prior=unreadByGame.get(id)
      if(!ids.has(id)){
        if(prior!==false)read(id)
      }else if(!prior&&!previous.get(id).blocked){
        unreadByGame.set(id,{})
        if(prior===false)deliver(id,'chat')
      }
    }
  }
  function read(id){
    if(previous.has(id)&&!isMuted(id))unreadByGame.set(id,false)
    try{localStorage.removeItem(storageKey+'.seen.'+id+'.chat')}catch{}
  }
  function observe(state){
    settings(state.player)
    const listed=new Set(state.games.map(game=>game.game))
    for(const id of previous.keys()){
      // The list is limited. Absence ends local alert eligibility only.
      if(!listed.has(id)){
        resetBaseline(id)
        previous.delete(id)
      }
    }
    for(const [index,g] of state.games.entries()){
      const prior=previous.get(g.game)
      if(prefs.mute.includes(g.game)||g.alerts===false)resetBaseline(g.game)
      if(g.workerPending||g.workerFailed){
        if(prior){
          previous.set(g.game,{...prior,blocked:true})
          state.games[index]=prior.game
        }
        continue
      }
      const [now,events]=detect(prior,g)
      if(now===prior){
        state.games[index]=prior.game
        continue
      }
      previous.set(g.game,{...now,game:g,blocked:false})
      if(isMuted(g.game))continue
      if(rosterBaseline.has(g.game)){
        for(const event of events)deliver(g.game,event,event==='turn'?g.day:0)
      }
      rosterBaseline.add(g.game)
    }
    for(const alert of queued.values()){
      if(alert.held&&previous.get(alert.id)?.blocked===false)alert.request()
    }
  }
  function mute(box,id){
    const input=check(box,'Mute this game',prefs.mute.includes(id),v=>{
      prefs.mute=prefs.mute.filter(x=>x!==id)
      if(v)prefs.mute.push(id)
      resetBaseline(id)
    })
    input.dataset.muteGame=id
  }
  return {reset,observe,mute,chat,read}
}
const alerts=createAlerts(typeof joinChatOnly!=='undefined'&&joinChatOnly);
`
