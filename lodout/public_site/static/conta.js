(function () {
"use strict";
document.documentElement.classList.add("js-ativo");
var EN = document.documentElement.getAttribute("data-idioma") === "en";
var TEXTOS_EN = {
"Lucrar {meta}%": "Profit {meta}%",
"copiado · cole em “O comprador paga”": "copied · paste into “Buyer pays”",
"não deu: copie à mão": "didn't work: copy it by hand",
"Copiado: {n}. Na Steam, cole no campo O comprador paga.": "Copied: {n}. On Steam, paste it into the Buyer pays field.",
"Não foi possível copiar. O valor é {n}.": "Could not copy. The value is {n}.",
"O comprador paga {a} · você recebe ≈ {b}. Clique para copiar e cole em “O comprador paga” na Steam.": "The buyer pays {a} · you receive ≈ {b}. Click to copy and paste into “Buyer pays” on Steam.",
"Copiar {preco}, preço sem prejuízo de {nome}": "Copy {preco}, break-even price for {nome}",
"Copiar {preco}, preço para lucrar {meta}% em {nome}": "Copy {preco}, price for a {meta}% profit on {nome}",
"A busca do seu inventário está demorando mais que o normal. ": "Fetching your inventory is taking longer than usual. ",
"Recarregar a página": "Reload the page",
"lucro e preços completos": "profit and prices complete",
"Sem conexão: não salvou. Tente de novo.": "No connection: not saved. Try again.",
"Muitos valores em pouco tempo: espere alguns segundos e aperte Enter de novo.": "Too many values in a short time: wait a few seconds and press Enter again.",
"Não foi possível salvar agora. Tente de novo em instantes.": "Could not save right now. Try again in a moment.",
"Não foi possível salvar. Tente de novo.": "Could not save. Try again.",
"Remover {nome} da sua lista? Se ele ainda estiver no seu inventário da Steam, volta na próxima atualização, sem o valor pago.": "Remove {nome} from your list? If it is still in your Steam inventory, it comes back on the next update, without the price paid.",
"Você recebe ≈ ": "You receive ≈ ",
" pelas {n},": " for the {n},",
" depois da taxa": " after the fee",
"prejuízo": "loss",
"lucro": "profit",
" cada · ": " each · ",
"Já vem o preço do seu anúncio. Corrija se vendeu por outro valor.": "This is your listing price. Correct it if you sold for a different amount.",
"Já vem o preço para lucrar {meta}%, o recomendado na sua conta. Corrija se vendeu por outro valor.": "This is the price for a {meta}% profit, the one recommended in your account. Correct it if you sold for a different amount.",
"Já vem o preço de hoje. Corrija se vendeu por outro valor.": "This is today's price. Correct it if you sold for a different amount.",
"Você recebe (total)": "You receive (total)",
"Você recebe": "You receive",
"Você pagou (total)": "You paid (total)",
"Você pagou": "You paid",
"Prejuízo": "Loss",
"Lucro": "Profit",
"Se vender por esse preço, você recebe ≈ ": "If you sell at this price, you receive ≈ ",
"O preço que você informou antes. Mude se alterou o anúncio.": "The price you entered before. Change it if you changed the listing.",
"Já vem o preço para lucrar {meta}%, o recomendado na sua conta. Corrija se anunciou por outro valor.": "This is the price for a {meta}% profit, the one recommended in your account. Correct it if you listed it for a different amount.",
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
function setupDetailsAriaExpanded() {
Array.prototype.forEach.call(document.querySelectorAll("details"), function (details) {
var summary = details.querySelector("summary");
if (!summary) return;
details.setAttribute("aria-expanded", details.hasAttribute("open") ? "true" : "false");
summary.addEventListener("click", function (e) {
setTimeout(function () {
details.setAttribute("aria-expanded", details.hasAttribute("open") ? "true" : "false");
}, 0);
});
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
if (campo.form.classList.contains("form-meta-lucro") && window.fetch) {
clearTimeout(metaEspera);
metaEspera = setTimeout(function () { trocarMeta(campo); }, 400);
return;
}
campo.form.submit();
});
var metaEspera = null;
document.addEventListener("input", function (e) {
var barra = e.target;
if (!barra.matches || !barra.matches(".form-meta-lucro [name=\"meta\"]")) return;
aplicarMeta(Number(barra.value));
});
function pintarBarra(barra) {
var min = Number(barra.min) || 1, max = Number(barra.max) || 100;
barra.style.setProperty("--pct", ((Number(barra.value) - min) / (max - min) * 100) + "%");
}
Array.prototype.forEach.call(document.querySelectorAll('.form-meta-lucro [name="meta"]'), pintarBarra);
function lerReais(texto) {
var v = String(texto || "").replace(/R\$/g, "").replace(/[\s\u00a0]/g, "");
if (!v) return NaN;
if (v.indexOf(",") !== -1) v = v.replace(/\./g, "").replace(",", ".");
return Number(v);
}
function aplicarMeta(meta) {
Array.prototype.forEach.call(document.querySelectorAll('.form-meta-lucro input[name="meta"]'), pintarBarra);
Array.prototype.forEach.call(document.querySelectorAll("[data-meta-lucro-valor]"), function (el) {
el.textContent = meta + "%";
});
Array.prototype.forEach.call(document.querySelectorAll('.form-meta-lucro [name="meta"]'), function (el) {
el.setAttribute("aria-valuetext", meta + "%");
});
Array.prototype.forEach.call(document.querySelectorAll("[data-meta-rotulo]"), function (el) {
el.textContent = T("Lucrar {meta}%", { meta: meta });
});
Array.prototype.forEach.call(document.querySelectorAll("[data-meta-num]"), function (el) {
el.textContent = String(meta);
});
Array.prototype.forEach.call(document.querySelectorAll("tr.linha-posicao"), function (tr) {
var empate = Number(tr.getAttribute("data-empate") || 0);
if (!empate) return;
texto(tr.querySelector('[data-campo="alvo"]'), reais(empate * (1 + meta / 100)));
titulosVenda(tr);
var pnl = lucroDe(tr);
var campoCusto = tr.querySelector('input[name="cost"]');
var custo = campoCusto ? (lerReais(campoCusto.value) || 0) : 0;
var qtd = Math.max(1, Number(tr.getAttribute("data-qtd") || 1));
var custoTotal = custo * qtd;
var atingiu = false;
if (custoTotal > 0 && pnl !== null) {
var pct = (pnl / custoTotal) * 100;
atingiu = pct >= meta;
}
tr.setAttribute("data-meta-atingida", atingiu ? "1" : "0");
var lucroEl = tr.querySelector('[data-campo="lucro"]');
if (lucroEl) {
var selo = lucroEl.querySelector(".selo-meta-atingida");
if (atingiu) {
if (!selo) {
selo = document.createElement("span");
selo.className = "selo-meta-atingida";
selo.textContent = "na meta";
lucroEl.appendChild(selo);
}
selo.title = "Atingiu a meta de " + meta + "% de lucro se vender hoje";
} else if (selo) {
selo.remove();
}
}
});
aplicar();
}
var metaEnviando = false, metaDeNovo = false;
function trocarMeta(seletor) {
var form = seletor.form;
if (metaEnviando) { metaDeNovo = true; return; }
metaEnviando = true;
var enviada = seletor.value;
var terminar = function () {
metaEnviando = false;
if (metaDeNovo) {
metaDeNovo = false;
if (seletor.value !== enviada) trocarMeta(seletor);
}
};
fetch(form.action, {
method: "POST", body: new FormData(form),
headers: { "Accept": "application/json" }, credentials: "same-origin",
keepalive: true
}).then(function (resp) {
return resp.ok ? resp.json() : Promise.reject();
}).then(function (d) {
if (!d || !d.ok) return Promise.reject();
aplicarMeta(Number(d.meta));
terminar();
}).catch(function () { form.submit(); });
}
function normalizarValor(campo) {
var v = campo.value.replace(/R\$/g, "").replace(/[\s\u00a0]/g, "");
if (v.indexOf(",") !== -1) v = v.replace(/\./g, "");
if (v !== campo.value) campo.value = v;
}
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
if (tr.hidden === mostra) tr.hidden = !mostra;
if (mostra) visiveis++;
});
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
return nomeOrdem(a).localeCompare(nomeOrdem(b), "pt-BR", { numeric: true }) ||
(ia < ib ? -1 : ia > ib ? 1 : 0) || porOrdem;
}
return (chave(grupos[ia]) - chave(grupos[ib])) || (ia < ib ? -1 : ia > ib ? 1 : 0) || porOrdem;
});
var nenhum = document.querySelector("[data-conta-nenhum]");
var ativo = document.activeElement;
var digitando = ativo && ativo.classList && ativo.classList.contains("input-custo") && corpo.contains(ativo);
var mudou = ordenadas.some(function (tr, i) { return todas[i] !== tr; });
if (mudou && !digitando) ordenadas.forEach(function (tr) { corpo.appendChild(tr); });
if (nenhum) {
nenhum.hidden = visiveis > 0;
var nenhumTexto = nenhum.querySelector("[data-nenhum-texto]");
var nenhumBotao = nenhum.querySelector("[data-conta-limpar]");
var termo = estado.busca.trim();
if (nenhumTexto) nenhumTexto.textContent = termo ? "Nenhum item com “" + termo + "”." : "Nenhum item com esse filtro.";
if (nenhumBotao) nenhumBotao.textContent = termo ? "Limpar a busca" : "Mostrar todos";
}
var ultima = null;
ordenadas.forEach(function (tr) {
tr.classList.remove("ultima-visivel");
if (!tr.hidden) ultima = tr;
});
if (ultima) ultima.classList.add("ultima-visivel");
Object.keys(contagem).forEach(function (f) {
var el = ferramentas.querySelector('[data-conta-contagem="' + f + '"]');
if (el) el.textContent = contagem[f];
var bt = el && el.closest(".conta-filtro");
if (bt) bt.classList.toggle("conta-filtro-vazio", contagem[f] === 0 && f !== estado.filtro);
});
var mostrando = ferramentas.querySelector("[data-conta-mostrando]");
if (mostrando) {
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
var comoLer = document.querySelector(".como-ler");
var mostrandoEl = ferramentas.querySelector("[data-conta-mostrando]");
if (comoLer) ferramentas.insertBefore(comoLer, mostrandoEl);
var busca = ferramentas.querySelector("[data-conta-busca]");
var ordem = ferramentas.querySelector("[data-conta-ordem]");
var irBusca = document.querySelector("[data-ir-busca]");
if (irBusca && busca) {
var ultimoY = window.scrollY;
var mostrarIrBusca = function () {
var y = window.scrollY;
if (ferramentas.getBoundingClientRect().bottom > 0) irBusca.hidden = true;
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
var longe = Math.abs(window.scrollY - destino) > 3 * window.innerHeight;
busca.focus({ preventScroll: true });
try {
window.scrollTo({ top: destino, behavior: reduzir || longe ? "instant" : "smooth" });
} catch (erro) {
window.scrollTo(0, destino);
}
});
mostrarIrBusca();
}
var pedida = "";
try { pedida = new URLSearchParams(window.location.search).get("busca") || ""; } catch (erro) {   }
if (pedida && busca) {
busca.value = pedida;
estado.busca = pedida;
}
limparBusca = function () { if (busca) busca.value = ""; estado.busca = ""; };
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
try {
var filtroPedido = new URLSearchParams(window.location.search).get("filtro");
if (filtroPedido && ferramentas.querySelector('[data-conta-filtro="' + filtroPedido + '"]')) {
window.setTimeout(function () { escolherFiltro(filtroPedido); }, 0);
}
} catch (erro) {   }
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
busca.addEventListener("keydown", function (e) {
if (e.key !== "Escape") return;
if (busca.value) { busca.value = ""; estado.busca = ""; aplicar(); e.preventDefault(); }
else { busca.blur(); }
});
}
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
try { window.localStorage.setItem("lodout-conta-ordem", valor); } catch (erro) {   }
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
try {
var guardada = window.localStorage.getItem("lodout-conta-ordem");
if (ordem && guardada && ordem.querySelector('option[value="' + guardada + '"]')) {
ordem.value = guardada;
estado.ordem = guardada;
}
} catch (erro) {   }
if (ordem) ordem.addEventListener("change", function () {
estado.ordem = ordem.value;
try { window.localStorage.setItem("lodout-conta-ordem", ordem.value); } catch (erro) {   }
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
var suave = !(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
alvo.scrollIntoView({ block: "center", behavior: suave ? "smooth" : "auto" });
alvo.focus({ preventScroll: true });
});
}
var avisoCopia = document.querySelector("[data-copiado]");
document.addEventListener("click", function (e) {
var botao = e.target.closest && e.target.closest("[data-copiar]");
if (!botao) return;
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
function titulosVenda(tr) {
var tabela = tr.closest("table");
var taxa = Number((tabela && tabela.getAttribute("data-taxa")) || 15) / 100;
var seletor = document.querySelector('.form-meta-lucro [name="meta"]');
var meta = Number((seletor && seletor.value) || 20) / 100;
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
document.addEventListener("click", function (e) {
var botao = e.target.closest && e.target.closest("[data-ir-ao-campo]");
if (!botao) return;
var campo = botao.closest("tr") && botao.closest("tr").querySelector(".input-custo");
if (campo) campo.focus();
});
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
try { window.sessionStorage.setItem("lodout-conta-recarga", String(tentativas + 1)); } catch (erro) {   }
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
try { window.sessionStorage.removeItem("lodout-conta-recarga"); } catch (erro) {   }
window.location.reload();
});
buscando.appendChild(recarregar);
}
} else {
try { window.sessionStorage.removeItem("lodout-conta-recarga"); } catch (erro) {   }
}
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
cartao.classList.add("card-pronto");
var rotulo = cartao.querySelector("[data-falta-rotulo]");
if (rotulo) rotulo.textContent = "Valor pago";
el.textContent = "Tudo preenchido";
var botaoPreencher = cartao.querySelector("[data-preencher]");
if (botaoPreencher) botaoPreencher.hidden = true;
if (estado.filtro === "sem-valor") setTimeout(function () { escolherFiltro("todos"); }, 1000);
}
} else if (chave === "falta_sub") {
var c2 = el.closest("[data-card-falta]");
el.textContent = totais[chave] || (c2 && c2.classList.contains("card-pronto") ? T("lucro e preços completos") : "");
} else {
texto(el, totais[chave]);
}
if (chave === "lucro") {
el.classList.remove("valor-positivo", "valor-negativo", "card-valor-texto");
if (totais.lucro_classe) el.classList.add(totais.lucro_classe);
}
});
}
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
var aRealcar = [];
function realcar(el) {
if (aRealcar.push(el) > 1) return;
window.requestAnimationFrame(function () {
var lote = aRealcar; aRealcar = [];
lote.forEach(function (e) { e.classList.remove("acabou-de-mudar"); });
void document.body.offsetWidth;
lote.forEach(function (e) { e.classList.add("acabou-de-mudar"); });
});
}
(function () {
if (document.querySelector('[data-conta-filtro="fora"]')) return;
var linhas = document.querySelectorAll("tr.linha-fora");
if (!linhas.length) return;
var ir = function (focar) {
var reduzir = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
linhas[0].scrollIntoView({ block: "nearest", behavior: reduzir ? "auto" : "smooth" });
Array.prototype.forEach.call(linhas, realcar);
var alvo = focar && linhas[0].querySelector("a, input, button, summary");
if (alvo) alvo.focus({ preventScroll: true });
};
var botao = document.querySelector("[data-ir-fora]");
if (botao) { botao.hidden = false; botao.addEventListener("click", function () { ir(true); }); }
var pedido = null;
try { pedido = new URLSearchParams(window.location.search).get("filtro"); } catch (erro) {   }
if (pedido === "fora") window.setTimeout(function () { ir(false); }, 0);
})();
var dialogo = document.getElementById("dialogo-remover");
var formPendente = null;
var botaoDeOrigem = null;
if (dialogo && typeof dialogo.showModal === "function") {
setupFocusTrap(dialogo, "button[value=remover]");
dialogo.addEventListener("close", function () {
var form = formPendente;
formPendente = null;
if (dialogo.returnValue === "remover" && form) {
form.submit();
return;
}
if (botaoDeOrigem) botaoDeOrigem.focus();
});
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
document.addEventListener("keydown", function (e) {
var campo = e.target;
if (e.key !== "Enter" || !campo.classList || !campo.classList.contains("input-custo")) return;
if (!campo.form || !campo.form.classList.contains("salva-sozinho")) return;
normalizarValor(campo);
if (campo.value.trim() === "") {
if (campo.form.getAttribute("data-ultimo")) {
e.preventDefault();
if (campo.form.requestSubmit) campo.form.requestSubmit(); else campo.form.submit();
}
return;
}
if (!campo.checkValidity()) return;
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
var liberarSaida = false;
window.addEventListener("beforeunload", function (e) {
if (!liberarSaida && temPendente()) { e.preventDefault(); e.returnValue = ""; }
});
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
var campo = form.querySelector(".input-custo");
var valor = campo ? campo.value.trim() : "";
var anterior = form.getAttribute("data-ultimo") || "";
var limpar = valor === "" && anterior !== "";
if ((valor === "" && !limpar) || valor === anterior) return;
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
if (campo) campo.focus();
return;
}
var d = r.dados;
if (form.getAttribute("data-de-novo")) return;
if (aviso) aviso.classList.remove("custo-erro");
if (!limpar && valor) {
var numero = lerReais(valor);
if (campo && isFinite(numero) && campo.value.trim() === valor) {
campo.value = numero.toFixed(2).replace(".", ",");
form.setAttribute("data-ultimo", campo.value);
}
}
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
titulosVenda(linha);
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
setTimeout(aplicar, estado.filtro === "todos" ? 0 : 900);
}
}).then(function () {
salvando--;
}, function () {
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
var dialogoVendi = document.getElementById("dialogo-vendi");
if (dialogoVendi && typeof dialogoVendi.showModal === "function") {
setupFocusTrap(dialogoVendi, '[data-janela-vendi-qtd]');
var formVendi = dialogoVendi.querySelector("[data-janela-vendi-form]");
var campoQtd = formVendi.querySelector("[data-janela-vendi-qtd]");
var campoPreco = formVendi.querySelector("[data-janela-vendi-preco]");
var contaVendi = formVendi.querySelector("[data-janela-vendi-conta]");
var tabelaVendi = document.querySelector(".tabela-conta");
var taxaVendi = Number((tabelaVendi && tabelaVendi.getAttribute("data-taxa")) || 15) / 100;
var origemVendi = null;
var custoVendi = null;
var lerPreco = function () { return lerReais(campoPreco.value); };
var contarVenda = function () {
var preco = lerPreco();
var qtd = Math.max(1, parseInt(campoQtd.value, 10) || 1);
contaVendi.textContent = "";
if (!isFinite(preco) || preco <= 0) return;
var recebe = preco / (1 + taxaVendi) * qtd;
contaVendi.appendChild(document.createTextNode(T("Você recebe ≈ ")));
var forte = document.createElement("strong");
forte.textContent = reais(recebe);
contaVendi.appendChild(forte);
contaVendi.appendChild(document.createTextNode((qtd > 1 ? T(" pelas {n},", { n: qtd }) : "") + T(" depois da taxa")));
if (custoVendi !== null) {
var lucro = recebe - custoVendi * qtd;
contaVendi.appendChild(document.createTextNode(" · " + (lucro < 0 ? T("prejuízo") : T("lucro")) + " ≈ "));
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
formVendi.querySelector("[data-janela-vendi-de]").textContent = "de " + qtd;
var trVenda = d.closest("tr");
var empateVenda = trVenda ? Number(trVenda.getAttribute("data-empate") || 0) : 0;
var seletorMeta = document.querySelector('.form-meta-lucro [name="meta"]');
var metaVenda = Number((seletorMeta && seletorMeta.value) || 20);
var dica = formVendi.querySelector("[data-janela-vendi-dica]");
var anuncioVenda = d.getAttribute("data-vendi-anuncio");
if (anuncioVenda) {
campoPreco.value = anuncioVenda;
if (dica) dica.textContent = T("Já vem o preço do seu anúncio. Corrija se vendeu por outro valor.");
} else if (empateVenda > 0) {
campoPreco.value = (Math.round(empateVenda * (1 + metaVenda / 100) * 100) / 100).toFixed(2).replace(".", ",");
if (dica) dica.textContent = T("Já vem o preço para lucrar {meta}%, o recomendado na sua conta. Corrija se vendeu por outro valor.", { meta: metaVenda });
} else {
campoPreco.value = d.getAttribute("data-vendi-preco") || "";
if (dica) dica.textContent = T("Já vem o preço de hoje. Corrija se vendeu por outro valor.");
}
var custo = d.getAttribute("data-vendi-custo");
custoVendi = custo ? Number(custo) : null;
contarVenda();
mostrarPasso(1);
dialogoVendi.showModal();
campoPreco.focus();
campoPreco.select();
});
campoQtd.addEventListener("input", contarVenda);
campoPreco.addEventListener("input", contarVenda);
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
var recebe = preco / (1 + taxaVendi) * qtd;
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
campoPreco.focus();
});
formVendi.querySelector("[data-janela-vendi-cancelar]").addEventListener("click", function () { dialogoVendi.close(); });
dialogoVendi.addEventListener("click", function (e) { if (e.target === dialogoVendi) dialogoVendi.close(); });
dialogoVendi.addEventListener("close", function () { if (origemVendi) origemVendi.focus(); });
}
var dialogoAnuncio = document.getElementById("dialogo-anuncio");
if (dialogoAnuncio && typeof dialogoAnuncio.showModal === "function") {
setupFocusTrap(dialogoAnuncio, '[data-janela-anuncio-preco]');
var formJanela = dialogoAnuncio.querySelector("[data-janela-anuncio-form]");
var campoAnuncio = formJanela.querySelector("[data-janela-anuncio-preco]");
var contaAnuncio = formJanela.querySelector("[data-janela-anuncio-conta]");
var dicaAnuncio = formJanela.querySelector("[data-janela-anuncio-dica]");
var tabelaAnuncio = document.querySelector(".tabela-conta");
var taxaAnuncio = Number((tabelaAnuncio && tabelaAnuncio.getAttribute("data-taxa")) || 15) / 100;
var formLinha = null;
var origemAnuncio = null;
var lerAnuncio = function () { return lerReais(campoAnuncio.value); };
var contarAnuncio = function () {
contaAnuncio.textContent = "";
var preco = lerAnuncio();
if (!formLinha || !isFinite(preco) || preco <= 0) return;
var recebe = preco / (1 + taxaAnuncio);
contaAnuncio.appendChild(document.createTextNode(T("Se vender por esse preço, você recebe ≈ ")));
var forte = document.createElement("strong");
forte.textContent = reais(recebe);
contaAnuncio.appendChild(forte);
var custo = formLinha.getAttribute("data-anuncio-custo");
if (custo) {
var lucro = recebe - Number(custo);
contaAnuncio.appendChild(document.createTextNode(T(" cada · ") + (lucro < 0 ? T("prejuízo") : T("lucro")) + " ≈ "));
var valor = document.createElement("strong");
valor.className = lucro > 0 ? "valor-positivo" : lucro < 0 ? "valor-negativo" : "";
valor.textContent = reais(Math.abs(lucro));
contaAnuncio.appendChild(valor);
contaAnuncio.appendChild(document.createTextNode(" cada"));
} else {
contaAnuncio.appendChild(document.createTextNode(" cada."));
}
};
var abrirAnuncio = function (form, origem) {
formLinha = form;
origemAnuncio = origem;
formJanela.querySelector("[data-janela-anuncio-nome]").textContent = form.getAttribute("data-anuncio-nome") || "";
var atual = form.getAttribute("data-anuncio-atual");
var tr = form.closest("tr");
var empate = tr ? Number(tr.getAttribute("data-empate") || 0) : 0;
var seletor = document.querySelector('.form-meta-lucro [name="meta"]');
var meta = Number((seletor && seletor.value) || 20);
if (atual) {
campoAnuncio.value = atual;
dicaAnuncio.textContent = T("O preço que você informou antes. Mude se alterou o anúncio.");
} else if (empate > 0) {
campoAnuncio.value = (Math.round(empate * (1 + meta / 100) * 100) / 100).toFixed(2).replace(".", ",");
dicaAnuncio.textContent = T("Já vem o preço para lucrar {meta}%, o recomendado na sua conta. Corrija se anunciou por outro valor.", { meta: meta });
} else {
campoAnuncio.value = form.getAttribute("data-anuncio-preco-hoje") || "";
dicaAnuncio.textContent = T("Já vem o preço de hoje. Corrija se anunciou por outro valor.");
}
contarAnuncio();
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
e.preventDefault();
abrirAnuncio(form, caixa);
} else {
form.submit();
}
});
});
campoAnuncio.addEventListener("input", contarAnuncio);
formJanela.addEventListener("submit", function (e) {
e.preventDefault();
var preco = lerAnuncio();
if (!formLinha || !isFinite(preco) || preco <= 0) { campoAnuncio.focus(); return; }
var campoPrecoAnuncio = formLinha.querySelector('input[name="anuncio_preco"]');
if (!campoPrecoAnuncio) {
campoPrecoAnuncio = document.createElement("input");
campoPrecoAnuncio.type = "hidden";
campoPrecoAnuncio.name = "anuncio_preco";
formLinha.appendChild(campoPrecoAnuncio);
}
campoPrecoAnuncio.value = preco.toFixed(2).replace(".", ",");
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
if (campo.value.trim() !== q) return;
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
.catch(function () {   });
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
