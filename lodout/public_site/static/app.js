(function () {
  ["notas", "favoritos", "comparar", "ultima_visita", "buscas_salvas"].forEach(function (k) {
    ["galaseca_", "skinvault_"].forEach(function (prefixoAntigo) {
      try {
        var antigo = localStorage.getItem(prefixoAntigo + k);
        if (antigo === null) return;
        if (localStorage.getItem("lodout_" + k) === null) {
          localStorage.setItem("lodout_" + k, antigo);
        }
        localStorage.removeItem(prefixoAntigo + k);
      } catch (e) {}
    });
  });
})();
// Inglês (07/12): o texto em português é a chave, como no servidor (i18n.py).
var LODOUT_EN = document.documentElement.getAttribute("data-idioma") === "en";
var LODOUT_TEXTOS_EN = {
  "Copiado": "Copied",
  "Copiado!": "Copied!",
  "Remover? Essa ação não pode ser desfeita.": "Remove? This cannot be undone.",
  "Você ainda não favoritou nada — toque na estrela de um item.": "You haven’t favorited anything yet — tap the star on an item.",
  "Seu favorito está em outra página da lista:": "Your favorite is on another page of the list:",
  "Seus {n} favoritos estão em outras páginas da lista:": "Your {n} favorites are on other pages of the list:",
  "Comparar ({n}) →": "Compare ({n}) →",
  "Comparar ({n}/{max})": "Compare ({n}/{max})",
  "Comparar ({n})": "Compare ({n})",
  "Comparar": "Compare",
  "Limite de {max} itens para comparar. Desmarque um para trocar.": "Limit of {max} items to compare. Uncheck one to swap.",
  "Limite de {max} itens para comparar.": "Limit of {max} items to compare.",
  "{n} de {max} selecionados para comparar": "{n} of {max} selected to compare",
  "Removido da comparação.": "Removed from the comparison.",
  "Item removido da comparação": "Item removed from the comparison",
  "✓ {n}/{max} na comparação — clique de novo para comparar.": "✓ {n}/{max} in the comparison — click again to compare.",
  "✓ Adicionado à comparação (1/{max}). Escolha outro item.": "✓ Added to the comparison (1/{max}). Pick another item.",
  "Seleção para comparar limpa": "Comparison selection cleared",
  "Nota subiu de {antes} para {nota} desde sua última visita": "Score rose from {antes} to {nota} since your last visit",
  "Nota caiu de {antes} para {nota} desde sua última visita": "Score fell from {antes} to {nota} since your last visit",
  "Nota subiu {n} pontos desde sua última visita": "Score rose {n} points since your last visit",
  "Nota caiu {n} pontos desde sua última visita": "Score fell {n} points since your last visit",
  "% depois da taxa": "% after the fee",
  "A maior oferta": "Highest offer",
  "Acima da maior encomenda ({valor})": "Above the highest buy order ({valor})",
  "Igual à maior": "Same as the highest",
  "A encomenda mais antiga é atendida antes": "The oldest buy order is filled first",
  "Abaixo da maior": "Below the highest",
  "Maior encomenda: {valor}": "Highest buy order: {valor}",
  "Oferta aberta": "Open offer",
  "Fila desconhecida": "Unknown queue",
  "Valor inválido": "Invalid value",
  "Digite um valor maior que zero, como 12,50.": "Type a value above zero, like 12,50.",
  "🔥 {nome} no Lodout": "🔥 {nome} on Lodout",
  "📊 Nota: {nota} · Preço: {preco}": "📊 Score: {nota} · Price: {preco}",
  "Análise completa e simulador de lucro no link:": "Full analysis and profit simulator at the link:",
  "✓ Resumo e link da skin copiados!": "✓ Skin summary and link copied!",
  "Compartilhar": "Share",
  "Link do item: {url}": "Item link: {url}",
  "Alerta salvo neste navegador.": "Alert saved in this browser.",
  "Alerta removido.": "Alert removed.",
  "Atualizar alerta": "Update alert",
  "Salvar alerta": "Save alert",
  "Preencha um preço ou quantos pontos a nota deve subir.": "Enter a target price or how many points the score should rise.",
  "Seus alertas dispararam": "Your alerts triggered",
  "Preço caiu para {preco} (meta: {meta})": "Price dropped to {preco} (target: {meta})",
  "Nota subiu para {nota} (+{diff} pts)": "Score rose to {nota} (+{diff} pts)",
  "Dispensar": "Dismiss",
  "Alerta ativo: ": "Active alert: ",
  "preço ≤ {meta}": "price ≤ {meta}",
  "nota +{pts} pts (base {base})": "score +{pts} pts (base {base})"
};
function lodoutT(texto, valores) {
  var saida = (LODOUT_EN && LODOUT_TEXTOS_EN[texto]) || texto;
  if (valores) {
    Object.keys(valores).forEach(function (k) {
      saida = saida.split("{" + k + "}").join(String(valores[k]));
    });
  }
  return saida;
}
function anunciar(msg) {
  try {
    var regiao = document.getElementById("anuncio-ao-vivo");
    if (!regiao) {
      regiao = document.createElement("div");
      regiao.id = "anuncio-ao-vivo";
      regiao.className = "visualmente-oculto";
      regiao.setAttribute("role", "status");
      regiao.setAttribute("aria-live", "polite");
      document.body.appendChild(regiao);
    }
    regiao.textContent = "";
    // Texto em português traduzido aqui (já traduzido volta igual).
    var texto = lodoutT(msg);
    setTimeout(function () { regiao.textContent = texto; }, 50);
  } catch (e) {}
}
document.documentElement.classList.add("js-ativo");
document.addEventListener("change", function (e) {
  var campo = e.target;
  if (!campo.matches || !campo.matches("[data-enviar-ao-mudar]") || !campo.form) return;
  // No painel lateral de filtros a pessoa marca várias opções e aplica uma
  // vez só, no botão.
  if (campo.closest(".filtros-mais-corpo[popover]")) return;
  campo.form.submit();
});
function copiarComFallback(texto, alvo, onOk, onErro) {
  var fallback = function () {
    var campo = document.createElement("textarea");
    campo.value = texto;
    campo.setAttribute("readonly", "");
    campo.className = "visualmente-oculto";
    document.body.appendChild(campo);
    campo.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (err) { ok = false; }
    document.body.removeChild(campo);
    if (alvo && typeof alvo.focus === "function") alvo.focus();
    if (ok) onOk();
    else if (onErro) onErro();
  };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(texto).then(onOk, fallback);
  } else {
    fallback();
  }
}
document.addEventListener("click", function (e) {
  var btn = e.target.closest(".botao-copiar");
  if (!btn) return;
  var texto = btn.getAttribute("data-copiar") || btn.getAttribute("data-copiar-link");
  if (!texto) return;
  copiarComFallback(texto, btn, function () {
    var label = btn.querySelector(".texto-copiar");
    if (label && btn._copiarOriginal === undefined) {
      btn._copiarOriginal = label.textContent;
      btn._copiarAria = btn.getAttribute("aria-label");
    }
    if (label) label.textContent = lodoutT("Copiado");
    anunciar("Copiado");
    btn.classList.add("copiado");
    btn.setAttribute("aria-pressed", "true");
    btn.setAttribute("aria-label", LODOUT_EN ? "Copied" : "Copiado");
    clearTimeout(btn._copiarTimer);
    btn._copiarTimer = setTimeout(function () {
      if (label && btn._copiarOriginal !== undefined) label.textContent = btn._copiarOriginal;
      btn.classList.remove("copiado");
      btn.removeAttribute("aria-pressed");
      if (btn._copiarAria) btn.setAttribute("aria-label", btn._copiarAria);
      else btn.removeAttribute("aria-label");
    }, 1200);
  });
});
document.addEventListener("click", function (e) {
  var btn = e.target.closest(".botao-recolher-motivo");
  if (!btn) return;
  var detalhes = btn.closest("details");
  if (detalhes) {
    detalhes.open = false;
    var resumo = detalhes.querySelector("summary");
    if (resumo) resumo.focus();
  }
});
document.addEventListener("submit", function (e) {
  var form = e.target;
  if (!form.querySelector) return;
  var btn = form.querySelector(".botao-remover[type=\"submit\"]");
  if (!btn) return;
  if (!window.confirm(lodoutT("Remover? Essa ação não pode ser desfeita."))) {
    e.preventDefault();
  }
});
document.addEventListener("error", function (e) {
  if (e.target.matches && e.target.matches(".icone-item")) {
    e.target.classList.add("icone-item-indisponivel");
    var quadro = e.target.closest(".icone-item-quadro");
    if (quadro) quadro.classList.remove("icone-item-quadro-com-imagem");
  }
}, true);
(function () {
  var CHAVE = "lodout_notas";
  function lerTudo() {
    try {
      return JSON.parse(localStorage.getItem(CHAVE) || "{}");
    } catch (e) { return {}; }
  }
  function botaoDoCampo(campo) {
    var celula = campo.closest(".celula-item");
    return celula ? celula.querySelector(".botao-nota-toggle") : null;
  }
  try {
    var notas = lerTudo();
    document.querySelectorAll(".input-tag-local").forEach(function (campo) {
      var item = campo.getAttribute("data-item");
      if (!notas[item]) return;
      campo.value = notas[item];
      campo.hidden = false;
      var botao = botaoDoCampo(campo);
      if (botao) {
        botao.classList.add("tem-nota");
        botao.setAttribute("aria-expanded", "true");
      }
    });
  } catch (e) {}
  document.addEventListener("click", function (e) {
    var botao = e.target.closest(".botao-nota-toggle");
    if (!botao) return;
    var celula = botao.closest(".celula-item");
    var campo = celula && celula.querySelector(".input-tag-local");
    if (!campo) return;
    campo.hidden = !campo.hidden;
    botao.setAttribute("aria-expanded", String(!campo.hidden));
    if (!campo.hidden) campo.focus();
  });
  document.addEventListener("change", function (e) {
    if (!e.target.classList || !e.target.classList.contains("input-tag-local")) return;
    try {
      var todas = lerTudo();
      var item = e.target.getAttribute("data-item");
      if (e.target.value) {
        todas[item] = e.target.value;
      } else {
        delete todas[item];
      }
      localStorage.setItem(CHAVE, JSON.stringify(todas));
    } catch (e) {}
    var botao = botaoDoCampo(e.target);
    if (botao) botao.classList.toggle("tem-nota", !!e.target.value);
  });
  document.addEventListener("blur", function (e) {
    if (!e.target.classList || !e.target.classList.contains("input-tag-local")) return;
    if (e.target.value) return;
    e.target.hidden = true;
    var botao = botaoDoCampo(e.target);
    if (botao) botao.setAttribute("aria-expanded", "false");
  }, true);
})();
(function () {
  var CHAVE = "lodout_favoritos";
  function lerTudo() {
    try {
      return JSON.parse(localStorage.getItem(CHAVE) || "{}");
    } catch (e) { return {}; }
  }
  function salvar(todos) {
    try { localStorage.setItem(CHAVE, JSON.stringify(todos)); } catch (e) {}
  }
  function pintarBotao(btn, favoritado) {
    btn.classList.toggle("favoritado", favoritado);
    btn.setAttribute("aria-pressed", String(favoritado));
    var nome = btn.getAttribute("data-favorito-label") || btn.getAttribute("data-favorito");
    btn.setAttribute(
      "aria-label",
      LODOUT_EN ? (favoritado ? "Remove " + nome + " from favorites" : "Favorite " + nome) : ((favoritado ? "Remover " : "Favoritar ") + nome + (favoritado ? " dos favoritos" : ""))
    );
  }
  function atualizarContagemFavoritos(favoritos) {
    var total = Object.keys(favoritos || {}).length;
    document.querySelectorAll("[data-contagem-favoritos]").forEach(function (el) {
      el.textContent = String(total);
      el.hidden = total < 1;
    });
  }
  function aplicarEstadoInicial() {
    var favoritos = lerTudo();
    document.querySelectorAll(".botao-favorito").forEach(function (btn) {
      var item = btn.getAttribute("data-favorito");
      pintarBotao(btn, !!favoritos[item]);
    });
    atualizarContagemFavoritos(favoritos);
  }
  try { aplicarEstadoInicial(); } catch (e) {}
  function mostrarFavoritosFora(nomes) {
    var texto = document.getElementById("texto-sem-favoritos");
    var lista = document.getElementById("lista-favoritos-fora");
    if (!texto || !lista) return;
    lista.textContent = "";
    if (!nomes.length) {
      texto.textContent = lodoutT("Você ainda não favoritou nada — toque na estrela de um item.");
      lista.hidden = true;
      return;
    }
    texto.textContent = nomes.length === 1
      ? lodoutT("Seu favorito está em outra página da lista:")
      : lodoutT("Seus {n} favoritos estão em outras páginas da lista:", {n: nomes.length});
    nomes.sort().forEach(function (nome) {
      var li = document.createElement("li");
      var a = document.createElement("a");
      a.href = "/item/" + encodeURIComponent(nome);
      a.textContent = nome;
      li.appendChild(a);
      lista.appendChild(li);
    });
    lista.hidden = false;
  }
  document.addEventListener("click", function (e) {
    var btn = e.target.closest(".botao-favorito");
    if (!btn) return;
    try {
      var favoritos = lerTudo();
      var item = btn.getAttribute("data-favorito");
      var novoEstado = !favoritos[item];
      if (novoEstado) { favoritos[item] = true; } else { delete favoritos[item]; }
      salvar(favoritos);
      pintarBotao(btn, novoEstado);
      atualizarContagemFavoritos(favoritos);
      if (novoEstado) {
        btn.classList.remove("favoritando");
        void btn.offsetWidth; // força reflow pra reiniciar a animação em cliques seguidos
        btn.classList.add("favoritando");
      }
    } catch (e) {}
  });
  document.addEventListener("click", function (e) {
    var botao = e.target.closest("[data-toggle-favoritos], #botao-favoritos");
    if (!botao) return;
    try {
      var favoritos = lerTudo();
      var ativo = !botao.classList.contains("ativo");
      document.querySelectorAll("[data-toggle-favoritos], #botao-favoritos").forEach(function (b) {
        b.classList.toggle("ativo", ativo);
        b.setAttribute("aria-pressed", String(ativo));
      });
      var algumVisivel = false;
      document.querySelectorAll("table.tabela-candidatos tbody tr[data-nome], .grade-cards .cartao-item[data-nome]").forEach(function (linha) {
        var botaoLinha = linha.querySelector(".botao-favorito");
        if (!botaoLinha) return;
        var item = botaoLinha.getAttribute("data-favorito");
        var escondida = ativo && !favoritos[item];
        linha.hidden = escondida;
        if (!escondida) algumVisivel = true;
      });
      var semNenhum = ativo && !algumVisivel;
      document.querySelectorAll("table.tabela-candidatos, .grade-cards").forEach(function (t) {
        t.hidden = semNenhum;
      });
      document.querySelectorAll(".paginacao").forEach(function (nav) {
        nav.hidden = ativo;
      });
      var msgVazio = document.getElementById("msg-sem-favoritos");
      if (msgVazio) {
        msgVazio.hidden = !semNenhum;
        mostrarFavoritosFora(Object.keys(favoritos));
      }
    } catch (e) {}
  });
  window.addEventListener("storage", function (e) {
    if (e.key === "lodout_favoritos") {
      try { aplicarEstadoInicial(); } catch (err) {}
    }
  });
  window.addEventListener("pageshow", function () {
    try { aplicarEstadoInicial(); } catch (err) {}
  });
})();
(function () {
  var CHAVE = "lodout_comparar";
  var MAX = 3;
  function ler() {
    try { return JSON.parse(sessionStorage.getItem(CHAVE) || "[]"); } catch (e) { return []; }
  }
  function salvar(lista) {
    try { sessionStorage.setItem(CHAVE, JSON.stringify(lista)); } catch (e) {}
  }
  var timerLimite = null;
  function avisarLimite() {
    var barra = document.getElementById("barra-comparar");
    if (!barra) return;
    var texto = barra.querySelector(".texto-comparar");
    var aviso = barra.querySelector(".aviso-comparar");
    if (!texto || !aviso) return;
    texto.hidden = true;
    aviso.hidden = false;
    barra.classList.add("barra-comparar-limite");
    clearTimeout(timerLimite);
    timerLimite = setTimeout(function () {
      texto.hidden = false;
      aviso.hidden = true;
      barra.classList.remove("barra-comparar-limite");
    }, 3000);
  }
  function atualizarBarra() {
    var lista = ler();
    var barra = document.getElementById("barra-comparar");
    if (!barra) return;
    if (lista.length < 1) { barra.hidden = true; return; }
    barra.hidden = false;
    var contagem = barra.querySelector(".contagem-comparar");
    if (contagem) contagem.textContent = lista.length;
    var link = barra.querySelector(".link-comparar");
    if (link) {
      link.href = "/comparar?nomes=" + lista.map(encodeURIComponent).join(",");
      link.textContent = lodoutT("Comparar ({n})", {n: lista.length});
    }
  }
  function pintarBotoesComparar(selecionados) {
    document.querySelectorAll(".botao-comparar-item").forEach(function (btn) {
      var nome = btn.getAttribute("data-comparar-item");
      var ativo = selecionados.indexOf(nome) !== -1;
      btn.classList.toggle("selecionado", ativo);
      btn.setAttribute("aria-pressed", ativo ? "true" : "false");
      var span = btn.querySelector("span");
      if (span) {
        if (ativo && selecionados.length >= 2) span.textContent = lodoutT("Comparar ({n}) →", {n: selecionados.length});
        else if (ativo) span.textContent = lodoutT("Comparar ({n}/{max})", {n: selecionados.length, max: MAX});
        else span.textContent = lodoutT("Comparar");
      }
    });
  }
  function sincronizarComparar() {
    try {
      var selecionados = ler();
      document.querySelectorAll(".checkbox-comparar").forEach(function (cb) {
        cb.checked = selecionados.indexOf(cb.getAttribute("data-comparar")) !== -1;
      });
      pintarBotoesComparar(selecionados);
      atualizarBarra();
    } catch (e) {}
  }
  sincronizarComparar();
  window.addEventListener("pageshow", sincronizarComparar);
  document.addEventListener("change", function (e) {
    if (!e.target.classList || !e.target.classList.contains("checkbox-comparar")) return;
    var lista = ler();
    var nome = e.target.getAttribute("data-comparar");
    if (e.target.checked) {
      if (lista.length >= MAX) {
        e.target.checked = false;
        anunciar(lodoutT("Limite de {max} itens para comparar. Desmarque um para trocar.", {max: MAX}));
        avisarLimite();
        return;
      }
      lista.push(nome);
    } else {
      lista = lista.filter(function (n) { return n !== nome; });
    }
    salvar(lista);
    atualizarBarra();
    anunciar(lodoutT("{n} de {max} selecionados para comparar", {n: lista.length, max: MAX}));
  });
  document.addEventListener("click", function (e) {
    var btnComp = e.target.closest && e.target.closest(".botao-comparar-item");
    if (btnComp) {
      var nomeItem = btnComp.getAttribute("data-comparar-item");
      if (!nomeItem) return;
      var lista = ler();
      var idx = lista.indexOf(nomeItem);
      if (idx !== -1) {
        if (lista.length >= 2) {
          window.location.href = "/comparar?nomes=" + lista.map(encodeURIComponent).join(",");
          return;
        }
        lista.splice(idx, 1);
        salvar(lista);
        pintarBotoesComparar(lista);
        atualizarBarra();
        if (window.lodoutToast) window.lodoutToast(lodoutT("Removido da comparação."));
        anunciar(lodoutT("Item removido da comparação"));
        return;
      }
      if (lista.length >= MAX) {
        anunciar(lodoutT("Limite de {max} itens para comparar. Desmarque um para trocar.", {max: MAX}));
        avisarLimite();
        if (window.lodoutToast) window.lodoutToast(lodoutT("Limite de {max} itens para comparar.", {max: MAX}));
        return;
      }
      lista.push(nomeItem);
      salvar(lista);
      pintarBotoesComparar(lista);
      atualizarBarra();
      if (window.lodoutToast) {
        window.lodoutToast(
          lista.length >= 2
            ? lodoutT("✓ {n}/{max} na comparação — clique de novo para comparar.", {n: lista.length, max: MAX})
            : lodoutT("✓ Adicionado à comparação (1/{max}). Escolha outro item.", {max: MAX})
        );
      }
      anunciar(lodoutT("{n} de {max} selecionados para comparar", {n: lista.length, max: MAX}));
      return;
    }
    var remComp = e.target.closest && e.target.closest("[data-remover-comparar]");
    if (remComp) {
      var alvoRem = remComp.getAttribute("data-remover-comparar");
      if (alvoRem) salvar(ler().filter(function (n) { return n !== alvoRem; }));
      return;
    }
    if (e.target.closest && e.target.closest("[data-limpar-comparar-pagina]")) {
      salvar([]);
      return;
    }
    if (e.target.id !== "botao-limpar-comparar") return;
    salvar([]);
    document.querySelectorAll(".checkbox-comparar").forEach(function (cb) { cb.checked = false; });
    pintarBotoesComparar([]);
    atualizarBarra();
    anunciar(lodoutT("Seleção para comparar limpa"));
  });
})();
(function () {
  var CHAVE = "lodout_ultima_visita";
  function lerAnterior() {
    try { return JSON.parse(localStorage.getItem(CHAVE) || "{}"); } catch (e) { return {}; }
  }
  try {
    var anterior = lerAnterior();
    var atual = {};
    document.querySelectorAll("table.tabela-candidatos tbody tr[data-nome], .grade-cards .cartao-item[data-nome]").forEach(function (tr) {
      var nome = tr.getAttribute("data-nome");
      var nota = parseInt(tr.getAttribute("data-nota"), 10);
      if (!nome || isNaN(nota)) return;
      atual[nome] = nota;
      var antes = anterior[nome];
      if (antes === undefined || antes === nota) return;
      var celulaNota = tr.querySelector(".celula-nota, .cartao-item-nota-area");
      if (!celulaNota) return;
      var subiu = nota > antes;
      var selo = document.createElement("span");
      selo.className = "selo-mudou-nota " + (subiu ? "tendencia-alta" : "tendencia-baixa");
      selo.title = lodoutT(subiu ? "Nota subiu de {antes} para {nota} desde sua última visita" : "Nota caiu de {antes} para {nota} desde sua última visita", {antes: antes, nota: nota});
      selo.setAttribute("aria-label", lodoutT(subiu ? "Nota subiu {n} pontos desde sua última visita" : "Nota caiu {n} pontos desde sua última visita", {n: Math.abs(nota - antes)}));
      var seta = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      seta.setAttribute("class", "icone-ui icone-ph icone-ui-seta-" + (subiu ? "cima" : "baixo"));
      seta.setAttribute("viewBox", "0 0 56 56");
      seta.setAttribute("aria-hidden", "true");
      seta.setAttribute("focusable", "false");
      var tracado = document.createElementNS("http://www.w3.org/2000/svg", "path");
      // Mesmos desenhos de seta-cima/seta-baixo em partials/_icons.html (Framework7 Icons).
      tracado.setAttribute("d", subiu
        ? "M27.988 50.137c1.22 0 2.11-.844 2.11-2.063V17.207l-.188-4.992l7.008 7.687l5.344 5.25c.375.375.937.563 1.476.563c1.172 0 2.04-.89 2.04-2.04c0-.562-.212-1.054-.657-1.523L29.56 6.566c-.446-.468-.985-.703-1.57-.703c-.563 0-1.102.235-1.548.703L10.88 22.152c-.445.47-.656.961-.656 1.524c0 1.148.867 2.039 2.015 2.039c.563 0 1.125-.188 1.5-.563l5.32-5.25l7.032-7.71l-.188 5.015v30.867c0 1.219.867 2.063 2.086 2.063"
        : "M27.988 5.863c-1.218 0-2.086.844-2.086 2.063v30.867l.188 5.016l-7.031-7.711l-5.32-5.25c-.376-.375-.938-.563-1.5-.563c-1.15 0-2.016.89-2.016 2.04c0 .562.21 1.054.656 1.523L26.44 49.434c.446.468.985.703 1.547.703c.586 0 1.125-.235 1.57-.703L45.12 33.848c.445-.47.656-.961.656-1.524c0-1.148-.867-2.039-2.039-2.039c-.539 0-1.101.188-1.476.563l-5.344 5.25l-7.008 7.687l.188-4.992V7.926c0-1.219-.89-2.063-2.11-2.063");
      seta.appendChild(tracado);
      selo.appendChild(seta);
      selo.appendChild(document.createTextNode(" " + Math.abs(nota - antes)));
      celulaNota.appendChild(selo);
    });
    if (Object.keys(atual).length) {
      var combinado = {};
      var chavesAnt = Object.keys(anterior);
      for (var i = 0; i < chavesAnt.length; i++) combinado[chavesAnt[i]] = anterior[chavesAnt[i]];
      var chavesAt = Object.keys(atual);
      for (var j = 0; j < chavesAt.length; j++) combinado[chavesAt[j]] = atual[chavesAt[j]];
      var todas = Object.keys(combinado);
      if (todas.length > 500) {
        var excesso = todas.length - 500;
        for (var k = 0; k < excesso; k++) delete combinado[todas[k]];
      }
      localStorage.setItem(CHAVE, JSON.stringify(combinado));
    }
  } catch (e) {}
})();
document.addEventListener("keydown", function (e) {
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
  var spot = document.getElementById("spotlight-overlay");
  if (spot && !spot.hidden) return;
  var ativo = document.activeElement;
  var campoAberto = ativo && (ativo.tagName === "INPUT"
    || ativo.tagName === "TEXTAREA" || ativo.tagName === "SELECT"
    || ativo.isContentEditable);
  if (campoAberto) return;
  var id = e.key === "ArrowLeft" ? "link-pagina-anterior" : "link-pagina-seguinte";
  var link = document.getElementById(id);
  if (!link) return;
  e.preventDefault();
  link.click();
});

