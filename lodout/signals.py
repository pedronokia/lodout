"""Sinais honestos sobre itens -- tendencia factual, liquidez, oferta.

Nada de 'vai valorizar', 'previsao', 'vencedor'. So' dados descritivos
que ajudam a decidir. A decisao e' sempre do usuario.
"""
from __future__ import annotations

import json
import sys
import threading
import time
from datetime import date
from pathlib import Path

from lodout._paths import (
    DATA_DIR, atomic_write_text, load_json_record,
)

# Runtime settings (loaded from data/settings.json, fallback to defaults)
def _load_settings():
    import json
    from pathlib import Path
    path = DATA_DIR / "settings.json"
    defaults = {
        "signals": {
            "vintage_bonus_enabled": False,
            "vintage_age_years": 8,
            "vintage_bonus_points": 2,
            "pump_penalty_enabled": True,
            "pump_high_penalty": -5,
            "pump_medium_penalty": -2,
            "drawdown_at_high_enabled": True,
            "rel_ath_peso_caixas": 1.0,
            "price_level_enabled": True,
            "mediana_peso": 0.0,
            "mediana_bonus_caixas": 1.0,
            "momentum_sign": -1,
            "multi_period_sign": -1,
            "multi_period_em_skins": False,
            "reversal_in_containers": False
        },
        "scan_engine": {
            "csmarket_supply_ratio_threshold": 10.0
        }
    }
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        # Merge with defaults
        for k, v in defaults.items():
            if k not in data:
                data[k] = v
            elif isinstance(v, dict):
                for kk, vv in v.items():
                    if kk not in data[k]:
                        data[k][kk] = vv
        return data
    except (OSError, ValueError):
        return defaults

_SETTINGS = _load_settings()

def reload_settings():
    """Recarrega settings.json (útil para testes)."""
    global _SETTINGS, _VINTAGE_BONUS_ENABLED, _VINTAGE_AGE_YEARS, _VINTAGE_BONUS
    global _PUMP_PENALTY_ENABLED, _PUMP_HIGH_PENALTY, _PUMP_MEDIUM_PENALTY
    global _DRAWDOWN_AT_HIGH_ENABLED, _REL_ATH_PESO_CAIXAS, _PRICE_LEVEL_ENABLED
    global _MEDIANA_PESO, _MEDIANA_BONUS_CAIXAS, _MOMENTUM_SIGN, _MULTI_PERIOD_SIGN
    global _MULTI_PERIOD_EM_SKINS, _REVERSAL_IN_CONTAINERS
    _SETTINGS = _load_settings()
    s = _SETTINGS["signals"]
    _VINTAGE_BONUS_ENABLED = s.get("vintage_bonus_enabled", False)
    _VINTAGE_AGE_YEARS = s.get("vintage_age_years", 8)
    _VINTAGE_BONUS = s.get("vintage_bonus_points", 2)
    _PUMP_PENALTY_ENABLED = s.get("pump_penalty_enabled", True)
    _PUMP_HIGH_PENALTY = s.get("pump_high_penalty", -5)
    _PUMP_MEDIUM_PENALTY = s.get("pump_medium_penalty", -2)
    _DRAWDOWN_AT_HIGH_ENABLED = s.get("drawdown_at_high_enabled", True)
    _REL_ATH_PESO_CAIXAS = s.get("rel_ath_peso_caixas", 1.0)
    _PRICE_LEVEL_ENABLED = s.get("price_level_enabled", True)
    _MEDIANA_PESO = s.get("mediana_peso", 0.0)
    _MEDIANA_BONUS_CAIXAS = s.get("mediana_bonus_caixas", 1.0)
    _MOMENTUM_SIGN = s.get("momentum_sign", -1)
    _MULTI_PERIOD_SIGN = s.get("multi_period_sign", -1)
    _MULTI_PERIOD_EM_SKINS = s.get("multi_period_em_skins", False)
    _REVERSAL_IN_CONTAINERS = s.get("reversal_in_containers", False)

# Runtime-overridable flags (prefer SETTINGS over constants)
_sig = _SETTINGS["signals"]
_VINTAGE_BONUS_ENABLED = _sig.get("vintage_bonus_enabled", False)
_VINTAGE_AGE_YEARS = _sig.get("vintage_age_years", 8)
_VINTAGE_BONUS = _sig.get("vintage_bonus_points", 2)
_PUMP_PENALTY_ENABLED = _sig.get("pump_penalty_enabled", True)
_PUMP_HIGH_PENALTY = _sig.get("pump_high_penalty", -5)
_PUMP_MEDIUM_PENALTY = _sig.get("pump_medium_penalty", -2)
_DRAWDOWN_AT_HIGH_ENABLED = _sig.get("drawdown_at_high_enabled", True)
_REL_ATH_PESO_CAIXAS = _sig.get("rel_ath_peso_caixas", 1.0)
_PRICE_LEVEL_ENABLED = _sig.get("price_level_enabled", True)
_MEDIANA_PESO = _sig.get("mediana_peso", 0.0)
_MEDIANA_BONUS_CAIXAS = _sig.get("mediana_bonus_caixas", 1.0)
_MOMENTUM_SIGN = _sig.get("momentum_sign", -1)
_MULTI_PERIOD_SIGN = _sig.get("multi_period_sign", -1)
_MULTI_PERIOD_EM_SKINS = _sig.get("multi_period_em_skins", False)
_REVERSAL_IN_CONTAINERS = _sig.get("reversal_in_containers", False)

# Backwards-compat constants (used in comments/experiments)
# These are now read from SETTINGS at runtime
# _VINTAGE_BONUS_ENABLED = False
# _VINTAGE_AGE_YEARS = 8
# _VINTAGE_BONUS = 2
# etc.

# EXPERIMENT 2026-06-08: vintage bonus — V4 APROVADO (Spearman criterion).
# Trajetoria:
# - V1 (+3 universal): reprovado — piorou skins (-0.0033 Pe), inflou b85+.
# - V2 (+3 containers-only): reprovado — Pe +0.0016 capsulas (falha);
#   bucket 85+ avg cai -4pp caixas, -2pp capsulas.
# - V3 aditivo (+1 containers-only): reprovado — Pe +0.0006 capsulas.
# - V3 multiplicativo (×1.05 containers-only): reprovado — Pe capsulas +0.0014.
# - V5 (+3 cont, age>=8, score>=60): inferior a V4 — Sp CAPSULAS +0.0010.
# - V6 (×1.03 mult, age>=10): borderline, pior que V4.
# V4 (+2 aditivo, containers-only, age >= 8): APROVADO por criterio Spearman
# (metrica default desde 2026-06-08, S-shaped em capsulas).
#   CAIXAS Sp +0.0057 / Pe +0.0046 — b85+ 200->233, avg +1.8pp, hit +2.7pp
#   CAPSULAS Sp +0.0031 / Pe +0.0011 — b85+ estavel (avg -0.6pp tolerado)
#   AUTOGRAPHS: sem efeito (todos pos-2021, age < 8)
#   SKINS: sem efeito (containers-only filter)
# 2/2 universos containers passam Sp >= 0.002. Bucket 85+ avg dentro
# tolerancia (cai < 2pp em qualquer universo).
# Detalhes: memory/vintage-v4-aprovado.md
#
# 2026-07-29: V4 DESLIGADO. A aprovacao acima media lookahead.
# `enhanced_score` calculava a idade como `date.today().year - year`, sem
# olhar o instante simulado -- entao TODA amostra de uma caixa de 2013
# recebia o bonus, inclusive as de 2013, quando ela tinha 0 anos. O fator
# virava uma constante por item, e o IC dele media "caixas lancadas ha'
# muito tempo se sairam bem", sabendo de antemao quais eram.
# Com `now_ts` passado pelo backtest (idade real no momento da amostra),
# medido em 41 caixas com serie diaria completa:
#   90d  -> Spearman -0.0002, Pearson -0.0031
#   365d -> Spearman -0.0080, Pearson -0.0067
# Nenhum passa o criterio de Sp >= +0.002; em 365d atrapalha claramente.
# Bate com o estudo de coortes descrito em AGENTS.md: dentro das
# aposentadas, Spearman(idade, retorno) = -0.762. Premiar idade e' premiar
# a ponta que DECAI -- o ganho esta' na aposentadoria recente, nao na
# antiguidade.
# RESSALVA: reavaliado so' em CAIXAS. A aprovacao do v4 exigia 2/2
# universos (caixas + capsulas) e nao ha' serie de capsula em cache pra
# refazer o teste. Como o vies era estrutural e atingia todo universo
# igualmente, o +0.0031 das capsulas tambem esta' sob suspeita.

