// Math Workout Instant Offline Service Worker
const CACHE_NAME = "math-offline-v60";
const CDN_CACHE = "math-cdn-v1";
const SHELL = ["/math/", "/math/index.html"];

self.addEventListener("install", (e) => {
  e.waitUntil(
    caches.open(CACHE_NAME).then((c) =>
      Promise.all(SHELL.map((u) => fetch(new Request(u, { cache: "reload" })).then((r) => r.ok && c.put(u, r)).catch(() => {})))
    )
  );
  self.skipWaiting();
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys().then((ks) =>
      Promise.all(
        ks.filter((k) => k.startsWith("math-offline-") && k !== CACHE_NAME).map((k) => caches.delete(k))
      )
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (e) => {
  if (e.request.method !== "GET") return;
  const url = new URL(e.request.url);

  if (
    url.origin === "https://www.gstatic.com" ||
    url.origin === "https://fonts.googleapis.com" ||
    url.origin === "https://fonts.gstatic.com"
  ) {
    e.respondWith(
      caches.open(CDN_CACHE).then((cache) =>
        cache.match(e.request).then((cached) => {
          if (cached) return cached;
          return fetch(e.request).then((resp) => {
            if (resp && (resp.ok || resp.type === "opaque")) cache.put(e.request, resp.clone()).catch(() => {});
            return resp;
          }).catch(() => cached);
        })
      )
    );
    return;
  }

  if (url.origin !== self.location.origin) return;
  if (!url.pathname.startsWith("/math")) return;

  // Navigation / HTML: network-first bypassing HTTP cache so updates show immediately
  if (e.request.mode === "navigate" || url.pathname === "/math/" || url.pathname === "/math/index.html") {
    e.respondWith(
      caches.open(CACHE_NAME).then((cache) => {
        const netPromise = fetch(new Request(e.request.url, { cache: "no-cache" })).then((resp) => {
          if (resp && resp.ok) cache.put(e.request, resp.clone()).catch(() => {});
          return resp;
        });
        const timeoutPromise = new Promise((_, reject) => setTimeout(() => reject(new Error("timeout")), 3500));
        return Promise.race([netPromise, timeoutPromise]).catch(() =>
          cache.match(e.request).then((cached) => cached || netPromise)
        );
      })
    );
    return;
  }

  e.respondWith(
    caches.open(CACHE_NAME).then((cache) =>
      cache.match(e.request).then((cached) => {
        const net = fetch(e.request).then((resp) => {
          if (resp && resp.ok) cache.put(e.request, resp.clone()).catch(() => {});
          return resp;
        }).catch(() => cached);
        if (cached) { e.waitUntil(net); return cached; }
        return net;
      })
    )
  );
});
