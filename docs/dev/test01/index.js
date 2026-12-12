const gallery = document.querySelector('#photos')
const strip = gallery.querySelector('.strip')
const frames = [...strip.querySelectorAll('a')]
const mobile = gallery.querySelector('.mobile-photo')
const screen = mobile.querySelector('img')
const dialog = document.querySelector('dialog')
const large = dialog.querySelector('img')
const small = matchMedia('(max-width:740px)')
const caption = gallery.querySelector('.controls p')
let index = frames.findIndex(frame => frame.hasAttribute('aria-current'))
let returnTo, surface
function updateSurface(){
  const photo=dialog.open ? large : small.matches ? screen : frames[index].querySelector('img')
  surface?.(index,frames[index].href,photo)
}
import('./depth.js').then(m=>m.createDepth(gallery.querySelector('.depth'))).then(fn=>{
  surface=fn
  updateSurface()
}).catch(()=>{ /* The static gallery also works without WebGL. */ })
document.querySelectorAll('.note').forEach((a,i)=>a.style.setProperty('--tilt', [5,-6,3,-4,6,-3,4,-6,3][i]+'deg'))
const dice=gallery.querySelector('.dice')
let rolls=0
dice.onclick=()=>{
  dice.firstElementChild.style.transform='rotate('+ ++rolls*270+'deg)'
  render(index+1+Math.floor(Math.random()*(frames.length-1)))
}

function render(next) {
  frames[index].removeAttribute('aria-current')
  index = (next + frames.length) % frames.length
  const frame = frames[index]
  const image = frame.querySelector('img')
  frame.setAttribute('aria-current','true')
  mobile.hidden = !small.matches
  if (small.matches) {
    screen.src = frame.href
    screen.alt = image.alt
    screen.classList.toggle('portrait', image.naturalHeight > image.naturalWidth)
    mobile.setAttribute('aria-label', image.alt + 'を拡大')
  }
  caption.textContent = image.alt
  frames.forEach((f,i)=>{
    const offset=i-index
    f.style.setProperty('--i',i)
    f.style.setProperty('--angle', Math.sign(offset)*22+'deg')
    f.style.setProperty('--lift', Math.min(5,Math.abs(offset))*-1.4+'%')
  })
  if (dialog.open) {
    large.src = frame.href
    large.alt = image.alt
    dialog.querySelector('p').textContent = (index + 1) + ' / ' + frames.length + '　' + image.alt
  }
  updateSurface()
}

function expand(event) {
  returnTo = event.currentTarget
  dialog.showModal()
  render(index)
}
dialog.querySelector('.close').onclick = () => dialog.close()
dialog.addEventListener('close', () => {
  updateSurface()
  const focus = frames.includes(returnTo) || returnTo?.hidden ? frames[index] : returnTo
  focus?.focus({preventScroll:true})
})
screen.onload = () => screen.classList.toggle('portrait',screen.naturalHeight > screen.naturalWidth)
mobile.onclick = gallery.querySelector('.zoom').onclick = expand
frames.forEach((frame,i) => {
  frame.onclick = event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
    event.preventDefault()
    if (i === index) expand(event)
    else render(i)
  }
})
document.querySelectorAll('[data-step]').forEach(button => {
  button.onclick = () => render(index + Number(button.dataset.step))
})
for (const region of [gallery,dialog]) {
  region.addEventListener('keydown',event => {
    if (event.altKey || event.ctrlKey || event.metaKey) return
    if (!['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) return
    event.preventDefault()
    const moves = {ArrowLeft:index-1, ArrowRight:index+1, Home:0, End:frames.length-1}
    render(moves[event.key])
    if (strip.contains(event.target)) frames[index].focus({preventScroll:true})
  })
}
for (const surface of [mobile,large]) {
  let start
  surface.addEventListener('dragstart',event=>event.preventDefault())
  surface.addEventListener('pointerdown',event => {
    start = event.isPrimary ? [event.clientX,event.clientY] : null
  })
  surface.addEventListener('pointercancel',()=> { start = null })
  surface.addEventListener('pointerup',event => {
    if (!start) return
    const dx = event.clientX - start[0], dy = event.clientY - start[1]
    start = null
    const exploring=(surface===mobile?mobile:dialog).querySelector('canvas.cloud') && !matchMedia('(prefers-reduced-motion:reduce)').matches
    if (Math.abs(dx) < Math.max(exploring ? 10 : 36,Math.abs(dy)*1.5)) return
    if (!exploring) render(index + (dx < 0 ? 1 : -1))
    const cancel = e => {e.stopPropagation();e.preventDefault()}
    surface.addEventListener('click',cancel,{capture:true,once:true})
    setTimeout(()=>surface.removeEventListener('click',cancel,true),350)
  })
}
// Keep each open frame close to the original photograph's aspect ratio.
function fitFrames() {
  if (small.matches) return
  const available = strip.clientWidth - parseFloat(getComputedStyle(strip).columnGap) * (frames.length - 1)
  const photos = frames.map(frame => frame.querySelector('img'))
  const height = photos[0].clientHeight
  photos.forEach((image,i) => {
    if (!image.naturalWidth) return
    const width = Math.min(available * .6, height * image.naturalWidth / image.naturalHeight)
    frames[i].style.setProperty('--weight', (frames.length-1)*width/(available-width))
  })
}
new ResizeObserver(fitFrames).observe(strip)
strip.addEventListener('load',fitFrames,true)
small.addEventListener('change', () => render(index))
gallery.querySelector('.controls').hidden = false
render(index)
