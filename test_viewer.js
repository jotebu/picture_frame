// Exercise the actual viewer with synthetic touch events and a controllable animation clock.
const assert=require('node:assert/strict')
const script=require('node:fs').readFileSync('web/admin.js','utf8')
const source=script.slice(script.indexOf("const viewer=$('viewer')"),script.indexOf('const observer=new IntersectionObserver'))
const elements={}
function element(){
  return {style:{},clientWidth:400,append(){},remove(){},setAttribute(){},
    showModal(){this.open=true},close(){this.open=false},
    animate(frames){return {frames,cancel(){}}}}
}
const $=id=>elements[id]??=element()
const model={settings:{order:['a','b','c']},videos:{}}
const build=new Function('$','model','matchMedia','document','Image','api','run','role','window',
  source+';return {showMedia,closeViewer,stage,track,slides,reduceMotion,get motion(){return sliding},get name(){return viewed}}')
const ui=build($,model,q=>({matches:q.includes('max-width'),addEventListener(){}}),{createElement:element},element,
  ()=>new Promise(()=>{}),f=>f,'admin',{})
function drag(dx,dy=0,ms=400){
  const point={clientX:200+dx,clientY:100+dy}
  ui.stage.ontouchstart({touches:[{clientX:200,clientY:100}],timeStamp:0})
  ui.stage.ontouchmove({touches:[point]})
  ui.stage.ontouchend({changedTouches:[point],timeStamp:ms})
}
ui.showMedia('a')
assert.equal(ui.slides.size,2)
drag(-100)
assert.equal(ui.track.style.transform,'translate3d(-25%,0,0)')
assert.equal(ui.motion.frames[1].transform,'translate3d(-100%,0,0)')
ui.motion.onfinish()
assert.equal(ui.name,'b')
assert.equal(ui.slides.size,3)
drag(30)
ui.motion.onfinish()
assert.equal(ui.name,'b')
drag(-20,110)
assert.equal(ui.motion,null)
drag(35,0,50)
ui.motion.onfinish()
assert.equal(ui.name,'a')
drag(100)
assert.equal(ui.motion.frames[1].transform,'translate3d(0%,0,0)')
ui.motion.onfinish()
ui.reduceMotion.matches=true
drag(-120)
assert.equal(ui.name,'b')
assert.equal(ui.motion,null)
ui.reduceMotion.matches=false
drag(-140)
const old=ui.motion
ui.closeViewer()
old.onfinish()
assert.equal(ui.slides.size,0)
assert.equal(ui.name,'')

model.folder='notices'
model.settings.order=['A.PDF','B.jpg']
model.pdfPages={'A.PDF':2}
ui.reduceMotion.matches=true
ui.showMedia('A.PDF')
assert.equal($('viewerCount').textContent,'PDF · Seite 1 / 2')
drag(-160)
assert.equal($('viewerCount').textContent,'PDF · Seite 2 / 2')
assert.equal($('viewerName').textContent,'A.PDF')
drag(-160)
assert.equal(ui.name,'B.jpg')
ui.closeViewer()
const requests=[]
const desktop=build($,model,()=>({matches:false,addEventListener(){}}),{createElement:element},element,
  url=>{requests.push(url);return new Promise(()=>{})},f=>f,'admin',{})
desktop.showMedia('A.PDF')
assert.ok($('viewer').open)
assert.ok(requests.includes('/preview/A.PDF?large=true&folder=notices&page=2'))
desktop.closeViewer()
