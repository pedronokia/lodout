"""Só leitura (01/01/2027): a coleta com a fonte principal parada, só com o que é
grátis. Roda no container do worker pelo `manutencao-vm` -> `simular-sem-principal`,
com o código do branch em /tmp/sim_seg. Nada do site é gravado; rede só para a
fonte aberta (sem chave). Referência: a nota com os dados completos de hoje.
"""
import collections
import json
import os
import random
import sqlite3
import statistics as st
import time

import lodout

lodout.__path__.insert(0, "/tmp/sim_seg/lodout")
from lodout import fonte_aberta, fonte_csmarket as f, fonte_skinstrack as sk, fonte_steamdata as d, scan_engine, signals

assert f.__file__.startswith("/tmp/sim_seg") and hasattr(f, "inteiros")
for g in ("record_item_price", "record_item_volume", "record_item_supply"):
    setattr(signals, g, lambda *a, **k: None)
sk._gravar_estado = sk.atualizar_historico = lambda *a, **k: None
f._conectar_livro = lambda: sqlite3.connect(f"file:{f._arq_livro_diario()}?mode=ro", uri=True, timeout=10)
os.environ["LODOUT_FONTE_ABERTA"] = "1"

agora = time.time()
cambio = f._ler_estado().get("cambio_ultimo")
todas = f._carregar_listagens()
principal = {n: x for n, x in todas.items() if f.listagem_fresca(x, agora, 24)}
seg = {n: x for n, x in (d._ler(d._arq_precos()).get("itens") or {}).items() if -3600 < agora - x["ts"] < 86400}
alvos = sorted(set(seg) | {n for n, x in todas.items() if agora - float(x.get("busca_ts") or 0) < 2 * 86400})
ctx_sk = sk.preparar(baixar_se_preciso=False) or {}
abertas = fonte_aberta.contagens(alvos, agora)
h = lambda xs: "sem dado" if not xs else "mediana %.1f h, p90 %.1f h" % (st.median(xs), sorted(xs)[int(.9 * (len(xs) - 1))])
print("alvos", len(alvos), "| principal <24 h:", len(principal), "<20 h:", sum(f.listagem_fresca(x, agora, 20) for x in principal.values()),
      "| segunda", len(seg), h([(agora - x["ts"]) / 3600 for x in seg.values()]), "sem anúncios:", sum(not x.get("anuncios") for x in seg.values()))
ks = [n for n in alvos if (ctx_sk.get("itens") or {}).get(n)]
print("catálogo do dia tem", len(ks), h([(agora - float(ctx_sk["itens"][n].get("atualizado") or ctx_sk.get("ts") or 0)) / 3600 for n in ks]),
      "| fonte aberta", len(abertas), "<20 h:", sum(agora - a["ts"] < 72000 for a in abertas.values()))
livro_cheio = f._livro_guardado


def livro_ate(dias):
    """A contagem como estaria se a última fosse de `dias` atrás."""
    def ler(_agora):
        out = {}
        corte = agora - dias * 86400
        conn = f._conectar_livro()
        for nome, dados, busca in conn.execute("SELECT nome, dados, ts FROM livro WHERE dia >= '2026-11-20'"):
            x = json.loads(dados) or {}
            ts = float(x.get("ts") or busca or 0)
            if x.get("encomendas") and f.tem_preco(x) and ts <= corte and (nome not in out or ts > out[nome][0]):
                out[nome] = (ts, x)
        conn.close()
        return {n: v for n, v in out.items() if agora - v[0] < f._FILA_GUARDADA_H * 3600}
    return ler


def montar(base, ctx, segunda, ab, livro):
    f._livro_guardado = livro
    f._CONTEXTO.clear()
    f._CONTEXTO.update(ts=agora, cambio=cambio, listagens=dict(base))
    f.completar_com_reserva(ctx, alvos, agora, segunda=segunda, abertas=ab)
    return dict(f._CONTEXTO["listagens"])


# A nota é cara aqui (o histórico inteiro de cada item): só o Top 20 e 20 sorteados.
from lodout.public_site import ranking  # noqa: E402
_top = [i["name"] for i in (ranking.load_snapshots() or [{}])[-1].get("items", [])]
amostra = [n for n in _top if n in alvos]
n_top = len(amostra)
amostra += random.Random(1).sample([n for n in alvos if n not in _top], 20)
_vendas = {n: f.vendas(n) for n in amostra}
_ler_vendas = f.vendas
f.vendas = lambda n: _vendas[n] if n in _vendas else _ler_vendas(n)


def notas(lst):
    lst = {n: lst[n] for n in amostra if n in lst}
    f._CONTEXTO.clear()
    f._CONTEXTO.update(ts=agora, cambio=cambio, listagens=lst)
    o = {}
    for n in lst:
        r = scan_engine.scan_item(n, fonte="csmarket", persistir_historico=False)
        if r:
            o[n] = (r["score"], {b.get("factor"): b.get("delta") for b in r.get("breakdown") or []})
    return o


hoje = montar(principal, ctx_sk, seg, abertas, livro_cheio)
ref = notas(hoje)
print('amostra', len(amostra), 'sendo do Top 20', n_top, flush=True)
so_lote = {n: {k: v for k, v in x.items() if k not in ("encomendas", "encomendas_ts", "anuncios")} for n, x in seg.items()}
casos = {
    "hoje (principal + segunda)": (principal, ctx_sk, seg, abertas, livro_cheio),
    "principal parada, segunda no grátis, contagem de 3 dias": ({}, ctx_sk, so_lote, abertas, livro_ate(3)),
    "principal parada, segunda no grátis, contagem de 14 dias": ({}, ctx_sk, so_lote, abertas, livro_ate(14)),
    "principal e segunda paradas, contagem de 14 dias": ({}, ctx_sk, {}, abertas, livro_ate(14)),
    "principal, segunda e aberta paradas, contagem de 14 dias": ({}, ctx_sk, {}, {}, livro_ate(14)),
    "só a segunda no grátis e a aberta, contagem de 14 dias": ({}, {}, so_lote, abertas, livro_ate(14)),
}
for nome, c in casos.items():
    lst = montar(*c)
    ok = {n for n, x in lst.items() if x.get("origem") is None and f.listagem_fresca(x, agora, 20)}
    ok |= set(f.inteiros({"listagens": lst}, alvos, agora))
    falta = collections.Counter()
    for n in alvos:
        if n not in ok:
            x = lst.get(n)
            falta["não completado" if not x else "sem anúncios" if not x.get("anuncios") else
                  "sem vendas" if x.get("vendas_24h") is None else "preço de mais de 20 h"] += 1
    if not nome.startswith(('principal parada, segunda no grátis, contagem de 14', 'principal e segunda', 'só a segunda')):
        continue
    o = notas(lst)
    dif = {n: o[n][0] - ref[n][0] for n in o if n in ref}
    fat = collections.Counter(k for n in dif for k in set(o[n][1]) | set(ref[n][1]) if o[n][1].get(k) != ref[n][1].get(k))
    print("==", nome, "\n   completos %d de %d (%.0f%%) | falta: %s" % (len(ok), len(alvos), 100 * len(ok) / len(alvos), dict(falta)), flush=True)
    print("   notas %d | iguais %d, a mais de 5 pontos %d, diferença média %.1f | fatores %s" % (
        len(dif), sum(not x for x in dif.values()), sum(abs(x) > 5 for x in dif.values()),
        st.mean(map(abs, dif.values())) if dif else 0, dict(fat.most_common(5))), flush=True)
