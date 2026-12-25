"""Simulação só de leitura (25/12): quanto a nota dos itens com nota parcial
mudaria se a fila de encomendas e as vendas do dia viessem da OpenSkin.

Roda no container do worker pelo workflow `manutencao-vm` ->
`simular-fila-externa`. Não grava scan, ranking, histórico nem nota: as notas
são recalculadas em memória com a mesma `scan_engine.scan_item` do site. A
única rede são ~5 consultas ao lote público da OpenSkin (500 nomes cada).
"""
from __future__ import annotations

import collections
import json
import re
import statistics as st
import time
import urllib.request
from datetime import datetime

from lodout import (expansao_skinstrack, fonte_csmarket, fonte_skinstrack,
                    recommendations, scan_engine, scan_store, signals)

URL = "https://api.openskin.dev/v1/prices/batch"
MAX_IDADE_H = 72  # mesmo limite da fila guardada da reserva por item
_DESGASTE = re.compile(r"\s*\((?:Factory New|Minimal Wear|Field-Tested|"
                       r"Well-Worn|Battle-Scarred)\)\s*$")


def skin(nome: str) -> str:
    """Igual a `server._skin_base` (importar o server aqui custa memória)."""
    for p in ("StatTrak™ ", "Souvenir ", "★ "):
        if nome.startswith(p):
            nome = nome[len(p):]
            break
    return _DESGASTE.sub("", nome).strip().lower()


def baixar(nomes: "list[str]") -> dict:
    fora = {}
    for i in range(0, len(nomes), 500):
        req = urllib.request.Request(
            URL, json.dumps({"items": nomes[i:i + 500]}).encode(),
            {"Content-Type": "application/json", "User-Agent": "curl/8"})
        with urllib.request.urlopen(req, timeout=60) as r:
            dados = json.load(r)["data"]
        for n, v in dados.items():
            if (v or {}).get("steam"):
                fora[n] = v["steam"]
        time.sleep(1)
    return fora


def idade_h(s: dict, agora: float) -> float:
    try:
        ts = datetime.fromisoformat(s["updated_at"].replace("Z", "+00:00"))
        return (agora - ts.timestamp()) / 3600
    except (KeyError, ValueError, AttributeError):
        return 9e9


def top(res: "list[dict]", vagas: int = 20,
        sem_prazo: bool = False) -> "list[str]":
    """Top 20 da home (`server._candidatos_filtrados`). `sem_prazo` finge que
    o histórico curto já fechou 30 dias."""
    if sem_prazo:
        res = [{**r, "data_quality": {**(r.get("data_quality") or {}), "n": 30}}
               if 0 < ((r.get("data_quality") or {}).get("n") or 0) < 30 else r
               for r in res]
    out = recommendations.buy_candidates(res, owned_names=set(), limit=10**6)
    pos = {r["name"]: i for i, r in enumerate(out)}
    unicos = {}
    for r in recommendations.completos_primeiro(out, universo=res):
        unicos.setdefault(skin(r["name"]), r)
    out = sorted(unicos.values(), key=lambda r: pos[r["name"]])
    out = recommendations.completos_primeiro(out, universo=res, vagas=vagas)
    return [r["name"] for r in out[:vagas]]


