// Balões e menus feitos com <details> ("Cores da borda", menu "⋯" dos
// itens): fecham ao clicar fora ou com Esc. Saiu do app.js (revisão
// 20/11) porque o Ranking não carrega o app.js e o balão de lá não
// fechava com Esc. Ao fechar com Esc, o foco volta para o botão.
(function () {
  "use strict";
  var SELETOR_BASE = ".menu-acoes-item, .popover-legenda, .como-ler, .separar-lote";
  var SELETOR_CORE = ".menu-acoes-item[open], .popover-legenda[open]";
  var SELETOR = SELETOR_CORE + ", .como-ler[open], .separar-lote[open]";
  function sincronizarAria(det) {
    var resumo = det && det.querySelector ? det.querySelector(":scope > summary") : null;
    if (resumo) resumo.setAttribute("aria-expanded", det.open ? "true" : "false");
  }
  document.querySelectorAll(SELETOR_BASE).forEach(sincronizarAria);
  document.addEventListener("click", function (e) {
    document.querySelectorAll(SELETOR).forEach(function (det) {
      if (!det.contains(e.target)) det.open = false;
    });
  });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    document.querySelectorAll(SELETOR).forEach(function (det) {
      var tinhaFoco = det.contains(document.activeElement);
      det.open = false;
      var resumo = det.querySelector("summary");
      if (tinhaFoco && resumo) resumo.focus();
    });
  });
  document.addEventListener("toggle", function (e) {
    var alvo = e.target;
    if (!alvo || !alvo.matches || !alvo.matches(SELETOR_BASE)) return;
    sincronizarAria(alvo);
    if (alvo.open && alvo.classList && alvo.classList.contains("popover-legenda")) {
      // Abre para a direita do botão; se passar da borda da tela, abre para
      // a esquerda (alinhada à direita do botão).
      alvo.classList.remove("popover-legenda-a-direita");
      var caixa = alvo.querySelector(".popover-legenda-conteudo");
      if (caixa && caixa.getBoundingClientRect().right > document.documentElement.clientWidth - 8) {
        alvo.classList.add("popover-legenda-a-direita");
      }
    }
    if (!alvo.open || !alvo.classList || !alvo.classList.contains("menu-acoes-item")) return;
    document.querySelectorAll(".menu-acoes-item[open]").forEach(function (outro) {
      if (outro !== alvo) outro.open = false;
    });
  }, true);
})();
