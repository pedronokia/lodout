"""Só leitura (01/01/2027): diagnóstico técnico da coleta. Roda no container do
worker pelo `manutencao-vm` -> `diagnostico-coleta`. Nada é gravado e nada vai à
Steam. Gasta até 40 créditos da fonte principal (20 mil por mês) para responder:
uma segunda coleta no mesmo dia traria dado novo?
"""
import collections
import json
import random
import statistics as st
import time

from lodout import fonte_csmarket as f, fonte_skinstrack as sk, fonte_steamdata as d, precos_lojas as p, scan_store

A = time.time()
BR = lambda t, fmt="%d/%m %Hh%M": time.strftime(fmt, time.gmtime(t - 3 * 3600))

print("== CICLOS (fim em Brasília)")
ciclos = scan_store.load_historico_ciclos() or []
antes = None
for c in ciclos:
    print(BR(c["ts"]), scan_store.resultado_do_ciclo(c), "intervalo %.1f h" % ((c["ts"] - antes) / 3600) if antes else "",
          {k: v for k, v in c.items() if k in ("itens", "alvos", "do_dia", "reserva", "duracao_min", "por_item", "motivo")})
    antes = c["ts"]

print("== CONTA DA PRINCIPAL (restam, dias até renovar)", p._conta(), "sobra", p.sobra_do_mes())
e = f._ler_estado()
for k in ("fonte_parada", "ultimo_ciclo", "ultima_rodada_top", "ultima_rodada_faltantes"):
    print(k, e.get(k))
print("== CATÁLOGO", {k: v for k, v in sk._ler_estado().items() if not isinstance(v, (list, dict))} if hasattr(sk, "_ler_estado") else "")
print("== SEGUNDA", {k: v for k, v in d._ler(d._arq_estado()).items()})

print("== A PRINCIPAL POR DIA: itens com dado gerado no dia (UTC) | hora de Brasília em que o dado nasceu")
conn = f._conectar_livro()
nasceu = collections.defaultdict(set)
for dia, nome, dados in conn.execute("SELECT dia, nome, dados FROM livro WHERE dia >= '2026-12-01'"):
    x = json.loads(dados) or {}
    if x.get("ts") and not x.get("origem"):
        nasceu[nome].add(float(x["ts"]))
conn.close()
por_dia, por_hora = collections.Counter(), collections.defaultdict(collections.Counter)
for nome, tss in nasceu.items():
    for t in tss:
        dd = time.strftime("%m-%d", time.gmtime(t - 3 * 3600))
        por_dia[dd] += 1
        por_hora[dd][int(time.strftime("%H", time.gmtime(t - 3 * 3600)))] += 1
for dd in sorted(por_dia):
    if dd >= "12-01" or dd < "02-01":
        print(dd, por_dia[dd], dict(sorted(por_hora[dd].items())))

print("== BANCOS DA COLETA (MB, dias guardados, integridade)")
import os
import sqlite3
from lodout import _paths, vendas_dia
for nome, arq, tabela, coluna in (("livro de encomendas", f._arq_livro_diario(), "livro", "dia"),
                                  ("vendas da principal", f._pasta() / "historico.sqlite3", "vendas", "dia"),
                                  ("historico do mercado", sk._pasta() / "historico.sqlite3", None, None),
                                  ("vendas do dia", _paths.DATA_DIR / "csgotrader" / "vendas_dia.sqlite3", None, None)):
    if not os.path.exists(arq):
        print(nome, "não existe"); continue
    c = sqlite3.connect(f"file:{arq}?mode=ro", uri=True, timeout=10)
    ts = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    extra = c.execute(f"SELECT count(DISTINCT {coluna}), min({coluna}), max({coluna}) FROM {tabela}").fetchone() if tabela == "livro" else ""
    print(nome, round(os.path.getsize(arq) / 1e6, 1), "MB", ts, extra)
    c.close()
bk = _paths.DATA_DIR / "backups"
print("BACKUPS", {p.name: round(p.stat().st_size / 1e6, 1) for p in sorted(bk.iterdir()) if p.is_file()} if bk.exists() else "sem pasta")

print("== AMOSTRA AGORA", BR(A))
guard = f._carregar_listagens()
scan = scan_store.load_last_scan() or {}
alvos = [r["name"] for r in scan.get("results") or [] if not r.get("expansao_skinstrack")]
velhos = [n for n in alvos if not f.listagem_fresca(guard.get(n), A, 20)]
novos = [n for n in alvos if n not in set(velhos)]
print("alvos", len(alvos), "| principal com dado de menos de 20 h:", len(novos), "| sem:", len(velhos))
rnd = random.Random(7)
if os.environ.get("SEM_GASTAR") or "--sem-gastar" in __import__("sys").argv:
    raise SystemExit
res = collections.Counter()
idades = []
for grupo, xs in (("velhos", rnd.sample(velhos, min(32, len(velhos)))), ("novos", rnd.sample(novos, min(8, len(novos))))):
    for n in xs:
        status, lst = f.buscar_listagem(n)
        time.sleep(f._PAUSA_S)
        if not lst:
            res[grupo, "sem resposta", status] += 1
            continue
        ts, ant = lst.get("ts") or 0, (guard.get(n) or {}).get("ts") or 0
        res[grupo, "avançou" if ts > ant + 60 else "igual", "<20 h" if f.listagem_fresca(lst, A, 20) else "20 h ou mais"] += 1
        idades.append((A - ts) / 3600)
print(dict(res))
if idades:
    idades.sort()
    print("idade do dado agora: mediana %.1f h, menor %.1f, maior %.1f" % (st.median(idades), idades[0], idades[-1]))
