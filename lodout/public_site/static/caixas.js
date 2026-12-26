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

  // "Mostrar mais" (22/12): só nas listas com data-paginar (/caixas e
  // /capsulas). Sem JS tudo aparece; com JS, blocos de N, contando só o que
  // passa no filtro. Mudar filtro, busca ou ordem volta ao 1º bloco.
  var passo = parseInt(lista.getAttribute("data-paginar"), 10) || 0;
  var limite = passo;
  var maisWrap = document.getElementById("caixas-ver-mais-wrap");
  var maisBtn = document.getElementById("caixas-ver-mais");
  var mostrando = document.getElementById("caixas-mostrando");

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
    // Na ordem pela ref. global, o valor que ordena fica à vista (25/12).
    lista.classList.toggle("mostra-ref", ordemAtual === "premio");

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
      if (mostrar) visiveis += 1;
      li.hidden = !mostrar || (passo > 0 && visiveis > limite);
      lista.appendChild(li);
    });

    if (passo > 0 && maisWrap) {
      var exibidos = Math.min(visiveis, limite);
      maisWrap.hidden = visiveis === 0;
      if (maisBtn) maisBtn.hidden = exibidos >= visiveis;
      if (mostrando) {
        var modelo = (maisBtn && maisBtn.getAttribute("data-modelo")) || "{a} / {b}";
        mostrando.textContent = modelo.replace("{a}", exibidos).replace("{b}", visiveis);
      }
    }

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
      limite = passo;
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
      limite = passo;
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
      limite = passo;
      botoesOrdem.forEach(function (b) {
        var ativo = b === btn;
        b.classList.toggle("caixas-ord-ativa", ativo);
        b.setAttribute("aria-pressed", ativo ? "true" : "false");
      });
      aplicar();
    });
  });

  if (busca) {
    busca.addEventListener("input", function () {
      limite = passo;
      aplicar();
    });
  }

  if (maisBtn) {
    maisBtn.addEventListener("click", function () {
      var antes = limite;
      limite += parseInt(maisBtn.getAttribute("data-passo"), 10) || passo || 30;
      aplicar();
      // Foco no 1º item novo, para quem navega pelo teclado seguir lendo.
      var novos = Array.prototype.filter.call(lista.children, function (li) { return !li.hidden; });
      var alvo = novos[antes] && novos[antes].querySelector("a");
      if (alvo) alvo.focus();
    });
  }

  if (passo > 0) aplicar();
})();
