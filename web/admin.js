const $=id=>document.getElementById(id)
let token=sessionStorage.token, model, timer, stamp
function notice(message) {
  const box=document.querySelector('output')
  box.textContent=message
  box.hidden=false
  clearTimeout(timer)
  timer=setTimeout(()=>box.hidden=true,6000)
}
function exit() {
  token=''
  sessionStorage.removeItem('token')
  $('login').hidden=false
  document.querySelector('main').hidden=$('logout').hidden=true
}
async function api(url, method='GET', data) {
  const headers={'X-Frame':url==='/login'?'login':token}
  let body=data
  if (data && !(data instanceof File)) {
    body=JSON.stringify(data)
    headers['Content-Type']='application/json'
  }
  const r=await fetch(url,{headers,method,body})
  if (r.status===401) exit()
  if (!r.ok) {
    const reason=(await r.json().catch(()=>({}))).detail
    throw Error(typeof reason==='string'?reason:'Aktion fehlgeschlagen ('+r.status+')')
  }
  return url.startsWith('/preview/')?r.blob():r.json()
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
async function refresh(full=false) {
  const data=await api('/manage')
  model=data
  $('login').hidden=true
  document.querySelector('main').hidden=$('logout').hidden=false
  $('device').textContent=data.hostname+'   /   v'+data.version
  $('share').textContent='Windows-Freigabe  \\\\'+data.hostname+'\\Bilder'
  $('status').textContent=data.update
  if (full) {
    $('hostname').value=data.hostname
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
  token=sessionStorage.token=(await api('/login','POST',{password:$('pass').value})).token
  $('pass').value=''
  await refresh(true)
})
$('logout').onclick=run(async()=>{await api('/logout','POST');exit()})
$('refresh').onclick=run(()=>refresh())
$('files').onchange=run(async()=>{
  const files=Array.from($('files').files), errors=[]
  $('files').value=''
  for(const [i,file] of files.entries()) {
    if(model.settings.order.includes(file.name) && !confirm(file.name+' ersetzen?')) continue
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
if(token) run(()=>refresh(true))()
setInterval(()=>{if(token) refresh().catch(()=>{})},7000)
