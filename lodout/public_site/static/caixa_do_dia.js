// Caixa do dia: sem JavaScript ela já vem aberta; com ele, a pessoa abre.
(function () {
  "use strict";
  var caixa = document.querySelector("[data-caixa-dia]");
  var botao = caixa && caixa.querySelector("[data-caixa-abrir]");
  var dentro = document.getElementById("caixa-dentro");
  if (!botao || !dentro) return;
  var calma = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function abrir() {
    caixa.classList.remove("caixa-dia-tremendo");
    caixa.classList.add("caixa-dia-aberta");
    dentro.hidden = false;
    var titulo = dentro.querySelector("h2");
    if (titulo) titulo.focus({ preventScroll: true });
    dentro.scrollIntoView({ block: "nearest", behavior: calma ? "auto" : "smooth" });
  }

  dentro.hidden = true;
  caixa.classList.remove("caixa-dia-aberta");
  botao.hidden = false;
  botao.addEventListener("click", function () {
    botao.hidden = true;
    if (calma) { abrir(); return; }
    caixa.classList.add("caixa-dia-tremendo");
    window.setTimeout(abrir, 620);
  });
})();
