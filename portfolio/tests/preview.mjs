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
 const save=async key=>{await page.waitForTimeout(520);if(width===390||width===1440||['map','atlas'].includes(key))await shot(page,key+width)}
 await page.goto(base.replace('01','02')+'?w='+width)
 await page.evaluate(()=>document.fonts.ready)
 await save('sun')
 await page.locator('.down').click()
 await page.waitForFunction(()=>Math.abs(scrollY/innerHeight-1.12)<.02)
 await save('city')
 await page.locator('.shot').nth(1).click()
 await page.keyboard.press('ArrowRight')
 assert.equal(await page.locator('dialog p').innerText(),'3 / 9')
 await page.keyboard.press('Escape')
 await page.locator('nav a').nth(3).click()
 await save('fire')
 await page.locator('nav a').nth(4).click()
 await save('notes')
 await page.locator('.note').first().focus()
 for(let n=1;n<9;n++)await page.keyboard.press('Tab')
 await page.waitForTimeout(180)
 assert(await page.locator('.note').last().evaluate(a=>a.getBoundingClientRect().right<=innerWidth+1))
 await page.locator('nav a').last().click()
 await save('end')
 await page.emulateMedia({reducedMotion:'reduce'})
 await page.waitForFunction(()=>!document.documentElement.classList.contains('film'))
 assert.equal(await page.locator('.shot:visible').count(),9)
 await page.emulateMedia({reducedMotion:'no-preference'})
 console.log('PASS 02',width)
 await page.goto(base.replace('01','03')+'?w='+width)
 await page.evaluate(()=>document.fonts.ready)
 await save('map')
 assert.equal(await page.locator('main a:visible').count(),5)
 await page.locator('#n4').click()
 await save('article')
 assert((await page.locator('.center').getAttribute('href')).includes('tecirc/notes/'))
 await page.locator('.back').click()
 await page.waitForTimeout(550)
 await page.locator('.center').click()
 assert(await page.locator('#viewer').isVisible())
 await page.keyboard.press('Escape')
 await page.locator('.all').click()
 await save('atlas')
 assert.equal(await page.locator('main a:visible').count(),18)
 await page.locator('#n2').click()
 await save('portrait')
 assert.equal(await page.locator('main a:visible').count(),5)
 assert(!await page.locator('#viewer').isVisible())
 await page.mouse.move(width/2,height/2)
 await page.mouse.wheel(0,100)
 await page.waitForTimeout(600)
 assert.equal(await page.locator('.center').getAttribute('id'),'n3')
 await page.keyboard.press('ArrowDown')
 await page.reload()
 assert.equal(await page.locator('.center').getAttribute('id'),'n4')
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
 await page.emulateMedia({reducedMotion:'reduce'})
 await page.waitForTimeout(600)
 for(let i=0;i<18;i++){
   await page.keyboard.press('ArrowDown')
   assert.equal(await page.locator('main a:visible').count(),5)
   const check=await page.evaluate(()=>[...document.querySelectorAll('main a:not([hidden])')].every(a=>{
     const b=a.getBoundingClientRect()
     return b.left>=0&&b.top>=0&&b.right<=innerWidth&&b.bottom<=innerHeight
   }))
   assert(check,'overflow '+width+' '+i)
 }
 await page.emulateMedia({reducedMotion:'no-preference'})
 if(width===390){
   await page.evaluate(()=>{
     for(const [kind,y] of [['touchstart',420],['touchend',150]]){
       const map=document.querySelector('main')
       const t=new Touch({identifier:2,target:map,clientX:170,clientY:y})
       map.dispatchEvent(new TouchEvent(kind,{touches:kind==='touchstart'?[t]:[],changedTouches:[t]}))
     }
   })
   assert.equal(await page.locator('.center').getAttribute('id'),'n5')
 }
 console.log('PASS 03',width)
}
console.log('ERRORS',errors)
await browser.close()
assert.deepEqual(errors,[])