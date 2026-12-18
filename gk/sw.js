const CACHE_NAME = "bodhitree-gk-v1";
const SHELL = ["./", "./index.html", "./logo.svg"];

self.addEventListener("install", (e) => {
  e.waitUntil(
    caches.open(CACHE_NAME).then((c) =>
      Promise.all(SHELL.map((u) => fetch(u, { cache: "no-store" }).then((r) => (r && r.ok ? c.put(u, r) : null)).catch(() => {})))
    )
  );
  self.skipWaiting();
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys().then((ks) => Promise.all(ks.filter((k) => k.startsWith("bodhitree-gk-") && k !== CACHE_NAME).map((k) => caches.delete(k))))
  );
  self.clients.claim();
});

self.addEventListener("fetch", (e) => {
  if (e.request.method !== "GET") return;
  if (e.request.mode === "navigate" || e.request.url.endsWith("/gk/") || e.request.url.endsWith("/gk/index.html")) {
    e.respondWith(
      fetch(e.request).then((r) => {
        if (r && r.ok) { const cl = r.clone(); caches.open(CACHE_NAME).then((c) => c.put(e.request, cl)); }
        return r;
      }).catch(() => caches.match(e.request).then((m) => m || caches.match("./index.html")))
    );
    return;
  }
  e.respondWith(caches.match(e.request).then((m) => m || fetch(e.request)));
});
