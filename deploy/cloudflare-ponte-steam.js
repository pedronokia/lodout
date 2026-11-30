// Ponte do Lodout para o Mercado da Steam (Cloudflare Worker).
//
// Por quê (30/11/2026): desde 28/11 a Steam responde 429 a todas as
// consultas que saem da VM da Oracle, inclusive com um IP novo; do
// navegador de casa a mesma página abre normal. O worker do site passa a
// pedir as páginas por esta ponte, que sai pela rede da Cloudflare.
//
// Não é um proxy aberto:
//   - só aceita GET para páginas do Mercado de Counter-Strike 2 (lista
//     abaixo) em steamcommunity.com;
//   - exige a chave (segredo CHAVE do Worker) no cabeçalho
//     X-Lodout-Chave ou, só para o teste no navegador, em ?k=;
//   - não repassa cookies nem cabeçalhos de quem chamou.
// O ritmo continua o do worker do site (steam_api.RATE_LIMIT_DELAY_S):
// a ponte não acelera nada nem tenta de novo depois de um 429.
//
// Instalação: Cloudflare > Workers & Pages > Create > Worker, colar este
// arquivo, Deploy; em Settings > Variables and Secrets, criar o segredo
// CHAVE (um texto longo e aleatório).

const ORIGEM = "https://steamcommunity.com";
const CAMINHOS = [
  /^\/market\/listings\/730\/[^/]+\/?$/,
  /^\/market\/priceoverview\/?$/,
  /^\/market\/itemordershistogram\/?$/,
  /^\/market\/search\/render\/?$/,
];
const UA =
  "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 " +
  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36";

function iguais(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let d = 0;
  for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}

export default {
  async fetch(request, env) {
    if (request.method !== "GET") return new Response("Só GET.", { status: 405 });
    const url = new URL(request.url);
    const chave = request.headers.get("X-Lodout-Chave") || url.searchParams.get("k");
    if (!env.CHAVE || !iguais(chave, env.CHAVE)) {
      return new Response("Não autorizado.", { status: 401 });
    }
    if (!CAMINHOS.some((re) => re.test(url.pathname))) {
      return new Response("Caminho não permitido.", { status: 403 });
    }
    url.searchParams.delete("k");
    const alvo = ORIGEM + url.pathname + (url.searchParams.toString() ? "?" + url.searchParams : "");
    const resp = await fetch(alvo, {
      headers: { "User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8" },
      redirect: "follow",
    });
    const tipo = resp.headers.get("Content-Type") || "text/plain; charset=utf-8";
    return new Response(resp.body, {
      status: resp.status,
      headers: { "Content-Type": tipo, "Cache-Control": "no-store" },
    });
  },
};
