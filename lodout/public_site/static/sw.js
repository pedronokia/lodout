// Service worker mínimo, só pra cumprir o requisito de instalabilidade
// (Chrome exige um SW com handler de "fetch" pra contar como PWA
// "installable"). Nunca cacheia HTML/API com dados -- o scan muda, e uma
// página em cache mostraria preço velho como se fosse de agora (a única
// página guardada é a "Sem internet", sem dado nenhum). Só os
// estáticos versionados (?v=<build>, ver server.py:static_v) entram no
// cache: o próprio nome da URL já muda a cada deploy, então cachear
// agressivo aqui não tem risco de servir versão errada.
const CACHE = "lodout-static-v1";
// Página "Sem internet" (28/11): a única página guardada, e ela não tem
// preço nem nota -- só avisa que o site precisa de conexão. Antes, o app
// instalado aberto sem internet mostrava o erro do navegador.
const OFFLINE = "/offline";
const MAX_STATIC_ENTRIES = 60;

self.addEventListener("install", function (event) {
  event.waitUntil(
    caches.open(CACHE).then(function (cache) { return cache.add(OFFLINE); })
      .catch(function () {})
  );
  self.skipWaiting();
});

// Apaga caches com outro nome (ex. "skinvault-static-v1" e
// "galaseca-static-v1", dos nomes anteriores do projeto): sem isso
// ficariam no navegador do visitante pra sempre.
self.addEventListener("activate", function (event) {
  event.waitUntil(
    caches.keys().then(function (nomes) {
      return Promise.all(nomes.filter(function (n) { return n !== CACHE; })
        .map(function (n) { return caches.delete(n); }));
    }).then(function () { return self.clients.claim(); })
  );
});

self.addEventListener("fetch", function (event) {
  if (event.request.method !== "GET") {
    return;
  }
  // Link de loja: o navegador segue sozinho. Refeito aqui, o pedido perde o
  // Sec-Fetch-User e quem já visitou o site cairia no botão (28/12).
  if (new URL(event.request.url).pathname.indexOf("/ir/") === 0) return;
  // Navegação de página: sempre a rede; sem rede, a página "Sem internet".
  if (event.request.mode === "navigate") {
    event.respondWith(
      fetch(event.request).catch(function () {
        return caches.match(OFFLINE).then(function (r) { return r || Response.error(); });
      })
    );
    return;
  }
  var url = new URL(event.request.url);
  if (url.origin !== self.location.origin
      || url.pathname.indexOf("/static/") !== 0
      || !url.searchParams.has("v")) {
    return; // HTML/API/externo/sem versão -- sempre rede, nunca cache.
  }
  event.respondWith(
    caches.open(CACHE).then(function (cache) {
      return cache.match(event.request).then(function (cached) {
        if (cached) return cached;
        return fetch(event.request).then(function (resp) {
          // Só guarda resposta 200 da mesma origem: evita envenenar o cache
          // com um 502/503 transitório naquela versão ?v=.
          if (resp && resp.status === 200 && resp.type === "basic") {
            cache.put(event.request, resp.clone()).catch(function () {});
            // Remove versões (?v=) antigas do mesmo arquivo e impõe teto
            // para o cache estático não crescer indefinidamente.
            cache.keys().then(function (chaves) {
              var restantes = [];
              chaves.forEach(function (req) {
                var u = new URL(req.url);
                if (u.pathname === url.pathname && req.url !== event.request.url) {
                  cache.delete(req);
                } else if (u.pathname !== OFFLINE) {
                  restantes.push(req);
                }
              });
              if (restantes.length > MAX_STATIC_ENTRIES) {
                restantes.slice(0, restantes.length - MAX_STATIC_ENTRIES).forEach(function (req) {
                  cache.delete(req);
                });
              }
            }).catch(function () {});
          }
          return resp;
        });
      });
    })
  );
});
