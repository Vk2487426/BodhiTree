const CACHE_NAME = "bodhitree-offline-v94";
const CDN_CACHE = "bodhitree-cdn-v1";
const SHELL = ["./", "./index.html", "./manifest.json", "./icon.svg", "/warmock/logo.png", "/math/logo.svg", "/testseries/logo.svg"];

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
        ks
          .filter((k) => (k.startsWith("studyhub-offline-") || k.startsWith("bodhitree-offline-")) && k !== CACHE_NAME)
          .map((k) => caches.delete(k))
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
  const isPortalLogo = url.pathname === "/warmock/logo.png" || url.pathname === "/math/logo.svg" || url.pathname === "/testseries/logo.svg";
  if (!isPortalLogo && (
    url.pathname === "/warmock" || url.pathname.startsWith("/warmock/") ||
    url.pathname === "/math" || url.pathname.startsWith("/math/") ||
    url.pathname === "/math-workout" || url.pathname.startsWith("/math-workout/") ||
    url.pathname === "/testseries" || url.pathname.startsWith("/testseries/")
  )) return;
  if (e.request.mode === "navigate" && url.pathname !== "/" && url.pathname !== "/index.html") return;

  // Network-First for home HTML so updates show immediately, with offline cache fallback
  if (e.request.mode === "navigate" || url.pathname === "/" || url.pathname === "/index.html") {
    e.respondWith(
      caches.open(CACHE_NAME).then((cache) =>
        fetch(e.request, { cache: "no-cache" })
          .then((resp) => {
            if (resp && resp.ok) cache.put(e.request, resp.clone()).catch(() => {});
            return resp;
          })
          .catch(() => cache.match(e.request).then((r) => r || cache.match("./index.html")))
      )
    );
    return;
  }

  // Instant 0ms Cache-First + silent background Stale-While-Revalidate for assets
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
        return net.then((r) => r || cache.match("./index.html"));
      })
    )
  );
});
