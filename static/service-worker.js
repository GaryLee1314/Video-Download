// PWA 轻量 Service Worker（保持网络优先，不缓存媒体下载流）
const CACHE_NAME = 'bm-video-download-v1';

self.addEventListener('install', () => {
    self.skipWaiting();
});

self.addEventListener('activate', (event) => {
    event.waitUntil(clients.claim());
});

self.addEventListener('fetch', (event) => {
    event.respondWith(
        fetch(event.request).catch(() => new Response('Offline', { status: 503 }))
    );
});
