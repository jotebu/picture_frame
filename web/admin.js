const uiVersion=new URL(document.currentScript.src).searchParams.get('v')
const $=id=>document.getElementById(id)
document.addEventListener('pointerdown',event=>{
  document.documentElement.toggleAttribute('data-touch',event.pointerType==='touch'||event.pointerType==='pen')
},true)
document.addEventListener('keydown',()=>document.documentElement.removeAttribute('data-touch'),true)
let updating=false, localUpdateMessage='', fanDirty=false, deviceBusy=false
let token=sessionStorage.token, model, role, timer, stamp
const canRemember=location.protocol==='https:' && 'indexedDB' in window && !!window.crypto?.subtle
$('rememberRow').hidden=!canRemember
$('remember').checked=canRemember && (matchMedia('(display-mode: standalone)').matches ||
  matchMedia('(display-mode: fullscreen)').matches || navigator.standalone===true)

function deviceStore(action,record){
  if(!canRemember) return Promise.resolve(null)
  return new Promise((resolve,reject)=>{
    const open=indexedDB.open('frame-signin',1)
    open.onupgradeneeded=()=>open.result.createObjectStore('devices')
    open.onerror=()=>reject(open.error)
    open.onsuccess=()=>{
      const db=open.result
      const tx=db.transaction('devices',action==='get'?'readonly':'readwrite')
      const store=tx.objectStore('devices')
      const req=action==='put'?store.put(record,'current'):store[action]('current')
      tx.oncomplete=()=>{db.close();resolve(req.result)}
      tx.onabort=()=>{db.close();reject(tx.error)}
    }
  })
}
const asBase64=buffer=>btoa(String.fromCharCode(...new Uint8Array(buffer)))
async function signIn(credentials){
  let pair
  if(canRemember && !groupLogin && $('remember').checked){
    pair=await crypto.subtle.generateKey({name:'ECDSA',namedCurve:'P-256'},false,['sign','verify'])
    credentials.public_key=asBase64(await crypto.subtle.exportKey('raw',pair.publicKey))
  }
  let result
  try{result=await api('/login','POST',credentials)}
  catch(e){
    if(!pair || e.status!==503) throw e
    delete credentials.public_key
    pair=null
    result=await api('/login','POST',credentials)
    notice('Geräteanmeldung ist auf diesem Pi noch nicht verfügbar.')
  }
  token=sessionStorage.token=result.token
  try{
    if(pair && result.device) await deviceStore('put',{username:credentials.username,device:result.device,key:pair.privateKey})
    else await deviceStore('delete')
  }catch{notice('Anmeldung konnte auf diesem Gerät nicht gespeichert werden.')}
}
let resuming
async function restore(){
  const saved=await deviceStore('get').catch(()=>null)
  if(!saved) return false
  try{
    const {challenge}=await api('/health?device='+saved.device)
    const signed=await crypto.subtle.sign({name:'ECDSA',hash:'SHA-256'},saved.key,new TextEncoder().encode(challenge))
    const result=await api('/login','POST',{username:saved.username,password:'',device:saved.device,signature:asBase64(signed)})
    token=sessionStorage.token=result.token
    return true
  }catch(e){
    if(e.status!==401 && e.status!==400) throw e
    await deviceStore('delete').catch(()=>{})
    return false
  }
}
function notice(message) {
  const box=document.querySelector('output')
  box.textContent=message
  box.hidden=false
  clearTimeout(timer)
  timer=setTimeout(()=>box.hidden=true,6000)
}
let titleRevision='', titleUrl='', titleRequest=0
function clearTitleLogo(){
  titleRequest++
  titleRevision=''
  if(titleUrl) URL.revokeObjectURL(titleUrl)
  titleUrl=''
  $('pageTitle').classList.remove('groupTitle')
}
function groupTitle(){
  const title=$('pageTitle')
  const revision=model?.groupLogo || ''
  title.classList.add('groupTitle')
  if(title.dataset.name!==$('identity').textContent || !title.querySelector('span')){
    const name=document.createElement('span')
    name.textContent=title.dataset.name=$('identity').textContent
    title.replaceChildren(name)
  }
  if(revision===titleRevision) return
  const request=++titleRequest
  title.querySelector('img')?.remove()
  if(titleUrl) URL.revokeObjectURL(titleUrl)
  titleUrl=''
  titleRevision=revision
  if(!revision) return
  api('/me/logo').then(blob=>{
    if(request!==titleRequest || role!=='group') return
    const img=new Image()
    img.alt=''
    img.onload=()=>{if(request===titleRequest) title.prepend(img)}
    img.onerror=()=>{if(request===titleRequest) titleRevision=''}
    img.src=titleUrl=URL.createObjectURL(blob)
  }).catch(()=>{if(request===titleRequest) titleRevision=''})
}
function exit() {
  clearDisplayDraft()
  cancelDrag()
  resetPicks()
  logHistory=[]
  logStamp=''
  $('logRound').replaceChildren()
  drawLog()
  clearTitleLogo()
  $('morePlayback').open=false
  closeViewer()
  token=''
  role=''
  stamp=null
  userStamp=null
  refreshNumber++
  folder=folderHash=''
  clearGroups()
  cancelGroup()
  $('folderSelect').replaceChildren()
  $('files').accept=normalFiles
  $('dropTitle').textContent=dropLabel
  $('panel').hidden=true
  $('gallery').replaceChildren()
  $('users').replaceChildren()
  model=null
  $('passwordBox').close()
  $('passwordForm').reset()
  fanDirty=false
  localUpdateMessage=''
  $('gear').classList.remove('hasUpdate')
  $('systemTab').classList.remove('hasUpdate')
  $('mobileNav').classList.remove('hasUpdate')
  $('account').hidden=true
  $('account').open=false
  $('homeButton').hidden=true
  $('gear').hidden=true
  $('categories').hidden=true
  $('pageTitle').textContent='Bilderrahmen'
  document.title='Bilderrahmen'
  history.replaceState(null,'',location.pathname)
  $('identity').textContent=''
  $('visibleNetworks').length=1
  delete $('visibleNetworks').dataset.last
  wifiState=null
  clearBrand()
  $('joinWifi').reset()

  $('remoteForm').reset()
  remoteDirty=false

  $('newuser').reset()
  sessionStorage.removeItem('token')
  if(groupLogin) chooseLogin(false)
  $('login').hidden=false
  document.querySelector('main').hidden=$('logout').hidden=true
}
async function api(url, method='GET', data) {
  const headers={'X-Frame':['/login','/setup'].includes(url)?'login':token}
  let body=data
  if (data && !(data instanceof File)) {
    body=JSON.stringify(data)
    headers['Content-Type']='application/json'
  }
  const r=await fetch(url,{headers,method,body,keepalive:url==='/settings?section=display_fields'})
  const backendVersion=r.headers.get('X-Frame-Version')
  if(!updating && uiVersion && backendVersion && backendVersion!==uiVersion){
    location.reload()
    throw Error('Neue Version verfügbar. Dashboard wird neu geladen.')
  }
  if(r.status===401 && !updating && url!=='/login' && url!=='/setup' && !url.startsWith('/health')){
    if(token && headers['X-Frame']===token && url!=='/logout'){
      resuming??=restore().finally(()=>{resuming=null})
      await resuming
    }
    if(token && headers['X-Frame']!==token && method==='GET') return api(url)
    if(headers['X-Frame']===token) exit()
  }
  if (!r.ok) {
    const reason=(await r.json().catch(()=>({}))).detail
    throw Object.assign(Error(typeof reason==='string'?reason:'Aktion fehlgeschlagen ('+r.status+')'),{status:r.status})
  }
  return url==='/me/logo'||url.startsWith('/preview/')||(url.startsWith('/logo')&&method==='GET')?r.blob():r.json()
}
const run=fn=>async e=>{
  e?.preventDefault()
  try {await fn(e)} catch(err){notice(err.message)}
}
const viewer=$('viewer')
const phone=matchMedia('(max-width: 650px), (max-width: 960px) and (pointer: coarse)')
const stage=$('viewerStage'), track=$('viewerTrack')
const reduceMotion=matchMedia('(prefers-reduced-motion: reduce)')
const slides=new Map()
let viewed='', swipeStart=null, offset=0, sliding=null
function viewerTools(open){
  $('viewerTools').hidden=!open
  $('viewerMore').setAttribute('aria-expanded',String(open))
}
function discardSlide(name){
  const slide=slides.get(name)
  slides.delete(name)
  slide.node.remove()
  if(slide.url) URL.revokeObjectURL(slide.url)
}
function loadSlide(name){
  const node=document.createElement('div'), photo=new Image(), status=document.createElement('span')
  node.className='viewerSlide'
  photo.className='viewerPhoto'
  photo.alt=name
  status.className='viewerStatus'
  node.append(photo,status)
  track.append(node)
  const slide={node}
  slides.set(name,slide)
  const state=model.videos[name]
  status.textContent=state==='pending'?'Video wird vorbereitet …':
    state==='error'?'Konvertierung fehlgeschlagen':'Wird geladen …'
  if(state!=='pending' && state!=='error'){
    api('/preview/'+encodeURIComponent(name)+'?large=true&folder='+model.folder).then(blob=>{
      if(slides.get(name)!==slide) return
      photo.onload=()=>{status.textContent=state?'▶ Videovorschau':/[.]pdf$/i.test(name)?'PDF · Seite 1':''}
      photo.onerror=()=>{status.textContent='Keine Vorschau'}
      photo.src=slide.url=URL.createObjectURL(blob)
    }).catch(()=>{status.textContent='Keine Vorschau'})
  }
  return slide
}
const translate=value=>'translate3d('+value+'%,0,0)'
function resetPhoto(clear=true){
  if(sliding) sliding.cancel()
  sliding=null
  offset=0
  track.style.transform=translate(0)
  if(clear) for(const name of slides.keys()) discardSlide(name)
  swipeStart=null
  viewerTools(false)
}
function closeViewer(){
  if(viewer.open) viewer.close()
  resetPhoto()
  viewed=''
  $('viewerName').textContent=''
}
function showMedia(name,reload=false){
  const order=model?.settings.order || []
  const i=order.indexOf(name)
  if(!phone.matches || !['admin','upload','group'].includes(role) || i<0) return closeViewer()
  resetPhoto(reload)
  viewed=name
  $('viewerName').textContent=name
  $('viewerCount').textContent=(i+1)+' / '+order.length
  $('viewerPrev').disabled=i===0
  $('viewerNext').disabled=i===order.length-1
  if(!viewer.open) viewer.showModal()
  for(const key of slides.keys()){
    if(key!==name && key!==order[i-1] && key!==order[i+1]) discardSlide(key)
  }
  for(const delta of [0,-1,1]){
    const key=order[i+delta]
    if(!key) continue
    const {node}=slides.get(key)||loadSlide(key)
    node.style.transform=translate(delta*100)
    node.setAttribute('aria-hidden',String(delta!==0))
  }
}
function neighbor(delta){
  const order=model.settings.order
  return order[order.indexOf(viewed)+delta]
}
function stepMedia(delta){
  if(!viewer.open || sliding) return
  const target=neighbor(delta)
  const end=target?-100*delta:0
  const finish=()=>target && delta?showMedia(target):resetPhoto(false)
  if(reduceMotion.matches || offset===end || !track.animate) return finish()
  const motion=track.animate([{transform:translate(offset)},{transform:translate(end)}],
    {duration:Math.min(300,155+Math.abs(end-offset)*1.45),easing:'cubic-bezier(.22,.72,.24,1)',fill:'forwards'})
  sliding=motion
  motion.onfinish=()=>{if(sliding===motion) finish()}
}
$('viewerClose').onclick=closeViewer
viewer.oncancel=e=>{e.preventDefault();closeViewer()}
phone.addEventListener('change',closeViewer)
$('viewerMore').onclick=()=>viewerTools($('viewerTools').hidden)
$('viewerPrev').onclick=()=>stepMedia(-1)
$('viewerNext').onclick=()=>stepMedia(1)
$('viewerUpload').onclick=()=>{closeViewer();$('dropZone').click()}
$('viewerDelete').onclick=run(async()=>{
  const name=viewed
  if(!name || !confirm(name+' dauerhaft löschen?')) return
  closeViewer()
  await api('/image/'+encodeURIComponent(name)+'?folder='+model.folder,'DELETE')
  await refresh()
})
viewer.onkeydown=e=>{
  e.stopPropagation()
  if(e.key==='ArrowLeft') stepMedia(-1)
  if(e.key==='ArrowRight') stepMedia(1)
}
stage.onclick=()=>viewerTools(false)
stage.ontouchstart=e=>{
  if(sliding) return
  if(e.touches.length!==1 || window.visualViewport?.scale>1.01){
    resetPhoto(false)
    return
  }
  const point=e.touches[0]
  swipeStart={x:point.clientX,y:point.clientY,time:e.timeStamp,width:stage.clientWidth||1}
}
stage.ontouchmove=e=>{
  if(!swipeStart || e.touches.length!==1) return
  const dx=e.touches[0].clientX-swipeStart.x, dy=e.touches[0].clientY-swipeStart.y
  if(!swipeStart.horizontal){
    if(Math.max(Math.abs(dx),Math.abs(dy))<6) return
    if(Math.abs(dy)>=Math.abs(dx)){swipeStart=null;return}
    swipeStart.horizontal=true
    viewerTools(false)
  }
  if(reduceMotion.matches) return
  const raw=100*dx/swipeStart.width
  offset=neighbor(dx<0?1:-1)?Math.max(-100,Math.min(100,raw)):raw*.14
  track.style.transform=translate(offset)
}
stage.ontouchcancel=()=>{if(swipeStart){swipeStart=null;stepMedia(0)}}
stage.ontouchend=e=>{
  if(!swipeStart) return
  const {x,y,time,width}=swipeStart
  swipeStart=null
  const dx=e.changedTouches[0].clientX-x, dy=e.changedTouches[0].clientY-y
  const distance=Math.abs(dx)
  const flick=distance>24 && distance/Math.max(1,e.timeStamp-time)>.45
  const advance=distance>Math.abs(dy)*1.25 && (distance>width*.22 || flick)
  stepMedia(advance?(dx<0?1:-1):0)
}