// ============================================================
// Table keyboard navigation (Base-inspired: arrow keys to navigate,
// Enter to open, Escape to clear selection)
// Works on .tabela-candidatos tables in list mode
// ============================================================
(function () {
  var tabela = document.querySelector(".tabela-candidatos.tabela-itens tbody");
  if (!tabela) return;

  var linhas = Array.prototype.slice.call(tabela.querySelectorAll("tr[data-nome]"));
  if (!linhas.length) return;

  var indiceAtivo = -1;

  function limparSelecao() {
    if (indiceAtivo >= 0 && linhas[indiceAtivo]) {
      linhas[indiceAtivo].classList.remove("linha-focada");
    }
    indiceAtivo = -1;
  }

  function focarLinha(novoIndice) {
    limparSelecao();
    indiceAtivo = Math.max(0, Math.min(novoIndice, linhas.length - 1));
    var linha = linhas[indiceAtivo];
    linha.classList.add("linha-focada");
    linha.scrollIntoView({ block: "nearest", behavior: "smooth" });
    // Focus the first focusable element in the row for screen readers
    var link = linha.querySelector(".link-item");
    if (link) link.focus({ preventScroll: true });
  }

  document.addEventListener("keydown", function (e) {
    // Only activate when not in a form field and table is visible
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA" || e.target.tagName === "SELECT" || e.target.isContentEditable) return;

    var spot = document.getElementById("spotlight-overlay");
    if (spot && !spot.hidden) return;

    var tabelaWrap = document.querySelector(".tabela-wrap");
    if (!tabelaWrap) return;

    // Check if table is in viewport (rough check)
    var rect = tabelaWrap.getBoundingClientRect();
    if (rect.bottom < 0 || rect.top > window.innerHeight) return;

    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (indiceAtivo === -1) {
        focarLinha(0);
      } else if (indiceAtivo < linhas.length - 1) {
        focarLinha(indiceAtivo + 1);
      }
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (indiceAtivo === -1) {
        focarLinha(linhas.length - 1);
      } else if (indiceAtivo > 0) {
        focarLinha(indiceAtivo - 1);
      }
    } else if (e.key === "Enter") {
      if (indiceAtivo >= 0) {
        var link = linhas[indiceAtivo].querySelector(".link-item");
        if (link) {
          e.preventDefault();
          link.click();
        }
      }
    } else if (e.key === "Escape") {
      if (indiceAtivo >= 0) {
        e.preventDefault();
        limparSelecao();
      }
    } else if (e.key === "Home") {
      e.preventDefault();
      focarLinha(0);
    } else if (e.key === "End") {
      e.preventDefault();
      focarLinha(linhas.length - 1);
    }
  });

  // Clear selection on click outside
  document.addEventListener("click", function (e) {
    if (!tabela.contains(e.target) && indiceAtivo >= 0) {
      limparSelecao();
    }
  });
})();