# EXPERIMENT 2026-06-08: pump_risk penalty — V3 APROVADO.
# V1 (rally +30%/14d, penalty -10): reprovado — CAPSULAS -0.0044, Clutch
#   nao pego (criterio estrito demais).
# V2 (rally +20%/30d, peso 2 at_ath, exclusao valve_events, -10):
#   CAIXAS -0.0037 Sp (regressao), CAPSULAS +0.0037, SKINS +0.0081.
#   2/3 mas CAIXAS regrediu, Clutch ainda 27/206 no 85+ — zero melhora UX.
# V3B (-10 high + -3 medium): pior em CAIXAS (Sp -0.0051), b85+ avg cai.
# V3 (-5 high only) APROVADO:
#   CAIXAS Sp -0.0012 (negligivel), Pe +0.0018
#   CAPSULAS Sp +0.0039 / Pe +0.0020
#   AUTOGRAPHS Sp +0.0109 / Pe +0.0087
#   SKINS Sp +0.0033 / Pe +0.0022
# 3/4 universos melhoram em Sp E Pe. Bucket 85+ intacto (dN=0 em todos —
# items at_ath estao em buckets baixos, nao 85+). Mantém Clutch UX-limitada
# mas melhora correlacao consistente.
# Funcao pump_risk() ja era publica para coluna Risco no Scanner.
# Detalhes: memory/pump-risk-v3-aprovado.md
_PUMP_PENALTY_ENABLED = True
_PUMP_HIGH_PENALTY = -5
_PUMP_MEDIUM_PENALTY = -2

_DEFAULT_PATH = DATA_DIR / "item_history.json"
_VOLUME_PATH = DATA_DIR / "volume_history.json"
_SUPPLY_PATH = DATA_DIR / "supply_history.json"

# _DISCONTINUED_NAMES removida em 2026-07-29. Era uma lista escrita a mao,
# paralela ao catalogo de cases.py, e estava majoritariamente errada:
# 11 das 25 entradas nao casavam com caixa nenhuma ("Operation Phoenix
# Case" em vez de "...Weapon Case", "Operation Falchion Case" em vez de
# "Falchion Case", etc.), e 22 das 36 caixas descontinuadas reais passavam
# despercebidas -- 61% de falha, em silencio.
# A fonte da verdade agora e' cases.case_status(), cujos nomes foram
# verificados um a um contra a listing page da Steam.

# EXPERIMENT 2026-07-30: nivel de preco absoluto.
# Medido em 84 itens / 7541 amostras / 365d, cross-sectional por data
# (evidência histórica resumida em AGENTS.md): IC do preço absoluto =
# -0.2635 no geral, -0.3036 em
# caixas, -0.0415 em skins. Negativo em 80% das janelas de 90d.
# Mediana do retorno 365d por faixa: R$0-1 +73.0%, R$1-5 +41.1%,
# R$5-20 +44.0%, R$20-100 +27.4%, R$100-500 +18.7%, R$500+ +8.7%.
# O score nunca viu preco absoluto -- foi o que produziu o anti-padrao do
# Clutch Case (memory/clutch-case-falling-knife).
# Faixas em escala log, que e' onde o efeito e' ~linear.
# APROVADO em 2026-07-30, CONTAINERS-ONLY. Medido ON x OFF, 153 itens:
#   CAIXAS  90d  Sp +0.0052 / Pe +0.0087   passa
#   CAIXAS 365d  Sp +0.0222 / Pe +0.0160   passa (o maior delta ja' medido)
#   SKINS   90d  Sp -0.0130               REPROVA
#   SKINS  365d  Sp +0.0007               abaixo do criterio
# 2/2 nos universos de container, igual ao criterio do vintage v4. Em
# skins o fator ATRAPALHA, o que bate com o IC (-0.30 caixas x -0.04
# skins) -- dai' o filtro `is_container`, mesmo padrao do vintage.
# (default vem de settings.json)

# 2026-10-17: momentum e multi_period com o SINAL DE REVERSAO A MEDIA.
# O backtest de 2026-07-28 (ver evidência histórica em AGENTS.md) mediu
# IC negativo nos dois em
# TODOS os horizontes de 7d a 365d (momentum -0.327 em 7d, -0.190 em 90d),
# estavel nas duas metades cronologicas -- e invertendo-os o IC do score
# ia de +0.051 a +0.207. A mudanca ficou registrada e nunca foi aplicada:
# o score seguia premiando "acima da media" e "todos os periodos subindo",
# exatamente o que o dado diz que reverte. +1 = pro-tendencia (antigo),
# -1 = reversão. Medição ON x OFF: ver evidência histórica em AGENTS.md.
#
# SKINS-ONLY. Re-medido em 2026-10-17 (373 series, ~50-58 mil amostras por
# horizonte, IC transversal):
#   SKINS   7d IC 0.055 -> 0.301 | 90d 0.035 -> 0.160 | 365d 0.001 -> 0.052
#   CAIXAS  7d IC 0.036 -> 0.150 | 90d 0.024 -> 0.070 | 365d 0.065 -> 0.064
# Em caixas a 365d o Spearman cai 0.068 e a mediana do quintil superior vai
# de +66.8% a +59.9% -- e 365d em caixa e' justamente a tese de
# aposentadoria (4c), a unica que vence a taxa. Mesmo padrao das "duas
# familias" do 4b: reversao no curto, estrutural no longo em container.
# (defaults v?m de settings.json)
# Bonus de drawdown "no topo + subindo" (+5). Contradiz a distancia do topo
# medida em 4d (IC -0.20), mas desligar NAO passou no criterio (2026-10-17):
# dSp +0.007 / +0.0002 / -0.003 em 7d/90d/365d. Negative finding: fica.
# (default vem de settings.json)

# "Maior preço recente" (drawdown) pela série DIÁRIA ponderada por volume,
# como o rel_ath (`_REL_ATH_DIARIO`). Achado de 08/12, aprovado pelo
# usuário: o topo dos 90 dias saía de um ponto HORÁRIO com 1-3 compras
# (Desert Eagle Heat Treated FT: R$ 77,63 com 3 compras num item de ~R$ 10,
# "92% abaixo"; PP-Bizon Osiris FN: R$ 203,49 com 1 compra num de ~R$ 24).
# Medido nos 282 itens ao vivo: 24 mudam 5 pontos, 1 do Top 20. Correção
# de dado, não de peso; a queda real das caixas (Fracture R$ 4,20 -> 1,74
# em volume alto) segue "funda" igual.
_DRAWDOWN_DIARIO = True

# Pesos de dois fatores SÓ em caixas/cápsulas (18/11, proposta aprovada
# pelo usuário para MEDIR, não para aplicar): o backtest diário com medição
# por fator mostrou, nas duas metades dos itens, que o bônus de "abaixo do
# típico" (mediana+) anda junto com retorno PIOR em caixas a 1 ano
# (-11/-10 pp) e que "longe do maior preço já registrado" (rel_ath) anda
# junto com retorno muito melhor (+39/+54 pp a 1 ano, +6 a 90 d). 1.0 =
# nota de hoje. O backtest diário mede a variante (0.5 e 2.0) contra a
# atual; só muda aqui depois de o usuário ver o antes e o depois.
# (defaults v?m de settings.json)

# Fator "mediana" ("Preço X% abaixo/acima do típico", até ±35) DESLIGADO
# em 2026-11-22, com o ok do usuário. Backtest diário (/api/health ->
# backtest -> horizontes -> fatores), grupo de CONFIRMAÇÃO, mediana do
# preço 1 ano depois, com o fator x sem: skins "abaixo do típico" -2,9 pp
# e "acima" +1,9 pp; caixas -8,7 pp e +8,4 pp -- o sinal ao contrário nos
# dois grupos, e igual na calibração. Estava em 100% das notas 85-100 do
# backtest. 0.0 = fora da nota (para revisitar, um teste pode ligar com
# 1.0 e medir de novo no backtest).
# "Subindo/Caindo em todos os períodos" (multi_period) só em caixas e
# cápsulas desde 2026-11-22 (ok do usuário). Em skins a aposta de reversão
# (+10 caindo / -10 subindo) errou o sentido na confirmação a 1 ano
# (-4,9 pp e +3,4 pp); em caixas (+10 subindo / -10 caindo) acertou
# (+14,4 pp e -6,0 pp).
# (default vem de settings.json)

# relative_to_ath (fator rel_ath + flag de ATH do pump_risk) com o topo da
# série DIÁRIA ponderada por volume em vez do ponto bruto.
# Medido ON x OFF em 2026-10-17 (373 series): dSp 0.0000 em 7d/90d/365d,
# caixas e skins. Neutro no backtest porque os pontos HORARIOS -- onde mora
# o outlier (Redline FT: 1 compra a R$ 1.403 num item de ~R$ 220) -- so'
# existem nos ultimos ~28 dias de cada serie, que o backtest quase nao
# amostra. Mas e' justamente o trecho que a nota AO VIVO usa. Ligado como
# correcao de dado, nao como melhoria de modelo.
_REL_ATH_DIARIO = True
_PRICE_LEVEL_BANDS = (
    (5.0, 4, "abaixo de R$ 5"),
    (50.0, 2, "entre R$ 5 e 50"),
    (200.0, 0, "entre R$ 50 e 200"),
    (float("inf"), -4, "acima de R$ 200"),
)


def price_level_band(price: "float | None") -> "tuple[int, str] | None":
    """(delta, rotulo) da faixa de preco. None se nao ha' preco.

    Publica pra a UI poder mostrar a faixa mesmo com o fator desligado --
    mesmo padrao do `pump_risk`, que virou coluna antes de virar score.
    """
    if price is None or price <= 0:
        return None
    for teto, delta, rotulo in _PRICE_LEVEL_BANDS:
        if price < teto:
            return delta, rotulo
    return None


_MIN_VOLUME_LIQUID = 50