const observer=new IntersectionObserver(entries=>{
  for (const {target:img,isIntersecting} of entries) if (isIntersecting) {
    observer.unobserve(img)
    api('/preview/'+encodeURIComponent(img.alt)+'?folder='+img.dataset.folder).then(blob=>{
      img.onload=()=>URL.revokeObjectURL(img.src)
      img.src=URL.createObjectURL(blob)
    }).catch(()=>img.alt='Keine Vorschau')
  }
})
function button(label,title,fn,disabled=false) {
  const b=document.createElement('button')
  b.textContent=label
  b.title=title
  b.disabled=disabled
  b.onclick=run(fn)
  return b
}
let userStamp=null
function renderUsers(users,current) {
  const snapshot=JSON.stringify([users,current])
  if(userStamp===snapshot) return
  $('users').replaceChildren()
  if(!users.length) $('users').textContent='Noch keine weiteren Benutzer angelegt.'
  for(const {username,role:oldRole} of users) {
    const self=username===current
    const path='/users/'+encodeURIComponent(username)
    const row=document.createElement('div')
    row.className='member'
    const name=document.createElement('strong')
    name.textContent=username+(self?' (du)':'')
    const select=document.createElement('select')
    select.setAttribute('aria-label','Rolle von '+username)
    select.add(new Option('User','upload'))
    select.add(new Option('Admin','admin'))
    select.value=oldRole
    select.onchange=run(async()=>{
      const next=select.value
      const title=next==='admin'?'Admin':'User'
      const hint=self?'Du wirst abgemeldet und verlierst deine Admin-Rechte.':'Das Konto wird abgemeldet.'
      if(!confirm(username+' die Rolle „'+title+'“ geben? '+hint)){
        select.value=oldRole
        return
      }
      select.disabled=true
      try {
        await api(path,'PATCH',{role:next})
        if(self){exit();notice('Rolle geändert. Bitte erneut anmelden.');return}
        await refresh()
        notice('Rolle geändert')
      } catch(error) {
        select.value=oldRole
        select.disabled=false
        throw error
      }
    })
    const remove=button('Entfernen','Konto löschen',async()=>{
      if(confirm('Konto '+username+' löschen? Die Medien bleiben erhalten.')) {
        await api(path,'DELETE')
        await refresh()
      }
    },self)
    row.append(name,select,remove)
    $('users').append(row)
  }
  userStamp=snapshot
}
let folder='', folderHash='', editing='', groupUrls=[], refreshNumber=0
const normalFiles=$('files').accept
function clearGroups(){
  for(const url of groupUrls) URL.revokeObjectURL(url)
  groupUrls=[]
  $('groupList').replaceChildren()
}
function cancelGroup(){
  if(groupSession?.url) URL.revokeObjectURL(groupSession.url)
  groupSession=null
  $('groupPreview').removeAttribute('src')
  $('groupDialog').close()
  $('groupStatus').textContent=''
  $('groupEdit').reset()
  editing=''
}
function positions(select,selected,event=false){
  select.replaceChildren()
  const labels={tl:'Oben links',tc:'Oben mittig',tr:'Oben rechts',bl:'Unten links',bc:'Unten mittig',br:'Unten rechts'}
  for(const [key,value] of Object.entries(labels)){
    if(key===model.logo?.corner || (!event && key.endsWith('c'))) continue
    select.add(new Option(value,key))
  }
  if([...select.options].some(option=>option.value===selected)) select.value=selected
}
function groupLogoControls(){
  const session=groupSession
  if(!session) return
  const file=$('groupLogo').files[0]
  const source=session.remove?null:file||model.folders[editing]?.logo||null
  $('groupRemove').hidden=$('groupPositionRow').hidden=$('groupPreview').hidden=!source
  $('groupPickLabel').hidden=!!source
  const action=source?'Bild ändern':'Logo hinzufügen'
  $('groupChange').title=action
  $('groupChange').setAttribute('aria-label',action)
  if(session.source===source) return
  session.source=source
  if(session.url) URL.revokeObjectURL(session.url)
  session.url=null
  const img=$('groupPreview')
  img.removeAttribute('src')
  if(!source) return
  const active=()=>session===groupSession && session.source===source
  const show=blob=>{
    if(active()){
      session.url=URL.createObjectURL(blob)
      img.src=session.url
    }
  }
  if(file) show(file)
  else api('/logo?folder='+editing).then(show).catch(()=>{
    if(active()){
      session.source=null
      $('groupStatus').textContent='Logo nicht verfügbar'
    }
  })
}
let groupSession=null
function editGroup(key){
  cancelGroup()
  editing=key
  groupSession={key,chain:Promise.resolve(),revision:0,token}
  const group=model.folders[key]
  $('groupName').value=group?.name||''
  groupLogoControls()
  positions($('groupPosition'),group?.corner)
  $('groupHeading').textContent=group?'Gruppe bearbeiten':'Gruppe anlegen'
  $('groupDialog').showModal()
  $('groupName').focus()
}
$('addGroup').onclick=()=>editGroup('new')
$('cancelGroup').onclick=cancelGroup
$('groupDialog').onkeydown=e=>e.stopPropagation()
$('groupDialog').oncancel=e=>{e.preventDefault();$('groupName').blur();cancelGroup()}
function saveGroup(){
  const session=groupSession
  if(!session) return
  const name=$('groupName').value.trim(), removeLogo=!!session.remove
  const file=removeLogo?null:$('groupLogo').files[0]
  const corner=$('groupPosition').value
  if(!name){
    $('groupStatus').textContent='Gruppennamen eingeben'
    return
  }
  const revision=++session.revision
  $('groupStatus').textContent='Speichert …'
  session.chain=session.chain.then(async()=>{
    if(token!==session.token || role!=='admin' || revision!==session.revision) return
    const logo=file && file!==session.uploaded?file:null
    const payload=new File([JSON.stringify({name,removeLogo})+'\n',logo||''],'group.bin',{type:'application/octet-stream'})
    if(payload.size>8*1024*1024) throw Error('Logo zu groß (maximal 8 MiB inkl. Gruppendaten)')
    const result=await api('/logo?folder='+session.key+'&corner='+corner,'PUT',payload)
    session.key=result.folder
    if(logo) session.uploaded=logo
    if(groupSession===session){
      editing=result.folder
      $('groupHeading').textContent='Gruppe bearbeiten'
      if(file && $('groupLogo').files[0]===file) $('groupLogo').value=''
    }
    await refresh()
    if(groupSession===session && revision===session.revision){
      session.remove=false
      groupLogoControls()
      $('groupStatus').textContent='Gespeichert'
    }
  }).catch(error=>{
    if(groupSession===session && revision===session.revision){
      session.remove=false
      $('groupLogo').value=''
      groupLogoControls()
      $('groupStatus').textContent=error.message
    }
    else if(session.token===token) notice(error.message)
  })
}
$('groupName').onchange=saveGroup
$('groupName').oninput=()=>{$('groupStatus').textContent=''}
$('groupChange').onclick=()=>$('groupLogo').click()
$('groupLogo').onchange=()=>{
  if(!$('groupLogo').files.length) return
  groupSession.remove=false
  groupLogoControls()
  saveGroup()
}
$('groupRemove').onclick=()=>{
  if(!confirm('Gruppenlogo löschen?')) return
  $('groupLogo').value=''
  groupSession.remove=true
  groupLogoControls()
  saveGroup()
}
$('groupPosition').onchange=saveGroup
$('groupEdit').onsubmit=e=>{e.preventDefault();$('groupName').blur()}
function eventAlphaLabel(){
  const value=$('eventAlpha').value+' %'
  $('eventAlphaValue').textContent=value
  $('eventAlpha').setAttribute('aria-valuetext',value)
}
$('eventAlpha').oninput=eventAlphaLabel
function programFields(){
  $('eventColor').value=model.settings.event_background||'#000000'
  $('eventAlpha').value=model.settings.event_transparency??35
  eventAlphaLabel()
  $('eventTitle').value=model.settings.event_name
  positions($('eventPosition'),model.settings.event_position,true)
  $('noticeSeconds').value=model.settings.announcement_seconds
}
function renderFolders(data){
  const hash=JSON.stringify([data.folders,data.logo?.corner])
  if(hash!==folderHash){
    folderHash=hash
    clearGroups()
    $('folderSelect').replaceChildren()
    const groups=Object.entries(data.folders).filter(([,meta])=>meta.group)
    $('addGroup').disabled=groups.length>=6
    for(const [key,meta] of Object.entries(data.folders)){
      $('folderSelect').add(new Option(meta.name,key))
      if(!meta.group) continue
      const row=document.createElement('div')
      row.className='groupRow'
      const name=document.createElement('strong'), icon=new Image()
      name.textContent=meta.name
      icon.alt=''
      if(meta.logo) row.append(icon)
      else row.classList.add('noLogo')
      row.append(name,button('Bearbeiten','Gruppe bearbeiten',()=>editGroup(key)),
        button('Löschen','Gruppe entfernen',async()=>{
          if(!confirm('Gruppe „'+meta.name+'“ und Login löschen? Die Medien werden lokal archiviert.')) return
          await api('/logo?folder='+key,'DELETE')
          if(folder===key) folder=''
          cancelGroup()
          await refresh()
        }))
      $('groupList').append(row)
      if(!meta.logo) continue
      api('/logo?folder='+key).then(blob=>{
        if(!row.isConnected) return
        const url=URL.createObjectURL(blob)
        groupUrls.push(url)
        icon.src=url
      }).catch(()=>{})
    }
    positions($('eventPosition'),$('eventPosition').value,true)
    if(editing){positions($('groupPosition'),$('groupPosition').value);groupLogoControls()}
  }
  $('folderSelect').value=folder
}
$('folderSelect').onchange=run(async()=>{
  const requested=$('folderSelect').value
  if(zone.disabled){$('folderSelect').value=folder;return}
  closeViewer()
  const prior=folder
  cancelDrag()
  resetPicks()
  folder=requested
  $('mediaTools').inert=$('panel').inert=zone.disabled=true
  try{
    await refresh()
    $('gallery').scrollTop=0
  }catch(e){folder=prior;$('folderSelect').value=prior;throw e}
  finally{$('mediaTools').inert=$('panel').inert=zone.disabled=false}
})
const picks=new Map()
let selectedFolder='', removing=false, sorting=false
function updatePicks(){
  $('deleteMarked').disabled=!picks.size || removing || sorting
}
function resetPicks(){
  picks.clear()
  $('deleteBox').close()
  updatePicks()
}
function selectMedia(card,name,data){
  const area=document.createElement('label')
  area.className='pickMedia'
  const box=document.createElement('input')
  box.type='checkbox'
  box.checked=picks.has(name)
  box.setAttribute('aria-label',name+' markieren')
  box.onchange=()=>{
    if(box.checked) picks.set(name,data.images[name])
    else picks.delete(name)
    updatePicks()
  }
  area.append(box)
  card.append(area)
}
$('deleteMarked').onclick=()=>{
  if(!picks.size || folder!==selectedFolder || removing || sorting) return
  const destination=folder, files=[...picks], session=token
  $('deleteQuestion').textContent=files.length===1?'Soll 1 Bild gelöscht werden?':'Sollen '+files.length+' Bilder gelöscht werden?'
  $('deleteBox').showModal()
  $('confirmMarked').onclick=run(async()=>{
    $('deleteBox').close()
    if(destination!==folder || token!==session || removing) return
    removing=true
    updatePicks()
    $('library').inert=true
    let done=0
    try{
      for(const [name,revision] of files){
        if(token!==session || folder!==destination) break
        await api('/image/'+encodeURIComponent(name)+'?folder='+destination+'&revision='+encodeURIComponent(revision),'DELETE')
        picks.delete(name)
        done++
      }
    }catch(error){
      notice(done+' von '+files.length+' gelöscht · '+error.message)
    }finally{
      removing=false
      $('library').inert=false
      updatePicks()
      if(token===session){stamp=null;await refresh()}
    }
  })
}
$('cancelMarked').onclick=()=>$('deleteBox').close()