// ============================================================
// Table density toggle (Base-inspired: compact/cozy/comfortable)
// ============================================================
(function () {
  var botoes = document.querySelectorAll(".btn-densidade[data-densidade]");
  if (!botoes.length) return;

  var tabela = document.querySelector(".tabela-candidatos.tabela-itens");
  var seletor = document.querySelector(".seletor-densidade");
  if (!tabela || !seletor) return;

  // Load saved preference
  var salva = localStorage.getItem("tabela-densidade");
  if (salva) {
    aplicarDensidade(salva);
  } else {
    // Default to confortavel
    aplicarDensidade("confortavel");
  }

  function aplicarDensidade(densidade) {
    // Update table classes
    tabela.classList.remove("tabela-densidade-compacta", "tabela-densidade-confortavel", "tabela-densidade-espacosa");
    tabela.classList.add("tabela-densidade-" + densidade);

    // Update button states
    botoes.forEach(function (btn) {
      var ativo = btn.getAttribute("data-densidade") === densidade;
      btn.setAttribute("aria-pressed", ativo ? "true" : "false");
    });

    // Save preference
    localStorage.setItem("tabela-densidade", densidade);
  }

  botoes.forEach(function (btn) {
    btn.addEventListener("click", function () {
      var densidade = this.getAttribute("data-densidade");
      aplicarDensidade(densidade);
    });
  });

  // Show/hide density selector based on view mode
  function atualizarVisibilidadeDensidade() {
    var verLista = document.querySelector(".faixa-lista");
    if (verLista && !verLista.hidden) {
      seletor.hidden = false;
    } else {
      seletor.hidden = true;
    }
  }

  // Initial check
  atualizarVisibilidadeDensidade();

  // Watch for view changes (vitrine/lista)
  var observer = new MutationObserver(function () {
    atualizarVisibilidadeDensidade();
  });
  observer.observe(document.body, { attributes: true, subtree: true, attributeFilter: ["class", "hidden"] });
})();



