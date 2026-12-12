import ort from 'onnxruntime-node'
import sharp from 'sharp'
const net=await ort.InferenceSession.create('model.onnx',{intraOpNumThreads:3})
const batch=["https://4k29.github.io/tecirc/images/optimized/memory/san-francisco-04.jpg-1280.webp","https://4k29.github.io/tecirc/images/optimized/memory/san-francisco-03.jpg-1280.webp","../../docs/assets/ferris-wheel.webp","../../docs/assets/img_4366.webp","../../docs/assets/waterfront.webp","../../docs/assets/golden-fireworks.webp","../../docs/assets/fireworks.webp","../../docs/assets/fireworks-reflection.webp","../../docs/assets/img_3578.webp"]
for(const [i,path] of batch.entries()){
 const file=path.startsWith('https')?Buffer.from(await(await fetch(path)).arrayBuffer()):path
 const n=518, size=n*n
 const rgb=await sharp(file).resize(n,n,{fit:'fill'}).removeAlpha().raw().toBuffer()
 const input=new Float32Array(size*3)
 for(let k=0;k<3;k++)for(let j=0;j<size;j++)input[k*size+j]=(rgb[3*j+k]/255-[.485,.456,.406][k])/[.229,.224,.225][k]
 const result=await net.run({[net.inputNames[0]]:new ort.Tensor('float32',input,[1,3,n,n])})
 const values=result[net.outputNames[0]].data
 const sorted=values.slice().sort(),low=sorted[100],high=sorted[size-100]
 const gray=Buffer.from(values.map(x=>Math.max(0,Math.min(255,(x-low)/(high-low)*255))))
 const jpg=await sharp(gray,{raw:{width:n,height:n,channels:1}}).resize(256).greyscale().jpeg({quality:89}).toBuffer()
 for(const chunk of jpg.toString('base64').match(/.{1,5800}/g))console.log('SHOT','d'+i,chunk)
}