async function moveEvent(data,from,to){
  if(sorting || removing || folder!=='event' || !['admin','upload'].includes(role) || from===to || to<0 || to>=data.settings.order.length) return
  const order=data.settings.order.slice()
  order.splice(to,0,order.splice(from,1)[0])
  sorting=true
  updatePicks()
  try{
    await api('/settings?section=order&folder=event','PUT',{...data.settings,order})
    await refresh()
  }catch(error){notice(error.message)}
  finally{sorting=false;updatePicks()}
}
let cancelDrag=()=>{}
function eventDrag(card,img,data,index){
  const grip=button('⠿','Verschieben',()=>{})
  grip.className='dragHandle'
  grip.setAttribute('aria-label',data.settings.order[index]+' verschieben')
  grip.onkeydown=e=>{
    if(e.key!=='ArrowLeft' && e.key!=='ArrowRight') return
    e.preventDefault()
    moveEvent(data,index,index+(e.key==='ArrowRight'?1:-1))
  }
  card.append(grip)
  img.draggable=false
  const gallery=$('gallery')
  card.onpointerdown=e=>{
    if(sorting || removing || !e.isPrimary || e.button!==0 ||
       (e.target!==grip && e.target!==img && !(e.pointerType==='mouse' && e.target.classList.contains('mobileTile')))) return
    const id=e.pointerId
    let x=e.clientX,y=e.clientY,ghost,dest,frame
    function paint(){
      ghost.style.transform='translate3d('+(x-48)+'px,'+(y-36)+'px,0)'
      const rect=gallery.getBoundingClientRect()
      if(x>=rect.left && x<=rect.right && y>=rect.top && y<=rect.bottom){
        if(y<rect.top+36) gallery.scrollTop-=9
        else if(y>rect.bottom-36) gallery.scrollTop+=9
      }
      const hit=document.elementFromPoint(x,y)?.closest('#gallery article')
      if(dest!==hit){
        dest?.classList.remove('dropTarget')
        dest=hit
        if(dest!==card) dest?.classList.add('dropTarget')
      }
    }
    function scroll(){paint();frame=requestAnimationFrame(scroll)}
    function move(ev){
      if(ev.pointerId!==id) return
      x=ev.clientX;y=ev.clientY
      if(ghost || Math.hypot(x-e.clientX,y-e.clientY)<6) return
      ghost=document.createElement('canvas')
      ghost.width=192
      ghost.height=144
      if(img.naturalWidth){
        const scale=Math.min(192/img.naturalWidth,144/img.naturalHeight)
        const w=img.naturalWidth*scale,h=img.naturalHeight*scale
        ghost.getContext('2d').drawImage(img,(192-w)/2,(144-h)/2,w,h)
      }
      ghost.className='dragGhost'
      document.body.append(ghost)
      card.classList.add('moving')
      scroll()
    }
    function finish(ev){
      if(ev && ev.pointerId!==id) return
      if(ghost && ev?.type==='pointerup'){x=ev.clientX;y=ev.clientY;paint()}
      const to=Array.from(gallery.children).indexOf(dest)
      cancelAnimationFrame(frame)
      ghost?.remove()
      dest?.classList.remove('dropTarget')
      card.classList.remove('moving')
      card.onpointermove=card.onpointerup=card.onpointercancel=card.onlostpointercapture=null
      cancelDrag=()=>{}
      if(ghost && ev?.type==='pointerup') moveEvent(data,index,to)
    }
    cancelDrag=()=>finish()
    card.onpointermove=move
    card.onpointerup=card.onpointercancel=card.onlostpointercapture=finish
    card.setPointerCapture(id)
  }
}
async function refresh(full=false) {
  const turn=++refreshNumber
  const session=token
  const identity=await api('/me')
  if(!session||!token||turn!==refreshNumber) return
  if(session!==token) return refresh(full)
  role=identity.role
  $('device').textContent='v'+identity.version+' / by Andy Zwoyczyk'
  bar('library',identity.storage)
  $('openPassword').hidden=role==='group'
  $('identity').textContent=identity.username
  $('account').hidden=false
  $('deleteMarked').hidden=!['admin','upload','group'].includes(role)
  $('panel').hidden=false
  $('folderSelect').hidden=role==='group'
  if(role==='group') folder=identity.folder
  let data
  try{data=await api('/manage?folder='+folder)}
  catch(e){
    if(turn===refreshNumber && role!=='group' && folder && e.status===404){folder='';return refresh(full)}
    throw e
  }
  if(turn!==refreshNumber || data.folder!==folder) return
  if(session!==token) return refresh(full)
  model=data
  $('files').accept=normalFiles+(folder==='notices'?',.pdf':'')
  $('dropTitle').textContent=folder==='notices'?'Fotos, Videos und PDFs hier ablegen':dropLabel
  $('login').hidden=true
  document.querySelector('main').hidden=$('logout').hidden=false
  if(role==='group'){
    if(full) showPage()
    else groupTitle()
  }else if(role==='upload'){
    const hash=JSON.stringify(data.folders)
    if(folderHash!==hash){
      folderHash=hash
      $('folderSelect').replaceChildren(...Object.entries(data.folders).map(([id,f])=>new Option(f.name,id)))
    }
    $('folderSelect').value=folder
    if(full) showPage()
  }else{
    renderFolders(data)
    renderRemote(data.remote)
    $('hdmiStatus').textContent=data.hdmi || 'Keine Rückmeldung vom Kiosk'
    $('hardware').textContent=[data.hostname,'Version '+data.version,
      data.temperature!=null?'CPU '+data.temperature.toLocaleString('de-DE')+' °C':'',
      data.rpm!=null?'Lüfter '+data.rpm.toLocaleString('de-DE')+' U/min':''].filter(Boolean).join(' · ')
    renderUsers(data.users,identity.username)
    if(data.release?.newer && localUpdateMessage.startsWith('Keine neue Version')) localUpdateMessage=''
    const stale=data.release?.newer && data.update?.startsWith('Keine neue Version')
    $('status').textContent=localUpdateMessage||(stale?'':data.update)
    renderRelease(data.release)
    if (full) {
      $('hostname').value=data.hostname
      showPage()
      for(const [key,value] of Object.entries(data.settings)) if($(key)) $(key).value=value
      backgroundControls()
    }
  }
  const order=data.settings.order
  const hash=JSON.stringify([folder,order,data.images,data.videos])
  if (hash===stamp) return
  stamp=hash
  if(viewer.open) showMedia(viewed,true)
  cancelDrag()
  if(selectedFolder!==data.folder) resetPicks()
  selectedFolder=data.folder
  for(const [name,version] of picks) if(data.images[name]!==version) picks.delete(name)
  updatePicks()
  observer.disconnect()
  const scrollTop=$('gallery').scrollTop
  $('gallery').replaceChildren()
  $('count').textContent=order.length?order.length+' Medien':folder==='notices'?'Fotos, Videos oder PDFs hinzufügen':'Noch keine Medien'
  order.forEach((name,i)=>{
    const card=document.createElement('article')
    const img=document.createElement('img')
    if(/[.]pdf$/i.test(name)) img.className='pdfThumb'
    img.alt=name
    img.dataset.folder=data.folder
    const caption=document.createElement('strong')
    caption.textContent=(i+1)+' · '+name
    caption.title=name
    const label=document.createElement('small')
    label.textContent=/[.]pdf$/i.test(name)?'PDF':({ready:'▶ Video',pending:'Wird vorbereitet …',error:'Konvertierung fehlgeschlagen'})[data.videos[name]]||'Foto'
    card.append(img,caption,label)
    const deleteOne=button('Löschen','Datei löschen',async()=>{
        if(confirm(name+' dauerhaft löschen?')) {
          await api('/image/'+encodeURIComponent(name)+'?folder='+model.folder,'DELETE')
          await refresh()
        }
      })
    const tile=button('',name,()=>showMedia(name))
    tile.className='mobileTile'
    tile.setAttribute('aria-label','Vorschau öffnen · '+name)
    const state=/[.]pdf$/i.test(name)?'pdf':data.videos[name]
    if(state){
      const badge=document.createElement('span')
      badge.textContent=({pdf:'PDF',ready:'▶',pending:'In Arbeit',error:'Fehler'})[state]
      tile.append(badge)
    }
    selectMedia(card,name,data)
    if(data.folder==='event' && ['admin','upload'].includes(role)) eventDrag(card,img,data,i)
    card.insertBefore(tile,caption)
    card.append(deleteOne)
    $('gallery').append(card)
    if (!['pending','error'].includes(data.videos[name])) observer.observe(img)
  })
  $('gallery').scrollTop=scrollTop
}
$('login').onsubmit=run(async()=>{
  const credentials={username:$('username').value.trim().normalize('NFC')}
  if(!groupLogin) credentials.password=$('pass').value
  if (!$('first').hidden) {
    await api('/setup','POST',{...credentials,code:$('code').value})
    $('code').value=''
    showSetup(false)
  }
  history.replaceState(null,'',location.pathname)
  await signIn(credentials)
  $('pass').value=''
  await refresh(true)
})
$('logout').onclick=run(async()=>{
  await flushDisplay()
  await deviceStore('delete').catch(()=>{})
  try{await api('/logout','POST')}finally{exit()}
})
$('refresh').onclick=run(()=>refresh())
const zone=$('dropZone')
const dropLabel=$('dropTitle').textContent
zone.onclick=()=>$('files').click()
function highlightDrop(active){
  zone.classList.toggle('dragging',active)
  $('dropTitle').textContent=active?'Loslassen zum Hochladen':folder==='notices'?'Fotos, Videos und PDFs hier ablegen':dropLabel
}
for(const type of ['dragover','drop']) document.addEventListener(type,event=>{
  const data=event.dataTransfer
  if(!data || !Array.from(data.types).includes('Files')) return
  event.preventDefault()
  const inside=zone.contains(event.target) && role && !zone.disabled
  highlightDrop(type==='dragover' && !!inside)
  if(type==='dragover') data.dropEffect=inside?'copy':'none'
  else if(inside) uploadFiles(Array.from(data.files))
})
zone.ondragleave=()=>highlightDrop(false)
$('files').onchange=()=>{
  const files=Array.from($('files').files)
  $('files').value=''
  return uploadFiles(files)
}
async function uploadFiles(files){
  if(zone.disabled || !role) return
  if(!files.length) return notice('Bitte einzelne Dateien auswählen.')
  const session=token, destination=folder, errors=[], added=new Set()
  const extensions=$('files').accept.split(',')
  $('folderSelect').disabled=$('viewerUpload').disabled=zone.disabled=true
  try {
    for(const [i,file] of files.entries()){
      if(session!==token) return
      if(!extensions.some(ext=>file.name.toLowerCase().endsWith(ext))){
        errors.push(file.name+' – Format nicht unterstützt')
        continue
      }
      if(['admin','upload'].includes(role) && (model.settings.order.includes(file.name) || added.has(file.name)) &&
          !confirm(file.name+' ersetzen?')) continue
      notice('Upload '+(i+1)+' / '+files.length+' · '+file.name)
      try {
        await api('/image/'+encodeURIComponent(file.name)+'?folder='+destination,'PUT',file)
        added.add(file.name)
      } catch(e){errors.push(file.name+' – '+e.message)}
    }
    if(session!==token) return
    await refresh()
    if(errors.length) alert(errors.join('\n'))
    else notice(added.size?'Upload abgeschlossen':'Keine Dateien hochgeladen')
  } catch(err){notice(err.message)}
  finally {$('folderSelect').disabled=$('viewerUpload').disabled=zone.disabled=false}
}
function backgroundControls(){
  for(const key of ['blur','dim','feather']){
    $(key+'Value').textContent=$(key).value+(key==='blur'?' px':' %')
    $(key).disabled=$('backdrop').value!=='soft'
  }
}
for(const key of ['backdrop','blur','dim','feather']) $(key).oninput=backgroundControls
$('morePlayback').addEventListener('invalid',()=>{$('morePlayback').open=true},true)
const displayKeys={eventTitle:'event_name',eventColor:'event_background',eventPosition:'event_position',
  eventAlpha:'event_transparency',noticeSeconds:'announcement_seconds'}
