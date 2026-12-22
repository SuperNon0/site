/* Service worker minimal : l'appli s'installe. Rien n'est gardé en cache : une console n'a pas de mode hors ligne. */
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", () => {});
