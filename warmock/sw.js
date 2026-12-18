// WARMOCK Ultra-Fast Offline Service Worker (v150)
// - App Shell: Instant 0ms cache-first + silent background update (install pre-caches new index.html)
// - Book Datasets (*_data.js, /data/*): Instant 0ms cache-first (DATA_CACHE)
// - CDN Assets (Firebase SDK, KaTeX, Google Fonts): Instant 0ms cache-first
const CACHE_NAME = "warbook-offline-v239";
const DATA_CACHE = "warbook-datasets-v35";
const CDN_CACHE = "warbook-cdn-v1";
const SHELL_URLS = ["/warmock/", "/warmock/index.html", "/warmock/manifest.json", "/warmock/logo.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) =>
      Promise.all(
        SHELL_URLS.map((u) =>
          fetch(u, { cache: "no-store" })
            .then((r) => (r && r.ok ? cache.put(u, r) : null))
            .catch(() => cache.add(u).catch(() => {}))
        )
      )
    )
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((k) => k.startsWith("warbook-") && k !== CACHE_NAME && k !== DATA_CACHE && k !== CDN_CACHE)
          .map((k) => caches.delete(k))
      )
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;

  const url = new URL(req.url);

  // Cache-first for static CDN assets (Firebase SDK, KaTeX, Google Fonts)
  if (
    url.origin === "https://www.gstatic.com" ||
    url.origin === "https://cdn.jsdelivr.net" ||
    url.origin === "https://fonts.googleapis.com" ||
    url.origin === "https://fonts.gstatic.com"
  ) {
    event.respondWith(
      caches.open(CDN_CACHE).then((cache) =>
        cache.match(req).then((cached) => {
          if (cached) return cached;
          return fetch(req).then((resp) => {
            if (resp && (resp.ok || resp.type === "opaque")) {
              cache.put(req, resp.clone()).catch(() => {});
            }
            return resp;
          }).catch(() => cached);
        })
      )
    );
    return;
  }

  if (url.origin !== self.location.origin) return;

  const path = url.pathname;
  if (path !== "/warmock" && !path.startsWith("/warmock/")) return;
  const isDataset = path.endsWith("_data.js") || path.includes("/data/");

  if (isDataset) {
    const isRetry = url.searchParams.has("retry");
    const cleanKey = new Request(url.origin + url.pathname);
    event.respondWith(
      caches.open(DATA_CACHE).then((cache) =>
        (isRetry ? Promise.resolve(null) : cache.match(cleanKey)).then((cached) => {
          if (cached) return cached;
          return fetch(req).then((resp) => {
            const ct = (resp && resp.headers && resp.headers.get("content-type")) || "";
            if (resp && resp.ok && !ct.includes("text/html")) {
              try {
                const clone = resp.clone();
                event.waitUntil(cache.put(cleanKey, clone).catch(() => {}));
              } catch (_) {}
            }
            return resp;
          });
        })
      ).catch(() => fetch(req))
    );
    return;
  }

  // Instant 0ms cache-first + silent background revalidate for App Shell
  event.respondWith(
    caches.open(CACHE_NAME).then((cache) =>
      cache.match(req).then((cached) => {
        const netPromise = fetch(req).then((resp) => {
          if (resp && resp.ok) cache.put(req, resp.clone()).catch(() => {});
          return resp;
        }).catch(() => cached);
        if (cached) {
          event.waitUntil(netPromise);
          return cached;
        }
        return netPromise.then((r) => r || cache.match("/warmock/index.html"));
      })
    )
  );
});
