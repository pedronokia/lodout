"""Só leitura (30/12, pedido do usuário): quantos itens teriam NOTA COMPLETA com
o plano Scale da Steam Data API (teste grátis até ~01/01). Roda na VM por
`manutencao-vm` -> `medir-nota-completa`. Gasta 1 lista completa, ~35 lotes de
encomendas, 6 de histórico e 60 itens; nada é gravado, a chave não é impressa.

Conta: 4 dados do dia (preço, encomendas, vendas de 24 h, anúncios) para todos;
histórico de 30+ dias e a nota em si numa amostra sorteada (semente fixa)."""
import collections
import random
import statistics as st
import time

import httpx

from lodout import expansao_skinstrack as e, fonte_csmarket as f, fonte_steamdata as d, recommendations, scan_engine, signals
from lodout.public_site import catalogo

for g in ("record_item_price", "record_item_volume", "record_item_supply"):
    setattr(signals, g, lambda *a, **k: None)
T0 = time.time()
CAB = {"Authorization": f"Bearer {d._chave()}"}
codigos = collections.Counter()


def mb():
    with open("/proc/self/status", encoding="utf-8") as a:
        return round(next(int(x.split()[1]) for x in a if x.startswith("VmRSS")) / 1024)


def post(caminho, corpo):
    try:
        r = httpx.post(d._API + caminho, json=corpo, headers=CAB, timeout=60)
    except httpx.HTTPError as erro:
        codigos[caminho, type(erro).__name__] += 1
        return []
    codigos[caminho, r.status_code] += 1
    if r.status_code != 200:
        return []
    return r.json().get("data") or []


assert d._chave(), "sem chave"
taxa = float(catalogo.cambio() or 5.5)
conn = catalogo._conectar_leitura()
cat = {n: (c, int(av or 0), p or 0) for n, c, av, p in conn.execute(
    "SELECT nome, categoria, a_venda, preco FROM itens WHERE categoria != 'Adesivos'")}
conn.close()
print("armas, facas, luvas, caixas e cápsulas no catálogo:", len(cat))

itens = {}
with d._stream(d.URL, params={"game": "cs2"}, timeout=60, headers=CAB) as resp:
    codigos["/items/all", resp.status_code] += 1
    if resp.status_code == 200:
        for obj in d._objetos(resp.iter_bytes(65536)):
            n = obj.get("marketHashName")
            if n in cat:
                r = d._resumo(obj)
                if r:
                    itens[n] = r
print("com preço na fonte:", len(itens), "| memória", mb(), "MB |", round(time.time() - T0), "s")

nomes = sorted(cat)
for i in range(0, len(nomes), 500):
    for o in post("/buy-orders", {"game": "cs2", "market": "steam", "names": nomes[i:i + 500]}):
        n = o.get("marketHashName")
        b = next((x for x in o.get("buyOrders") or [] if x.get("market") == "steam"), None)
        if b and n in itens:
            itens[n]["encomendas"] = d._inteiro(b.get("demand"))
            itens[n]["bid"] = itens[n]["bid"] or d._usd(b.get("price"))
    if any(k[0] == "/buy-orders" and k[1] != 200 for k in codigos):
        break
    time.sleep(1.2)

agora = time.time()
conta, porcat = collections.Counter(), collections.defaultdict(collections.Counter)
bons, dia = [], {}
for n, (c, av, _p) in cat.items():
    x = itens.get(n)
    falta = ("sem preço na fonte" if not x else "preço de mais de 24 h" if agora - x["ts"] > 86400
             else "sem número de encomendas" if not x.get("encomendas") or not x["bid"]
             else "sem vendas de 24 h informadas" if x["vendas_24h"] is None
             else "sem anúncios no catálogo" if not av else None)
    conta[falta or "QUATRO DADOS DO DIA"] += 1
    porcat[c]["total"] += 1
    if not falta:
        porcat[c]["com os 4"] += 1
        dia[n] = x
        reais = x["ask"] * taxa
        conta["  dos 4: a partir de R$ 1"] += reais >= 1
        conta["  dos 4: R$ 1+ e 10+ anúncios"] += reais >= 1 and av >= 10
        for k in (1, 5):
            conta[f"  dos 4: R$ 1+, 10+ anúncios e {k}+ vendas no dia"] += reais >= 1 and av >= 10 and x["vendas_24h"] >= k
        if reais >= 1 and av >= e._MIN_ANUNCIOS.get(c, 5):
            bons.append(n)
