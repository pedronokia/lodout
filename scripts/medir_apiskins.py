"""Só leitura (01/01/2027): o menor anúncio e a maior encomenda da Steam pela API
Skins (plano grátis, 100 consultas por 30 dias) contra o dado completo do dia.
Gasta no máximo 6 consultas. `manutencao-vm` -> `medir-apiskins`. Nada é gravado e
a chave (segredo APISKINS_KEY) nunca é impressa.
"""
import os
import statistics as st
import time

import httpx

from lodout import fonte_skinstrack as sk, fonte_steamdata as d

chave = (os.environ.get("LODOUT_APISKINS_KEY") or "").strip()
if not chave:
    raise SystemExit("APISKINS: o segredo APISKINS_KEY ainda não existe")
agora = time.time()
ref = (d._ler(d._arq_precos()).get("itens") or {})
nomes = sorted(ref)[:300]
cat = (sk._ler_gz(sk._arq_ultimo()) or {}).get("itens") or {}
saida = {"offers": {}, "orders": {}}
for rota in saida:
    for i in range(0, len(nomes), 100):
        r = httpx.post(f"https://api.apiskins.com/v1/{rota}/batch", timeout=40,
                       headers={"X-API-KEY": chave},
                       json={"market_hash_names": nomes[i:i + 100], "providers": ["steam"]})
        print("APISKINS", rota, i, "HTTP", r.status_code, "restam", r.headers.get("X-Usage-Remaining"),
              "de", r.headers.get("X-Usage-Limit"), flush=True)
        if r.status_code != 200:
            print("APISKINS resposta", r.text[:200].replace(chave, "[oculto]"))
            raise SystemExit
        for x in r.json():
            p = next((o for o in x.get(rota) or [] if o.get("provider") == "steam"), None)
            if p and p.get("price"):
                saida[rota][x["market_hash_name"]] = p
        time.sleep(1.5)
print("APISKINS referência de", round((agora - max(x["ts"] for x in ref.values())) / 3600, 1), "h atrás")
for rot, grupo in (("TODOS", nomes), ("FORA DO CATÁLOGO", [n for n in nomes if n not in cat])):
    for rota, campo in (("offers", "ask"), ("orders", "bid")):
        tem = [n for n in grupo if n in saida[rota]]
        dif = sorted(abs(saida[rota][n]["price"] / ref[n][campo] - 1) for n in tem if ref[n].get(campo))
        idade = sorted((agora - o["changed_ms"] / 1000) / 3600 for n in tem for o in [saida[rota][n]] if o.get("changed_ms"))
        print("APISKINS %-17s %s: tem %d de %d" % (rot, rota, len(tem), len(grupo)), end="")
        if dif:
            print(" | diferença mediana %.1f%% p90 %.1f%%, a mais de 5%%: %d" % (
                100 * st.median(dif), 100 * dif[int(.9 * (len(dif) - 1))], sum(x > .05 for x in dif)), end="")
        if idade:
            print(" | mudou há %.1f h (mediana), %.1f h (p90)" % (st.median(idade), idade[int(.9 * (len(idade) - 1))]), end="")
        print()
print("APISKINS faltam anúncio:", [n for n in nomes if n not in saida["offers"]][:20])
