"""Engine de alertas para watchlist.

Avalia regras configuradas por item e retorna alertas disparados.
Suporta:
- price_below: preco atual <= target
- price_drop_pct: preco caiu X% vs baseline (ex.: 15)
- volume_spike: volume_anomaly ratio >= X (ex.: 3.0)
- supply_drop: supply_anomaly direction == 'abaixo' com ratio >= X
- score_above: enhanced_score atual >= X (ex.: 85)

Tudo deterministico: dado mesmo input, mesmo output.
Logging em data/alerts_log.json (cap 500 entries).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from lodout import signals


def _brl(v: float) -> str:
    """R$ 1.307,33 -- o mesmo formato do site (fmt.brl); local para o
    módulo de domínio não depender do site. Auditoria 29/11: os rótulos
    saíam "R$ 1307,33" e "(45.20)", sem milhar nem moeda."""
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
from lodout._paths import (
    DATA_DIR, atomic_write_text, load_json_record,
)

_ALERTS_LOG_PATH = DATA_DIR / "alerts_log.json"
_LOG_CAP = 500


# Começo do rótulo do alerta de nota: o alerta do Discord reconhece por ele
# as chaves de nota guardadas (`alertas_favoritos`, coleta pela reserva).
ROTULO_NOTA = "Nota chegou a "


def evaluate_item(
    item: dict,
    current_price: float | None,
    volume_history: list[dict] | None = None,
    supply_history: list[dict] | None = None,
    current_score: int | None = None,
) -> list[dict]:
    """Avalia regras de um item da watchlist e retorna alertas disparados.

    Retorna lista de {rule, label, value, severity}.
    severity: 'info' | 'opportunity' | 'warning'.

    current_score: enhanced_score do item agora (0-100). Se None, regra
    score_above e' ignorada.
    """
    alerts: list[dict] = []
    rules = item.get("rules") or {}

    # 1. Preco abaixo do alvo (regra explícita em `rules` vence o `target`
    # legado de criação, para editar/ajustar o alerta sempre funcionar)
    target = rules.get("price_below") or item.get("target") or None
    if target and current_price is not None and current_price <= target:
        alerts.append({
            "rule": "price_below",
            "label": (f"Preço chegou a {_brl(current_price)} "
                      f"(alerta abaixo de {_brl(target)})"),
            "value": current_price,
            "severity": "opportunity",
        })

    # 2. Queda percentual vs baseline
    drop_pct = rules.get("price_drop_pct")
    baseline = item.get("baseline_price")
    if drop_pct and baseline and current_price is not None and baseline > 0:
        change = ((current_price - baseline) / baseline) * 100
        if change <= -abs(drop_pct):
            alerts.append({
                "rule": "price_drop_pct",
                "label": (f"Caiu {abs(change):.1f}%".replace(".", ",")
                          + f" desde que você começou a acompanhar "
                          f"(era {_brl(baseline)})"),
                "value": change,
                "severity": "opportunity",
            })

    # 3. Volume spike (anomalia acima)
    vol_factor = rules.get("volume_spike")
    if vol_factor and volume_history:
        anom = signals.volume_anomaly(volume_history, factor=float(vol_factor))
        if anom.get("is_anomaly") and anom.get("direction") == "acima":
            alerts.append({
                "rule": "volume_spike",
                "label": (f"Vendas do dia em {anom['ratio']:.1f}x o normal "
                          f"(alerta em {vol_factor}x)").replace(".", ","),
                "value": anom["ratio"],
                "severity": "info",
            })

    # 4. Queda na oferta (anomalia abaixo)
    sup_factor = rules.get("supply_drop")
    if sup_factor and supply_history:
        anom_s = signals.volume_anomaly(supply_history, factor=float(sup_factor))
        if anom_s.get("is_anomaly") and anom_s.get("direction") == "abaixo":
            alerts.append({
                "rule": "supply_drop",
                "label": (f"Anúncios à venda em {anom_s['ratio']:.2f}x o normal "
                          "(menos gente vendendo)").replace(".", ","),
                "value": anom_s["ratio"],
                "severity": "opportunity",
            })

    # 5. Nota acima do limite. Resultados históricos não são promessa de
    # retorno e não devem ser usados como texto de alerta.
    score_thr = rules.get("score_above")
    if score_thr and current_score is not None and current_score >= int(score_thr):
        alerts.append({
            "rule": "score_above",
            "label": (f"{ROTULO_NOTA}{current_score} "
                      f"(aviso a partir de {int(score_thr)})"),
            "value": current_score,
            "severity": "opportunity",
        })

    return alerts


def record_alert(name: str, alert: dict,
                 path: Path | str | None = None) -> None:
    """Persiste um alerta no log. Cap em _LOG_CAP entradas."""
    path = _ALERTS_LOG_PATH if path is None else path
    p = Path(path)
    try:
        data = load_json_record(p, [])
        if not isinstance(data, list):
            data = []
    except Exception:
        data = []
    data.append({
        "ts": time.time(),
        "name": name,
        "rule": alert.get("rule"),
        "label": alert.get("label"),
        "severity": alert.get("severity"),
        "value": alert.get("value"),
    })
    if len(data) > _LOG_CAP:
        data = data[-_LOG_CAP:]
    try:
        atomic_write_text(p, json.dumps(data, indent=2))
    except OSError as e:
        print(f"WARNING: failed to save alerts log: {e}",
              file=__import__('sys').stderr)


def load_alerts_log(path: Path | str | None = None) -> list[dict]:
    """Retorna o log de alertas (mais recente por ultimo)."""
    path = _ALERTS_LOG_PATH if path is None else path
    p = Path(path)
    data = load_json_record(p, [])
    return data if isinstance(data, list) else []


def format_rules_summary(rules: dict | None) -> str:
    """Texto curto descrevendo as regras ativas (pra coluna do table)."""
    if not rules:
        return ""
    # Linguagem de quem usa (revisão 2026-11-16): antes "vol 3x",
    # "oferta 2x", "score >=85" e o alvo arredondado sem centavos.
    def _num(v) -> str:
        return f"{float(v):g}".replace(".", ",")

    parts = []
    if rules.get("price_below"):
        reais = f"{float(rules['price_below']):,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
        parts.append(f"preço abaixo de R$ {reais}")
    if rules.get("price_drop_pct"):
        # price_drop_pct usa pontos percentuais, na escala de 0 a 100.
        parts.append(f"queda de {_num(rules['price_drop_pct'])}%")
    if rules.get("volume_spike"):
        parts.append(f"vendas {_num(rules['volume_spike'])}x o normal")
    if rules.get("supply_drop"):
        parts.append(f"anúncios {_num(rules['supply_drop'])}x abaixo do normal")
    if rules.get("score_above"):
        parts.append(f"nota a partir de {int(rules['score_above'])}")
    return ", ".join(parts)
