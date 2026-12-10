"""Expansão gratuita de notas pelo histórico local do Skinstrack (Wave 62).

O banco `/data/skinstrack/historico.sqlite3` acumula diariamente preço Steam,
maior encomenda (buy order) e quantidade à venda de ~15.700 itens a custo $0.
Este módulo seleciona uma amostra equilibrada e líquida de armas, facas, luvas
e caixas (excluindo adesivos para não poluir a vitrine principal) e calcula a
mesma nota oficial de `scan_engine.scan_item(..., fonte="skinstrack")` sem
gastar nenhum crédito da CSMarketAPI, sem fazer requisições externas e sem
inflar `item_history.json`.

Controlado por `LODOUT_EXPANSAO_SKINSTRACK` (padrão 1800, máximo 5000, 0 desliga).
"""
from __future__ import annotations

import logging
import time

from lodout import fonte_skinstrack, scan_engine, scan_store
from lodout._ambiente import ambiente
from lodout.public_site import catalogo

_logger = logging.getLogger(__name__)

LIMITE_PADRAO = 1800
_LIMITE_MAX = 5000
_DIAS_MIN = 7
_PRECO_MIN_BRL = 1.0

# Cotas proporcionais por categoria (base 1800) para garantir boa variedade de
# facas, luvas, escopetas, metralhadoras e caixas sem que uma categoria domine.
_COTAS_BASE: tuple[tuple[str, int, int], ...] = (
    # (categoria, cota_base_1800, minimo_anuncios)
    ("Rifles", 420, 10),
    ("Pistolas", 300, 10),
    ("Facas", 280, 5),
    ("SMGs", 220, 10),
    ("Escopetas", 160, 10),
    ("Luvas", 150, 5),
    ("Caixas", 130, 5),
    ("Metralhadoras", 80, 10),
)
_CATEGORIAS_PERMITIDAS = {c for c, _, _ in _COTAS_BASE}
_MIN_ANUNCIOS = {c: m for c, _, m in _COTAS_BASE}


def limite_expansao() -> int:
    try:
        n = int(ambiente("EXPANSAO_SKINSTRACK", str(LIMITE_PADRAO)))
    except (TypeError, ValueError):
        n = LIMITE_PADRAO
    return max(0, min(_LIMITE_MAX, n))


def selecionar_alvos(
    ja: "set[str]",
    limite: "int | None" = None,
    dias_min: int = _DIAS_MIN,
) -> "list[tuple[str, str]]":
    """Devolve `[(nome, categoria), ...]` equilibrado por categoria entre os
    itens líquidos do catálogo que já possuem `dias_min` dias em
    `skinstrack/historico.sqlite3` e ainda não estão em `ja`."""
    alvo_total = limite_expansao() if limite is None else max(0, min(_LIMITE_MAX, int(limite)))
    if alvo_total <= 0 or not catalogo.tem_dados():
        return []
    prontos = fonte_skinstrack.dias_por_item(dias_min)
    if not prontos:
        return []

    cambio = catalogo.cambio() or 5.5
    preco_min_usd = _PRECO_MIN_BRL / max(float(cambio), 0.1)

    conn = catalogo.conectar()
    try:
        linhas = conn.execute(
            "SELECT nome, categoria, a_venda, preco FROM itens"
            " WHERE preco IS NOT NULL AND preco >= ?"
            " ORDER BY a_venda DESC, nome ASC",
            (preco_min_usd,),
        ).fetchall()
    finally:
        conn.close()

    por_cat: dict[str, list[str]] = {}
    for nome, cat, a_venda, _preco in linhas:
        if cat not in _CATEGORIAS_PERMITIDAS:
            continue
        if nome in ja or nome not in prontos:
            continue
        if int(a_venda or 0) < _MIN_ANUNCIOS[cat]:
            continue
        por_cat.setdefault(cat, []).append(nome)

    if not por_cat:
        return []

    escala = alvo_total / float(LIMITE_PADRAO)
    escolhidos: list[tuple[str, str]] = []
    usados: set[str] = set()

    # 1a passada: preenche as cotas equilibradas por categoria
    for cat, cota_base, _ in _COTAS_BASE:
        cota = max(1, int(round(cota_base * escala)))
        for nome in por_cat.get(cat, [])[:cota]:
            escolhidos.append((nome, cat))
            usados.add(nome)
            if len(escolhidos) >= alvo_total:
                return escolhidos

    # 2a passada: completa vagas restantes pelos mais anunciados entre as sobras
    if len(escolhidos) < alvo_total:
        for nome, cat, a_venda, _preco in linhas:
            if cat not in _CATEGORIAS_PERMITIDAS or nome in ja or nome in usados:
                continue
            if nome not in prontos or int(a_venda or 0) < _MIN_ANUNCIOS[cat]:
                continue
            escolhidos.append((nome, cat))
            usados.add(nome)
            if len(escolhidos) >= alvo_total:
                break

    return escolhidos


