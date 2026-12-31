"""Só leitura (31/12/2026, pedido do usuário): as provas da coleta de 30/12.

Roda no container do worker pelo `manutencao-vm` -> `provas-coleta`. Sem rede,
sem chave e sem gravar nada do site: refaz na memória a conta que completou os
itens, com os arquivos que aquela coleta deixou.
"""
import collections
import json
import sqlite3
import statistics as st
import time

from lodout import cases, fonte_csmarket as f, fonte_skinstrack as sk, fonte_steamdata as d, scan_store

sk._gravar_estado = sk.atualizar_historico = lambda *a, **k: None


def br(ts):
    return time.strftime("%d/%m %H:%M:%S", time.gmtime(ts - 10800)) if ts else None


def idade(ref, tss):
    v = sorted((ref - t) / 3600 for t in tss if t)
    return "sem dado" if not v else "n=%d min %.1f h, mediana %.1f h, p90 %.1f h, max %.1f h" % (
        len(v), v[0], st.median(v), v[int(.9 * (len(v) - 1))], v[-1])


def ro(arq):
    c = sqlite3.connect(f"file:{arq}?mode=ro", uri=True, timeout=10)
    return c


f._conectar_livro = lambda: ro(f._arq_livro_diario())
print("AGORA", br(time.time()))
ciclos = scan_store.load_historico_ciclos()
print("== CICLOS", len(ciclos))
for c in ciclos:
    print(br(c["ts"]), "|", scan_store.resultado_do_ciclo(c), "| fonte", c.get("fonte"), "reserva", c.get("reserva"),
          "| itens", c.get("itens"), "de", c.get("alvos"), "| do_dia", c.get("do_dia"),
          "| completados", c.get("completados_por_item"), "| mantidos", c.get("mantidos"), "| falhas", len(c.get("falhas") or []))
u = next(c for c in reversed(ciclos) if c.get("sucesso"))
fim, ini = u["ts"], u["ts"] - u["duracao_min"] * 60
print("== ULTIMO", br(ini), "a", br(fim))
e = f._ler_estado()
print("== FONTE PRINCIPAL estado", json.dumps({k: e.get(k) for k in ("fonte_parada", "ultimo_ciclo", "ultima_rodada_top", "cambio_ultimo")}, ensure_ascii=False)[:1500])
fp = e.get("fonte_parada") or {}
print({k: br(v) for k, v in fp.items() if isinstance(v, float) and v > 1e9})
ls = f._carregar_listagens()
novas = sorted(((x.get("ts") or 0, n) for n, x in ls.items()), reverse=True)
print("dado mais novo:", [(n, br(t)) for t, n in novas[:3]], "| listagens", len(ls))
print("hora da fonte por item no fim da coleta:", idade(fim, [t for t, _ in novas]))
print("== REGUAS", {k: [br(t) for t in v] for k, v in json.loads(f._arq_reserva().read_text()).items()})

seg = d._ler(d._arq_precos())
S = seg.get("itens") or {}
sts = seg.get("ts")
print("== STEAMDATA gravado", br(sts), "itens", len(S), "painel", d.painel())
for k in ("ask", "bid", "vendas_24h", "encomendas", "anuncios"):
    print("  com", k, sum(1 for i in S.values() if i.get(k) is not None))
scan = scan_store.load_last_scan()
R = {r["name"]: r for r in scan["results"]}
print("== SCAN", br(scan["ts"]), len(R), "| campos:", sorted(next(iter(R.values()))))
falhas = set(u.get("falhas") or [])
cs = {n: r for n, r in R.items() if n not in falhas and r.get("fonte") == "csmarket"}
print("fontes gravadas:", collections.Counter(str(r.get("fonte")) for r in R.values()),
      "| mantidos", sum(bool(r.get("mantido_do_ciclo_anterior")) for r in R.values()))
ctx = sk.preparar(baixar_se_preciso=False) or {}
print("catalogo(ts)", br(ctx.get("ts")), "itens", len(ctx.get("itens") or {}))
alvos = sorted(set(cs) | falhas)
f._CONTEXTO.clear(); f._CONTEXTO.update(cambio=e.get("cambio_ultimo"), listagens=dict(ls))
antes = f.uteis_no_ciclo(f._CONTEXTO, alvos, ini)
livro = f._livro_guardado(ini)
seg_ok = {n: i for n, i in S.items() if -3600 < sts - float(i.get("ts") or 0) < 24 * 3600}
n = f.completar_com_reserva(ctx, alvos, sts or ini, segunda=seg_ok)
L = f._CONTEXTO["listagens"]
feitos = [x for x in alvos if (L.get(x) or {}).get("busca_ts") == (sts or ini)]
print("== REFEITO alvos", len(alvos), "| com dado <24 h da principal", antes, "| completados", n)
G = collections.defaultdict(collections.Counter)
A = collections.defaultdict(list)
veio = collections.Counter()
for x in feitos:
    l, s, it, g = L[x], S.get(x) or {}, (ctx.get("itens") or {}).get(x) or {}, livro.get(x)
    da_seg = x in seg_ok and l["ask"] == s.get("ask")
    veio["steamdata" if da_seg else "skinstrack"] += 1
    nm = "steamdata" if da_seg else "skinstrack"
    G["preco"][nm] += 1; A["preco " + nm].append(l["ts"])
    G["maior encomenda"][nm if l.get("bid") else "vazio"] += 1
    if l.get("bid"): A["maior encomenda " + nm].append(l["ts"])
    guard = l.get("fila_guardada_ts")
    if s.get("encomendas") == l["encomendas"] and (not g or s["encomendas_ts"] > g[0]):
        G["n. encomendas"]["steamdata"] += 1; A["n. encomendas steamdata"].append(s["encomendas_ts"])
    else:
        G["n. encomendas"]["livro guardado (csmarket)"] += 1; A["n. encomendas livro"].append(g and g[0])
    if da_seg and s.get("anuncios"): o, t = "steamdata", s["encomendas_ts"]
    elif it.get("anuncios"): o, t = "skinstrack", it.get("atualizado") or ctx.get("ts")
    elif l.get("anuncios"): o, t = "livro guardado", g and g[0]
    else: o, t = "vazio", None
    G["n. anuncios"][o] += 1; A["n. anuncios " + o].append(t)
    o = "vazio" if l.get("vendas_24h") is None else "steamdata" if da_seg and s.get("vendas_24h") is not None else "media 7 dias (csmarket)"
    G["vendas 24h"][o] += 1; A["vendas 24h " + o].append(l["ts"] if o == "steamdata" else None)
    G["marca de fila guardada"]["sim" if guard else "nao"] += 1
