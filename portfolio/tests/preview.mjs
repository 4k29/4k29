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
for(const width of [1440,390,820,320,1024,740]){
 const height=width===740?360:width===820?1180:width>1000?900:844
 await page.setViewportSize({width,height})
 await page.goto(base+'?w='+width)
 await page.evaluate(async()=>{await document.fonts.ready;await Promise.all([...document.querySelectorAll('.strip img')].map(i=>i.decode()))})
 const save=async key=>{await page.waitForTimeout(450);if([390,1440].includes(width)||key==='pair'||key==='essay')await shot(page,key+width)}
 const at=async i=>page.waitForFunction(n=>document.querySelector('.strip').children[n].hasAttribute('aria-current'),i)
 await save('start')
 await page.locator('.compare').click()
 await save('pair')
 await at(1)
 await page.mouse.move(width*.75,height*.64)
 await page.mouse.wheel(0,await page.locator('.reel').evaluate(r=>r.clientHeight))
 await page.waitForTimeout(900)
 console.log('SCROLL',await page.locator('.reel').evaluate(r=>[r.scrollTop,r.clientHeight]))
 await at(2)
 await page.locator('.grid').click()
 await save('overview')
 await page.locator('.sheet button').nth(3).click()
 await at(3)
 await save('essay')
 assert.equal(await page.locator('aside img').getAttribute('src'),'../../assets/waterfront.webp')
 await page.locator('aside a').click()
 await page.keyboard.press('ArrowRight')
 assert.equal(await page.locator('#viewer p').innerText(),'2 / 9')
 await page.keyboard.press('Escape')
 await page.locator('.compare').click()
 await at(3)
 await save('note')
 await page.keyboard.press('End')
 await at(17)
 await page.locator('.identity').click()
 assert(await page.locator('#about').isVisible())
 await page.keyboard.press('Escape')
 await page.emulateMedia({reducedMotion:'reduce'})
 await page.keyboard.press('Home')
 await at(0)
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth && document.documentElement.scrollHeight<=innerHeight+1))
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
