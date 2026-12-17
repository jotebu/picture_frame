const stage = document.querySelector('main')
const screenBox=document.querySelector('#screen')
const logoBox=document.querySelector('#logo')
let logoRevision, loadingLogo, logoCorner
function updateLogo(info){
  if(!info){
    if(logoRevision || loadingLogo) logoBox.replaceChildren()
    logoRevision=loadingLogo=null
    return
  }
  logoCorner=info.corner
  logoBox.dataset.corner=logoCorner
  logoBox.dataset.style=info.style||'plain'
  const align=img=>img.style.objectPosition=(logoCorner.endsWith('l')?'left':'right')+' '+(logoCorner.startsWith('t')?'top':'bottom')
  if(logoBox.lastChild) align(logoBox.lastChild)
  if(info.revision===logoRevision || info.revision===loadingLogo) return
  loadingLogo=info.revision
  const img=new Image()
  img.alt=''
  img.onload=()=>{
    if(loadingLogo!==info.revision) return
    if(img.naturalHeight) img.style.setProperty("--logo-width","min(17cqw, "+(13*img.naturalWidth/img.naturalHeight)+"cqh)")
    align(img)
    logoBox.replaceChildren(img)
    logoRevision=info.revision
    loadingLogo=null
  }
  img.onerror=()=>{if(loadingLogo===info.revision) loadingLogo=null}
  img.src='/logo?v='+encodeURIComponent(info.revision)
}
let current, signature, started = 0, queue = [], previous, version
const bad = new Map()
function shuffle(items) {
  for (let i=items.length-1; i>0; i--) {
    const j = Math.floor(Math.random()*(i+1))
    ;[items[i],items[j]]=[items[j],items[i]]
  }
  if (items[0]===current && items.length>1) items.push(items.shift())
  return items
}
let videoEndedAt, motion, motionKey, stalled, progress
const effects={
  fade:[{opacity:0},{opacity:1}],
  left:[{transform:'translateX(100%)'},{transform:'none'}],
  up:[{transform:'translateY(100%)'},{transform:'none'}],
  zoom:[{scale:1.3,opacity:0},{scale:1,opacity:1}],
  wipe:[{clipPath:'inset(0 100% 0 0)'},{clipPath:'inset(0 0 0 0)'}],
  black:[{opacity:0,offset:0},{opacity:0,offset:.5},{opacity:1,offset:1}]
}
function animatePhoto(el,s) {
  // Freeze outgoing motion instead of snapping the old photo back during a fade.
  if (motion?.effect?.target===el) motion.cancel()
  else motion?.pause?.()
  motion=null
  motionKey=[s.motion,s.seconds].join()
  if (s.motion && el.tagName==='IMG') {
    const frames=[{transform:'scale(1.04) translate(-1%,0)'},{transform:'scale(1.17) translate(4%,2%)'}]
    if (Math.random()<.5) frames.reverse()
    motion=el.animate(frames,{duration:s.seconds*1000,direction:'alternate',iterations:Infinity,easing:'ease-in-out'})
  }
}
function swap(next,s) {
  const old=stage.lastChild
  videoEndedAt=null
  stage.append(next)
  animatePhoto(next,s)
  if (!old) return
  if (old.tagName==='VIDEO') old.pause()
  const keys=Object.keys(effects).filter(key=>key!=='black')
  const kind=s.transition==='random'?keys[Math.floor(Math.random()*keys.length)]:s.transition
  const ms=Math.min(s.duration,s.seconds*1000, next.tagName==='VIDEO'?next.duration*1000:5000)
  if (!ms || !effects[kind]) return old.remove()
  next.animate(effects[kind],{duration:ms,easing:'ease-in-out'})
  if (kind==='black') {
    stage.style.background='#000'
    old.animate([{opacity:1},{opacity:0,offset:.5},{opacity:0}],{duration:ms,fill:'forwards'})
  }
  setTimeout(()=>{old.remove();stage.style.background=''},ms)
}
async function prepare(src,video,s) {
  const el=video?document.createElement('video'):new Image()
  el.style.objectFit=s.fit
  el.muted=!s.sound
  el.playsInline=true
  el.src=src
  try {
    await Promise.race([video?el.play():el.decode(),new Promise((_,fail)=>setTimeout(fail,15000))])
    return el
  } catch {
    el.removeAttribute('src')
    if(video) el.load()
    return null
  }
}
async function tick() {
  const response=await fetch('/state',{signal:AbortSignal.timeout(6000)})
  if (!response.ok) return
  const {settings:s,images,videos,version:v,logo}=await response.json()
  if (version && version!==v) return location.reload()
  version=v
  updateLogo(logo)
  const vertical=s.rotation%180!==0
  screenBox.style.width=vertical?'100vh':'100vw'
  screenBox.style.height=vertical?'100vw':'100vh'
  screenBox.style.transform='translate(-50%,-50%) rotate('+s.rotation+'deg)'
  document.body.style.background=s.background
  const el=stage.lastChild
  if (el) {
    el.style.objectFit=s.fit
    el.muted=!s.sound
    if (motionKey!==[s.motion,s.seconds].join()) animatePhoto(el,s)
  }
  const order=s.order
  if (!order.length) {
    motion?.cancel()
    motion=null
    videoEndedAt=null
    stage.replaceChildren()
    current=null
    queue=[]
    return
  }
  const key=JSON.stringify([order,s.shuffle])
  if (key!==previous) {
    previous=key
    queue=[]
    bad.clear()
  }
  const now=Date.now()
  const changed=order.includes(current) && images[current]!==signature
  if (!changed && order.includes(current)) {
    if (el.tagName==='VIDEO') {
      if (el.currentTime!==progress) {progress=el.currentTime;stalled=now}
      if (!el.ended && !el.error && now-stalled<15000) return
      if (el.ended) {
        videoEndedAt??=now
        if (now-videoEndedAt<s.gap*1000) return
      }
    } else {
      // Keep the decoded frame on screen until the next media is ready.
      if (order.length===1 || now-started<s.seconds*1000) return
      motion?.pause?.()
      if (now-started<(s.seconds+s.gap)*1000) return
    }
  }
  const index=order.indexOf(current)+1
  if (s.shuffle && !queue.length) queue=shuffle(order.slice())
  const candidates=changed?[current]:(s.shuffle?queue:order.slice(index).concat(order.slice(0,index)))
  while (candidates.length) {
    const name=candidates.shift()
    const src='/image/'+encodeURIComponent(name)+'?v='+images[name]
    if (bad.get(src)>now) continue
    const next=await prepare(src,videos[name]==='ready',s)
    if (!next) {
      bad.set(src,now+15000)
      if (changed) { current=null; signature=null }
      continue
    }
    swap(next,s)
    current=name
    signature=images[name]
    started=stalled=Date.now()
    progress=-1
    return
  }
}
async function loop() {
  try { await tick() } catch (error) { console.warn(error) }
  setTimeout(loop,400)
}
loop()
