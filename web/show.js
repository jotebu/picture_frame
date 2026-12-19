// The TV crest and the first decoded frame appear together beneath the splash.
let splash=document.getElementById('boot')
let emptyTimer
function revealPlayer(){
  if(!splash) return
  const cover=splash
  splash=null
  cover.classList.add('done')
  setTimeout(()=>cover.remove(),1300)
}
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
let current, signature, started = 0, queue = [], previous, wasRandom = false, version
const bad = new Map()
function shuffle(items) {
  for (let i=items.length-1; i>0; i--) {
    const j = Math.floor(Math.random()*(i+1))
    ;[items[i],items[j]]=[items[j],items[i]]
  }
  if (items[0]===current && items.length>1) items.push(items.shift())
  return items
}
// Keep ordinary photos in their chosen order while distributing group items,
// complete events and multi-page documents across random slots in each round.
function round(order,items,randomize){
  const regular=[], blocks=[], documents=new Map(), event=[]
  for(const name of order){
    const meta=items[name]
    if(!meta) regular.push(name)
    else if(meta.folder==='event') event.push(name)
    else if(meta.folder==='notices'){
      if(!documents.has(meta.name)) documents.set(meta.name,[])
      documents.get(meta.name).push(name)
    }else blocks.push([name])
  }
  if(event.length) blocks.push(event)
  if(randomize){
    // Shuffle once per round. Events and documents are indivisible blocks.
    const media=shuffle(blocks.concat(regular.map(name=>[name])))
    const docs=shuffle([...documents.values()])
    const total=3*docs.length
    const plan=[]
    let cursor=0
    for(let i=0;i<total;i++){
      const before=Math.floor((i+0.5)*media.length/total)
      while(cursor<before) plan.push(media[cursor++])
      plan.push(docs[i%docs.length])
    }
    while(cursor<media.length) plan.push(media[cursor++])
    // Protect the round boundary without splitting a PDF or event.
    if(plan[0]?.[0]===current){
      const other=plan.findIndex(block=>block[0]!==current)
      if(other>0) plan.unshift(plan.splice(other,1)[0])
    }
    return plan.flat()
  }
  blocks.push(...documents.values())
  const slots=shuffle(blocks.concat(regular.map(()=>null)))
  let index=0
  const result=slots.map(block=>block||[regular[index++]])
  if(result.length>1 && result[0][0]===current){
    const other=result.findIndex((b,i)=>i>0 && (b[0]===regular[0] || items[b[0]]))
    if(other>0) result.unshift(result.splice(other,1)[0])
  }
  return result.flat()
}
const extra=document.querySelector('#extra')
let overlayKey=''
function overlay(meta){
  const key=JSON.stringify([meta?.corner,meta?.text,meta?.logo,meta?.folder])
  if(!extra || key===overlayKey) return
  overlayKey=key
  extra.replaceChildren()
  extra.hidden=true
  if(!meta?.corner) return
  extra.dataset.corner=meta.corner
  if(meta.logo){
    extra.className='logo-plate'
    extra.dataset.style='plain'
    const img=new Image()
    img.alt=''
    img.onload=()=>{if(key===overlayKey){extra.replaceChildren(img);extra.hidden=false}}
    img.onerror=()=>{if(key===overlayKey) overlayKey=''}
    img.src='/logo?folder='+encodeURIComponent(meta.folder)+'&v='+meta.logo
  }else if(meta.text){
    extra.className='eventTitle'
    extra.textContent=meta.text
    extra.hidden=false
  }
}
function playback(s,meta){
  if(!meta?.seconds) return s
  return {...s,seconds:meta.seconds,...(meta.name.toLowerCase().endsWith('.pdf')?
    {fit:'contain',backdrop:'solid',motion:false}: {})}
}
let videoEndedAt, motion, motionKey, stalled, progress
const effects={
  fade:[{opacity:0},{opacity:1}],
  left:[{transform:'translateX(100%)'},{transform:'none'}],
  up:[{transform:'translateY(100%)'},{transform:'none'}],
  zoom:[{scale:1.08,opacity:0},{scale:1,opacity:1}],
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
    const frames=[{transform:'scale(1)'},{transform:'scale(1.05) translate(1%,0.5%)'}]
    if (Math.random()<.5) frames.reverse()
    motion=el.animate(frames,{duration:s.seconds*1000,direction:'alternate',iterations:Infinity,easing:'ease-in-out'})
  }
}
// Draw a small, static cover crop once. The logo and foreground stay sharp.
function layout(slide,s) {
  const {media,frame,matte}=slide
  const w=stage.clientWidth,h=stage.clientHeight
  const key=[w,h,s.fit,s.background,s.backdrop,s.blur,s.dim,s.feather].join()
  if (key===slide.layoutKey) return
  slide.layoutKey=key
  slide.style.background=s.background
  media.style.objectFit=s.fit
  frame.style.width=frame.style.height='100%'
  frame.style.maskImage='none'
  matte.hidden=true
  if (media.tagName!=='IMG' || s.fit!=='contain' || !w || !h) return
  const iw=media.naturalWidth,ih=media.naturalHeight
  const ratio=(iw/ih)/(w/h)
  const sides=ratio<1
  if (Math.abs(ratio-1)<0.001) return
  frame.style[sides?'width':'height']=(sides?ratio:1/ratio)*100+'%'
  if (s.backdrop!=='soft') return
  const factor=Math.min(1,480/Math.max(w,h))
  matte.width=Math.max(1,Math.round(w*factor))
  matte.height=Math.max(1,Math.round(h*factor))
  const ctx=matte.getContext('2d')
  if (!ctx) return
  const blur=s.blur*factor, pad=Math.ceil(blur*3)
  const scale=Math.max((matte.width+2*pad)/iw,(matte.height+2*pad)/ih)
  ctx.filter='blur('+blur+'px)'
  ctx.drawImage(media,(matte.width-iw*scale)/2,(matte.height-ih*scale)/2,iw*scale,ih*scale)
  ctx.filter='none'
  ctx.fillStyle='rgba(0,0,0,'+s.dim/100+')'
  ctx.fillRect(0,0,matte.width,matte.height)
  matte.hidden=false
  if (s.feather) frame.style.maskImage='linear-gradient(to '+(sides?'right':'bottom')+
    ',transparent,black '+s.feather+'%,black '+(100-s.feather)+'%,transparent)'
}
function swap(next,s) {
  const old=stage.lastChild
  videoEndedAt=null
  const slide=document.createElement('div')
  slide.className='slide'
  slide.media=next
  slide.frame=document.createElement('div')
  slide.frame.className='frame'
  slide.matte=document.createElement('canvas')
  slide.matte.className='matte'
  slide.frame.append(next)
  slide.append(slide.matte,slide.frame)
  layout(slide,s)
  stage.append(slide)
  revealPlayer()
  animatePhoto(next,s)
  if (!old) return
  if (old.media.tagName==='VIDEO') old.media.pause()
  const keys=Object.keys(effects).filter(key=>key!=='black')
  const kind=s.transition==='random'?keys[Math.floor(Math.random()*keys.length)]:s.transition
  const ms=Math.min(s.duration,s.seconds*1000, next.tagName==='VIDEO'?next.duration*1000:5000)
  if (!ms || !effects[kind]) return old.remove()
  const entering=slide.animate(effects[kind],{duration:ms,easing:'ease-in-out'})
  if (kind==='black') {
    stage.style.background='#000'
    old.animate([{opacity:1},{opacity:0,offset:.5},{opacity:0}],{duration:ms,fill:'forwards'})
  }
  entering.onfinish=entering.oncancel=()=>{
    old.remove()
    if (kind==='black') stage.style.background=''
  }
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
  const {settings:base,images,videos,version:v,logo,items={}}=await response.json()
  if (version && version!==v) return location.reload()
  version=v
  updateLogo(logo)
  const s=playback(base,items[current])
  if(current && items[current]) overlay(items[current])
  const vertical=s.rotation%180!==0
  screenBox.style.width=vertical?'100vh':'100vw'
  screenBox.style.height=vertical?'100vw':'100vh'
  screenBox.style.transform='translate(-50%,-50%) rotate('+s.rotation+'deg)'
  document.body.style.background=s.background
  const el=stage.lastChild?.media
  if (el) {
    layout(stage.lastChild,s)
    el.muted=!s.sound
    if (motionKey!==[s.motion,s.seconds].join()) animatePhoto(el,s)
  }
  const order=s.order
  if (!order.length) {
    if(splash && !emptyTimer) emptyTimer=setTimeout(revealPlayer,2500)
    motion?.cancel()
    motion=null
    videoEndedAt=null
    stage.replaceChildren()
    current=null
    if(overlayKey) overlay(null)
    queue=[]
    previous=undefined
    wasRandom=false
    return
  }
  const mixed=Object.keys(items).length>0
  const key=JSON.stringify([order,s.shuffle])
  if (key!==previous) {
    previous=key
    if(s.shuffle && wasRandom){
      // A library edit must not restart a round. Additions join the next one.
      const present=new Set(order)
      queue=queue.filter(id=>present.has(id))
    }else{
      queue=[]
      // Finish the active block when switching playback mode.
      const active=items[current]
      if(active && (active.folder==='event'||active.folder==='notices')){
        queue=order.slice(order.indexOf(current)+1).filter(id=>items[id]?.folder===active.folder &&
          (active.folder==='event'||items[id].name===active.name))
      }
    }
    wasRandom=!!s.shuffle
    bad.clear()
  }
  if(emptyTimer){clearTimeout(emptyTimer);emptyTimer=null}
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
  if (!queue.length && !changed && (mixed||s.shuffle)) queue=round(order,items,s.shuffle)
  const candidates=changed?[current]:((s.shuffle||mixed)?queue:order.slice(index).concat(order.slice(0,index)))
  while (candidates.length) {
    const name=candidates.shift()
    const meta=items[name]
    const src='/image/'+encodeURIComponent(meta?.name||name)+'?'+
      (meta?'folder='+meta.folder+'&page='+meta.page+'&':'')+'v='+images[name]
    const options=playback(base,meta)
    if (bad.get(src)>now) continue
    const next=await prepare(src,videos[name]==='ready',options)
    if (!next) {
      bad.set(src,now+15000)
      if (changed) { current=null; signature=null }
      continue
    }
    if(meta || overlayKey) overlay(meta)
    swap(next,options)
    current=name
    signature=images[name]
    started=stalled=Date.now()
    progress=-1
    return
  }
}
let bootDecoded=false
async function loop() {
  if(splash && !bootDecoded){
    bootDecoded=true
    await Promise.race([splash.querySelector('img').decode().catch(()=>{}),new Promise(r=>setTimeout(r,2500))])
    // The local /state request releases the Wayland cover. Allow a paint
    // before signalling, even on a slow GPU. Bound waits for occluded tabs.
    await Promise.race([
      new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))),
      new Promise(resolve=>setTimeout(resolve,1500))
    ])
  }
  try { await tick() } catch (error) { console.warn(error) }
  setTimeout(loop,400)
}
loop()