def record_item_price(name: str, price: float,
                      path: Path | str | None = None) -> None:
    """Registra um snapshot de preco pro item. Cap em 100 entradas."""
    path = _DEFAULT_PATH if path is None else path
    p = Path(path)
    data = load_json_record(p, {})
    if not isinstance(data, dict):
        data = {}
    entry = data.setdefault(name, [])
    entry.append({"ts": time.time(), "price": price})
    if len(entry) > 100:
        entry[:] = entry[-100:]
    try:
        atomic_write_text(p, json.dumps(data))
    except OSError as e:
        print(f"WARNING: failed to save item history: {e}", file=sys.stderr)


# Cache do arquivo de histórico inteiro, pela identidade do arquivo
# (caminho, mtime, tamanho). Medido em produção com Server-Timing
# (2026-11-14): a home lia e decodificava o arquivo TODO uma vez por item
# da página -- 12 vezes por visita, 1,2-1,6 s. O arquivo só muda quando a
# coleta grava, então entre gravações a leitura sai da memória.
_CACHE_HISTORICO: dict = {"chave": None, "dados": {}}


def _historico_todo(path: "Path | str | None" = None) -> dict:
    p = Path(path) if path is not None else _DEFAULT_PATH
    try:
        st = p.stat()
    except OSError:
        return {}
    chave = (str(p), st.st_mtime_ns, st.st_size)
    if _CACHE_HISTORICO["chave"] != chave:
        data = load_json_record(p, {})
        _CACHE_HISTORICO["dados"] = data if isinstance(data, dict) else {}
        _CACHE_HISTORICO["chave"] = chave
    return _CACHE_HISTORICO["dados"]


def load_item_history(name: str,
                      path: "Path | str | None" = None) -> list[dict]:
    """Retorna a serie [{ts, price}] do item. Somente leitura: a lista
    vem do cache compartilhado -- copie antes de modificar."""
    return _historico_todo(path).get(name, [])


_CACHE_METRICAS: "dict[str, tuple[tuple | None, dict]]" = {}
_CACHE_METRICAS_LOCK = threading.Lock()


def limpar_cache_metricas() -> None:
    """Limpa o cache em memória de volume/oferta (usado em gravações/testes)."""
    with _CACHE_METRICAS_LOCK:
        _CACHE_METRICAS.clear()


def _record_metric(name: str, value: float, path: Path) -> None:
    """Registra um snapshot de metrica (volume/supply). Cap em 200 entradas."""
    data = load_json_record(path, {})
    if not isinstance(data, dict):
        data = {}
    entry = data.setdefault(name, [])
    entry.append({"ts": time.time(), "value": value})
    if len(entry) > 200:
        entry[:] = entry[-200:]
    try:
        atomic_write_text(path, json.dumps(data))
    except OSError as e:
        print(f"WARNING: failed to save metric: {e}", file=sys.stderr)
    else:
        limpar_cache_metricas()


def _load_metric_history(name: str, path: Path) -> list[dict]:
    """Retorna a serie [{ts, value}] de uma metrica."""
    p = Path(path)
    try:
        st = p.stat()
    except OSError:
        return []
    chave_arquivo = str(p)
    sig = (st.st_dev, st.st_ino, st.st_mtime_ns, st.st_size)
    with _CACHE_METRICAS_LOCK:
        atual = _CACHE_METRICAS.get(chave_arquivo)
        if atual is not None and atual[0] == sig:
            dados = atual[1]
            return list(dados.get(name, []))
    data = load_json_record(p, {})
    dados = data if isinstance(data, dict) else {}
    with _CACHE_METRICAS_LOCK:
        _CACHE_METRICAS[chave_arquivo] = (sig, dados)
    return list(dados.get(name, []))


def record_item_volume(name: str, volume: int) -> None:
    """Registra snapshot do volume 24h do item."""
    _record_metric(name, float(volume), _VOLUME_PATH)


def load_item_volume(name: str) -> list[dict]:
    """Retorna historico de volume [{ts, value}]."""
    return _load_metric_history(name, _VOLUME_PATH)


def record_item_supply(name: str, supply: int) -> None:
    """Registra snapshot da oferta (cSellOrders) do item."""
    _record_metric(name, float(supply), _SUPPLY_PATH)


def load_item_supply(name: str) -> list[dict]:
    """Retorna historico de oferta [{ts, value}]."""
    return _load_metric_history(name, _SUPPLY_PATH)


def record_item_snapshot(name: str, *, price: float | None = None,
                         volume: int | None = None,
                         supply: int | None = None) -> None:
    """Grava pre?o/volume/oferta de um item com um ?nico ciclo load/save por store.

    Evita 3 ciclos load+save por item no scan (hot path).
    """
    ts = time.time()
    updates = []
    if price is not None:
        updates.append(("prices", float(price), _DEFAULT_PATH))
    if volume is not None:
        updates.append(("volumes", int(volume), _VOLUME_PATH))
    if supply is not None:
        updates.append(("supplies", int(supply), _SUPPLY_PATH))
    for key, value, path in updates:
        data = load_json_record(path, {})
        if not isinstance(data, dict):
            data = {}
        entry = data.setdefault(name, [])
        if entry and (ts - entry[-1]["ts"]) < 3600:
            entry[-1]["price" if key == "prices" else "value"] = value
            entry[-1]["ts"] = ts
        else:
            entry.append({"ts": ts, "price" if key == "prices" else "value": value})
            if len(entry) > 200:
                data[name] = entry[-200:]
        atomic_write_text(path, json.dumps(data))


# Régua de liquidez do replay (plans/experimento-liquidez-fila.md).
# None = comportamento atual (V0), sem nenhuma mudança. Só o replay define uma
# função (fator, pontos, volume_24h, media_volume) para testar variantes de
# spread/book. Não é configuração de produção nem muda peso nenhum.
# LODOUT_REGUA_LIQUIDEZ=v0|v1|v2|v3|v4 seleciona a variante ativa.
_REGUA_LIQUIDEZ = None


def _regua_liquidez_v0(fator: str, pontos: float, volume_24h: "float | None",
                       media_volume: "float | None") -> float:
    """V0: comportamento atual - sempre aplica os pontos."""
    return pontos


def _regua_liquidez_v1(fator: str, pontos: float, volume_24h: "float | None",
                       media_volume: "float | None") -> float:
    """V1: só aplica se volume_24h >= 5 (corta itens com pouquíssima negociação)."""
    return pontos if (volume_24h or 0) >= 5 else 0.0


def _regua_liquidez_v2(fator: str, pontos: float, volume_24h: "float | None",
                       media_volume: "float | None") -> float:
    """V2: só aplica se volume_24h >= 1 (zera o caso "nenhuma venda")."""
    return pontos if (volume_24h or 0) >= 1 else 0.0


def _regua_liquidez_v3(fator: str, pontos: float, volume_24h: "float | None",
                       media_volume: "float | None") -> float:
    """V3: escala linear com volume_24h/10 (fila com poucas vendas pesa menos)."""
    return pontos * min(1.0, (volume_24h or 0) / 10.0)


def _regua_liquidez_v4(fator: str, pontos: float, volume_24h: "float | None",
                       media_volume: "float | None") -> float:
    """V4: como V2, mas usa média diária (menos sensível a dia atípico)."""
    return pontos if (media_volume or 0) >= 1 else 0.0


# Mapeamento de variantes disponíveis
_REGUAS_DISPONIVEIS = {
    "v0": _regua_liquidez_v0,
    "v1": _regua_liquidez_v1,
    "v2": _regua_liquidez_v2,
    "v3": _regua_liquidez_v3,
    "v4": _regua_liquidez_v4,
}

# Régua ativa (None = V0 comportamento atual). Pode ser definida via
# LODOUT_REGUA_LIQUIDEZ=v0|v1|v2|v3|v4 em produção/testes.
_REGUA_LIQUIDEZ = None


def _inicializar_regua_liquidez() -> None:
    """Lê LODOUT_REGUA_LIQUIDEZ e define _REGUA_LIQUIDEZ."""
    global _REGUA_LIQUIDEZ
    from lodout._ambiente import ambiente
    valor = ambiente("REGUA_LIQUIDEZ", "").strip().lower()
    if valor in _REGUAS_DISPONIVEIS:
        _REGUA_LIQUIDEZ = _REGUAS_DISPONIVEIS[valor]
    elif valor:
        # Valor inválido: loga e mantém V0
        import logging
        logging.getLogger(__name__).warning(
            "LODOUT_REGUA_LIQUIDEZ='%s' inválido. Válidos: %s. Usando V0.",
            valor, ", ".join(_REGUAS_DISPONIVEIS.keys())
        )


# Inicializa na importação do módulo
_inicializar_regua_liquidez()


def _regua_liquidez(fator: str, pontos: float, volume_24h: "float | None",
                    media_volume: "float | None") -> float:
    """Aplica a régua de liquidez ativa (V0-V4)."""
    if _REGUA_LIQUIDEZ is None:
        return pontos
    return _REGUA_LIQUIDEZ(fator, pontos, volume_24h, media_volume)


def _media_volume_diaria(price_history: "list[dict] | None") -> "float | None":
    """Média de vendas/dia no histórico do item (para a régua V4 do replay).
    No CSMarketAPI, `purchases` é o volume de vendas do dia."""
    if not price_history:
        return None
    volumes = [p.get("purchases") for p in price_history
               if isinstance(p.get("purchases"), (int, float))]
    if not volumes:
        return None
    return sum(volumes) / len(volumes)


