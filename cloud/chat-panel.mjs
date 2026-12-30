export const chatPanel=`
<dialog id="thread" aria-labelledby="threadTitle">
 <div class="top"><h2 id="threadTitle"></h2><button id="closeThread">Close</button></div>
 <p>Only players in this game can read these messages, including friends who join later.</p>
 <button id="earlier" hidden>Earlier messages</button>
 <div id="messages" role="log" tabindex="0"></div>
 <form id="compose"><label>Message<input id="draft" maxlength="1000" autocomplete="off" required></label>
 <button class="primary">Send</button></form>
 <div id="chatStatus" role="status"></div>
</dialog>`

export const chatScript=`
let chatAvailable=true,badgeRequest=0,thread=null,unread=new Set()
function badges(){
 for(const b of document.querySelectorAll('[data-thread]'))
  b.textContent=unread.has(b.dataset.thread)?'Chat · New messages':'Chat'
}
async function updateBadges(){
 if(!chatAvailable)return
 const session=epoch,request=++badgeRequest
 try{
  const response=await api('/chat')
  if(session!==epoch||request!==badgeRequest)return
  // The development Worker predates the hosted chat routes.
  if(!response){
   chatAvailable=false
   for(const button of document.querySelectorAll('[data-thread]'))button.remove()
   el('notice').textContent='Chat is unavailable on this server.'
   return
  }
  const games=await response.json()
  if(!Array.isArray(games)||games.some(id=>typeof id!=='string'))throw Error()
  if(session===epoch&&request===badgeRequest){
   unread=new Set(games)
   alerts.chat(unread)
   badges()
  }
 }catch(e){if(session===epoch)el('notice').textContent='Chat is temporarily unavailable.'}
}
function closeThread(){
 thread=null
 el('thread').close()
 el('messages').replaceChildren()
 el('draft').value=''
}
el('closeThread').onclick=closeThread
el('thread').oncancel=closeThread
async function loadThread(t,older=false){
 const request=++t.request,list=el('messages')
 try{
  const page=await(await api(t.path+(older?'?before='+t.first:t.last?'?after='+t.last:''))).json()
  if(thread!==t||request!==t.request)return
  if(!t.pending)el('chatStatus').textContent=''
  const previous=list.scrollHeight,fragment=document.createDocumentFragment()
  const fresh=page.messages.filter(m=>older||m.id>t.last)
  if(!t.last)list.replaceChildren()
  for(const m of fresh){
   const row=add(fragment,'p','')
   const label=add(row,'small','')
   const author=add(label,'strong',(m.username||'Player '+(m.seat+1))+(m.seat===t.seat?' (you)':''))
   author.style.color=['#ff9285','#86bcff','#edc797','#88df9a','#ffaf64','#de9aff','#5de2d9','#ffacd1'][m.seat]
   label.append(' · '+new Date(m.sent*1000).toLocaleString())
   add(row,'span',m.body)
  }
  if(older||!t.last){
   t.first=fresh[0]?.id
   el('earlier').hidden=!page.older
  }
  if(older){list.prepend(fragment);list.scrollTop+=list.scrollHeight-previous;return}
  if(fresh.length){
   list.append(fragment);t.last=fresh.at(-1).id
   list.scrollTop=list.scrollHeight
  }
  if(!t.last)list.textContent='No messages yet. Say hello!'
  if(t.last>t.seen&&!document.hidden){
   const seen=t.last
   await api(t.path,JSON.stringify({seen}))
   if(thread!==t)return
   t.seen=seen;badgeRequest++;unread.delete(t.game);alerts.read(t.game);badges()
  }
 }catch(e){if(thread===t)el('chatStatus').textContent='Could not refresh chat. Trying again soon.'}
}
function openThread(g){
 thread={game:g.game,seat:g.seat,path:'/matches/'+g.game+'/chat',last:0,seen:0,request:0}
 el('threadTitle').textContent='Game chat · '+g.game.slice(0,8)
 el('messages').textContent='Loading messages…'
 el('earlier').hidden=true
 el('chatStatus').textContent=''
 el('draft').disabled=false
 el('thread').showModal()
 el('draft').focus()
 loadThread(thread)
}
el('earlier').onclick=()=>loadThread(thread,true)
el('compose').onsubmit=async event=>{
 event.preventDefault()
 const t=thread,input=el('draft'),body=input.value.trim()
 if(!body||input.disabled)return
 if(t.pending?.body!==body)t.pending={body,nonce:crypto.randomUUID()}
 input.disabled=true
 el('chatStatus').textContent='Sending…'
 try{
  await api(t.path,JSON.stringify(t.pending))
  if(thread!==t)return
  t.pending=null;input.value='';el('chatStatus').textContent=''
  await loadThread(t)
 }catch(e){if(thread===t)el('chatStatus').textContent='Delivery unconfirmed. Press Send to retry.'}
 finally{if(thread===t){input.disabled=false;input.focus()}}
}
setInterval(()=>{if(thread&&!document.hidden)loadThread(thread)},5000)
`
