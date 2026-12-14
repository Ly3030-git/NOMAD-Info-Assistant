const CACHE = 'nomad-v5-app';
// manifest 含按访问者注入的空间码，必须每次走网络，不能预缓存或离线命中
const CORE = ['/icon.svg', '/icon-192.png', '/icon-512.png'];

self.addEventListener('install', e => {
  self.skipWaiting();
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(CORE).catch(()=>{})));
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys().then(keys => Promise.all(
      keys.filter(k => k !== CACHE).map(k => caches.delete(k))
    )).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET') return;
  const url = new URL(e.request.url);
  // API、manifest 和 HTML 页面都不缓存：
  // 页面含每次启动变化的鉴权 token；manifest 含按访问者注入的空间码——都必须走网络取最新版
  if (url.pathname.startsWith('/api/') || url.pathname === '/manifest.json') return;
  if (e.request.mode === 'navigate' || url.pathname === '/' || url.pathname === '/index.html') return;
  e.respondWith(
    fetch(e.request).then(resp => {
      const copy = resp.clone();
      caches.open(CACHE).then(c => c.put(e.request, copy).catch(()=>{}));
      return resp;
    }).catch(() => caches.match(e.request))
  );
});
