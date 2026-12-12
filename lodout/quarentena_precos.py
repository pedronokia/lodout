"""Quarentena de pontos de preço comprovadamente errados (12/12).

Achado de 12/12 (workflow `manutencao-vm` -> `pontos-podres`): o histórico
de algumas facas e luvas ★ tem dias com UMA venda a centavos num item de
milhares (ex.: ★ Butterfly Knife | Fade (FN) a R$ 0,03 em 21/11/2020, com
vizinhos em ~R$ 7.000). Os mesmos dias aparecem nas vendas diárias (dólar)
e nas cópias da página da Steam (reais), duas fontes independentes: é
registro da própria Steam, não erro de leitura nosso, mas não é preço de
mercado.

Critério ESTRITO (o único que tira ponto daqui): ponto isolado, 100x ou
mais ABAIXO da mediana dos 3 vizinhos de cada lado, com esses vizinhos
coerentes entre si (maior/menor <= 3) e no máximo 1 venda no dia. Salto
para cima, ponto com mais vendas ou vizinhança bagunçada ficam: na dúvida,
não apaga.

`data/quarentena_precos.json` guarda cada ponto tirado (fonte, item, dia,
valor, mediana dos vizinhos, motivo) e é o que faz a renovação semanal das
vendas diárias pular esses dias (`fonte_csmarket.gravar_vendas`), para o
ponto não voltar. Limpeza: `python -m lodout.quarentena_precos [--aplicar]`
(sem `--aplicar` só lista), com backup antes em
`data/backups/pontos_podres-AAAAMMDD-HHMMSS/`.
"""
from __future__ import annotations

import argparse
import gzip
import json
import shutil
import sqlite3
import statistics
import sys
import time
from pathlib import Path

from lodout import _paths

FATOR = 100.0
VIZINHOS = 3
VIZINHOS_COERENTES = 3.0
VENDAS_MAX = 1
MOTIVO = ("ponto isolado 100x ou mais abaixo da mediana dos vizinhos, "
          "com no máximo 1 venda no dia")

_CACHE: dict = {"chave": None, "vendas": {}}


def _arq() -> Path:
    return _paths.DATA_DIR / "quarentena_precos.json"


def ler() -> list[dict]:
    dados = _paths.load_json_record(_arq(), {})
    pontos = dados.get("pontos") if isinstance(dados, dict) else None
    return [p for p in pontos or [] if isinstance(p, dict)]


def dias_vendas() -> "dict[str, set[str]]":
    """{item: {dia, ...}} dos pontos das vendas diárias em quarentena.
    Lido pela identidade do arquivo (mtime, tamanho): barato a cada item."""
    arq = _arq()
    try:
        st = arq.stat()
    except OSError:
        return {}
    chave = (str(arq), st.st_mtime_ns, st.st_size)
    if _CACHE["chave"] != chave:
        out: "dict[str, set[str]]" = {}
        for p in ler():
            if p.get("fonte") == "vendas" and p.get("item") and p.get("dia"):
                out.setdefault(p["item"], set()).add(str(p["dia"]))
        _CACHE.update(chave=chave, vendas=out)
    return _CACHE["vendas"]


# ── Detecção (pura) ──────────────────────────────────────────────────

def isolados_estritos(serie: list) -> list[tuple]:
    """serie: [(dia, preco, volume)] em ordem de dia. Devolve
    [(indice, preco, mediana_vizinhos)] dos pontos no critério estrito."""
    out = []
    n = len(serie)
    for i in range(n):
        dia, preco, volume = serie[i]
        if volume is not None and volume > VENDAS_MAX:
            continue
        viz = [serie[j][1] for j in range(max(0, i - VIZINHOS), min(n, i + VIZINHOS + 1))
               if j != i]
        if len(viz) < 4 or min(viz) <= 0 or preco is None or preco <= 0:
            continue
        if max(viz) / min(viz) > VIZINHOS_COERENTES:
            continue
        med = statistics.median(viz)
        if med / preco >= FATOR:
            out.append((i, preco, med))
    return out


def _dia_utc(ts: float) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(ts))


def serie_diaria_da_copia(price_history: list) -> list[tuple]:
    """Série diária (UTC) de uma cópia da página da Steam, no mesmo formato
    de `signals.daily_series` (preço ponderado pelas vendas do dia)."""
    from lodout import signals
    return [(_dia_utc(p["time"]), p["price_median"], p.get("purchases"))
            for p in signals.daily_series(price_history)]


# ── Varredura e limpeza ──────────────────────────────────────────────

def _vendas_arq() -> Path:
    from lodout import fonte_csmarket
    return fonte_csmarket._arq_historico()


def achar_vendas() -> list[dict]:
    arq = _vendas_arq()
    if not arq.exists():
        return []
    conn = sqlite3.connect(f"file:{arq}?mode=ro", uri=True, timeout=30)
    try:
        por: "dict[str, list]" = {}
        for nome, dia, med, vol in conn.execute(
                "SELECT nome, dia, mediana, volume FROM vendas ORDER BY nome, dia"):
            por.setdefault(nome, []).append((dia, med, vol))
    finally:
        conn.close()
    out = []
    for nome, serie in por.items():
        for i, preco, med in isolados_estritos(serie):
            out.append({"fonte": "vendas", "item": nome, "dia": serie[i][0],
                        "valor": preco, "mediana_vizinhos": round(med, 4),
                        "vendas_no_dia": serie[i][2], "moeda": "USD"})
    return out


def _pasta_copias() -> Path:
    return _paths.DATA_DIR / "rodizio_paginas"


