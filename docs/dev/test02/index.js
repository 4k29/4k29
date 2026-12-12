const root = document.documentElement
const photos = document.querySelector('#photos')
const scenes = [...photos.querySelectorAll('.scene')]
const shots = [...photos.querySelectorAll('.shot')]
const logo = photos.querySelector('h1')
const counter = photos.querySelector('.readout')
const down = photos.querySelector('.down')
const header = document.querySelector('nav')
const writing = document.querySelector('#writing')
const track = writing.querySelector('.topics')
const notes = [...track.children]
const reduced = matchMedia('(prefers-reduced-motion:reduce)')
const tall = matchMedia('(max-aspect-ratio:4/5)')
const clamp = n => Math.max(0, Math.min(1,n))
const ramp = (value,start,end) => {
  const t = clamp((value-start)/(end-start))
  return t*t*(3-2*t)
}
let unit, travel, start, distance, pending
function measure(){
  root.classList.toggle('film',!reduced.matches)
  if(reduced.matches){
    paint()
    for(const node of [writing,track,logo,...scenes,...shots,...shots.map(a=>a.firstElementChild)]){
      node.removeAttribute('style')
      node.inert=false
    }
    return
  }
  unit = (photos.offsetHeight-photos.firstElementChild.offsetHeight)/4.5
  start = writing.offsetTop
  travel = Math.max(0,track.scrollWidth-writing.clientWidth+track.offsetLeft*2)
  distance = Math.max(unit,travel*.75)
  writing.style.height = (distance+writing.firstElementChild.offsetHeight)+'px'
  paint()
}
function paint(){
  pending=false
  const rect=writing.getBoundingClientRect()
  const middle=header.offsetTop+header.offsetHeight/2
  header.classList.toggle('paper',rect.top<=middle&&rect.bottom>middle)
  if(reduced.matches) return
  const t=scrollY/unit
  const city=ramp(t,.15,1.06)
  const dusk=ramp(t,1.36,2.29)
  const night=ramp(t,2.57,3.64)
  const current=Number(city>.5)+Number(dusk>.5)+Number(night>.5)
  const room=rect.bottom<=middle ? 5 : rect.top<=middle ? 4 : current
  Array.from(header.children).forEach((link,i)=>{
    if(i===room)link.setAttribute('aria-current','location')
    else link.removeAttribute('aria-current')
  })
  scenes.forEach((scene,i)=>{
    scene.inert=i!==current
    scene.style.visibility=([city<1,city>0&&dusk<1,dusk>0&&night<1,night>0][i])?'visible':'hidden'
  })
  // The wordmark leaves first. Two halves of the next view slide in from opposite sides.
  const exit=ramp(t,0,.59)
  logo.style.transform='translate(-50%,'+(-50-exit*125)+'%) scale('+(1+exit*.6)+')'
  logo.style.opacity=1-exit
  shots[0].firstElementChild.style.transform='scale('+(1+city*.22)+')'
  for(let i=1;i<=2;i++){
    const shift=(i===1?-1:1)*(1-city)*100
    shots[i].style.transform=(tall.matches?'translateX(':'translateY(')+shift+'%)'
  }
  // Open a window across both images, then reveal fireworks in four beats.
  const inset=50*(1-dusk)+'%'
  scenes[2].style.clipPath=tall.matches?'inset('+inset+' 0)':'inset(0 '+inset+')'
  scenes[2].style.transform='scale('+(1.18-.18*dusk)+')'
  for(let i=0;i<4;i++){
    const f=ramp(night,i*.10,.70+i*.10)
    const close=ramp(t,3.76,4.5)
    const shift=(1-f)*(i%2?100:-100)
    shots[i+5].style.transform='translateY('+shift+'%)'
    shots[i+5].firstElementChild.style.transform='scale('+(1.35-.35*f+.45*close)+')'
  }
  counter.firstElementChild.textContent='0'+(current+1)
  counter.style.setProperty('--progress',(1+3*clamp(t/4.5))/6)
  const next=['#city','#sky','#night','#writing'][current]
  if(down.hash!==next) down.hash=next
  const progress=clamp((scrollY-start)/distance)
  track.style.transform='translateX('+(-travel*progress)+'px)'
  writing.style.setProperty('--position',.12+.88*progress)
}
addEventListener('scroll',()=>{
  if(!pending){pending=true;requestAnimationFrame(paint)}
},{passive:true})
addEventListener('resize',measure)
addEventListener('pageshow',measure)
reduced.addEventListener('change',measure)
measure()
document.fonts.ready.then(measure)

// Tab and Shift+Tab must also bring offscreen stories into view.
track.addEventListener('focusin',e=>{
  if(reduced.matches||!e.target.matches(':focus-visible')||!travel)return
  const item=e.target.closest('.note')
  if(!item)return
  writing.firstElementChild.scrollLeft=0
  const center=item.offsetLeft+item.offsetWidth/2+track.offsetLeft-innerWidth/2
  scrollTo(0,start+clamp(center/travel)*distance)
})
down.addEventListener('click',e=>{
  if(e.metaKey||e.ctrlKey||e.shiftKey)return
  e.preventDefault()
  document.querySelector(down.hash).scrollIntoView({behavior:'smooth'})
})

const dialog=document.querySelector('dialog')
const image=dialog.querySelector('img')
let selected=0
function show(i){
  selected=(i+shots.length)%shots.length
  image.src=shots[selected].href
  image.alt=shots[selected].firstElementChild.alt
  dialog.querySelector('p').textContent=(selected+1)+' / '+shots.length
}
shots.forEach((shot,i)=>shot.addEventListener('click',event=>{
  if(event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return
  event.preventDefault()
  show(i)
  dialog.showModal()
}))
dialog.querySelector('.close').onclick=()=>dialog.close()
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
