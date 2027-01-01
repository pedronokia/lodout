"""Só leitura (01/01/2027): com a principal parada e sem a segunda fonte, a nota chega
mais perto da verdadeira com a API Skins? 6 consultas. `manutencao-vm` -> `simular-apiskins`.
"""
import json
import os
import random
import sqlite3
import statistics as st
import time

import httpx

from lodout import fonte_csmarket as f, fonte_skinstrack as sk, fonte_steamdata as d, scan_engine, signals

for g in ("record_item_price", "record_item_volume", "record_item_supply"):
    setattr(signals, g, lambda *a, **k: None)
sk._gravar_estado = sk.atualizar_historico = lambda *a, **k: None
f._conectar_livro = lambda: sqlite3.connect(f"file:{f._arq_livro_diario()}?mode=ro", uri=True, timeout=10)
chave = os.environ["LODOUT_APISKINS_KEY"].strip()
agora = time.time()
cambio = f._ler_estado().get("cambio_ultimo")
seg = {n: x for n, x in (d._ler(d._arq_precos()).get("itens") or {}).items() if x.get("encomendas") and x.get("anuncios") and x.get("bid")}
ctx = sk.preparar(baixar_se_preciso=False) or {}
cat = ctx.get("itens") or {}
nomes = sorted(seg)
api = {}
for rota, campo in (("offers", "ask"), ("orders", "bid")):
    for i in range(0, len(nomes), 100):
        r = httpx.post(f"https://api.apiskins.com/v1/{rota}/batch", timeout=40, headers={"X-API-KEY": chave},
                       json={"market_hash_names": nomes[i:i + 100], "providers": ["steam"]})
        if r.status_code != 200:
            raise SystemExit(f"SIMAPI HTTP {r.status_code}")
        for x in r.json():
            for o in x.get(rota) or []:
                if o.get("provider") == "steam":
                    api.setdefault(x["market_hash_name"], {})[campo] = o["price"]
print("SIMAPI restam", r.headers.get("X-Usage-Remaining"), flush=True)
antigos = {}
conn = f._conectar_livro()
for nome, dados, busca in conn.execute("SELECT nome, dados, ts FROM livro WHERE dia >= '2026-12-20'"):
    x = json.loads(dados) or {}
    ts = float(x.get("ts") or busca or 0)
    if f.tem_preco(x) and x.get("encomendas") and ts < agora - 30 * 3600 and (nome not in antigos or ts > antigos[nome]["ts"]):
        antigos[nome] = {**x, "ts": ts}
conn.close()
serve = [n for n in nomes if n in antigos and len(api.get(n, {})) == 2]
fora = [n for n in serve if n not in cat]
dentro = [n for n in serve if (cat.get(n) or {}).get("usd")]
print("SIMAPI servem", len(serve), "fora", len(fora), "dentro", len(dentro), flush=True)
R = random.Random(3)
fora, dentro = R.sample(fora, min(30, len(fora))), R.sample(dentro, min(30, len(dentro)))
_v = {n: f.vendas(n) for n in fora + dentro}
f.vendas = lambda n: _v.get(n) or []


def notas(lst):
    f._CONTEXTO.clear()
    f._CONTEXTO.update(ts=agora, cambio=cambio, listagens=lst)
    r = {n: scan_engine.scan_item(n, fonte="csmarket", persistir_historico=False) for n in lst}
    return {n: x["score"] for n, x in r.items() if x}


def base(n):
    s = seg[n]
    return {"disponivel": True, "ask": s["ask"], "bid": s["bid"], "anuncios": s["anuncios"], "encomendas": s["encomendas"],
            "vendas_24h": s.get("vendas_24h"), "mediana": s.get("mediana"), "busca_ts": agora, "ts": agora}


def guardado(n, ask, bid):
    a, m = antigos[n], f.vendas_media(n, agora)
    return {**base(n), "ask": ask, "bid": bid, "anuncios": a["anuncios"], "encomendas": a["encomendas"],
            "vendas_24h": None if m is None else int(round(m)), "mediana": None}


esc, fb = ctx["cambio"] / cambio, float(ctx.get("fator_encomenda") or 1)
casos = {"FORA": (fora, {"dado do dia anterior (hoje)": lambda n: {**antigos[n], "disponivel": True},
                         "API Skins": lambda n: guardado(n, api[n]["ask"], api[n]["bid"])}),
         "DENTRO": (dentro, {"catálogo (hoje)": lambda n: guardado(n, cat[n]["usd"] * esc, cat[n]["encomenda_usd"] * esc * fb if cat[n].get("encomenda_usd") else None),
                             "API Skins": lambda n: guardado(n, api[n]["ask"], api[n]["bid"])})}
for g, (ns, c) in casos.items():
    ref = notas({n: base(n) for n in ns})
    for rot, fn in c.items():
        lst = {n: fn(n) for n in ns}
        o = notas(lst)
        dif = [abs(o[n] - ref[n]) for n in o if n in ref]
        print("SIMAPI %-7s %-28s n=%d | iguais %d, a mais de 5 pontos %d, erro médio %.1f | preço: erro médio %.1f%%" % (
            g, rot, len(dif), sum(not x for x in dif), sum(x > 5 for x in dif), st.mean(dif), 100 * st.mean(abs(lst[n]["ask"] / seg[n]["ask"] - 1) for n in ns)), flush=True)
