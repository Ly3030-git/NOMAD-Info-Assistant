// Only static, same-origin assets belong here. HTML includes a per-process token.
const CACHE='nomad-v8-opportunities';
const ASSETS=['/icon.svg','/icon-192.png','/icon-512.png','/app.css','/icons.js','/app.js','/assistant.js','/opportunities.js','/opportunities.css','/dawn.webp'];
self.addEventListener('install',event=>{
  event.waitUntil(caches.open(CACHE).then(c=>c.addAll(ASSETS)).then(()=>self.skipWaiting()));
});
self.addEventListener('activate',event=>{
  event.waitUntil(caches.keys().then(keys=>Promise.all(
    keys.filter(k=>k.startsWith('nomad-')&&k!==CACHE).map(k=>caches.delete(k))
  )).then(()=>self.clients.claim()));
});
self.addEventListener('fetch',event=>{
  const request=event.request;
  const url=new URL(request.url);
  if(request.method!=='GET'||url.origin!==location.origin||url.search||!ASSETS.includes(url.pathname)) return;
  event.respondWith(fetch(request).then(response=>{
    if(response.ok){
      const copy=response.clone();
      caches.open(CACHE).then(cache=>cache.put(request,copy)).catch(()=>{});
    }
    return response;
  }).catch(()=>caches.match(request)));
});

