"""Só leitura (01/01/2027, pedido do usuário: o número de encomendas sem pagar).

Roda no container do worker pelo `manutencao-vm` -> `medir-contagem`. Compara a
contagem de uma fonte aberta e grátis com a que a coleta acabou de usar, e mede
no nosso livro diário quanto o "mais compradores" da nota muda quando a
contagem é de alguns dias antes. Não grava nada e não usa chave.
"""
import json
import sqlite3
import statistics as st
import time
import urllib.request
from datetime import datetime

from lodout import fonte_csmarket as f, fonte_steamdata as d

API = "https://api.openskin.dev/v1/prices/batch"


def veredito(enc, anu):  # o mesmo corte de `steam_api` (razão com 1 casa)
    r = round(enc / anu, 1)
    return "mais" if r >= 5 else "menos" if r <= 0.2 else "igual"


def quantis(v):
    v = sorted(v)
    return "n=%d p10 %.2f mediana %.2f p90 %.2f max %.2f" % (
        len(v), v[len(v) // 10], st.median(v), v[int(.9 * (len(v) - 1))], v[-1]) if v else "vazio"


agora = time.time()
guardado = d._ler(d._arq_precos())
nossos = guardado.get("itens") or {}
print("AGORA", time.strftime("%d/%m %H:%M", time.gmtime(agora - 10800)),
      "| coleta da outra fonte há %.1f h" % ((agora - (guardado.get("ts") or 0)) / 3600), len(nossos), "itens")
alvos = sorted(set(nossos) | set(f._carregar_listagens()))
fora = {}
for i in range(0, len(alvos), 400):
    req = urllib.request.Request(API, json.dumps({"items": alvos[i:i + 400]}).encode(),
                                 {"Content-Type": "application/json", "User-Agent": "curl/8"})
    with urllib.request.urlopen(req, timeout=60) as r:
        fora.update({n: v["steam"] for n, v in json.load(r)["data"].items() if (v or {}).get("steam")})


def ts(s):
    return datetime.fromisoformat(s["updated_at"].replace("Z", "+00:00")).timestamp()


com = {n: s for n, s in fora.items() if s.get("buy_order_count") and s.get("sell_order_count") and s.get("updated_at")}
idades = {n: (agora - ts(s)) / 3600 for n, s in com.items()}
print("== FONTE ABERTA:", len(alvos), "alvos,", len(com), "com contagem | idade (h)", quantis(idades.values()))
print("   até 12/24/36/48/72 h:", [sum(x <= h for x in idades.values()) for h in (12, 24, 36, 48, 72)])
par = [(n, nossos[n], com[n]) for n in nossos if n in com and nossos[n].get("encomendas") and nossos[n].get("anuncios")]
print("== CONTRA A CONTAGEM DE HOJE:", len(par))
print("   encomendas:", quantis([b["buy_order_count"] / a["encomendas"] for _, a, b in par]))
print("   anúncios:", quantis([b["sell_order_count"] / a["anuncios"] for _, a, b in par]))
print("   preço:", quantis([b["ask"] / a["ask"] for _, a, b in par if b.get("ask")]))
dif = [(n, a["encomendas"], a["anuncios"], b["buy_order_count"], round(idades[n])) for n, a, b in par
       if veredito(a["encomendas"], a["anuncios"]) != veredito(b["buy_order_count"], a["anuncios"])]
print("   o ponto da nota muda em", len(dif), dif[:12])

conn = sqlite3.connect(f"file:{f._arq_livro_diario()}?mode=ro", uri=True, timeout=10)
por = {}
for nome, dados, dia in conn.execute("SELECT nome, dados, dia FROM livro"):
    l = json.loads(dados) or {}
    if l.get("encomendas") and l.get("anuncios") and l.get("ts"):
        por.setdefault(nome, {})[int(l["ts"] // 86400)] = (l["encomendas"], l["anuncios"])
print("== CONTAGEM ANTIGA COM OS ANÚNCIOS DO DIA (livro diário)")
for atraso in (1, 2, 3, 5, 7, 10, 14, 21, 28):
    t = m = 0
    razoes = []
    for dias in por.values():
        for dia, (e, a) in dias.items():
            v = dias.get(dia - atraso)
            if v:
                t += 1
                razoes.append(v[0] / e)
                m += veredito(e, a) != veredito(v[0], a)
    if t:
        print("  %2d dias: %5d pares, muda em %.1f%% | contagem antiga / nova %s" % (atraso, t, 100 * m / t, quantis(razoes)))
