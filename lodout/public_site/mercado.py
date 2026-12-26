"""Visão geral do mercado (26/12): como os preços andaram em 1, 7 e 30 dias.

Vistos em 26/12: Pricempire (valor do mercado, altas e quedas), SteamAnalyst
(índice, quantos subiram e caíram, mapa por categoria) e Skinpock. De lá vêm
as regras de limpeza, publicadas pela SteamAnalyst: variação de até 0,5% conta
como estável, item barato fica fora (um centavo vira porcentagem grande) e
alta ou queda só entra na lista com um segundo dia que confirme o preço.

NÃO publicamos "valor total do mercado" (ninguém sabe quantas unidades de cada
item existem) nem "medo e ganância" (soa como previsão).

Só usa o histórico diário já guardado; nenhuma consulta de rede e nada daqui
entra na nota. A conta percorre ~400 mil pontos, então é feita 1x por dia de
dado novo (`atualizar`, na linha que aquece o site) e a página lê só o resumo.
"""
from __future__ import annotations

import logging
import math
import re
import sqlite3
import threading
import time
from array import array
from pathlib import Path

from lodout import _paths

_logger = logging.getLogger(__name__)

VERSAO = 1
PERIODOS = (1, 7, 30)
# Abaixo disto um centavo de diferença já é porcentagem grande.
PRECO_MIN = 10.0
ANUNCIOS_MIN = 10
# Para a lista de altas e quedas: mercado com gente vendendo de verdade.
ANUNCIOS_MIN_LISTA = 50
ESTAVEL_PCT = 0.5
# Acima disto, em geral é um anúncio solto ou erro de registro.
TETO_PCT = {1: 30.0, 7: 75.0, 30: 150.0}
# Corta os 5% mais extremos de cada lado antes da média.
CORTE = 0.05
ITENS_MIN = 200
ITENS_MIN_CATEGORIA = 15
LISTA_N = 10
# O preço do item pode ter sido lido na véspera.
_FOLGA_DIAS = 1
_DIA_S = 86400
_DESGASTE_RE = re.compile(r" \([^)]*\)$")

_LOCK = threading.Lock()
_CACHE: dict = {"chave": None, "dados": None}


def _arquivo() -> Path:
    return Path(_paths.DATA_DIR) / "mercado" / "resumo.json"


def _banco() -> Path:
    from lodout import fonte_skinstrack
    return fonte_skinstrack._arq_historico()


