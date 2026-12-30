"""Só leitura (29/12/2026): a nota num dia de parada, com e sem a segunda fonte.

Roda no container do worker pelo `manutencao-vm` -> `simular-segunda-fonte`, com
o código do branch em /tmp/sim_seg. Gasta 1 consulta da Steam Data API (20 por
mês); os arquivos dela vão para /tmp e nenhum arquivo do site muda.

Referência = a nota da última coleta normal. As duas reservas usam a contagem de
encomendas de 1 e de 2 dias antes. O preço de agora também difere do da coleta:
parte do erro é mercado, igual para as duas.
"""
import collections
import os
import resource
import statistics as st
import time
from pathlib import Path

import lodout

lodout.__path__.insert(0, "/tmp/sim_seg/lodout")
from lodout import fonte_csmarket as f, fonte_skinstrack as sk, fonte_steamdata as d, scan_engine, signals

assert "_com_encomendas" in vars(d)
assert f.__file__.startswith("/tmp/sim_seg") and scan_engine.__file__.startswith("/tmp/sim_seg")
for g in ("record_item_price", "record_item_volume", "record_item_supply"):
    setattr(signals, g, lambda *a, **k: None)
sk._gravar_estado = sk.atualizar_historico = lambda *a, **k: None  # nada é gravado no site
d._arq_estado = lambda: Path("/tmp/sim_seg/estado.json")
d._arq_precos = lambda: Path("/tmp/sim_seg/precos.json")
os.environ["LODOUT_RESERVA_STEAMDATA"] = "1"

agora = time.time()
hoje = {n: x for n, x in f._carregar_listagens().items() if f.listagem_fresca(x, agora, 36)}
cambio = f._ler_estado().get("cambio_ultimo")
ctx_sk = sk.preparar(baixar_se_preciso=False) or {}
f._CONTEXTO.clear()
print("alvos com dado:", len(hoje), "| idade mediana %.1f h" % (
    (agora - st.median(x["ts"] for x in hoje.values())) / 3600), "| catálogo do dia:", len(ctx_sk.get("itens") or {}))
mem = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
t = time.time()
seg = d.precos(hoje, agora)
print("segunda fonte:", len(seg), "itens em %.1f s, +%d MB" % (
    time.time() - t, (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - mem) // 1024), d.painel(agora))


def notas(lst):
    f._CONTEXTO.clear()
    f._CONTEXTO.update(ts=agora, cambio=cambio, listagens=lst)
    o = {}
    for n in lst:
        r = scan_engine.scan_item(n, fonte="csmarket", persistir_historico=False)
        if r:
            o[n] = (r["score"], {b.get("factor"): b.get("delta") for b in r.get("breakdown") or []})
    return o


def topo(o):
    return set(sorted(o, key=lambda n: (-o[n][0], n))[:20])


# `disponivel` evita que a idade da coleta de hoje tire itens da referência.
real = notas({n: {**x, "disponivel": True} for n, x in hoje.items()})
print("referência:", len(real), "itens")
com = [n for n in seg if seg[n].get("encomendas")]
raz = sorted(seg[n]["encomendas"] / hoje[n]["encomendas"] for n in com if hoje[n].get("encomendas"))
print("encomendas da segunda fonte:", len(com), "de", len(seg), "| razão contra a nossa: mediana %.3f, a ±10%%: %d de %d" % (
    st.median(raz), sum(abs(x - 1) <= .1 for x in raz), len(raz)))
sem_fila = {n: {k: v for k, v in x.items() if not k.startswith("encomendas")} for n, x in seg.items()}
livro_de = f._livro_guardado
# 9 = parada longa: nada no livro das últimas 72 h.
for atras in (2, 9):
    corte = st.median(x["ts"] for x in hoje.values()) - (atras - 0.5) * 86400
    antigo = {}
    conn = f._conectar_livro()
    for nome, dados, _ts in conn.execute("SELECT nome, dados, ts FROM livro ORDER BY dia"):
        x = f.json.loads(dados)
        if f.tem_preco(x) and x.get("encomendas") and corte - 86400 < (x.get("ts") or 0) <= corte:
            antigo[nome] = (x["ts"], x)
    conn.close()
    f._livro_guardado = lambda _agora, a=antigo: a
    for rot, segunda in (("sem ela", {}), ("ela, sem encomendas", sem_fila), ("ela, com encomendas", seg)):
        f._CONTEXTO.clear()
        f._CONTEXTO.update(ts=agora, cambio=cambio, listagens={})
        n = f.completar_com_reserva(ctx_sk, list(hoje), agora, segunda=segunda)
        r = notas(dict(f._CONTEXTO["listagens"]))
        com = [x for x in r if x in real]
        e = [abs(r[x][0] - real[x][0]) for x in com]
        print("fila de %d dia(s), %s: completados %d de %d | erro médio %.1f | até 5: %d | mais de 10: %d | Top 20 em comum %d" % (
            atras, rot, n, len(hoje), st.mean(e or [0]), sum(v <= 5 for v in e), sum(v > 10 for v in e), len(topo(r) & topo(real))))
        print("   fatores que mudaram:", dict(collections.Counter(
            k for x in com for k in set(r[x][1]) | set(real[x][1]) if r[x][1].get(k) != real[x][1].get(k))), flush=True)
f._livro_guardado = livro_de

# O caminho do plano Dev: o lote recusado e um pedido por item.
pedir = d._pedir
d._pedir = lambda m, c, **k: (403, {}) if m == "POST" else pedir(m, c, **k)
t = time.time()
um, como = d._encomendas(sorted(seg))
print("item a item:", como, len(um), "itens em %.0f s | iguais ao lote: %d" % (
    time.time() - t, sum(um[n]["encomendas"] == seg[n].get("encomendas") for n in um)))