def avaliar_expansao(
    ja: "set[str]",
    limite: "int | None" = None,
    preparar_se_preciso: bool = True,
) -> "list[dict]":
    """Avalia localmente os alvos selecionados usando o contexto em memória do
    Skinstrack + SQLite local. Zero chamada HTTP e zero escrita em item_history.json."""
    if not catalogo.tem_dados():
        _logger.warning("Expansão Skinstrack vazia: motivo=catalogo_sem_dados")
        return []
    if not fonte_skinstrack.dias_por_item(_DIAS_MIN):
        _logger.warning("Expansão Skinstrack vazia: motivo=historico_7d_vazio")
        return []

    alvos = selecionar_alvos(ja, limite=limite)
    if not alvos:
        _logger.warning("Expansão Skinstrack vazia: motivo=sem_alvos")
        return []

    # Quando o ciclo principal cai na reserva CSGOTrader (~269 itens),
    # `_CONTEXTO["itens"]` fica não-vazio porém restrito ao núcleo do scan.
    # Recarrega o snapshot completo local do Skinstrack (~16k itens, zero HTTP)
    # e restaura o contexto anterior ao final.
    ctx_anterior = None
    if preparar_se_preciso and len(fonte_skinstrack._CONTEXTO.get("itens") or {}) < 1000:
        ctx_anterior = dict(fonte_skinstrack._CONTEXTO) if fonte_skinstrack._CONTEXTO else None
        ultimo = fonte_skinstrack.carregar_ultimo()
        ultimo_ts = ultimo.get("ts") if isinstance(ultimo, dict) else None
        agora = time.time()
        if isinstance(ultimo_ts, (int, float)) and not isinstance(ultimo_ts, bool):
            idade_h = max(0.0, agora - float(ultimo_ts)) / 3600
            if idade_h > fonte_skinstrack._VALIDADE_H:
                _logger.warning(
                    "Expansão Skinstrack vazia: motivo=contexto_stale "
                    "ultimo_ts=%.3f idade_h=%.1f",
                    float(ultimo_ts), idade_h,
                )
                return []
        ctx = fonte_skinstrack.preparar(baixar_se_preciso=False)
        if not ctx or not ctx.get("itens"):
            if ctx_anterior is not None:
                fonte_skinstrack._CONTEXTO.clear()
                fonte_skinstrack._CONTEXTO.update(ctx_anterior)
            _logger.warning(
                "Expansão Skinstrack vazia: motivo=contexto_indisponivel")
            return []

    t0 = time.perf_counter()
    resultados: list[dict] = []
    try:
        for nome, cat in alvos:
            try:
                r = scan_engine.scan_item(
                    nome,
                    category=cat,
                    fonte="skinstrack",
                    persistir_historico=False,
                )
            except Exception:
                continue
            if not r:
                continue
            r["expansao_skinstrack"] = True
            resultados.append(r)
    finally:
        if ctx_anterior is not None:
            fonte_skinstrack._CONTEXTO.clear()
            fonte_skinstrack._CONTEXTO.update(ctx_anterior)

    if resultados:
        _completar_icones_catalogo(resultados)
    else:
        _logger.warning("Expansão Skinstrack vazia: motivo=sem_resultados")
    _logger.info(
        "Expansão Skinstrack: %d/%d itens avaliados localmente em %.1fs",
        len(resultados), len(alvos), time.perf_counter() - t0,
    )
    return resultados


def _completar_icones_catalogo(itens: "list[dict]") -> None:
    """Completa icon/raridade a partir do catalogo.sqlite3 em uma única leitura."""
    from lodout.public_site import raridade
    faltando = [r for r in itens if not r.get("icon") or not r.get("rarity_id")]
    if not faltando or not catalogo.tem_dados():
        return
    conn = catalogo.conectar()
    try:
        nomes = [r["name"] for r in faltando if r.get("name")]
        mapa: dict[str, tuple] = {}
        for i in range(0, len(nomes), 500):
            fatia = nomes[i:i + 500]
            ph = ",".join("?" for _ in fatia)
            for nm, ic, rar in conn.execute(
                f"SELECT nome, icon, raridade FROM itens WHERE nome IN ({ph})",
                fatia,
            ):
                mapa[nm] = (ic, rar)
    finally:
        conn.close()

    cor_por_rar = {v: k for k, v in raridade._COR_PARA_RARIDADE.items()} if hasattr(raridade, "_COR_PARA_RARIDADE") else {}
    for r in faltando:
        info = mapa.get(r.get("name") or "")
        if not info:
            continue
        ic, rar = info
        if ic and not r.get("icon"):
            r["icon"] = ic
        if rar and not r.get("rarity_id"):
            r["rarity_id"] = rar
            if rar in cor_por_rar and not r.get("name_color"):
                r["name_color"] = cor_por_rar[rar]


def enriquecer_scan_atual(limite: "int | None" = None) -> dict:
    """Enriquece o `last_scan.json` já salvo com a expansão Skinstrack sem
    precisar reiniciar o worker. Preserva integralmente os itens principais."""
    scan = scan_store.load_last_scan()
    if not scan or not scan.get("results"):
        return {"ok": False, "motivo": "sem_scan"}
    base = [r for r in scan["results"] if not r.get("expansao_skinstrack")]
    ja = {r["name"] for r in base if r.get("name")}
    extras = avaliar_expansao(ja, limite=limite)
    if not extras:
        return {"ok": False, "motivo": "sem_extras", "base": len(base)}
    combinados = base + extras
    scan_store.save_last_scan(
        scan.get("category") or "Todas as categorias",
        combinados,
    )
    return {
        "ok": True,
        "base": len(base),
        "extras": len(extras),
        "total": len(combinados),
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    res = enriquecer_scan_atual()
    print("RESULTADO:", res)