const displayForm=$('settings')
let displayTimer, displayChain=Promise.resolve(), displayDraft=new Map(), displayBusy=0
function clearDisplayDraft(){
  clearTimeout(displayTimer)
  displayDraft=new Map()
  displayBusy=0
  $('displayStatus').textContent=''
}
function flushDisplay(){
  clearTimeout(displayTimer)
  if(!displayDraft.size || !token || role!=='admin') return displayChain
  const draft=displayDraft
  const patch=Object.fromEntries(draft)
  draft.clear()
  displayBusy++
  $('displayStatus').textContent='Speichert …'
  displayChain=displayChain.then(async()=>{
    if(draft!==displayDraft || role!=='admin') return
    try{
      const saved=await api('/settings?section=display_fields','PUT',patch)
      if(draft!==displayDraft) return
      if(!saved || typeof saved!=='object') throw Error('Bitte Dashboard neu laden')
      Object.assign(model.settings,saved)
      if(displayBusy===1 && !draft.size) $('displayStatus').textContent=displayForm.matches(':invalid')?'Eingabe prüfen':'Gespeichert'
    }catch(error){
      if(draft!==displayDraft) return
      $('displayStatus').textContent='Nicht gespeichert'
      notice('Anzeige nicht gespeichert · '+error.message)
      for(const [key,value] of Object.entries(patch)){
        const control=displayForm.querySelector('#'+(Object.keys(displayKeys).find(k=>displayKeys[k]===key)||key))
        if(control && control.value.trim()===String(value) && !draft.has(key)){
          control.value=model.settings[key]
        }
      }
      eventAlphaLabel()
      backgroundControls()
    }finally{if(draft===displayDraft) displayBusy--}
  })
  return displayChain
}
function editDisplay(e){
  const field=e.target
  if(!field.matches('select,input') || !model || role!=='admin' || e.isComposing) return
  const key=displayKeys[field.id]||field.id
  if(!Object.hasOwn(model.settings,key)) return
  if(!field.validity.valid){
    displayDraft.delete(key)
    $('displayStatus').textContent='Eingabe prüfen'
    if(e.type==='change') field.reportValidity()
    return
  }
  const value=field.value.trim()
  const typed=typeof model.settings[key]==='number'?Number(value):
    typeof model.settings[key]==='boolean'?value==='true':value
  if(e.type==='input' && field.tagName==='SELECT') return
  displayDraft.set(key,typed)
  clearTimeout(displayTimer)
  if(e.type==='change') flushDisplay()
  else{
    $('displayStatus').textContent='…'
    displayTimer=setTimeout(flushDisplay,400)
  }
}
displayForm.addEventListener('input',editDisplay)
displayForm.addEventListener('change',editDisplay)
displayForm.onsubmit=e=>{e.preventDefault();flushDisplay()}
document.addEventListener('visibilitychange',()=>{if(document.hidden) flushDisplay()})
window.addEventListener('pagehide',flushDisplay)
$('openPassword').onclick=()=>{
  $('account').open=false
  $('passwordForm').reset()
  $('passwordUser').textContent=$('identity').textContent
  $('passError').textContent=''
  $('passwordBox').showModal()
}
$('passCancel').onclick=()=>$('passwordBox').close()
$('passwordBox').onclose=()=>$('passwordForm').reset()
$('passwordForm').onsubmit=async e=>{
  e.preventDefault()
  const send=e.currentTarget.querySelector('button.primary')
  const password=$('newPassword').value, repeat=$('repeatPassword').value
  if(password!==repeat){$('passError').textContent='Die neuen Passwörter stimmen nicht überein.';return}
  send.disabled=true
  try {
    await api('/me/password','POST',{current:$('currentPass').value,password,repeat})
    await deviceStore('delete').catch(()=>{})
    exit()
    notice('Passwort geändert. Bitte erneut anmelden.')
  } catch(err){$('passError').textContent=err.message}
  finally {send.disabled=false}
}
for (const b of document.querySelectorAll('[data-action]')) b.onclick=run(async()=>{
  const action=b.dataset.action
  if(action==='update') return startUpdate()
  if(!confirm(b.textContent+'?')) return
  await api('/system/'+action,'POST',{password:$(action)?.value||''})
  notice('Aktion ausgeführt')
  if(action==='hostname') await refresh()
})
let groupLogin=false
function chooseLogin(group){
  groupLogin=group && !$('loginMode').hidden
  $('groupMode').setAttribute('aria-pressed',String(groupLogin))
  $('regularMode').setAttribute('aria-pressed',String(!groupLogin))
  $('loginLabel').textContent=groupLogin?'Gruppenname':'Benutzername'
  $('username').value=''
  $('username').autocomplete=groupLogin?'off':'username'
  $('pass').value=''
  $('pass').required=!groupLogin
  $('loginPassword').hidden=$('pass').disabled=groupLogin
  $('rememberRow').hidden=groupLogin || !canRemember
}
$('regularMode').onclick=()=>chooseLogin(false)
$('groupMode').onclick=()=>chooseLogin(true)
function showSetup(required) {
  $('first').hidden=!required
  $('code').required=required
  $('pass').autocomplete=required?'new-password':'current-password'
  $('heading').textContent=required?'Administrator einrichten':'Anmelden'
  $('submitLogin').textContent=required?'Admin anlegen':'Anmelden'
  $('pass').placeholder=required?'Mindestens 12 Zeichen':''
}
$('newuser').onsubmit=run(async()=>{
  await api('/users','POST',{username:$('newname').value.trim(),password:$('newpass').value,role:$('newrole').value})
  $('newuser').reset()
  await refresh()
  notice('Benutzer angelegt')
})
run(async()=>{
  const setup=await api('/setup')
  $('loginMode').hidden=setup.required || !setup.groups
  showSetup(setup.required)
  if(token || await restore()) await refresh(true)
})().finally(()=>document.documentElement.classList.add('appReady'))
setInterval(()=>{if(!removing && !sorting && !updating && token && role && !document.hidden) refresh().catch(()=>{})},7000)

