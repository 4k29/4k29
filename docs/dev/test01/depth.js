// One movable surface for the strip, mobile viewer and dialog.
// Maps are relative inverse depth (Depth Anything V2 Small), ordered like the strip.
export async function createDepth(toggle) {
  const canvas = document.createElement('canvas')
  canvas.setAttribute('aria-hidden','true')
  const gl = canvas.getContext('webgl2',{alpha:false,antialias:false})
  if (!gl) return
  const program = gl.createProgram()
  function attach(type, source) {
    const shader = gl.createShader(type)
    gl.shaderSource(shader, '#version 300 es\nprecision highp float;\n' + source)
    gl.compileShader(shader)
    if (!gl.getShaderParameter(shader,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader))
    gl.attachShader(program,shader)
  }
  attach(gl.VERTEX_SHADER,`
    uniform sampler2D relief;
    uniform vec2 view;
    uniform float spread, size;
    out vec2 uv;
    void main(){
      if(spread == 0.){
        uv = vec2((gl_VertexID<<1)&2,gl_VertexID&2);
        gl_Position = vec4(uv.x*2.-1.,1.-uv.y*2.,0.,1.);
      } else {
        // Stable jitter avoids grid interference when the cloud is scaled.
        vec2 cell = vec2(gl_VertexID%256,gl_VertexID/256);
        vec2 jitter = fract(sin(vec2(dot(cell,vec2(12.98,78.23)),dot(cell,vec2(39.5,11.7))))*43758.55);
        uv = (cell+jitter)/256.;
        float d = texture(relief,uv).r;
        vec2 p = (uv-.5)*vec2(2.,-2.);
        vec2 angle = vec2(.39,-.19)+view*vec2(.85,-.68);
        vec2 cloud = p*(.72+.16*d)*cos(angle) + sin(angle)*(d-.42)*.76;
        gl_Position = vec4(mix(p,cloud,spread),-d,1.);
        gl_PointSize = max(1.,size*(1.35-.90*spread));
      }
    }`)
  attach(gl.FRAGMENT_SHADER,`
    in vec2 uv;
    uniform sampler2D photo, relief;
    uniform float spread;
    uniform vec2 view;
    out vec4 color;
    void main(){
      if(spread > 0.){
        vec3 rgb = texture(photo,uv).rgb;
        color = vec4(mix(rgb,sqrt(rgb)*1.12+.10,spread),1.);
      } else {
        vec2 base = (uv-.5)*.95+.5;
        float d = texture(relief,base).r;
        color = texture(photo,base + view*(d-.36)*.038);
      }
    }`)
  gl.linkProgram(program)
  if (!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program))
  gl.useProgram(program)
  gl.enable(gl.DEPTH_TEST)
  gl.depthFunc(gl.LEQUAL)
  gl.clearColor(.022,.022,.026,1)
  const loc = key => gl.getUniformLocation(program,key)
  const view = loc('view'), spread = loc('spread'), size = loc('size')
  const textures = ['photo','relief'].map((key,i)=>{
    gl.uniform1i(loc(key),i)
    const tex = gl.createTexture()
    gl.activeTexture(gl.TEXTURE0+i)
    gl.bindTexture(gl.TEXTURE_2D,tex)
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR)
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE)
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE)
    return (img)=>{
      gl.activeTexture(gl.TEXTURE0+i)
      gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,img)
    }
  })
  const maps = await fetch('./depth.json').then(r=>r.json())
  const reduce = matchMedia('(prefers-reduced-motion:reduce)')
  let run=0, raf=0, x=0, y=0, tx=0, ty=0, amount=0, points=false, target
  function request(){
    if (!raf && canvas.isConnected) raf=requestAnimationFrame(draw)
  }
  function draw(){
    raf=0
    const goal = Number(points)
    const ease = reduce.matches ? 1 : .115
    x+=(tx-x)*ease
    y+=(ty-y)*ease
    amount+=(goal-amount)*ease
    if(Math.abs(goal-amount)<.003) amount=goal
    gl.uniform2f(view,x,y)
    gl.uniform1f(spread,amount)
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT)
    if(amount) gl.drawArrays(gl.POINTS,0,256*256)
    else gl.drawArrays(gl.TRIANGLES,0,3)
    if(Math.abs(tx-x)+Math.abs(ty-y)>.002 || amount!==goal) request()
  }
  function move(a,b){
    tx=reduce.matches?0:Math.max(-1,Math.min(1,a))
    ty=reduce.matches?0:Math.max(-1,Math.min(1,b))
    request()
  }
  window.addEventListener('pointermove',event=>{
    if(!target || reduce.matches) return
    const r=target.getBoundingClientRect()
    if(r.bottom<0 || r.top>innerHeight) return
    move(2*(event.clientX-r.left)/r.width-1,2*(event.clientY-r.top)/r.height-1)
  },{passive:true})
  window.addEventListener('scroll',()=>{
    if(!target || reduce.matches) return
    const r=target.getBoundingClientRect()
    if(r.bottom>0 && r.top<innerHeight) move(0,1-(2*r.top+r.height)/innerHeight)
  },{passive:true})
  reduce.onchange=()=>move(0,0)
  toggle.onclick=()=>{
    points=!points
    canvas.classList.toggle("cloud",points)
    toggle.setAttribute('aria-pressed',points)
    move(0,0)
  }
  canvas.addEventListener('webglcontextlost',()=>{run++;canvas.remove();toggle.hidden=true})
  async function read(url){
    const img=new Image()
    img.crossOrigin='anonymous'
    img.src=url
    await img.decode()
    return img
  }
  return async (i,url,img)=>{
    const id=++run
    canvas.remove()
    target=null
    try {
      const [photo,map]=await Promise.all([read(url),read(maps[i])])
      if(id!==run) return
      target=img
      const scale=Math.min(1,1500/Math.max(photo.width,photo.height))
      canvas.width=Math.round(photo.width*scale)
      canvas.height=Math.round(photo.height*scale)
      gl.viewport(0,0,canvas.width,canvas.height)
      gl.uniform1f(size,Math.max(canvas.width,canvas.height)/256)
      textures[0](photo)
      textures[1](map)
      img.after(canvas)
      toggle.hidden=false
      x=reduce.matches?0:-.94
      y=reduce.matches?0:.5
      move(0,0)
    } catch {
      if(id===run) toggle.hidden=true
    }
  }
}
