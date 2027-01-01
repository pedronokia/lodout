// Busca rápida (Spotlight, Ctrl+K ou "/") e alternador de Filtros do
// cabeçalho. Fica separado do app.js para funcionar em todas as páginas
// que renderizam o cabeçalho (incluindo Ranking, Método, Status e Conta),
// sem puxar scripts exclusivos da home/item nem conflitar com conta.js.
(function () {
  "use strict";

  // Inglês (07/12): o <html data-idioma> diz a língua da visita; os textos
  // ficam em português no código e trocam aqui.
  var IDIOMA = document.documentElement.getAttribute("data-idioma") || "pt";
  var MOEDA = document.documentElement.getAttribute("data-moeda") || "BRL";
  var EN = {
    "Buscar skin ou caixa": "Search for a skin or case",
    "Digite o nome em português ou inglês para buscar instantaneamente no catálogo e nas notas do Lodout.": "Type the name in English or Portuguese to search the catalog and the Lodout scores instantly.",
    "Nenhum item encontrado para": "No item found for",
    "Sem nota hoje": "No score today",
    "Digite pelo menos 2 letras para buscar...": "Type at least 2 letters to search...",
    "Buscando…": "Searching…",
    "Muitas buscas seguidas — aguarde alguns segundos.": "Too many searches in a row — wait a few seconds.",
    "Não foi possível buscar agora. Tente novamente.": "Could not search right now. Please try again.",
    "Nota": "Score"
  };
  function T(texto) { return (IDIOMA === "en" && EN[texto]) || texto; }

  // ============================================================
  // Menu da conta (05/12): <details class="menu-conta"> abre e fecha
  // sozinho; aqui só fecha ao clicar fora, com Esc (o foco volta para a
  // pílula) e ao abrir a busca.
  // ============================================================
  function fecharMenusConta(exceto) {
    var abertos = document.querySelectorAll("details.menu-conta[open], details.menu-exibicao[open]");
    for (var i = 0; i < abertos.length; i++) {
      if (abertos[i] !== exceto) abertos[i].open = false;
    }
  }

  document.addEventListener("click", function (e) {
    var dentro = e.target && e.target.closest ? e.target.closest("details.menu-conta, details.menu-exibicao") : null;
    fecharMenusConta(dentro);
  });

  // Tab para fora do menu também fecha (07/12): sem isso o painel ficava
  // aberto por cima da página enquanto o foco seguia adiante.
  document.addEventListener("focusin", function (e) {
    var dentro = e.target && e.target.closest ? e.target.closest("details.menu-conta, details.menu-exibicao") : null;
    fecharMenusConta(dentro);
  });

  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    var aberto = document.querySelector("details.menu-conta[open], details.menu-exibicao[open]");
    if (!aberto) return;
    aberto.open = false;
    var resumo = aberto.querySelector("summary");
    if (resumo) resumo.focus();
  });

  // ============================================================
  // Atalho da busca no Mac: lá a tecla é Command (⌘ K), não Ctrl K.
  // O atalho já aceita as duas (ctrlKey || metaKey, mais abaixo).
  // ============================================================
  (function () {
    var plataforma = (navigator.userAgentData && navigator.userAgentData.platform) || navigator.platform || "";
    if (!/mac|iphone|ipad|ipod/i.test(plataforma)) return;
    var teclas = document.querySelectorAll(".spotlight-gatilho-kbd, [data-atalho-busca]");
    for (var i = 0; i < teclas.length; i++) teclas[i].textContent = "\u2318 K";
    var gatilho = document.getElementById("gatilho-spotlight");
    if (gatilho && gatilho.title) gatilho.title = gatilho.title.replace("Ctrl+K", "\u2318K");
  })();

  // ============================================================
  // Focus Trap Utility (WCAG 2.4.3, 2.1.1)
  // Reutilizável por dialogs/modals customizados.
  // ============================================================
  function setupFocusTrap(container, initialFocusSelector) {
    if (!container) return;

    var focusableSelector = 'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])';
    var lastFocusedElement = null;

    function getFocusableElements() {
      return Array.prototype.slice.call(container.querySelectorAll(focusableSelector))
        .filter(function (el) { return el.offsetWidth > 0 || el.offsetHeight > 0; });
    }

    function trapFocus(e) {
      if (e.key !== "Tab") return;
      var focusable = getFocusableElements();
      if (focusable.length === 0) return;
      var first = focusable[0];
      var last = focusable[focusable.length - 1];
      if (e.shiftKey) {
        if (document.activeElement === first || !container.contains(document.activeElement)) {
          e.preventDefault();
          last.focus();
        }
      } else {
        if (document.activeElement === last || !container.contains(document.activeElement)) {
          e.preventDefault();
          first.focus();
        }
      }
    }

    var cleanup = function () {
      container.removeEventListener("keydown", trapFocus);
      if (lastFocusedElement && lastFocusedElement.isConnected) lastFocusedElement.focus();
    };

    return {
      activate: function () {
        lastFocusedElement = document.activeElement;
        container.removeEventListener("keydown", trapFocus);
        container.addEventListener("keydown", trapFocus);
        var initialFocus = initialFocusSelector
          ? container.querySelector(initialFocusSelector)
          : getFocusableElements()[0];
        if (initialFocus) initialFocus.focus();
      },
      deactivate: cleanup
    };
  }

  var overlay = document.getElementById("spotlight-overlay");
  var input = document.getElementById("spotlight-input");
  var resultados = document.getElementById("spotlight-resultados");
  var fecharBtn = document.getElementById("spotlight-fechar");
  var gatilhoBtn = document.getElementById("gatilho-spotlight");

  function campoEmFoco() {
    var ativo = document.activeElement;
    return !!(ativo && (ativo.tagName === "INPUT"
      || ativo.tagName === "TEXTAREA"
      || ativo.tagName === "SELECT"
      || ativo.isContentEditable));
  }

  function escapeHtml(s) {
    if (!s) return "";
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  // Mesmo desenho do filtro `nota_anel` do servidor (raio 16 numa caixa
  // de 40): o anel pequeno de 28px, com o número no meio.
  function anelNota(n) {
    var s = Math.max(0, Math.min(100, n));
    var circ = 2 * Math.PI * 16;
    var dash = (circ * s / 100).toFixed(2);
    return '<span class="nota nota-mini spotlight-item-nota' + (s >= 100 ? " nota-tres-digitos" : "") + " " + classeNota(s) +
      '" role="img" aria-label="' + T("Nota") + ' ' + s + '">' +
      '<svg class="nota-anel" viewBox="0 0 40 40" aria-hidden="true" focusable="false">' +
      '<circle class="nota-anel-fundo" cx="20" cy="20" r="16"></circle>' +
      '<circle class="nota-anel-progresso" cx="20" cy="20" r="16" stroke-dasharray="' + dash + " " + circ.toFixed(2) + '"></circle></svg>' +
      '<span class="nota-numero" aria-hidden="true">' + s + "</span></span>";
  }

  function classeNota(score) {
    if (score >= 70) return "nota-alta";
    if (score >= 45) return "nota-media";
    return "nota-baixa";
  }

  if (overlay && input && resultados) {
    var debounceTimer = null;
    var indiceAtivo = -1;
    var seqBusca = 0;
    var controlador = null;
    // Dica curta em tela estreita: a longa ("Buscar entre 33.000 skins e
    // caixas...") era cortada no meio em 320px (27/11).
    var dicaLonga = input.getAttribute("placeholder") || "";

    function cancelarBuscaPendente() {
      clearTimeout(debounceTimer);
      seqBusca++;
      if (controlador) {
        try { controlador.abort(); } catch (e) {}
        controlador = null;
      }
    }

    function limparAtivo() {
      indiceAtivo = -1;
      input.removeAttribute("aria-activedescendant");
    }

    function mostrarMensagem(classe, texto) {
      limparAtivo();
      input.setAttribute("aria-expanded", "false");
      resultados.innerHTML = '<div class="' + classe + '"><p class="spotlight-dica-texto">' + escapeHtml(texto) + "</p></div>";
    }

    // A dica inicial vem do HTML com as "buscas comuns" (11/12); guarda
    // para voltar a ela ao abrir e ao apagar o que foi digitado.
    var dicaInicialHtml = resultados.innerHTML;
    function mostrarDicaInicial() {
      limparAtivo();
      input.setAttribute("aria-expanded", "false");
      resultados.innerHTML = dicaInicialHtml;
    }

    var focusTrap = setupFocusTrap(overlay, "#spotlight-input");

    function abrirSpotlight() {
      fecharMenusConta();
      cancelarBuscaPendente();
      var estreita = window.matchMedia && window.matchMedia("(max-width: 640px)").matches;
      input.setAttribute("placeholder", estreita ? T("Buscar skin ou caixa") : dicaLonga);
      overlay.hidden = false;
      overlay.removeAttribute("aria-hidden");
      input.value = "";
      mostrarDicaInicial();
      focusTrap.activate();
    }

    function fecharSpotlight() {
      cancelarBuscaPendente();
      limparAtivo();
      input.setAttribute("aria-expanded", "false");
      overlay.hidden = true;
      overlay.setAttribute("aria-hidden", "true");
      focusTrap.deactivate();
    }

    if (gatilhoBtn) {
      gatilhoBtn.addEventListener("click", function (e) {
        e.preventDefault();
        if (overlay.hidden) abrirSpotlight();
        else fecharSpotlight();
      });
    }
    if (fecharBtn) {
      fecharBtn.addEventListener("click", fecharSpotlight);
    }
    // Links que abrem a busca (11/12: passo 1 do "Como funciona" da home).
    // Sem JS, o link segue para o catálogo, onde a busca também funciona.
    var abreBusca = document.querySelectorAll("[data-abrir-busca]");
    for (var ab = 0; ab < abreBusca.length; ab++) {
      abreBusca[ab].addEventListener("click", function (e) {
        e.preventDefault();
        if (overlay.hidden) abrirSpotlight();
      });
    }
    // Toque fora da janela fecha (27/11: no celular não havia como sair
    // sem o botão quando ele ficava fora da tela).
    overlay.addEventListener("click", function (e) {
      if (!e.target.closest(".spotlight-modal")) fecharSpotlight();
    });

    function atualizarAtivo(itens) {
      for (var i = 0; i < itens.length; i++) {
        if (i === indiceAtivo) {
          itens[i].classList.add("spotlight-item-ativo");
          itens[i].setAttribute("aria-selected", "true");
          if (itens[i].id) input.setAttribute("aria-activedescendant", itens[i].id);
          itens[i].scrollIntoView({ block: "nearest" });
        } else {
          itens[i].classList.remove("spotlight-item-ativo");
          itens[i].setAttribute("aria-selected", "false");
        }
      }
    }

    document.addEventListener("keydown", function (e) {
      if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (overlay.hidden) abrirSpotlight();
        else fecharSpotlight();
        return;
      }
      if (overlay.hidden) {
        if (e.key === "/" && !e.ctrlKey && !e.metaKey && !e.altKey && !campoEmFoco()) {
          var buscaConta = document.querySelector("[data-conta-busca]");
          if (buscaConta && buscaConta.offsetParent) return;
          e.preventDefault();
          abrirSpotlight();
        }
        return;
      }
      if (e.key === "Escape") {
        e.preventDefault();
        fecharSpotlight();
        return;
      }
      // Tab trap agora gerenciado por setupFocusTrap()
      var itens = resultados.querySelectorAll(".spotlight-item");
      if (!itens.length) return;
      if (e.key === "ArrowDown") {
        e.preventDefault();
        indiceAtivo = (indiceAtivo + 1) % itens.length;
        atualizarAtivo(itens);
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        indiceAtivo = (indiceAtivo - 1 + itens.length) % itens.length;
        atualizarAtivo(itens);
      } else if (e.key === "Home" && indiceAtivo >= 0) {
        e.preventDefault();
        indiceAtivo = 0;
        atualizarAtivo(itens);
      } else if (e.key === "End" && indiceAtivo >= 0) {
        e.preventDefault();
        indiceAtivo = itens.length - 1;
        atualizarAtivo(itens);
      } else if (e.key === "Enter") {
        if (indiceAtivo >= 0 && itens[indiceAtivo]) {
          e.preventDefault();
          itens[indiceAtivo].click();
        }
      }
    });

    var cacheBusca = {};
    var ordemCache = [];
    var CACHE_MAX = 40;
    var CACHE_TTL_MS = 60000;

    function lerCache(chave) {
      var entrada = cacheBusca[chave];
      if (!entrada) return null;
      if (Date.now() - entrada.ts > CACHE_TTL_MS) {
        delete cacheBusca[chave];
        return null;
      }
      return entrada.lista;
    }

    function gravarCache(chave, lista) {
      if (!cacheBusca[chave]) {
        ordemCache.push(chave);
        if (ordemCache.length > CACHE_MAX) {
          var antiga = ordemCache.shift();
          if (antiga) delete cacheBusca[antiga];
        }
      }
      cacheBusca[chave] = { lista: lista, ts: Date.now() };
    }

    function renderizarResultados(lista, q) {
      resultados.removeAttribute("aria-busy");
      limparAtivo();
      if (!lista.length) {
        mostrarMensagem("spotlight-sem-resultado", T("Nenhum item encontrado para") + ' "' + q + '".');
        // 12/12: a busca sem resultado também ensina (exemplos, dica e
        // Ranking), copiados do <template> que o servidor já traduziu.
        var ensina = document.getElementById("spotlight-ensina");
        var caixa = resultados.querySelector(".spotlight-sem-resultado");
        if (ensina && ensina.content && caixa) caixa.appendChild(ensina.content.cloneNode(true));
        return;
      }
      var html = "";
      for (var i = 0; i < lista.length; i++) {
        var item = lista[i];
        var imgHtml = item.icon_url
          ? '<img class="spotlight-item-img" src="' + escapeHtml(item.icon_url) + '" alt="" width="36" height="36" loading="eager" decoding="async">'
          : "";
        // Crítica 29/11: a nota é sempre o anel (DESIGN.md), também
        // aqui -- era uma pílula "Nota 82". Sem nota, "Sem nota" (era
        // "Catálogo", palavra interna).
        // Página única da skin (todos os desgastes): não tem nota própria.
        var scoreHtml = item.pagina ? "" : (typeof item.score === "number")
          ? anelNota(Math.round(item.score))
          : '<span class="spotlight-item-sem-score">' + T("Sem nota hoje") + '</span>';
        var precoHtml = item.preco_fmt ? '<span class="spotlight-item-preco">' + escapeHtml(item.preco_fmt) + "</span>" : "";
        var rarClasse = item.raridade_classe ? " " + escapeHtml(item.raridade_classe) : "";
        html += '<a id="spotlight-opt-' + i + '" class="spotlight-item' + rarClasse + '" href="' + escapeHtml(item.url || ("/item/" + encodeURIComponent(item.nome))) + '" role="option" aria-selected="false">' +
          '<span class="spotlight-item-img-wrap' + rarClasse + (item.icon_url ? "" : " img-falhou") + '"' + (/^(larga|media|alta)$/.test(item.formato_img || "") ? ' data-img="' + item.formato_img + '"' : "") + (/^(faca|luva)$/.test(item.silhueta_img || "") ? ' data-sil="' + item.silhueta_img + '"' : "") + '>' + imgHtml + "</span>" +
          '<div class="spotlight-item-info">' +
            '<strong class="spotlight-item-nome" translate="no">' + escapeHtml(item.nome_pt || item.nome) + "</strong>" +
            (item.sub ? '<span class="spotlight-item-sub">' + escapeHtml(item.sub) + "</span>" : item.nome_pt && item.nome_pt !== item.nome ? '<span class="spotlight-item-sub">' + escapeHtml(item.nome) + "</span>" : "") +
          "</div>" +
          '<div class="spotlight-item-lado">' +
            precoHtml +
            scoreHtml +
          "</div>" +
        "</a>";
      }
      resultados.innerHTML = html;
      input.setAttribute("aria-expanded", "true");
    }

    input.addEventListener("input", function () {
      cancelarBuscaPendente();
      resultados.removeAttribute("aria-busy");
      var q = input.value.trim();
      if (!q) {
        mostrarDicaInicial();
        return;
      }
      if (q.length < 2) {
        mostrarMensagem("spotlight-dica-inicial", T("Digite pelo menos 2 letras para buscar..."));
        return;
      }
      var chave = IDIOMA + "|" + MOEDA + "|" + q.toLowerCase().replace(/\s+/g, " ");
      var emCache = lerCache(chave);
      if (emCache) {
        renderizarResultados(emCache, q);
        return;
      }
      var minhaSeq = seqBusca;
      // Sem resultados na tela, diz que está buscando (25/12: a dica
      // "Digite pelo menos 2 letras" ficava ali até a resposta chegar).
      if (!resultados.querySelector(".spotlight-item")) {
        mostrarMensagem("spotlight-dica-inicial", T("Buscando…"));
      }
      resultados.setAttribute("aria-busy", "true");
      debounceTimer = setTimeout(function () {
        var opcoes = {};
        if (window.AbortController) {
          controlador = new AbortController();
          opcoes.signal = controlador.signal;
        }
        fetch("/api/sugestoes?q=" + encodeURIComponent(q) + "&paginas=1&l=" + IDIOMA + "&m=" + MOEDA, opcoes)
          .then(function (res) {
            if (res.status === 429) return { erro: "limite" };
            if (!res.ok) return { erro: "servidor" };
            return res.json().then(function (lista) { return { lista: lista }; });
          })
          .then(function (resp) {
            // Descarta resposta antiga se o usuário já alterou ou fechou a busca.
            if (minhaSeq !== seqBusca || overlay.hidden || input.value.trim() !== q) return;
            resultados.removeAttribute("aria-busy");
            if (resp.erro === "limite") {
              mostrarMensagem("spotlight-sem-resultado", T("Muitas buscas seguidas — aguarde alguns segundos."));
              return;
            }
            if (resp.erro || !Array.isArray(resp.lista)) {
              mostrarMensagem("spotlight-sem-resultado", T("Não foi possível buscar agora. Tente novamente."));
              return;
            }
            gravarCache(chave, resp.lista);
            renderizarResultados(resp.lista, q);
          })
          .catch(function (err) {
            if (err && err.name === "AbortError") return;
            if (minhaSeq !== seqBusca || overlay.hidden) return;
            resultados.removeAttribute("aria-busy");
            mostrarMensagem("spotlight-sem-resultado", T("Não foi possível buscar agora. Tente novamente."));
          });
      }, 150);
    });
  }

  // Alternador do painel de Filtros integrado à barra de pesquisa do topo.
  var btnFiltroTopo = document.getElementById("gatilho-filtros-topo");
  var btnFiltroBarra = document.getElementById("botao-filtros-barra");
  var detFiltros = document.querySelector(".filtros-mais");
  var btnFecharPopover = document.getElementById("fechar-filtros-popover");
  var btnFiltroSpotlight = document.getElementById("spotlight-filtro-btn");

  // Botão que abriu o painel: no celular o do topo fica escondido e o foco
  // precisa voltar ao "Filtros" da barra (diagnóstico de 22/12).
  var gatilhoFiltros = null;

  // Painel lateral (26/12): o corpo dos filtros abre por cima da página
  // (popover nativo: Esc e toque fora fecham), à direita no computador e
  // subindo de baixo no celular. Sem suporte, ou sem JavaScript, continua o
  // bloco de antes, aberto no lugar.
  var painelFiltros = detFiltros && detFiltros.querySelector(".filtros-mais-corpo");
  if (painelFiltros && !painelFiltros.showPopover) painelFiltros = null;
  function painelAberto() { return painelFiltros.matches(":popover-open"); }
  function marcarGatilhos(aberto) {
    [btnFiltroTopo, btnFiltroBarra].forEach(function (b) {
      if (b) b.setAttribute("aria-expanded", aberto ? "true" : "false");
    });
  }
  if (painelFiltros) {
    painelFiltros.setAttribute("popover", "auto");
    painelFiltros.setAttribute("role", "dialog");
    painelFiltros.setAttribute("aria-label", T("Filtros do catálogo"));
    detFiltros.open = true;
    marcarGatilhos(false);
    painelFiltros.addEventListener("toggle", function (e) {
      var aberto = e.newState === "open";
      marcarGatilhos(aberto);
      if (!aberto) devolverFoco();
    });
    // O toque que fecha não pode abrir o item (ou o botão) que está atrás.
    var fechandoPorFora = false;
    document.addEventListener("pointerdown", function (e) {
      fechandoPorFora = painelAberto() && !painelFiltros.contains(e.target);
    }, true);
    document.addEventListener("click", function (e) {
      if (!fechandoPorFora) return;
      fechandoPorFora = false;
      e.preventDefault();
      e.stopPropagation();
      if (painelAberto()) painelFiltros.hidePopover();
    }, true);
  }

  function alternarFiltros(forcar, gatilho) {
    if (gatilho) gatilhoFiltros = gatilho;
    if (!detFiltros) {
      window.location.href = "/catalogo?abrir_filtros=1";
      return;
    }
    if (painelFiltros) {
      var abrir = (typeof forcar === "boolean") ? forcar : !painelAberto();
      if (abrir === painelAberto()) return;
      if (!abrir) { painelFiltros.hidePopover(); return; }
      painelFiltros.showPopover();
      // O foco entra no painel sem abrir o teclado do celular.
      var primeiroCampo = painelFiltros.querySelector("button, input:not([type=hidden]), select, a[href]");
      if (primeiroCampo) primeiroCampo.focus({ preventScroll: true });
      return;
    }
    var novoEstado = (typeof forcar === "boolean") ? forcar : !detFiltros.open;
    detFiltros.open = novoEstado;
    if (btnFiltroTopo) {
      btnFiltroTopo.setAttribute("aria-expanded", novoEstado ? "true" : "false");
    }
    if (btnFiltroBarra) {
      btnFiltroBarra.setAttribute("aria-expanded", novoEstado ? "true" : "false");
    }
    if (novoEstado) {
      var reduzir = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      var rectFiltros = detFiltros.getBoundingClientRect();
      if (rectFiltros.top < 64 || rectFiltros.bottom > window.innerHeight) {
        detFiltros.scrollIntoView({ behavior: reduzir ? "auto" : "smooth", block: "start" });
      }
      // Foco vai para o primeiro campo do painel (auditoria 28/11): a
      // página rolava até os filtros, mas o Tab seguia pelo topo e por
      // ~15 links antes de chegar lá.
      var primeiro = detFiltros.querySelector(".filtros-mais-corpo input:not([type=hidden]), .filtros-mais-corpo select, .filtros-mais-corpo button, .filtros-mais-corpo a[href]");
      if (primeiro) primeiro.focus({ preventScroll: true });
    } else {
      devolverFoco();
    }
  }

  // Fechou com o foco lá dentro: ele volta para o botão que abriu.
  function visivel(el) {
    return !!el && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden";
  }
  function devolverFoco() {
    var ativo = document.activeElement;
    if (ativo && ativo !== document.body && !detFiltros.contains(ativo)) return;
    var alvo = [gatilhoFiltros, btnFiltroTopo, btnFiltroBarra].filter(visivel)[0];
    if (alvo) alvo.focus();
  }

  if (btnFiltroTopo) {
    btnFiltroTopo.addEventListener("click", function (e) {
      e.preventDefault();
      alternarFiltros(undefined, btnFiltroTopo);
    });
  }
  if (btnFiltroBarra) {
    btnFiltroBarra.addEventListener("click", function (e) {
      e.preventDefault();
      alternarFiltros(undefined, btnFiltroBarra);
    });
  }

  if (btnFecharPopover) {
    btnFecharPopover.addEventListener("click", function (e) {
      e.preventDefault();
      alternarFiltros(false);
    });
  }

  if (btnFiltroSpotlight) {
    btnFiltroSpotlight.addEventListener("click", function (e) {
      e.preventDefault();
      if (fecharBtn) fecharBtn.click();
      setTimeout(function () { alternarFiltros(true); }, 120);
    });
  }

  if (detFiltros && !painelFiltros) {
    detFiltros.addEventListener("toggle", function () {
      if (btnFiltroTopo) {
        btnFiltroTopo.setAttribute("aria-expanded", detFiltros.open ? "true" : "false");
      }
      if (btnFiltroBarra) {
        btnFiltroBarra.setAttribute("aria-expanded", detFiltros.open ? "true" : "false");
      }
    });

    document.addEventListener("click", function (e) {
      if (!detFiltros.open) return;
      if (detFiltros.contains(e.target) || (btnFiltroTopo && btnFiltroTopo.contains(e.target)) || (btnFiltroBarra && btnFiltroBarra.contains(e.target))) return;
      detFiltros.open = false;
      if (btnFiltroTopo) btnFiltroTopo.setAttribute("aria-expanded", "false");
    });

    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && detFiltros.open) {
        detFiltros.open = false;
        if (btnFiltroTopo) btnFiltroTopo.setAttribute("aria-expanded", "false");
        if (btnFiltroBarra) btnFiltroBarra.setAttribute("aria-expanded", "false");
        devolverFoco();
      }
    });
  }

  if (window.location.search.indexOf("abrir_filtros=1") !== -1 && detFiltros) {
    if (painelFiltros) { alternarFiltros(true); return; }
    detFiltros.open = true;
    if (btnFiltroTopo) btnFiltroTopo.setAttribute("aria-expanded", "true");
  }
})();
(function () {
  // Topo do celular (05/12): preso no alto, some ao rolar para baixo e
  // volta ao rolar para cima. Fica visível perto do começo da página, com
  // o menu da conta aberto e quando o foco do teclado entra nele (a barra
  // de baixo é fixed e não conta). Só até 640 px; no tablet e no
  // computador ele não some.
  var topo = document.querySelector("header.topo");
  if (!topo || !window.matchMedia) return;
  var celular = window.matchMedia("(max-width: 640px)");
  var linha = topo.querySelector(".topo-linha") || topo;
  var ultimoY = window.scrollY;
  function mostrar() { topo.classList.remove("topo-recolhido"); }
  function atualizar() {
    var y = window.scrollY;
    var ativo = document.activeElement;
    var preso = !celular.matches || y < 120
      || topo.querySelector(".menu-conta[open], .menu-exibicao[open]")
      || (ativo && ativo !== document.body && linha.contains(ativo)
          && !ativo.closest(".nav-inferior"));
    if (preso) mostrar();
    else if (y > ultimoY + 6) topo.classList.add("topo-recolhido");
    else if (y < ultimoY - 6) mostrar();
    if (preso || Math.abs(y - ultimoY) > 6) ultimoY = y;
  }
  document.addEventListener("scroll", atualizar, { passive: true });
  linha.addEventListener("focusin", function (e) {
    if (!(e.target.closest && e.target.closest(".nav-inferior"))) mostrar();
  });
})();

/* 23/12: tira o desenho de espera da caixa da imagem quando ela carrega
   (ver "R3" no style.css). Só troca uma classe; nenhuma consulta. */
(function () {
  var CAIXAS = ".icone-item-quadro-com-imagem, .podio-palco, .cartao-top-imagem, .linha-container-imagem, .cartao-item-imagem, .item-veja-imagem, .skins-coleta-img, .item-hero-imagem, .spotlight-item-img-wrap, .home-abertura-skin";
  function marcar(img, classe) {
    if (!img || !img.closest) return;
    var caixa = img.closest(CAIXAS);
    if (caixa) caixa.classList.add(classe);
  }
  document.addEventListener("load", function (e) {
    if (e.target && e.target.tagName === "IMG") marcar(e.target, "img-pronta");
  }, true);
  document.addEventListener("error", function (e) {
    if (e.target && e.target.tagName === "IMG") marcar(e.target, "img-falhou");
  }, true);
  var imgs = document.querySelectorAll("img");
  for (var i = 0; i < imgs.length; i++) {
    if (imgs[i].complete) marcar(imgs[i], imgs[i].naturalWidth > 0 ? "img-pronta" : "img-falhou");
  }
})();
