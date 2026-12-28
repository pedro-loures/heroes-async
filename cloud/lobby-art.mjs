// Player-selected files stay in this browser. Only validated menu pixels are cached.
export const artwork=String.raw`
const artFiles={
 frame:['HD_GSelP.bmp',763,585],blue:['DlgBluBk.bmp',256,256],
 navy:['DlgDBlBk.bmp',256,256],gold:['GldBtn.bmp',422,48],leather:['advmap_fill.bmp',256,256]
}
async function menuBitmap(file){
 const bytes=async(start,length)=>new Uint8Array(await file.slice(start,start+length).arrayBuffer())
 const view=a=>new DataView(a.buffer,a.byteOffset,a.byteLength)
 const h=await bytes(0,92),count=view(h).getUint32(8,true)
 if(h[0]!==76||h[1]!==79||h[2]!==68||count>50000)return
 const table=await bytes(92,count*32),v=view(table)
 for(let i=0;i<table.length;i+=32){
  if(String.fromCharCode(...table.subarray(i,i+13)).toLowerCase()!=='gamselbk.pcx\x00')continue
  const offset=v.getUint32(i+16,true),size=v.getUint32(i+20,true),packed=v.getUint32(i+28,true)
  if(size!==1440012||packed>1500000||offset+ (packed||size)>file.size)return
  let stream=file.slice(offset,offset+(packed||size)).stream()
  if(packed)stream=stream.pipeThrough(new DecompressionStream('deflate'))
  const reader=stream.getReader(),raw=new Uint8Array(size)
  let pos=0
  while(true){
   const {value,done}=await reader.read()
   if(done)break
   if(pos+value.length>size){await reader.cancel();return}
   raw.set(value,pos);pos+=value.length
  }
  if(pos!==size||view(raw).getUint32(0,true)!==1440000||view(raw).getInt32(4,true)!==800||view(raw).getInt32(8,true)!==600)return
  const bmp=new Uint8Array(1440054),out=view(bmp)
  bmp.set([66,77]);out.setUint32(2,bmp.length,true);out.setUint32(10,54,true);out.setUint32(14,40,true)
  out.setInt32(18,800,true);out.setInt32(22,-600,true);out.setUint16(26,1,true);out.setUint16(28,24,true)
  out.setUint32(34,1440000,true);bmp.set(raw.subarray(12),54)
  return bmp
 }
}
async function hdBitmap(file,width,height){
 const size=1078+Math.ceil(width/4)*4*height
 if(file.size!==size)return
 const buf=await file.arrayBuffer(),v=new DataView(buf)
 if(v.getUint16(0,true)!==0x4d42||v.getUint32(10,true)!==1078||v.getUint32(14,true)!==40||
    v.getInt32(18,true)!==width||v.getInt32(22,true)!==height||v.getUint16(26,true)!==1||
    v.getUint16(28,true)!==8||v.getUint32(30,true)!==0)return
 return new Uint8Array(buf)
}
async function loadArt(entries){
 const result={}
 for(const name of ['hota','h3ab_bmp','h3bitmap']){
  const file=entries.get('data/'+name+'.lod')
  if(file)try{result.menu=await menuBitmap(file)}catch{}
  if(result.menu)break
 }
 for(const [key,[name,w,h]] of Object.entries(artFiles)){
  const file=entries.get('_hd3_data/common/'+name.toLowerCase())
  if(file)result[key]=await hdBitmap(file,w,h)
 }
 if(!result.menu)throw Error('Choose the Heroes III folder that contains the Data folder.')
 return result
}
function artStorage(value){
 return new Promise((resolve,reject)=>{
  const request=indexedDB.open('heroes-appearance',1)
  request.onupgradeneeded=()=>request.result.createObjectStore('art')
  request.onerror=()=>reject(request.error)
  request.onsuccess=()=>{
   const db=request.result,tx=db.transaction('art',value===undefined?'readonly':'readwrite')
   const store=tx.objectStore('art')
   const op=value===undefined?store.get('menu'):value===null?store.delete('menu'):store.put(value,'menu')
   tx.oncomplete=()=>{db.close();resolve(op.result)}
   tx.onabort=()=>{db.close();reject(tx.error)}
  }
 })
}
function displayArt(art){
 const root=document.documentElement
 for(const key of ['menu',...Object.keys(artFiles)]){
  const pixels=art?.[key]
  root.style.removeProperty('--art-'+key)
  if(!(pixels instanceof Uint8Array)||pixels.length>1500000)continue
  let bytes=''
  for(let i=0;i<pixels.length;i+=8192)bytes+=String.fromCharCode(...pixels.subarray(i,i+8192))
  root.style.setProperty('--art-'+key,'url("data:image/bmp;base64,'+btoa(bytes)+'")')
 }
 root.classList.toggle('illustrated',!!art?.menu)
 root.classList.toggle('framed',!!art?.frame)
 el('clearArt').hidden=!art?.menu
 el('selectArt').textContent=art?.menu?'Change folder':'Choose Heroes III folder'
}
let changedArt=false
artStorage().then(data=>{if(!changedArt)displayArt(data)}).catch(()=>{})
async function selectArt(entries){
 const status=el('artStatus')
 changedArt=true
 try{
  status.textContent='Reading local artwork…'
  const data=await loadArt(entries)
  displayArt(data)
  try{await artStorage(data);status.textContent='Saved on this browser.';el('appearance').open=false}
  catch{status.textContent='Artwork is available for this visit only.'}
 }catch(err){status.textContent=err.message}
}
el('selectArt').onclick=async()=>{
 if(!window.showDirectoryPicker){el('artFolder').click();return}
 try{
  const root=await window.showDirectoryPicker({mode:'read'})
  const files=new Map()
  async function collect(dir,folder,names){
   const wanted=new Set(names.map(n=>n.toLowerCase()))
   for await(const [name,handle] of dir.entries()){
    if(handle.kind==='file'&&wanted.has(name.toLowerCase()))
     files.set(folder+name.toLowerCase(),await handle.getFile())
   }
  }
  await collect(await root.getDirectoryHandle('Data'),'data/',['HotA.lod','H3ab_bmp.lod','H3bitmap.lod'])
  try{
   const hd=await root.getDirectoryHandle('_HD3_Data')
   await collect(await hd.getDirectoryHandle('Common'),'_hd3_data/common/',Object.values(artFiles).map(a=>a[0]))
  }catch{}
  await selectArt(files)
 }catch(err){
  if(err.name!=='AbortError')el('artStatus').textContent='Choose a readable Heroes III folder containing Data.'
 }
}
el('artFolder').onchange=async e=>{
 const entries=new Map()
 for(const f of e.target.files){
  const path=f.webkitRelativePath.toLowerCase()
  if(path.includes('/'))entries.set(path.slice(path.indexOf('/')+1),f)
 }
 e.target.value=''
 await selectArt(entries)
}
el('clearArt').onclick=async()=>{
 changedArt=true
 try{await artStorage(null);el('artStatus').textContent='Local artwork removed.'}
 catch{el('artStatus').textContent='Could not clear browser storage.'}
 displayArt(null)
}
`
