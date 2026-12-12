import {chromium} from 'playwright-core'
import assert from 'node:assert/strict'
const browser = await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']})
async function shot(page,key) {
  const jpg = (await page.screenshot({type:'jpeg',quality:78})).toString('base64')
  for(const chunk of jpg.match(/.{1,6400}/g)) console.log('SHOT',key,chunk)
}

const page=await browser.newPage()
await page.goto('https://4k29.github.io/tecirc/memory/')
const urls=await page.locator('.note-index-item a').evaluateAll(links=>links.map(a=>a.href))
const images=[]
for(const url of urls.slice(0,15)){
 await page.goto(url,{waitUntil:'domcontentloaded'})
 let photos=await page.evaluate(()=>Array.from(document.images,i=>i.currentSrc||i.src).filter(s=>s.includes('memory/')))
 console.log('ALBUM',url,await page.title(),photos.length)
 for(let src of [...new Set(photos)].slice(0,12)){
   console.log('IMAGE',images.length,src)
   images.push(src)
 }
}
for(let i=0;i<images.length;i+=36){
 await page.setViewportSize({width:900,height:720})
 await page.setContent('<style>body{margin:0;display:grid;grid-template-columns:repeat(6,1fr);background:#222;color:white}img{height:99px;width:150px;object-fit:contain}</style>'+images.slice(i,i+36).map((src,k)=>'<div><img src="'+src.replace(/-\d+\.webp/,'-640.webp')+'"><br>'+(i+k)+'</div>').join(''))
 await shot(page,'gallery'+i)
}
await browser.close()