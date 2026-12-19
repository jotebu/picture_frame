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
async function verifyFolders(source){
  let clock=0
  const screen={style:{}},stage={style:{},append(node){this.lastChild=node}},extra={style:{setProperty(key,value){this[key]=value}},dataset:{},replaceChildren(child){this.lastChild=child;this.textContent=''}}
  class Media{
    constructor(){this.tagName='IMG';this.style={}}
    append(){} remove(){} async decode(){}
    set src(value){this.url=value;this.onload?.()}
    get src(){return this.url}
  }
  const doc={getElementById:()=>null,querySelector:s=>s==='#extra'?extra:s==='main'?stage:screen,
    body:{style:{}},createElement:()=>new Media()}
  const settings={seconds:4,rotation:0,order:['g'],transition:'cut',duration:0,gap:0}
  const items={g:{folder:'abc',name:'test.jpg',page:1,logo:'x',corner:'bl'},
    e1:{folder:'event',name:'one.jpg',page:1,corner:'bc',text:'Sommerfest'},
    e2:{folder:'event',name:'two.jpg',page:1,corner:'bc',text:'Sommerfest'},
    p:{folder:'notices',name:'info.pdf',page:1,seconds:20}}
  let state={settings,items,images:{g:'1',e1:'2',e2:'3',p:'4'},videos:{},version:'1'}
  const tick=new Function('document','Image','fetch','AbortSignal','Date','setTimeout',source.slice(0,source.lastIndexOf('loop()'))+';return tick')(
    doc,Media,async()=>({ok:true,json:async()=>state}),{timeout(){}},{now:()=>clock},()=>{})
  await tick()
  if(extra.hidden || extra.dataset.style!=='plain' || extra.dataset.corner!=='bl' || !extra.lastChild.src.includes('folder=abc')) throw Error('group logo')
  items.g={folder:'abc',name:'test.jpg',page:1}
  await tick()
  if(!extra.hidden || extra.lastChild || !stage.lastChild.media.src.includes('test.jpg')) throw Error('optional group logo')
  settings.order=['e1','e2']
  await tick()
  if(extra.textContent!=='Sommerfest'||extra.dataset.corner!=='bc'||!stage.lastChild.media.src.includes('one.jpg')) throw Error('event start')
  if(extra.style['--event-opacity']!=='65%') throw Error('default event opacity')
  if(extra.style['--event-rgb']!=='0 0 0') throw Error('default event color')
  items.e1.background='#336699'
  await tick()
  if(extra.style['--event-rgb']!=='51 102 153') throw Error('event color change')
  for(const transparency of [0,73,100]){
    items.e1.transparency=transparency
    await tick()
    if(extra.style['--event-opacity']!==(100-transparency)+'%') throw Error('event opacity')
  }
  clock+=4001
  await tick()
  if(!stage.lastChild.media.src.includes('two.jpg')) throw Error('event end')
  settings.order=['p']
  await tick()
  if(!extra.hidden) throw Error('stale logo')
  settings.order=['p','g']
  // The new upload must wait for all three planned notice slots.
  clock+=10000
  await tick()
  if(!stage.lastChild.media.src.includes('info.pdf')) throw Error('short PDF')
  clock+=10001
  await tick()
  for(let n=0;n<2;n++){clock+=21000;await tick()}
  if(!stage.lastChild.media.src.includes('test.jpg')) throw Error('notice end')
  // Finish the old list before switching modes.
  for(let n=0;n<3;n++){clock+=21000;await tick()}
  settings.shuffle=true
  settings.order=['a.jpg','b.jpg','c.jpg','d.jpg','g','p']
  for(const id of settings.order) state.images[id]??='1'
  const played=[]
  for(let i=0;i<8;i++){
    clock+=21000
    await tick()
    played.push(stage.lastChild.media.src.split('/image/')[1].split('?')[0])
    if(i===2){
      settings.order.push('later.jpg')
      state.images['later.jpg']='1'
    }
  }
  if(played.slice().sort().join()!=='a.jpg,b.jpg,c.jpg,d.jpg,info.pdf,info.pdf,info.pdf,test.jpg')
    throw Error('upload restarted shuffle: '+played)
  settings.order=settings.order.filter(id=>id!=='later.jpg')
  for(let i=0;i<8;i++){
    clock+=21000
    await tick()
    if(stage.lastChild.media.src.includes('later.jpg')) throw Error('deleted item replayed')
  }
}
function verifyMix(){
  const {round,playback}=new Function('document',source.slice(0,source.lastIndexOf('loop()'))+';return {round,playback}')({getElementById(){},querySelector(){}})
  const items={g1:{folder:'one'},g2:{folder:'two'},e1:{folder:'event'},e2:{folder:'event'},
    p1:{folder:'notices',name:'A.PDF',seconds:25},p2:{folder:'notices',name:'A.PDF',seconds:25}}
  const order=['a','b','c',...Object.keys(items)]
  const variations=new Set()
  for(let i=0;i<100;i++){
    const list=round(order,items,false)
    if(list.length!==order.length+4 || new Set(list).size!==order.length ||
        list.indexOf('e2')!==list.indexOf('e1')+1 || list.indexOf('p2')!==list.indexOf('p1')+1 ||
        list.filter(id=>!items[id]).join('')!=='abc') throw Error('folder block order')
    variations.add(list.indexOf('e1'))
  }
  if(variations.size<2) throw Error('event placement')
  const api=new Function('document',source.slice(0,source.lastIndexOf('loop()'))+
    ';return (ids,meta,last)=>{current=last;return round(ids,meta,true)}')({getElementById(){},querySelector(){}})
  const all={...items,n:{folder:'notices',name:'poster.png'}}
  const ids=[...order,'n']
  let last
  for(let i=0;i<1000;i++){
    const list=api(ids,all,last)
    if(list[0]===last) throw Error('round boundary')
    for(const id of ids){
      const expected=all[id]?.folder==='notices'?3:1
      if(list.filter(x=>x===id).length!==expected) throw Error('count '+id)
    }
    list.forEach((id,j)=>{
      if(id==='p1' && list[j+1]!=='p2') throw Error('split PDF')
      if(id==='e1' && list[j+1]!=='e2') throw Error('split event')
      if(id===list[j+1]) throw Error('consecutive repeat')
    })
    last=list[list.length-1]
  }
  for(const shuffle of [true,false]){
    const photos=Array.from({length:30},(_,i)=>'photo'+i)
    const mixed=round([...photos,'p1','p2'],items,shuffle)
    const indexes=mixed.flatMap((id,i)=>id==='p1'?[i]:[])
    if(indexes.join()!=='5,17,29'||indexes.some(i=>mixed[i+1]!=='p2')) throw Error('spacing '+indexes)
    const notices=round(['p1','p2'],items,shuffle)
    if(notices.join()!=='p1,p2,p1,p2,p1,p2') throw Error('only notices')
  }
  const longEvent=Object.fromEntries(Array.from({length:15},(_,i)=>['event'+i,{folder:'event'}]))
  longEvent.n={folder:'notices',name:'notice'}
  for(let i=0;i<100;i++){
    const plan=round(['a','b','c','d','f',...Object.keys(longEvent)],longEvent,true)
    if(plan.some((id,i)=>id==='n' && plan[i+1]==='n')) throw Error('adjacent notices around a long event')
  }
  const s=playback({seconds:10,motion:true,fit:'cover'},items.p1)
  if(s.seconds!==25 || s.motion || s.fit!=='contain') throw Error('PDF presentation')
}
async function verifyLog(){
  const entries=[]
  const doc={getElementById(){},querySelector(){}}
  const run=new Function('document','location','crypto','fetch','performance','AbortSignal',
    source.slice(0,source.lastIndexOf('loop()'))+`
    beginRound(['a','n'],{n:{name:'B.pdf',page:1,folder:'notices',folderName:'Ankündigungen'}},true)
    while(queue.length) record('show',queue.shift())
    stopRound()
    return reports`)
  await run(doc,{host:'127.0.0.1:8080'},{randomUUID:()=> 'tv'},async(url,opts)=>{
    entries.push(JSON.parse(opts.body));return {ok:true}
  },{now:()=>100},{timeout(){}})
  if(entries.length!==5 || entries[0].plan[1][4]!==3 || entries[1].plan!==null ||
     entries[4].kind!=='end' || entries.filter(e=>e.item==='n').length!==3) throw Error('player log')
}
verifyMix()
Promise.all([verifyPlayer(source),verifyTiming(source),verifyFolders(source),verifyLog()]).then(([a,b])=>console.log((a+b)+' player checks passed')).catch(error=>{console.error(error);process.exitCode=1})
