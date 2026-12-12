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
let returnTo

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
  if (dialog.open) {
    large.src = frame.href
    large.alt = image.alt
    dialog.querySelector('p').textContent = (index + 1) + ' / ' + frames.length + '　' + image.alt
  }
}

function expand(event) {
  returnTo = event.currentTarget
  dialog.showModal()
  render(index)
}
dialog.querySelector('.close').onclick = () => dialog.close()
dialog.addEventListener('close', () => returnTo?.focus({preventScroll:true}))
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
  surface.addEventListener('pointerdown',event => {
    start = event.isPrimary ? [event.clientX,event.clientY] : null
  })
  surface.addEventListener('pointercancel',()=> { start = null })
  surface.addEventListener('pointerup',event => {
    if (!start) return
    const dx = event.clientX - start[0], dy = event.clientY - start[1]
    start = null
    if (Math.abs(dx) < Math.max(36,Math.abs(dy)*1.5)) return
    render(index + (dx < 0 ? 1 : -1))
    const cancel = e => {e.stopPropagation();e.preventDefault()}
    surface.addEventListener('click',cancel,{capture:true,once:true})
    setTimeout(()=>surface.removeEventListener('click',cancel,true),350)
  })
}
small.addEventListener('change', () => render(index))
gallery.querySelector('.controls').hidden = false
render(index)