let wifiState, querying=false
async function wifiRefresh() {
  if(role!=='admin' || $('network').hidden || querying) return
  querying=true
  try {
    const s=await api('/wifi')
    if(role!=='admin') return
    wifiState=s
    $('wifiStatus').textContent=[s.hotspot?'Einrichtungsmodus':s.ssid?'WLAN verbunden':'WLAN getrennt',
      s.ssid, s.signal==null?'':s.signal+' %', s.ip.join(', '), 'Gerät · '+model.hostname+'.local',
      'Adressen · '+s.addresses.join(', ')].filter(Boolean).join('  ·  ')
    $('wifiMessage').textContent=s.message
    $('enableAP').disabled=s.hotspot
    const list=$('visibleNetworks')
    if(list.dataset.last!==JSON.stringify(s.networks)) {
      list.length=1
      for(const [name,strength] of s.networks) list.add(new Option(name+' · '+strength+' %',name))
      list.dataset.last=JSON.stringify(s.networks)
    }
  } catch(e) { $('wifiStatus').textContent=e.message }
  finally {querying=false}
}
async function wifiSend(action,data={}) {
  const hints={
    scan:'Während der Suche wird der Hotspot kurz getrennt. Danach erneut mit Bilderrahmen-Setup verbinden.',
    connect:'Nach erfolgreicher Verbindung ersetzt dieses WLAN das bisherige. Bei Erfolg mit dem Ziel-WLAN verbinden und http://'+model.hostname+'.local öffnen. Bei Fehler kommt der Hotspot zurück.',

    hotspot:'Standort-WLAN trennen und Bilderrahmen-Setup starten?',

  }
  if((action!=='scan'||wifiState?.hotspot) && !confirm(hints[action]||hints.connect)) return
  await api('/wifi/'+action,'POST',data)
  $('wifiKey').value=''
  $('wifiMessage').textContent='Auftrag angenommen. '+(hints[action]||hints.connect)
  notice('WLAN-Auftrag angenommen')
  setTimeout(wifiRefresh,4500)
}

