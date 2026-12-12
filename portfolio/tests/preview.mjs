import {chromium} from 'playwright-core'
import assert from 'node:assert/strict'
const browser = await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']})
async function shot(page,key) {
  const jpg = (await page.screenshot({type:'jpeg',quality:78})).toString('base64')
  for(const chunk of jpg.match(/.{1,6400}/g)) console.log('SHOT',key,chunk)
}
const base = 'http://localhost:8050/dev/test01/'
const page = await browser.newPage({deviceScaleFactor:.65})
const errors=[]
page.on('pageerror',e=>errors.push(e.message))
page.on('response',r=>{if(r.status()>=400)errors.push(r.url())})
page.setDefaultTimeout(13000)
for(const width of [1440,390,820,320,1024,740]) {
 const height=width===740?360:width>1000?900:width===820?1180:844
 await page.setViewportSize({width,height})
 await page.goto(base+'?w='+width)
 await page.evaluate(async()=>{await document.fonts.ready; await Promise.all([...document.images].filter(a=>a.src).map(i=>{i.loading='eager';return i.decode()}))})
 const save=async key=>{await page.waitForTimeout(160);if(width===390||width===1440||['notes','city'].includes(key))await shot(page,key+width)}
 const go=async y=>page.evaluate(y=>scrollTo(0,y),y)
 await save('start')
 await page.locator('.down').click()
 await page.waitForFunction(()=>Math.abs(scrollY/innerHeight-1.12)<.02)
 await save('city')
 await page.locator('.shot').nth(1).click()
 await page.keyboard.press('ArrowRight')
 assert.equal(await page.locator('dialog p').innerText(),'3 / 9')
 await page.keyboard.press('Escape')
 for(const [key,x] of [['wipe',1.85],['sky',2.35],['night',3.73]]){
   await go(x*height);await save(key)
 }
 await page.locator('nav a').nth(1).click()
 await save('notes')
 await page.evaluate(()=>scrollTo(0,document.querySelector('#profile').offsetTop-innerHeight))
 await save('last')
 assert(await page.locator('.note').last().evaluate(a=>a.getBoundingClientRect().right<=innerWidth+1))
 await page.locator('nav a').nth(1).click()
 await page.locator('.note').first().focus()
 for(let n=1;n<9;n++)await page.keyboard.press('Tab')
 await page.waitForTimeout(150)
 assert(await page.locator('.note').last().evaluate(a=>a.getBoundingClientRect().right<=innerWidth+1))
 await page.locator('nav a').last().click()
 await save('end')
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
 await page.locator('footer a').click()
 await page.emulateMedia({reducedMotion:'reduce'})
 await page.waitForFunction(()=>!document.documentElement.classList.contains('film'))
 assert.equal(await page.locator('.shot:visible').count(),9)
 assert.equal(await page.locator('.note:visible').count(),9)
 await page.emulateMedia({reducedMotion:'no-preference'})
 console.log('PASS',width)
}
const links = await page.locator('.note').evaluateAll(items=>items.map(a=>a.href))
for(const url of links){
  const r=await page.request.get(url)
  assert.equal(r.status(),200,url)
}
console.log('ERRORS',errors)
await browser.close()
assert.deepEqual(errors,[])
