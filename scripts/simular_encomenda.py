"""Só leitura (28/12): por que valor uma encomenda teria sido atendida e
quanto sobraria depois da taxa, com as vendas diárias já guardadas. Roda na VM
por `manutencao-vm` -> `simular-encomenda`; nada é gravado."""
import datetime
import time
from statistics import median

from lodout import fonte_csmarket as f, scan_store
from lodout.public_site import notas_historico, server

T0 = time.time()
res = {r["name"]: r for r in (scan_store.load_last_scan() or {}).get("results") or []}
fila = {n: r for n, r in res.items() if (r.get("encomenda") or {}).get("maior") and r.get("price")}
print("itens", len(res), "| com fila", len(fila))


def quant(v, q):
    v = sorted(v)
    return v[min(len(v) - 1, int(q * len(v)))] if v else 0


# 0) Venda (28/12): anunciar por um preço tirado de 30 dias. Vendido = algum dia
# em que METADE das vendas saiu por ele ou mais. "Ganho" = o valor contra vender
# hoje; quem não vendeu em 90 dias fica com o preço do 90º dia.
vd = {}
for nome in fila:
    v = {d: m for d, m, _q in f.vendas(nome) if m and m > 0}
    if len(v) < 300:
        continue
    d0 = datetime.date.fromisoformat(max(v))
    arr = [v.get((d0 - datetime.timedelta(days=i)).isoformat()) for i in range(1100)][::-1]
    for a in range(100, len(arr) - 91, 14):
        h30 = [x for x in arr[a - 30:a] if x]
        fut = arr[a:a + 91]
        if len(h30) < 15 or sum(1 for x in fut if x) < 45:
            continue
        hoje, m30 = h30[-1], median(h30)
        fim = [x for x in fut if x][-1]
        for r, t in (("mediana ou hoje", max(m30, hoje)), ("p75 ou hoje", max(quant(h30, .75), hoje)),
                     ("maior de 30d", max(h30)), ("hoje", hoje)):
            dia = next((i for i, x in enumerate(fut) if x and x >= t * .9999), None)
            vd.setdefault((" | " not in nome, "recente" if len(arr) - a < 500 else "antigo",
                           "hoje abaixo" if hoje < m30 * .98 else "hoje no tipico", r), []).append(
                (dia, t / hoje - 1, (t if dia is not None else fim) / hoje - 1))
print("VENDA tipo;periodo;situacao;regra;casos;vende7%;30%;90%;pede a mais% (mediana);ganho em 90d% (mediana);ganho medio%;piorou%")
for k, x in sorted(vd.items()):
    n = len(x)
    pc = [round(100 * sum(1 for d, _t, _g in x if d is not None and d < h) / n, 1) for h in (7, 30, 91)]
    print(";".join(map(str, ("caixa" if k[0] else "skin", *k[1:], n, *pc, round(100 * median(t for _d, t, _g in x), 1),
          round(100 * median(g for _d, _t, g in x), 1), round(100 * sum(min(g, 2) for _d, _t, g in x) / n, 1),
          round(100 * sum(1 for _d, _t, g in x if g < -.01) / n, 1)))))
print("fim venda", round(time.time() - T0), "s", flush=True)

# 1) Passado: âncoras semanais. Atendida = algum dia em que METADE das vendas
# saiu por esse valor ou menos. Recupera = depois disso, algum dia a metade das
# vendas saiu pelo preço que paga a encomenda e a taxa (ou mais).
ac = {}
for nome in fila:
    v = {d: m for d, m, _q in f.vendas(nome) if m and m > 0}
    if len(v) < 300:
        continue
    d0 = datetime.date.fromisoformat(max(v))
    arr = [v.get((d0 - datetime.timedelta(days=i)).isoformat()) for i in range(1100)][::-1]
    caixa = " | " not in nome
    for a in range(100, len(arr) - 271, 14):
        h30 = [x for x in arr[a - 30:a] if x]; h90 = [x for x in arr[a - 90:a] if x]
        if len(h30) < 15 or len(h90) < 45 or sum(1 for x in arr[a:a + 271] if x) < 135:
            continue
        hoje = h30[-1]
        ano = "recente" if len(arr) - a < 500 else "antigo"
        tip = min(median(h30), median(h90))
        for r, t in (("tipico30/1.15", median(h30) / 1.15), ("prudente/1.15", min(tip, hoje) / 1.15),
                     ("prudente/1.15/1.05", min(tip, hoje) / 1.15 / 1.05), ("hoje+fila(-2%)", hoje * .98)):
            dia = next((i for i, x in enumerate(arr[a:a + 91]) if x and x <= t), None)
            volta = None
            if dia is not None:
                volta = [next((True for x in arr[a + dia + 8:a + dia + 8 + h] if x and x >= t * 1.15), False) for h in (30, 90, 180)]
            ja = sum(1 for x in h90 if x <= t)
            ac.setdefault((caixa, ano, r), []).append((dia, volta, ja))