def _ler_banco(caminho: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{caminho}?mode=ro", uri=True, timeout=30)
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def _media_aparada(valores) -> "float | None":
    """Média sem os extremos de cada lado (`CORTE`)."""
    v = sorted(valores)
    if not v:
        return None
    k = int(len(v) * CORTE)
    v = v[k:len(v) - k] or v
    return math.fsum(v) / len(v)


def _pct(log: "float | None") -> "float | None":
    return None if log is None else round((math.exp(log) - 1) * 100, 2)


def _base(nome: str) -> str:
    for prefixo in ("★ StatTrak™ ", "StatTrak™ ", "Souvenir ", "★ "):
        if nome.startswith(prefixo):
            nome = nome[len(prefixo):]
            break
    return _DESGASTE_RE.sub("", nome).lower()


def _series(conn: sqlite3.Connection, fim: int):
    """(id do item, [preço ou 0 por dia], anúncios no fim), um item por vez.
    A posição 0 é o primeiro dia da janela e a última é `fim`."""
    inicio = fim - max(PERIODOS)
    n = fim - inicio + 1
    atual, bruto, anuncios = None, None, None
    for item, dia, preco, anun in conn.execute(
            "SELECT item, dia, preco, anuncios FROM pontos"
            " WHERE dia BETWEEN ? AND ? ORDER BY item, dia",
            (inicio, fim)):
        if item != atual:
            if atual is not None:
                yield atual, bruto, anuncios
            atual, bruto, anuncios = item, array("d", bytes(8 * n)), None
        if preco and preco > 0:
            bruto[dia - inicio] = preco
            anuncios = anun
    if atual is not None:
        yield atual, bruto, anuncios


def _preco_no_dia(bruto, i: int) -> float:
    """Preço do dia `i`, ou o da véspera; 0 sem nenhum dos dois."""
    for j in range(i, max(-1, i - _FOLGA_DIAS - 1), -1):
        if bruto[j]:
            return bruto[j]
    return 0.0


def _confirmado(bruto, ini: int, pct: float) -> bool:
    """O movimento aparece também comparando com o dia vizinho de cada
    ponta: um preço solto num dia só não entra nas listas."""
    ult = len(bruto) - 1
    antes = next((bruto[j] for j in (ini - 1, ini + 1, ini - 2)
                  if 0 <= j < ult and bruto[j]), 0.0)
    if ini < ult - 1:
        depois = next((bruto[j] for j in (ult - 1, ult - 2)
                       if j > ini and bruto[j]), 0.0)
    else:
        depois = bruto[ult]
    if not antes or not depois:
        return False
    ini_p, fim_p = _preco_no_dia(bruto, ini), bruto[ult] or bruto[ult - 1]
    return all((b / a - 1) * 100 * (1 if pct > 0 else -1) >= abs(pct) * 0.5
               for a, b in ((antes, fim_p), (ini_p, depois)))


def _dia_final(conn: sqlite3.Connection) -> "int | None":
    """O último dia com coleta cheia: o dia em curso pode ter só parte."""
    linhas = conn.execute(
        "SELECT dia, COUNT(*) FROM pontos GROUP BY dia"
        " ORDER BY dia DESC LIMIT 8").fetchall()
    if not linhas:
        return None
    cheio = max(n for _d, n in linhas)
    return next((d for d, n in linhas if n >= cheio * 0.6), None)


def calcular(banco: "Path | None" = None) -> "dict | None":
    """O resumo do mercado, ou None sem dado que chegue."""
    banco = banco or _banco()
    if not banco.exists():
        return None
    from lodout.public_site import catalogo
    nomes_cat = {}
    leitura = catalogo._conectar_leitura()
    if leitura is not None:
        try:
            nomes_cat = dict(leitura.execute("SELECT nome, categoria FROM itens"))
        finally:
            leitura.close()
    conn = _ler_banco(banco)
    try:
        fim = _dia_final(conn)
        if fim is None:
            return None
        nomes = dict(conn.execute("SELECT id, nome FROM nomes"))
        n_dias = max(PERIODOS) + 1
        ult = n_dias - 1
        por_dia = [array("d") for _ in range(n_dias)]
        grupos: dict = {p: {} for p in PERIODOS}
        listas: dict = {p: [] for p in PERIODOS}
        itens = 0
        for item, bruto, anuncios in _series(conn, fim):
            hoje = _preco_no_dia(bruto, ult)
            nome = nomes.get(item)
            # Fora do catálogo não há página para abrir; adesivo a fonte
            # quase não traz.
            if (nomes_cat.get(nome) or "Adesivos") == "Adesivos":
                continue
            if hoje < PRECO_MIN or (anuncios or 0) < ANUNCIOS_MIN:
                continue
            itens += 1
            for i in range(ult):
                antes = _preco_no_dia(bruto, i)
                if antes:
                    por_dia[i].append(math.log(hoje / antes))
            for p in PERIODOS:
                antes = _preco_no_dia(bruto, ult - p)
                if not antes:
                    continue
                grupos[p].setdefault(nomes_cat[nome], array("d")).append(
                    math.log(hoje / antes))
                pct = (hoje / antes - 1) * 100
                if (abs(pct) > ESTAVEL_PCT and abs(pct) <= TETO_PCT[p]
                        and antes >= PRECO_MIN
                        and (anuncios or 0) >= ANUNCIOS_MIN_LISTA
                        and _confirmado(bruto, ult - p, pct)):
                    listas[p].append((pct, nome, hoje))
    finally:
        conn.close()
    if itens < ITENS_MIN:
        return None
    minimo = max(ITENS_MIN, itens * 0.5)
    # O índice compara SEMPRE os mesmos itens: os de hoje contra cada dia.
    bruto_idx = [(fim - ult + i, -(_media_aparada(por_dia[i])))
                 for i in range(ult) if len(por_dia[i]) >= minimo]
    if not bruto_idx:
        return None
    bruto_idx.append((fim, 0.0))
    base = bruto_idx[0][1]
    periodos = {}
    for p in PERIODOS:
        todos = [v for g in grupos[p].values() for v in g]
        if len(todos) < minimo:
            continue
        periodos[str(p)] = {
            "pct": _pct(_media_aparada(todos)),
            **_contagem(todos),
            "categorias": sorted(
                ({"nome": c, "pct": _pct(_media_aparada(g)), **_contagem(g)}
                 for c, g in grupos[p].items() if len(g) >= ITENS_MIN_CATEGORIA),
                key=lambda c: -c["pct"]),
            "altas": _melhores(listas[p], alta=True),
            "quedas": _melhores(listas[p], alta=False),
        }
    if not periodos:
        return None
    return {"versao": VERSAO, "dia": fim, "itens": itens,
            "indice": [[d, round(100 * math.exp(v - base), 2)] for d, v in bruto_idx],
            "periodos": periodos}


def _contagem(logs) -> dict:
    lim_alta = math.log(1 + ESTAVEL_PCT / 100)
    lim_queda = math.log(1 - ESTAVEL_PCT / 100)
    subiram = sum(1 for v in logs if v > lim_alta)
    cairam = sum(1 for v in logs if v < lim_queda)
    return {"n": len(logs), "subiram": subiram, "cairam": cairam,
            "estaveis": len(logs) - subiram - cairam}


def _melhores(linhas: "list[tuple]", alta: bool) -> "list[dict]":
    """Uma versão por skin, da maior para a menor."""
    vistos, out = set(), []
    for pct, nome, preco in sorted(linhas, reverse=alta):
        if (pct > 0) != alta or _base(nome) in vistos:
            continue
        vistos.add(_base(nome))
        out.append({"name": nome, "pct": round(pct, 1), "preco": round(preco, 2)})
        if len(out) >= LISTA_N:
            break
    return out


# Cor do mapa por categoria: até onde vai o tom fraco e o médio, em %.
_TONS = {1: (0.4, 1.0), 7: (1.5, 4.0), 30: (4.0, 10.0)}


def tom(pct: float, dias: int) -> str:
    """Classe de cor da categoria: "igual" ou alta/baixa em 3 forças."""
    if abs(pct) < 0.1:
        return "igual"
    fraco, medio = _TONS[dias]
    forca = 1 if abs(pct) < fraco else 2 if abs(pct) < medio else 3
    return f"{'alta' if pct > 0 else 'baixa'}-{forca}"


def grafico(indice: "list[list]", dias: int, largura: int = 640,
            altura: int = 200) -> "dict | None":
    """Pontos do gráfico e as marcas do eixo. Os rótulos saem em HTML: o SVG
    estica com a tela e o texto dentro dele esticaria junto."""
    if len(indice) < 2:
        return None
    d0, d1 = indice[0][0], indice[-1][0]
    pcts = [v / indice[0][1] * 100 - 100 for _d, v in indice]
    topo, fundo = max(pcts), min(pcts)
    folga = max((topo - fundo) * 0.08, 0.2)
    topo, fundo = topo + folga, fundo - folga

    def xy(d, v):
        return (f"{(d - d0) / (d1 - d0) * largura:.1f},"
                f"{(topo - v) / (topo - fundo) * altura:.1f}")
    pontos = [(d, xy(d, v)) for (d, _v), v in zip(indice, pcts)]
    periodo = [xy_ for d, xy_ in pontos if d >= d1 - dias]
    return {"largura": largura, "altura": altura,
            "linha": " ".join(t for _d, t in pontos),
            "periodo": " ".join(periodo),
            "area": (f"{periodo[0].split(',')[0]},{altura} " + " ".join(periodo)
                     + f" {largura},{altura}"),
            "marcas": [round(topo - (topo - fundo) * i / 3, 1) for i in range(4)],
            "dias": [d0, d0 + (d1 - d0) // 2, d1]}


def recente(dados: "dict | None", dias: int = 3) -> bool:
    return bool(dados) and time.time() / _DIA_S - dados["dia"] <= dias + 1


def resumo() -> "dict | None":
    """O último resumo gravado (cache pela data do arquivo)."""
    arq = _arquivo()
    try:
        st = arq.stat()
    except OSError:
        return None
    chave = (str(arq), st.st_mtime_ns, st.st_size)
    if _CACHE["chave"] != chave:
        dados = _paths.load_json_record(arq, None)
        _CACHE["dados"] = (dados if isinstance(dados, dict)
                           and dados.get("versao") == VERSAO else None)
        _CACHE["chave"] = chave
    return _CACHE["dados"]


def atualizar() -> bool:
    """Refaz o resumo se o histórico tem dado novo. Nunca levanta."""
    import json
    if not _LOCK.acquire(blocking=False):
        return False
    try:
        banco = _banco()
        if not banco.exists():
            return False
        conn = _ler_banco(banco)
        try:
            fim = _dia_final(conn)
        finally:
            conn.close()
        atual = resumo()
        if fim is None or (atual and atual.get("dia") == fim):
            return False
        inicio = time.monotonic()
        dados = calcular(banco)
        if not dados:
            return False
        dados["ts"] = int(time.time())
        arq = _arquivo()
        arq.parent.mkdir(parents=True, exist_ok=True)
        _paths.atomic_write_text(arq, json.dumps(dados, ensure_ascii=False))
        _logger.info("mercado: resumo do dia %s com %d itens em %.1f s",
                     fim, dados["itens"], time.monotonic() - inicio)
        return True
    except Exception:
        _logger.warning("mercado: resumo falhou", exc_info=True)
        return False
    finally:
        _LOCK.release()


if __name__ == "__main__":  # pragma: no cover - conferência na VM, só leitura
    import json
    import resource
    _t = time.monotonic()
    print("RESUMO", json.dumps(calcular(), ensure_ascii=False))
    print("segundos", round(time.monotonic() - _t, 1), "MB",
          resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)