def supply_demand_ratio(volume: int | None, supply: int | None) -> dict:
    """Razao oferta/demanda. Quanto maior, mais demanda por anuncio."""
    if volume is None or supply is None or supply == 0:
        return {"ratio": 0, "label": "N/D"}
    ratio = volume / supply
    label = f"{ratio:.2f}" if ratio < 10 else f"{ratio:.1f}"
    return {"ratio": round(ratio, 4), "label": label}


def liquidity_depth(supply: int | None, volume_history: list[dict],
                    window: int = 7) -> dict:
    """Profundidade de liquidez: dias de listagens pela frente no ritmo atual.

    depth_days = supply / media do volume 24h nos ultimos `window` snapshots.
    Cada snapshot de volume_history JA e' um volume 24h da Steam (nao um
    incremento por poll), entao a media aproxima o volume diario mesmo com
    scans irregulares.

    Sinal factual -- descreve quanto tempo o estoque atual levaria pra
    esvaziar no ritmo de negociacao recente, nao preve quando isso vai
    acontecer.

    Retorna {days, avg_volume, supply, band, label} ou {} se supply ou
    historico de volume insuficientes.
    band: muito_liquido (<1d), liquido (<7d), moderado (<30d), fino (<90d),
    iliquido (>=90d).
    """
    if supply is None or supply <= 0 or not volume_history:
        return {}
    values = [e["value"] for e in volume_history[-window:]
              if isinstance(e, dict) and e.get("value")]
    if not values:
        return {}
    avg_volume = sum(values) / len(values)
    if avg_volume <= 0:
        return {}
    days = supply / avg_volume
    if days < 1:
        band = "muito_liquido"
    elif days < 7:
        band = "liquido"
    elif days < 30:
        band = "moderado"
    elif days < 90:
        band = "fino"
    else:
        band = "iliquido"
    days_str = f"{days:.1f}" if days < 10 else f"{days:.0f}"
    return {
        "days": round(days, 1),
        "avg_volume": round(avg_volume, 1),
        "supply": supply,
        "band": band,
        "label": f"~{days_str}d de listagens no ritmo atual "
                 f"({avg_volume:.0f}/dia)",
    }


def volume_anomaly(history: list[dict], factor: float = 2.0) -> dict:
    """Detecta se o ultimo volume esta anormal vs a media movel.

    Retorna {is_anomaly, ratio, current, avg, direction, label}.
    """
    if len(history) < 4:
        return {"is_anomaly": False, "ratio": 1.0}
    values = [e["value"] for e in history]
    current = values[-1]
    avg = sum(values[:-1]) / (len(values) - 1)
    if avg == 0:
        return {"is_anomaly": False, "ratio": 1.0}
    ratio = current / avg
    is_anom = ratio >= factor or ratio <= (1 / factor)
    direction = "acima" if ratio >= factor else ("abaixo" if ratio <= (1 / factor) else "normal")
    return {
        "is_anomaly": is_anom,
        "ratio": round(ratio, 2),
        "current": int(current),
        "avg": round(avg, 1),
        "direction": direction,
        "label": f"Volume {direction} da média: {ratio:.1f}x" if is_anom else "",
    }


def multi_trend(price_history: list[dict], periods: list[int] | None = None) -> dict:
    """Calcula variacao percentual em multiplos periodos a partir do price_history SSR.

    Para cada periodo, busca o entry mais antigo dentro da janela desejada
    (prioriza entries com time <= cutoff). Se nao houver entry antigo o
    suficiente, usa o mais proximo do cutoff. Descartado se o entry mais
    proximo estiver a mais de 20% do periodo alvo.

    age_hours no retorno reflete a idade real do entry usado, que pode
    ser maior ou menor que o rotulo. Ex.: "24h" com age_hours=20 significa
    que a variacao cobre ~20h, nao 24h exatas.

    price_history: lista de {time: unix_seconds, price_median: float, purchases: int}
    periods: lista de janelas em horas (ex: [24, 168, 720, 2160, 8760])
    Retorna dict com {period_label: {change_pct, age_hours, direction, first_price, last_price}}

    Exemplo de retorno:
    {"24h": {"change_pct": 1.2, "age_hours": 23, "direction": "subiu", ...},
     "7d":  {"change_pct": -3.5, "age_hours": 160, "direction": "caiu", ...}}
    """
    if periods is None:
        periods = [24, 168, 720, 2160, 8760]  # 24h, 7d, 30d, 90d, 1y
    if not price_history or len(price_history) < 2:
        return {}

    now = time.time()
    sorted_hist = sorted(price_history, key=lambda x: x["time"])
    last_price = sorted_hist[-1]["price_median"]
    last_ts = sorted_hist[-1]["time"]

    result: dict = {}
    labels = {24: "24h", 168: "7d", 720: "30d", 2160: "90d", 8760: "1y"}

    for period_h in periods:
        cutoff = last_ts - period_h * 3600
        # Entry mais proximo do cutoff, com desempate pro mais antigo
        # (time <= cutoff) quando as distancias sao iguais. Isso
        # garante janela >= periodo rotulado quando possivel.
        candidate = min(sorted_hist, key=lambda e: (abs(e["time"] - cutoff),
                                                      e["time"] > cutoff))
        # Só usa se estiver dentro da janela (tolera 20% além do período)
        if abs(candidate["time"] - cutoff) > period_h * 3600 * 0.2:
            continue

        first_price = candidate["price_median"]
        if first_price == 0:
            continue

        age_h = (now - candidate["time"]) / 3600
        change = ((last_price - first_price) / first_price) * 100
        direction = "subiu" if change > 0.5 else ("caiu" if change < -0.5 else "estável")
        label = labels.get(period_h, f"{period_h}h")

        result[label] = {
            "change_pct": round(change, 2),
            "age_hours": round(age_h, 1),
            "direction": direction,
            "first_price": first_price,
            "last_price": last_price,
        }

    return result


