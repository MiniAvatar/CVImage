'use strict'
;(()=>{
 const fields=new URLSearchParams(location.search)
 const runs=Math.max(1,Math.min(5,Number(fields.get('runs'))||1))
 const key='cvimage-local-check'
 const width=innerWidth,height=innerHeight
 const origin=location.origin
 const sample=fields.has('more')?JSON.parse(sessionStorage.getItem(key)||'[]'):[]
 const changed=()=>document.visibilityState!=='visible'
 let hidden=changed(),ready=0,maxPaint=0
 addEventListener('visibilitychange',()=>{hidden=hidden||changed()})
 if(PerformanceObserver.supportedEntryTypes.includes('largest-contentful-paint'))new PerformanceObserver(items=>{
  for(const e of items.getEntries())maxPaint=Math.ceil(e.startTime)
 }).observe({type:'largest-contentful-paint',buffered:true})
 const observe=()=>{
  const images=Array.from(document.querySelectorAll(document.querySelector('dialog[open]')?'.stage img':'.preview img')).filter(im=>{
   const r=im.getBoundingClientRect()
   return r.top<height&&r.bottom>0
  })
  const empty=document.querySelectorAll('.freq-line').length>1
  if(empty||images.length&&images.every(im=>im.complete&&im.naturalWidth)){
   if(ready)return
   ready=Math.ceil(performance.now())
   Promise.all(images.map(im=>im.decode().catch(()=>null))).then(()=>{
    const decoded=Math.ceil(performance.now())
    setTimeout(()=>finish(images.length,decoded),1200)
   })
   return
  }
  if(performance.now()<24000)setTimeout(observe,24)
  else document.querySelector('main').prepend(document.createTextNode('本机计时未完成'))
 }
 const finish=(n,decoded)=>{
  const nav=performance.getEntriesByType('navigation')[0]
  const reqs=[nav,...performance.getEntriesByType('resource').filter(r=>r.name.startsWith(origin+'/'))]
  const values={ttfb:Math.ceil(nav.responseStart),list:Math.ceil(performance.getEntriesByName('cvimage-ready')[0]?.startTime||nav.domInteractive),first:Math.ceil(performance.getEntriesByName('first-contentful-paint')[0]?.startTime)||null,lcp:maxPaint||null,last:Math.ceil(Math.max(...reqs.map(r=>r.responseEnd))),ready,decoded,requested:reqs.length,transferred:reqs.filter(r=>r.transferSize>0).length,kib:Math.round(reqs.reduce((s,r)=>s+r.encodedBodySize,0)/1024),pics:n,overflow:Math.max(0,document.documentElement.scrollWidth-width),hidden}
  sample.push(values)
  if(sample.length<runs){
   sessionStorage.setItem(key,JSON.stringify(sample))
   const next='/probe/'+Math.random().toString(36).slice(2)+'/?runs='+runs+'&more=1'+location.hash
   location.replace(next)
   return
  }
  sessionStorage.removeItem(key)
  const med=field=>{
   const a=sample.map(r=>r[field]).filter(Number.isFinite).sort((a,b)=>a-b)
   return a.length?Math.round((a[Math.floor(a.length/2)]+a[Math.ceil(a.length/2)-1])/2):'—'
  }
  const group=document.createElement('output')
  group.setAttribute('role','status')
  group.style.cssText='position:fixed;left:8px;right:8px;bottom:10px;z-index:1000;pointer-events:none;padding:7px 9px;color:white;background:#13223ceb;font:12px/1.5 system-ui;white-space:normal;border-radius:6px'
  group.textContent=`独立计时 ${width}×${height}  ${runs} 次  响应/列表/首绘/最大绘制/资源/解码 ${['ttfb','list','first','lcp','last','decoded'].map(med).join('/')} ms  ${med('pics')} 图  ${med('requested')} 请求  ${med('transferred')} 传输  ${med('kib')} KiB  溢出 ${Math.max(...sample.map(r=>r.overflow))} px  后台 ${sample.filter(r=>r.hidden).length}  单次 ${sample.map(r=>[r.first||'—',r.lcp||'—',r.last,r.decoded].join('/')).join(' · ')}`
  document.body.append(group)
 }
 addEventListener('DOMContentLoaded',observe,{once:true})
})()
