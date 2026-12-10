(function () {
"use strict";
var form = document.querySelector(".avaliar-form");
if (!form) return;
var botao = form.querySelector(".avaliar-botao");
var progresso = form.querySelector("[data-avaliar-progresso]");
if (!botao || !progresso) return;
form.addEventListener("submit", function () {
  form.setAttribute("aria-busy", "true");
  botao.disabled = true;
  botao.setAttribute("aria-disabled", "true");
  progresso.textContent = form.getAttribute("data-avaliar-aguarde") || "Consultando...";
});
})();