// ============================================================
// Keyboard Shortcuts Help Dialog (Base-inspired: ? / Cmd+/)
// ============================================================
(function () {
  var overlay = document.getElementById("atalhos-ajuda");
  // Estacionada (11/12): a janela de ajuda ainda não tem CSS; aberta pelo
  // "?" ela aparecia sem forma e travava a rolagem. O botão do topo também
  // está escondido (style.css). Para religar, estilize a janela e tire isto.
  if (!overlay || !overlay.hasAttribute("data-pronta")) return;

  var fecharBtn = document.getElementById("atalhos-ajuda-fechar");
  var modal = overlay.querySelector(".atalhos-ajuda-modal");

  function abrir() {
    overlay.hidden = false;
    overlay.setAttribute("aria-hidden", "false");
    document.body.style.overflow = "hidden";
    // Focus trap
    var focusable = modal.querySelectorAll("button, [href], input, select, textarea, [tabindex]:not([tabindex='-1'])");
    if (focusable.length) {
      focusable[0].focus();
    }
  }

  function fechar() {
    overlay.hidden = true;
    overlay.setAttribute("aria-hidden", "true");
    document.body.style.overflow = "";
  }

  // Open with ? or Cmd+/
  document.addEventListener("keydown", function (e) {
    // Digitando num campo (busca, preço): o "?" é texto, não atalho.
    var alvo = e.target;
    if (alvo && (alvo.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(alvo.tagName))) return;
    var isQuestion = e.key === "?" || (e.key === "/" && e.shiftKey);
    var isCmdSlash = (e.metaKey || e.ctrlKey) && e.key === "/";
    if (isQuestion || isCmdSlash) {
      e.preventDefault();
      if (overlay.hidden) {
        abrir();
      } else {
        fechar();
      }
    }
    // Close with Esc
    if (e.key === "Escape" && !overlay.hidden) {
      e.preventDefault();
      fechar();
    }
  });

  // Close on backdrop click
  overlay.addEventListener("click", function (e) {
    if (e.target === overlay) {
      fechar();
    }
  });

  // Close button
  if (fecharBtn) {
    fecharBtn.addEventListener("click", fechar);
  }

  // Focus trap inside modal
  modal.addEventListener("keydown", function (e) {
    if (e.key !== "Tab") return;
    var focusable = modal.querySelectorAll("button, [href], input, select, textarea, [tabindex]:not([tabindex='-1'])");
    var first = focusable[0];
    var last = focusable[focusable.length - 1];
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  });
})();




