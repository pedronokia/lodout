// Página da conta: salvar "quanto paguei" sem recarregar a página
// (plans/archive/conta-inventario.md, fase 3). Sem JavaScript, o
// formulário de cada linha continua funcionando como sempre (POST +
// recarregar). Só a linha salva muda: preço de empate, preço para a meta
// de lucro e o lucro se vender hoje.
(function () {
  "use strict";

  // Com JS, o botão "aplicar" da meta some e a meta aplica ao escolher
  // (mesma regra do app.js, que esta página não carrega).
  document.documentElement.classList.add("js-ativo");

  // Inglês (07/12): o texto em português é a chave, como no servidor
  // (i18n.py). Esta página não carrega o app.js.
  var EN = document.documentElement.getAttribute("data-idioma") === "en";
  var TEXTOS_EN = {
    "Unidade {n}": "Unit {n}",
    "un. por": "units at",
    "Quantas unidades": "How many units",
    "Quanto pagou na unidade {n}, em reais": "Price paid for unit {n}, in BRL",
    "Quanto pagou em cada uma, em reais": "Price paid for each one, in BRL",
    "Confira: quantidade de 1 para cima e valor em reais (ex.: 1,08).": "Check: quantity of 1 or more and a price in BRL (e.g. 1.08).",
    "Faltam {n} de {total} unidades.": "{n} of {total} units missing.",
    "Passou do total: você tem {total} unidades.": "Over the total: you have {total} units.",
    "pagou R$ {v}": "paid R$ {v}",
    "Lucrar {meta}%": "Profit {meta}%",
    "copiado · cole em “O comprador paga”": "copied · paste into “Buyer pays”",
    "não deu: copie à mão": "didn't work: copy it by hand",
    "Copiado ✓": "Copied ✓",
    "Copiado: {n}. Na Steam, cole no campo O comprador paga.": "Copied: {n}. On Steam, paste it into the Buyer pays field.",
    "Não foi possível copiar. O valor é {n}.": "Could not copy. The value is {n}.",
    "O comprador paga {a} · você recebe ≈ {b}. Clique para copiar e cole em “O comprador paga” na Steam.": "The buyer pays {a} · you receive ≈ {b}. Click to copy and paste into “Buyer pays” on Steam.",
    "Copiar {preco}, preço sem prejuízo de {nome}": "Copy {preco}, break-even price for {nome}",
    "Copiar {preco}, preço para lucrar {meta}% em {nome}": "Copy {preco}, price for a {meta}% profit on {nome}",
    "A busca do seu inventário está demorando mais que o normal. ": "Fetching your inventory is taking longer than usual. ",
    "Recarregar a página": "Reload the page",
    "preços de venda completos": "sale prices complete",
    "Sem conexão: não salvou. Tente de novo.": "No connection: not saved. Try again.",
    "Muitos valores em pouco tempo: espere alguns segundos e aperte Enter de novo.": "Too many values in a short time: wait a few seconds and press Enter again.",
    "Não foi possível salvar agora. Tente de novo em instantes.": "Could not save right now. Try again in a moment.",
    "salvo ✓": "saved ✓",
    "Não foi possível salvar. Tente de novo.": "Could not save. Try again.",
    "Remover {nome} da sua lista? Se ele ainda estiver no seu inventário da Steam, volta na próxima atualização, sem o valor pago.": "Remove {nome} from your list? If it is still in your Steam inventory, it comes back on the next update, without the price paid.",
    "Total recebido: ": "Total received: ",
    " cada": " each",
    "Já vem o preço do seu anúncio. Corrija se vendeu por outro valor.": "This is your listing price. Correct it if you sold for a different amount.",
    "Já vem o preço para lucrar {meta}%, o que você escolheu neste item. Corrija se vendeu por outro valor.": "This is the price for a {meta}% profit, the one you chose for this item. Correct it if you sold for a different amount.",
    "Já vem o preço de hoje. Corrija se vendeu por outro valor.": "This is today's price. Correct it if you sold for a different amount.",
    "de {n}": "of {n}",
    "Você recebe (total)": "You receive (total)",
    "Você recebe": "You receive",
    "Você pagou (total)": "You paid (total)",
    "Você pagou": "You paid",
    "Prejuízo": "Loss",
    "Lucro": "Profit",
    "Lucro se vender: ": "Profit if it sells: ",
    "Prejuízo se vender: ": "Loss if it sells: ",
    "O preço que você informou antes. Mude se alterou o anúncio.": "The price you entered before. Change it if you changed the listing.",
    "Já vem o preço para lucrar {meta}%, o que você escolheu neste item. Corrija se anunciou por outro valor.": "This is the price for a {meta}% profit, the one you chose for this item. Correct it if you listed it for a different amount.",
    "Já vem o preço de hoje. Corrija se anunciou por outro valor.": "This is today's price. Correct it if you listed it for a different amount."
  };
  function T(texto, valores) {
    var saida = (EN && TEXTOS_EN[texto]) || texto;
    if (valores) {
      Object.keys(valores).forEach(function (k) {
        saida = saida.split("{" + k + "}").join(String(valores[k]));
      });
    }
    return saida;
  }
  window.lodoutContaT = T; // o painel do item, mais abaixo, usa a mesma tradução

  // ============================================================
  // Focus Trap Utility (WCAG 2.4.3 Focus Order, 2.1.1 Keyboard)
  // Reutilizável por todos os <dialog> da página.
  // ============================================================
  function setupFocusTrap(dialog, initialFocusSelector) {
    if (!dialog || typeof dialog.showModal !== "function") return;

    var focusableSelector = 'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])';
    var lastFocusedElement = null;

    function getFocusableElements() {
      return Array.prototype.slice.call(dialog.querySelectorAll(focusableSelector))
        .filter(function (el) { return el.offsetWidth > 0 || el.offsetHeight > 0; });
    }

    function trapFocus(e) {
      if (!dialog.open || e.key !== "Tab") return;
      var focusable = getFocusableElements();
      if (focusable.length === 0) return;
      var first = focusable[0];
      var last = focusable[focusable.length - 1];
      if (e.shiftKey) {
        if (document.activeElement === first) {
          e.preventDefault();
          last.focus();
        }
      } else {
        if (document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    }

    dialog.addEventListener("keydown", trapFocus);

    dialog.addEventListener("show", function () {
      lastFocusedElement = document.activeElement;
      var initialFocus = initialFocusSelector
        ? dialog.querySelector(initialFocusSelector)
        : getFocusableElements()[0];
      if (initialFocus) initialFocus.focus();
    });

    dialog.addEventListener("close", function () {
      if (lastFocusedElement && lastFocusedElement.isConnected) lastFocusedElement.focus();
    });
  }

  // ============================================================
  // Details/Summary aria-expanded management (WCAG 4.1.2)
  // Gerencia aria-expanded em todos os <details> da página.
  // ============================================================
  function setupDetailsAriaExpanded() {
    Array.prototype.forEach.call(document.querySelectorAll("details"), function (details) {
      var summary = details.querySelector("summary");
      if (!summary) return;
      // Inicializa com o estado atual (open attribute)
      details.setAttribute("aria-expanded", details.hasAttribute("open") ? "true" : "false");
      // Toggle no click do summary
      summary.addEventListener("click", function (e) {
        // Pequeno delay para deixar o browser processar o toggle nativo
        setTimeout(function () {
          details.setAttribute("aria-expanded", details.hasAttribute("open") ? "true" : "false");
        }, 0);
      });
      // Também sincroniza se o open for mudado via JS
      var observer = new MutationObserver(function () {
        details.setAttribute("aria-expanded", details.hasAttribute("open") ? "true" : "false");
      });
      observer.observe(details, { attributes: true, attributeFilter: ["open"] });
    });
  }
  document.addEventListener("DOMContentLoaded", setupDetailsAriaExpanded);

  document.addEventListener("change", function (e) {
    var campo = e.target;
    if (!campo.matches || !campo.matches("[data-enviar-ao-mudar]") || !campo.form) return;
    campo.form.submit();
  });

  // Mesmo parser de fmt.ler_reais no servidor: aceita "10,50", "10.50",
  // "R$ 1.234,56" e "1.234,56" sem apagar o ponto decimal de "10.50".
  function lerReais(texto) {
    var v = String(texto || "").replace(/R\$/g, "").replace(/[\s\u00a0]/g, "");
    if (!v) return NaN;
    if (v.indexOf(",") !== -1) v = v.replace(/\./g, "").replace(",", ".");
    return Number(v);
  }

  // Taxa da Steam no centavo, igual a portfolio.recebe: 5% e 10% do que o
  // vendedor recebe, cada uma arredondada para baixo, mínimo de 1 centavo.
  function pagaPara(recebido) {
    var r = Math.round(recebido * 100);
    return (r + Math.max(1, Math.floor(r / 20)) + Math.max(1, Math.floor(r / 10))) / 100;
  }
  function recebeDe(preco) {
    var total = Math.round(preco * 100);
    var r = Math.floor(total / 1.15) + 2;
    while (r > 0 && Math.round(pagaPara(r / 100) * 100) > total) r--;
    return r / 100;
  }
  // Dois campos ligados (30/12): digitar um preenche o outro.
  function ligarValores(campoPago, campoRecebido, contar) {
    var passar = function (de, para, conta) {
      var v = lerReais(de.value);
      var saida = isFinite(v) && v > 0 ? conta(v) : 0;
      para.value = saida > 0 ? saida.toFixed(2).replace(".", ",") : "";
      contar();
    };
    var doPago = function () { passar(campoPago, campoRecebido, recebeDe); };
    campoPago.addEventListener("input", doPago);
    campoRecebido.addEventListener("input", function () { passar(campoRecebido, campoPago, pagaPara); });
    return doPago;
  }
  function mostrarCada(janela, seletor, mostrar) {
    Array.prototype.forEach.call(janela.querySelectorAll(seletor), function (el) { el.hidden = !mostrar; });
  }

  // "Quero lucrar X%" de cada item (30/12): o painel do item chama isto
  // enquanto a pessoa digita; o servidor só guarda o número.
  function metaDe(tr) { return Number(tr && tr.getAttribute("data-meta")) || 20; }
  function aplicarMeta(tr, meta) {
    tr.setAttribute("data-meta", String(meta));
    texto(tr.querySelector("[data-meta-rotulo]"), T("Lucrar {meta}%", { meta: meta }));
    var empate = Number(tr.getAttribute("data-empate") || 0);
    if (!empate) return;
    texto(tr.querySelector('[data-campo="alvo"]'), reais(empate * (1 + meta / 100)));
    titulosVenda(tr);
    var pnl = lucroDe(tr);
    var campoCusto = tr.querySelector('input[name="cost"]');
    var custo = (campoCusto ? (lerReais(campoCusto.value) || 0) : 0) * Math.max(1, Number(tr.getAttribute("data-qtd") || 1));
    var atingiu = custo > 0 && pnl !== null && (pnl / custo) * 100 >= meta;
    tr.setAttribute("data-meta-atingida", atingiu ? "1" : "0");
  }

  document.addEventListener("conta:meta", function (e) {
    if (e.detail.salvar) { salvarMeta(e.detail.tr, e.detail.salvar); aplicar(); }
    else aplicarMeta(e.detail.tr, e.detail.meta);
  });

  // Um envio por vez: com a internet lenta, a 1ª resposta chegava por último
  // e ficava guardada a meta velha (revisão 2026-11-16).
  var metaEnviando = false, metaNaFila = [];
  function salvarMeta(tr, avisar) {
    metaNaFila = metaNaFila.filter(function (m) { return m[0] !== tr; });
    metaNaFila.push([tr, avisar]);
    if (!metaEnviando) enviarMeta();
  }
  function enviarMeta() {
    var proximo = metaNaFila.shift();
    if (!proximo) return;
    var form = proximo[0].querySelector(".form-custo");
    if (!form) return;
    metaEnviando = true;
    var dados = new FormData();
    dados.append("csrf_token", form.querySelector('[name="csrf_token"]').value);
    var lote = form.querySelector('[name="lote"]');
    if (lote) dados.append("lote", lote.value);
    dados.append("meta", String(metaDe(proximo[0])));
    fetch(form.action.replace(/\/custo$/, "/meta"), {
      method: "POST", body: dados, headers: { "Accept": "application/json" },
      credentials: "same-origin", keepalive: true
    }).then(function (r) { return r.ok; }, function () { return false; }).then(function (ok) {
      proximo[1](ok ? T("salvo ✓") : T("Não foi possível salvar. Tente de novo."));
    }).then(function () {
      metaEnviando = false;
      enviarMeta();
    });
  }

  // Valor colado ou digitado do jeito brasileiro ("R$ 1.234,56") vira
  // "1234,56" antes de validar e salvar.
  function normalizarValor(campo) {
    var v = campo.value.replace(/R\$/g, "").replace(/[\s\u00a0]/g, "");
    if (v.indexOf(",") !== -1) v = v.replace(/\./g, "");
    if (v !== campo.value) campo.value = v;
  }

  // ── Ferramentas da lista: busca, filtro e ordem (2026-11-15) ──────────
  // Inventário grande: achar o que importa sem rolar a lista toda. Só
  // reorganiza as linhas que já estão na página; nenhuma consulta nova.
  var ferramentas = document.querySelector("[data-conta-ferramentas]");
  var corpo = document.querySelector(".tabela-conta tbody:not(.corpo-nenhum)");
  var estado = { filtro: "todos", busca: "", ordem: "valor" };

  function semAcento(t) {
    return (t || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/-/g, " ");
  }

  var formatoReais = window.Intl ? new Intl.NumberFormat(EN ? "en-US" : "pt-BR", { style: "currency", currency: "BRL" }) : null;
  function reais(v) {
    return formatoReais ? formatoReais.format(v) : "R$ " + v.toFixed(2).replace(".", ",");
  }

  function linhas() {
    return corpo ? Array.prototype.slice.call(corpo.querySelectorAll("tr.linha-posicao")) : [];
  }

  function lucroDe(tr) {
    var v = tr.getAttribute("data-lucro");
    return v === "" || v === null ? null : Number(v);
  }

  function passaFiltro(tr, filtro) {
    var lucro = lucroDe(tr);
    if (filtro === "sem-valor") return tr.classList.contains("linha-sem-custo");
    if (filtro === "fora") return tr.classList.contains("linha-fora");
    if (filtro === "meta") return tr.getAttribute("data-meta-atingida") === "1";
    if (filtro === "lucro") return lucro !== null && lucro > 0;
    if (filtro === "prejuizo") return lucro !== null && lucro < 0;
    return true;
  }

  // Chave de "Nome (A–Z)" calculada uma vez por linha (antes, a cada
  // comparação da ordenação: lento com centenas de itens).
  function itemDe(tr) {
    return tr.getAttribute("data-item") || tr.getAttribute("data-busca") || "";
  }

  function nomeOrdem(tr) {
    if (tr._nomeOrdem === undefined) {
      var link = tr.querySelector(".link-item");
      tr._nomeOrdem = semAcento(link ? link.textContent : "").replace(/^[^a-z0-9]+/, "");
    }
    return tr._nomeOrdem;
  }

  function aplicar() {
    if (!ferramentas || !corpo) return;
    var todas = linhas();
    var palavras = semAcento(estado.busca).split(/\s+/).filter(Boolean);
    var contagem = { todos: 0, "sem-valor": 0, meta: 0, lucro: 0, prejuizo: 0, fora: 0 };
    var visiveis = 0;
    todas.forEach(function (tr) {
      var texto = semAcento(tr.getAttribute("data-busca"));
      var achou = palavras.every(function (p) { return texto.indexOf(p) !== -1; });
      if (achou) {
        Object.keys(contagem).forEach(function (f) { if (passaFiltro(tr, f)) contagem[f]++; });
      }
      var mostra = achou && passaFiltro(tr, estado.filtro);
      // Só mexe na linha que muda: com 500 itens, regravar todas pesava.
      if (tr.hidden === mostra) tr.hidden = !mostra;
      if (mostra) visiveis++;
    });
    // Lotes do mesmo item ficam juntos: a ordem usa o item inteiro (soma
    // dos lotes), como o servidor. Antes cada lote ia para um lado e
    // "lote 1 de 3" aparecia longe do 2 (revisão 2026-11-16).
    var grupos = {};
    todas.forEach(function (tr) {
      var g = grupos[itemDe(tr)] || (grupos[itemDe(tr)] = { valor: 0, lucro: null });
      g.valor += Number(tr.getAttribute("data-valor") || 0);
      var l = lucroDe(tr);
      if (l !== null) g.lucro = (g.lucro || 0) + l;
    });
    var chave = {
      valor: function (g) { return -g.valor; },
      prejuizo: function (g) { return g.lucro === null ? Infinity : g.lucro; },
      lucro: function (g) { return g.lucro === null ? Infinity : -g.lucro; },
    }[estado.ordem];
    var ordenadas = todas.slice().sort(function (a, b) {
      var ia = itemDe(a), ib = itemDe(b);
      var porOrdem = Number(a.getAttribute("data-ordem")) - Number(b.getAttribute("data-ordem"));
      if (estado.ordem === "nome") {
        // Sem "★" e outros símbolos no começo; números em ordem natural
        // ("Teste 2" antes de "Teste 10"); lotes na ordem original.
        return nomeOrdem(a).localeCompare(nomeOrdem(b), "pt-BR", { numeric: true }) ||
          (ia < ib ? -1 : ia > ib ? 1 : 0) || porOrdem;
      }
      return (chave(grupos[ia]) - chave(grupos[ib])) || (ia < ib ? -1 : ia > ib ? 1 : 0) || porOrdem;
    });
    var nenhum = document.querySelector("[data-conta-nenhum]");
    // Mover uma linha tira o cursor do campo que está nela (e o "change"
    // ao perder o foco salvaria um valor pela metade). Com um valor pago
    // sendo digitado, a ordem espera; esconder/mostrar linhas não mexe
    // no cursor e continua valendo.
    var ativo = document.activeElement;
    var digitando = ativo && ativo.classList && ativo.classList.contains("input-custo") && corpo.contains(ativo);
    var mudou = ordenadas.some(function (tr, i) { return todas[i] !== tr; });
    if (mudou && !digitando) ordenadas.forEach(function (tr) { corpo.appendChild(tr); });
    if (nenhum) {
      nenhum.hidden = visiveis > 0;
      // Numa busca, a mensagem fala da busca (antes dizia "filtro").
      var nenhumTexto = nenhum.querySelector("[data-nenhum-texto]");
      var nenhumBotao = nenhum.querySelector("[data-conta-limpar]");
      var termo = estado.busca.trim();
      if (nenhumTexto) nenhumTexto.textContent = termo ? "Nenhum item com “" + termo + "”." : "Nenhum item com esse filtro.";
      if (nenhumBotao) nenhumBotao.textContent = termo ? "Limpar a busca" : "Mostrar todos";
    }
    // A última linha visível fecha a tabela: sem borda de baixo nem canto
    document.dispatchEvent(new CustomEvent("conta:atualizou"));
    // reto (com filtro, a última do corpo pode estar escondida).
    var ultima = null;
    ordenadas.forEach(function (tr) {
      tr.classList.remove("ultima-visivel");
      if (!tr.hidden) ultima = tr;
    });
    if (ultima) ultima.classList.add("ultima-visivel");
    Object.keys(contagem).forEach(function (f) {
      var el = ferramentas.querySelector('[data-conta-contagem="' + f + '"]');
      if (el) el.textContent = contagem[f];
      // Filtro sem nenhum item: mais apagado (continua clicável).
      var bt = el && el.closest(".conta-filtro");
      if (bt) bt.classList.toggle("conta-filtro-vazio", contagem[f] === 0 && f !== estado.filtro);
    });
    var mostrando = ferramentas.querySelector("[data-conta-mostrando]");
    if (mostrando) {
      // Conta itens, não linhas (lotes do mesmo item contam uma vez), como
      // os cartões do topo (revisão 2026-11-16).
      var soma = 0, itensVisiveis = {}, nVisiveis = 0;
      todas.forEach(function (tr) {
        if (tr.hidden) return;
        soma += Number(tr.getAttribute("data-valor") || 0);
        if (!itensVisiveis[itemDe(tr)]) { itensVisiveis[itemDe(tr)] = true; nVisiveis++; }
      });
      var nTotal = Object.keys(grupos).length;
      mostrando.textContent = visiveis === todas.length || visiveis === 0 ? "" :
        "Mostrando " + nVisiveis + " de " + nTotal + " " + (nTotal === 1 ? "item" : "itens") +
        " · " + (nVisiveis === 1 ? "vale " : "valem ") + reais(soma) + " hoje";
    }
    // Títulos de coluna: qual está ordenando (leitor de tela e seta).
    Array.prototype.forEach.call(document.querySelectorAll(".tabela-conta th[data-ordenar-coluna]"), function (th) {
      var col = th.getAttribute("data-ordenar-coluna");
      var ativo = col === estado.ordem || (col === "lucro" && estado.ordem === "prejuizo");
      if (!ativo) { th.removeAttribute("aria-sort"); return; }
      th.setAttribute("aria-sort", estado.ordem === "nome" || estado.ordem === "prejuizo" ? "ascending" : "descending");
    });
  }

  var escolherFiltro = function () {};
  var limparBusca = function () {};
  if (ferramentas && corpo) {
    linhas().forEach(function (tr, i) { tr.setAttribute("data-ordem", i); });
    ferramentas.hidden = false;
    // "Como ler esta tabela" entra na barra, ao lado do "Ordenar" (no
    // celular, uma linha a menos). Sem JavaScript fica onde está.
    var comoLer = document.querySelector(".como-ler");
    var mostrandoEl = ferramentas.querySelector("[data-conta-mostrando]");
    if (comoLer) ferramentas.insertBefore(comoLer, mostrandoEl);
    var busca = ferramentas.querySelector("[data-conta-busca]");
    var ordem = ferramentas.querySelector("[data-conta-ordem]");
    // Botão "Buscar" (celular, revisão 2026-11-16): com a lista longa, a
    // busca fica lá em cima; depois de passar dela, um botão volta até ela
    // e já põe o cursor no campo. No computador o CSS esconde (tem o "/").
    var irBusca = document.querySelector("[data-ir-busca]");
    if (irBusca && busca) {
      // Só aparece rolando para cima (sinal de quer voltar); lendo a lista
      // para baixo some, para não cobrir preços (revisão 2026-11-16).
      var ultimoY = window.scrollY;
      var mostrarIrBusca = function () {
        var y = window.scrollY;
        // Depois do último item (painel, rodapé) ele só cobriria o texto.
        var grade = document.querySelector("[data-conta-grade]");
        var fimDaLista = grade && grade.offsetParent ? grade.getBoundingClientRect().bottom : window.innerHeight;
        if (ferramentas.getBoundingClientRect().bottom > 0 || fimDaLista < window.innerHeight - 120) irBusca.hidden = true;
        else if (y < ultimoY - 4) irBusca.hidden = false;
        else if (y > ultimoY + 4) irBusca.hidden = true;
        if (Math.abs(y - ultimoY) > 4) ultimoY = y;
      };
      document.addEventListener("scroll", mostrarIrBusca, { passive: true });
      irBusca.addEventListener("click", function () {
        var reduzir = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        var topo = document.querySelector("header.topo");
        var folga = (topo ? topo.getBoundingClientRect().height : 0) + 8;
        var destino = ferramentas.getBoundingClientRect().top + window.scrollY - folga;
        // Muito longe (lista grande): pula direto, rolar suave levaria segundos.
        var longe = Math.abs(window.scrollY - destino) > 3 * window.innerHeight;
        busca.focus({ preventScroll: true });
        // "instant" fura o scroll-behavior: smooth do CSS; navegador antigo
        // que não conhece o valor recusa, e cai no "auto".
        try {
          window.scrollTo({ top: destino, behavior: reduzir || longe ? "instant" : "smooth" });
        } catch (erro) {
          window.scrollTo(0, destino);
        }
      });
      mostrarIrBusca();
    }
    // Vindo de "Informar quanto pagou" na página do item (?busca=nome):
    // mostra só esse item e põe o cursor no primeiro campo sem valor.
    var pedida = "";
    try { pedida = new URLSearchParams(window.location.search).get("busca") || ""; } catch (erro) { /* ignora */ }
    if (pedida && busca) {
      busca.value = pedida;
      estado.busca = pedida;
    }
    limparBusca = function () { if (busca) busca.value = ""; estado.busca = ""; };
    // "Ver quais" no aviso de itens fora do inventário (revisão 30): abre
    // a aba "Fora do inventário" e leva até a lista.
    var irFora = document.querySelector("[data-ir-fora]");
    if (irFora && ferramentas.querySelector('[data-conta-filtro="fora"]')) {
      irFora.hidden = false;
      irFora.addEventListener("click", function () {
        escolherFiltro("fora");
        ferramentas.scrollIntoView({ block: "start", behavior: window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
        var aba = ferramentas.querySelector('[data-conta-filtro="fora"]');
        if (aba) aba.focus({ preventScroll: true });
      });
    }
    // ?filtro=fora (depois de "Devolver com o valor pago", revisão 16/11):
    // abre direto na aba "Fora do inventário".
    try {
      var filtroPedido = new URLSearchParams(window.location.search).get("filtro");
      if (filtroPedido && ferramentas.querySelector('[data-conta-filtro="' + filtroPedido + '"]')) {
        window.setTimeout(function () { escolherFiltro(filtroPedido); }, 0);
      }
    } catch (erro) { /* ignora */ }
    escolherFiltro = function (f) {
      estado.filtro = f;
      Array.prototype.forEach.call(ferramentas.querySelectorAll("[data-conta-filtro]"), function (b) {
        b.setAttribute("aria-pressed", b.getAttribute("data-conta-filtro") === f ? "true" : "false");
      });
      aplicar();
    };
    ferramentas.addEventListener("click", function (e) {
      var botao = e.target.closest("[data-conta-filtro]");
      if (botao) escolherFiltro(botao.getAttribute("data-conta-filtro"));
    });
    if (busca) {
      busca.addEventListener("input", function () { estado.busca = busca.value; aplicar(); });
      // Esc limpa a busca (e sai do campo, se já estava vazia).
      busca.addEventListener("keydown", function (e) {
        if (e.key !== "Escape") return;
        if (busca.value) { busca.value = ""; estado.busca = ""; aplicar(); e.preventDefault(); }
        else { busca.blur(); }
      });
    }
    // Clicar no título da coluna ordena (Lucro alterna entre maior lucro
    // e maior prejuízo); o seletor "Ordenar" acompanha.
    function sincronizarAriaSort() {
      Array.prototype.forEach.call(document.querySelectorAll(".tabela-conta th[data-ordenar-coluna]"), function (th) {
        var col = th.getAttribute("data-ordenar-coluna");
        var ativo = estado.ordem === col || (col === "lucro" && estado.ordem === "prejuizo");
        if (!ativo) {
          th.setAttribute("aria-sort", "none");
        } else {
          th.setAttribute("aria-sort", estado.ordem === "prejuizo" ? "ascending" : "descending");
        }
      });
    }
    function escolherOrdem(valor) {
      estado.ordem = valor;
      if (ordem) ordem.value = valor;
      try { window.localStorage.setItem("lodout-conta-ordem", valor); } catch (erro) { /* ignora */ }
      sincronizarAriaSort();
      aplicar();
    }
    Array.prototype.forEach.call(document.querySelectorAll(".tabela-conta th[data-ordenar-coluna]"), function (th) {
      var col = th.getAttribute("data-ordenar-coluna");
      var botao = document.createElement("button");
      botao.type = "button";
      botao.className = "ordenar-coluna";
      botao.innerHTML = th.innerHTML + '<span class="ordenar-seta" aria-hidden="true"></span>';
      botao.addEventListener("click", function () {
        if (col === "lucro") escolherOrdem(estado.ordem === "prejuizo" ? "lucro" : "prejuizo");
        else escolherOrdem(col);
      });
      th.innerHTML = "";
      th.appendChild(botao);
    });
    // A ordem escolhida fica lembrada neste navegador (só conveniência).
    try {
      var guardada = window.localStorage.getItem("lodout-conta-ordem");
      if (ordem && guardada && ordem.querySelector('option[value="' + guardada + '"]')) {
        ordem.value = guardada;
        estado.ordem = guardada;
      }
    } catch (erro) { /* sem armazenamento: segue o padrão */ }
    if (ordem) ordem.addEventListener("change", function () {
      estado.ordem = ordem.value;
      try { window.localStorage.setItem("lodout-conta-ordem", ordem.value); } catch (erro) { /* ignora */ }
      sincronizarAriaSort();
      aplicar();
    });
    var limpar = document.querySelector("[data-conta-limpar]");
    if (limpar) limpar.addEventListener("click", function () {
      limparBusca();
      escolherFiltro("todos");
      if (busca && !busca.hidden) busca.focus();
    });
    sincronizarAriaSort();
    aplicar();
  }

  // Com a grade no lugar da tabela (que fica escondida), quem mostra o item
  // é o painel de detalhes, no fim deste arquivo: ele responde ao evento.
  function selecionarNaGrade(tr, campo) {
    if (!tr || !document.querySelector(".conta-tabela-wrap[hidden]")) return false;
    document.dispatchEvent(new CustomEvent("conta:selecionar", {
      detail: { idx: tr.getAttribute("data-conta-idx"), campo: !!campo }
    }));
    return true;
  }

  // "Preencher agora" no aviso: mostra só os itens sem valor pago e põe o
  // cursor no primeiro campo (com Enter, a pessoa segue para o próximo).
  var preencher = document.querySelector("[data-preencher]");
  if (preencher && window.fetch && window.FormData) {
    preencher.hidden = false;
    preencher.addEventListener("click", function () {
      if (ferramentas && corpo) {
        limparBusca();
        escolherFiltro("sem-valor");
      }
      var alvo = document.querySelector("tr.linha-sem-custo:not([hidden]) .input-custo");
      if (!alvo) return;
      if (selecionarNaGrade(alvo.closest("tr"), true)) return;
      var suave = !(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
      alvo.scrollIntoView({ block: "center", behavior: suave ? "smooth" : "auto" });
      alvo.focus({ preventScroll: true });
    });
  }

  // ── Atalhos da lista (2026-11-15) ────────────────────────────────────
  // Clicar no preço de "Venda por" copia o número ("53,41") para colar na
  // tela de venda da Steam.
  var avisoCopia = document.querySelector("[data-copiado]");
  document.addEventListener("click", function (e) {
    var botao = e.target.closest && e.target.closest("[data-copiar]");
    if (!botao) return;
    // Em inglês o número aparece "1,234.56"; a Steam (carteira em reais)
    // recebe "1234,56", então troca o formato antes de copiar.
    var numero = EN
      ? ((botao.textContent.match(/[\d,]+\.\d{2}/) || [""])[0]).replace(/,/g, "").replace(".", ",")
      : (botao.textContent.match(/[\d.]+,\d{2}/) || [""])[0];
    if (!numero) return;
    var avisar = function (ok) {
      botao.classList.toggle("copiado", ok);
      botao.setAttribute("data-dica", ok ? T("copiado · cole em “O comprador paga”") : T("não deu: copie à mão"));
      if (avisoCopia) avisoCopia.textContent = ok
        ? T("Copiado: {n}. Na Steam, cole no campo O comprador paga.", { n: numero })
        : T("Não foi possível copiar. O valor é {n}.", { n: numero });
      clearTimeout(botao._copiadoT);
      botao._copiadoT = setTimeout(function () {
        botao.classList.remove("copiado");
        botao.removeAttribute("data-dica");
      }, ok ? 2600 : 3500);
    };
    var fallback = function () {
      var campo = document.createElement("textarea");
      campo.value = numero;
      campo.setAttribute("readonly", "");
      campo.className = "visualmente-oculto";
      document.body.appendChild(campo);
      campo.select();
      var ok = false;
      try { ok = document.execCommand("copy"); } catch (erro) { ok = false; }
      document.body.removeChild(campo);
      avisar(ok);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(numero).then(function () { avisar(true); }, fallback);
    } else {
      fallback();
    }
  });

  // Dica do preço de venda: o que o comprador paga e o que sobra para
  // a pessoa (2026-11-15: o usuário colou o preço em "Você recebe" e a
  // Steam somou a taxa de novo).
  function titulosVenda(tr) {
    var tabela = tr.closest("table");
    var taxa = Number((tabela && tabela.getAttribute("data-taxa")) || 15) / 100;
    var meta = metaDe(tr) / 100;
    var empate = Number(tr.getAttribute("data-empate") || 0);
    if (!empate) return;
    var pago = empate / (1 + taxa);
    var pares = [["empate", empate, pago], ["alvo", empate * (1 + meta), pago * (1 + meta)]];
    var item = tr.querySelector(".link-item");
    var nome = item ? (item.getAttribute("title") || item.textContent) : "";
    pares.forEach(function (par) {
      var campo = tr.querySelector('[data-campo="' + par[0] + '"]');
      var b = campo && campo.closest("[data-copiar]");
      if (!b) return;
      b.title = T("O comprador paga {a} · você recebe ≈ {b}. Clique para copiar e cole em “O comprador paga” na Steam.",
        { a: reais(par[1]), b: reais(par[2]) });
      b.setAttribute("aria-label", par[0] === "empate"
        ? T("Copiar {preco}, preço sem prejuízo de {nome}", { preco: reais(par[1]), nome: nome })
        : T("Copiar {preco}, preço para lucrar {meta}% em {nome}", { preco: reais(par[1]), meta: Math.round(meta * 100), nome: nome }));
    });
  }
  Array.prototype.forEach.call(document.querySelectorAll("tr.linha-posicao"), titulosVenda);

  // "informe quanto pagou" leva o cursor ao campo da própria linha.
  document.addEventListener("click", function (e) {
    var botao = e.target.closest && e.target.closest("[data-ir-ao-campo]");
    if (!botao) return;
    var campo = botao.closest("tr") && botao.closest("tr").querySelector(".input-custo");
    if (campo) campo.focus();
  });

  // "/" vai para a busca da lista (como na página inicial).
  document.addEventListener("keydown", function (e) {
    if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey) return;
    if (document.querySelector("dialog[open]")) return;
    var alvo = e.target;
    if (alvo && (alvo.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(alvo.tagName))) return;
    var busca = document.querySelector("[data-conta-busca]");
    if (!busca || !busca.offsetParent) return;
    e.preventDefault();
    busca.focus();
  });

  // "Buscando seu inventário…": lê esta página de novo, do próprio site
  // (sem consultar a Steam), até a busca acabar. No máximo 12 vezes por
  // aba, pra nunca virar um laço.
  // Revisão 2026-11-16: com a lista na tela ("Atualizar agora"), recarregar
  // no meio da digitação abria o "Sair do site?" do navegador. Agora espera
  // a pessoa terminar (campo com foco, valor não salvo ou janela aberta) e,
  // depois das 12 tentativas, diz o que fazer em vez de ficar em "Buscando…".
  var buscando = document.querySelector("[data-recarregar-enquanto-busca]");
  if (buscando) {
    var tentativas = 0;
    try { tentativas = Number(window.sessionStorage.getItem("lodout-conta-recarga") || 0); } catch (erro) { tentativas = 12; }
    var ocupado = function () {
      var ativo = document.activeElement;
      return temPendente() || !!document.querySelector("dialog[open]") ||
        !!(ativo && ativo.matches && ativo.matches("input, select, textarea"));
    };
    var tentar = function () {
      if (ocupado()) { setTimeout(tentar, 5000); return; }
      try { window.sessionStorage.setItem("lodout-conta-recarga", String(tentativas + 1)); } catch (erro) { /* ignora */ }
      window.location.reload();
    };
    if (tentativas < 12) {
      setTimeout(tentar, 5000);
    } else {
      buscando.classList.remove("status-inventario-buscando");
      buscando.textContent = T("A busca do seu inventário está demorando mais que o normal. ");
      var recarregar = document.createElement("button");
      recarregar.type = "button";
      recarregar.className = "acao-texto";
      recarregar.textContent = T("Recarregar a página");
      recarregar.addEventListener("click", function () {
        try { window.sessionStorage.removeItem("lodout-conta-recarga"); } catch (erro) { /* ignora */ }
        window.location.reload();
      });
      buscando.appendChild(recarregar);
    }
  } else {
    try { window.sessionStorage.removeItem("lodout-conta-recarga"); } catch (erro) { /* ignora */ }
  }

  // Cartões do topo e aviso de itens sem valor pago, com os textos que o
  // servidor devolve ao salvar (account._textos_totais).
  function atualizarTotais(totais) {
    if (!totais) return;
    var progresso = document.querySelector("[data-total-progresso]");
    if (progresso && typeof totais.com_valor === "number") {
      progresso.max = totais.total_itens || progresso.max;
      progresso.value = totais.com_valor;
    }
    Array.prototype.forEach.call(document.querySelectorAll("[data-total]"), function (el) {
      var chave = el.getAttribute("data-total");
      if (!(chave in totais)) return;
      if (chave === "falta_texto") {
        var cartao = el.closest("[data-card-falta]");
        if (totais[chave]) {
          texto(el, totais[chave]);
          if (cartao) cartao.classList.remove("card-pronto");
        } else if (cartao && !cartao.classList.contains("card-pronto")) {
          // Acabou de preencher o último: o cartão comemora em vez de sumir.
          cartao.classList.add("card-pronto");
          var rotulo = cartao.querySelector("[data-falta-rotulo]");
          if (rotulo) rotulo.textContent = "Valor pago";
          el.textContent = "Tudo preenchido";
          var botaoPreencher = cartao.querySelector("[data-preencher]");
          if (botaoPreencher) botaoPreencher.hidden = true;
          // Quem estava no filtro "Sem valor pago" não fica com a lista vazia.
          if (estado.filtro === "sem-valor") setTimeout(function () { escolherFiltro("todos"); }, 1000);
        }
      } else if (chave === "falta_sub") {
        var c2 = el.closest("[data-card-falta]");
        el.textContent = totais[chave] || (c2 && c2.classList.contains("card-pronto") ? T("preços de venda completos") : "");
      } else {
        texto(el, totais[chave]);
      }
      if (chave === "lucro") {
        el.classList.remove("valor-positivo", "valor-negativo", "card-valor-texto");
        if (totais.lucro_classe) el.classList.add(totais.lucro_classe);
      }
    });
  }

  // Troca o texto e, se mudou, realça de leve (.acabou-de-mudar).
  // Aviso de "não salvou" ao lado do campo. O valor digitado continua no
  // campo (e o aviso de sair da página com valor não salvo continua valendo).
  function avisarFalha(aviso, r) {
    if (!aviso) return;
    aviso.removeAttribute("data-marca");
    aviso.classList.add("custo-erro");
    if (r.falha === "login") {
      aviso.textContent = "Seu login expirou. ";
      var entrar = document.createElement("a");
      entrar.href = aviso.closest("[data-login-url]") ? aviso.closest("[data-login-url]").getAttribute("data-login-url") : "/login";
      entrar.textContent = "Entrar de novo";
      aviso.appendChild(entrar);
      return;
    }
    aviso.textContent = r.falha === "rede"
      ? T("Sem conexão: não salvou. Tente de novo.")
      : r.falha === "pressa"
        ? T("Muitos valores em pouco tempo: espere alguns segundos e aperte Enter de novo.")
      : r.falha === "servidor"
        ? T("Não foi possível salvar agora. Tente de novo em instantes.")
        : (r.dados && r.dados.erro) || T("Não foi possível salvar. Tente de novo.");
    // Aba velha (saiu e entrou de novo) ou item que saiu em outra aba:
    // só recarregar resolve (revisão 2026-11-16).
    if (r.dados && r.dados.recarregar) {
      var recarregar = document.createElement("button");
      recarregar.type = "button";
      recarregar.className = "acao-texto";
      recarregar.textContent = T("Recarregar a página");
      recarregar.addEventListener("click", function () {
        liberarSaida = true;
        window.location.reload();
      });
      aviso.appendChild(recarregar);
    }
  }

  // "confira: bem acima do preço": tocar mostra o porquê.
  document.addEventListener("click", function (e) {
    var bt = e.target.closest && e.target.closest("button.confira");
    if (!bt) return;
    var explica = document.getElementById(bt.getAttribute("aria-controls"));
    if (!explica) return;
    var abrir = explica.hidden;
    explica.hidden = !abrir;
    bt.setAttribute("aria-expanded", abrir ? "true" : "false");
  });

  function texto(el, valor) {
    if (!el) return;
    var mudou = el.textContent.trim() !== String(valor).trim();
    el.textContent = valor;
    if (mudou && el.getAttribute("role") !== "status") realcar(el);
  }

  // Realces juntados num só quadro: ler offsetWidth em cada célula
  // recalculava a tabela inteira a cada linha, e trocar a meta numa conta
  // de 500 itens travava a página ~3 s (revisão 2026-11-16). Agora é um
  // recálculo só, para todas as células que mudaram.
  var aRealcar = [];
  function realcar(el) {
    if (aRealcar.push(el) > 1) return;
    window.requestAnimationFrame(function () {
      var lote = aRealcar; aRealcar = [];
      lote.forEach(function (e) { e.classList.remove("acabou-de-mudar"); });
      void document.body.offsetWidth; // reinicia a animação se mudar duas vezes
      lote.forEach(function (e) { e.classList.add("acabou-de-mudar"); });
    });
  }

  // Conta pequena (menos de 8 itens não tem a aba "Fora do inventário"):
  // "Ver quais" e ?filtro=fora (depois de "Devolver" ou "Desfazer venda")
  // destacam os itens fora e levam até o primeiro, se ele não estiver à
  // vista (revisão 16/11, rodada 3).
  (function () {
    if (document.querySelector('[data-conta-filtro="fora"]')) return;
    var linhas = document.querySelectorAll("tr.linha-fora");
    if (!linhas.length) return;
    var ir = function (focar) {
      if (selecionarNaGrade(linhas[0], false)) return;
      var reduzir = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      linhas[0].scrollIntoView({ block: "nearest", behavior: reduzir ? "auto" : "smooth" });
      Array.prototype.forEach.call(linhas, realcar);
      var alvo = focar && linhas[0].querySelector("a, input, button, summary");
      if (alvo) alvo.focus({ preventScroll: true });
    };
    var botao = document.querySelector("[data-ir-fora]");
    if (botao) { botao.hidden = false; botao.addEventListener("click", function () { ir(true); }); }
    var pedido = null;
    try { pedido = new URLSearchParams(window.location.search).get("filtro"); } catch (erro) { /* ignora */ }
    if (pedido === "fora") window.setTimeout(function () { ir(false); }, 0);
  })();

  // Remover pede confirmação (ação destrutiva, AGENTS.md). Sem JS o
  // formulário envia direto, como antes.
  // Com <dialog>, uma janela própria com o botão vermelho; sem ela, o
  // confirm() do navegador.
  var dialogo = document.getElementById("dialogo-remover");
  var formPendente = null;
  var botaoDeOrigem = null;
  if (dialogo && typeof dialogo.showModal === "function") {
    setupFocusTrap(dialogo, "button[value=remover]");
    dialogo.addEventListener("close", function () {
      var form = formPendente;
      formPendente = null;
      if (dialogo.returnValue === "remover" && form) {
        form.submit(); // submit() não dispara o evento: não reabre a janela
        return;
      }
      if (botaoDeOrigem) botaoDeOrigem.focus();
    });
    // Clique fora da janela (no fundo escuro) = cancelar.
    dialogo.addEventListener("click", function (e) {
      if (e.target === dialogo) dialogo.close("cancelar");
    });
  }

  document.addEventListener("submit", function (e) {
    var form = e.target;
    if (!form.classList || !form.classList.contains("form-remover")) return;
    var nome = form.getAttribute("data-nome") || "este item";
    e.preventDefault();
    if (dialogo && typeof dialogo.showModal === "function") {
      formPendente = form;
      botaoDeOrigem = form.querySelector("button");
      var alvo = dialogo.querySelector("[data-dialogo-nome]");
      if (alvo) alvo.textContent = nome;
      // Título, texto e botão próprios do form (ex.: item fora do
      // inventário, "Não quero de volta"); sem eles, os da página.
      ["titulo", "texto", "botao"].forEach(function (parte) {
        var el = dialogo.querySelector("[data-dialogo-" + parte + "]");
        if (!el) return;
        if (!el.hasAttribute("data-padrao")) el.setAttribute("data-padrao", el.textContent);
        el.textContent = form.getAttribute("data-dialogo-" + parte) || el.getAttribute("data-padrao");
      });
      dialogo.returnValue = "";
      dialogo.showModal();
      return;
    }
    if (window.confirm(form.getAttribute("data-confirmar") || T("Remover {nome} da sua lista? Se ele ainda estiver no seu inventário da Steam, volta na próxima atualização, sem o valor pago.", { nome: nome }))) {
      form.submit();
    }
  });

  // Enter no valor pago salva e leva ao próximo item sem valor, como numa
  // planilha (2026-11-15: com o inventário inteiro, eram vários campos
  // para clicar um a um). Sem próximo, o cursor sai do campo.
  document.addEventListener("keydown", function (e) {
    var campo = e.target;
    if (e.key !== "Enter" || !campo.classList || !campo.classList.contains("input-custo")) return;
    if (!campo.form || !campo.form.classList.contains("salva-sozinho")) return;
    normalizarValor(campo);
    if (campo.value.trim() === "") {
      // Apagou o número de um item que tinha valor: Enter tira o valor.
      if (campo.form.getAttribute("data-ultimo")) {
        e.preventDefault();
        if (campo.form.requestSubmit) campo.form.requestSubmit(); else campo.form.submit();
      }
      return;
    }
    if (!campo.checkValidity()) return; // deixa o navegador avisar
    e.preventDefault();
    if (campo.form.requestSubmit) campo.form.requestSubmit(); else campo.form.submit();
    var campos = Array.prototype.slice.call(document.querySelectorAll(".input-custo"));
    var depois = campos.slice(campos.indexOf(campo) + 1);
    var proximo = null;
    for (var i = 0; i < depois.length; i++) {
      var tr = depois[i].closest("tr");
      if (depois[i].value.trim() === "" && !(tr && tr.hidden)) { proximo = depois[i]; break; }
    }
    if (proximo) {
      proximo.focus();
    } else {
      campo.blur();
    }
  });

  // ↑ e ↓ no valor pago mudam de item (só os visíveis), como numa planilha.
  document.addEventListener("keydown", function (e) {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    var campo = e.target;
    if (!campo.classList || !campo.classList.contains("input-custo")) return;
    var campos = Array.prototype.slice.call(document.querySelectorAll(".input-custo")).filter(function (c) {
      var tr = c.closest("tr");
      return !(tr && tr.hidden);
    });
    var i = campos.indexOf(campo) + (e.key === "ArrowDown" ? 1 : -1);
    if (i < 0 || i >= campos.length) return;
    e.preventDefault();
    campos[i].focus();
    campos[i].select();
  });

  // Sair da página com um valor digitado e ainda não salvo (ou salvando)
  // pede confirmação ao navegador, em vez de perder o valor calado.
  var salvando = 0;
  function temPendente() {
    var pendente = salvando > 0;
    Array.prototype.forEach.call(document.querySelectorAll(".form-custo.salva-sozinho"), function (form) {
      var campo = form.querySelector(".input-custo");
      var v = campo ? campo.value.trim() : "";
      if (v !== "" && v !== form.getAttribute("data-ultimo")) pendente = true;
    });
    return pendente;
  }
  // "Recarregar a página" num aviso de falha: o valor já não pode ser
  // salvo daqui, então não pergunta "sair do site?".
  var liberarSaida = false;
  window.addEventListener("beforeunload", function (e) {
    if (!liberarSaida && temPendente()) { e.preventDefault(); e.returnValue = ""; }
  });

  // Com fetch, o valor pago salva sozinho: Enter ou ao sair do campo.
  if (window.fetch && window.FormData) {
    Array.prototype.forEach.call(document.querySelectorAll(".form-custo"), function (form) {
      form.classList.add("salva-sozinho");
      var campo = form.querySelector(".input-custo");
      if (campo) form.setAttribute("data-ultimo", campo.value);
    });
    document.addEventListener("change", function (e) {
      var campo = e.target;
      if (!campo.classList || !campo.classList.contains("input-custo") || !campo.form) return;
      normalizarValor(campo);
      if (campo.form.requestSubmit) campo.form.requestSubmit();
      else campo.form.submit();
    });
  }

  document.addEventListener("submit", function (e) {
    var form = e.target;
    if (!form.classList || !form.classList.contains("form-custo")) return;
    if (!window.fetch || !window.FormData) return;
    e.preventDefault();
    // Enter e "sair do campo" podem disparar juntos: o mesmo valor só
    // é enviado uma vez.
    var campo = form.querySelector(".input-custo");
    var valor = campo ? campo.value.trim() : "";
    var anterior = form.getAttribute("data-ultimo") || "";
    // Campo apagado num item que tinha valor: tira o valor pago.
    var limpar = valor === "" && anterior !== "";
    if ((valor === "" && !limpar) || valor === anterior) return;
    // Um envio por vez em cada linha: com a internet lenta, o 2º valor
    // podia chegar ao site antes do 1º, e a tela dizia "20,00 salvo ✓"
    // com 10,00 guardado (revisão 2026-11-16). O valor novo espera o
    // envio atual terminar e sai em seguida (só o último digitado).
    if (form.getAttribute("data-enviando")) {
      form.setAttribute("data-de-novo", "1");
      return;
    }
    form.setAttribute("data-enviando", "1");
    form.setAttribute("data-ultimo", valor);
    var dadosForm = new FormData(form);
    if (limpar) dadosForm.append("limpar", "1");
    salvando++;
    var linha = form.closest("tr");
    var aviso = form.querySelector(".custo-salvo");
    var botao = form.querySelector("button[type=submit]");
    if (botao) botao.disabled = true;
    form.setAttribute("aria-busy", "true");
    texto(aviso, "salvando…");
    // redirect "manual": login expirado responde com redirecionamento para
    // entrar (que vai à Steam); seguir daria erro de rede. Revisão
    // 2026-11-16: falha ao salvar fica na página, com o valor no campo e
    // um aviso ao lado -- antes caía no envio normal e saía da conta.
    fetch(form.action, {
      method: "POST",
      body: dadosForm,
      headers: { "Accept": "application/json" },
      credentials: "same-origin",
      redirect: "manual",
      keepalive: true
    }).then(function (resp) {
      if (resp.type === "opaqueredirect" || resp.status === 401 || resp.status === 403) return { falha: "login" };
      if (resp.status === 429) return { falha: "pressa" };
      if (resp.status === 409) return resp.json().then(function (dados) { return { dados: dados }; }, function () { return { falha: "servidor" }; });
      return resp.json().then(function (dados) {
        return { ok: resp.ok, dados: dados };
      }, function () { return { falha: "servidor" }; });
    }, function () { return { falha: "rede" }; }).then(function (r) {
      form.removeAttribute("aria-busy");
      if (r.falha || !r.ok || !r.dados || !r.dados.ok) {
        form.removeAttribute("data-ultimo");
        avisarFalha(aviso, r);
        if (campo) campo.focus(); // o erro aparece ao lado: foco no campo para corrigir
        return;
      }
      var d = r.dados;
      // Outro valor espera na fila: a resposta dele atualiza a linha.
      if (form.getAttribute("data-de-novo")) return;
      if (aviso) aviso.classList.remove("custo-erro");
      // "20" vira "20,00", como as outras linhas (nunca quando o campo foi limpo).
      if (!limpar && valor) {
        var numero = lerReais(valor);
        if (campo && isFinite(numero) && campo.value.trim() === valor) {
          campo.value = numero.toFixed(2).replace(".", ",");
          form.setAttribute("data-ultimo", campo.value);
        }
      }
      // "salvo ✓ · desfazer": volta ao valor de antes (ou a nenhum).
      if (aviso) {
        aviso.textContent = limpar ? "valor apagado " : "salvo ✓ ";
        var desfazer = document.createElement("button");
        desfazer.type = "button";
        desfazer.className = "botao-desfazer";
        desfazer.textContent = "desfazer";
        desfazer.addEventListener("click", function () {
          if (!campo) return;
          campo.value = anterior;
          if (form.requestSubmit) form.requestSubmit(); else form.submit();
          campo.focus();
        });
        aviso.appendChild(desfazer);
        var marca = String(Date.now());
        aviso.setAttribute("data-marca", marca);
        // Some depois de 15 s (eram 6 s, curto para quem lê devagar ou
        // usa leitor de tela) e nunca enquanto o mouse ou o foco estão
        // no "desfazer" (revisão 2026-11-16).
        var sumir = function () {
          if (aviso.getAttribute("data-marca") !== marca) return;
          if (aviso.matches(":hover") || aviso.contains(document.activeElement)) { setTimeout(sumir, 3000); return; }
          aviso.textContent = ""; aviso.removeAttribute("data-marca");
        };
        setTimeout(sumir, 15000);
      }
      if (linha) {
        texto(linha.querySelector('[data-campo="empate"]'), d.empate_fmt || "—");
        texto(linha.querySelector('[data-campo="alvo"]'), d.alvo_fmt || "—");
        var lucro = linha.querySelector('[data-campo="lucro"]');
        if (lucro) {
          texto(lucro.querySelector('[data-campo="lucro-valor"]'), d.lucro_fmt || "—");
          texto(lucro.querySelector('[data-campo="lucro-pct"]'), d.lucro_pct_fmt || "");
          lucro.classList.remove("valor-positivo", "valor-negativo");
          if (d.lucro_classe) lucro.classList.add(d.lucro_classe);
          var seloMeta = lucro.querySelector(".selo-meta-atingida");
          if (d.atingiu_meta) {
            if (!seloMeta) {
              seloMeta = document.createElement("span");
              seloMeta.className = "selo-meta-atingida";
              seloMeta.textContent = "na meta";
              lucro.appendChild(seloMeta);
            }
          } else if (seloMeta) {
            seloMeta.remove();
          }
        }
        var temCusto = d.has_cost !== undefined ? Boolean(d.has_cost) : Boolean(d.empate_fmt);
        if (temCusto) linha.classList.remove("linha-sem-custo");
        else linha.classList.add("linha-sem-custo");
        linha.setAttribute("data-empate", d.empate ? String(d.empate) : "");
        if (d.atingiu_meta !== undefined) {
          linha.setAttribute("data-meta-atingida", d.atingiu_meta ? "1" : "0");
        }
        if (d.gratis !== undefined) linha.setAttribute("data-gratis", d.gratis ? "1" : "0");
        titulosVenda(linha);
        if (d.venda !== undefined) {
          var v = d.venda || {};
          linha.setAttribute("data-venda", v.valor_fmt || "");
          linha.setAttribute("data-venda-copiar", v.copiar || "");
          linha.setAttribute("data-venda-texto", v.texto || "");
          var esp = v.esperar || {};
          linha.setAttribute("data-esperar", esp.valor_fmt || "");
          linha.setAttribute("data-esperar-copiar", esp.copiar || "");
          linha.setAttribute("data-esperar-texto", esp.texto || "");
        }
        if (d.adesivos) linha.setAttribute("data-adesivos", JSON.stringify(d.adesivos));
        var confira = linha.querySelector('[data-campo="confira"]');
        if (confira) {
          confira.textContent = d.confira || "";
          var explica = document.getElementById(confira.getAttribute("aria-controls"));
          if (explica && !d.confira) { explica.hidden = true; confira.setAttribute("aria-expanded", "false"); }
        }
        if (lucro && !d.lucro_classe) lucro.classList.add("celula-sem-valor");
        else if (lucro) lucro.classList.remove("celula-sem-valor");
      }
      atualizarTotais(d.totais);
      if (linha) {
        linha.setAttribute("data-lucro", d.lucro === null || d.lucro === undefined ? "" : String(d.lucro));
        // Contagens dos filtros mudam; a linha só some do filtro atual
        // depois de um instante, pra quem salvou ver o "salvo ✓".
        setTimeout(aplicar, estado.filtro === "todos" ? 0 : 900);
      }
    }).then(function () {
      salvando--;
    }, function () {
      // Rede caiu ou resposta inesperada: cai no envio normal (o próprio
      // envio leva o valor, então não conta como "não salvo").
      salvando--;
      form.removeAttribute("data-ultimo");
      if (campo) form.setAttribute("data-ultimo", campo.value.trim());
      form.submit();
    }).then(function () {
      if (botao) botao.disabled = false;
      form.removeAttribute("data-enviando");
      if (form.getAttribute("data-de-novo")) {
        form.removeAttribute("data-de-novo");
        if (form.requestSubmit) form.requestSubmit();
      }
    });
  });
  // "Informar quanto pagou" na página do item (?busca=nome): cursor no
  // campo do valor pago desse item (com 8+ itens a busca já filtrou).
  (function () {
    var pedida = "";
    try { pedida = new URLSearchParams(window.location.search).get("busca") || ""; } catch (erro) { return; }
    if (!pedida) return;
    var alvo = semAcento(pedida);
    var linha = Array.prototype.find.call(document.querySelectorAll("tr.linha-sem-custo"), function (tr) {
      return !tr.hidden && semAcento(tr.getAttribute("data-busca") || "").indexOf(alvo) !== -1;
    });
    var campo = linha && linha.querySelector(".input-custo");
    if (campo) { campo.focus({ preventScroll: true }); campo.scrollIntoView({ block: "center" }); }
  })();

  // "Vendi" (revisão 29, 16/11): janela com unidades e quanto o comprador
  // pagou (já com o preço de hoje) e a conta ao vivo. Sem <dialog>, o
  // formulário abre na própria linha (o <details>).
  var dialogoVendi = document.getElementById("dialogo-vendi");
  if (dialogoVendi && typeof dialogoVendi.showModal === "function") {
    setupFocusTrap(dialogoVendi, '[data-janela-vendi-qtd]');
    var formVendi = dialogoVendi.querySelector("[data-janela-vendi-form]");
    var campoQtd = formVendi.querySelector("[data-janela-vendi-qtd]");
    var campoPreco = formVendi.querySelector("[data-janela-vendi-preco]");
    var contaVendi = formVendi.querySelector("[data-janela-vendi-conta]");
    var campoRecebeu = formVendi.querySelector("[data-janela-vendi-recebeu]");
    var origemVendi = null;
    var custoVendi = null;
    var lerPreco = function () { return lerReais(campoPreco.value); };
    var contarVenda = function () {
      var preco = lerPreco();
      var qtd = Math.max(1, parseInt(campoQtd.value, 10) || 1);
      contaVendi.textContent = "";
      if (!isFinite(preco) || preco <= 0) return;
      var recebe = recebeDe(preco) * qtd;
      if (qtd > 1) {
        contaVendi.appendChild(document.createTextNode(T("Total recebido: ")));
        var forte = document.createElement("strong");
        forte.textContent = reais(recebe);
        contaVendi.appendChild(forte);
      }
      if (custoVendi !== null) {
        var lucro = recebe - custoVendi * qtd;
        contaVendi.appendChild(document.createTextNode((qtd > 1 ? " · " : "") + (lucro < 0 ? T("Prejuízo") : T("Lucro")) + ": "));
        var valor = document.createElement("strong");
        valor.className = lucro > 0 ? "valor-positivo" : lucro < 0 ? "valor-negativo" : "";
        valor.textContent = reais(Math.abs(lucro));
        contaVendi.appendChild(valor);
      }
    };
    document.addEventListener("click", function (e) {
      var resumo = e.target.closest && e.target.closest("details[data-vendi] > summary");
      if (!resumo) return;
      e.preventDefault();
      var d = resumo.parentNode;
      origemVendi = resumo;
      formVendi.setAttribute("action", d.getAttribute("data-vendi-acao"));
      formVendi.querySelector("[data-janela-vendi-lote]").value = d.getAttribute("data-vendi-lote") || "";
      dialogoVendi.setAttribute("data-nome-atual", d.getAttribute("data-vendi-nome") || "");
      var qtd = parseInt(d.getAttribute("data-vendi-qtd"), 10) || 1;
      campoQtd.max = String(qtd);
      campoQtd.value = String(qtd);
      formVendi.querySelector("[data-janela-vendi-qtd-campo]").hidden = qtd <= 1;
      formVendi.querySelector("[data-janela-vendi-de]").textContent = T("de {n}", { n: qtd });
      mostrarCada(formVendi, "[data-janela-vendi-cada]", qtd > 1);
      // Preço que vem preenchido (pedido do usuário, 16/11): quem anuncia
      // costuma usar o "Lucrar X%" recomendado na própria linha; sem valor
      // pago, o preço de hoje.
      var trVenda = d.closest("tr");
      var empateVenda = trVenda ? Number(trVenda.getAttribute("data-empate") || 0) : 0;
      var metaVenda = metaDe(trVenda);
      var dica = formVendi.querySelector("[data-janela-vendi-dica]");
      var anuncioVenda = d.getAttribute("data-vendi-anuncio");
      if (anuncioVenda) {
        campoPreco.value = anuncioVenda;
        if (dica) dica.textContent = T("Já vem o preço do seu anúncio. Corrija se vendeu por outro valor.");
      } else if (empateVenda > 0) {
        campoPreco.value = (Math.round(empateVenda * (1 + metaVenda / 100) * 100) / 100).toFixed(2).replace(".", ",");
        if (dica) dica.textContent = T("Já vem o preço para lucrar {meta}%, o que você escolheu neste item. Corrija se vendeu por outro valor.", { meta: metaVenda });
      } else {
        campoPreco.value = d.getAttribute("data-vendi-preco") || "";
        if (dica) dica.textContent = T("Já vem o preço de hoje. Corrija se vendeu por outro valor.");
      }
      var custo = d.getAttribute("data-vendi-custo");
      custoVendi = custo ? Number(custo) : null;
      doPagoVenda();
      mostrarPasso(1);
      dialogoVendi.showModal();
      campoRecebeu.focus();
      campoRecebeu.select();
    });
    campoQtd.addEventListener("input", contarVenda);
    var doPagoVenda = ligarValores(campoPreco, campoRecebeu, contarVenda);
    // Duas confirmações (pedido do usuário, 16/11): "Confirmar venda"
    // mostra o resumo; só o "Sim, vendi" envia.
    var passo1 = formVendi.querySelector("[data-janela-vendi-passo1]");
    var passo2 = formVendi.querySelector("[data-janela-vendi-passo2]");
    var confirmado = formVendi.querySelector("[data-janela-vendi-confirmado]");
    var tituloVenda = dialogoVendi.querySelector(".dialogo-titulo");
    var tituloOriginal = tituloVenda.innerHTML;
    var nomeVenda = function () { return dialogoVendi.getAttribute("data-nome-atual") || ""; };
    var preencher = function (sel, texto) {
      var el = formVendi.querySelector(sel);
      if (el) el.textContent = texto;
      return el;
    };
    var mostrarPasso = function (n) {
      passo1.hidden = n !== 1;
      passo2.hidden = n !== 2;
      confirmado.value = "";
      if (n === 1) {
        tituloVenda.innerHTML = tituloOriginal;
        var nomeEl = tituloVenda.querySelector("[data-janela-vendi-nome]");
        if (nomeEl) nomeEl.textContent = nomeVenda();
      }
    };
    formVendi.addEventListener("submit", function (e) {
      if (!passo2.hidden) { confirmado.value = "1"; normalizarValor(campoPreco); return; }
      e.preventDefault();
      var preco = lerPreco();
      if (!isFinite(preco) || preco <= 0) { campoPreco.focus(); return; }
      var qtd = Math.max(1, parseInt(campoQtd.value, 10) || 1);
      var recebe = recebeDe(preco) * qtd;
      tituloVenda.textContent = "Confirmar a venda?";
      var origem = origemVendi ? origemVendi.parentNode : null;
      var attr = function (n) { return origem ? origem.getAttribute(n) || "" : ""; };
      preencher("[data-resumo-item]", attr("data-vendi-nome-curto") || nomeVenda());
      var detalhe = [];
      if (attr("data-vendi-exterior")) detalhe.push(attr("data-vendi-exterior"));
      if (qtd > 1) detalhe.push(qtd + " unidades");
      preencher("[data-resumo-detalhe]", detalhe.join(" · "));
      var img = formVendi.querySelector("[data-resumo-icone]");
      var quadro = formVendi.querySelector("[data-resumo-icone-quadro]");
      quadro.className = "icone-item-quadro icone-item-quadro-compacto" + (attr("data-vendi-icone") ? " icone-item-quadro-com-imagem" : "") + (attr("data-vendi-raridade") ? " " + attr("data-vendi-raridade") : "");
      if (attr("data-vendi-icone")) { img.src = attr("data-vendi-icone"); img.hidden = false; } else { img.removeAttribute("src"); img.hidden = true; }
      preencher("[data-resumo-preco-rotulo]", qtd > 1 ? "O comprador pagou (cada)" : "O comprador pagou");
      preencher("[data-resumo-preco]", reais(preco));
      preencher("[data-resumo-recebe]", reais(recebe));
      preencher("[data-resumo-recebe-rotulo]", qtd > 1 ? T("Você recebe (total)") : T("Você recebe"));
      preencher("[data-resumo-pagou-rotulo]", qtd > 1 ? T("Você pagou (total)") : T("Você pagou"));
      formVendi.querySelector("[data-resumo-pagou-linha]").hidden = custoVendi === null;
      var linhaRes = formVendi.querySelector("[data-resumo-resultado-linha]");
      linhaRes.hidden = custoVendi === null;
      if (custoVendi !== null) {
        preencher("[data-resumo-pagou]", reais(custoVendi * qtd));
        var lucro = recebe - custoVendi * qtd;
        preencher("[data-resumo-resultado-rotulo]", lucro < 0 ? T("Prejuízo") : T("Lucro"));
        preencher("[data-resumo-resultado]", (lucro > 0 ? "+" : lucro < 0 ? "−" : "") + reais(Math.abs(lucro)));
        linhaRes.className = "resumo-venda-resultado" + (lucro > 0 ? " resultado-positivo" : lucro < 0 ? " resultado-negativo" : "");
      }
      mostrarPasso(2);
      tituloVenda.textContent = "Confirmar a venda?";
      formVendi.querySelector("[data-janela-vendi-sim]").focus();
    });
    formVendi.querySelector("[data-janela-vendi-voltar]").addEventListener("click", function () {
      mostrarPasso(1);
      campoRecebeu.focus();
    });
    formVendi.querySelector("[data-janela-vendi-cancelar]").addEventListener("click", function () { dialogoVendi.close(); });
    dialogoVendi.addEventListener("click", function (e) { if (e.target === dialogoVendi) dialogoVendi.close(); });
    dialogoVendi.addEventListener("close", function () { if (origemVendi) origemVendi.focus(); });
  }

  // "Anunciado por quanto?" (pedido do usuário, 16/11): marcar "Está
  // anunciado" ou "mudar preço" abre a janela, já com o preço "Lucrar X%"
  // da linha (ou o anunciado antes); "Salvar" envia o formulário da linha.
  // Desmarcar envia direto. Sem <dialog>, o campo aparece na linha.
  var dialogoAnuncio = document.getElementById("dialogo-anuncio");
  if (dialogoAnuncio && typeof dialogoAnuncio.showModal === "function") {
    setupFocusTrap(dialogoAnuncio, '[data-janela-anuncio-preco]');
    var formJanela = dialogoAnuncio.querySelector("[data-janela-anuncio-form]");
    var campoAnuncio = formJanela.querySelector("[data-janela-anuncio-preco]");
    var contaAnuncio = formJanela.querySelector("[data-janela-anuncio-conta]");
    var dicaAnuncio = formJanela.querySelector("[data-janela-anuncio-dica]");
    var campoRecebe = formJanela.querySelector("[data-janela-anuncio-recebe]");
    var vazioAnuncio = formJanela.querySelector("[data-janela-anuncio-vazio]");
    var campoQtdAnuncio = formJanela.querySelector("[data-janela-anuncio-qtd]");
    var formLinha = null;
    var origemAnuncio = null;
    var lerAnuncio = function () { return lerReais(campoAnuncio.value); };
    var contarAnuncio = function () {
      contaAnuncio.textContent = "";
      var preco = lerAnuncio();
      if (!formLinha || !isFinite(preco) || preco <= 0) return;
      var recebe = recebeDe(preco);
      var custo = formLinha.getAttribute("data-anuncio-custo");
      if (custo) {
        var lucro = recebe - Number(custo);
        contaAnuncio.appendChild(document.createTextNode((lucro < 0 ? T("Prejuízo se vender: ") : T("Lucro se vender: "))));
        var valor = document.createElement("strong");
        valor.className = lucro > 0 ? "valor-positivo" : lucro < 0 ? "valor-negativo" : "";
        valor.textContent = reais(Math.abs(lucro));
        contaAnuncio.appendChild(valor);
        if (Number(campoQtdAnuncio.max) > 1) contaAnuncio.appendChild(document.createTextNode(T(" cada")));
      }
    };
    var abrirAnuncio = function (form, origem) {
      formLinha = form;
      origemAnuncio = origem;
      formJanela.querySelector("[data-janela-anuncio-nome]").textContent = form.getAttribute("data-anuncio-nome") || "";
      // Item ainda no inventário (30/12): quantas unidades anunciou.
      var qtdLinha = form.querySelector("[data-anuncio-qtd]");
      var qtdMax = qtdLinha ? Number(qtdLinha.getAttribute("data-anuncio-qtd")) || 1 : 1;
      campoQtdAnuncio.max = String(qtdMax);
      campoQtdAnuncio.value = String(qtdMax);
      formJanela.querySelector("[data-janela-anuncio-qtd-campo]").hidden = qtdMax <= 1;
      formJanela.querySelector("[data-janela-anuncio-de]").textContent = T("de {n}", { n: qtdMax });
      mostrarCada(formJanela, "[data-janela-anuncio-cada]", qtdMax > 1);
      var atual = form.getAttribute("data-anuncio-atual");
      vazioAnuncio.hidden = !!atual;
      var tr = form.closest("tr");
      var empate = tr ? Number(tr.getAttribute("data-empate") || 0) : 0;
      var meta = metaDe(tr);
      if (atual) {
        campoAnuncio.value = atual;
        dicaAnuncio.textContent = T("O preço que você informou antes. Mude se alterou o anúncio.");
      } else if (empate > 0) {
        campoAnuncio.value = (Math.round(empate * (1 + meta / 100) * 100) / 100).toFixed(2).replace(".", ",");
        dicaAnuncio.textContent = T("Já vem o preço para lucrar {meta}%, o que você escolheu neste item. Corrija se anunciou por outro valor.", { meta: meta });
      } else {
        campoAnuncio.value = form.getAttribute("data-anuncio-preco-hoje") || "";
        dicaAnuncio.textContent = T("Já vem o preço de hoje. Corrija se anunciou por outro valor.");
      }
      doPagoAnuncio();
      dialogoAnuncio.showModal();
      campoAnuncio.focus();
      campoAnuncio.select();
    };
    Array.prototype.forEach.call(document.querySelectorAll("form[data-anuncio]"), function (form) {
      var caixa = form.querySelector('input[name="anunciado"]');
      var mudar = form.querySelector("[data-mudar-anuncio]");
      if (mudar) {
        mudar.hidden = false;
        mudar.addEventListener("click", function () { abrirAnuncio(form, mudar); });
      }
      if (!caixa) return;
      caixa.addEventListener("click", function (e) {
        if (caixa.checked) {
          // Ia marcar: fica desmarcada até "Salvar".
          e.preventDefault();
          abrirAnuncio(form, caixa);
        } else {
          form.submit();
        }
      });
    });
    var doPagoAnuncio = ligarValores(campoAnuncio, campoRecebe, contarAnuncio);
    formJanela.addEventListener("submit", function (e) {
      e.preventDefault();
      var preco = lerAnuncio();
      // Sem valor (30/12): quem não lembra só marca que anunciou.
      var semValor = !vazioAnuncio.hidden && !campoAnuncio.value.trim() && !campoRecebe.value.trim();
      if (!formLinha || (!semValor && (!isFinite(preco) || preco <= 0))) { campoAnuncio.focus(); return; }
      var campoPrecoAnuncio = formLinha.querySelector('input[name="anuncio_preco"]');
      if (!campoPrecoAnuncio) {
        campoPrecoAnuncio = document.createElement("input");
        campoPrecoAnuncio.type = "hidden";
        campoPrecoAnuncio.name = "anuncio_preco";
        formLinha.appendChild(campoPrecoAnuncio);
      }
      var qtdForm = formLinha.querySelector("[data-anuncio-qtd]");
      if (qtdForm) qtdForm.value = campoQtdAnuncio.value;
      campoPrecoAnuncio.value = semValor ? "" : preco.toFixed(2).replace(".", ",");
      var caixaAnunciado = formLinha.querySelector('input[name="anunciado"]');
      if (caixaAnunciado) caixaAnunciado.checked = true;
      origemAnuncio = null;
      dialogoAnuncio.close();
      formLinha.submit();
    });
    formJanela.querySelector("[data-janela-anuncio-cancelar]").addEventListener("click", function () { dialogoAnuncio.close(); });
    dialogoAnuncio.addEventListener("click", function (e) { if (e.target === dialogoAnuncio) dialogoAnuncio.close(); });
    dialogoAnuncio.addEventListener("close", function () { if (origemAnuncio) origemAnuncio.focus(); });
  }
})();

// Sugestões de nome ao digitar (pedido 17/11): Watchlist e
// "Adicionar um item à mão" pedem o nome exato do Mercado, em inglês.
// Enquanto a pessoa digita (em português ou inglês), /api/sugestoes
// devolve até 8 nomes do catálogo do próprio site, com o preço de hoje.
(function () {
  var campos = document.querySelectorAll("input[data-sugerir]");
  if (!campos.length || !window.fetch) return;
  var lista = document.getElementById("sugestoes-itens");
  if (!lista) {
    lista = document.createElement("datalist");
    lista.id = "sugestoes-itens";
    document.body.appendChild(lista);
  }
  var vistos = {};
  var espera = null;
  var ultima = "";
  function reais(v) { return v.toFixed(2).replace(".", ","); }
  function buscar(campo) {
    var q = campo.value.trim();
    if (q.length < 2 || q === ultima || vistos[q]) return;
    ultima = q;
    fetch("/api/sugestoes?q=" + encodeURIComponent(q), { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : []; })
      .then(function (itens) {
        if (campo.value.trim() !== q) return; // a pessoa já digitou outra coisa
        lista.textContent = "";
        itens.forEach(function (it) {
          vistos[it.nome] = true;
          var op = document.createElement("option");
          op.value = it.nome;
          op.label = (it.nome_pt !== it.nome ? it.nome_pt : "") +
            (typeof it.preco === "number" ? (it.nome_pt !== it.nome ? " · " : "") + "R$ " + reais(it.preco) : "");
          lista.appendChild(op);
        });
      })
      .catch(function () { /* sem sugestão: o campo continua livre */ });
  }
  function ligar(campo) {
    campo.setAttribute("list", "sugestoes-itens");
    campo.addEventListener("input", function () {
      if (vistos[campo.value]) return;
      clearTimeout(espera);
      espera = setTimeout(function () { buscar(campo); }, 250);
    });
  }
  Array.prototype.forEach.call(campos, ligar);
})();

// Grade visual estilo Steam + Painel lateral de detalhes (Inspector) em /conta (15/12)
(function () {
  var vitrine = document.querySelector("[data-conta-vitrine]");
  var grade = document.querySelector("[data-conta-grade]");
  var insp = document.querySelector("[data-conta-inspector]");
  var tabelaWrap = document.querySelector(".conta-tabela-wrap");
  var corpoTabela = document.querySelector(".tabela-conta tbody");
  if (!vitrine || !grade || !insp || !tabelaWrap || !corpoTabela) return;

  vitrine.hidden = false;
  tabelaWrap.hidden = true;
  var comoLer = document.querySelector("details.como-ler");
  if (comoLer) comoLer.hidden = true;

  var elNome = insp.querySelector("[data-insp-nome]");
  var elDesgaste = insp.querySelector("[data-insp-desgaste]");
  var elBadge = insp.querySelector("[data-insp-badge]");
  var elLink = insp.querySelector("[data-insp-link]");
  var elPalco = insp.querySelector("[data-insp-palco]");
  var elNota = insp.querySelector("[data-insp-nota]");
  var elImg = insp.querySelector("[data-insp-img]");
  var elCustoForm = insp.querySelector("[data-insp-custo-form]");
  var elCustoLabel = insp.querySelector("[data-insp-custo-label]");
  var elCustoInput = insp.querySelector("[data-insp-custo-input]");
  var elStatus = insp.querySelector("[data-insp-status]");
  var elVale = insp.querySelector("[data-insp-vale]");
  var elValeSub = insp.querySelector("[data-insp-vale-sub]");
  var elMeta = insp.querySelector("[data-insp-meta]");
  var elEmpate = insp.querySelector("[data-insp-empate]");
  var elAlvo = insp.querySelector("[data-insp-alvo]");
  var elAcoes = insp.querySelector("[data-insp-acoes]");
  var btnGratis = insp.querySelector("[data-insp-gratis]");
  var elMetas = insp.querySelector("[data-insp-metas]");
  var btnAnunciado = insp.querySelector('[data-insp-acao="anunciado"]');
  var btnVendi = insp.querySelector('[data-insp-acao="vendi"]');
  var btnRemover = insp.querySelector('[data-insp-acao="remover"]');

  var T = window.lodoutContaT;
  var elDividir = insp.querySelector("[data-insp-dividir]");
  var btnDividir = insp.querySelector("[data-dividir-abrir]");
  var formDividir = insp.querySelector("[data-dividir-form]");
  var elLinhas = insp.querySelector("[data-dividir-linhas]");
  var elDividirStatus = insp.querySelector("[data-dividir-status]");
  var btnMais = insp.querySelector("[data-dividir-mais]");
  var btnJuntar = insp.querySelector("[data-insp-juntar]");
  var rotuloJuntar = btnJuntar ? btnJuntar.textContent : "";

  var tilePorIdx = {};
  Array.prototype.forEach.call(grade.querySelectorAll("[data-conta-tile]"), function (t) {
    tilePorIdx[t.getAttribute("data-conta-tile")] = t;
  });

  var idxAtual = null;
  function metaDe(tr) { return Number(tr.getAttribute("data-meta")) || 20; }

  function trDoIdx(idx) {
    return corpoTabela.querySelector('tr[data-conta-idx="' + idx + '"]');
  }

  function atualizarInspector(idx) {
    var tr = trDoIdx(idx);
    var tile = tilePorIdx[idx];
    if (!tr || !tile) return;
    idxAtual = idx;
    Array.prototype.forEach.call(grade.querySelectorAll(".conta-tile-selecionado"), function (t) {
      t.classList.remove("conta-tile-selecionado");
      t.setAttribute("aria-selected", "false");
    });
    tile.classList.add("conta-tile-selecionado");
    tile.setAttribute("aria-selected", "true");

    var linkItem = tr.querySelector(".link-item");
    if (elNome) elNome.textContent = linkItem ? linkItem.textContent.trim() : "";
    if (elLink && linkItem) elLink.href = linkItem.getAttribute("href") || "#";
    var ext = tr.querySelector(".item-exterior");
    var qtd = Number(tr.getAttribute("data-qtd") || 1);
    if (elDesgaste) {
      var partes = [];
      if (ext && ext.textContent.trim()) partes.push(ext.textContent.trim());
      if (qtd > 1) partes.push("×" + qtd);
      elDesgaste.textContent = partes.join(" · ");
    }
    if (elBadge) {
      var etiqAnunc = tr.querySelector(".item-etiqueta-anunciado");
      var etiqFora = tr.querySelector(".item-etiqueta-fora");
      elBadge.className = "conta-insp-badge";
      if (etiqAnunc && etiqAnunc.textContent.trim()) {
        elBadge.textContent = etiqAnunc.textContent.trim();
        elBadge.classList.add("is-anunciado");
        elBadge.hidden = false;
      } else if (etiqFora && etiqFora.textContent.trim()) {
        elBadge.textContent = etiqFora.textContent.trim();
        elBadge.classList.add("is-fora");
        elBadge.hidden = false;
      } else {
        elBadge.textContent = "";
        elBadge.hidden = true;
      }
    }
    if (elCustoLabel) {
      elCustoLabel.textContent = qtd > 1
        ? (elCustoLabel.getAttribute("data-label-lote") || elCustoLabel.textContent)
        : (elCustoLabel.getAttribute("data-label-unico") || elCustoLabel.textContent);
      if (elCustoInput) elCustoInput.setAttribute("aria-label", elCustoLabel.textContent);
    }

    var tileImg = tile.querySelector(".conta-tile-img");
    if (elImg) {
      if (tileImg && tileImg.getAttribute("src")) {
        elImg.src = tileImg.getAttribute("src");
        elImg.hidden = false;
      } else {
        elImg.hidden = true;
      }
    }
    if (elPalco) {
      elPalco.className = "conta-insp-palco";
      Array.prototype.forEach.call(tile.classList, function (c) {
        if (c.indexOf("raridade-") === 0) elPalco.classList.add(c);
      });
    }
    if (elNota) {
      var tileNota = tile.querySelector(".conta-tile-nota");
      elNota.innerHTML = tileNota ? tileNota.outerHTML : "";
    }

    var inputReal = tr.querySelector(".input-custo");
    if (elCustoInput) elCustoInput.value = inputReal ? inputReal.value : "";
    if (elStatus) elStatus.textContent = "";
    // "Veio de graça" (30/12): custo zero não tem empate nem meta de lucro.
    var gratis = tr.getAttribute("data-gratis") === "1";
    if (btnGratis) {
      btnGratis.setAttribute("aria-pressed", gratis ? "true" : "false");
      // Já tem valor pago: some, para um toque sem querer não apagar o valor.
      btnGratis.hidden = !gratis && Boolean(inputReal && inputReal.value.trim());
    }
    if (elMetas) elMetas.hidden = gratis;

    var celVale = tr.querySelectorAll("td")[2];
    if (elVale && celVale) {
      var unid = celVale.querySelector(".valor-unidade");
      var tot = celVale.querySelector(".valor-total");
      if (unid) {
        elVale.textContent = unid.textContent.trim();
        if (elValeSub) elValeSub.textContent = tot ? tot.textContent.trim() : "";
      } else {
        var cloneV = celVale.cloneNode(true);
        var buf = cloneV.querySelector(".conta-row-buff");
        if (buf) buf.remove();
        elVale.textContent = cloneV.textContent.trim() || "—";
        if (elValeSub) elValeSub.textContent = "";
      }
    }

    if (elMeta && document.activeElement !== elMeta) elMeta.value = String(metaDe(tr));

    // Preço de outro dia: o painel não diz "hoje", nem a data (30/12).
    var precoAntigo = tr.hasAttribute("data-preco-antigo");
    Array.prototype.forEach.call(insp.querySelectorAll("[data-insp-rotulo]"), function (r) {
      r.textContent = precoAntigo ? r.getAttribute("data-antigo") : r.getAttribute("data-insp-rotulo");
    });

    var elVenda = insp.querySelector("[data-insp-venda]");
    if (elVenda) {
      var venda = tr.getAttribute("data-venda") || "";
      var txtVenda = elVenda.querySelector("[data-insp-venda-texto]");
      elVenda.classList.toggle("sem-valor", !venda);
      elVenda.querySelector("[data-insp-venda-val]").textContent = venda;
      elVenda.querySelector("[data-insp-copiar]").hidden = !venda;
      txtVenda.textContent = venda ? tr.getAttribute("data-venda-texto")
        : txtVenda.getAttribute(Number(tr.getAttribute("data-valor")) > 0 ? "data-sem-historico" : "data-sem-preco");
      var esperar = tr.getAttribute("data-esperar") || "";
      elVenda.querySelector("[data-insp-esperar]").hidden = !esperar;
      elVenda.querySelector("[data-insp-esperar-val]").textContent = esperar;
      elVenda.querySelector("[data-insp-esperar-texto]").textContent = tr.getAttribute("data-esperar-texto") || "";
      var tileVenda = tile.querySelector("[data-tile-venda]");
      var tileOutra = tile.querySelector("[data-tile-outra]");
      if (tileVenda && tileOutra && !tileOutra.hasAttribute("data-anunciado")) {
        var falta = tr.classList.contains("linha-sem-custo");
        var temEmpate = !falta && Number(tr.getAttribute("data-empate") || 0) > 0;
        tileVenda.hidden = !venda;
        tileVenda.querySelector("strong").textContent = venda;
        tileOutra.hidden = Boolean(venda) || (!falta && !temEmpate);
        tileOutra.querySelector("span").textContent = tileOutra.getAttribute(falta ? "data-falta" : "data-empatar");
        tileOutra.querySelector("strong").textContent = temEmpate
          ? tr.querySelector('[data-campo="empate"]').textContent.trim() : "";
      }
    }

    mostrarAdesivos(tr);

    var celVenda = tr.querySelectorAll("td")[4];
    var botoesCopiar = celVenda ? celVenda.querySelectorAll(".copiar-preco") : [];
    var txtEmp = botoesCopiar[0] ? (botoesCopiar[0].getAttribute("data-copiar-preco") || botoesCopiar[0].textContent.trim()) : "";
    var txtAlv = botoesCopiar[1] ? (botoesCopiar[1].getAttribute("data-copiar-preco") || botoesCopiar[1].textContent.trim()) : "";
    // Sem valor pago não há conta a copiar (24/12: aparecia "R$ —" com o
    // botão "Copiar" ao lado): diz o que falta e esconde o botão.
    [[elEmpate, txtEmp, "empate"], [elAlvo, txtAlv, "alvo"]].forEach(function (p) {
      if (!p[0]) return;
      var tem = /\d/.test(p[1]);
      p[0].textContent = tem ? (p[1].indexOf("R$") === 0 ? p[1] : "R$ " + p[1]) : (p[0].getAttribute("data-sem-valor") || "—");
      p[0].classList.toggle("sem-valor", !tem);
      var botao = insp.querySelector('[data-insp-copiar="' + p[2] + '"]');
      if (botao) botao.hidden = !tem;
    });

    prepararDividir(tr);

    var formAnunc = tr.querySelector("form.form-anunciado");
    var cbAnunc = formAnunc ? formAnunc.querySelector('input[type="checkbox"]') : null;
    if (btnAnunciado) {
      btnAnunciado.hidden = !formAnunc;
      if (cbAnunc) {
        btnAnunciado.textContent = btnAnunciado.getAttribute(cbAnunc.checked ? "data-marcado" : "data-marcar");
        btnAnunciado.classList.toggle("is-ativo", !!cbAnunc.checked);
        btnAnunciado.setAttribute("aria-pressed", cbAnunc.checked ? "true" : "false");
      }
    }
    var detVendi = tr.querySelector("details.vendi");
    if (btnVendi) btnVendi.hidden = !detVendi;
    var formRemover = tr.querySelector("form.form-remover");
    if (btnRemover) btnRemover.hidden = !formRemover;
    if (elAcoes) {
      elAcoes.hidden = !formAnunc && !detVendi && !formRemover;
    }
  }

  function sincronizarGrade() {
    var trs = corpoTabela.querySelectorAll("tr.linha-posicao");
    var primeiroVisivel = null;
    var atualVisivel = false;
    Array.prototype.forEach.call(trs, function (tr) {
      var idx = tr.getAttribute("data-conta-idx");
      var tile = tilePorIdx[idx];
      if (!tile) return;
      tile.hidden = tr.hidden;
      grade.appendChild(tile);
      if (!tr.hidden) {
        if (primeiroVisivel === null) primeiroVisivel = idx;
        if (idx === idxAtual) atualVisivel = true;
      }
    });
    if (!atualVisivel && primeiroVisivel !== null) {
      atualizarInspector(primeiroVisivel);
    } else if (idxAtual !== null) {
      atualizarInspector(idxAtual);
    }
  }

  grade.addEventListener("click", function (e) {
    var tile = e.target.closest("[data-conta-tile]");
    if (!tile) return;
    atualizarInspector(tile.getAttribute("data-conta-tile"));
    abrirPainel();
  });

  // Celular e tablet: os detalhes abrem por cima, numa folha que sobe de
  // baixo (popover nativo: Esc e toque fora fecham). Antes ficavam depois da
  // lista inteira, e a pessoa perdia o lugar a cada item.
  var telaPequena = window.matchMedia("(max-width: 960px)");
  var btnFechar = insp.querySelector("[data-insp-fechar]");
  function folhaAberta() { return insp.hasAttribute("popover") && insp.matches(":popover-open"); }
  function abrirPainel() {
    if (!insp.hasAttribute("popover") || folhaAberta()) return;
    insp.showPopover();
    insp.scrollTop = 0;
    if (btnFechar) btnFechar.focus({ preventScroll: true });
  }
  function ajustarPainel() {
    if (!insp.showPopover) return;
    if (telaPequena.matches) {
      insp.setAttribute("popover", "auto");
      insp.setAttribute("role", "dialog");
    } else {
      if (folhaAberta()) insp.hidePopover();
      insp.removeAttribute("popover");
      insp.removeAttribute("role");
    }
    if (btnFechar) btnFechar.hidden = !telaPequena.matches;
  }
  ajustarPainel();
  if (telaPequena.addEventListener) telaPequena.addEventListener("change", ajustarPainel);
  if (btnFechar) btnFechar.addEventListener("click", function () { insp.hidePopover(); });
  insp.addEventListener("toggle", function (e) {
    // Fechou: o foco volta para o item, sem mexer na rolagem.
    if (e.newState !== "closed" || document.querySelector("dialog[open]")) return;
    var ativo = document.activeElement;
    if (ativo && ativo !== document.body && !insp.contains(ativo)) return;
    if (tilePorIdx[idxAtual]) tilePorIdx[idxAtual].focus({ preventScroll: true });
  });
  // O toque que fecha não pode abrir o item que está atrás.
  var fechandoPorFora = false;
  document.addEventListener("pointerdown", function (e) {
    fechandoPorFora = folhaAberta() && !insp.contains(e.target);
  }, true);
  // Nem pôr o foco no que está atrás.
  document.addEventListener("mousedown", function (e) {
    if (fechandoPorFora) e.preventDefault();
  }, true);
  document.addEventListener("click", function (e) {
    if (!fechandoPorFora) return;
    fechandoPorFora = false;
    e.preventDefault();
    e.stopPropagation();
    if (folhaAberta()) insp.hidePopover();
  }, true);

  document.addEventListener("conta:selecionar", function (e) {
    var idx = e.detail && e.detail.idx;
    if (!tilePorIdx[idx]) return;
    atualizarInspector(idx);
    abrirPainel();
    if (!folhaAberta()) {
      var reduzir = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      tilePorIdx[idx].scrollIntoView({ block: "center", behavior: reduzir ? "auto" : "smooth" });
    }
    if (e.detail.campo && elCustoInput) elCustoInput.focus({ preventScroll: true });
    else if (!folhaAberta()) tilePorIdx[idx].focus({ preventScroll: true });
  });

  grade.addEventListener("keydown", function (e) {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    var visiveis = Array.prototype.filter.call(grade.querySelectorAll("[data-conta-tile]"), function (t) { return !t.hidden; });
    if (!visiveis.length) return;
    var pos = visiveis.findIndex(function (t) { return t.getAttribute("data-conta-tile") === idxAtual; });
    if (pos === -1) pos = 0;
    var prox = e.key === "ArrowRight" ? Math.min(visiveis.length - 1, pos + 1) : Math.max(0, pos - 1);
    if (prox !== pos) {
      e.preventDefault();
      var alvo = visiveis[prox];
      atualizarInspector(alvo.getAttribute("data-conta-tile"));
      alvo.focus();
    }
  });

  if (elMeta) {
    var avisarMeta = function (detalhe) { document.dispatchEvent(new CustomEvent("conta:meta", { detail: detalhe })); };
    var lerMeta = function () {
      var v = Number(elMeta.value.replace(/\D/g, ""));
      return v >= 1 && v <= 500 ? v : 0;
    };
    elMeta.addEventListener("input", function () {
      var tr = trDoIdx(idxAtual), meta = lerMeta();
      if (!tr || !meta) return;
      avisarMeta({ tr: tr, meta: meta });
      atualizarInspector(idxAtual);
    });
    elMeta.addEventListener("change", function () {
      var tr = trDoIdx(idxAtual), idx = idxAtual;
      if (!tr) return;
      // Vazio ou fora do limite: volta ao número que valia.
      if (!lerMeta()) { elMeta.value = String(metaDe(tr)); return; }
      elMeta.value = String(metaDe(tr));
      avisarMeta({ tr: tr, salvar: function (msg) {
        if (idxAtual === idx && elStatus) elStatus.textContent = msg;
      } });
    });
    elMeta.addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); elMeta.blur(); }
    });
    elMeta.addEventListener("focus", function () { elMeta.select(); });
  }

  if (elCustoForm) {
    elCustoForm.addEventListener("submit", function (e) {
      e.preventDefault();
      if (idxAtual === null) return;
      var tr = trDoIdx(idxAtual);
      if (!tr) return;
      var formReal = tr.querySelector(".form-custo");
      var inputReal = formReal ? formReal.querySelector(".input-custo") : null;
      if (!formReal || !inputReal) return;
      inputReal.value = elCustoInput ? elCustoInput.value.trim() : "";
      if (elStatus) elStatus.textContent = "salvando…";
      formReal.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
      // Espera o envio terminar (até 15 s): com a internet lenta, o painel
      // voltava a mostrar o valor de antes (30/12).
      var idxSalvo = idxAtual, inicio = Date.now();
      (function conferir() {
        if (formReal.getAttribute("data-enviando") && Date.now() - inicio < 15000) { setTimeout(conferir, 120); return; }
        atualizarInspector(idxAtual);
        var avisoReal = formReal.querySelector(".custo-salvo");
        if (idxAtual === idxSalvo && elStatus && avisoReal) {
          var primeiro = avisoReal.firstChild; // sem o "desfazer", que é um botão
          elStatus.textContent = primeiro ? primeiro.textContent.trim() : "";
        }
      })();
    });
    if (btnGratis) {
      btnGratis.addEventListener("click", function () {
        var marcado = btnGratis.getAttribute("aria-pressed") === "true";
        elCustoInput.value = marcado ? "" : "0";
        elCustoForm.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
      });
    }
  }

  Array.prototype.forEach.call(insp.querySelectorAll("[data-insp-copiar]"), function (btn) {
    btn.addEventListener("click", function () {
      var qual = btn.getAttribute("data-insp-copiar");
      var alvo = qual === "empate" ? elEmpate : elAlvo;
      var limpo = alvo ? (alvo.textContent || "").replace(/[^0-9,.]/g, "") : "";
      if (qual === "venda" || qual === "esperar") {
        var trVenda = idxAtual !== null ? trDoIdx(idxAtual) : null;
        limpo = trVenda ? trVenda.getAttribute("data-" + qual + "-copiar") : "";
      }
      if (!limpo || !(navigator.clipboard && navigator.clipboard.writeText)) return;
      navigator.clipboard.writeText(limpo).then(function () {
        var orig = btn.textContent;
        btn.textContent = "Copiado ✓";
        btn.classList.add("is-copiado");
        setTimeout(function () {
          btn.textContent = orig;
          btn.classList.remove("is-copiado");
        }, 1300);
      }).catch(function () {});
    });
  });

  if (btnAnunciado) {
    btnAnunciado.addEventListener("click", function () {
      var tr = idxAtual !== null ? trDoIdx(idxAtual) : null;
      var cb = tr ? tr.querySelector('form.form-anunciado input[type="checkbox"]') : null;
      if (cb) cb.click();
    });
  }
  if (btnVendi) {
    btnVendi.addEventListener("click", function () {
      var tr = idxAtual !== null ? trDoIdx(idxAtual) : null;
      var sum = tr ? tr.querySelector("details.vendi > summary") : null;
      if (sum) sum.click();
    });
  }
  if (btnRemover) {
    btnRemover.addEventListener("click", function () {
      var tr = idxAtual !== null ? trDoIdx(idxAtual) : null;
      var btnReal = tr ? tr.querySelector("form.form-remover button[type='submit']") : null;
      if (btnReal) btnReal.click();
    });
  }

  // Mesmo item, valores pagos diferentes (31/12, pedido do usuário): antes só
  // existia na tabela, que está escondida desde 15/12.
  var UM_POR_UM = 10;
  function linhaDividir(numero, qtd, valor) {
    var linha = document.createElement("div");
    linha.className = "conta-dividir-linha";
    var umPorUm = numero > 0;
    var q = document.createElement("input");
    q.name = "qtd";
    q.type = umPorUm ? "hidden" : "text";
    q.value = qtd;
    var nome = document.createElement("span");
    nome.className = "conta-dividir-nome";
    nome.textContent = umPorUm ? T("Unidade {n}", { n: numero }) : T("un. por");
    if (!umPorUm) {
      q.className = "conta-insp-custo-input conta-dividir-qtd";
      q.inputMode = "numeric";
      q.autocomplete = "off";
      q.setAttribute("aria-label", T("Quantas unidades"));
      linha.appendChild(q);
      linha.appendChild(nome);
    } else {
      linha.appendChild(nome);
      linha.appendChild(q);
    }
    var v = document.createElement("input");
    v.name = "valor";
    v.type = "text";
    v.className = "conta-insp-custo-input";
    v.inputMode = "decimal";
    v.autocomplete = "off";
    v.placeholder = "R$";
    v.value = valor || "";
    v.setAttribute("aria-label", umPorUm
      ? T("Quanto pagou na unidade {n}, em reais", { n: numero })
      : T("Quanto pagou em cada uma, em reais"));
    linha.appendChild(v);
    elLinhas.appendChild(linha);
    return v;
  }
  // Aberto, o campo de um valor só sai da vista: vale o que for separado.
  function mostrarDividir(abrir) {
    formDividir.hidden = !abrir;
    if (elCustoForm) elCustoForm.hidden = abrir;
    btnDividir.setAttribute("aria-expanded", abrir ? "true" : "false");
    btnDividir.textContent = btnDividir.getAttribute(abrir ? "data-fechar" : "data-abrir");
  }
  // Adesivos colados (02/01/2027): um bloco por conjunto, com o preço de cada
  // um solto. Só texto (textContent): o nome vem do inventário da Steam.
  function mostrarAdesivos(tr) {
    var caixa = insp.querySelector("[data-insp-adesivos]");
    if (!caixa) return;
    var grupos = [];
    try { grupos = JSON.parse(tr.getAttribute("data-adesivos") || "[]"); } catch (e) { grupos = []; }
    var lista = caixa.querySelector("[data-adesivos-lista]");
    lista.textContent = "";
    caixa.hidden = !grupos.length;
    if (!grupos.length) return;
    function cria(tag, classe, texto) {
      var el = document.createElement(tag);
      if (classe) el.className = classe;
      if (texto) el.textContent = texto;
      return el;
    }
    var semEfeito = true;
    grupos.forEach(function (g) {
      if (!g.sem_efeito) semEfeito = false;
      var bloco = cria("div", "conta-insp-adesivos-grupo");
      var topo = cria("div", "conta-insp-venda-topo");
      topo.appendChild(cria("span", "conta-insp-meta-rotulo", g.titulo));
      if (g.valor_fmt) {
        topo.appendChild(cria("strong", "conta-insp-venda-val", g.valor_fmt));
        var btn = cria("button", "conta-insp-copiar", caixa.getAttribute("data-copiar"));
        btn.type = "button";
        btn.addEventListener("click", function () {
          if (!(navigator.clipboard && navigator.clipboard.writeText)) return;
          navigator.clipboard.writeText(g.copiar).then(function () {
            btn.textContent = T("Copiado ✓");
            setTimeout(function () { btn.textContent = caixa.getAttribute("data-copiar"); }, 1300);
          }).catch(function () {});
        });
        topo.appendChild(btn);
      }
      bloco.appendChild(topo);
      if (g.texto) bloco.appendChild(cria("p", "conta-insp-venda-texto", g.texto));
      var ul = cria("ul", "conta-insp-adesivos-lista");
      g.itens.forEach(function (a) {
        var li = cria("li");
        var nome = cria("span", "conta-insp-adesivo-nome", a.nome);
        if (a.estado) nome.appendChild(cria("small", "", a.estado));
        li.appendChild(nome);
        li.appendChild(cria("span", "conta-insp-adesivo-preco", a.preco));
        ul.appendChild(li);
      });
      bloco.appendChild(ul);
      lista.appendChild(bloco);
    });
    var nota = caixa.querySelector("[data-adesivos-nota]");
    nota.textContent = nota.getAttribute(semEfeito ? "data-sem" : "data-com");
  }

  function prepararDividir(tr) {
    if (!elDividir) return;
    var formTabela = tr.querySelector("form.form-separar");
    var chave = tr.getAttribute("data-conta-idx") + ":" + tr.getAttribute("data-qtd");
    elDividir.hidden = !formTabela;
    // Outro item escolhido: fecha. O mesmo (a tela se refaz sozinha ao salvar
    // ou filtrar): não apaga o que a pessoa já digitou.
    if (elDividir.getAttribute("data-item") !== chave) {
      elDividir.setAttribute("data-item", chave);
      mostrarDividir(false);
    }
    if (btnJuntar) {
      btnJuntar.hidden = !formJuntar(tr);
      btnJuntar.textContent = rotuloJuntar;
      btnJuntar.removeAttribute("data-pronto");
    }
  }
  function formJuntar(tr) {
    if (!tr || tr.classList.contains("linha-fora")) return null;
    var achado = null;
    Array.prototype.forEach.call(corpoTabela.querySelectorAll(".botao-juntar"), function (b) {
      if (b.closest("tr").getAttribute("data-item") === tr.getAttribute("data-item")) achado = b.closest("form");
    });
    return achado;
  }
  function conferirDividir() {
    var total = Number(trDoIdx(idxAtual).getAttribute("data-qtd")), soma = 0, ruim = false;
    Array.prototype.forEach.call(elLinhas.children, function (l) {
      var q = l.querySelector('[name="qtd"]').value.trim(), campo = l.querySelector('[name="valor"]');
      var v = campo.value.trim(), n = v ? lerValor(v) : 0;
      var valorRuim = !(n >= 0);
      campo.setAttribute("aria-invalid", valorRuim ? "true" : "false");
      if (!/^[1-9]\d*$/.test(q) || valorRuim) ruim = true;
      else soma += Number(q);
    });
    if (ruim) return T("Confira: quantidade de 1 para cima e valor em reais (ex.: 1,08).");
    if (soma < total) return T("Faltam {n} de {total} unidades.", { n: total - soma, total: total });
    if (soma > total) return T("Passou do total: você tem {total} unidades.", { total: total });
    return "";
  }
  function lerValor(texto) {
    var t = texto.replace(/R\$|\s/g, "");
    if (t.indexOf(",") !== -1) t = t.replace(/\./g, "").replace(",", ".");
    return /^\d+(\.\d+)?$/.test(t) ? Number(t) : NaN;
  }
  if (elDividir) {
    btnDividir.addEventListener("click", function () {
      var abrir = formDividir.hidden, tr = trDoIdx(idxAtual);
      mostrarDividir(abrir);
      if (!abrir || !tr) return;
      var daTabela = tr.querySelector("form.form-separar");
      formDividir.action = daTabela.getAttribute("action").replace(/\/separar$/, "/dividir");
      var lote = daTabela.querySelector('[name="lote"]');
      formDividir.querySelector("[data-dividir-lote]").value = lote ? lote.value : "";
      elLinhas.textContent = "";
      elDividirStatus.textContent = "";
      var qtd = Number(tr.getAttribute("data-qtd")), pago = elCustoInput.value.trim(), primeiro;
      btnMais.hidden = qtd <= UM_POR_UM;
      if (qtd <= UM_POR_UM) {
        for (var i = 1; i <= qtd; i++) { var c = linhaDividir(i, 1, pago); primeiro = primeiro || c; }
      } else {
        primeiro = linhaDividir(0, 1, "");
        linhaDividir(0, qtd - 1, pago);
      }
      primeiro.focus();
      primeiro.select();
    });
    btnMais.addEventListener("click", function () { linhaDividir(0, "", "").parentNode.querySelector('[name="qtd"]').focus(); });
    elLinhas.addEventListener("input", function (e) {
      e.target.removeAttribute("aria-invalid");
      elDividirStatus.textContent = "";
    });
    formDividir.addEventListener("submit", function (e) {
      var erro = conferirDividir();
      elDividirStatus.textContent = erro;
      if (erro) e.preventDefault();
    });
  }
  if (btnJuntar) {
    btnJuntar.addEventListener("click", function () {
      var form = formJuntar(trDoIdx(idxAtual));
      if (!form) return;
      // Juntar troca os valores pela média: pede um segundo toque.
      if (!btnJuntar.hasAttribute("data-pronto")) {
        btnJuntar.setAttribute("data-pronto", "");
        btnJuntar.textContent = btnJuntar.getAttribute("data-confirmar");
        return;
      }
      form.submit();
    });
  }
  // Cartões separados do mesmo item: o que muda entre eles é o valor pago.
  function mostrarPagos() {
    Object.keys(tilePorIdx).forEach(function (idx) {
      var el = tilePorIdx[idx].querySelector("[data-tile-pago]"), tr = el && trDoIdx(idx);
      var campo = tr && tr.querySelector(".input-custo");
      if (campo) el.textContent = campo.value.trim() ? T("pagou R$ {v}", { v: campo.value.trim() }) : "";
    });
  }

  document.addEventListener("conta:atualizou", sincronizarGrade);
  document.addEventListener("conta:atualizou", mostrarPagos);
  sincronizarGrade();
  mostrarPagos();
})();
