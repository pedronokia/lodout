(function () {
if (!window.fetch || !window.crypto || !window.crypto.getRandomValues) return;
var CHAVE = "lodout_aba";
var id = null;
try { id = sessionStorage.getItem(CHAVE); } catch (e) {   }
if (!id || !/^[0-9a-f]{32}$/.test(id)) {
var bytes = new Uint8Array(16);
window.crypto.getRandomValues(bytes);
id = Array.prototype.map.call(bytes, function (b) { return ("0" + b.toString(16)).slice(-2); }).join("");
try { sessionStorage.setItem(CHAVE, id); } catch (e) {   }
}
function mostrar(n) {
var el = document.querySelector("[data-online]");
if (!el) return;
if (!(n >= 1)) { el.hidden = true; return; }
var num = el.querySelector("[data-online-n]");
if (num) {
var antes = num.textContent;
num.textContent = n.toLocaleString("pt-BR");
if (antes && antes !== num.textContent && !el.hidden) {
el.classList.remove("rodape-online-mudou");
void el.offsetWidth;
el.classList.add("rodape-online-mudou");
}
}
el.hidden = false;
}
function avisar() {
if (document.visibilityState === "hidden") return;
if (typeof navigator !== "undefined" && navigator.onLine === false) return;
fetch("/api/online", {
method: "POST",
headers: { "Content-Type": "application/json" },
body: JSON.stringify({ id: id }),
credentials: "omit",
keepalive: true
}).then(function (r) { return r.ok ? r.json() : null; })
.then(function (d) { if (d && typeof d.agora === "number") mostrar(d.agora); })
.catch(function () {   });
}
avisar();
setInterval(avisar, 60000);
document.addEventListener("visibilitychange", function () {
if (document.visibilityState === "visible") avisar();
});
window.addEventListener("online", avisar);
})();
(function () {
if (!window.fetch || !window.localStorage) return;
var CHAVE = "lodout_ultimo_dia_ativo";
try {
var agora = new Date();
var ano = agora.getFullYear();
var mes = ("0" + (agora.getMonth() + 1)).slice(-2);
var dia = ("0" + agora.getDate()).slice(-2);
var hoje = ano + "-" + mes + "-" + dia;
var anterior = localStorage.getItem(CHAVE);
if (anterior === hoje) return;
localStorage.setItem(CHAVE, hoje);
if (anterior && /^\d{4}-\d{2}-\d{2}$/.test(anterior)) {
var tAnt = Date.parse(anterior + "T00:00:00Z");
var tHoje = Date.parse(hoje + "T00:00:00Z");
var diffDias = Math.round((tHoje - tAnt) / 86400000);
if (diffDias >= 1 && diffDias <= 7) {
fetch("/api/retorno", {
method: "POST",
headers: { "Content-Type": "application/json" },
body: "{}",
credentials: "omit",
keepalive: true
}).catch(function () {});
}
}
} catch (e) {}
})();
