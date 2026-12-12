import {chromium} from 'playwright-core'
import assert from 'node:assert/strict'
const browser = await chromium.launch({channel:'chrome'})
async function shot(page,key) {
  const jpg = (await page.screenshot({type:'jpeg',quality:78})).toString('base64')
  for(const chunk of jpg.match(/.{1,6400}/g)) console.log('SHOT',key,chunk)
}
const p = await browser.newPage({viewport:{width:1040,height:670}})
await p.goto("http://localhost:8050/")
await p.setContent('<style>body{display:grid;grid-template-columns:repeat(4,1fr);font:14px sans-serif}img{display:block;width:248px;height:200px;object-fit:contain}</style>'+["waterfront","ferris-wheel","fireworks","img_3578","golden-fireworks","fireworks-reflection","img_4366","tecirc","note-touch-macbookpro","note-ai-future","note-ai-and-experience","note-nothing-headphone-1"].map(x=>'<div><img src="http://localhost:8050/assets/'+x+'.webp">'+x+'</div>').join(''))
await shot(p,'photos')
await browser.close()
