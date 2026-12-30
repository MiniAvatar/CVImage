'use strict'
const params=new URLSearchParams(location.search)
const host=document.querySelector('section')
const out=document.querySelector('output')
const runs=Math.max(1,Math.min(7,Number(params.get('runs'))||1))
const stamps=[]
const cold=params.has('cold')||runs>1
const newPage=()=>{
 const first=cold?'./cold/'+Math.random().toString(36).slice(2)+'/':'./'
 return first+location.hash
}
const median=name=>{
 const a=stamps.map(r=>r[name]).filter(Number.isFinite).sort((a,b)=>a-b)
 return a.length?Math.round((a[Math.floor((a.length-1)/2)]+a[Math.floor(a.length/2)])/2):'—'
}
function start(){
const frame=document.createElement('iframe')
frame.width=Math.max(280,Math.min(2000,Number(params.get('w'))||1280))
frame.height=Math.max(420,Math.min(1280,Number(params.get('h'))||900))
frame.title='CVImage'
frame.allow='autoplay \'none\'; microphone \'none\''
frame.addEventListener('load',()=>{
 const w=frame.contentWindow,d=w.document,perf=w.performance
 let stamp=0
 const tick=()=>{
  const pics=Array.from(d.querySelectorAll(d.querySelector('dialog[open]')?'.stage img':'.preview img')).filter(im=>{
   const r=im.getBoundingClientRect()
   return r.top<w.innerHeight&&r.bottom>0
  })
  const counts=d.querySelectorAll('.freq-line').length
  if(counts>1||pics.length&&pics.every(im=>im.complete&&im.naturalWidth)){
   if(stamp){
    const ready=Math.ceil(perf.now())
    setTimeout(()=>{
     const nav=perf.getEntriesByType('navigation')[0]
     const reqs=[nav,...perf.getEntriesByType('resource').filter(r=>r.name.startsWith(location.origin+'/'))]
     const bytes=reqs.reduce((a,r)=>a+r.encodedBodySize,0)
     const network=reqs.filter(r=>r.transferSize>0)
     const fcp=perf.getEntriesByName('first-contentful-paint')[0]?.startTime
     const overflow=Math.max(0,d.documentElement.scrollWidth-w.innerWidth)
     const finish=Math.ceil(Math.max(...reqs.map(r=>r.responseEnd)))
     const dom=Math.ceil(perf.getEntriesByName('cvimage-ready')[0]?.startTime||nav.domInteractive)
     const ttfb=Math.ceil(nav.responseStart)
     stamps.push({fcp:Math.round(fcp),ready,network:network.length,ttfb,dom,finish,bytes:Math.round(bytes/1024),overflow,n:reqs.length,pics:pics.length})
     out.textContent=`${w.innerWidth}×${w.innerHeight}  ${cold?'冷启动':'常规'} ${stamps.length}/${runs}  FCP ${median('fcp')} ms  可见 ${median('pics')} 图 ${median('ready')} ms  请求 ${median('n')}（网络 ${median('network')}）  内容 ${median('bytes')} KiB  溢出 ${Math.max(...stamps.map(r=>r.overflow))} px  响应/列表/资源 ${median('ttfb')}/${median('dom')}/${median('finish')} ms  逐次 ${stamps.map(r=>(r.fcp||'—')+'/'+r.ready).join(' · ')}`
     if(stamps.length<runs)start()
    },550)
    return
   }
   stamp=1
  }
  if(perf.now()<20000)requestAnimationFrame(tick)
  else out.textContent='可视区域有未完成图片'
 }
 requestAnimationFrame(tick)
})
frame.src=newPage()
host.replaceChildren(frame)
}
start()
