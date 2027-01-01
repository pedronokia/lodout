"""Só leitura, sem rede (01/01/2027): item que nenhuma fonte trouxe no dia. A nota
chega mais perto da verdadeira com o preço de venda do dia ou com a do dia anterior?
`manutencao-vm` -> `simular-venda`, com o código do branch em /tmp/sim_seg.
"""
import json
import random
import sqlite3
import statistics as st
import time

import lodout

lodout.__path__.insert(0, "/tmp/sim_seg/lodout")
from lodout import fonte_csmarket as f, fonte_skinstrack as sk, fonte_steamdata as d, scan_engine, signals, vendas_dia

assert hasattr(vendas_dia, "do_dia")
for g in ("record_item_price", "record_item_volume", "record_item_supply"):
    setattr(signals, g, lambda *a, **k: None)
sk._gravar_estado = sk.atualizar_historico = lambda *a, **k: None
f._conectar_livro = lambda: sqlite3.connect(f"file:{f._arq_livro_diario()}?mode=ro", uri=True, timeout=10)
agora = time.time()
cambio = f._ler_estado().get("cambio_ultimo")
seg = {n: x for n, x in (d._ler(d._arq_precos()).get("itens") or {}).items() if -3600 < agora - x["ts"] < 86400}
cat = (sk.preparar(baixar_se_preciso=False) or {}).get("itens") or {}
fora = sorted(n for n in seg if n not in cat and seg[n].get("encomendas") and seg[n].get("anuncios"))
antigos = {}
conn = f._conectar_livro()
for nome, dados, busca in conn.execute("SELECT nome, dados, ts FROM livro WHERE dia >= '2026-12-20'"):
    x = json.loads(dados) or {}
    ts = float(x.get("ts") or busca or 0)
    if f.tem_preco(x) and x.get("encomendas") and ts < agora - 30 * 3600 and (nome not in antigos or ts > antigos[nome]["ts"]):
        antigos[nome] = {**x, "ts": ts}
conn.close()
ven = vendas_dia.do_dia(fora, agora)
print("fora do catálogo com dado completo de hoje:", len(fora), "| com venda do dia:", len(ven), "| com dia anterior:", sum(n in antigos for n in fora), flush=True)
am = random.Random(3).sample([n for n in fora if n in ven and n in antigos], min(36, sum(n in ven and n in antigos for n in fora)))
_v = {n: f.vendas(n) for n in am}
f.vendas = lambda n: _v.get(n) or []


def notas(lst):
    f._CONTEXTO.clear()
    f._CONTEXTO.update(ts=agora, cambio=cambio, listagens=lst)
    o = {}
    for n in lst:
        r = scan_engine.scan_item(n, fonte="csmarket", persistir_historico=False)
        if r:
            o[n] = r["score"]
    return o


def base(n):
    s = seg[n]
    return {"disponivel": True, "ask": s["ask"], "bid": s["bid"], "anuncios": s["anuncios"], "encomendas": s["encomendas"],
            "vendas_24h": s.get("vendas_24h"), "mediana": s.get("mediana"), "busca_ts": agora, "ts": agora}


def da_venda(n, prop):
    a = antigos[n]
    bid = ven[n]["usd"] * a["bid"] / a["ask"] if prop and a.get("bid") else None
    media = f.vendas_media(n, agora)
    return {**base(n), "ask": ven[n]["usd"], "bid": bid, "anuncios": a["anuncios"], "encomendas": a["encomendas"],
            "vendas_24h": None if media is None else int(round(media)), "mediana": None}


ref = notas({n: base(n) for n in am})
print("idade do dia anterior (h): mediana", round(st.median((agora - antigos[n]["ts"]) / 3600 for n in am)), flush=True)
for rot, lst in (("fica o dado do dia anterior (hoje)", {n: {**antigos[n], "disponivel": True} for n in am}),
                 ("venda do dia, sem a maior encomenda", {n: da_venda(n, False) for n in am}),
                 ("venda do dia, encomenda na mesma proporção", {n: da_venda(n, True) for n in am})):
    o = notas(lst)
    dif = [o[n] - ref[n] for n in o if n in ref]
    pre = [abs(lst[n]["ask"] / seg[n]["ask"] - 1) for n in am]
    print("%-46s n=%d | nota: iguais %d, a mais de 5 pontos %d, erro médio %.1f | preço: erro médio %.1f%%" % (
        rot, len(dif), sum(not x for x in dif), sum(abs(x) > 5 for x in dif), st.mean(map(abs, dif)) if dif else 0, 100 * st.mean(pre)), flush=True)
