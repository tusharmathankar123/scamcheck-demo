// Service worker: keeps the app shell available offline.
// Checks, feedback, sign-offs and all /api/ data always go to the network and are never cached,
// so no message, verdict or result is ever stored on the phone by this worker.
var CACHE = "scamcheck-shell-v2";
// Pre-cached at install: files that need no sign-in.
var PRECACHE = [
  "/offline.html", "/style.css", "/common.js", "/manifest.webmanifest",
  "/icons/icon-192.png", "/icons/icon-512.png", "/icons/apple-touch-icon.png", "/icons/favicon-32.png"
];
// Pages are cached only after a signed-in visit, so a sign-in redirect is never stored as a page.
var SHELL = PRECACHE.concat(["/", "/results", "/governance"]);

self.addEventListener("install", function (event) {
  event.waitUntil(caches.open(CACHE).then(function (c) { return c.addAll(PRECACHE); }).then(function () { return self.skipWaiting(); }));
});

self.addEventListener("activate", function (event) {
  event.waitUntil(caches.keys().then(function (keys) {
    return Promise.all(keys.filter(function (k) { return k !== CACHE; }).map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
});

self.addEventListener("fetch", function (event) {
  var req = event.request;
  var url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== location.origin || url.pathname.indexOf("/api/") === 0) return;

  // Network first so the demo always shows the latest code; fall back to the cached shell offline.
  event.respondWith(
    fetch(req).then(function (res) {
      // Never cache a redirect (e.g. to the sign-in page) under a page's address.
      if (res.ok && !res.redirected && SHELL.indexOf(url.pathname) !== -1) {
        var copy = res.clone();
        caches.open(CACHE).then(function (c) { c.put(url.pathname, copy); });
      }
      return res;
    }).catch(function () {
      return caches.match(url.pathname).then(function (hit) {
        return hit || (req.mode === "navigate" ? caches.match("/offline.html") : Response.error());
      });
    })
  );
});