$('visibleNetworks').onchange=e=>{$('ssid').value=e.target.value}
$('scan').onclick=run(()=>wifiSend('scan'))
$('enableAP').onclick=run(()=>wifiSend('hotspot'))
$('joinWifi').onsubmit=run(()=>wifiSend('connect',{ssid:$('ssid').value,password:$('wifiKey').value,hidden:$('hiddenWifi').value==='yes'}))

setInterval(wifiRefresh,12000)

let remoteDirty=false,remoteSaving=false
function renderRemote(info){
  if(!info) return
  const labels={
    missing:'Fernzugriffsdienst noch nicht eingerichtet.',
    stopped:'Fernzugriffsdienst nicht erreichbar.',
    disabled:'Deaktiviert',
    starting:'Verbindung wird aufgebaut …',
    connected:'Verbunden',
    rejected:'Anmeldung am Vermittlungsserver abgelehnt. Schlüssel und Caddy-Freigabe prüfen.',
    offline:'Server nicht erreichbar. Neuer Versuch folgt automatisch.'
  }
  $('remoteState').dataset.state=info.state
  $('remoteState').textContent=labels[info.state]||'Status unbekannt'
  $('remoteServer').textContent=info.host?'https://'+info.host:''
  $('remoteEdit').hidden=!info.editable
  $('remoteEnabled').disabled=!info.editable||remoteSaving
  if(!remoteDirty) $('remoteEnabled').checked=info.enabled
  $('remoteKey').placeholder=info.configured?'Gespeichert · leer lassen zum Beibehalten':'64 Zeichen'
  $('remoteKey').required=$('remoteEnabled').checked&&!info.configured
}
$('remoteForm').oninput=()=>{
  remoteDirty=true
  renderRemote(model.remote)
}
$('remoteForm').onsubmit=run(async()=>{
  if(remoteSaving || !model.remote.editable)return
  remoteSaving=true
  const key=$('remoteKey').value.trim()
  const enabled=$('remoteEnabled').checked
  $('remoteKey').value=''
  $('remoteKey').disabled=$('remoteSave').disabled=$('remoteEnabled').disabled=true
  const session=token
  try{
    const info=await api('/remote','PUT',{enabled,key})
    if(session!==token || !model)return
    remoteDirty=false
    model.remote=info
    notice('Fernzugriff gespeichert')
  }finally{
    remoteSaving=false
    $('remoteKey').disabled=$('remoteSave').disabled=false
    if(model)renderRemote(model.remote)
  }
})

