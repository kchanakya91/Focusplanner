// Only cache this application's public shell, never records or API responses.
const prefix='focus-planner-'+self.registration.scope
const cacheName=prefix+'-1'
const files=['./index.html','./app.js','./modules.js','./home.js','./app.css','./home.css','./icon.svg','./planner.png','./manifest.webmanifest','./device.js','./projects.html','./projects.js','./projects.css','./scrum.js']
self.addEventListener('install',ev=>ev.waitUntil(caches.open(cacheName).then(c=>c.addAll(files))))
self.addEventListener('activate',ev=>ev.waitUntil((async()=>{
  for(let k of await caches.keys())if(k.startsWith(prefix)&&k!==cacheName)await caches.delete(k)
  await self.clients.claim()
})()))
self.addEventListener('fetch',ev=>{
  let url=new URL(ev.request.url)
  if(ev.request.method!=='GET'||!url.href.startsWith(self.registration.scope))return
  const path='./'+(url.pathname.slice(new URL(self.registration.scope).pathname.length)||'index.html')
  if(!files.includes(path))return
  ev.respondWith((async()=>{
    const c=await caches.open(cacheName)
    try{const r=await fetch(ev.request);if(r.ok){await c.put(path,r.clone());return r}}catch{}
    return (await c.match(path))||Response.error()
  })())
})
