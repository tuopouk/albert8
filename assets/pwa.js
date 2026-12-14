/* Registers the Albert 8 service worker and reports resources loaded before it took control. */
(function () {
  if (!("serviceWorker" in navigator) || !window.isSecureContext) return;
  window.addEventListener("load", function () {
    navigator.serviceWorker.register("/sw.js").then(function () {
      return navigator.serviceWorker.ready;
    }).then(function (registration) {
      function report(urls) {
        if (registration.active && urls.length) {
          registration.active.postMessage({ type: "cache-urls", urls: urls });
        }
      }
      report([location.pathname].concat(performance.getEntriesByType("resource").map(function (entry) {
        return entry.name;
      })));
      if ("PerformanceObserver" in window) {
        new PerformanceObserver(function (list) {
          report(list.getEntries().map(function (entry) { return entry.name; }));
        }).observe({ type: "resource" });
      }
    }).catch(function () {
      // Offline support is optional; the calculators still work online.
    });
  });
})();
