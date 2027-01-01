"""Só leitura (01/01/2027), sem rede: nos itens que a fonte do catálogo não traz, o
preço de VENDA do dia (arquivo que já baixamos) serviria no lugar do menor anúncio?
Roda no container do worker pelo `manutencao-vm` -> `medir-sem-catalogo`.
"""
import json
import sqlite3
import statistics as st
import time
from datetime import datetime, timezone

from lodout import fonte_csmarket as f, fonte_skinstrack as sk, vendas_dia

sk._gravar_estado = sk.atualizar_historico = lambda *a, **k: None
agora = time.time()
todas = f._carregar_listagens()
alvos = sorted(n for n, x in todas.items() if agora - float(x.get("busca_ts") or 0) < 3 * 86400)
cat = (sk.preparar(baixar_se_preciso=False) or {}).get("itens") or {}
fora = [n for n in alvos if n not in cat]
print("alvos", len(alvos), "| no catálogo", len(alvos) - len(fora), "| fora", len(fora), "| cápsulas",
      sum("apsule" in n or n.endswith(("Legends", "Challengers", "Contenders")) for n in fora))

livro = {}
conn = sqlite3.connect(f"file:{f._arq_livro_diario()}?mode=ro", uri=True, timeout=10)
for n, dados, ts in conn.execute("SELECT nome, dados, ts FROM livro WHERE dia >= '2026-12-20'"):
    x = json.loads(dados) or {}
    usd = x.get("ask")
    t = float(x.get("ts") or ts or 0)
    if usd and f.tem_preco(x) and t:
        livro.setdefault(n, {})[datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d")] = (float(usd), None)
conn.close()
dia = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d")
venda = {n: {dia(t): v for t, v in vendas_dia.serie(n)} for n in alvos}
hoje = {dia(agora), dia(agora - 86400)}
print("com venda de ontem ou hoje: fora do catálogo %d de %d" % (sum(bool(hoje & set(venda[n])) for n in fora), len(fora)))
print("exemplo do livro", next(iter(livro.items()), None))


def linha(rot, e):
    if e:
        e = sorted(abs(x) for x in e)
        print("  %-46s n=%d mediana %.1f%% p90 %.1f%% | a mais de 5%%: %.0f%%" % (
            rot, len(e), 100 * st.median(e), 100 * e[int(.9 * (len(e) - 1))], 100 * sum(x > .05 for x in e) / len(e)))


for rot, grupo in (("FORA DO CATÁLOGO", fora), ("NO CATÁLOGO", [n for n in alvos if n in cat])):
    print(rot)
    linha("venda do dia x menor anúncio", [venda[n][d] / p[0] - 1 for n in grupo for d, p in livro.get(n, {}).items() if d in venda[n]])
    for k in (1, 2, 3, 5):
        parado, corrigido = [], []
        for n in grupo:
            for d, (p, _) in livro.get(n, {}).items():
                a = dia(datetime.fromisoformat(d + "T12:00:00+00:00").timestamp() - k * 86400)
                if a in livro[n]:
                    parado.append(livro[n][a][0] / p - 1)
                    if d in venda[n] and a in venda[n]:
                        corrigido.append(livro[n][a][0] * venda[n][d] / venda[n][a] / p - 1)
        linha(f"preço de {k} dia(s) antes, parado", parado)
        linha(f"preço de {k} dia(s) antes, corrigido pela venda", corrigido)
