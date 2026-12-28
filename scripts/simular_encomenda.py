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


# 1) Passado: âncoras semanais do último ano. Atendida = algum dia em que
# METADE das vendas saiu por esse valor ou menos (critério exigente).
REGRAS = {
    "tipico30": lambda h30, h90, hoje: median(h30),
    "tipico90": lambda h30, h90, hoje: median(h90),
    "menor(tipico30,hoje)": lambda h30, h90, hoje: min(median(h30), hoje),
    "menor(tipico90,hoje)": lambda h30, h90, hoje: min(median(h90), hoje),
    "menor(30,90,hoje)": lambda h30, h90, hoje: min(median(h30), median(h90), hoje),
}
MARGENS = (0, 3, 5, 10)
ac = {}
n_series = 0
for nome in fila:
    v = {d: m for d, m, _q in f.vendas(nome) if m and m > 0}
    if len(v) < 150:
        continue
    n_series += 1
    fim = max(v)
    d0 = datetime.date.fromisoformat(fim)
    arr = [v.get((d0 - datetime.timedelta(days=i)).isoformat()) for i in range(460)][::-1]
    caixa = " | " not in nome
    for a in range(100, len(arr) - 91, 7):
        h30 = [x for x in arr[a - 30:a] if x]; h90 = [x for x in arr[a - 90:a] if x]
        if len(h30) < 15 or len(h90) < 45:
            continue
        hoje = next(x for x in reversed(h30) if x)
        fut = arr[a:a + 91]
        if sum(1 for x in fut if x) < 45:
            continue
        for r, fn in REGRAS.items():
            alvo = fn(h30, h90, hoje)
            for m in MARGENS:
                t = alvo / 1.15 / (1 + m / 100)
                dia = next((i for i, x in enumerate(fut) if x and x <= t), None)
                ganho = None
                if dia is not None:
                    dep = [x for x in arr[a + dia + 1:a + dia + 61] if x]
                    if len(dep) >= 20:
                        ganho = (median(dep) / 1.15 / t - 1) * 100
                ac.setdefault((caixa, r, m), []).append((dia, ganho, t / hoje))
print("series usadas", n_series, round(time.time() - T0), "s")
print("tipo;regra;margem;casos;valor/hoje%;atendida30%;atendida90%;ganho mediano;% com sobra;dias med")
for (cx, r, m), v in sorted(ac.items()):
    g = [x[1] for x in v if x[1] is not None]; d = [x[0] for x in v if x[0] is not None]
    print(";".join(map(str, ("caixa" if cx else "skin", r, m, len(v), round(100 * median(x[2] for x in v)),
          round(100 * sum(1 for x in v if x[0] is not None and x[0] < 30) / len(v), 1),
          round(100 * len(d) / len(v), 1), round(median(g), 1) if g else None,
          round(100 * sum(1 for x in g if x > 0) / len(g)) if g else None, median(d) if d else None))))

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
raz = [r["encomenda"]["maior"] / r["price"] for r in fila.values()]
print("maior/preco: p10 %.3f mediana %.3f p90 %.3f" % (quant(raz, .1), median(raz), quant(raz, .9)))
cob = {n: len(pontos(n, 30)) for n in list(res)[:400]}
print("pontos em 30 dias (400 itens): zero", sum(1 for x in cob.values() if not x), "<10", sum(1 for x in cob.values() if x < 10))
print("fim", round(time.time() - T0), "s")
