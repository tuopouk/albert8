/* Albert 8 service worker. Served from /sw.js so its scope is the whole app. */
const VERSION = "__VERSION__";
const CACHE = "albert8-" + VERSION;
const PRECACHE = __PRECACHE__;
const PAGES = ["/", "/asuntolaina"];
const DATA = ["/_dash-layout", "/_dash-dependencies", "/manifest.webmanifest"];

function cacheable(url) {
  // Only the app shell and static resources are cached: never callback requests or user input.
  return url.origin === self.location.origin && (
    url.pathname.startsWith("/_dash-component-suites/") ||
    url.pathname.startsWith("/assets/") ||
    DATA.includes(url.pathname) ||
    PAGES.includes(url.pathname)
  );
}

function pageKey(url) {
  const path = url.pathname.replace(/\/+$/, "") || "/";
  return PAGES.includes(path) ? path : "/";
}

async function store(key, response) {
  if (response && response.ok && response.type === "basic") {
    const cache = await caches.open(CACHE);
    await cache.put(key, response.clone());
  }
  return response;
}

async function networkFirst(request, key) {
  try {
    return await store(key, await fetch(request));
  } catch (error) {
    const cached = await caches.match(key, { cacheName: CACHE });
    if (cached) return cached;
    throw error;
  }
}

async function cacheFirst(request) {
  const cached = await caches.match(request, { cacheName: CACHE });
  return cached || store(request, await fetch(request));
}

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE)
      .then((cache) => cache.addAll(PRECACHE.map((url) => new Request(url, { cache: "reload" }))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((key) => key.startsWith("albert8-") && key !== CACHE).map((key) => caches.delete(key))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin || url.pathname === "/sw.js") return;
  if (request.mode === "navigate") {
    event.respondWith(networkFirst(request, pageKey(url)));
  } else if (DATA.includes(url.pathname)) {
    event.respondWith(networkFirst(request, url.pathname));
  } else if (cacheable(url)) {
    event.respondWith(cacheFirst(request));
  }
});

// The page reports resources it loaded before this worker controlled it.
self.addEventListener("message", (event) => {
  if (!event.data || event.data.type !== "cache-urls") return;
  event.waitUntil(
    caches.open(CACHE).then((cache) => Promise.all(
      event.data.urls.map(async (href) => {
        const url = new URL(href, self.location.origin);
        if (!cacheable(url) || await cache.match(url.href)) return;
        try {
          await store(url.href, await fetch(url.href));
        } catch (error) {
          // Offline or removed; it is cached on its next successful request instead.
        }
      })
    ))
  );
});