print("PASSADO", round(time.time() - T0), "s")
print("tipo;periodo;regra;casos;atendida90%;recupera30%;90%;180%;atendida se ja tocou em 90d%;se nunca tocou%")
for k, v in sorted(ac.items()):
    ok = [x[1] for x in v if x[1]]
    s = [x for x in v if x[2]]; n = [x for x in v if not x[2]]
    pc = lambda q, tot: round(100 * q / tot, 1) if tot else None
    print(";".join(map(str, ("caixa" if k[0] else "skin", k[1], k[2], len(v), pc(len(ok), len(v)),
          *[pc(sum(x[h] for x in ok), len(ok)) for h in range(3)],
          pc(sum(x[0] is not None for x in s), len(s)), pc(sum(x[0] is not None for x in n), len(n))))))

# 1b) O salto recente é real? Vendas (dólar), listagem e histórico, dia a dia.
from lodout import cotacoes, fonte_skinstrack
print("cotacao", cotacoes.ler())
for n in ("CS20 Case", "Danger Zone Case", "Fracture Case", "AK-47 | Uncharted (Minimal Wear)"):
    vd = {d: (round(m, 3), q) for d, m, q in f.vendas(n)[-34:]}
    ld = {p["time"]: 0 for p in []}
    sd = f.series_diarias("2026-11-28").get(n) or []
    h = {}
    for p in server._historico_do_item(n):
        ts = server.variacao._ts(p.get("ts"))
        if ts and ts > time.time() - 32 * 86400:
            h.setdefault(time.strftime("%m-%d", time.gmtime(ts)), []).append((round(p["price"], 2), p.get("source") or p.get("fonte")))
    sk = {time.strftime("%m-%d", time.gmtime(p[0])): round(p[1], 2) for p in fonte_skinstrack.serie(n)[-32:]}
    print("ITEM", n, "| preco", res[n].get("price"))
    print(" vendas", vd); print(" diaria", [(str(p["time"])[:16], round(p["price_median"], 3)) for p in sd][-14:])
    print(" historico", h); print(" listagem", sk)

# 2) Hoje: as 20 linhas do Ranking e um resumo de todos com fila.
rk = [i["name"] for i in notas_historico.ranking_consistente(7)["itens"]][:20]
agora = time.time()


def pontos(nome, dias):
    por_dia = {}
    for p in server._historico_do_item(nome):
        ts = server.variacao._ts(p.get("ts"))
        if ts and p.get("price") and agora - ts <= dias * 86400:
            por_dia[int(ts // 86400)] = float(p["price"])
    return list(por_dia.values())


print("HOJE nome;preco;maior;pedidos;pontos30;med30;med90;min30;teto0")
for n in rk:
    r = res.get(n) or {}
    e = r.get("encomenda") or {}
    a, b = pontos(n, 30), pontos(n, 90)
    m30 = median(a) if a else 0
    print(";".join(map(str, (n, r.get("price"), e.get("maior"), e.get("pedidos"), len(a), round(m30, 2),
          round(median(b), 2) if b else None, round(min(a), 2) if a else None,
          round(min(m30, r.get("price") or 0) / 1.15, 2)))))
# 3) A regra escolhida, com o código do branch (`ENC` vem do workflow).
import base64  # noqa: E402
import types  # noqa: E402

enc = types.ModuleType("enc")
exec(base64.b64decode(ENC).decode(), enc.__dict__)  # noqa: F821
t1 = time.time()
print("REGRA nome;preco;maior;valor;abaixo%;tipico;sobra;dias no valor/dias")
for n in rk:
    r = res.get(n) or {}
    s = enc.sugestao(r.get("price"), r.get("encomenda"), enc.precos_recentes(n))
    print(";".join(map(str, (n, r.get("price"), (r.get("encomenda") or {}).get("maior"), *(
        (s["valor"], s["abaixo_pct"], s["tipico_fmt"], s["sobra"], "%d/%d" % (s["dias_no_valor"], s["dias"])) if s else ("SEM", len(enc.precos_recentes(n))))))))
print("20 itens em", round(time.time() - t1, 2), "s")
todos = [enc.sugestao(r.get("price"), r.get("encomenda"), enc.precos_recentes(n)) for n, r in res.items()]
ok = [s for s in todos if s]
print("com valor", len(ok), "de", len(todos), "| ja chegou no valor", sum(s["dias_no_valor"] > 0 for s in ok),
      "| acima da fila", sum(s["acima_da_fila"] for s in ok), "| abaixo% p10/med/p90",
      [quant([s["abaixo_pct"] for s in ok], q) for q in (.1, .5, .9)], round(time.time() - t1, 1), "s")
raz = [r["encomenda"]["maior"] / r["price"] for r in fila.values()]
print("maior/preco: p10 %.3f mediana %.3f p90 %.3f" % (quant(raz, .1), median(raz), quant(raz, .9)))
cob = {n: len(pontos(n, 30)) for n in list(res)[:400]}
print("pontos em 30 dias (400 itens): zero", sum(1 for x in cob.values() if not x), "<10", sum(1 for x in cob.values() if x < 10))
print("fim", round(time.time() - T0), "s")
