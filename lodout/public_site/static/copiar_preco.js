// Encomenda sugerida (Ranking e página do item): clicar no valor copia o
// número ("53,41") para colar no preço da encomenda na Steam (pedido do
// usuário, 17/11). Sem JS, o valor continua visível para copiar à mão.
(function () {
  "use strict";
  var EN = document.documentElement.getAttribute("data-idioma") === "en" ? {
    "copiado": "copied",
    "não deu: copie à mão": "did not work: copy by hand",
    "Copiado para a área de transferência.": "Copied to the clipboard.",
    "Copiado: {n}. Na Steam, cole no preço da encomenda.": "Copied: {n}. On Steam, paste it into the buy order price.",
    "Não foi possível copiar. O valor é {n}.": "Could not copy. The value is {n}."
  } : {};
  function T(texto) { return EN[texto] || texto; }
  function obterAviso() {
    var el = document.querySelector("[data-copiado]");
    if (!el && document.body) {
      el = document.createElement("p");
      el.className = "visualmente-oculto";
      el.setAttribute("role", "status");
      el.setAttribute("aria-live", "polite");
      el.setAttribute("aria-atomic", "true");
      el.setAttribute("data-copiado", "");
      document.body.appendChild(el);
    }
    return el;
  }
  document.addEventListener("click", function (e) {
    var botao = e.target.closest && e.target.closest("[data-copiar-preco], [data-copiar-texto]");
    if (!botao) return;
    var ehTexto = botao.hasAttribute("data-copiar-texto");
    var numero = botao.getAttribute(ehTexto ? "data-copiar-texto" : "data-copiar-preco");
    if (!numero) return;
    var avisar = function (ok) {
      botao.classList.toggle("copiado", ok);
      botao.setAttribute("aria-pressed", ok ? "true" : "false");
      botao.setAttribute("data-dica", ok ? T("copiado") : T("não deu: copie à mão"));
      var aviso = obterAviso();
      if (aviso) aviso.textContent = ok
        ? (ehTexto ? T("Copiado para a área de transferência.") : T("Copiado: {n}. Na Steam, cole no preço da encomenda.").replace("{n}", numero))
        : T("Não foi possível copiar. O valor é {n}.").replace("{n}", numero);
      clearTimeout(botao._copiadoT);
      botao._copiadoT = setTimeout(function () {
        botao.classList.remove("copiado");
        botao.removeAttribute("aria-pressed");
        botao.removeAttribute("data-dica");
      }, ok ? 2000 : 3500);
    };
    // Sem a API moderna (navegador antigo, página sem HTTPS) ou com ela
    // bloqueada: tenta o jeito antigo antes de desistir (polimento 17/11:
    // antes, nada acontecia e a pessoa não sabia por quê).
    var antigo = function () {
      var campo = document.createElement("textarea");
      campo.value = numero;
      campo.setAttribute("readonly", "");
      campo.className = "visualmente-oculto";
      document.body.appendChild(campo);
      campo.select();
      var ok = false;
      try { ok = document.execCommand("copy"); } catch (err) { ok = false; }
      document.body.removeChild(campo);
      botao.focus();
      avisar(ok);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(numero).then(function () { avisar(true); }, antigo);
    } else {
      antigo();
    }
  });
})();