if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(function () {});
}
(function () {
  var topo = document.querySelector("header.topo");
  if (!topo) return;
  function atualizar() {
    document.documentElement.style.setProperty(
      "--altura-topo", topo.getBoundingClientRect().height + "px");
  }
  try {
    atualizar();
    if (window.ResizeObserver) new ResizeObserver(atualizar).observe(topo);
    else window.addEventListener("resize", atualizar);
  } catch (e) {}
})();
(function () {
  var botao = document.getElementById("botao-topo");
  if (!botao) return;
  // Aparece só ao rolar para CIMA (crítica 29/11, 2ª rodada): rolando
  // para baixo, ele ficava por cima da estrela dos cartões no celular.
  // Quem sobe a página é quem quer voltar ao topo.
  var ultimoY = window.scrollY;
  function atualizar() {
    var y = window.scrollY;
    if (y < 600) botao.hidden = true;
    else if (y < ultimoY - 4) botao.hidden = false;
    else if (y > ultimoY + 4) botao.hidden = true;
    ultimoY = y;
  }
  document.addEventListener("scroll", atualizar, { passive: true });
  botao.addEventListener("click", function (e) {
    var reduzirMovimento = window.matchMedia
      && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollTo({ top: 0, behavior: reduzirMovimento ? "auto" : "smooth" });
    if (e && e.detail === 0) {
      var alvo = document.getElementById("conteudo");
      if (alvo) {
        if (!alvo.hasAttribute("tabindex")) alvo.setAttribute("tabindex", "-1");
        alvo.focus({ preventScroll: true });
      }
    }
  });
  try { atualizar(); } catch (e) {}
})();
(function () {
  function contarFavoritos() {
    try {
      var favoritos = JSON.parse(localStorage.getItem("lodout_favoritos") || "{}");
      return Object.keys(favoritos).length;
    } catch (e) { return 0; }
  }
  function atualizarBadge() {
    var badge = document.getElementById("contagem-favoritos");
    if (!badge) return;
    var n = contarFavoritos();
    badge.textContent = n;
    badge.hidden = n === 0;
  }
  try { atualizarBadge(); } catch (e) {}
  document.addEventListener("click", function (e) {
    if (e.target.closest(".botao-favorito") || e.target.id === "botao-favoritos") {
      setTimeout(atualizarBadge, 0);
    }
  });
  window.addEventListener("storage", function (e) {
    if (e.key === "lodout_favoritos") {
      try { atualizarBadge(); } catch (err) {}
    }
  });
  window.addEventListener("pageshow", function () {
    try { atualizarBadge(); } catch (err) {}
  });
  document.addEventListener("keydown", function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key !== "f" && e.key !== "F") return;
    var spot = document.getElementById("spotlight-overlay");
    if (spot && !spot.hidden) return;
    if (document.querySelector("dialog[open]")) return;
    var ativo = document.activeElement;
    var campoAberto = ativo && (ativo.tagName === "INPUT"
      || ativo.tagName === "TEXTAREA" || ativo.tagName === "SELECT"
      || ativo.isContentEditable);
    if (campoAberto) return;
    var botao = document.getElementById("botao-favoritos");
    if (botao) botao.click();
  });
})();
(function () {
  var jaPrefetchado = {};
  var totalPrefetch = 0;
  var MAX_PREFETCH = 15;
  var timerIntencao = null;
  var SELETOR = 'a.link-item[href^="/item/"], a.cartao-item-nome[href^="/item/"], a.cartao-item-imagem-link[href^="/item/"]';
  function economizarDados() {
    var conn = navigator.connection || navigator.mozConnection || navigator.webkitConnection;
    if (!conn) return false;
    if (conn.saveData) return true;
    return conn.effectiveType === "slow-2g" || conn.effectiveType === "2g";
  }
  function disparar(link) {
    if (!link || totalPrefetch >= MAX_PREFETCH || economizarDados()) return;
    if (jaPrefetchado[link.href]) return;
    jaPrefetchado[link.href] = true;
    totalPrefetch += 1;
    var tag = document.createElement("link");
    tag.rel = "prefetch";
    tag.href = link.href;
    document.head.appendChild(tag);
  }
  document.addEventListener("mouseover", function (e) {
    var link = e.target.closest && e.target.closest(SELETOR);
    if (!link || jaPrefetchado[link.href]) return;
    clearTimeout(timerIntencao);
    timerIntencao = setTimeout(function () { disparar(link); }, 65);
  });
  document.addEventListener("mouseout", function (e) {
    if (e.target.closest && e.target.closest(SELETOR)) clearTimeout(timerIntencao);
  });
  document.addEventListener("focusin", function (e) {
    var link = e.target.closest && e.target.closest(SELETOR);
    if (link) disparar(link);
  });
})();
(function () {
  var barra = document.createElement("div");
  barra.className = "barra-carregamento";
  barra.setAttribute("aria-hidden", "true");
  document.body.prepend(barra);
  var barraFailsafe = null;
  function iniciarCarregamento() {
    var reduzirMovimento = window.matchMedia
      && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    barra.classList.toggle("sem-animacao", !!reduzirMovimento);
    void barra.offsetWidth;
    barra.classList.add("ativa");
    clearTimeout(barraFailsafe);
    barraFailsafe = setTimeout(function () { barra.classList.remove("ativa"); }, 10000);
  }
  window.addEventListener("pageshow", function () {
    clearTimeout(barraFailsafe);
    barra.classList.remove("ativa");
  });
  document.addEventListener("click", function (e) {
    if (e.defaultPrevented || e.button !== 0) return;
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    var link = e.target.closest("a[href]");
    if (!link || link.target === "_blank" || link.hasAttribute("download")) return;
    var href = link.getAttribute("href");
    if (!href || href.charAt(0) === "#"
        || href.indexOf("mailto:") === 0 || href.indexOf("tel:") === 0
        || href.indexOf("javascript:") === 0) return;
    iniciarCarregamento();
  });
  document.addEventListener("submit", function (e) {
    if (e.defaultPrevented || e.target.target === "_blank") return;
    iniciarCarregamento();
  });
})();
(function () {
  var box = document.querySelector(".simulador-encomenda-box");
  if (!box) return;
  var input = document.getElementById("sim-input-encomenda");
  var slider = document.getElementById("sim-slider-encomenda");
  var precoAtual = parseFloat(box.getAttribute("data-preco-atual")) || 0;
  var maiorEncomenda = parseFloat(box.getAttribute("data-maior-encomenda")) || 0;
  var elEmpate = document.getElementById("sim-empate-val");
  var elLucro = document.getElementById("sim-lucro-val");
  var elRetorno = document.getElementById("sim-retorno-pct");
  var elFila = document.getElementById("sim-fila-status");
  var elFilaDesc = document.getElementById("sim-fila-desc");
  var btnCopiarSimOferta = document.getElementById("btn-copiar-sim-oferta");

  // Mesmo formato do resto do site (fmt.brl): "R$ 1.234,56" e prejuízo
  // como "−R$ 2,82" (revisão 19/11: saía "R$ -2,82").
  function formatarBrl(val) {
    var p = Math.abs(val).toFixed(2).split(".");
    var txt = LODOUT_EN
      ? "R$ " + p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ",") + "." + p[1]
      : "R$ " + p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ".") + "," + p[1];
    return (Math.round(val * 100) < 0 ? "\u2212" : "") + txt;
  }
  // O campo aceita "58,95" ou "58.95" (e "1.234,56").
  function lerValor(txt) {
    var v = String(txt || "").replace(/R\$|\s/g, "");
    if (v.indexOf(",") !== -1) v = v.replace(/\./g, "").replace(",", ".");
    return parseFloat(v);
  }
  function escreverValor(val) {
    return val.toFixed(2).replace(".", ",");
  }
  // Mesma conta de encomenda.liquido/venda_minima: centavos inteiros e o
  // mínimo de R$ 0,01 em cada uma das duas taxas da Steam.
  function liquido(preco) {
    return Math.max(0, Math.floor(Math.min(preco * 100 / 1.15, preco * 100 - 2) + 1e-6)) / 100;
  }
  function vendaMinima(valor) {
    var c = Math.floor(valor * 115);
    while (liquido(c / 100) < valor - 1e-9) c++;
    return c / 100;
  }
  function calcular(valorPago) {
    if (isNaN(valorPago) || valorPago <= 0) return;
    if (btnCopiarSimOferta) {
      btnCopiarSimOferta.setAttribute("data-copiar-preco", escreverValor(valorPago));
    }
    valorPago = Math.round(valorPago * 100) / 100;
    if (valorPago <= 0) return;
    var pontoEmpate = vendaMinima(valorPago);
    if (elEmpate) elEmpate.textContent = formatarBrl(pontoEmpate);
    if (precoAtual > 0) {
      var liquidoVenda = liquido(precoAtual);
      var lucroLiquido = liquidoVenda - valorPago;
      var retornoPct = (lucroLiquido / valorPago) * 100;
      if (elLucro) {
        elLucro.textContent = (Math.round(lucroLiquido * 100) > 0 ? "+" : "") + formatarBrl(lucroLiquido);
        elLucro.className = "simulador-metrica-val " + (lucroLiquido >= 0 ? "texto-positivo" : "texto-perigo");
      }
      if (elRetorno) {
        elRetorno.textContent = (retornoPct > 0.05 ? "+" : retornoPct < -0.05 ? "\u2212" : "") + Math.abs(retornoPct).toFixed(1).replace(".", LODOUT_EN ? "." : ",") + lodoutT("% depois da taxa");
        elRetorno.className = "simulador-metrica-sub " + (retornoPct >= 0 ? "texto-positivo" : "texto-perigo");
      }
    }
    if (elFila && elFilaDesc) {
      if (maiorEncomenda > 0) {
        if (valorPago > maiorEncomenda) {
          elFila.textContent = lodoutT("A maior oferta");
          elFila.className = "simulador-fila-status texto-positivo";
          elFilaDesc.textContent = lodoutT("Acima da maior encomenda ({valor})", {valor: formatarBrl(maiorEncomenda)});
        } else if (Math.abs(valorPago - maiorEncomenda) < 0.01) {
          elFila.textContent = lodoutT("Igual à maior");
          elFila.className = "simulador-fila-status texto-alerta";
          elFilaDesc.textContent = lodoutT("A encomenda mais antiga é atendida antes");
        } else {
          elFila.textContent = lodoutT("Abaixo da maior");
          elFila.className = "simulador-fila-status texto-muted";
          elFilaDesc.textContent = lodoutT("Maior encomenda: {valor}", {valor: formatarBrl(maiorEncomenda)});
        }
      } else {
        elFila.textContent = lodoutT("Oferta aberta");
        elFilaDesc.textContent = lodoutT("Fila desconhecida");
      }
    }
  }

  // Valor que não dá para calcular (vazio, zero, letras): diz o que fazer
  // em vez de deixar na tela o resultado do valor anterior (auditoria
  // 28/11: "abc" e "0" mantinham o status da fila e o lucro antigo, e
  // "Copiar oferta" copiava o valor velho).
  var dicaCopiar = document.getElementById("sim-copiar-dica");
  function invalido(sim) {
    input.setAttribute("aria-invalid", sim ? "true" : "false");
    if (btnCopiarSimOferta) btnCopiarSimOferta.disabled = sim;
    if (dicaCopiar) dicaCopiar.hidden = !sim;
    if (!sim) return;
    if (elFila) {
      elFila.textContent = lodoutT("Valor inválido");
      elFila.className = "simulador-fila-status texto-alerta";
    }
    if (elFilaDesc) elFilaDesc.textContent = lodoutT("Digite um valor maior que zero, como 12,50.");
    if (elEmpate) elEmpate.textContent = "—";
    if (elLucro) {
      elLucro.textContent = "—";
      elLucro.className = "simulador-metrica-val";
    }
    if (elRetorno) {
      elRetorno.textContent = "";
      elRetorno.className = "simulador-metrica-sub";
    }
  }

  // Exemplo clicável (11/12): sem fila, o campo começa vazio e o exemplo
  // só aparecia como texto de fundo. O botão preenche e calcula.
  var botaoExemplo = box.parentNode && box.parentNode.querySelector(".simulador-usar-exemplo");
  if (botaoExemplo && input) {
    botaoExemplo.addEventListener("click", function () {
      input.value = botaoExemplo.getAttribute("data-valor") || "";
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.focus();
    });
  }

  if (input && slider) {
    input.addEventListener("input", function () {
      var val = lerValor(input.value);
      if (!isNaN(val) && val > 0) {
        invalido(false);
        slider.hidden = false;
        slider.value = val;
        calcular(val);
      } else {
        invalido(true);
      }
    });
    input.addEventListener("keydown", function (e) {
      if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
      var atual = lerValor(input.value);
      if (isNaN(atual) || atual <= 0) atual = parseFloat(slider.value) || 0;
      var passo = e.shiftKey ? 1 : 0.1;
      var proximo = Math.max(0.01, atual + (e.key === "ArrowUp" ? passo : -passo));
      e.preventDefault();
      input.value = escreverValor(proximo);
      slider.hidden = false;
      slider.value = proximo;
      invalido(false);
      calcular(proximo);
    });
    input.addEventListener("blur", function () {
      var val = lerValor(input.value);
      if (!isNaN(val) && val > 0) input.value = escreverValor(val);
    });
    slider.addEventListener("input", function () {
      var val = parseFloat(slider.value);
      input.value = escreverValor(val);
      invalido(false);
      calcular(val);
    });
    var valInicial = lerValor(input.value);
    if (!isNaN(valInicial)) calcular(valInicial);

  }
})();

