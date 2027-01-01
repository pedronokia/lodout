"""Só leitura (01/01/2027, pedido do usuário: a venda sugerida repetia o último
preço). Pedir X% acima de hoje vale a pena? Vendas diárias guardadas; "vendeu" =
algum dia em que metade das vendas saiu por esse valor ou mais. Se não vendeu, a
conta usa o preço do fim da espera. Sem rede e sem gravar. `medir-venda`."""
import datetime
import sqlite3
import time
from statistics import mean, median

from lodout import cases, fonte_csmarket as f

T0 = time.time()
con = sqlite3.connect(f"file:{f._arq_historico()}?mode=ro", uri=True, timeout=10)
ac = {}
for (nome,) in con.execute("SELECT DISTINCT nome FROM vendas").fetchall():
    v = dict(con.execute("SELECT dia, mediana FROM vendas WHERE nome=? AND mediana > 0 AND dia >= '2024-06-01'", (nome,)))
    if len(v) < 120:
        continue
    d0 = datetime.date.fromisoformat(max(v))
    n = min(760, (d0 - datetime.date.fromisoformat(min(v))).days + 1)
    arr = [v.get((d0 - datetime.timedelta(days=i)).isoformat()) for i in range(n)][::-1]
    tipo = ("caixa do drop" if cases.cai_no_drop(nome) else "outra caixa") if cases.is_container(nome) else "skin"
    for a in range(35, n - 31, 5):
        h30 = [x for x in arr[a - 30:a] if x]
        fut = arr[a:a + 31]
        if len(h30) < 20 or not arr[a - 1] or sum(1 for x in fut if x) < 20:
            continue
        hoje, m30 = arr[a - 1], median(h30)
        if hoje * 5.5 < .5:
            continue
        r = hoje / m30
        sit = "4 acima 10%+" if r >= 1.1 else "3 acima 3-10%" if r >= 1.03 else "2 no tipico" if r > .97 else "1 abaixo"
        for per in (["ultimo ano"] if a > n - 366 else ["ano anterior"]):
            for k in (0, .03, .05, .08, .10, .15, .20, .30):
                t = hoje * (1 + k)
                for prazo in (7, 30):
                    dia = next((i for i, x in enumerate(fut[:prazo]) if x and x >= t * .9999), None)
                    fim = next((x for x in fut[prazo - 1::-1] if x), hoje)
                    ac.setdefault((tipo, sit, per, prazo, k), []).append((dia is not None, (t if dia is not None else fim) / hoje - 1, nome))
print("== tipo;situacao;periodo;espera;pede a mais;itens;casos;vendeu%;ganho medio%;ganho mediano%;pior que hoje%")
for k, x in sorted(ac.items()):
    q = len(x)
    print("==", ";".join(map(str, (*k[:4], f"{k[4]:.0%}", len({i[2] for i in x}), q, round(100 * sum(i[0] for i in x) / q), round(100 * mean(min(i[1], 1) for i in x), 1),
          round(100 * median(i[1] for i in x), 1), round(100 * sum(i[1] < -.005 for i in x) / q)))))
c = {d: m for d, m in con.execute("SELECT dia, mediana FROM vendas WHERE nome='Revolution Case' ORDER BY dia DESC LIMIT 45")}
print("== Revolution US$", sorted(c.items()))
from lodout import fonte_skinstrack as sk
print("== Revolution anuncio R$", [(time.strftime("%d/%m", time.gmtime(s[0])), round(s[1], 2), s[2] and round(s[2], 2)) for s in sk.serie("Revolution Case")])
print("== tempo", round(time.time() - T0), "s")
