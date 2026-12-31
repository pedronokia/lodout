// Explicação guardada na frase (partials/_ajuda.html). O abrir e fechar é do próprio
// navegador (popover); aqui só o que ele não faz no computador: abrir com o
// mouse em cima e pôr o painel ao lado da frase. No toque, nada muda.
(function () {
  "use strict";
  if (!HTMLElement.prototype.hasOwnProperty("popover")) return;
  var mouse = window.matchMedia("(hover: hover) and (pointer: fine) and (min-width: 641px)");
  var espera = 0;
  var fixo = null; // painel aberto por clique: só fecha com clique fora ou Esc

  function painelDe(botao) {
    return document.getElementById(botao.getAttribute("popovertarget"));
  }
  function botaoDe(alvo) {
    return alvo && alvo.closest ? alvo.closest(".ajuda-botao") : null;
  }
  function aberto(painel) {
    return painel.matches(":popover-open");
  }
  function fechar(painel) {
    if (aberto(painel)) painel.hidePopover();
  }
  function abrir(botao, painel) {
    if (!aberto(painel)) painel.showPopover();
    var b = botao.getBoundingClientRect();
    var largura = document.documentElement.clientWidth;
    var x = Math.max(12, Math.min(b.left - 12, largura - painel.offsetWidth - 12));
    var y = b.bottom + 8;
    if (y + painel.offsetHeight > window.innerHeight - 12) {
      y = Math.max(12, b.top - painel.offsetHeight - 8);
    }
    painel.style.setProperty("inset", y + "px auto auto " + x + "px");
    painel.style.setProperty("margin", "0");
  }

  document.addEventListener("mouseover", function (e) {
    if (!mouse.matches) return;
    var botao = botaoDe(e.target);
    // `data-so-clique` (motivo do alerta, 31/12): o mouse em cima não abre.
    if (botao && !botao.hasAttribute("data-so-clique")) {
      var painel = painelDe(botao);
      clearTimeout(espera);
      if (painel && !aberto(painel)) {
        espera = setTimeout(function () { fixo = null; abrir(botao, painel); }, 120);
      }
      return;
    }
    if (e.target.closest && e.target.closest(".ajuda-painel")) { clearTimeout(espera); return; }
    clearTimeout(espera);
    var visivel = document.querySelector(".ajuda-painel:popover-open");
    if (visivel && visivel !== fixo) {
      espera = setTimeout(function () { fechar(visivel); }, 180);
    }
  });

  document.addEventListener("click", function (e) {
    var botao = botaoDe(e.target);
    if (!botao) return;
    var painel = painelDe(botao);
    if (!painel) return;
    clearTimeout(espera);
    if (!mouse.matches) {
      // Janela que ficou estreita: volta para a posição do CSS.
      painel.style.removeProperty("inset");
      painel.style.removeProperty("margin");
      return;
    }
    e.preventDefault();
    if (aberto(painel) && fixo === painel) {
      fixo = null;
      fechar(painel);
    } else {
      abrir(botao, painel);
      fixo = painel;
    }
  });

  document.addEventListener("toggle", function (e) {
    if (e.newState === "closed" && e.target === fixo) fixo = null;
  }, true);

  // O painel é fixo na tela: ao rolar a página, ele sairia do lugar.
  window.addEventListener("scroll", function () {
    if (!mouse.matches) return;
    clearTimeout(espera);
    var visivel = document.querySelector(".ajuda-painel:popover-open");
    if (visivel) fechar(visivel);
  }, { passive: true });
})();
