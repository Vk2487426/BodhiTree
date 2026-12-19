const SHELL_CACHE = "testseries-offline-v81";
const PAPER_CACHE = "testseries-papers-v41";
const FIG_CACHE = "testseries-figs-v6";
const SHELL_ASSETS = [
  "/testseries/",
  "/testseries/index.html",
  "/testseries/logo.svg",
  "/testseries/ssc_logo.webp",
  "/testseries/rrb_logo.webp",
  "/testseries/data/registry.js"
];

self.addEventListener("install", (e) => {
  e.waitUntil(
    caches.open(SHELL_CACHE)
      .then((c) => Promise.all(
        SHELL_ASSETS.map((u) => c.add(u).catch(() => {}))
      ))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys
          .filter((k) => (k.startsWith("testseries-offline-") && k !== SHELL_CACHE) || (k.startsWith("testseries-papers-") && k !== PAPER_CACHE) || (k.startsWith("testseries-figs-") && k !== FIG_CACHE))
          .map((k) => caches.delete(k))
      ))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // Paper JSONs: cache-first with network fallback
  if (url.pathname.includes("/data/papers/") && url.pathname.endsWith(".json")) {
    e.respondWith(
      caches.open(PAPER_CACHE).then((cache) =>
        cache.match(req).then((hit) => {
          if (hit) return hit;
          return fetch(req).then((res) => {
            if (res && res.ok) cache.put(req, res.clone()).catch(() => {});
            return res;
          });
        })
      ).catch(() => Response.error())
    );
    return;
  }

  // Question figures & logos: cache-first so sets & diagrams load instantaneously
  if (url.pathname.includes("/data/figs/") || url.pathname.endsWith(".webp") || url.pathname.endsWith(".svg")) {
    e.respondWith(
      caches.open(FIG_CACHE).then((cache) =>
        cache.match(req).then((hit) => {
          if (hit) return hit;
          return fetch(req).then((res) => {
            if (res && res.ok) cache.put(req, res.clone()).catch(() => {});
            return res;
          });
        })
      ).catch(() => Response.error())
    );
    return;
  }

  // App shell: Instant Cache-First + silent background Stale-While-Revalidate (never hangs on slow mobile data!)
  e.respondWith(
    caches.open(SHELL_CACHE).then((cache) =>
      cache.match(req).then((cached) => {
        const net = fetch(req).then((res) => {
          if (res && res.ok) cache.put(req, res.clone()).catch(() => {});
          return res;
        }).catch(() => cached);
        if (cached) {
          e.waitUntil(net);
          return cached;
        }
        return net.then((r) => {
          if (r) return r;
          if (req.mode === "navigate") return cache.match("/testseries/index.html");
          return Response.error();
        });
      })
    )
  );
});