/* Helper de Toast e Botão Compartilhar */
(function () {
  var toast = document.getElementById("toast-notificacao");
  var toastTimer = null;

  function mostrarToast(msg) {
    if (!toast) return;
    toast.textContent = msg;
    toast.hidden = false;
    toast.classList.add("visivel");
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      toast.classList.remove("visivel");
      setTimeout(function () { toast.hidden = true; }, 300);
    }, 3000);
  }
  window.lodoutToast = mostrarToast;

  var btnCompartilhar = document.querySelector(".botao-compartilhar");
  if (btnCompartilhar) {
    btnCompartilhar.addEventListener("click", function () {
      var nome = btnCompartilhar.getAttribute("data-nome") || "";
      var nota = btnCompartilhar.getAttribute("data-nota") || "";
      var preco = btnCompartilhar.getAttribute("data-preco") || "";
      var url = btnCompartilhar.getAttribute("data-url") || window.location.href;

      var texto = lodoutT("🔥 {nome} no Lodout", {nome: nome}) + "\n" +
                  lodoutT("📊 Nota: {nota} · Preço: {preco}", {nota: nota, preco: preco}) + "\n" +
                  lodoutT("Análise completa e simulador de lucro no link:") + "\n" + url;

      function ativarSucesso() {
        btnCompartilhar.classList.add("copiado");
        btnCompartilhar.setAttribute("aria-pressed", "true");
        var txtSpan = btnCompartilhar.querySelector(".texto-compartilhar");
        if (txtSpan) txtSpan.textContent = lodoutT("Copiado!");
        mostrarToast(lodoutT("✓ Resumo e link da skin copiados!"));
        clearTimeout(btnCompartilhar._compartilharTimer);
        btnCompartilhar._compartilharTimer = setTimeout(function () {
          btnCompartilhar.classList.remove("copiado");
          btnCompartilhar.removeAttribute("aria-pressed");
          if (txtSpan) txtSpan.textContent = lodoutT("Compartilhar");
        }, 2200);
      }

      copiarComFallback(texto, btnCompartilhar, ativarSucesso, function () {
        mostrarToast(lodoutT("Link do item: {url}", {url: url}));
      });
    });
  }
})();

