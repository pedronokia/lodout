"""Só leitura (30/12): por quanto vender um item de drop (custo zero). Compara
regras de preço com as vendas diárias guardadas. Roda na VM por `manutencao-vm`
-> `simular-drop`; nada é gravado."""
import datetime
import time
from statistics import mean, median

from lodout import cases, fonte_csmarket as f, scan_store, tradeup_base

T0 = time.time()
# Coleções do drop semanal: `set_timed_drops_*` nos arquivos do jogo (Ascent,
# Boreal, Radiant, Harlequin e Achroma em tradeit.gg/blog/cs2-drop-pool, 30/12).
nomes = [r["name"] for r in (scan_store.load_last_scan() or {}).get("results") or []]
caixas = [n for n, v in cases._ENTRADA.items() if v == "drop"]


def da_colecao(n):
    return any("timed_drops" in c for c in (tradeup_base.skin(n) or {}).get("colecoes") or [])


skins = [n for n in nomes if " | " in n and "StatTrak" not in n and "Souvenir" not in n and da_colecao(n)]
outras = [n for n in nomes if n.endswith(" Case") and n not in caixas]
print("caixas", len(caixas), "skins do drop", len(skins), "outras caixas", len(outras))

ac, sem = {}, {}
for grupo, lista in (("drop", caixas), ("skin do drop", skins), ("outra caixa", outras)):
    for nome in lista:
        v = {d: m for d, m, _q in f.vendas(nome) if m and m > 0}
        if len(v) < 60:
            print("pouco historico:", nome, len(v))
            continue
        d0 = datetime.date.fromisoformat(max(v))
        n = min(760, (d0 - datetime.date.fromisoformat(min(v))).days + 1)
        arr = [v.get((d0 - datetime.timedelta(days=i)).isoformat()) for i in range(n)][::-1]
        if grupo == "drop":
            print(nome, "| até", d0, "| dias", len(v), "| hoje US$", arr[-1], "| med7", round(median([x for x in arr[-7:] if x]), 3),
                  "| med30", round(median([x for x in arr[-30:] if x]), 3), "| há 1 ano", arr[-366] if n > 366 else None)
        for i in range(3, n - 3):
            viz = [x for x in arr[i - 3:i + 4] if x]
            if arr[i] and len(viz) == 7 and i > n - 366:
                dia = (d0 - datetime.timedelta(days=n - 1 - i)).weekday()
                sem.setdefault((grupo, dia), []).append(arr[i] / mean(viz) - 1)
        for a in range(35, n - 31, 7):
            h30 = [x for x in arr[a - 30:a] if x]
            h7 = [x for x in arr[a - 7:a] if x]
            fut = arr[a:a + 31]
            if len(h30) < 20 or len(h7) < 4 or sum(1 for x in fut if x) < 20:
                continue
            hoje, m7, m30 = h7[-1], median(h7), median(h30)
            per = "último ano" if a > n - 366 else "ano anterior"
            sit = "abaixo do típico" if hoje < m30 * .98 else "no típico"
            for r, t in (("hoje", hoje), ("mediana 7", max(m7, hoje)), ("mediana 30", max(m30, hoje)), ("maior 30", max(h30))):
                for prazo in (7, 30):
                    dia = next((i for i, x in enumerate(fut[:prazo]) if x and x >= t * .9999), None)
                    fim = next((x for x in fut[prazo - 1::-1] if x), hoje)
                    g = (t if dia is not None else fim) / hoje - 1
                    ac.setdefault((grupo, per, sit, r, prazo), []).append((dia is not None, g))
print("grupo;período;situação;regra;espera;casos;vendeu%;ganho médio%;ganho mediano%;pior que vender hoje%")
for k, x in sorted(ac.items()):
    q = len(x)
    print(";".join(map(str, (*k, q, round(100 * sum(s for s, _ in x) / q), round(100 * mean(min(g, 2) for _, g in x), 1),
                             round(100 * median(g for _, g in x), 1), round(100 * sum(g < -.01 for _, g in x) / q)))))
print("dia da semana (UTC, 0=segunda) contra a média de 7 dias, último ano")
for k, x in sorted(sem.items()):
    print(k, len(x), round(100 * mean(max(-.5, min(.5, g)) for g in x), 2), "%")
print("fim", round(time.time() - T0), "s")

# 2) Esperar (30/12): guardar e vender depois, ou anunciar mais caro e, se não
# vender em 90 dias, vender pelo preço daquele dia. Sempre contra vender hoje.
print("ESPERAR grupo;período;regra;itens;casos;rendeu mais que hoje%;ganho médio%;ganho mediano%")
T1 = time.time()
comuns = [n for n in nomes if " | " in n and not n.startswith("★") and n not in skins
          and "Sticker" not in n and "Souvenir" not in n and "StatTrak" not in n]
es = {}
for grupo, lista in (("caixa do drop", caixas), ("skin do drop", skins), ("outra skin", comuns), ("outra caixa", outras)):
    for nome in lista:
        v = {d: m for d, m, _q in f.vendas(nome) if m and m > 0}
        if len(v) < 60 or time.time() - T1 > 90:
            continue
        d0 = datetime.date.fromisoformat(max(v))
        n = min(1460, (d0 - datetime.date.fromisoformat(min(v))).days + 1)
        arr = [v.get((d0 - datetime.timedelta(days=i)).isoformat()) for i in range(n)][::-1]

        def perto(i):
            x = [y for y in arr[max(0, i - 3):i + 4] if y]
            return median(x) if len(x) >= 3 else None
        for a in range(10, n - 31, 14):
            hoje = perto(a)
            if not hoje:
                continue
            ano = "ano -%d" % ((n - a) // 365 + 1)
            for h in (30, 90, 180, 365):
                fim = perto(a + h) if a + h < n - 3 else None
                if fim:
                    es.setdefault((grupo, ano, "guardar %03d dias" % h), []).append((nome, fim / hoje - 1))
            if a + 90 < n - 3 and perto(a + 90):
                for mais in (5, 10, 20):
                    alvo = hoje * (1 + mais / 100)
                    ok = any(x and x >= alvo for x in arr[a + 1:a + 91])
                    es.setdefault((grupo, ano, "anunciar +%02d%%" % mais), []).append(
                        (nome, (alvo if ok else perto(a + 90)) / hoje - 1))
for k, x in sorted(es.items()):
    g = [y for _, y in x]
    print(";".join(map(str, ("E", *k, len({m for m, _ in x}), len(g), round(100 * sum(y > .01 for y in g) / len(g)),
                             round(100 * mean(min(y, 3) for y in g), 1), round(100 * median(g), 1)))))
print("fim esperar", round(time.time() - T1), "s")
