const map=document.querySelector('main')
const nodes=[...map.querySelectorAll('a')]
const lines=map.querySelector('svg')
const back=document.querySelector('.back')
const all=document.querySelector('.all')
const reduced=matchMedia('(prefers-reduced-motion:reduce)')
const links=nodes.map(a=>a.dataset.next.split(' ').map(id=>Number(id)-1))
const sources=nodes.map(a=>a.href)
const route=[2,1,0,9,5,17,4,3,10,12,15,16,6,7,11,8,13,14]
let active=0, atlas=false
const visited=[]
function layout(animate=false){
  const tall=map.clientWidth/map.clientHeight<.8
  const positions=tall?[[50,48],[21,17],[79,17],[21,77],[79,77]]:
    [[50,47],[15,26],[84,23],[16,71],[85,69]]
  const order=atlas?route:[active,...links[active]]
  const before=nodes.map(a=>a.hidden?null:a.getBoundingClientRect())
  map.classList.add('live')
  map.classList.toggle('atlas',atlas)
  all.textContent=atlas?'戻る':'全体図'
  all.setAttribute('aria-pressed',atlas)
  back.disabled=!visited.length||atlas
  document.querySelector('output').textContent=String(active+1).padStart(2,'0')+' / '+nodes.length
  nodes.forEach((a,i)=>{
    const slot=order.indexOf(i)
    const center=!atlas&&i===active
    a.hidden=slot<0
    a.classList.toggle('center',center)
    a.href=center?sources[i]:'#work-'+(i+1)
    if(i===active)a.setAttribute('aria-current','true')
    else a.removeAttribute('aria-current')
    if(a.hidden)return
    let x,y
    if(atlas){
      const col=slot%6,row=Math.floor(slot/6)
      const u=9+16.25*col+(row%2)*1.4
      const v=21+27*row+(col%2)*3
      ;[x,y]=tall?[v,11.5+14.5*col]:[u,v]
    }else [x,y]=positions[slot]
    a.style.setProperty('--x',x+'%')
    a.style.setProperty('--y',y+'%')
  })
  const boxes=nodes.map(a=>a.hidden?null:a.getBoundingClientRect())
  const point=i=>[boxes[i].left+boxes[i].width/2,boxes[i].top+boxes[i].height/2]
  lines.replaceChildren()
  for(const i of atlas?order:[active]){
    const [x,y]=point(i)
    for(const j of links[i]){
      if(atlas&&j<i&&links[j].includes(i))continue
      const [u,v]=point(j)
      const path=document.createElementNS(lines.namespaceURI,'path')
      path.setAttribute('d',tall?
        'M'+x+' '+y+' C'+x+' '+(v+y)/2+' '+u+' '+(v+y)/2+' '+u+' '+v:
        'M'+x+' '+y+' C'+(x+u)/2+' '+y+' '+(x+u)/2+' '+v+' '+u+' '+v)
      lines.append(path)
    }
  }
  if(!animate||reduced.matches)return
  lines.animate([{opacity:0},{}],{duration:500})
  order.forEach(i=>{
    const a=nodes[i],old=before[i],now=boxes[i]
    a.getAnimations().forEach(anim=>anim.cancel())
    const from=old?{translate:(old.x+old.width/2-now.x-now.width/2)+'px '+(old.y+old.height/2-now.y-now.height/2)+'px',scale:old.width/now.width}:{opacity:0,scale:.7}
    a.animate([from,{translate:'0px 0px',scale:1,opacity:1}],{duration:450,easing:'cubic-bezier(.2,.7,.2,1)'})
  })
}
function visit(i,remember=true){
  if(remember&&i!==active)visited.push(active)
  active=i
  atlas=false
  history.replaceState(null,'','#work-'+(i+1))
  layout(true)
  nodes[i].focus({preventScroll:true})
}
map.addEventListener('click',e=>{
  const item=e.target.closest('a')
  if(!item||item.classList.contains('center')||e.metaKey||e.ctrlKey)return
  e.preventDefault()
  visit(nodes.indexOf(item))
})
all.onclick=()=>{atlas=!atlas;layout(true)}
back.onclick=()=>{if(visited.length)visit(visited.pop(),false)}
function step(direction){
  visit((active+direction+nodes.length)%nodes.length)
}
addEventListener('keydown',e=>{
  if(document.querySelector('dialog[open]')||e.ctrlKey||e.metaKey||e.altKey)return
  if(e.key==='Escape'){if(atlas)all.click();else back.click()}
  if(e.key.startsWith('Arrow')){
    e.preventDefault()
    step(['ArrowUp','ArrowLeft'].includes(e.key)?-1:1)
  }
})
let last=0,amount=0
map.addEventListener('wheel',e=>{
  if(atlas||e.ctrlKey||!e.deltaY)return
  const time=performance.now()
  if(time-last>190)amount=0
  last=time
  if(amount===null)return
  amount+=e.deltaY*(e.deltaMode?16:1)
  if(Math.abs(amount)>44){step(Math.sign(amount));amount=null}
},{passive:true})
let start
map.addEventListener('touchstart',e=>{start=e.touches.length===1?e.touches[0].clientY:null},{passive:true})
map.addEventListener('touchend',e=>{
  if(!atlas&&start!=null){
    const delta=start-e.changedTouches[0].clientY
    if(Math.abs(delta)>52)step(Math.sign(delta))
  }
  start=null
},{passive:true})
function restore(){
  const id=Number(location.hash.split('#work-')[1])-1
  if(nodes[id])active=id
  layout()
}
for(const img of map.querySelectorAll('img')){
  const fit=()=>{img.classList.toggle('portrait',img.naturalHeight>img.naturalWidth);layout()}
  if(img.complete)fit()
  else img.onload=fit
}
restore()
addEventListener('resize',()=>layout())
addEventListener('hashchange',restore)
document.querySelector('.identity').onclick=()=>document.querySelector('#about').showModal()
document.querySelectorAll('dialog').forEach(d=>d.querySelector('.close').onclick=()=>d.close())
const dialog=document.querySelector('#viewer')
const image=dialog.querySelector('img')
const shots=[...map.querySelectorAll('.shot')]
let selected=0
function show(i){
  selected=(i+shots.length)%shots.length
  image.src=shots[selected].href
  image.alt=shots[selected].firstElementChild.alt
  dialog.querySelector('p').textContent=(selected+1)+' / '+shots.length
}
document.querySelector('main').onclick=event=>{
  const shot=event.target.closest('.shot.center')
  if(event.defaultPrevented||!shot||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return
  event.preventDefault()
  show(shots.findIndex(a=>a.href===shot.href))
  dialog.showModal()
}
dialog.querySelectorAll('[data-step]').forEach(button=>{
  button.onclick=()=>show(selected+Number(button.dataset.step))
})
dialog.addEventListener('keydown',e=>{
  if(e.key==='ArrowRight')show(selected+1)
  if(e.key==='ArrowLeft')show(selected-1)
})
let origin
image.ondragstart=()=>false
image.onpointerdown=e=>{origin=e.clientX}
image.onpointercancel=()=>{origin=null}
image.onpointerup=e=>{
  if(origin!=null&&Math.abs(e.clientX-origin)>44)show(selected+(origin>e.clientX?1:-1))
  origin=null
}
