/* 服务工作线程：缓存应用外壳，实现离线启动。 API 请求从不缓存。 */
const CACHE = 'inbox-v4';
const SHELL = ['/', '/styles.css', '/js/api.js', '/js/ui.js', '/js/app.js', '/manifest.json', '/icon.svg'];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  // M3a: Web Share Target entry point. The OS posts the share to /share-target
  // via the manifest's share_target.action; we forward the FormData to
  // /api/capture with source=share and pop the main window open so the user
  // sees the freshly saved item.
  if (url.pathname === '/share-target' && event.request.method === 'POST') {
    event.respondWith((async () => {
      try {
        const incoming = await event.request.formData();
        const title = (incoming.get('title') || '').toString();
        const text  = (incoming.get('text')  || '').toString();
        const link  = (incoming.get('url')   || '').toString();
        const body = [title, text, link].map(function (s) { return s.trim(); })
                                          .filter(function (s) { return s; })
                                          .join('\n');
        const fd = new FormData();
        if (body) fd.set('text', body);
        fd.set('source', 'share');
        const files = incoming.getAll('files');
        for (let i = 0; i < files.length; i++) fd.append('files', files[i]);
        const r = await fetch('/api/capture', {
          method: 'POST', body: fd, credentials: 'include',
        });
        // Best-effort: pop the main client window even if the capture
        // returned 4xx/5xx, so the user gets visual feedback.
        const clients = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
        if (clients && clients.length) {
          try { clients[0].focus(); } catch (_) {}
        } else {
          try { await self.clients.openWindow('/'); } catch (_) {}
        }
        return new Response('', { status: r.ok ? 200 : 502 });
      } catch (e) {
        return new Response('share-target error: ' + (e && e.message ? e.message : String(e)),
                            { status: 500 });
      }
    })());
    return;
  }
  if (event.request.method !== 'GET') return;
  if (url.pathname.startsWith('/api/')) return; // never cache API
  event.respondWith(
    caches.match(event.request).then((hit) => {
      if (hit) return hit;
      return fetch(event.request).then((res) => {
        if (res && res.status === 200 && res.type === 'basic') {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put(event.request, copy));
        }
        return res;
      }).catch(() => caches.match('/'));
    })
  );
});
