async function verifyPlayer(source) {
  let clock=10000, checks=0
  function assert(ok,label){if(!ok)throw Error(label);checks++}
  const stage={style:{},classList:{add(){},remove(){}},append(el){this.lastChild=el},replaceChildren(){this.lastChild=null}}
  class Media {
    constructor(tag='img'){this.style={};this.tagName=tag.toUpperCase(); this.currentTime=0;this.duration=4}
    set src(url){this.url=url;if(this.onload)this.onload()}
    get src(){return this.url}
    async decode(){if(this.src.includes('broken'))throw Error()}
    async play(){this.played=true}
    pause(){}
    remove(){}
    removeAttribute(){}
    animate(){this.animated=true;return {cancel(){}}}
  }
  const logoBox={dataset:{},replaceChildren(el){this.lastChild=el}}
  const doc={querySelector:s=>s==='#logo'?logoBox:stage,body:{style:{}},createElement:tag=>new Media(tag)}
  const settings={order:['a.jpg','b.mov','broken.jpg','c.png'],seconds:5,rotation:90,motion:true,transition:'fade',duration:500,fit:'contain',gap:0}
  const state={logo:{revision:'original',corner:'tr'},settings,images:{'a.jpg':'1','b.mov':'1','broken.jpg':'1','c.png':'1'},videos:{'b.mov':'ready'},version:'1'}
  const fetch=async()=>({ok:true,json:async()=>state})
  const tick=new Function('document','Image','fetch','AbortSignal','Date','setTimeout',source.slice(0,source.lastIndexOf('loop()'))+';return tick')(doc,Media,fetch,{timeout(){}},{now:()=>clock},()=>{})
  await tick()
  assert(stage.lastChild.src.includes('a.jpg'),'start')
  assert(stage.style.width==='100vh','portrait')
  assert(stage.lastChild.animated,'Ken Burns')
  clock+=4000;await tick();assert(stage.lastChild.tagName==='IMG','hold')
  clock+=1100;await tick();assert(stage.lastChild.played,'video')
  clock+=6000;await tick();assert(stage.lastChild.played,'wait for ended')
  stage.lastChild.ended=true;await tick();assert(stage.lastChild.src.includes('c.png'),'skip broken')
  state.images['c.png']='2';await tick();assert(stage.lastChild.src.endsWith('v=2'),'replace')
  settings.order=['a.jpg'];await tick();assert(stage.lastChild.src.includes('a.jpg'),'delete')
  settings.order=[];await tick();assert(!stage.lastChild,'empty')
  assert(logoBox.lastChild.src==='/logo?v=original','persistent through transitions and empty state')
  for(const [corner,pos] of Object.entries({tl:'left top',tr:'right top',bl:'left bottom',br:'right bottom'})){
    state.logo.corner=corner
    await tick()
    assert(logoBox.lastChild.style.objectPosition===pos,'position '+corner)
  }
  for(const style of ['soft','corner','plain']){
    for(const corner of ['tl','tr','bl','br']){
      state.logo.style=style
      state.logo.corner=corner
      await tick()
      assert(logoBox.dataset.style===style && logoBox.dataset.corner===corner,'style and corner')
    }
  }
  state.logo=null
  await tick()
  assert(!logoBox.lastChild,'remove logo')
  return checks
}
verifyPlayer(require('fs').readFileSync('web/show.js','utf8')).then(n=>console.log(n+' player checks passed'))
