// Math Workout Instant 0ms Offline Service Worker (v29)
const CACHE_NAME = "math-offline-v31";
const CDN_CACHE = "math-cdn-v1";
const SHELL = ["/math/", "/math/index.html"];

self.addEventListener("install", (e) => {
  e.waitUntil(
    caches.open(CACHE_NAME).then((c) =>
      Promise.all(
        SHELL.map((u) =>
          fetch(u, { cache: "no-store" })
            .then((r) => (r && r.ok ? c.put(u, r) : null))
            .catch(() => c.add(u).catch(() => {}))
        )
      )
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

  // Instant 0ms Cache-First + silent background Stale-While-Revalidate
  e.respondWith(
    caches.open(CACHE_NAME).then((cache) =>
      cache.match(e.request).then((cached) => {
        const net = fetch(e.request).then((resp) => {
          if (resp && resp.ok) cache.put(e.request, resp.clone()).catch(() => {});
          return resp;
        }).catch(() => cached);
        if (cached) {
          e.waitUntil(net);
          return cached;
        }
        return net.then((r) => r || cache.match("/math/index.html"));
      })
    )
  );
});
