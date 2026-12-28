// Contagem de pessoas com cookie (28/12, pedido do usuário; o número só
// aparece no /admin). Conta quem ficou 10 s com a página à vista E rolou,
// tocou, clicou ou usou o teclado: o robô que só abre a página não entra.
// O cookie é do servidor (httponly); aqui ficam só o dia contado e a escolha.
(function () {
  if (!window.fetch || !window.localStorage) return;
  var DIA = "lodout_contado_dia", ESCOLHA = "lodout_contagem", VISTO = "lodout_contagem_aviso";
  var MINIMO_MS = 10000;

  function ler(loja, chave) { try { return loja.getItem(chave); } catch (e) { return null; } }
  function gravar(loja, chave, valor) { try { loja.setItem(chave, valor); } catch (e) { /* ignora */ } }
  function hoje() {
    var d = new Date();
    return d.getFullYear() + "-" + ("0" + (d.getMonth() + 1)).slice(-2) + "-" + ("0" + d.getDate()).slice(-2);
  }
  function enviar(corpo) {
    return fetch("/api/visita", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(corpo),
      credentials: "same-origin",
      keepalive: true
    }).then(function (r) { return r.ok; }).catch(function () { return false; });
  }

  // Botões do aviso e da página de Privacidade.
  var bloco = document.querySelector("[data-contagem-escolha]");
  if (bloco) bloco.hidden = false;
  document.addEventListener("click", function (ev) {
    var botao = ev.target.closest && ev.target.closest("[data-contar]");
    if (!botao) return;
    var valor = botao.getAttribute("data-contar");
    var aviso = botao.closest(".aviso-contagem");
    if (valor === "ok") {
      gravar(localStorage, ESCOLHA, "ok");
      if (aviso) aviso.remove();
      return;
    }
    botao.disabled = true;
    enviar({ contar: valor === "sim" }).then(function (ok) {
      botao.disabled = false;
      if (!ok) return;
      gravar(localStorage, ESCOLHA, valor === "sim" ? "ok" : "nao");
      if (aviso) aviso.remove();
      if (bloco) location.reload();
    });
  });

  if (navigator.webdriver || ler(localStorage, ESCOLHA) === "nao") return;

  function avisar() {
    if (ler(localStorage, ESCOLHA) || ler(sessionStorage, VISTO)) return;
    var modelo = document.getElementById("aviso-contagem");
    if (!modelo || !modelo.content) return;
    gravar(sessionStorage, VISTO, "1");
    document.body.appendChild(modelo.content.cloneNode(true));
  }

  var visivel = 0, desde = null, mexeu = false, pronto = false, relogio = null;
  var SINAIS = ["pointerdown", "touchmove", "wheel", "keydown"];
  function contar() {
    if (pronto || !mexeu) return;
    if (visivel + (desde === null ? 0 : Date.now() - desde) < MINIMO_MS) return;
    pronto = true;
    clearTimeout(relogio);
    SINAIS.forEach(function (s) { window.removeEventListener(s, sinal); });
    avisar();
    if (ler(localStorage, DIA) === hoje()) return;
    enviar({}).then(function (ok) { if (ok) gravar(localStorage, DIA, hoje()); });
  }
  function sinal(ev) {
    if (!ev.isTrusted) return;
    mexeu = true;
    contar();
  }
  function tempo() {
    clearTimeout(relogio);
    if (document.visibilityState === "visible") {
      if (desde === null) desde = Date.now();
      relogio = setTimeout(contar, Math.max(0, MINIMO_MS - visivel) + 50);
    } else if (desde !== null) {
      visivel += Date.now() - desde;
      desde = null;
    }
  }
  SINAIS.forEach(function (s) { window.addEventListener(s, sinal, { passive: true }); });
  document.addEventListener("visibilitychange", tempo);
  tempo();
})();
