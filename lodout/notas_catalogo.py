"""Motor em lote de notas indexadas para todo o catálogo (~32k itens, Wave 63).

Grava `nota`, `risco`, `motivo`, `breakdown_json` e `encomenda_brl` diretamente
no `catalogo.sqlite3` (indexado por categoria e nota) em uma única passada local
na VM — zero crédito da CSMarketAPI, zero chamada à Steam, < 30 s para ~32k itens.

Fontes usadas por prioridade (sem inventar book nem volume):
  1. Itens já avaliados no `scanner_last.json` (~2.082): espelha exatamente a
     mesma nota/breakdown/risco/encomenda do scan principal.
  2. Itens presentes no `skinstrack/historico.sqlite3` (~15.700): usa a série
     diária real da Steam + encomenda real (spread) + oferta.
  3. Demais itens do catálogo (~16.800, ex.: adesivos/raros): usa as medianas
     reais de venda da Steam em 90d/30d/7d/24h vindas do CSGOTrader + status da
     caixa + nível de preço (quando container).
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from lodout import (
    _paths, cases, fonte_csgotrader, fonte_skinstrack, scan_store, signals,
    steam_api,
)
from lodout.public_site import catalogo

_logger = logging.getLogger(__name__)
_RENOVA_H = 18.0


def _arq_estado() -> Path:
    return _paths.DATA_DIR / "notas_catalogo_estado.json"


def _carregar_series_skinstrack() -> "dict[str, list[tuple]]":
    """Carrega todas as séries diárias do Skinstrack em UMA única consulta SQLite."""
    arq = fonte_skinstrack._arq_historico()
    if not arq.exists():
        return {}
    conn = fonte_skinstrack._conectar_historico()
    try:
        series: dict[str, list[tuple]] = {}
        for nome, ts, preco, encomenda, anuncios in conn.execute(
            "SELECT n.nome, p.ts, p.preco, p.encomenda, p.anuncios"
            " FROM pontos p JOIN nomes n ON n.id = p.item"
            " ORDER BY p.item, p.dia"
        ):
            series.setdefault(nome, []).append((float(ts), float(preco), encomenda, anuncios))
        return series
    finally:
        conn.close()


def _ph_de_skinstrack(pts: "list[tuple]") -> "list[dict]":
    return [
        {"time": ts, "price_median": preco, "purchases": None}
        for ts, preco, _enc, _av in pts
        if preco and preco > 0
    ]


def _ph_de_csgotrader(
    tend: "list | None",
    preco_brl: float,
    cambio: float,
    agora: float,
) -> "list[dict]":
    """Monta pontos de âncora cronológicos (90d, 30d, 7d, 24h) a partir das
    medianas reais do CSGOTrader convertidas em reais."""
    if not tend or len(tend) < 4:
        return [{"time": agora, "price_median": preco_brl, "purchases": None}]
    p24, p7, p30, p90 = tend[0], tend[1], tend[2], tend[3]
    janelas = (
        (90, p90),
        (30, p30),
        (7, p7),
        (0, p24 if p24 else (preco_brl / max(cambio, 0.1))),
    )
    ph = []
    for dias_atras, usd in janelas:
        if usd and usd > 0:
            ph.append({
                "time": agora - dias_atras * 86400.0,
                "price_median": round(float(usd) * cambio, 2),
                "purchases": None,
            })
    return ph or [{"time": agora, "price_median": preco_brl, "purchases": None}]


def _motivo_principal(breakdown: "list[dict]") -> str:
    if not breakdown:
        return ""
    ordenado = sorted(breakdown, key=lambda b: abs(float(b.get("delta") if b.get("delta") is not None else (b.get("points") or 0))), reverse=True)
    return str(ordenado[0].get("label") or "")[:160]


def _avaliar_item_catalogo(
    nome: str,
    cat: str,
    preco_brl: float,
    a_venda: int,
    pts_sk: "list[tuple] | None",
    tend_ct: "list | None",
    cambio: float,
    agora: float,
) -> "tuple[int, str, str, str, float | None]":
    encomenda_brl = None
    spread = None
    best_ask = None
    supply = int(a_venda or 0) or None
    usou_sk = bool(pts_sk and len(pts_sk) >= 2)

    if usou_sk:
        ph = _ph_de_skinstrack(pts_sk)
        ultimo = pts_sk[-1]
        if ultimo[1] and ultimo[1] > 0:
            preco_brl = float(ultimo[1])
        if ultimo[2] and float(ultimo[2]) > 0:
            encomenda_brl = round(float(ultimo[2]), 2)
            if preco_brl > 0:
                # Mesma convenção adimensional de `fonte_skinstrack.pagina_e_overview`:
                # `spread` e `best_ask` ambos em reais (`spread / best_ask * 100`).
                spread = round(max(0.0, preco_brl - encomenda_brl), 2)
                best_ask = preco_brl
        if ultimo[3] is not None and int(ultimo[3]) > 0:
            supply = int(ultimo[3])
    else:
        ph = _ph_de_csgotrader(tend_ct, preco_brl, cambio, agora)

    verdict = steam_api.fair_value_verdict(
        preco_brl,
        preco_brl,
        spread=spread,
        sell_count=supply,
        price_history=ph,
        best_ask=best_ask,
    )
    # Sem série diária do Skinstrack (~17k itens, ex.: adesivos), usa a variação
    # real de 7 dias do CSGOTrader (mediana 24h vs mediana 7d) com o mesmo limiar
    # de `signals.tendencia_7d` — sem inventar pontos intermediários.
    if (
        not usou_sk
        and verdict.get("trend_verdict") is None
        and tend_ct
        and len(tend_ct) >= 2
        and tend_ct[1]
        and float(tend_ct[1]) > 0
    ):
        p_atual = float(tend_ct[0]) if (tend_ct[0] and float(tend_ct[0]) > 0) else (
            preco_brl / max(cambio, 0.1)
        )
        p_7d = float(tend_ct[1])
        if p_atual > 0:
            pct_7d = (p_atual - p_7d) / p_7d * 100.0
            limiar = float(getattr(signals, "_TENDENCIA_LIMIAR_PCT", 3.0))
            verdict["trend_pct"] = round(pct_7d, 2)
            verdict["trend_verdict"] = (
                "rising" if pct_7d > limiar
                else ("falling" if pct_7d < -limiar else "stable")
            )
    multi = signals.multi_trend_diario(ph) if len(ph) >= 2 else None
    cs = cases.case_status(nome)
    is_cont = cases.is_container(nome)
    score, breakdown = signals.enhanced_score(
        verdict,
        None,
        supply if is_cont else None,
        multi_trend=multi,
        price_history=ph,
        case_status=cs,
        is_container=is_cont,
        volume_history=[],
        category=cat,
    )
    pr = signals.pump_risk(price_history=ph, volume_history=[], category=cat)
    risco = (pr.get("level") if isinstance(pr, dict) else None) or "low"
    motivo = _motivo_principal(breakdown)
    bd_json = json.dumps(breakdown, ensure_ascii=False, separators=(",", ":"))
    return int(score), risco, motivo, bd_json, encomenda_brl


def atualizar_notas_catalogo(
    agora: "float | None" = None,
    forcar: bool = False,
    baixar_csgotrader: bool = True,
) -> dict:
    """Recalcula e grava notas indexadas para todos os itens de `catalogo.sqlite3`."""
    if not catalogo.tem_dados():
        return {"ok": False, "motivo": "sem_catalogo"}
    agora = time.time() if agora is None else agora
    estado = _paths.load_json_record(_arq_estado(), {})
    if not forcar and agora - float(estado.get("ts") or 0) < _RENOVA_H * 3600:
        return {"ok": True, "pulado": True}

    t0 = time.perf_counter()
    cambio = float(catalogo.cambio() or 5.5)

    # 1. Espelha exatamente itens já presentes em scanner_last.json
    scan = scan_store.load_last_scan() or {}
    do_scan: dict[str, dict] = {
        r["name"]: r for r in (scan.get("results") or [])
        if isinstance(r, dict) and r.get("name") and r.get("score") is not None
    }

    # 2. Carrega em lote Skinstrack (~16k) e CSGOTrader tendências (~49k)
    series_sk = _carregar_series_skinstrack()
    tendencias_ct = fonte_csgotrader.tendencias_recentes(
        agora=agora, baixar_se_preciso=baixar_csgotrader
    )

    conn = catalogo.conectar()
    try:
        linhas = conn.execute(
            "SELECT nome, categoria, preco, a_venda FROM itens"
            " WHERE preco IS NOT NULL AND preco > 0"
        ).fetchall()
    finally:
        conn.close()

    registros: list[tuple] = []
    n_scan = n_sk = n_ct = 0

    for row in linhas:
        nome = row["nome"]
        cat = row["categoria"] or ""
        preco_usd = float(row["preco"] or 0)
        a_venda = int(row["a_venda"] or 0)
        if preco_usd <= 0:
            continue

        sc = do_scan.get(nome)
        if sc is not None:
            nota = int(sc["score"])
            pr = sc.get("pump_risk")
            risco = (pr.get("level") if isinstance(pr, dict) else str(pr or "low"))
            bd = sc.get("breakdown") or []
            motivo = _motivo_principal(bd)
            bd_json = json.dumps(bd, ensure_ascii=False, separators=(",", ":"))
            enc = sc.get("encomenda")
            enc_brl = (
                float(enc["maior"])
                if isinstance(enc, dict) and isinstance(enc.get("maior"), (int, float))
                else None
            )
            registros.append((nota, risco, motivo, bd_json, enc_brl, nome))
            n_scan += 1
            continue

        pts_sk = series_sk.get(nome)
        tend_ct = tendencias_ct.get(nome)
        preco_brl = round(preco_usd * cambio, 2)
        nota, risco, motivo, bd_json, enc_brl = _avaliar_item_catalogo(
            nome, cat, preco_brl, a_venda, pts_sk, tend_ct, cambio, agora
        )
        registros.append((nota, risco, motivo, bd_json, enc_brl, nome))
        if pts_sk and len(pts_sk) >= 2:
            n_sk += 1
        else:
            n_ct += 1

    gravados = catalogo.gravar_notas(registros, agora=agora)
    duracao = round(time.perf_counter() - t0, 1)
    resumo = {
        "ok": True,
        "ts": agora,
        "gravados": gravados,
        "do_scan": n_scan,
        "do_skinstrack": n_sk,
        "do_csgotrader": n_ct,
        "duracao_s": duracao,
    }
    try:
        _paths.atomic_write_text(_arq_estado(), json.dumps(resumo, ensure_ascii=False))
    except OSError:
        pass
    _logger.info(
        "Notas do catálogo atualizadas: %d itens (scan=%d, skinstrack=%d, csgotrader=%d) em %.1fs",
        gravados, n_scan, n_sk, n_ct, duracao,
    )
    return resumo


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    print("RESULTADO:", atualizar_notas_catalogo(forcar=True))
