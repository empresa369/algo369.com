/* Loja 369 · service worker (âmbito /loja/).
   Guarda a página da loja e as imagens para a app abrir sem rede.
   - Página: primeiro a rede (para ver sempre a versão nova); sem rede, a cópia guardada.
   - Imagens e ficheiros do próprio site: primeiro a cópia guardada; atualiza-se em segundo plano.
   - Pedidos a outros domínios (Gumroad, Amazon, letras do Google): não são tocados.
   - /api/ (gostos ❤️): nunca é guardado; vai sempre à rede (a regra de caminhos mais abaixo não o inclui e os POST são ignorados).
   Ao mudar a lista abaixo ou a página, sobe a versão para limpar as cópias antigas. */
var VERSAO = "loja369-v13";
var GUARDAR = [
  "/loja/",
  "/loja/manifest.webmanifest",
  "/loja/icon-192.png",
  "/loja/icon-512.png",
  "/favicon.svg",
  "/apple-touch-icon.png",
  "/moeda.js",
  "/moeda-dados.js",
  "/img/capas/pacote.webp",
  "/img/capas/mentalidade-sem-preco.webp",
  "/img/capas/arranque.webp",
  "/img/capas/rastreador.webp",
  "/img/capas/kitfoco.webp",
  "/img/capas/diario.webp",
  "/img/capas/corpo.webp",
  "/img/capas/academia.webp",
  "/img/capas/memorias.webp",
  "/img/capas/combinado.webp",
  "/img/capas/colorir.webp",
  "/img/capas/cartazes.webp",
  "/img/capas/segunda-opiniao.webp",
  "/img/capas/app-bussola.webp",
  "/img/capas/app-linguas.webp",
  "/img/produtos/bedsure-manta-polar.webp",
  "/img/produtos/rosenstein-pipoqueira.webp",
  // imagens do topo da loja (montra); as das secções ficam guardadas quando se veem
  "/img/loja/produto-pacote.webp",
  "/img/loja/produto-memorias.webp",
  "/img/loja/produto-colorir.webp"
];

self.addEventListener("install", function (e) {
  e.waitUntil(caches.open(VERSAO).then(function (c) { return c.addAll(GUARDAR); }).then(function () { return self.skipWaiting(); }));
});

self.addEventListener("activate", function (e) {
  e.waitUntil(caches.keys().then(function (ks) {
    return Promise.all(ks.filter(function (k) { return k.indexOf("loja369-") === 0 && k !== VERSAO; }).map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
});

self.addEventListener("fetch", function (e) {
  var r = e.request;
  if (r.method !== "GET") return;
  var u = new URL(r.url);
  if (u.origin !== self.location.origin) return;
  if (/\.mp4$/i.test(u.pathname)) return; // vídeos: só com rede (são grandes)
  var pagina = u.pathname === "/loja/" || u.pathname === "/loja/index.html";

  if (r.mode === "navigate") {
    e.respondWith(fetch(r).then(function (resp) {
      if (resp.ok && pagina) { var copia = resp.clone(); caches.open(VERSAO).then(function (c) { c.put("/loja/", copia); }); }
      return resp;
    }).catch(function () {
      return caches.match("/loja/");
    }));
    return;
  }

  // Só guardamos ficheiros da loja, imagens, moeda e ícones; o resto vai sempre à rede.
  if (!/^\/(img\/|loja\/|moeda[^/]*\.js$|favicon|apple-touch-icon)/.test(u.pathname)) return;

  e.respondWith(caches.match(r).then(function (guardado) {
    var rede = fetch(r).then(function (resp) {
      if (resp.ok) { var copia = resp.clone(); caches.open(VERSAO).then(function (c) { c.put(r, copia); }); }
      return resp;
    });
    if (guardado) { rede.catch(function () {}); return guardado; }
    return rede;
  }));
});