print("DADOS:", *(f"\n  {k}: {v}" for k, v in conta.items()))
print("POR CATEGORIA:", {c: dict(v) for c, v in porcat.items()})
print("elegíveis (R$ 1+, mínimo de anúncios da regra atual):", len(bons))

random.seed(20261230)
amostra = random.sample(sorted(bons), min(600, len(bons)))
hist, forma = {}, None
for i in range(0, len(amostra), 100):
    for o in post("/items/history", {"game": "cs2", "from": "2026-06-01", "to": "2026-12-30", "names": amostra[i:i + 100]}):
        forma = forma or {k: (type(v).__name__, (v[:1] if isinstance(v, list) else str(v)[:40])) for k, v in o.items()}
        pts = next((v for v in o.values() if isinstance(v, list) and v and isinstance(v[0], dict) and "date" in v[0]), [])
        hist[o.get("marketHashName")] = [(p["date"][:10], p["price"] / 100, int(p.get("sold") or 0)) for p in pts if p.get("price")]
    time.sleep(1.5)
print("formato do histórico:", forma)
q = sorted(len(hist.get(n) or []) for n in amostra)
print("AMOSTRA", len(amostra), "| dias com venda desde 01/06: mediana", q[len(q) // 2], "| com 30+:", sum(x >= 30 for x in q),
      "| 10 a 29:", sum(10 <= x < 30 for x in q), "| menos de 10:", sum(x < 10 for x in q))

raz = []
for n in amostra[:60]:
    cod, corpo = d._pedir("/items/" + d.quote(n, safe=""), {"game": "cs2"})
    codigos["/items/x", cod] += 1
    ov = d._inteiro((corpo.get("volume") or {}).get("offerVolume"))
    if ov and cat[n][1]:
        raz.append(cat[n][1] / ov)
    time.sleep(0.2)
if raz:
    print("anúncios do nosso catálogo ÷ os deles:", len(raz), "itens, mediana", round(st.median(raz), 3), "| a ±25%:", sum(abs(x - 1) <= .25 for x in raz))

f.vendas = lambda nome: hist.get(nome) or []
f._CONTEXTO.clear()
f._CONTEXTO.update(ts=agora, cambio=f._ler_estado().get("cambio_ultimo") or taxa, listagens={
    n: {"disponivel": True, "ask": dia[n]["ask"], "bid": dia[n]["bid"], "anuncios": cat[n][1],
        "encomendas": dia[n]["encomendas"], "vendas_24h": dia[n]["vendas_24h"], "vendas_do_dia": True,
        "mediana": None, "busca_ts": agora, "ts": dia[n]["ts"]} for n in amostra})
faltas, notas, esc, t1 = collections.Counter(), [], 0, time.time()
for n in amostra:
    r = scan_engine.scan_item(n, category=cat[n][0], fonte="csmarket", persistir_historico=False)
    if not r:
        faltas["sem resultado"] += 1
        continue
    x = recommendations.faltas_da_nota(r)
    faltas.update(x or ["COMPLETA"])
    if not recommendations.buy_candidates([r], limit=1):
        esc += 1
    elif not x:
        notas.append((r.get("score") or 0, n))
print("NOTA na amostra:", dict(faltas), "| escondidos por alta:", esc, "|", round((time.time() - t1) / max(1, len(amostra)) * 1000), "ms por item")
s = [a for a, _ in notas]
print("notas completas visíveis:", len(s), {"0-44": sum(a < 45 for a in s), "45-69": sum(45 <= a < 70 for a in s),
                                           "70-84": sum(70 <= a < 85 for a in s), "85+": sum(a >= 85 for a in s)})
print("maiores:", sorted(notas, reverse=True)[:8])
print("CONSULTAS:", dict(codigos), "| memória", mb(), "MB |", round(time.time() - T0), "s")