def multi_trend_diario(price_history: "list[dict] | None") -> dict:
    """Como `multi_trend`, mas compara MÉDIAS DO DIA (`daily_series`) em vez
    de um ponto isolado contra outro. É o que alimenta o fator "em todos
    os períodos" da nota desde 2026-11-14: `multi_trend` usa a última
    venda horária contra a de N dias atrás, e num item caro com poucas
    vendas uma venda avulsa mais barata virava "caindo em todos os
    períodos" ao lado de "subindo nos últimos 7 dias" (Flip Knife Doppler
    FN, coleta de 14/11 15:19). Medido em modo sombra antes de trocar:
    27 de 172 itens mudavam, nos dois sentidos."""
    diario = daily_series(price_history or [])
    if len(diario) < 2:
        return {}
    ultimo = diario[-1]
    por_dia = {int(d["time"] // 86400): d for d in diario}
    hoje = int(ultimo["time"] // 86400)
    out: dict = {}
    for dias, rotulo in ((1, "24h"), (7, "7d"), (30, "30d"), (90, "90d")):
        tolerancia = int(dias * 0.2)
        ref = None
        for desvio in range(0, tolerancia + 1):
            for alvo in (hoje - dias - desvio, hoje - dias + desvio):
                if alvo in por_dia and alvo < hoje:
                    ref = por_dia[alvo]
                    break
            if ref:
                break
        if not ref or not ref["price_median"]:
            continue
        cp = (ultimo["price_median"] - ref["price_median"]) / ref["price_median"] * 100
        out[rotulo] = {"change_pct": round(cp, 2)}
    return out


def veredito_multiperiodo(mt: "dict | None") -> "str | None":
    """'subindo' / 'caindo' / None -- a mesma regra que `enhanced_score`
    usa pro fator de concordância multi-período (>= 3 dos períodos 24h,
    7d, 30d, 90d, todos no mesmo sentido)."""
    if not mt or len(mt) < 3:
        return None
    dirs = [mt[l]["change_pct"] > 0 for l in ("24h", "7d", "30d", "90d") if l in mt]
    if len(dirs) < 3:
        return None
    if all(dirs):
        return "subindo"
    if not any(dirs):
        return "caindo"
    return None


# "Isso já aconteceu antes? (2026-11-15): quem entra no site compra
# pensando em revender. Para cada dia de compra da janela, compara o preço
# médio daquele dia com o de H dias depois e conta em quantas vezes a venda
# teria coberto a compra mais a taxa da Steam. Venda num dia FIXO (não no
# melhor dia dentro do prazo -- isso seria escolher o topo depois de vê-lo).
_REVENDA_HORIZONTES = (7, 30, 90, 365)
_REVENDA_JANELA_DIAS = 365
_REVENDA_MIN_AMOSTRAS = 60
_REVENDA_TOLERANCIA_DIAS = 2


def revenda_historica(price_history: "list[dict] | None",
                      taxa: float = 0.15) -> dict:
    """{"30": {"pct": 41.0, "n": 330}, "90": {...}, "365": {...}} --
    em quantos % dos dias de compra (janela de 1 ano terminando H dias
    atrás) vender H dias depois, pelo preço médio do dia, teria devolvido
    o que foi pago já descontando a taxa. Horizonte sem amostra suficiente
    fica de fora. Só o passado; não é previsão."""
    diario = daily_series(price_history or [])
    if len(diario) < 2:
        return {}
    precos = {int(d["time"] // 86400): d["price_median"] for d in diario
              if d.get("price_median")}
    if not precos:
        return {}
    ultimo = max(precos)

    def _preco_perto(dia: int) -> "float | None":
        for desvio in range(_REVENDA_TOLERANCIA_DIAS + 1):
            for alvo in (dia + desvio, dia - desvio):
                if alvo in precos:
                    return precos[alvo]
        return None

    out = {}
    for h in _REVENDA_HORIZONTES:
        fim = ultimo - h
        inicio = fim - _REVENDA_JANELA_DIAS
        ok = n = 0
        for dia in range(inicio + 1, fim + 1):
            compra = precos.get(dia)
            if not compra:
                continue
            venda = _preco_perto(dia + h)
            if not venda:
                continue
            n += 1
            ok += venda >= compra * (1 + taxa)
        if n >= _REVENDA_MIN_AMOSTRAS:
            out[str(h)] = {"pct": round(100 * ok / n), "n": n}
    return out


def daily_series(price_history: list[dict], days: int | None = None,
                 now: float | None = None) -> list[dict]:
    """Agrega o price_history em UM ponto por dia (UTC).

    Existe porque a Steam serve granularidade MISTA: diaria no historico
    antigo e HORARIA nos ultimos ~28 dias. Medido em 2026-07-28 na serie da
    AK-47 Redline FT: 4510 intervalos de 86400s contra 641 de 3600s, em
    5188 pontos. A transicao comecou em 28/06/2026.

    O efeito e' que fatia por contagem mente: `[-15:]` cobre 15 dias na
    regiao antiga e 15 HORAS na recente. E somar volume direto compara
    hora com dia (mediana de `purchases`: 605 nos pontos diarios, 3 nos
    horarios).

    Cada dia vira {time, price_median, purchases}, com preco ponderado por
    volume quando ha' `purchases` -- que e' o preco medio real das
    transacoes do dia -- e media simples quando nao ha'.

    Entries sem `time` sao ignorados; use `recent_prices()` quando o
    historico puder vir sem timestamp.
    """
    if not price_history:
        return []
    baldes: dict = {}
    for e in price_history:
        t = e.get("time")
        preco = e.get("price_median")
        if t is None or preco is None:
            continue
        try:
            dia = int(float(t) // 86400)
        except (TypeError, ValueError):
            continue
        try:
            vol = int(e.get("purchases") or 0)
        except (TypeError, ValueError):
            vol = 0
        b = baldes.setdefault(dia, {"soma_pv": 0.0, "vol": 0,
                                    "soma_p": 0.0, "n": 0})
        b["soma_pv"] += float(preco) * vol
        b["vol"] += vol
        b["soma_p"] += float(preco)
        b["n"] += 1

    out = []
    for dia in sorted(baldes):
        b = baldes[dia]
        preco = (b["soma_pv"] / b["vol"]) if b["vol"] else (b["soma_p"] / b["n"])
        out.append({"time": dia * 86400,
                    "price_median": preco,
                    "purchases": b["vol"]})
    if days is not None and days > 0:
        ref = now if now is not None else (out[-1]["time"] if out else 0)
        corte = ref - days * 86400
        out = [d for d in out if d["time"] > corte]
    return out


def recent_prices(price_history: list[dict], days: int = 15,
                  now: float | None = None) -> list[float]:
    """Precos recentes respeitando TEMPO, com fallback por contagem.

    Com `time` nos entries, agrega por dia e devolve os ultimos `days`.
    Sem `time` (historico sintetico ou legado), cai pro comportamento
    historico -- ultimos `days` pontos -- pra nao quebrar quem passa serie
    crua sem timestamp.
    """
    diario = daily_series(price_history, days=days, now=now)
    if diario:
        return [d["price_median"] for d in diario]
    return [e["price_median"] for e in price_history[-days:]
            if e.get("price_median") is not None]


def ema(prices: list[float], span: int = 15) -> float:
    """Exponential Moving Average (EMA) do ultimo valor da serie.

    alpha = 2 / (span + 1). Usa span=15 por padrao (mesmo periodo do
    momentum). Retorna o ultimo valor da EMA.
    """
    if not prices:
        return 0.0
    alpha = 2.0 / (span + 1.0)
    ema_val = prices[0]
    for p in prices[1:]:
        ema_val = alpha * p + (1.0 - alpha) * ema_val
    return ema_val


# Mesmo limiar do veredito de tendência antigo (steam_api.fair_value_verdict).
_TENDENCIA_LIMIAR_PCT = 3.0


def tendencia_7d(price_history: "list[dict] | None") -> "dict | None":
    """Tendência dos últimos 7 DIAS de verdade: preço do dia de hoje
    contra o de 7 dias antes, cada um como média das vendas do dia
    (`daily_series`).

    Existe porque o veredito antigo (`fair_value_verdict`) compara os 7
    últimos PONTOS do histórico, e desde 28/06/2026 a Steam manda pontos
    HORÁRIOS na parte recente -- "7 pontos" virou ~7 horas, com ~3 vendas
    por ponto. O fator foi calibrado quando 7 pontos eram 7 dias; isto
    devolve esse significado. None sem dado diário suficiente (5 dias)."""
    diario = daily_series(price_history or [], days=8)
    if len(diario) < 5:
        return None
    primeiro, ultimo = diario[0]["price_median"], diario[-1]["price_median"]
    if not primeiro:
        return None
    pct = (ultimo - primeiro) / primeiro * 100
    return {
        "pct": round(pct, 2),
        "verdict": ("rising" if pct > _TENDENCIA_LIMIAR_PCT else
                    "falling" if pct < -_TENDENCIA_LIMIAR_PCT else "stable"),
        "dias": len(diario),
    }


def price_zscore(price_history: list[dict], window: int = 30) -> dict:
    """Z-score do preco atual vs media e desvio padrao da janela trailing.

    z = (last_price - mean) / std

    z negativo => preco abaixo da media (potencial reversao a media para cima)
    z positivo => preco acima da media (potencial reversao para baixo)

    Sinal factual: descreve o quanto o preco atual se desvia do
    comportamento recente, normalizado pela volatilidade. NAO preve.

    Retorna {z, mean, std, window_used, band, label} ou {} se historico
    curto demais ou std == 0.
    """
    if not price_history or len(price_history) < window:
        return {}
    sorted_hist = sorted(price_history, key=lambda x: x["time"])
    prices = [p["price_median"] for p in sorted_hist[-window:]]
    last = prices[-1]
    mean_p = sum(prices) / len(prices)
    var = sum((p - mean_p) ** 2 for p in prices) / len(prices)
    std = var ** 0.5
    if std == 0 or mean_p == 0:
        return {}
    z = (last - mean_p) / std
    if z <= -2:
        band = "extreme_low"
    elif z <= -1:
        band = "low"
    elif z >= 2:
        band = "extreme_high"
    elif z >= 1:
        band = "high"
    else:
        band = "neutral"
    return {
        "z": round(z, 2),
        "mean": round(mean_p, 2),
        "std": round(std, 2),
        "window_used": len(prices),
        "band": band,
        "label": f"Z={z:.2f} ({band})",
    }


def relative_to_ath(price_history: list[dict]) -> dict:
    """Quao perto o preco atual esta do all-time high historico.

    Retorna {pct_of_ath, distance_pct, ath, current, band, label}.
    band: at_ath (>=0.9), near_ath (>=0.5), midrange (>=0.2),
          deep_below (>=0.05), very_deep (<0.05).

    Util pra detectar squeeze tardio em containers: preco perto do ATH
    historico tem upside limitado vs squeeze inicial (Chroma 2 em
    centavos vs Clutch ja' em dolares). Filosofia honesta: descreve, nao
    preve.
    """
    if not price_history or len(price_history) < 10:
        return {}
    # Robusto a entries sem 'time' (testes legados/fixtures simples):
    # se nao tiver time, assume ordem do input.
    try:
        sorted_h = sorted(price_history, key=lambda x: x["time"])
    except (KeyError, TypeError):
        sorted_h = list(price_history)
    prices = [p["price_median"] for p in sorted_h]
    if _REL_ATH_DIARIO:
        # Serie diaria ponderada por volume: um ponto HORARIO com 1 compra
        # (Redline FT a R$ 1.403 num item de ~R$ 220) nao vira "topo".
        diario = daily_series(price_history)
        if len(diario) >= 10:
            prices = [d["price_median"] for d in diario]
    ath = max(prices)
    if ath <= 0:
        return {}
    current = prices[-1]
    pct = current / ath
    distance_pct = (ath - current) / ath * 100
    if pct >= 0.9:
        band = "at_ath"
    elif pct >= 0.5:
        band = "near_ath"
    elif pct >= 0.2:
        band = "midrange"
    elif pct >= 0.05:
        band = "deep_below"
    else:
        band = "very_deep"
    return {
        "pct_of_ath": round(pct, 3),
        "distance_pct": round(distance_pct, 2),
        "ath": round(ath, 4),
        "current": round(current, 4),
        "band": band,
        # Preco do app e' BRL (currency=7); o "$" antigo nao era usado.
        "label": f"Preço a {pct:.0%} do ATH (R$ {ath:.2f})".replace(".", ","),
    }


# Minimo de dias de historico para o sinal "perto do maior preco" contar
# no alerta de alta (ajuste B, 12/12). Mesmo corte do drawdown (30 pontos).
PUMP_ATH_MIN_DIAS = 30


def _dias_de_historico(price_history: list[dict]) -> int:
    """Dias UTC distintos da serie; sem hora (serie sintetica), os pontos."""
    dias = len(daily_series(price_history))
    return dias if dias >= 2 else len(price_history)


def pump_risk(price_history: list[dict] | None = None,
              volume_history: list[dict] | None = None,
              category: str | None = None) -> dict:
    """Detecta combinacao de red flags de pump-and-dump / falling knife.

    Combina 3 sinais factuais (v2, 2026-06-08):
       1. Near/at ATH (rel_ath band) — at_ath conta como 2 flags; so' com
          30+ dias de historico (PUMP_ATH_MIN_DIAS, desde 12/12)
       2. Rally recente >= +20% em 30d — mais flexivel que v1 (+30%/14d)
       3. Volume sustentado 7d >= 2x media 30d — atividade anormal

    Se category e' fornecida e valve_events.latest_regime_change(category)
    retornar um evento < 30d atras, as flags ATH e rally sao suspensas
    (movimento tem catalyst legitimo conhecido). Apenas volume anomaly
    ainda conta.

    Output:
      {level: 'low'|'medium'|'high', flags: int, reasons: list[str]}

    level = 'low' se 0 flags, 'medium' se 1, 'high' se 2+.
    """
    reasons: list[str] = []
    flags = 0

    # Valve events exclusion: se categoria tem regime change recente,
    # suspende flags ATH e rally (movimento e' catalyst legitimo)
    from lodout.valve_events import latest_regime_change
    regime_change = (latest_regime_change(category)
                     if category else None)
    regime_recent = (regime_change
                     and (date.today() - regime_change["date"]).days < 30)

    # Flag 1: near/at ATH (at_ath peso 2). Desde 12/12 (ajuste B, ok do
    # usuario) so' conta com 30+ dias de historico: com 10 dias, "maior
    # preco ja registrado" e' so' o maior de 10 dias, e 1.320 itens da
    # expansao (historico diario de 10-29 dias) ficavam com alerta alto
    # sem alta nenhuma. Serie sem hora (sintetica) conta os pontos.
    if price_history and _dias_de_historico(price_history) >= PUMP_ATH_MIN_DIAS:
        rta = relative_to_ath(price_history)
        band = rta.get("band") if rta else None
        if band in ("near_ath", "at_ath") and not regime_recent:
            peso = 2 if band == "at_ath" else 1
            flags += peso
            pct = rta.get("pct_of_ath", 0) * 100
            reasons.append(f"Em {pct:.0f}% do maior preço já registrado")

    # Flag 2: rally recente >= +20% em 30 dias reais (v1 era +30%/14d).
    # Com pontos horarios nos ultimos ~28 dias da Steam, prices[-30] media
    # ~30 horas em vez de 30 dias. Usa daily_series quando ha timestamps
    # reais em multiplos dias; fallback por contagem so' para series
    # sinteticas sem timestamps diarios (< 2 dias distintos).
    if price_history and len(price_history) >= 30 and not regime_recent:
        diario_todo = daily_series(price_history)
        recent = earlier = None
        if len(diario_todo) >= 30:
            janela_30 = daily_series(price_history, days=31)
            if len(janela_30) >= 2:
                recent = janela_30[-1]["price_median"]
                earlier = janela_30[0]["price_median"]
        elif len(diario_todo) < 2:
            try:
                sorted_h = sorted(price_history, key=lambda x: x["time"])
            except (KeyError, TypeError):
                sorted_h = list(price_history)
            prices = [p["price_median"] for p in sorted_h]
            if len(prices) >= 30:
                recent = prices[-1]
                earlier = prices[-30]
        if earlier and earlier > 0 and recent is not None:
            pct_change = (recent - earlier) / earlier
            if pct_change >= 0.20:
                flags += 1
                reasons.append(f"Subiu {pct_change*100:.0f}% em 30 dias")

    # Flag 3: volume sustentado 7d vs 30d
    if volume_history and len(volume_history) >= 30:
        recent_7 = volume_history[-7:]
        baseline_window = volume_history[-30:-7]
        if recent_7 and baseline_window:
            avg_7 = sum(e.get("value", 0) for e in recent_7) / len(recent_7)
            avg_baseline = (sum(e.get("value", 0) for e in baseline_window)
                            / len(baseline_window))
            if avg_baseline > 0 and avg_7 / avg_baseline >= 2.0:
                flags += 1
                reasons.append(
                    f"Vendas da última semana {avg_7 / avg_baseline:.1f}x "
                    "acima do normal"
                )

    if flags >= 2:
        level = "high"
    elif flags == 1:
        level = "medium"
    else:
        level = "low"

    return {"level": level, "flags": flags, "reasons": reasons}


def data_quality(price_history: list[dict],
                  now: float | None = None) -> dict:
    """Estima confianca do sinal baseado em tamanho e recencia.

    confidence ∈ [0, 1]. Combina dois fatores:
      - size: len(history)/200 (saturado em 1.0)
      - recency: 1.0 se ultimo ponto <30d; decai linearmente ate 180d.

    now: timestamp de referencia (default time.time()). Util para
    backtest historico onde queremos calcular confianca em t passado.

    Retorna {confidence, n, age_days, level, desde_ts, dias, label}
    (`desde_ts`: hora do 1º ponto; `dias`: dias UTC distintos).
    level: high (>=0.8), medium (>=0.5), low (>=0.2), very_low (<0.2).

    Util para:
      - Filtrar score: ignorar/dampear scores com baixa confianca
      - UI badge: mostrar ao usuario quando confiar no score
    """
    if not price_history:
        return {"confidence": 0.0, "n": 0, "age_days": None,
                "level": "none", "label": "sem dados"}
    n = len(price_history)
    size_factor = min(n / 200.0, 1.0)
    try:
        last_ts = max(p["time"] for p in price_history
                       if isinstance(p, dict) and "time" in p)
    except (TypeError, ValueError):
        return {"confidence": 0.0, "n": n, "age_days": None,
                "level": "none", "label": "dados invalidos"}
    ref_now = now if now is not None else time.time()
    age_days = (ref_now - last_ts) / 86400
    # Desde quando e quantos DIAS (11/12): a série da expansão tem 1 ponto
    # por dia, a cópia da Steam tem pontos por hora no último mês. O selo
    # "Dado limitado" diz os dias e a 1ª data, não só os pontos.
    tempos = [p["time"] for p in price_history
              if isinstance(p, dict) and isinstance(p.get("time"), (int, float))]
    desde_ts = min(tempos) if tempos else None
    dias = len({int(t // 86400) for t in tempos})
    if age_days < 30:
        recency = 1.0
    elif age_days < 180:
        recency = max(0.0, 1.0 - (age_days - 30) / 150.0)
    else:
        recency = 0.0
    confidence = round(size_factor * recency, 2)
    if confidence >= 0.8:
        level = "high"
    elif confidence >= 0.5:
        level = "medium"
    elif confidence >= 0.2:
        level = "low"
    else:
        level = "very_low"
    return {
        "confidence": confidence,
        "n": n,
        "age_days": round(age_days, 1),
        "level": level,
        "desde_ts": desde_ts,
        "dias": dias,
        "label": f"Confiança {level} ({confidence:.2f}) — n={n}, "
                  f"último {age_days:.0f}d atrás",
    }


def drawdown(price_history: list[dict], window_days: int = 90) -> dict:
    """Drawdown atual = quanto o preco caiu vs o maximo da janela trailing.

    drawdown_pct: positivo 0..100. 0 = no maximo. 25 = 25% abaixo.
    band: at_high (<5%), mild (5-15%), moderate (15-30%), deep (>=30%).

    Sinal factual: descreve onde o preco esta em relacao ao pico recente,
    nao preve recuperacao.

    Retorna {drawdown_pct, max_price, current_price, days_since_max,
    band, label} ou {} se historico insuficiente.
    """
    if not price_history or len(price_history) < 5:
        return {}
    sorted_hist = sorted(price_history, key=lambda x: x["time"])
    last_ts = sorted_hist[-1]["time"]
    cutoff = last_ts - window_days * 86400
    window = [p for p in sorted_hist if p["time"] >= cutoff]
    if len(window) < 5:
        return {}
    if _DRAWDOWN_DIARIO:
        diario = daily_series(window)
        if len(diario) >= 5:
            window = diario
            last_ts = window[-1]["time"]
    max_entry = max(window, key=lambda x: x["price_median"])
    max_price = max_entry["price_median"]
    current = window[-1]["price_median"]
    if max_price == 0:
        return {}
    dd_pct = ((max_price - current) / max_price) * 100
    days_since_max = (last_ts - max_entry["time"]) / 86400
    if dd_pct < 5:
        band = "at_high"
    elif dd_pct < 15:
        band = "mild"
    elif dd_pct < 30:
        band = "moderate"
    else:
        band = "deep"
    return {
        "drawdown_pct": round(dd_pct, 2),
        "max_price": round(max_price, 2),
        "current_price": round(current, 2),
        "days_since_max": round(days_since_max, 1),
        "band": band,
        "label": f"DD {dd_pct:.1f}% ({band}), max {days_since_max:.0f}d atrás",
    }


def enhanced_score(verdict: dict, volume: int | None = None,
                   supply: int | None = None,
                   multi_trend: dict | None = None,
                   price_history: list[dict] | None = None,
                   case_status: dict | None = None,
                   is_container: bool = False,
                   volume_history: list[dict] | None = None,
                   now_ts: float | None = None,
                   category: str | None = None,
                   pump_risk_result: dict | None = None,
                   ) -> tuple[int, list[dict]]:
    """Score 0-100 + breakdown com contribuicao de cada fator.

    Retorna (score_final, breakdown) onde breakdown e lista de
    {factor, delta, label} ordenada por |delta| decrescente.
    Base = 50, clipado em [0, 100].

    is_container: usado pelo vintage bonus (V4, aprovado em 2026-06-08)
    quando a caixa eh descontinuada ha >= 8 anos. rel_ath aplica
    universal desde 2026-06-07, entao nao depende mais de is_container.

    now_ts: instante de referencia pra IDADE do container. Default None =
    agora, que e' o certo ao vivo. O backtest precisa passar o timestamp da
    amostra: sem isso a idade era sempre "hoje menos o ano de lancamento",
    entao uma amostra de 2013 numa caixa de 2013 recebia o bonus de
    vintage como se ela ja' tivesse 13 anos (medido em 2026-07-29). O
    fator virava uma constante por item, e o IC dele media conhecimento do
    futuro.
    """
    score = 50.0
    breakdown: list[dict] = []

    def _add(factor: str, delta: float, label: str) -> None:
        nonlocal score
        score += delta
        breakdown.append({
            "factor": factor,
            "delta": round(delta, 1),
            "label": label,
        })

    # Diferenca da mediana
    diff = (verdict.get("diff_pct") or 0) if _MEDIANA_PESO else 0
    if diff < 0:
        bonus = min(abs(diff) * 1.2, 35) * _MEDIANA_PESO
        if is_container:
            bonus *= _MEDIANA_BONUS_CAIXAS
        # `diff` perto de 0 arredonda o `%` pra "0" e os pontos pra "+0"
        # -- com 1 casa o rótulo some com a confusão de "0%... mas com
        # bônus" (achado 2026-11-01). Não muda `bonus`, só o texto.
        bonus_txt = f"{bonus:.0f}" if round(bonus) else f"{bonus:.1f}"
        _add("mediana", bonus,
             f"Preço {abs(diff):.0f}% abaixo do típico (+{bonus_txt})")
    elif diff > 0:
        penalty = min(diff * 0.8, 35) * _MEDIANA_PESO
        penalty_txt = f"{penalty:.0f}" if round(penalty) else f"{penalty:.1f}"
        _add("mediana", -penalty,
             f"Preço {diff:.0f}% acima do típico (-{penalty_txt})")

    # Fator "verdict" (+5 abaixo do típico / -5 acima) REMOVIDO em
    # 2026-11-04 -- achado de investigação pedida pelo usuário sobre por
    # que tantos itens batiam 100. `verdict` vem do MESMO `diff_pct` que
    # já alimenta "mediana" acima (`steam_api.fair_value_verdict`:
    # below_median é diff_pct <= -5, overpriced é diff_pct > 20) -- todo
    # item que já ganhava bônus contínuo de mediana por estar abaixo do
    # típico também ganhava +5 fixo extra só por cruzar o mesmo limiar,
    # um degrau sem motivo em cima da curva contínua. Diferente de todo
    # outro fator deste arquivo, este nunca teve comentário de validação
    # por backtest -- rastreado no git até o commit que criou o arquivo,
    # nasceu junto com a fórmula contínua de "mediana", não é sobra de
    # versão antiga. Removido SEM o mesmo rigor de backtest que calibrou
    # o resto do modelo (nenhum script de backtest sobrou neste
    # checkout) -- pedido explícito do usuário, ciente disso. Se algum
    # dia houver como remedir, vale conferir se o degrau fazia falta.

    # Só o replay calcula a média diária (para as variantes de liquidez);
    # com _REGUA_LIQUIDEZ = None nem esse cálculo acontece.
    media_volume = (_media_volume_diaria(price_history)
                    if _REGUA_LIQUIDEZ is not None else None)
    sv = verdict.get("spread_verdict", "")
    if sv == "tight":
        _add("spread", _regua_liquidez("spread", 14, volume, media_volume),
             "Fácil de comprar e vender (+14)")
    elif sv == "wide":
        _add("spread", _regua_liquidez("spread", -12, volume, media_volume),
             "Difícil de vender sem perder (-12)")

    bv = verdict.get("book_verdict", "")
    if bv == "buyer_dominant":
        _add("book", _regua_liquidez("book", 10, volume, media_volume),
             "Bem mais encomendas do que itens à venda (+10)")
    elif bv == "seller_dominant":
        _add("book", _regua_liquidez("book", -10, volume, media_volume),
             "Bem mais itens à venda do que encomendas (-10)")

    tv = verdict.get("trend_verdict", "")
    if tv == "rising":
        pts_up = 15 if is_container else 8
        _add("trend", pts_up, f"Preço subindo nos últimos 7 dias (+{pts_up})")
    elif tv == "falling":
        pts_dn = -10 if is_container else -8
        _add("trend", pts_dn, f"Preço caindo nos últimos 7 dias ({pts_dn})")

    # Oferta / Demanda
    if volume is not None and supply is not None and supply > 0:
        sd = volume / supply
        if sd >= 5:
            _add("supply_demand", 15,
                 "Vende muito perto do que tem à venda (+15)")
        elif sd >= 3:
            _add("supply_demand", 10,
                 "Vende bem perto do que tem à venda (+10)")
        elif sd < 0.5:
            _add("supply_demand", -10,
                 "Muito mais à venda do que se vende (-10)")

    # NOTAS DE EXPERIMENTOS (manter como guia):
    # - Z-score como reversao a media (universal): regrediu 7/9 itens.
    # - Z-score gated por trend (universal): regrediu agregado +0.041 -> +0.036.
    # - Z-score so' para containers: SEM ganho sobre drawdown sozinho
    #   (Clutch 0.0162->0.0171, Prisma 0.0534->0.0494, agg 0.0313->0.0304).
    #   Drawdown ja' captura o sinal que z-score tentava.
    # A funcao price_zscore() e is_container() seguem disponiveis como
    # sinais standalone para UI/alertas futuros, mas nao entram no score.

    # Drawdown como modificador de momentum (NAO reversao a media).
    # Hipotese: em mercado de skins, "at highs + trend up" confirma
    # momentum; "deep + falling" confirma distress continuo.
    if price_history and len(price_history) >= 30:
        dd = drawdown(price_history)
        if dd:
            band = dd["band"]
            dd_pct = dd["drawdown_pct"]
            trend_dir = verdict.get("trend_verdict", "")
            if (_DRAWDOWN_AT_HIGH_ENABLED and is_container and band == "at_high"
                    and trend_dir in ("rising", "stable")):
                _add("drawdown", 5,
                     "Perto do maior preço recente e subindo (+5)")
            elif band == "deep" and trend_dir == "falling":
                _add("drawdown", -5,
                     f"{dd_pct:.0f}% abaixo do maior preço recente e caindo (-5)")
            elif band == "deep" and trend_dir == "rising":
                _add("drawdown", 5,
                     f"{dd_pct:.0f}% abaixo do maior preço recente, se recuperando (+5)")

    # Momentum: preco atual vs media dos ultimos 15 DIAS.
    # Era `price_history[-15:]` -- 15 pontos. Funcionava enquanto a Steam
    # servia so' dado diario; com pontos horarios nos ultimos ~28 dias
    # virou "media das ultimas 15 horas" em silencio. recent_prices()
    # agrega por dia quando ha' timestamp e mantem o corte por contagem
    # quando nao ha'.
    # Reversao a media so' fora de container (ver _REVERSAL_IN_CONTAINERS).
    reverte = (not is_container) or _REVERSAL_IN_CONTAINERS
    sinal_mom = _MOMENTUM_SIGN if reverte else 1
    sinal_mp = _MULTI_PERIOD_SIGN if reverte else 1

    if price_history and len(price_history) >= 10:
        prices_m = recent_prices(price_history, days=15)
        if not prices_m:
            prices_m = [e["price_median"] for e in price_history[-15:]]
        # EMA em vez de media simples: mais sensivel a mudancas recentes
        ema_recent = ema(prices_m, span=15)
        last_p = prices_m[-1]
        # Com sinal -1, acima da EMA PERDE ponto (tende a reverter) e
        # abaixo GANHA.
        if last_p > ema_recent * 1.02:
            d = 5 * sinal_mom
            _add("momentum", d,
                 f"Acima da EMA dos últimos 15 dias ({d:+d})")
        elif last_p < ema_recent * 0.98:
            d = -5 * sinal_mom
            _add("momentum", d,
                 f"Abaixo da EMA dos últimos 15 dias ({d:+d})")

    # Concordancia multi-periodo
    if multi_trend and len(multi_trend) >= 3 and (
            is_container or _MULTI_PERIOD_EM_SKINS):
        dirs = []
        for lbl in ("24h", "7d", "30d", "90d"):
            if lbl in multi_trend:
                cp = multi_trend[lbl]["change_pct"]
                dirs.append(cp > 0)
        if len(dirs) >= 3:
            if all(dirs):
                d = 10 * sinal_mp
                _add("multi_period", d,
                     f"Subindo em todos os períodos, de 24h a 30 dias ({d:+d})")
            elif not any(dirs):
                d = -10 * sinal_mp
                _add("multi_period", d,
                     f"Caindo em todos os períodos, de 24h a 30 dias ({d:+d})")

    # Bonus de volume
    if volume is not None and volume > 2000:
        _add("liquidity", 5,
             f"Muito negociado: {int(volume):,} vendas em 24h (+5)".replace(",", "."))

    # Profundidade de liquidez (dias de anúncios pela frente no ritmo atual):
    # evita que itens quase sem venda ("fino"/"iliquido") fiquem com nota alta
    # para quem busca revenda curta, e valoriza giro menor que 1 dia.
    if supply is not None and volume_history:
        ld = liquidity_depth(supply, volume_history)
        ld_band = ld.get("band") if ld else None
        if ld_band == "muito_liquido":
            _add("liquidity_depth", 4, "Estoque gira em menos de 1 dia (+4)")
        elif ld_band == "fino":
            _add("liquidity_depth", -6, "Estoque parado: 30 a 90 dias de anúncios (-6)")
        elif ld_band == "iliquido":
            _add("liquidity_depth", -10, "Muito difícil de revender: mais de 90 dias de anúncios (-10)")

    # Desconto curto em skin líquida (repique): spread apertado + volume real
    # + preço bem abaixo da média dos últimos 30 dias (z <= -1.5).
    if (not is_container and sv == "tight"
            and (volume or 0) >= 20 and price_history):
        zs = price_zscore(price_history, window=30)
        if zs and zs.get("z", 0) <= -1.5:
            _add("desconto_curto", 5, "Desconto curto em skin líquida (+5)")

    # Distancia ao ATH historico — UNIVERSAL (skins + containers).
    # Inicialmente testado so' para containers apos investigacao do Clutch Case.
    # Validado universal em 2026-06-07: agg corr +0.0985 -> +0.1173 (+19% rel).
    # Skins ganham sinal de mean reversion (corr +0.0239); containers mantem.
    # Bonifica squeeze inicial, penaliza squeeze tardio.
    if price_history and len(price_history) >= 10:
        rta = relative_to_ath(price_history)
        if rta:
            band = rta["band"]
            pct = rta["pct_of_ath"]
            peso = _REL_ATH_PESO_CAIXAS if is_container else 1.0
            pontos = {"very_deep": 5, "deep_below": 2,
                      "near_ath": -8, "at_ath": -10}.get(band)
            if pontos is not None:
                d = round(pontos * peso, 1)
                d_txt = f"{d:+.0f}" if d == int(d) else f"{d:+.1f}"
                verbo = "Já em" if band == "near_ath" else "Está em"
                _add("rel_ath", d,
                     f"{verbo} {pct:.0%} do maior preço já registrado ({d_txt})")

    # Nivel de preco absoluto (2026-07-30). O preco vem do ULTIMO ponto do
    # prefixo, entao no backtest e' o preco no instante simulado -- sem
    # lookahead, ao contrario do que acontecia com a idade do vintage.
    if _PRICE_LEVEL_ENABLED and is_container and price_history:
        try:
            preco_atual = sorted(
                price_history, key=lambda e: e["time"])[-1]["price_median"]
        except (KeyError, IndexError, TypeError):
            preco_atual = None
        faixa = price_level_band(preco_atual)
        if faixa and faixa[0]:
            delta, rotulo = faixa
            _add("price_level", delta,
                 f"Preço {rotulo} ({delta:+d})")

    # Caixa descontinuada / rara (F7)
    #
    # NAO IMPLEMENTADO (2026-08-08): fator de "recencia de aposentadoria"
    # informado por caixa-aposentadoria-salto-e-decai (idade desde
    # aposentar, nao desde lancamento, tem Sp(idade,retorno)=-0.762 dentro
    # das aposentadas). cases.py so' guarda ano de LANCAMENTO -- a data de
    # aposentadoria (a variavel que importa) nao e' recuperavel hoje:
    # items_game.txt nao cobre a era pre-2016 e nao tem drop pool na era
    # CS:GO (negative-finding-data-aposentadoria), e nao ha' fonte publica
    # unica e confiavel pras 36 caixas discontinued (achado novo, mesma
    # investigacao, ver negative-finding-retirement-recency-2026-08).
    # Retomar so' quando gamedata.py acumular eventos reais de retirada
    # com retorno 365d ja observado.
    if case_status:
        if case_status.get("is_discontinued"):
            _add("case", 5, "Não sai mais no jogo (+5)" if is_container
                 else "Vem de caixa que não sai mais no jogo (+5)")
        elif case_status.get("is_rare"):
            _add("case", 3, "Caixa rara (+3)")

                # V4: vintage +2 aditivo, CONTAINERS-only, age >= 8 anos.
        # aditivo em vez de ×1.05 (v3 mult) e mais previsível.
        # aditivo em vez de ×1.05 (v3 mult) e mais previsível.
        # Validado em 2026-06-08: CAIXAS Sp +0.0057, CAPSULAS Sp +0.0031.
        # ela para idade factual; senão cai no ano de lançamento (legado).
        if (_VINTAGE_BONUS_ENABLED
                and is_container
                and case_status.get("is_discontinued")):
            ano_ref = (date.today().year if now_ts is None
                       else time.localtime(now_ts).tm_year)
            age_basis = "lançamento"
            age = None
            retired_at = case_status.get("retired_at")
            if retired_at:
                try:
                    y = int(str(retired_at)[:4])
                    if 2000 <= y <= ano_ref + 1:
                        age = ano_ref - y
                        age_basis = "aposentadoria"
                except (ValueError, TypeError):
                    age = None
            if age is None:
                year = case_status.get("year")
                if year:
                    age = ano_ref - year
            if age is not None and age >= _VINTAGE_AGE_YEARS:
                label = (f"Aposentada há {age} anos (+{_VINTAGE_BONUS})"
                         if age_basis == "aposentadoria"
                         else f"Descontinuada há {age} anos (+{_VINTAGE_BONUS})")
                _add("vintage", _VINTAGE_BONUS, label)
                breakdown.append({
                    "factor": "vintage",
                    "delta": _VINTAGE_BONUS,
                    "label": label,
                })

    # V3/V4: pump_risk penalty -5 em 'high' (2+ flags combinadas).
    # Combina near_ath + rally 30d + volume sustentado. So' high para nao
    # double-count com rel_ath sozinho. -5 (em vez de v1/v2 -10) calibrado
    # via backtest 2026-06-08: 3/4 universos melhoram Sp+Pe, bucket 85+ intacto.
    # V4 (2026-06-09): regime change window 180d -> 30d, para suspender flags
    # apenas em catalisadores muito recentes. Efeito apenas live (backtest
    # nao passa category para pump_risk).
    if _PUMP_PENALTY_ENABLED and price_history:
        pr = pump_risk_result or pump_risk(price_history, volume_history, category=category)
        if pr["level"] == "high":
            reason_short = ", ".join(pr["reasons"][:2]) or "multiplas flags"
            _add("pump_risk", _PUMP_HIGH_PENALTY,
                 f"Alerta de subida rápida: {reason_short} "
                 f"({_PUMP_HIGH_PENALTY})")
        elif pr["level"] == "medium":
            reason_short = ", ".join(pr["reasons"][:2]) or "uma flag"
            _add("pump_risk", _PUMP_MEDIUM_PENALTY,
                 f"Sinal de alerta: {reason_short} "
                 f"({_PUMP_MEDIUM_PENALTY})")

    final = max(0, min(100, int(round(score))))
    breakdown.sort(key=lambda b: abs(b["delta"]), reverse=True)
    return final, breakdown


def raw_score(breakdown: "list[dict] | None") -> float:
    """Nota de `enhanced_score` ANTES do clamp em [0, 100] -- soma dos
    deltas do breakdown sobre a mesma base 50.

    Usado só como desempate de ORDENAÇÃO quando a nota exibida (já
    cortada) empata entre dois itens: sem isso, dois itens em 100
    ficavam em ordem arbitrária (a ordem de chegada no scan), não por
    mérito real -- achado 2026-10-31 investigando por que vários itens
    apareciam em 100 num mesmo scan (nenhum teto antes do clamp: vários
    fatores positivos somados passam de 100 com frequência pra itens
    baratos/líquidos/populares). Não muda a nota exibida nem nenhum
    peso calibrado, só a ordem entre notas empatadas."""
    return 50 + sum(b.get("delta", 0) for b in (breakdown or []))


def format_breakdown(breakdown: list[dict]) -> str:
    """Formata breakdown como texto multi-linha para tooltip."""
    if not breakdown:
        return "Nada se destacou: nota neutra (50)."
    lines = []
    pos = [b for b in breakdown if b["delta"] > 0]
    neg = [b for b in breakdown if b["delta"] < 0]
    if pos:
        lines.append("Somou pontos:")
        for b in pos:
            lines.append(f"  + {b['label']}")
    if neg:
        if pos:
            lines.append("")
        lines.append("Tirou pontos:")
        for b in neg:
            lines.append(f"  - {b['label']}")
    return "\n".join(lines)