print("origem:", dict(veio))
for k, v in G.items(): print("  ", k, dict(v))
for k, v in A.items(): print("   idade no fim da coleta |", k, "|", idade(fim, v))
print("conferencia com o que foi publicado: itens com mesma contagem de encomendas",
      sum(1 for x in feitos if (R[x].get("order_book") or R[x].get("fila") or {}).get("pedidos") == L[x]["encomendas"]),
      "| mesmo n. de vendas", sum(1 for x in feitos if R[x].get("volume") == L[x].get("vendas_24h")),
      "| mesmo n. de anuncios", sum(1 for x in feitos if R[x].get("supply") == L[x].get("anuncios")),
      "| marcados fila_guardada no publicado", sum(bool(R[x].get("fila_guardada_ts")) for x in cs))
print("publicado: campos preenchidos", {k: sum(1 for r in cs.values() if r.get(k)) for k in ("price", "volume", "supply", "book", "supply_demand", "spread", "liquidity", "order_book")}, "de", len(cs))
ex = next(iter(cs)); print("exemplo", ex, {k: (v if not isinstance(v, (list, dict)) or len(str(v)) < 160 else "...") for k, v in cs[ex].items()})
print("tipos", collections.Counter("caixa/capsula" if cases.is_container(x) else "skin" for x in cs))
print("== FALTANTES")
for x in sorted(falhas):
    s, l, g, r = S.get(x), ls.get(x), livro.get(x), R.get(x)
    print(" ", x, "| steamdata:", "nao veio" if not s else {k: s.get(k) for k in ("ask", "bid", "encomendas", "anuncios", "vendas_24h")},
          "| principal: ", "nunca" if not l else f"ask {l.get('ask')} disponivel {l.get('disponivel')} dado {br(l.get('ts'))}",
          "| fila<72h", bool(g), "| no site:", "mantido de " + str(br(r.get("coletado_em"))) if r else "fora")
print("== EXTRA")
um = [x for x in feitos if not (x in seg_ok and L[x]["ask"] == S.get(x, {}).get("ask"))]
print("item sem a steamdata:", um, [{k: L[x].get(k) for k in ("ask", "bid", "encomendas", "anuncios", "vendas_24h")} for x in um], "steamdata tinha:", [S.get(x) for x in um])
print("encomendas publicadas iguais as refeitas:", sum(1 for x in feitos if (R[x].get("encomenda") or {}).get("pedidos") == L[x]["encomendas"]), "| com contagem publicada", sum(bool((R[x].get("encomenda") or {}).get("pedidos")) for x in feitos))
print("vendas zero:", sum(L[x].get("vendas_24h") == 0 for x in feitos), "| sem venda informada:", [x for x in feitos if L[x].get("vendas_24h") is None])
print("ultima hora de dado da principal (itens):", collections.Counter(br(t)[:8] for t, _ in novas).most_common(6), "| depois de 28/12 19:15:", sum(t > 1798496100 for t, _ in novas))
print("== SEM ELA: quantos completados, dos", len(alvos), "(corte da reserva inteira: menos de", f.RESERVA_FRACAO_MIN * len(alvos), ")")
gratis = {n: {k: v for k, v in i.items() if k not in ("encomendas", "encomendas_ts", "anuncios")} for n, i in seg_ok.items()}
for rot, dt in (("30/12", 0), ("31/12", 24), ("01/01", 48), ("02/01", 72)):
    ag = (sts or ini) + dt * 3600
    r = []
    # Projecao: o preco do dia viria com a mesma cobertura de 30/12; so a fila envelhece.
    ctx2 = {**ctx, "itens": {n: {**i, "atualizado": ag} for n, i in (ctx.get("itens") or {}).items()}}
    for seg2 in ({}, {n: {**i, "ts": ag} for n, i in gratis.items()}, {n: {**i, "ts": ag} for n, i in seg_ok.items()}, {n: {**i, "ts": ag, "encomendas_ts": ag} for n, i in seg_ok.items()}):
        f._CONTEXTO.clear(); f._CONTEXTO.update(cambio=e.get("cambio_ultimo"), listagens=dict(ls))
        r.append(f.completar_com_reserva(ctx2, alvos, ag, segunda=seg2))
    print(rot, "| so a reserva antiga", r[0], "| steamdata gratis, sem contagem", r[1], "| gratis + contagens de 30/12", r[2], "| com contagem do dia (teste ou Dev)", r[3])
