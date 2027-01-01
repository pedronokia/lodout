"""Só leitura (01/01/2027, pergunta do usuário: "é mais fácil um item de R$ 1 ir
para 2 do que um de 100 ir para 200?"). Retorno por faixa de preço de entrada,
já sem a taxa da Steam, e quem mais vende até R$ 5. Gasta 1 consulta em lote da
segunda fonte; nada é gravado. `manutencao-vm` -> `medir-baratos`."""
import collections
import sqlite3
import time
from statistics import median

from lodout import cases, fonte_csmarket as f, fonte_skinstrack as sk, fonte_steamdata as d, scan_targets
from lodout.public_site import catalogo, itens_extras, worker

T0, AG = time.time(), time.time()
CAMBIO = float(f._ler_estado().get("cambio_ultimo") or 5.5)
FAIXAS = ((1, 5), (5, 20), (20, 100), (100, 500), (500, 1e9))
TAXA = 1 / 1.15


def faixa(p):
    return next((i for i, (a, b) in enumerate(FAIXAS) if a <= p < b), None)


def rot(i):
    a, b = FAIXAS[i]
    return f"R$ {a} a {b:.0f}" if b < 1e9 else f"R$ {a}+"


def mostra(titulo, g):
    print("==", titulo)
    for k in sorted(g):
        v = g[k]
        itens = {n for n, _ in v}
        r = sorted(x for _, x in v)
        q = len(r)
        if len(itens) < 8:
            print("  ", k[0], rot(k[1]), *k[2:], "| só", len(itens), "itens")
            continue
        print("  ", k[0], rot(k[1]), *k[2:], "| itens", len(itens), "casos", q, "| mediana bruta %+.1f%%" % (100 * (median(r) - 1)),
              "| lucro depois da taxa em %.1f%%" % (100 * sum(x * TAXA > 1 for x in r) / q),
              "| dobrou %.2f%%" % (100 * sum(x >= 2 for x in r) / q), "| caiu 20%%+ %.1f%%" % (100 * sum(x <= .8 for x in r) / q),
              "| quartis %+.0f%% %+.0f%%" % (100 * (r[q // 4] - 1), 100 * (r[3 * q // 4] - 1)))


# A) Vendas diárias guardadas, últimos 3 anos (lista escolhida em 2026: há viés).
con = sqlite3.connect(f"file:{f._arq_historico()}?mode=ro", uri=True, timeout=10)
longo = collections.defaultdict(list)
nomes = [r[0] for r in con.execute("SELECT DISTINCT nome FROM vendas")]
fixos = {n for c, ns in scan_targets.SCAN_BY_CATEGORY.items() if not c.startswith("Adesivos") for n in ns}
for nome in nomes:
    v = {int(calendario): m for calendario, m in con.execute(
        "SELECT julianday(dia), mediana FROM vendas WHERE nome=? AND dia >= '2023-10-01' AND mediana > 0", (nome,))}
    if len(v) < 120:
        continue
    tipo = "caixa" if cases.is_container(nome) else "skin"
    sel = "lista fixa" if nome in fixos else "extras"
    ini, fim = min(v), max(v)

    def em(dia):
        x = [v[i] for i in range(dia - 3, dia + 4) if i in v]
        return median(x) if len(x) >= 3 else None
    for a in range(ini + 3, fim - 30, 14):
        p = em(a)
        fx = p and faixa(p * CAMBIO)
        if fx is None:
            continue
        for h in (30, 90, 365):
            if a + h <= fim - 3:
                q = em(a + h)
                if q:
                    longo[(tipo, fx, f"{h:>3} dias", sel)].append((nome, q / p))
mostra("A) VENDAS DIARIAS, ULTIMOS 3 ANOS", longo)
print("tempo", round(time.time() - T0), "s")

# B) Mercado inteiro, ~30 dias, sem escolha prévia de item.
cat = {r[0]: r[1] for r in catalogo._conectar_leitura().execute("SELECT nome, categoria FROM itens")}
c2 = sqlite3.connect(f"file:{sk._arq_historico()}?mode=ro", uri=True, timeout=10)
d0, d1 = c2.execute("SELECT MIN(dia), MAX(dia) FROM pontos").fetchone()
print("dias no mercado inteiro", d0, d1, d1 - d0)
curto = collections.defaultdict(list)
for jan_ini, jan_fim, rotulo in ((d0, d1, "mes todo"), (d0, d0 + (d1 - d0) // 2, "1a metade"), (d0 + (d1 - d0) // 2, d1, "2a metade")):
    lados = [collections.defaultdict(list), collections.defaultdict(list)]
    an = {}
    for lado, (x, y) in enumerate(((jan_ini, jan_ini + 2), (jan_fim - 2, jan_fim))):
        for it, preco, a in c2.execute("SELECT item, preco, anuncios FROM pontos WHERE dia BETWEEN ? AND ?", (x, y)):
            lados[lado][it].append(preco)
            if not lado:
                an[it] = a or 0
    nm = dict(c2.execute("SELECT id, nome FROM nomes"))
    for it, ps in lados[0].items():
        q = lados[1].get(it)
        nome = nm[it]
        ct = cat.get(nome, "")
        if not q or an.get(it, 0) < 50 or "desivo" in ct or nome.startswith("Sticker |"):
            continue
        p = median(ps)
        fx = faixa(p)
        if fx is not None:
            tipo = "caixa" if cases.is_container(nome) else "skin"
            curto[(tipo, fx, rotulo)].append((nome, median(q) / p))
mostra("B) MERCADO INTEIRO (50+ anuncios na entrada)", curto)
print("tempo", round(time.time() - T0), "s")

# C) Vendas de 24 h do mercado inteiro: 1 consulta em lote.
base = worker._trocar_itens(worker.categorias_padrao(), AG)
alvos = {n for ns in base.values() for n in ns} | {i["nome"] for i in itens_extras.ler().get("itens") or []}
L = f._carregar_listagens()
tem = collections.Counter()
for n in alvos:
    ask = (L.get(n) or {}).get("ask")
    tem["sem preco" if not ask else "menos de R$ 1" if ask * CAMBIO < 1 else rot(faixa(ask * CAMBIO))] += 1
print("== ALVOS DE HOJE POR FAIXA", len(alvos), dict(tem))
todos = {}
with d._stream(d.URL, params={"game": "cs2"}, timeout=60, headers={"Authorization": f"Bearer {d._chave()}"}) as r:
    print("consulta em lote: HTTP", r.status_code)
    if r.status_code == 200:
        for o in d._objetos(r.iter_bytes()):
            n = o.get("marketHashName") or o.get("market_hash_name") or o.get("name") or o.get("marketName")
            x = d._resumo(o)
            if n and x and x["vendas_24h"] is not None:
                todos[n] = x
print("itens com venda do dia", len(todos))
permitidas = set(itens_extras._CATEGORIAS) | {"Escopetas", "Metralhadoras"}
cand = []
qt = collections.Counter()
for n, x in todos.items():
    p = x["ask"] * CAMBIO
    if cat.get(n) in permitidas and 1 <= p < 5:
        for m in (10, 50, 100, 200, 500):
            qt[m] += x["vendas_24h"] >= m
        cand.append((x["vendas_24h"], n, cat[n], round(p, 2), n in alvos))
cand.sort(reverse=True)
print("== R$ 1 a 5: itens", len(cand), "| com N+ vendas em 24 h", dict(qt), "| ja na coleta", sum(c[4] for c in cand))
for c in cand[:130]:
    print("  ", c)
v = sorted(todos[n]["vendas_24h"] for n in alvos if n in todos)
print("vendas 24h dos alvos de hoje: mediana", v and v[len(v) // 2], "| tempo", round(time.time() - T0), "s")
