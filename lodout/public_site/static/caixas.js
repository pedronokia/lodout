(function () {
  "use strict";

  var lista = document.getElementById("caixas-lista");
  if (!lista) return;

  var busca = document.getElementById("caixas-busca");
  var avisoVazio = document.getElementById("caixas-vazio");
  var botoesStatus = document.querySelectorAll("[data-filtro-status]");
  var botoesOrdem = document.querySelectorAll("[data-ordenar]");

  var statusAtual = "todas";
  var ordemAtual = "nota";

  function normalizar(txt) {
    return String(txt || "")
      .toLowerCase()
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .trim();
  }

  function aplicar() {
    var termo = normalizar(busca ? busca.value : "");
    var itens = Array.prototype.slice.call(lista.children);
    var visiveis = 0;

    itens.sort(function (a, b) {
      if (ordemAtual === "preco") {
        var pa = parseFloat(a.getAttribute("data-caixa-preco")) || 0;
        var pb = parseFloat(b.getAttribute("data-caixa-preco")) || 0;
        return pa - pb;
      }
      if (ordemAtual === "ano") {
        var aa = parseInt(a.getAttribute("data-caixa-ano"), 10) || 9999;
        var ab = parseInt(b.getAttribute("data-caixa-ano"), 10) || 9999;
        if (aa !== ab) return aa - ab;
      }
      var na = parseInt(a.getAttribute("data-caixa-nota"), 10) || 0;
      var nb = parseInt(b.getAttribute("data-caixa-nota"), 10) || 0;
      return nb - na;
    });

    itens.forEach(function (li) {
      var st = li.getAttribute("data-caixa-status") || "";
      var nome = normalizar(li.getAttribute("data-caixa-nome") || "");
      var okStatus = statusAtual === "todas" || st === statusAtual;
      var okBusca = !termo || nome.indexOf(termo) !== -1;
      var mostrar = okStatus && okBusca;
      li.hidden = !mostrar;
      if (mostrar) visiveis += 1;
      lista.appendChild(li);
    });

    if (avisoVazio) avisoVazio.hidden = visiveis > 0;
  }

  botoesStatus.forEach(function (btn) {
    btn.addEventListener("click", function () {
      statusAtual = btn.getAttribute("data-filtro-status") || "todas";
      botoesStatus.forEach(function (b) {
        var ativo = b === btn;
        b.classList.toggle("caixas-aba-ativa", ativo);
        b.setAttribute("aria-pressed", ativo ? "true" : "false");
      });
      aplicar();
    });
  });

  botoesOrdem.forEach(function (btn) {
    btn.addEventListener("click", function () {
      ordemAtual = btn.getAttribute("data-ordenar") || "nota";
      botoesOrdem.forEach(function (b) {
        var ativo = b === btn;
        b.classList.toggle("caixas-ord-ativa", ativo);
        b.setAttribute("aria-pressed", ativo ? "true" : "false");
      });
      aplicar();
    });
  });

  if (busca) {
    busca.addEventListener("input", aplicar);
  }
})();
