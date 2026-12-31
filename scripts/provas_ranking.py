"""Só leitura (31/12/2026): quais dias entram na média do Ranking e o que muda
se as fotos da reserva por item saírem. Lê uma cópia em memória do banco; nada
do site é gravado."""
import collections
import json
import sqlite3
import time

from lodout import fonte_csmarket as f, scan_store
from lodout.public_site import notas_historico as nh, reserva


def br(ts):
    return time.strftime("%d/%m %H:%M", time.gmtime(ts - 10800))


arq = nh._caminho()
mem = sqlite3.connect(":memory:", check_same_thread=False)
c = sqlite3.connect(f"file:{arq}?mode=ro", uri=True, timeout=10)
agora = time.time()
mem.execute("CREATE TABLE pontos (ts REAL, name TEXT, score REAL, position INTEGER, completo INTEGER)")
mem.executemany("INSERT INTO pontos VALUES (?,?,?,?,?)", c.execute(
    "SELECT ts, name, score, position, completo FROM pontos WHERE ts >= ?", (agora - 100 * 86400,)))
c.close()
mem.execute("CREATE INDEX i1 ON pontos (completo, ts, name, score)")
mem.commit()


class Con:
    def __getattr__(self, k): return getattr(mem, k)
    def close(self): pass


inicio = sqlite3.connect(f"file:{arq}?mode=ro", uri=True).execute("SELECT MIN(ts) FROM pontos WHERE completo=1").fetchone()[0]
print("AGORA", br(agora), "| 1a foto completa do banco", br(inicio))
nh._conectar = lambda: Con()
nh._garantir_importado = lambda: None
R, P = f.tempos_de_reserva(), f.tempos_de_reserva(por_item=True)
print("marcas ts", [br(t) for t in R]); print("marcas por_item", [br(t) for t in P])
perto = lambda t, l: any(abs(t - x) <= reserva.TOLERANCIA_S for x in l)
print("== FOTOS COMPLETAS (ultimos 32 dias): hora | itens | situacao")
for ts, n in mem.execute("SELECT ts, COUNT(*) FROM pontos WHERE completo=1 AND ts>=? GROUP BY ts ORDER BY ts", (agora - 32 * 86400,)):
    print(br(ts), n, "FORA (reserva)" if perto(ts, R) else "ENTRA (reserva por item)" if perto(ts, P) else "entra")
print("== EFEITO")
orig = reserva.tempos()
for dias in (7, 30, 90):
    res = []
    for t in (orig, sorted(set(orig) | set(P))):
        reserva.tempos = lambda t=t: t
        res.append(nh.ranking_consistente(dias, agora=agora, top=100000))
    a, b = res
    A, B = [i["name"] for i in a["itens"]], [i["name"] for i in b["itens"]]
    ma, mb = ({i["name"]: i["media"] for i in x["itens"]} for x in res)
    com = [abs(ma[n] - mb[n]) for n in ma if n in mb]
    top = [n for n in A[:20] if n in mb]
    print(dias, "dias | modo", a["modo"], "| coletas", a["coletas"], "->", b["coletas"], "| dias fora", a["dias_reserva"], "->", b["dias_reserva"],
          "| itens na conta", len(A), "->", len(B), "| Top 20 em comum", len(set(A[:20]) & set(B[:20])),
          "| mudanca media da nota media %.2f, maxima %.1f" % (sum(com) / max(1, len(com)), max(com or [0])),
          "| no Top 20 atual: maxima %.1f" % max([abs(ma[n] - mb[n]) for n in top] or [0]))
    print("   sai:", [(n, ma[n], mb.get(n)) for n in A[:20] if n not in B[:20]])
    print("   entra:", [(n, ma.get(n), mb[n]) for n in B[:20] if n not in A[:20]])
print("== 288 x 289")
ls = f._carregar_listagens(); scan = scan_store.load_last_scan(); u = scan_store.load_historico_ciclos()[-1]
nucleo = {r["name"] for r in scan["results"] if r.get("fonte") == "csmarket" or r.get("mantido_do_ciclo_anterior")} | set(u.get("falhas") or [])
print("alvos do ciclo", u.get("alvos"), "| nomes que consigo listar", len(nucleo), "| listagens guardadas", len(ls))
print("guardadas e fora dos alvos:", [(n, br(ls[n].get("ts") or 0), br(ls[n].get("busca_ts") or 0)) for n in sorted(set(ls) - nucleo)])
print("alvos sem listagem guardada:", sorted(nucleo - set(ls)))
