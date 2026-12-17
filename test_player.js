async function verifyPlayer(source) {
  let clock=10000, checks=0
  function assert(ok,label){if(!ok)throw Error(label);checks++}
  const stage={clientWidth:1920,clientHeight:1080,style:{},classList:{add(){},remove(){}},append(el){this.lastChild=el},replaceChildren(){this.lastChild=null}}
  class Media {
    constructor(tag='img'){this.style={};this.tagName=tag.toUpperCase(); this.naturalWidth=600;this.naturalHeight=900;this.currentTime=0;this.duration=4}
    getContext(){return {drawImage:()=>this.drawn=true,fillRect(){}}}
    set src(url){this.url=url;if(this.onload){this.naturalHeight=0;this.onload()}}
    get src(){return this.url}
    async decode(){if(this.src.includes('broken'))throw Error()}
    async play(){this.played=true}
    pause(){}
    append(){}
    remove(){}
    removeAttribute(){}
    animate(){this.animated=true;return {cancel(){}}}
  }
  const logoBox={dataset:{},replaceChildren(el){this.lastChild=el}}
  const doc={getElementById:()=>null,querySelector:s=>s==='#logo'?logoBox:stage,body:{style:{}},createElement:tag=>new Media(tag)}
  const settings={backdrop:'soft',blur:40,dim:50,feather:7,order:['a.jpg','b.mov','broken.jpg','c.png'],seconds:5,rotation:90,motion:true,transition:'fade',duration:500,fit:'contain',gap:0}
  const state={logo:{revision:'original',corner:'tr'},settings,images:{'a.jpg':'1','b.mov':'1','broken.jpg':'1','c.png':'1'},videos:{'b.mov':'ready'},version:'1'}
  const fetch=async()=>({ok:true,json:async()=>state})
  const tick=new Function('document','Image','fetch','AbortSignal','Date','setTimeout',source.slice(0,source.lastIndexOf('loop()'))+';return tick')(doc,Media,fetch,{timeout(){}},{now:()=>clock},()=>{})
  await tick()
  assert(stage.lastChild.media.src.includes('a.jpg'),'start')
  assert(stage.style.width==='100vh','portrait')
  assert(stage.lastChild.media.animated,'Ken Burns')
  const slide=stage.lastChild
  assert(slide.matte.drawn && slide.matte.width===480,'small static background')
  assert(slide.frame.style.maskImage.includes('right,transparent,black 7%'),'soft portrait edges')
  settings.fit='cover';await tick()
  assert(slide.matte.hidden && slide.frame.style.maskImage==='none','cover')
  settings.fit='contain';settings.backdrop='solid';await tick()
  assert(slide.matte.hidden,'solid')
  settings.backdrop='soft'
  clock+=4000;await tick();assert(stage.lastChild.media.tagName==='IMG','hold')
  clock+=1100;await tick();assert(stage.lastChild.media.played,'video')
  assert(stage.lastChild.matte.hidden && stage.lastChild.animated && !stage.lastChild.media.animated,'separate video transition')
  clock+=6000;await tick();assert(stage.lastChild.media.played,'wait for ended')
  settings.gap=5
  stage.lastChild.media.ended=true;await tick()
  clock+=4900;await tick();assert(stage.lastChild.media.tagName==='VIDEO','hold last video frame')
  clock+=100;await tick();assert(stage.lastChild.media.src.includes('c.png'),'skip broken')
  settings.gap=0
  state.images['c.png']='2';await tick();assert(stage.lastChild.media.src.endsWith('v=2'),'replace')
  settings.order=['a.jpg'];await tick();assert(stage.lastChild.media.src.includes('a.jpg'),'delete')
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

async function verifyTiming(source){
  let clock=0,hidden=false,animations=[],reads=0,checks=0
  function assert(ok,label){if(!ok)throw Error(label);checks++}
  const stage={style:{},classList:{add(){hidden=true},remove(){hidden=false}},append(el){this.lastChild=el},replaceChildren(){this.lastChild=null}}
  let release
  class Photo{
    constructor(){this.style={};this.tagName='IMG'}
    async decode(){
      reads++
      if(this.src.includes('b.jpg'))await new Promise(resolve=>{release=resolve})
    }
    append(){}
    remove(){}
    removeAttribute(){}
    animate(frames,options){animations.push({frames,options});return {cancel(){},pause(){}}}
  }
  let reveals=0
  const cover={classList:{add(name){
    assert(name==='done' && stage.lastChild?.media.src.includes('a.jpg'),'splash fades with first frame in place')
    reveals++
  }}}
  const doc={getElementById:id=>id==='boot'?cover:null,createElement:()=>new Photo(),querySelector:s=>s==='#logo'?{dataset:{}}:stage,body:{style:{}}}
  const settings={order:['a.jpg','b.jpg'],seconds:3,rotation:0,motion:false,transition:'fade',duration:1500,fit:'contain',gap:5}
  const state={settings,images:{'a.jpg':'1','b.jpg':'1'},videos:{},version:'1'}
  const fetch=async()=>({ok:true,json:async()=>state})
  const tick=new Function('document','Image','fetch','AbortSignal','Date','setTimeout','Math',source.slice(0,source.lastIndexOf('loop()'))+';return tick')(doc,Photo,fetch,{timeout(){}},{now:()=>clock},()=>{},{...Math,random:()=>0.99999,floor:Math.floor,min:Math.min})
  const visible=()=>hidden?'black':stage.lastChild?.media.src.split('/').pop().split('?')[0]

  for(clock of [0,2500,3000,5000,7999]){
    await tick()

    assert(visible()==='a.jpg','gap '+clock)
  }
  clock=8000
  const pending=tick()
  for(let n=0;n<10;n++)await Promise.resolve()

  assert(visible()==='a.jpg','old frame during decoding')
  release()
  await pending

  {
    assert(visible()==='b.jpg','next')
    assert(animations.some(a=>a.options.duration===1500),'fade preserved')
    assert(reads===2,'one decode per image')
  }
  settings.gap=0
  settings.transition='random'
  clock+=3000
  await tick()
  assert(visible()==='a.jpg','zero gap')
  assert(reveals===1,'splash only once')
  assert(stage.style.background!=='#000','random never requests black')
  return checks
}

const source=require('fs').readFileSync('web/show.js','utf8')
Promise.all([verifyPlayer(source),verifyTiming(source)]).then(([a,b])=>console.log((a+b)+' player checks passed')).catch(error=>{console.error(error);process.exitCode=1})