def achar_copias() -> list[dict]:
    out = []
    pasta = _pasta_copias()
    for arq in sorted(pasta.glob("*.json.gz")) if pasta.exists() else []:
        try:
            dados = json.loads(gzip.decompress(arq.read_bytes()).decode("utf-8"))
        except Exception:
            continue
        ph = (dados.get("page") or {}).get("price_history") or []
        serie = serie_diaria_da_copia(ph)
        for i, preco, med in isolados_estritos(serie):
            out.append({"fonte": "copia_steam", "item": dados.get("name"),
                        "arquivo": arq.name, "dia": serie[i][0],
                        "valor": round(preco, 4), "mediana_vizinhos": round(med, 4),
                        "vendas_no_dia": serie[i][2], "moeda": "BRL"})
        del dados, ph
    return out


def _tirar_da_copia(arq: Path, limite: "dict[str, float]") -> int:
    """Tira da cópia os pontos brutos dos dias em `limite` com preço 100x ou
    mais abaixo da mediana dos vizinhos (limite = mediana / FATOR). Outro
    ponto do mesmo dia, se houver, fica. Devolve quantos saíram."""
    dados = json.loads(gzip.decompress(arq.read_bytes()).decode("utf-8"))
    ph = (dados.get("page") or {}).get("price_history") or []
    fica, saiu = [], 0
    for p in ph:
        t = p.get("time") if isinstance(p, dict) else None
        dia = _dia_utc(t) if isinstance(t, (int, float)) else None
        preco = p.get("price_median") if isinstance(p, dict) else None
        if (dia in limite and isinstance(preco, (int, float))
                and preco <= limite[dia]):
            saiu += 1
            continue
        fica.append(p)
    if saiu:
        dados["page"]["price_history"] = fica
        _paths.atomic_write_bytes(arq, gzip.compress(
            json.dumps(dados).encode("utf-8")))
    return saiu


def aplicar(achados: list[dict], agora: "float | None" = None) -> dict:
    """Backup, quarentena e remoção. Devolve o resumo."""
    agora = time.time() if agora is None else agora
    pasta = (_paths.DATA_DIR / "backups"
             / time.strftime("pontos_podres-%Y%m%d-%H%M%S", time.gmtime(agora)))
    pasta.mkdir(parents=True, exist_ok=True)
    vendas = [a for a in achados if a["fonte"] == "vendas"]
    copias = [a for a in achados if a["fonte"] == "copia_steam"]
    # 1) backup: o banco das vendas (cópia consistente) e as cópias tocadas
    if vendas and _vendas_arq().exists():
        origem = sqlite3.connect(str(_vendas_arq()), timeout=30)
        destino = sqlite3.connect(str(pasta / "historico.sqlite3"))
        try:
            origem.backup(destino)
        finally:
            destino.close()
            origem.close()
    for arq in sorted({a["arquivo"] for a in copias}):
        shutil.copy2(_pasta_copias() / arq, pasta / arq)
    # 2) quarentena (antes de apagar: se cair no meio, a renovação já pula)
    existentes = ler()
    chaves = {(p.get("fonte"), p.get("item"), p.get("dia")) for p in existentes}
    novos = [{**a, "motivo": MOTIVO, "removido_em": agora, "backup": pasta.name}
             for a in achados if (a["fonte"], a["item"], a["dia"]) not in chaves]
    _paths.atomic_write_text(_arq(), json.dumps(
        {"criterio": MOTIVO, "pontos": existentes + novos},
        ensure_ascii=False, indent=1))
    # 3) remoção
    linhas = 0
    if vendas:
        conn = sqlite3.connect(str(_vendas_arq()), timeout=30)
        conn.execute("PRAGMA busy_timeout=30000")
        try:
            with conn:
                for a in vendas:
                    linhas += conn.execute(
                        "DELETE FROM vendas WHERE nome = ? AND dia = ? AND mediana = ?",
                        (a["item"], a["dia"], a["valor"])).rowcount
        finally:
            conn.close()
    brutos = 0
    por_arq: "dict[str, dict[str, float]]" = {}
    for a in copias:
        por_arq.setdefault(a["arquivo"], {})[a["dia"]] = a["mediana_vizinhos"] / FATOR
    for arq, limites in por_arq.items():
        brutos += _tirar_da_copia(_pasta_copias() / arq, limites)
    return {"backup": str(pasta.relative_to(_paths.DATA_DIR)),
            "quarentena": str(_arq().relative_to(_paths.DATA_DIR)),
            "vendas_linhas_removidas": linhas, "vendas_pontos": len(vendas),
            "copias_pontos": len(copias), "copias_arquivos": len(por_arq),
            "copias_pontos_brutos_removidos": brutos}


def main(argv: "list[str] | None" = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--aplicar", action="store_true")
    ap.add_argument("--esperado-vendas", type=int)
    ap.add_argument("--esperado-copias", type=int)
    a = ap.parse_args(argv)
    achados = achar_vendas() + achar_copias()
    for x in achados:
        print(" | ".join(str(x.get(k)) for k in
                         ("fonte", "item", "dia", "valor", "mediana_vizinhos", "vendas_no_dia")))
    nv = sum(1 for x in achados if x["fonte"] == "vendas")
    nc = len(achados) - nv
    print(f"vendas diárias: {nv} pontos | cópias da Steam: {nc} pontos")
    if not a.aplicar:
        return 0
    if ((a.esperado_vendas is not None and nv != a.esperado_vendas)
            or (a.esperado_copias is not None and nc != a.esperado_copias)):
        print("contagem diferente da esperada: nada foi apagado")
        return 2
    print(json.dumps(aplicar(achados), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
