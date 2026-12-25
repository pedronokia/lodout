"""Simulação só de leitura (25/12): quanto a nota dos itens com nota parcial
mudaria com preço, fila, vendas do dia e histórico diário de vendas da OpenSkin.

A 1ª rodada (run 51795725081) testou só a fila e as vendas: +10 pontos em
quase todos (1.637 de 1.800), sem chegar mais perto da nota certa.

Roda FORA da VM: `python scripts/simular_fila_externa.py coleta.json`, com a
última coleta exportada por `manutencao-vm` -> `simular-fila-externa`. As
notas saem da mesma `scan_engine.scan_item` do site, em memória; nada é gravado.
"""
from __future__ import annotations

import collections
import json
import multiprocessing
import re
import statistics as st
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lodout import fonte_csmarket, recommendations, scan_engine  # noqa: E402

API = "https://api.openskin.dev/v1/"
LOTE_HIST = 100
DESDE = "2013-01-01"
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


def pedir(caminho: str, corpo: dict) -> dict:
    req = urllib.request.Request(
        API + caminho, json.dumps(corpo).encode(),
        {"Content-Type": "application/json", "User-Agent": "curl/8"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)["data"]


def baixar(nomes: "list[str]") -> dict:
    fora = {}
    for i in range(0, len(nomes), 500):
        dados = pedir("prices/batch", {"items": nomes[i:i + 500]})
        fora.update({n: v["steam"] for n, v in dados.items()
                     if (v or {}).get("steam")})
        time.sleep(1)
    return fora


def historico(nomes: "list[str]") -> dict:
    dados = pedir("history/batch", {
        "items": nomes, "marketplace": "steam", "interval": "daily",
        "from": DESDE, "to": time.strftime("%Y-%m-%d", time.gmtime())})
    return {n: [(p["timestamp"][:10], p["price"], p.get("volume"))
                for p in v or [] if p.get("price")] for n, v in dados.items()}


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


CAMBIO = 0.0


def lote(tarefa: "tuple[list[dict], dict]") -> "list[tuple]":
    """[(nome, nota nova, nota com o histórico cortado no nosso último dia,
    dias de histórico, último dia)] de até `LOTE_HIST` itens."""
    itens, precos = tarefa
    hist = historico([r["name"] for r in itens])
    fora = []
    for r in itens:
        n, s, h = r["name"], precos[r["name"]], hist.get(r["name"]) or []

        def pagina(pontos):
            menor = round(s["ask"] * CAMBIO, 2)
            livro = {"best_ask": menor, "sell_count": s.get("sell_order_count"),
                     "buy_count": s["buy_order_count"]}
            if s.get("bid"):
                livro["best_bid"] = round(s["bid"] * CAMBIO, 2)
                livro["spread"] = round(menor - livro["best_bid"], 2)
            med = s.get("median")
            return ({"order_book": livro, "order_book_approx": False,
                     "meta": {"collection": r.get("colecao")},
                     "price_history": [
                         {"time": fonte_csmarket._dia_ts(d),
                          "price_median": round(p * CAMBIO, 4), "purchases": v}
                         for d, p, v in pontos]},
                    {"lowest": menor, "volume": s.get("volume_24h"),
                     "median": round(med * CAMBIO, 2) if med else None})

        def nota(pontos):
            fonte_csmarket.pagina_e_overview = lambda _n: pagina(pontos)
            vol = [{"ts": fonte_csmarket._dia_ts(d), "value": float(v)}
                   for d, _p, v in h[-30:] if v]
            return scan_engine.scan_item(
                n, category=r.get("category"), fonte="csmarket",
                persistir_historico=False, volume_history=vol)

        cortada = None
        if not r.get("expansao_skinstrack") and r.get("vendas_ate"):
            cortada = nota([p for p in h if p[0] <= r["vendas_ate"]])
        fora.append((n, nota(h), cortada, len(h), h[-1][0] if h else ""))
    return fora


def compara(rot: str, x: dict, y: dict) -> None:
    com = [n for n in x if n in y]
    d = [y[n]["score"] - x[n]["score"] for n in com]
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
    print("   fatores que mudam:", dict(fat.most_common()), flush=True)


def main() -> None:
    global CAMBIO
    t0 = agora = time.time()
    dados = json.loads(Path(sys.argv[1]).read_text())
    CAMBIO = dados["cambio"]
    res = dados["itens"]
    exp = {r["name"]: r for r in res if r.get("expansao_skinstrack")}
    base = [r for r in res if not r.get("expansao_skinstrack")]
    certos = {r["name"]: r for r in base
              if r.get("fonte") == "csmarket" and not r.get("fila_guardada_ts")
              and (r.get("coletado_em") or 0) > dados["ts"] - 86400}
    ext = baixar([r["name"] for r in res])
    num = recommendations._numero
    for limite in (24, 48, 72):
        print("idade < %d h: %d de %d parciais" % (limite, sum(
            idade_h(ext[n], agora) < limite for n in exp if n in ext), len(exp)))
    uteis = {n: s for n, s in ext.items()
             if idade_h(s, agora) < MAX_IDADE_H and s.get("ask")
             and num(s.get("buy_order_count"))}
    alvo = [r for r in [*certos.values(), *exp.values()] if r["name"] in uteis]
    lotes = [(p, {r["name"]: uteis[r["name"]] for r in p})
             for p in (alvo[i:i + LOTE_HIST] for i in range(0, len(alvo), LOTE_HIST))]
    novas, cortadas, dias, ate = {}, {}, {}, {}
    with multiprocessing.get_context("fork").Pool(3) as pool:
        for saida in pool.imap_unordered(lote, lotes):
            for n, r, c, q, u in saida:
                if r:
                    novas[n], dias[n], ate[n] = r, q, u
                if c:
                    cortadas[n] = c
    print("recalculados", len(novas), "de", len(alvo), "| dias de histórico: mediana",
          st.median(dias.values()), "| menos de 30:", sum(v < 30 for v in dias.values()),
          "| último dia:", collections.Counter(ate.values()).most_common(4))

    print("== PROVA nos itens de coleta completa (nota certa conhecida)")
    compara("tudo de fora x a do site", certos, {n: novas[n] for n in certos if n in novas})
    compara("idem, histórico até o mesmo dia", certos, cortadas)

    print("== ITENS COM NOTA PARCIAL")
    b = {**exp, **{n: r for n, r in novas.items() if n in exp}}
    compara("hoje -> completa", exp, b)
    dif = [b[n]["price"] / exp[n]["price"] - 1 for n in exp if n in novas]
    print("preço de fora / o do site: mediana %+.1f%%" % (100 * st.median(dif)),
          "| a mais de 10%%: %d" % sum(abs(v) > .1 for v in dif))
    for rot, x in (("hoje", exp), ("completa", b)):
        fal = collections.Counter(tuple(recommendations.faltas_da_nota(r))
                                  for r in x.values())
        print(rot, "| falta:", dict(fal), "| forte", sum(r["score"] >= 70 for r in x.values()),
              "neutra", sum(45 <= r["score"] < 70 for r in x.values()),
              "fraca", sum(r["score"] < 45 for r in x.values()), "| alerta de alta",
              sum((r.get("pump_risk") or {}).get("level") == "high" for r in x.values()))

    print("== TOP 20 DA HOME")
    ta, tb = top(res), top(base + list(b.values()))
    print("em comum", len(set(ta) & set(tb)), "| parciais no de hoje",
          sum(n in exp for n in ta), "| no novo", sum(n in exp for n in tb))
    for i, n in enumerate(tb, 1):
        if n not in ta:
            s = ext.get(n) or {}
            print("  entra em %dº:" % i, n, "| nota", b[n]["score"] if n in b else "?",
                  "(hoje %s)" % (exp[n]["score"] if n in exp else "igual"), "| R$",
                  b[n]["price"] if n in b else "", "| fila", s.get("buy_order_count"),
                  "| vendas", s.get("volume_24h"))
    print("  saem:", [n for n in ta if n not in tb])
    print("fim, %.0fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
