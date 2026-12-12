const reel=document.querySelector('.reel')
const items=[...reel.children]
const aside=document.querySelector('aside')
const strip=document.querySelector('.strip')
const sheet=document.querySelector('.sheet')
const index=document.querySelector('#index')
const compare=document.querySelector('.compare')
const reduced=matchMedia('(prefers-reduced-motion:reduce)')
let active=0, pinned=-1, order=items.slice(), pending=false

function jump(i,smooth=false){
  const item=items[i]
  if(i===pinned){unpin(i);return}
  reel.scrollTo({top:item.offsetTop,behavior:smooth&&!reduced.matches?'smooth':'instant'})
  if(!smooth) paint(true)
}
function paint(force=false){
  pending=false
  const height=reel.clientHeight
  if(!height)return
  const position=reel.scrollTop/height
  const slot=Math.max(0,Math.min(order.length-1,Math.round(position)))
  const next=items.indexOf(order[slot])
  if(next!==active||force){
    active=next
    const view=pinned>=0 ? (pinned+1)+'+'+(active+1) : String(active+1)
    const hash=active===0&&pinned<0?'':'#view='+view
    if(location.hash!==hash)history.replaceState(null,'',location.pathname+location.search+hash)
    for(const list of [strip,sheet]){
      Array.from(list.children).forEach((button,i)=>{
        if(i===active)button.setAttribute('aria-current','true')
        else button.removeAttribute('aria-current')
        button.classList.toggle('fixed',i===pinned)
      })
    }
    const thumb=strip.children[active]
    strip.scrollTo({left:thumb.offsetLeft+(thumb.offsetWidth-strip.clientWidth)/2,behavior:reduced.matches?'instant':'smooth'})
  }
  // The entering image moves more slowly than its crop. Native scroll owns all gestures.
  order.forEach((item,i)=>{
    const delta=position-i
    const media=item.firstElementChild
    if(reduced.matches||Math.abs(delta)>1){
      if(media.style.transform)media.style.removeProperty('transform')
      return
    }
    media.style.transform='translateY('+(delta*32)+'%) scale('+(1+Math.abs(delta)*.16)+')'
  })
}
reel.addEventListener('scroll',()=>{
  if(!pending){pending=true;requestAnimationFrame(()=>paint())}
},{passive:true})
function togglePin(i){
  pinned=i
  aside.hidden=i<0
  aside.replaceChildren()
  if(i>=0){
    const copy=items[i].firstElementChild.cloneNode(true)
    copy.removeAttribute('style')
    aside.append(copy)
  }
  items.forEach((item,j)=>item.hidden=j===pinned)
  order=items.filter(item=>!item.hidden)
  compare.setAttribute('aria-pressed',i>=0)
  const text=i<0?'並べる':'解除'
  compare.querySelector('span').textContent=text
  compare.title=text
  compare.setAttribute('aria-label',text)
}
function unpin(i){
  togglePin(-1)
  jump(i)
}
compare.onclick=()=>{
  if(pinned>=0){unpin(active);return}
  const i=active
  togglePin(i)
  jump((i+1)%items.length)
}
items.forEach((item,i)=>{
  const img=item.querySelector('img')
  const title=item.querySelector('h2')?.textContent
  for(const list of [strip,sheet]){
    const button=document.createElement('button')
    const thumb=new Image()
    thumb.src=img.src
    thumb.alt=''
    thumb.fetchPriority='low'
    button.append(thumb)
    button.setAttribute('aria-label',(i+1)+' '+(title||img.alt))
    if(title&&list===sheet){
      const label=document.createElement('span')
      label.textContent=title
      button.append(label)
    }
    button.onclick=()=>{
      if(index.open)index.close()
      jump(i,Math.abs(i-active)===1)
    }
    list.append(button)
  }
})
document.querySelector('.grid').onclick=()=>{
  index.showModal()
  sheet.children[active].focus()
}
document.querySelector('.identity').onclick=()=>document.querySelector('#about').showModal()
document.querySelectorAll('dialog').forEach(dialog=>{
  dialog.querySelector('.close').onclick=()=>dialog.close()
  dialog.onclick=e=>{if(e.target===dialog)dialog.close()}
})
document.addEventListener('keydown',e=>{
  if(e.ctrlKey||e.altKey||e.metaKey||document.querySelector('dialog[open]'))return
  if(e.key==='Escape'&&pinned>=0){unpin(active);return}
  const slot=order.indexOf(items[active])
  const moves={ArrowLeft:slot-1,ArrowRight:slot+1,ArrowUp:slot-1,ArrowDown:slot+1,Home:0,End:order.length-1}
  if(!Object.hasOwn(moves,e.key))return
  e.preventDefault()
  const next=items.indexOf(order[Math.max(0,Math.min(order.length-1,moves[e.key]))])
  if(strip.contains(e.target))strip.children[next].focus({preventScroll:true})
  if(reel.contains(e.target)&&e.target!==reel)items[next].firstElementChild.focus({preventScroll:true})
  jump(next,Math.abs(next-active)===1)
})
// Preserve the browser's scrolling and momentum. If a short wheel notch snaps
// back to its starting frame, finish the requested step after it settles.
let gesture
reel.addEventListener('wheel',event=>{
  if(event.ctrlKey||Math.abs(event.deltaX)>=Math.abs(event.deltaY))return
  if(!gesture)gesture={from:active,amount:0}
  gesture.amount+=event.deltaY*(event.deltaMode===1?16:event.deltaMode===2?reel.clientHeight:1)
  clearTimeout(gesture.timeout)
  gesture.timeout=setTimeout(()=>{
    const {from,amount}=gesture
    gesture=null
    if(active!==from||Math.abs(amount)<42||document.querySelector('dialog[open]'))return
    const candidate=order[order.indexOf(items[from])+Math.sign(amount)]
    if(candidate)jump(items.indexOf(candidate),true)
  },230)
},{passive:true})
function restore(){
  const match=location.hash.match(/^#view=(\d+)(?:\+(\d+))?$/)
  if(!match)return
  const first=Number(match[1])-1
  const second=Number(match[2])-1
  if(!items[first])return
  const pair=items[second]&&second!==first
  togglePin(pair?first:-1)
  jump(pair?second:first)
}
restore()
addEventListener('hashchange',restore)
new ResizeObserver(()=>jump(active)).observe(reel)
reduced.addEventListener('change',()=>paint(true))
paint(true)

const dialog=document.querySelector('#viewer')
const image=dialog.querySelector('img')
const shots=[...reel.querySelectorAll('.shot')]
let selected=0
function show(i){
  selected=(i+shots.length)%shots.length
  image.src=shots[selected].href
  image.alt=shots[selected].firstElementChild.alt
  dialog.querySelector('p').textContent=(selected+1)+' / '+shots.length
}
document.querySelector('main').onclick=event=>{
  const shot=event.target.closest('.shot')
  if(!shot||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return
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
