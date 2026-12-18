(function () {
  "use strict";

  var lista = document.getElementById("caixas-lista");
  if (!lista) return;

  var busca = document.getElementById("caixas-busca");
  var avisoVazio = document.getElementById("caixas-vazio");
  var contagemViva = document.getElementById("caixas-contagem-viva");
  var botoesStatus = document.querySelectorAll("[data-filtro-status]");
  var botoesAno = document.querySelectorAll("[data-filtro-ano]");
  var botoesOrdem = document.querySelectorAll("[data-ordenar]");

  var statusAtual = "todas";
  var anoAtual = "todos";
  var ordemAtual = lista.getAttribute("data-ordem-padrao") || "nota";

  function normalizar(txt) {
    return String(txt || "")
      .toLowerCase()
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .trim();
  }

  function casaAno(anoNum) {
    if (anoAtual === "todos") return true;
    if (anoAtual === "legacy") return anoNum > 0 && anoNum <= 2019;
    if (anoAtual === "sem") return !(anoNum > 0 && anoNum < 9999);
    var alvo = parseInt(anoAtual, 10);
    return isFinite(alvo) && anoNum === alvo;
  }

  function aplicar() {
    var termo = normalizar(busca ? busca.value : "");
    var itens = Array.prototype.slice.call(lista.children);
    var total = itens.length;
    var visiveis = 0;

    itens.sort(function (a, b) {
      if (ordemAtual === "desconto") {
        var da = parseFloat(a.getAttribute("data-caixa-desconto")) || 0;
        var db = parseFloat(b.getAttribute("data-caixa-desconto")) || 0;
        if (db !== da) return db - da;
      }
      if (ordemAtual === "premio") {
        var pra = parseFloat(a.getAttribute("data-caixa-premio"));
        var prb = parseFloat(b.getAttribute("data-caixa-premio"));
        if (!isFinite(pra)) pra = 999;
        if (!isFinite(prb)) prb = 999;
        if (pra !== prb) return pra - prb;
      }
      if (ordemAtual === "desvio") {
        var va = parseFloat(a.getAttribute("data-caixa-desvio")) || 0;
        var vb = parseFloat(b.getAttribute("data-caixa-desvio")) || 0;
        if (vb !== va) return vb - va;
      }
      if (ordemAtual === "preco") {
        var pa = parseFloat(a.getAttribute("data-caixa-preco")) || 0;
        var pb = parseFloat(b.getAttribute("data-caixa-preco")) || 0;
        if (pa !== pb) return pa - pb;
      }
      if (ordemAtual === "preco-desc") {
        var pda = parseFloat(a.getAttribute("data-caixa-preco")) || 0;
        var pdb = parseFloat(b.getAttribute("data-caixa-preco")) || 0;
        if (pdb !== pda) return pdb - pda;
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
      var ano = parseInt(li.getAttribute("data-caixa-ano"), 10) || 0;
      var okStatus = statusAtual === "todas" || st === statusAtual;
      var okAno = casaAno(ano);
      var okBusca = !termo || nome.indexOf(termo) !== -1;
      var mostrar = okStatus && okAno && okBusca;
      li.hidden = !mostrar;
      if (mostrar) visiveis += 1;
      lista.appendChild(li);
    });

    if (avisoVazio) avisoVazio.hidden = visiveis > 0;
    if (contagemViva) {
      var filtrado = statusAtual !== "todas" || anoAtual !== "todos" || !!termo;
      contagemViva.hidden = !filtrado;
      if (filtrado) {
        contagemViva.textContent = visiveis + " / " + total;
      }
    }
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

  botoesAno.forEach(function (btn) {
    btn.addEventListener("click", function () {
      anoAtual = btn.getAttribute("data-filtro-ano") || "todos";
      botoesAno.forEach(function (b) {
        var ativo = b === btn;
        b.classList.toggle("caixas-ano-ativo", ativo);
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