def main() -> None:
    t0 = time.time()
    for g in ("record_item_price", "record_item_volume", "record_item_supply"):
        setattr(signals, g, lambda *a, **k: None)
    scan = scan_store.load_last_scan() or {}
    res = [r for r in scan.get("results") or [] if r.get("name")]
    exp = [r for r in res if r.get("expansao_skinstrack")]
    base = [r for r in res if not r.get("expansao_skinstrack")]
    cat = {r["name"]: r.get("category") for r in res}
    print("coleta", len(res), "| completa", len(base), "| nota parcial", len(exp))
    ctx = fonte_skinstrack.preparar(baixar_se_preciso=False)
    if not ctx or len(ctx.get("itens") or {}) < 1000:
        print("sem o preço do dia de todos os itens; paro aqui")
        return
    agora = time.time()
    ext = baixar([r["name"] for r in res])
    ne = [r["name"] for r in exp]
    ids = sorted(idade_h(ext[n], agora) for n in ne if n in ext)
    print("fonte de fora: tem", len(ids), "de", len(ne),
          "| idade < 24 h:", sum(i < 24 for i in ids),
          "| < 48 h:", sum(i < 48 for i in ids),
          "| < 72 h:", sum(i < 72 for i in ids),
          "| mediana %.0f h" % st.median(ids), "| %.0fs" % (time.time() - t0),
          flush=True)
    num = recommendations._numero
    uteis = {n: s for n, s in ext.items()
             if idade_h(s, agora) < MAX_IDADE_H and num(s.get("buy_order_count"))}
    print("com fila:", sum(n in uteis for n in ne), "| com vendas do dia:",
          sum(n in uteis and num(uteis[n].get("volume_24h")) for n in ne))

    original = fonte_skinstrack.pagina_e_overview

    def com_fila(nome):
        page, over = original(nome)
        s = uteis.get(nome)
        if page is None or s is None:
            return page, over
        page["order_book"]["buy_count"] = s["buy_order_count"]
        if num(s.get("volume_24h")):
            over["volume"] = s["volume_24h"]
        return page, over

    def notas(nomes, fila):
        # Com a fila, a conta é a da fonte principal (`fonte="csmarket"`):
        # vendas valem, e oferta x vendas só pesa em caixas e cápsulas.
        fonte_csmarket.pagina_e_overview = com_fila
        fora = {}
        for n in nomes:
            f = "csmarket" if fila and n in uteis else "skinstrack"
            r = scan_engine.scan_item(n, category=cat[n], fonte=f,
                                      persistir_historico=False)
            if r:
                fora[n] = r
        return fora

    def compara(rot, x, y):
        com = [n for n in x if n in y]
        d = [y[n]["score"] - x[n]["score"] for n in com]
        if not d:
            print(rot, "sem pares")
            return
        a = [abs(v) for v in d]
        print(rot, "| itens", len(d), "| iguais", sum(v == 0 for v in d),
              "| até 5", sum(v <= 5 for v in a), "| mais de 10",
              sum(v > 10 for v in a), "| diferença média %.1f" % st.mean(a),
              "| sobem", sum(v > 0 for v in d), "descem", sum(v < 0 for v in d),
              "| média %.1f -> %.1f" % (st.mean(x[n]["score"] for n in com),
                                        st.mean(y[n]["score"] for n in com)))
        fat = collections.Counter()
        for n in com:
            p, q = ({b.get("factor"): b.get("delta") for b in r[n]["breakdown"]}
                    for r in (x, y))
            fat.update(k for k in set(p) | set(q) if p.get(k) != q.get(k))
        print("   fatores que mudam:", dict(fat), flush=True)

    # 1. Prova: nos itens da coleta completa a nota certa é conhecida.
    hoje = {r["name"]: r for r in base
            if r.get("fonte") == "csmarket" and not r.get("fila_guardada_ts")
            and r["name"] in uteis and (r.get("coletado_em") or 0) > agora - 86400}
    sem, com = notas(hoje, False), notas(hoje, True)
    print("== PROVA nos itens de coleta completa (nota certa conhecida)")
    compara("sem fila x certa ", sem, hoje)
    compara("com fila x certa ", com, hoje)
    print("%.0fs" % (time.time() - t0), flush=True)

    # 2. Os itens com nota parcial.
    a, b = notas(ne, False), notas(ne, True)
    print("== ITENS COM NOTA PARCIAL")
    compara("no ar x recalculada (deve ser igual)", {r["name"]: r for r in exp}, a)
    compara("hoje -> com a fila", a, b)
    for c in sorted({cat[n] or "?" for n in ne}):
        d = [b[n]["score"] - a[n]["score"] for n in ne
             if cat[n] == c and n in a and n in b]
        if d:
            print("  ", c, len(d), "| muda", sum(v != 0 for v in d),
                  "| média da mudança %+.1f" % st.mean(d))
    for rot, x in (("hoje", a), ("com a fila", b)):
        fal = collections.Counter(tuple(recommendations.faltas_da_nota(r))
                                  for r in x.values())
        print("o que falta", rot, dict(fal))
        print("   score >= 70:", sum(r["score"] >= 70 for r in x.values()),
              "| 45-69:", sum(45 <= r["score"] < 70 for r in x.values()),
              "| < 45:", sum(r["score"] < 45 for r in x.values()))

    # 3. Top 20 da home.
    ra, rb = base + list(a.values()), base + list(b.values())
    print("== TOP 20 DA HOME")
    ta = top(ra)
    parcial = set(ne)
    for rot, t in (("com a fila, hoje", top(rb)),
                   ("com a fila e 30 dias de histórico", top(rb, sem_prazo=True)),
                   ("sem a fila e 30 dias de histórico", top(ra, sem_prazo=True))):
        print(rot, "| em comum com o de hoje", len(set(t) & set(ta)))
        for n in t:
            if n not in ta:
                r = b.get(n) or a.get(n) or next(q for q in base if q["name"] == n)
                s = uteis.get(n) or {}
                print("   entra:", n, "| nota", r["score"], "(hoje %s)" %
                      (a[n]["score"] if n in a else r["score"]), "| R$", r["price"],
                      "| fila", s.get("buy_order_count"), "| vendas",
                      s.get("volume_24h"), "| era parcial" if n in parcial else "")
    v = [uteis[n].get("volume_24h") or 0 for n in ne if n in uteis]
    print("vendas por dia nos parciais: zero", sum(x == 0 for x in v),
          "| 1 a 4", sum(1 <= x < 5 for x in v), "| 5+", sum(x >= 5 for x in v))
    print("fim, %.0fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
