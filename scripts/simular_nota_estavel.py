"""Só leitura (24/12, refeito em 30/12): a nota com `LODOUT_NOTA_ESTAVEL`
desligada e ligada, nos dias recentes que têm fila de encomendas no livro. Roda
por `manutencao-vm` -> `simular-nota-estavel`; nada é gravado.

Referência = regras de hoje com o histórico de vendas até a véspera. "atraso N" =
histórico parado N dias antes dela (ao vivo ele é renovado 1x por semana). Só
entram itens cujo histórico guardado já chega à véspera do dia."""
import collections
import os
import signal
import statistics as st
import time

from lodout import fonte_csmarket as f, scan_engine, signals

for g in ("record_item_price", "record_item_volume", "record_item_supply"):
    setattr(signals, g, lambda *a, **k: None)
# O SSH que estoura o tempo não encerra o `python -` dentro do container: para
# as simulações antigas (só elas rodam por `python -`) antes de começar.
for _p in os.listdir("/proc"):
    if _p.isdigit() and int(_p) != os.getpid():
        try:
            with open(f"/proc/{_p}/cmdline", "rb") as _a:
                if _a.read().split(b"\0")[:2] == [b"python", b"-"]:
                    os.kill(int(_p), signal.SIGTERM)
                    print("simulação antiga encerrada")
        except OSError:
            pass
if os.environ.get("SO_LIMPAR"):
    raise SystemExit
signal.alarm(33 * 60)
T0 = time.time()
META, VD, LIM = {}, {}, [""]
_ler, _vendas = scan_engine._ler_pagina_guardada, f.vendas


def meta(n):
    if n not in META:
        c = _ler(n)
        META[n] = (0, {"meta": c[1].get("meta")}) if c else None
    return META[n]


def cheia(n):
    if n not in VD:
        VD[n] = _vendas(n)
    return VD[n]


scan_engine._ler_pagina_guardada = meta
f.vendas = lambda n: [v for v in cheia(n) if v[0] <= LIM[0]]


def antes(dia, k):
    return time.strftime("%Y-%m-%d", time.gmtime(f._dia_ts(dia) - k * 86400 + 3600))


ctx, dias = {}, []
# ~0,3 s por nota na VM: 4 dias x 5 versões cabem nos 35 min do SSH.
for d in ("2026-12-24", "2026-12-25", "2026-12-26", "2026-12-27"):
    c = f.contexto_do_dia(d)
    if not c:
        print(d, "sem livro")
        continue
    lst = {n: x for n, x in c["listagens"].items() if f._serve_ao_ciclo(x, c)}
    # A última venda pode ter sido há dias: vale a hora da busca do histórico.
    b = f._buscas()
    ok = {n: x for n, x in lst.items() if x.get("encomendas") and cheia(n) and b.get(n, 0) >= f._dia_ts(d)}
    print(d, "listagens", len(c["listagens"]), "| com preço do dia", len(lst), "| com fila e histórico até a véspera", len(ok))
    if len(ok) >= 60:
        ctx[d] = {**c, "listagens": ok}
        dias.append(d)
print("dias usados:", dias)
V = {"atual, atraso 3": ("0", 3), "atual, atraso 6": ("0", 6), "as três, atraso 3": ("1", 3),
     "as três, histórico a cada 2 dias": ("1", 1), "REF": ("0", 0)}
def topo(o, nomes):
    return set(sorted(nomes, key=lambda n: (-o[n][0], -o[n][1], n))[:20])


def cmp(x, y):
    com = [n for n in x if n in y]
    if len(com) < 40:
        return None
    e = [abs(x[n][0] - y[n][0]) for n in com]
    return len(e), st.mean(e), sum(q > 10 for q in e), len(topo(x, com) & topo(y, com))


N = {}
for d in dias:
    f._CONTEXTO.clear()
    f._CONTEXTO.update(ctx[d])
    for rot, (liga, atraso) in V.items():
        os.environ["LODOUT_NOTA_ESTAVEL"] = liga
        LIM[0] = antes(d, 1 + atraso)
        o = {}
        for n in ctx[d]["listagens"]:
            r = scan_engine.scan_item(n, fonte="csmarket", persistir_historico=False)
            time.sleep(0.03)
            if r:
                o[n] = (r["score"], signals.raw_score(r["breakdown"]))
        N[d, rot] = o
    print(d, "%.0f s |" % (time.time() - T0), {v: cmp(N[d, v], N[d, "REF"]) for v in V if v != "REF"}, flush=True)


soma = collections.defaultdict(list)
print("== distância da referência: variante | dia | itens, erro médio, mais de 10 pontos, Top 20 em comum")
for ref in ("REF",):
    for rot in V:
        for d in dias:
            q = cmp(N[d, rot], N[d, ref]) if rot != ref else None
            if q:
                soma[ref, rot].append(q)
                print("contra", ref, "|", rot, "|", d[8:], "| %d, %.1f, %d, %d" % q)
print("== salto de um dia para o outro")
for rot in V:
    for a, b in zip(dias, dias[1:]):
        q = cmp(N[a, rot], N[b, rot])
        if q:
            soma["salto", rot].append(q)
            print(rot, "|", a[8:], "->", b[8:], "| %d, %.1f, %d, %d" % q)
print("== RESUMO (média dos dias)")
for (ref, rot), q in soma.items():
    n = sum(x[0] for x in q)
    print(ref, "|", rot, "| erro médio %.1f | mais de 10: %.0f%% | Top 20 em comum %.1f" % (
        sum(x[0] * x[1] for x in q) / n, 100 * sum(x[2] for x in q) / n, st.mean(x[3] for x in q)))
print("FIM %.0f s" % (time.time() - T0))