let logBusy=false, logHistory=[], logStamp=''
const logDate=ms=>new Date(ms).toLocaleString('de-DE',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'})
function logText(tag,value){
  const node=document.createElement(tag)
  node.textContent=value
  return node
}
function drawLog(){
  const r=logHistory.find(row=>String(row.id)===$('logRound').value)||logHistory[0]
  const list=$('logEntries'), summary=$('logSummary'), audit=$('logAudit')
  list.replaceChildren()
  audit.replaceChildren()
  $('logRound').hidden=!r
  if(!r){summary.textContent='Noch keine Wiedergaben';return}
  const files=new Map(), seen=new Map(), notices=new Map(), issues=[]
  let expected=0, shown=0
  for(const [id,folder,name,page,target] of r.plan){
    files.set(id,{folder,name,page,target})
    expected+=target
  }
  for(const event of r.events){
    const file=files.get(event.item)
    if(!file){issues.push('Unbekannter Eintrag');continue}
    const {folder,name,page,target}=file
    const skip=event.kind==='skip', failed=event.kind==='failed'
    const count=(seen.get(event.item)||0)+(skip||failed?0:1)
    seen.set(event.item,count)
    if(!skip && !failed) shown++
    const line=document.createElement('li')
    const label=name+(page?' · S. '+page:'')
    const title=logText('span',label)
    title.append(logText('small',folder+(target>1?' · '+count+'/'+target:'')))
    const duration=event.duration==null?(r.status==='live'?'läuft':'–'):
      (event.duration/1000).toLocaleString('de-DE',{minimumFractionDigits:1,maximumFractionDigits:1})+' s'
    if(skip||failed||count>target) line.className='logProblem'
    line.append(logText('time',new Date(event.at).toLocaleTimeString('de-DE')),title,
      logText('strong',skip?'Übersprungen':failed?'Fehler · '+duration:duration))
    list.append(line)
    if(skip||failed) issues.push(folder+' / '+label+' · Fehler')
  }
  for(const [id,{folder,name,page,target}] of files){
    const count=seen.get(id)||0
    if(target===3){
      const counts=notices.get(name)||[]
      counts.push(count)
      notices.set(name,counts)
    }
    if(count>target || (count<target && r.status!=='live'))
      issues.push(folder+' / '+name+(page?' · S. '+page:'')+' · '+count+'/'+target)
  }
  summary.textContent=r.mode+' · '+shown+' / '+expected+' Anzeigen'+
    (r.status==='done' && !issues.length?' · Vollständig':issues.length?' · Abweichungen':'')
  for(const [name,counts] of notices)
    audit.append(logText('span',name+' · '+Math.min(...counts)+'/3'))
  for(const issue of new Set(issues)){
    const row=logText('span',issue)
    row.className='logProblem'
    audit.append(row)
  }
}
$('logRound').onchange=drawLog
async function refreshLog(){
  if(logBusy || role!=='admin' || $('protocol').hidden || document.hidden) return
  const login=token
  logBusy=true
  try{
    const rows=await api('/manage?history=true')
    if(login!==token || !Array.isArray(rows)) return
    const stamp=JSON.stringify(rows)
    if(stamp===logStamp) return
    const follow=String(logHistory[0]?.id)===$('logRound').value
    const chosen=$('logRound').value
    logHistory=rows
    logStamp=stamp
    const states={live:'Läuft',done:'Beendet',interrupted:'Abgebrochen'}
    $('logRound').replaceChildren(...rows.map(r=>new Option(
      '#'+r.id+' · '+logDate(r.started)+' · '+states[r.status],r.id)))
    if(!follow && rows.some(r=>String(r.id)===chosen)) $('logRound').value=chosen
    drawLog()
  }catch{if(login===token){logStamp='';$('logSummary').textContent='Protokoll nicht erreichbar'}}
  finally{logBusy=false}
}
setInterval(refreshLog,5000)
const titles={protocol:'Protokoll',library:'Mediathek',settings:'Anzeige',branding:'Logo',collections:'Gruppen',members:'Benutzer',system:'Gerät',network:'Netzwerk'}
for(const tab of $('categories').children) {
  $('settingsPage').add(new Option(tab.textContent,tab.dataset.page))
}
$('settingsPage').onchange=e=>{location.hash=e.target.value}
function showPage(){
  if(!role) return
  const hash=location.hash.slice(1)
  const page=role==='admin'?(Object.hasOwn(titles,hash)?hash:'library'):'library'
  for(const name of Object.keys(titles)) $(name).hidden=name!==page
  $('account').open=false
  closeViewer()
  const library=page==='library'
  $('homeButton').hidden=library
  $('gear').hidden=!library||role!=='admin'
  $('categories').hidden=library
  if(!library){
    $('settingsPage').value=page
    $(page).scrollTop=0
  }
  for (const tab of $('categories').children) tab.setAttribute('aria-current',tab.dataset.page===page?'page':'false')
  if(role==='group') groupTitle()
  else $('pageTitle').textContent=library?'Mediathek':'Einstellungen'
  document.title=titles[page]+' · Bilderrahmen'
  $('pageTitle').focus({preventScroll:true})
  window.scrollTo(0,0)
  if(page==='network') wifiRefresh()
  else {
    $('remoteKey').value=''
    remoteDirty=false
    if(model?.remote)renderRemote(model.remote)
  }
  if(page==='system') refreshDevice()
  if(page==='protocol') refreshLog()
  if(page!=='settings') flushDisplay()
  else if(!displayBusy && !displayDraft.size){
    for(const [key,value] of Object.entries(model.settings)) if($(key)) $(key).value=value
    backgroundControls()
    programFields()
  }
  if(page!=='collections') cancelGroup()
  if(page==='branding') run(loadBrand)()
}
for(const b of document.querySelectorAll('[data-page]')) b.onclick=()=>{
  if(role!=='admin')return
  if(location.hash==='#'+b.dataset.page) showPage()
  else location.hash=b.dataset.page
}
window.addEventListener('hashchange',showPage)
document.addEventListener('click',e=>{if(!$('account').contains(e.target)) $('account').open=false})
document.addEventListener('keydown',e=>{if(e.key==='Escape'){if($('account').open) $('account').open=false;else if(role==='admin') location.hash='library'}})
const colorPreference=window.matchMedia('(prefers-color-scheme: light)')
const choices=document.querySelectorAll('.themeSwitch input')
function setTheme(){
  const mode=['dark','light','auto'].includes(localStorage.frameTheme)?localStorage.frameTheme:'dark'
  document.documentElement.dataset.theme=mode==='auto'?(colorPreference.matches?'light':'dark'):mode
  document.querySelector('.themeSwitch').dataset.mode=mode
  for(const choice of choices) choice.checked=choice.value===mode
}
for(const choice of choices) choice.onchange=()=>{
  if(choice.checked){localStorage.frameTheme=choice.value;setTheme()}
}
colorPreference.addEventListener('change',setTheme)
window.addEventListener('storage',setTheme)
setTheme()

let brandUrl, brandLoad=0
function emptyPreview(){
  brandLoad++
  if(brandUrl) URL.revokeObjectURL(brandUrl)
  brandUrl=null
  $('logoImage').removeAttribute('src')
  $('logoImage').hidden=$('samplePlate').hidden=true
  $('noLogo').hidden=false
}
function clearBrand(){
  emptyPreview()
  $('branding').reset()
  $('brandStatus').textContent=''
  $('removeLogo').hidden=true
}
function previewLogo(blob){
  if(brandUrl) URL.revokeObjectURL(brandUrl)
  brandUrl=URL.createObjectURL(blob)
  const img=$('logoImage')
  img.onload=()=>{
    img.style.setProperty('--logo-width','min(17cqw, '+(13*img.naturalWidth/img.naturalHeight)+'cqh)')
    img.hidden=$('samplePlate').hidden=false
    $('noLogo').hidden=true
  }
  img.onerror=()=>{emptyPreview();notice('Datei lässt sich nicht anzeigen.')}
  img.src=brandUrl
}
function positionLogo(){
  $('samplePlate').dataset.corner=$('corner').value
  $('samplePlate').dataset.style=$('logoStyle').value
}
function hasLogo(){
  return (model.logo_slots||[]).includes($('logoSlot').value)
}
async function selectSlot(){
  emptyPreview()
  $('logoFile').value=''
  const slot=$('logoSlot').value
  const saved=hasLogo()
  $('removeLogo').hidden=!saved
  $('brandStatus').textContent=!saved?'Für diesen Platz bitte eine Datei auswählen.':
    model.logo?.slot===slot?'Auf dem Fernseher aktiv':'Gespeichert · zum Aktivieren „Logo speichern“ wählen'
  if(!saved) return
  const request=brandLoad
  const blob=await api('/logo?slot='+slot)
  if(request===brandLoad && role==='admin') previewLogo(blob)
}
async function loadBrand(){
  clearBrand()
  $('tvPreview').classList.toggle('portrait',model.settings.rotation%180!==0)
  $('corner').value=model.logo?.corner||'tr'
  $('logoStyle').value=model.logo?.style||'soft'
  $('logoSlot').value=model.logo?.slot||model.logo_slots?.[0]||'fixed'
  positionLogo()
  await selectSlot()
}
$('corner').onchange=$('logoStyle').onchange=positionLogo
$('logoSlot').onchange=run(selectSlot)
$('logoFile').onchange=run(async()=>{
  const file=$('logoFile').files[0]
  if(!file) return selectSlot()
  if(!file.size||file.size>8*1024*1024||!/[.](png|jpe?g|webp)$/i.test(file.name)){
    await selectSlot()
    throw Error('Bitte eine PNG-, JPG- oder WebP-Datei bis 8 MiB auswählen.')
  }
  emptyPreview()
  $('brandStatus').textContent='Vorschau · noch nicht gespeichert'
  previewLogo(file)
})
$('branding').onsubmit=run(async()=>{
  const file=$('logoFile').files[0]
  if(!file && !hasLogo()) throw Error('Bitte zuerst ein Logo auswählen.')
  if(file && hasLogo() && !confirm('Gespeichertes Logo an diesem Platz ersetzen?')) return
  const query=new URLSearchParams({corner:$('corner').value,style:$('logoStyle').value,slot:$('logoSlot').value})
  await api('/logo?'+query,'PUT',file)
  await refresh()
  await loadBrand()
  notice('Logo gespeichert')
})
$('removeLogo').onclick=run(async()=>{
  if(!confirm('Das ausgewählte Logo dauerhaft löschen? Der andere Speicherplatz bleibt erhalten.')) return
  await api('/logo?slot='+$('logoSlot').value,'DELETE')
  await refresh()
  await loadBrand()
  notice('Logo entfernt')
})

function renderRelease(info){
  const available=!!info?.newer
  for(const id of ['gear','systemTab','mobileNav']) $(id).classList.toggle('hasUpdate',available)
  $('gear').title=available?'Einstellungen · Update verfügbar':'Einstellungen'
  $('systemTab').setAttribute('aria-label',available?'Gerät · Update verfügbar':'Gerät')
  $('versionCheck').classList.toggle('available',available)
  const checked=info?.checked?new Date(info.checked*1000).toLocaleString('de-DE'):''
  $('versionCheck').textContent=(!checked?'Versionsprüfung läuft …':
    available?'Version '+info.latest+' verfügbar':info.newer===false?'Software ist aktuell · '+info.latest:'Versionsprüfung fehlgeschlagen')+
    (checked?' · '+checked:'')
}
function bar(id,item){
  const gb=n=>(n/1073741824).toLocaleString('de-DE',{maximumFractionDigits:2})+' GiB'
  const percent=item.total ? 100*item.used/item.total : 0
  $(id+'Bar').value=percent
  if(id!=='ram'){
    $(id+'Percent').textContent=Math.floor(percent)+' %'
    return
  }
  $(id+'Text').textContent=gb(item.used)+' belegt · '+gb(item.free)+' verfügbar · '+gb(item.total)+' gesamt'
}
function renderFan(fan){
  const allowed=fan.pi5&&fan.installed&&fan.profile!=='custom'
  $('fanMode').disabled=$('fanSave').disabled=!allowed
  if(!fanDirty) $('fanMode').value=fan.profile
  $('fanNote').textContent=!fan.pi5?'Lüfterprofile benötigen einen Raspberry Pi 5.':
    !fan.installed?'Einmal per SSH einrichten mit sudo bash /opt/picture-frame/current/install-fan.sh':
    fan.profile==='custom'?'Eigene Lüfterkonfiguration erkannt. Bestehende Werte bleiben erhalten.':
    fan.pending?'Profil gespeichert. Wirksam nach dem nächsten Neustart.':
    ''
}
async function refreshDevice(){
  if(deviceBusy||role!=='admin'||$('system').hidden||document.hidden||updating)return
  deviceBusy=true
  try{
    const d=await api('/device')
    if(role!=='admin')return
    bar('disk',d.storage)
    bar('ram',d.memory)
    if(d.cpu!=null){
      $('cpuBar').value=d.cpu
      $('cpuText').textContent=d.cpu.toLocaleString('de-DE')+' %'
    }
    const n=d.uptime
    $('uptime').textContent=Math.floor(n/86400)+' T · '+[Math.floor(n/3600)%24,Math.floor(n/60)%60,n%60].map(v=>String(v).padStart(2,'0')).join(':')
    $('connections').replaceChildren()
    for(const net of [...d.network].sort((a,b)=>a.name.localeCompare(b.name))){
      const p=document.createElement('p')
      p.textContent=[net.name==='eth0'?'LAN':'WLAN',net.connected?'Verbunden':'Getrennt',net.ssid,
        net.ips.join(', '),net.signal==null?'':net.signal+' % Signal'].filter(Boolean).join(' · ')
      $('connections').append(p)
    }
    if(!d.network.length) $('connections').textContent='Netzwerkstatus nicht verfügbar'
    renderFan(d.fan)
    $('metricError').textContent=''
  }catch(err){$('metricError').textContent=err.message}
  finally{deviceBusy=false}
}
setInterval(refreshDevice,4000)
$('fanMode').onchange=()=>{fanDirty=true}
$('fanForm').onsubmit=run(async e=>{
  const fan=await api('/device/fan/'+$('fanMode').value,'PUT')
  fanDirty=false
  renderFan(fan)
  notice(fan.pending?'Profil gespeichert. Neustart erforderlich.':'Profil bereits aktiv.')
})
$('updateBox').oncancel=e=>e.preventDefault()
async function startUpdate(){
  if(updating)return
  updating=true
  localUpdateMessage=''
  $('status').textContent=''
  $('updateButton').disabled=true
  $('updateText').textContent='Suche nach neuer Version …'
  $('updateBox').showModal()
  let reloading=false
  try{
    const response=await api('/system/update','POST',{password:''})
    if(response.current){
      localUpdateMessage='Keine neue Version verfügbar. Version '+response.version+' ist installiert.'
      renderRelease({newer:false,latest:response.version,checked:Date.now()/1000})
      return
    }
    const until=Date.now()+620000
    const steps={downloading:'Neue Version wird geladen …',testing:'Installation wird geprüft …',
      restarting:'Anwendung startet neu. Die Anmeldung öffnet sich automatisch …'}
    $('updateText').textContent='Update gestartet …'
    while(Date.now()<until){
      await new Promise(resolve=>setTimeout(resolve,1500))
      let health
      try{
        const r=await fetch('/health',{cache:'no-store',signal:AbortSignal.timeout(5000)})
        if(!r.ok)continue
        health=await r.json()
      }catch{
        $('updateText').textContent=steps.restarting
        continue
      }
      const job=health.update
      if(!health.ready||!job?.job||job.job===response.previous_job)continue
      if(job.phase==='done'){
        sessionStorage.removeItem('token')
        reloading=true
        location.replace(location.pathname)
        return
      }
      if(job.phase==='failed'){
        localUpdateMessage='Update fehlgeschlagen. Die bisherige Version bleibt aktiv.'
        return
      }
      if(job.phase==='current'){
        localUpdateMessage='Keine neue Version verfügbar.'
        return
      }
      $('updateText').textContent=steps[job.phase]||'Update läuft …'
    }
    localUpdateMessage='Serverstatus unklar. Bitte die Seite neu laden und die Version prüfen.'
  }catch(err){localUpdateMessage=err.message}
  finally{
    if(!reloading){
      updating=false
      $('updateButton').disabled=false
      $('updateBox').close()
      $('status').textContent=localUpdateMessage
      if(localUpdateMessage)notice(localUpdateMessage)
    }
  }
}
