(function () {
  "use strict";

  var raiz = document.querySelector(".pagina-calculadora");
  if (!raiz) return;

  var cambioUsd = parseFloat(raiz.getAttribute("data-cambio-usd")) || 5.5;
  var idioma = document.documentElement.getAttribute("data-idioma") || "pt";
  var txtCopiado = raiz.getAttribute("data-txt-copiado") || "Copiado";
  var txtCopiar = raiz.getAttribute("data-txt-copiar") || "Copiar";

  var inVenda = document.getElementById("calc-venda");
  var inCusto = document.getElementById("calc-custo");
  var inMeta = document.getElementById("calc-meta");
  var outLiquido = document.getElementById("calc-res-liquido");
  var outTaxa = document.getElementById("calc-res-taxa");
  var linhaPnl = document.getElementById("calc-linha-pnl");
  var outPnl = document.getElementById("calc-res-pnl");
  var linhaEmpate = document.getElementById("calc-linha-empate");
  var outEmpate = document.getElementById("calc-res-empate");
  var linhaAlvo = document.getElementById("calc-linha-alvo");
  var rotuloAlvo = document.getElementById("calc-rotulo-alvo");
  var outAlvo = document.getElementById("calc-res-alvo");

  var inLojaPreco = document.getElementById("calc-loja-preco");
  var inLojaTaxa = document.getElementById("calc-loja-taxa");
  var inLojaSteam = document.getElementById("calc-loja-steam");
  var outLojaCusto = document.getElementById("calc-loja-custo");
  var outLojaLiquido = document.getElementById("calc-loja-liquido");
  var outLojaDiff = document.getElementById("calc-loja-diff");
  var outLojaEmpate = document.getElementById("calc-loja-empate");
  var notaCambio = document.getElementById("calc-cambio-nota");
  var botoesMoeda = raiz.querySelectorAll("[data-loja-moeda]");
  var moedaLoja = "BRL";

  function lerNumero(el) {
    if (!el) return NaN;
    var bruto = String(el.value || "").trim();
    if (!bruto) return NaN;
    bruto = bruto.replace(/[^0-9,.\-]/g, "");
    if (!bruto) return NaN;
    var temVirgula = bruto.indexOf(",") !== -1;
    var temPonto = bruto.indexOf(".") !== -1;
    if (temVirgula && temPonto) {
      if (bruto.lastIndexOf(",") > bruto.lastIndexOf(".")) {
        bruto = bruto.replace(/\./g, "").replace(",", ".");
      } else {
        bruto = bruto.replace(/,/g, "");
      }
    } else if (temVirgula) {
      bruto = bruto.replace(",", ".");
    }
    var n = parseFloat(bruto);
    return isFinite(n) ? n : NaN;
  }

  // A mesma conta de portfolio.recebe, no centavo: 5% e 10% do que o vendedor
  // recebe, cada taxa para baixo e com mínimo de 1 centavo.
  function pagaPara(recebido) {
    var r = Math.ceil(recebido * 100 - 1e-6);
    return (r + Math.max(1, Math.floor(r / 20)) + Math.max(1, Math.floor(r / 10))) / 100;
  }
  function recebeDe(preco) {
    var total = Math.round(preco * 100);
    var r = Math.floor(total / 1.15) + 2;
    while (r > 0 && Math.round(pagaPara(r / 100) * 100) > total) r--;
    return r / 100;
  }

  // O preço copiado vai para a Steam em reais, que usa vírgula.
  function paraColar(texto) {
    var v = String(texto || "").replace(/[^0-9,.]/g, "");
    return idioma === "en" ? v.replace(/,/g, "").replace(".", ",") : v;
  }

  function fmtBRL(valor) {
    if (!isFinite(valor)) return "—";
    var neg = valor < 0;
    var abs = Math.abs(valor);
    var txt = abs.toLocaleString(idioma === "en" ? "en-US" : "pt-BR", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
    return (neg ? "−R$ " : "R$ ") + txt;
  }

  function fmtSinalBRL(valor) {
    if (!isFinite(valor)) return "—";
    if (Math.abs(valor) < 0.005) return fmtBRL(0);
    return (valor > 0 ? "+" : "") + fmtBRL(valor);
  }

  function fmtPct(pct) {
    if (!isFinite(pct)) return "0%";
    var sinal = pct > 0.05 ? "+" : (pct < -0.05 ? "−" : "");
    var abs = Math.abs(pct).toLocaleString(idioma === "en" ? "en-US" : "pt-BR", {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    });
    return sinal + abs + "%";
  }

  function aplicarCorSinal(el, valor) {
    if (!el) return;
    el.classList.remove("calc-val-pos", "calc-val-neg");
    if (!isFinite(valor) || Math.abs(valor) < 0.005) return;
    el.classList.add(valor > 0 ? "calc-val-pos" : "calc-val-neg");
  }

  function recalcularSteam() {
    var venda = lerNumero(inVenda);
    var custo = lerNumero(inCusto);
    var meta = lerNumero(inMeta);
    if (!isFinite(meta) || meta < 0) meta = 0;

    if (isFinite(venda) && venda > 0) {
      var liquido = recebeDe(venda);
      var taxa = venda - liquido;
      outLiquido.textContent = fmtBRL(liquido);
      outTaxa.textContent = fmtBRL(taxa);
    } else {
      outLiquido.textContent = "—";
      outTaxa.textContent = "—";
    }

    var baseMeta = (isFinite(custo) && custo > 0) ? custo : ((isFinite(venda) && venda > 0) ? venda : NaN);
    var metasEls = raiz.querySelectorAll("[data-meta-pct]");
    for (var m = 0; m < metasEls.length; m++) {
      var pctMeta = parseFloat(metasEls[m].getAttribute("data-meta-pct")) || 0;
      metasEls[m].textContent = isFinite(baseMeta)
        ? fmtBRL(pagaPara(baseMeta * (1 + pctMeta / 100)))
        : "—";
    }

    if (isFinite(custo) && custo > 0) {
      var empate = pagaPara(custo);
      var alvo = pagaPara(custo * (1 + meta / 100));
      outEmpate.textContent = fmtBRL(empate);
      outAlvo.textContent = fmtBRL(alvo);
      if (rotuloAlvo) {
        var metaTxt = meta.toLocaleString(idioma === "en" ? "en-US" : "pt-BR", {
          maximumFractionDigits: 1,
        });
        rotuloAlvo.textContent = idioma === "en"
          ? "List to profit " + metaTxt + "%"
          : "Anunciar para lucrar " + metaTxt + "%";
      }
      linhaEmpate.hidden = false;
      linhaAlvo.hidden = false;

      if (isFinite(venda) && venda > 0) {
        var liqVenda = recebeDe(venda);
        var pnl = liqVenda - custo;
        var pnlPct = (pnl / custo) * 100;
        outPnl.textContent = fmtSinalBRL(pnl) + " (" + fmtPct(pnlPct) + ")";
        aplicarCorSinal(outPnl, pnl);
        linhaPnl.hidden = false;
      } else {
        linhaPnl.hidden = true;
      }
    } else {
      linhaPnl.hidden = true;
      linhaEmpate.hidden = true;
      linhaAlvo.hidden = true;
    }
  }

  function recalcularLoja() {
    var precoExterno = lerNumero(inLojaPreco);
    var taxaDep = lerNumero(inLojaTaxa);
    if (!isFinite(taxaDep) || taxaDep < 0) taxaDep = 0;
    var precoSteam = lerNumero(inLojaSteam);

    var custoBase = isFinite(precoExterno) && precoExterno > 0
      ? (moedaLoja === "USD" ? precoExterno * cambioUsd : precoExterno)
      : NaN;
    var custoTotal = isFinite(custoBase) ? custoBase * (1 + taxaDep / 100) : NaN;
    var liquidoSteam = isFinite(precoSteam) && precoSteam > 0
      ? recebeDe(precoSteam)
      : NaN;

    outLojaCusto.textContent = isFinite(custoTotal) ? fmtBRL(custoTotal) : "—";
    outLojaLiquido.textContent = isFinite(liquidoSteam) ? fmtBRL(liquidoSteam) : "—";
    outLojaEmpate.textContent = isFinite(custoTotal) ? fmtBRL(pagaPara(custoTotal)) : "—";

    if (isFinite(custoTotal) && custoTotal > 0 && isFinite(liquidoSteam)) {
      var diff = liquidoSteam - custoTotal;
      var diffPct = (diff / custoTotal) * 100;
      outLojaDiff.textContent = fmtSinalBRL(diff) + " (" + fmtPct(diffPct) + ")";
      aplicarCorSinal(outLojaDiff, diff);
    } else {
      outLojaDiff.textContent = "—";
      aplicarCorSinal(outLojaDiff, NaN);
    }
  }

  [inVenda, inCusto, inMeta].forEach(function (el) {
    if (el) el.addEventListener("input", recalcularSteam);
  });

  [inLojaPreco, inLojaTaxa, inLojaSteam].forEach(function (el) {
    if (el) el.addEventListener("input", recalcularLoja);
  });

  raiz.querySelectorAll("[data-preset-venda]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var v = parseFloat(btn.getAttribute("data-preset-venda"));
      if (!isFinite(v) || !inVenda) return;
      inVenda.value = v.toFixed(2).replace(".", idioma === "en" ? "." : ",");
      recalcularSteam();
    });
  });

  botoesMoeda.forEach(function (btn) {
    btn.addEventListener("click", function () {
      var m = btn.getAttribute("data-loja-moeda") || "BRL";
      moedaLoja = m;
      botoesMoeda.forEach(function (b) {
        var ativo = b === btn;
        b.classList.toggle("calc-moeda-ativa", ativo);
        b.setAttribute("aria-pressed", ativo ? "true" : "false");
      });
      if (notaCambio) notaCambio.hidden = moedaLoja !== "USD";
      recalcularLoja();
    });
  });

  raiz.querySelectorAll("[data-copiar-alvo]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var alvoId = btn.getAttribute("data-copiar-alvo");
      var alvoEl = alvoId ? document.getElementById(alvoId) : null;
      if (!alvoEl) return;
      var valorLimpo = paraColar(alvoEl.textContent);
      if (!valorLimpo) return;
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(valorLimpo).then(function () {
          btn.textContent = txtCopiado;
          setTimeout(function () { btn.textContent = txtCopiar; }, 1400);
        }).catch(function () {});
      }
    });
  });

  raiz.querySelectorAll("[data-copiar-meta]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var valEl = btn.querySelector("[data-meta-pct]");
      var pctEl = btn.querySelector(".calc-meta-pct");
      if (!valEl) return;
      var valorLimpo = paraColar(valEl.textContent);
      if (!valorLimpo) return;
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(valorLimpo).then(function () {
          if (!pctEl) return;
          var orig = pctEl.getAttribute("data-orig") || pctEl.textContent;
          pctEl.setAttribute("data-orig", orig);
          pctEl.textContent = txtCopiado;
          btn.classList.add("calc-meta-copiado");
          setTimeout(function () {
            pctEl.textContent = orig;
            btn.classList.remove("calc-meta-copiado");
          }, 1300);
        }).catch(function () {});
      }
    });
  });

  recalcularSteam();
  recalcularLoja();
})();
