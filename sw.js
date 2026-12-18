const CACHE='vk-v753';
const FILES=['./index.html','./manifest.json','./icon.png','./icon512.png','./companies.json','./analyses.json','./market.json','./signals.json'];
self.addEventListener('install',e=>{e.waitUntil(caches.open(CACHE).then(c=>c.addAll(FILES)).then(()=>self.skipWaiting()))});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('vk-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim()))});
self.addEventListener('fetch',e=>{
  if(e.request.method!=='GET'||new URL(e.request.url).origin!==location.origin)return;
  e.respondWith(fetch(e.request).then(async r=>{if(r.ok){let cache=await caches.open(CACHE);await cache.put(e.request,r.clone())}return r}).catch(async()=>await caches.match(e.request,{ignoreSearch:true})||(e.request.mode==='navigate'?await caches.match('./index.html'):Response.error())));
});
self.addEventListener('push',e=>{
  let p={}; try{p=e.data?.json()||{}}catch{}
  e.waitUntil(self.registration.showNotification(String(p.title||'Värdekompassen'),{
    body:String(p.body||'Öppna appen för att läsa bevakningen.'),icon:'./icon.png',badge:'./icon.png',
    tag:String(p.tag||'vk'), data:{url:p.url||'./index.html'}
  }));
});
self.addEventListener('notificationclick',e=>{
  e.notification.close();
  e.waitUntil((async()=>{
    let target=new URL('./index.html',self.registration.scope);try{const u=new URL(e.notification.data?.url||'./index.html',self.registration.scope);if(u.origin===target.origin&&u.pathname.startsWith(new URL(self.registration.scope).pathname))target=u}catch{}
    const windows=await clients.matchAll({type:'window',includeUncontrolled:true});
    const client=windows.find(c=>c.url.startsWith(self.registration.scope));
    if(client){await client.navigate(target.href);await client.focus()}else await clients.openWindow(target.href);
  })());
});



