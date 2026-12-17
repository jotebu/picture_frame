const uiVersion=new URL(document.currentScript.src).searchParams.get('v')
const $=id=>document.getElementById(id)
let token=sessionStorage.token, model, role, timer, stamp
function notice(message) {
  const box=document.querySelector('output')
  box.textContent=message
  box.hidden=false
  clearTimeout(timer)
  timer=setTimeout(()=>box.hidden=true,6000)
}
function exit() {
  token=''
  role=''
  stamp=null
  userStamp=null
  $('panel').hidden=true
  $('gallery').replaceChildren()
  $('users').replaceChildren()
  model=null
  $('password').value=''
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
  $('changeKey').reset()
  $('profiles').replaceChildren()
  $('newuser').reset()
  sessionStorage.removeItem('token')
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
  const r=await fetch(url,{headers,method,body})
  const backendVersion=r.headers.get('X-Frame-Version')
  if(uiVersion && backendVersion && backendVersion!==uiVersion){
    location.reload()
    throw Error('Neue Version verfügbar. Dashboard wird neu geladen.')
  }
  if (r.status===401) exit()
  if (!r.ok) {
    const reason=(await r.json().catch(()=>({}))).detail
    throw Error(typeof reason==='string'?reason:'Aktion fehlgeschlagen ('+r.status+')')
  }
  return url.startsWith('/preview/')||(url.startsWith('/logo')&&method==='GET')?r.blob():r.json()
}
const run=fn=>async e=>{
  e?.preventDefault()
  try {await fn(e)} catch(err){notice(err.message)}
}
const observer=new IntersectionObserver(entries=>{
  for (const {target:img,isIntersecting} of entries) if (isIntersecting) {
    observer.unobserve(img)
    api('/preview/'+encodeURIComponent(img.alt)).then(blob=>{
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
async function refresh(full=false) {
  const session=token
  const identity=await api('/me')
  if(!session||session!==token) return
  role=identity.role
  $('identity').textContent=identity.username
  $('account').hidden=false
  $('panel').hidden=role!=='admin'
  $('uploadHint').hidden=role==='admin'
  if(role!=='admin') {
    $('login').hidden=true
    document.querySelector('main').hidden=$('logout').hidden=false
    $('device').textContent=identity.username+' · Upload'
    if(full) showPage()
    return
  }
  const data=await api('/manage')
  if(session!==token) return
  model=data
  $('login').hidden=true
  document.querySelector('main').hidden=$('logout').hidden=false
  $('device').textContent=data.hostname+'   /   v'+data.version
  $('hardware').textContent=[data.hostname,'Version '+data.version,
    data.temperature!=null?'CPU '+data.temperature.toLocaleString('de-DE')+' °C':'',
    data.rpm!=null?'Lüfter '+data.rpm.toLocaleString('de-DE')+' U/min':''].filter(Boolean).join(' · ')
  renderUsers(data.users,identity.username)
  $('status').textContent=data.update
  if (full) {
    $('hostname').value=data.hostname
    showPage()
    for(const [key,value] of Object.entries(data.settings)) if($(key)) $(key).value=value
  }
  const order=data.settings.order
  const hash=JSON.stringify([order,data.images,data.videos])
  if (hash===stamp) return
  stamp=hash
  observer.disconnect()
  $('gallery').replaceChildren()
  $('count').textContent=order.length?order.length+' Medien · Reihenfolge mit Pfeilen ändern':'Noch keine Medien. JPG, PNG, WebP, MP4 oder MOV hinzufügen.'
  order.forEach((name,i)=>{
    const card=document.createElement('article')
    const img=document.createElement('img')
    img.alt=name
    const caption=document.createElement('strong')
    caption.textContent=(i+1)+' · '+name
    caption.title=name
    const label=document.createElement('small')
    label.textContent=({ready:'▶ Video',pending:'Wird vorbereitet …',error:'Konvertierung fehlgeschlagen'})[data.videos[name]]||'Foto'
    const move=async delta=>{
      const list=order.slice()
      list.splice(i,1)
      list.splice(i+delta,0,name)
      await api('/settings','PUT',{...model.settings,order:list})
      await refresh()
    }
    card.append(img,caption,label,button('←','Früher',()=>move(-1),i===0),
      button('→','Später',()=>move(1),i===order.length-1),
      button('Löschen','Datei löschen',async()=>{
        if(confirm(name+' dauerhaft löschen?')) {
          await api('/image/'+encodeURIComponent(name),'DELETE')
          await refresh()
        }
      }))
    $('gallery').append(card)
    if (!['pending','error'].includes(data.videos[name])) observer.observe(img)
  })
}
$('login').onsubmit=run(async()=>{
  const credentials={username:$('username').value.trim(),password:$('pass').value}
  if (!$('first').hidden) {
    await api('/setup','POST',{...credentials,code:$('code').value})
    $('code').value=''
    showSetup(false)
  }
  history.replaceState(null,'',location.pathname)
  token=sessionStorage.token=(await api('/login','POST',credentials)).token
  $('pass').value=''
  await refresh(true)
})
$('logout').onclick=run(async()=>{await api('/logout','POST');exit()})
$('refresh').onclick=run(()=>refresh())
$('files').onchange=run(async()=>{
  const files=Array.from($('files').files), errors=[]
  $('files').value=''
  for(const [i,file] of files.entries()) {
    if(role==='admin' && model.settings.order.includes(file.name) && !confirm(file.name+' ersetzen?')) continue
    notice('Upload '+(i+1)+' / '+files.length+' · '+file.name)
    try { await api('/image/'+encodeURIComponent(file.name),'PUT',file) }
    catch(e){errors.push(file.name+' – '+e.message)}
  }
  await refresh()
  if(errors.length) alert(errors.join('\n'))
  else notice('Upload abgeschlossen')
})
$('settings').onsubmit=run(async()=>{
  const cfg={...model.settings}
  for(const key of Object.keys(cfg)) if($(key)) {
    const value=$(key).value
    cfg[key]=typeof cfg[key]==='number'?Number(value):typeof cfg[key]==='boolean'?value==='true':value
  }
  await api('/settings','PUT',cfg)
  await refresh()
  notice('Anzeige gespeichert')
})
for (const b of document.querySelectorAll('[data-action]')) b.onclick=run(async()=>{
  const action=b.dataset.action
  if(!confirm(b.textContent+'?')) return
  await api('/system/'+action,'POST',{password:$(action)?.value||''})
  if(action==='password') { $('password').value='';exit() }
  notice(action==='update'?'Update gestartet. Nach dem Neustart erneut anmelden.':'Aktion ausgeführt')
  if(action==='hostname') await refresh()
})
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
  showSetup((await api('/setup')).required)
  if(token) await refresh(true)
})()
setInterval(()=>{if(token && role==='admin') refresh().catch(()=>{})},7000)

let wifiState, querying=false
async function wifiRefresh() {
  if(role!=='admin' || $('network').hidden || querying) return
  querying=true
  try {
    const s=await api('/wifi')
    if(role!=='admin') return
    wifiState=s
    $('wifiStatus').textContent=[s.hotspot?'Einrichtungsmodus':s.ssid?'WLAN verbunden':'WLAN getrennt',
      s.ssid, s.signal==null?'':s.signal+' %', s.ip.join(', '), 'Gerät · '+model.hostname+'.local:8080',
      'Adressen · '+s.addresses.join(', ')].filter(Boolean).join('  ·  ')
    $('wifiMessage').textContent=s.message
    $('enableAP').disabled=s.hotspot
    const list=$('visibleNetworks')
    if(list.dataset.last!==JSON.stringify(s.networks)) {
      list.length=1
      for(const [name,strength] of s.networks) list.add(new Option(name+' · '+strength+' %',name))
      list.dataset.last=JSON.stringify(s.networks)
    }
    $('profiles').replaceChildren()
    if(!s.saved.length) $('profiles').textContent='Keine Profile gespeichert'
    for(const entry of s.saved) {
      const row=document.createElement('p')
      row.className='row'
      const active=entry.uuid===s.uuid
      row.textContent=entry.name+(active?' · verbunden':'')
      row.append(button('Verbinden','Profil verwenden',()=>wifiSend('use',{uuid:entry.uuid}),active),
        button('Entfernen','Profil löschen',()=>wifiSend('forget',{uuid:entry.uuid})))
      $('profiles').append(row)
    }
  } catch(e) { $('wifiStatus').textContent=e.message }
  finally {querying=false}
}
async function wifiSend(action,data={}) {
  const hints={
    scan:'Während der Suche wird der Hotspot kurz getrennt. Danach erneut mit Bilderrahmen-Setup verbinden.',
    connect:'Bei Erfolg mit dem Ziel-WLAN verbinden und http://'+model.hostname+'.local:8080 öffnen. Bei Fehler kommt der Hotspot zurück.',
    forget:'Dieses Profil löschen? Beim Entfernen der aktiven Verbindung startet der Hotspot.',
    hotspot:'Standort-WLAN trennen und Bilderrahmen-Setup starten?',
    key:'Hotspot-Passwort ändern? Bei aktivem Hotspot anschließend neu verbinden.'
  }
  if((action!=='scan'||wifiState?.hotspot) && !confirm(hints[action]||hints.connect)) return
  await api('/wifi/'+action,'POST',data)
  $('wifiKey').value=$('apKey').value=''
  $('wifiMessage').textContent='Auftrag angenommen. '+(hints[action]||hints.connect)
  notice('WLAN-Auftrag angenommen')
  setTimeout(wifiRefresh,4500)
}

$('visibleNetworks').onchange=e=>{$('ssid').value=e.target.value}
$('scan').onclick=run(()=>wifiSend('scan'))
$('enableAP').onclick=run(()=>wifiSend('hotspot'))
$('joinWifi').onsubmit=run(()=>wifiSend('connect',{ssid:$('ssid').value,password:$('wifiKey').value,hidden:$('hiddenWifi').value==='yes'}))
$('changeKey').onsubmit=run(()=>wifiSend('key',{password:$('apKey').value}))
setInterval(wifiRefresh,12000)

const titles={library:'Mediathek',settings:'Anzeige',branding:'Logo',members:'Benutzer',system:'Gerät',network:'Netzwerk'}
function showPage(){
  if(!role) return
  const hash=location.hash.slice(1)
  const page=role==='admin'?(Object.hasOwn(titles,hash)?hash:'library'):'library'
  for(const name of Object.keys(titles)) $(name).hidden=name!==page
  $('account').open=false
  const library=page==='library'
  $('homeButton').hidden=library
  $('gear').hidden=!library||role!=='admin'
  $('categories').hidden=library
  for (const tab of $('categories').children) tab.setAttribute('aria-current',tab.dataset.page===page?'page':'false')
  $('pageTitle').textContent=role==='admin'?(library?'Mediathek':'Einstellungen'):'Medien hochladen'
  document.title=titles[page]+' · Bilderrahmen'
  $('pageTitle').focus({preventScroll:true})
  window.scrollTo(0,0)
  if(page==='network') wifiRefresh()
  if(page==='branding') run(loadBrand)()
}
for(const b of document.querySelectorAll('[data-page]')) b.onclick=()=>{
  if(role!=='admin')return
  if(location.hash==='#'+b.dataset.page) showPage()
  else location.hash=b.dataset.page
}
window.addEventListener('hashchange',showPage)
$('choose').onclick=()=>$('files').click()
document.addEventListener('click',e=>{if(!$('account').contains(e.target)) $('account').open=false})
document.addEventListener('keydown',e=>{if(e.key==='Escape'){if($('account').open) $('account').open=false;else if(role==='admin') location.hash='library'}})
function setTheme(value){
  document.documentElement.dataset.theme=value
  $('theme').setAttribute('aria-pressed',String(value==='light'))
  $('theme').title=value==='light'?'Dunkle Ansicht':'Helle Ansicht'
}
setTheme(localStorage.frameTheme==='light'?'light':'dark')
$('theme').onclick=()=>{
  localStorage.frameTheme=document.documentElement.dataset.theme==='dark'?'light':'dark'
  setTheme(localStorage.frameTheme)
}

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