// Alertas locais no navegador (Fase 1): sem login, sem e-mail, sem cookie.
// Guarda regras por item em localStorage["lodout_alertas_locais"] e checa
// contra /api/resumo-itens ao abrir a lista ou a página do item.
(function () {
  var CHAVE = "lodout_alertas_locais";
  var CHAVE_DISP = "lodout_alertas_dispensados";
  var CHAVE_FAV = "lodout_favoritos";

  function lerAlertas() {
    try { return JSON.parse(localStorage.getItem(CHAVE) || "{}"); } catch (e) { return {}; }
  }
  function salvarAlertas(obj) {
    try { localStorage.setItem(CHAVE, JSON.stringify(obj)); } catch (e) {}
  }
  function lerDispensados() {
    try { return JSON.parse(localStorage.getItem(CHAVE_DISP) || "{}"); } catch (e) { return {}; }
  }
  function salvarDispensados(obj) {
    try { localStorage.setItem(CHAVE_DISP, JSON.stringify(obj)); } catch (e) {}
  }
  function hojeChave() {
    var d = new Date();
    return d.getFullYear() + "-" + ("0" + (d.getMonth() + 1)).slice(-2) + "-" + ("0" + d.getDate()).slice(-2);
  }
  function formatarReais(v) {
    var n = Number(v);
    if (!isFinite(n)) return "";
    var s = n.toFixed(2);
    return "R$ " + (LODOUT_EN ? s : s.replace(".", ","));
  }
  function resumirRegra(regra) {
    var partes = [];
    if (regra.preco_abaixo) {
      partes.push(lodoutT("preço ≤ {meta}", { meta: formatarReais(regra.preco_abaixo) }));
    }
    if (regra.nota_subir) {
      partes.push(lodoutT("nota +{pts} pts (base {base})", {
        pts: regra.nota_subir,
        base: regra.nota_base !== null && regra.nota_base !== undefined ? regra.nota_base : "?"
      }));
    }
    return partes.join(" · ");
  }

  // 1) Formulário na página /item
  var form = document.querySelector("[data-alerta-local-form]");
  if (form) {
    var nomeItem = form.getAttribute("data-item-nome") || "";
    var nomeFmt = form.getAttribute("data-item-nome-fmt") || nomeItem;
    var notaAtualRaw = form.getAttribute("data-item-nota");
    var notaAtual = notaAtualRaw !== "" && notaAtualRaw !== null ? parseInt(notaAtualRaw, 10) : null;
    var inputPreco = form.querySelector("input[name='preco_abaixo']");
    var inputNota = form.querySelector("input[name='nota_subir']");
    var btnRemover = form.querySelector(".alerta-local-remover");
    var statusEl = form.querySelector(".alerta-local-status");
    var seloEl = document.getElementById("selo-alerta-local");
    var cardAlerta = document.getElementById("alerta-local");
    var btnSalvar = form.querySelector(".alerta-local-salvar");
    // Estado "alerta ativo" (11/12): moldura em destaque e o botão diz
    // "Atualizar alerta" enquanto houver regra salva para este item.
    function marcarAtivo(ativo) {
      if (cardAlerta) cardAlerta.classList.toggle("alerta-local-ativo", ativo);
      if (btnSalvar) btnSalvar.textContent = lodoutT(ativo ? "Atualizar alerta" : "Salvar alerta");
    }

    function hidratarForm() {
      var todos = lerAlertas();
      var regra = todos[nomeItem];
      if (regra) {
        if (inputPreco) inputPreco.value = regra.preco_abaixo ? String(regra.preco_abaixo) : "";
        if (inputNota) inputNota.value = regra.nota_subir ? String(regra.nota_subir) : "";
        if (btnRemover) btnRemover.hidden = false;
        if (seloEl) seloEl.hidden = false;
        marcarAtivo(true);
        if (statusEl) {
          statusEl.textContent = lodoutT("Alerta ativo: ") + resumirRegra(regra);
          statusEl.hidden = false;
        }
      } else {
        if (btnRemover) btnRemover.hidden = true;
        if (seloEl) seloEl.hidden = true;
      }
    }
    hidratarForm();

    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var pVal = inputPreco && inputPreco.value ? parseFloat(String(inputPreco.value).replace(",", ".")) : null;
      var nVal = inputNota && inputNota.value ? parseInt(inputNota.value, 10) : null;
      if (!(pVal > 0) && !(nVal >= 1)) {
        if (statusEl) {
          statusEl.textContent = lodoutT("Preencha um preço ou quantos pontos a nota deve subir.");
          statusEl.hidden = false;
        }
        return;
      }
      var todos = lerAlertas();
      var anterior = todos[nomeItem];
      var notaBase = (anterior && typeof anterior.nota_base === "number" && anterior.nota_subir === nVal)
        ? anterior.nota_base
        : notaAtual;
      todos[nomeItem] = {
        name_fmt: nomeFmt,
        preco_abaixo: (pVal > 0) ? Math.round(pVal * 100) / 100 : null,
        nota_subir: (nVal >= 1) ? nVal : null,
        nota_base: isFinite(notaBase) ? notaBase : null,
        criado_em: Date.now()
      };
      salvarAlertas(todos);
      try {
        var favs = JSON.parse(localStorage.getItem(CHAVE_FAV) || "{}");
        if (!favs[nomeItem]) {
          favs[nomeItem] = true;
          localStorage.setItem(CHAVE_FAV, JSON.stringify(favs));
          document.querySelectorAll(".botao-favorito[data-favorito]").forEach(function (b) {
            if (b.getAttribute("data-favorito") === nomeItem) {
              b.classList.add("favoritado");
              b.setAttribute("aria-pressed", "true");
            }
          });
        }
      } catch (err) {}
      if (btnRemover) btnRemover.hidden = false;
      if (seloEl) seloEl.hidden = false;
      marcarAtivo(true);
      if (statusEl) {
        statusEl.textContent = lodoutT("Alerta ativo: ") + resumirRegra(todos[nomeItem]);
        statusEl.hidden = false;
      }
      anunciar("Alerta salvo neste navegador.");
    });

    if (btnRemover) {
      btnRemover.addEventListener("click", function () {
        var todos = lerAlertas();
        delete todos[nomeItem];
        salvarAlertas(todos);
        if (inputPreco) inputPreco.value = "";
        if (inputNota) inputNota.value = "";
        btnRemover.hidden = true;
        if (seloEl) seloEl.hidden = true;
        marcarAtivo(false);
        if (statusEl) {
          statusEl.textContent = lodoutT("Alerta removido.");
          statusEl.hidden = false;
        }
        anunciar("Alerta removido.");
      });
    }
  }

  // Botão "Alerta" do topo do item: abre a gaveta e foca o campo. Fica
  // antes do banner, que sai cedo quando não há alerta salvo (diagnóstico
  // de 22/12: para quem nunca salvou um alerta, o botão só rolava até a
  // gaveta fechada).
  var btnAlerta = document.querySelector(".item-btn-alerta");
  var gavetaAlerta = document.getElementById("gaveta-alerta");
  if (btnAlerta && gavetaAlerta) {
    btnAlerta.addEventListener("click", function () {
      gavetaAlerta.open = true;
      var campo = gavetaAlerta.querySelector("input");
      if (campo) setTimeout(function () { campo.focus(); }, 150);
    });
  }

  // 2) Banner no topo quando algum alerta salvo dispara
  var banner = document.getElementById("banner-alertas-locais");
  if (!banner || !window.fetch) return;
  var regras = lerAlertas();
  var nomes = Object.keys(regras);
  if (!nomes.length) return;
  var hoje = hojeChave();
  var dispensados = lerDispensados();
  var ativos = nomes.filter(function (n) { return dispensados[n] !== hoje; });
  if (!ativos.length) return;

  var qs = ativos.slice(0, 50).map(function (n) { return "nome=" + encodeURIComponent(n); }).join("&");
  fetch("/api/resumo-itens?" + qs, { credentials: "same-origin" })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (data) {
      if (!data || !data.itens) return;
      var disparados = [];
      ativos.forEach(function (nome) {
        var regra = regras[nome];
        var atual = data.itens[nome];
        if (!regra || !atual) return;
        var motivos = [];
        if (regra.preco_abaixo && typeof atual.price === "number" && atual.price <= regra.preco_abaixo) {
          motivos.push(lodoutT("Preço caiu para {preco} (meta: {meta})", {
            preco: atual.price_fmt || formatarReais(atual.price),
            meta: formatarReais(regra.preco_abaixo)
          }));
        }
        if (regra.nota_subir && typeof atual.score === "number" && typeof regra.nota_base === "number") {
          var diff = atual.score - regra.nota_base;
          if (diff >= regra.nota_subir) {
            motivos.push(lodoutT("Nota subiu para {nota} (+{diff} pts)", {
              nota: atual.score,
              diff: diff
            }));
          }
        }
        if (motivos.length) {
          disparados.push({
            nome: nome,
            nome_fmt: atual.name_fmt || regra.name_fmt || nome,
            motivos: motivos
          });
        }
      });
      if (!disparados.length) return;

      banner.textContent = "";
      var cab = document.createElement("p");
      cab.className = "banner-alertas-titulo";
      cab.textContent = lodoutT("Seus alertas dispararam");
      banner.appendChild(cab);

      var ul = document.createElement("ul");
      ul.className = "banner-alertas-lista";
      disparados.forEach(function (d) {
        var li = document.createElement("li");
        li.className = "banner-alerta-item";

        var info = document.createElement("div");
        info.className = "banner-alerta-info";
        var link = document.createElement("a");
        link.className = "banner-alerta-link";
        link.href = "/item/" + encodeURIComponent(d.nome);
        link.textContent = d.nome_fmt;
        var mot = document.createElement("span");
        mot.className = "banner-alerta-motivo";
        mot.textContent = d.motivos.join(" · ");
        info.appendChild(link);
        info.appendChild(mot);

        var btnDisp = document.createElement("button");
        btnDisp.type = "button";
        btnDisp.className = "botao-link banner-alerta-dispensar";
        btnDisp.textContent = lodoutT("Dispensar");
        btnDisp.addEventListener("click", function () {
          var disp = lerDispensados();
          disp[d.nome] = hoje;
          salvarDispensados(disp);
          li.remove();
          if (!ul.children.length) banner.hidden = true;
        });

        li.appendChild(info);
        li.appendChild(btnDisp);
        ul.appendChild(li);
      });
      banner.appendChild(ul);
      banner.hidden = false;
    })
    .catch(function () {});

})();
