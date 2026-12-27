"""Preço do catálogo amplo pelo CSGOTrader (Wave 18, 05/12/2026).

Por quê: a busca do site esconde o item do catálogo cujo preço passa de 30
dias (`catalogo._VALIDADE_DIAS`). O Skinstrack renova ~15 mil itens por dia;
os outros ~17 mil ficaram com o preço de 23-27/11 e sairiam da busca entre
23 e 27/12. O CSGOTrader (extensão de navegador de código aberto) publica
um arquivo com os preços do Mercado da Steam de ~49 mil itens, renovado a
cada ~8 h, sem chave: `prices.csgotrader.app/latest/steam.json`.

Medido em 05/12: o arquivo tem 17.145 dos 17.146 itens parados pelo nome e
13.543 com `last_24h`. Contra o menor anúncio do catálogo (60 itens com
preço do dia), a razão reais ÷ dólar ficou em 5,69 -- a mesma do câmbio --
com 80% entre 5,38 e 6,04. Uso aprovado pelo usuário em 05/12; o arquivo
não tem termos publicados, então o site cita a fonte.

Só o CATÁLOGO usa este preço (itens sem nota). A nota continua no
CSMarketAPI e o Skinstrack continua mandando nos itens que ele cobre: aqui
só se renova o item cujo preço tem mais de `_IDADE_MIN_H` ou que já veio
daqui (`fonte_preco = 'csgotrader'`). Um download por `_RENOVA_H`, ~5,5 MB.
"""
from __future__ import annotations

import gzip
import json
import logging
import time
from pathlib import Path

import httpx

from lodout import _paths
from lodout._ambiente import ambiente

_logger = logging.getLogger(__name__)

URL = "https://prices.csgotrader.app/latest/steam.json"
_RENOVA_H = 20.0
_TIMEOUT_S = 120.0
_EM_USO_H = 72.0          # o site cita a fonte enquanto o último download for recente


def ligado() -> bool:
    return (ambiente("CSGOTRADER") or "").strip().lower() in ("1", "true", "sim")


def _pasta() -> Path:
    return _paths.DATA_DIR / "csgotrader"


def _arq_estado() -> Path:
    return _pasta() / "estado.json"


def _arq_precos() -> Path:
    return _pasta() / "precos_24h.json.gz"


def _arq_tendencias() -> Path:
    return _pasta() / "tendencias.json.gz"


def _gravar_tendencias(tendencias: "dict[str, list]", ts: float) -> None:
    _pasta().mkdir(parents=True, exist_ok=True)
    payload = gzip.compress(
        json.dumps({"ts": ts, "tendencias": tendencias}, separators=(",", ":")).encode("utf-8")
    )
    tmp = _arq_tendencias().with_suffix(".gz.tmp")
    tmp.write_bytes(payload)
    tmp.replace(_arq_tendencias())
    # 27/12: o mesmo download vira 1 ponto de venda por dia (fora da nota).
    try:
        from lodout import vendas_dia
        vendas_dia.registrar(tendencias, ts)
    except Exception:  # guardar o histórico nunca derruba a coleta
        _logger.warning("Vendas do dia: não gravou", exc_info=True)


def _carregar_tendencias() -> "tuple[float, dict[str, list]] | None":
    arq = _arq_tendencias()
    if not arq.exists():
        return None
    try:
        dados = json.loads(gzip.decompress(arq.read_bytes()).decode("utf-8"))
        if isinstance(dados, dict) and isinstance(dados.get("tendencias"), dict):
            return float(dados.get("ts") or 0), dados["tendencias"]
    except Exception:
        _logger.warning("CSGOTrader: cache local de tendências ilegível", exc_info=True)
    return None


def _gravar_precos(precos: "dict[str, float]", ts: float) -> None:
    _pasta().mkdir(parents=True, exist_ok=True)
    payload = gzip.compress(
        json.dumps({"ts": ts, "precos": precos}, separators=(",", ":")).encode("utf-8")
    )
    tmp = _arq_precos().with_suffix(".gz.tmp")
    tmp.write_bytes(payload)
    tmp.replace(_arq_precos())


def _carregar_precos() -> "tuple[float, dict[str, float]] | None":
    arq = _arq_precos()
    if not arq.exists():
        return None
    try:
        dados = json.loads(gzip.decompress(arq.read_bytes()).decode("utf-8"))
        if isinstance(dados, dict) and isinstance(dados.get("precos"), dict):
            return float(dados.get("ts") or 0), dados["precos"]
    except Exception:
        _logger.warning("CSGOTrader: cache local de preços ilegível", exc_info=True)
    return None


def ler_estado() -> dict:
    dados = _paths.load_json_record(_arq_estado(), {})
    return dados if isinstance(dados, dict) else {}


def _gravar_estado(estado: dict) -> None:
    _pasta().mkdir(parents=True, exist_ok=True)
    _paths.atomic_write_text(_arq_estado(), json.dumps(estado, ensure_ascii=False))


def _http_get(url: str, **kw) -> httpx.Response:
    """Ponto único de rede (os testes trocam por um falso)."""
    return httpx.get(url, **kw)


def _num_pos(v) -> "float | None":
    if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
        return round(float(v), 4)
    return None


def baixar_completo() -> "tuple[dict[str, float], dict[str, list]]":
    """Baixa `steam.json` uma única vez e devolve:
    - `precos_24h`: {nome: preco_usd} apenas com `last_24h` válido
    - `tendencias`: {nome: [last_24h, last_7d, last_30d, last_90d]} para itens
      com ao menos um preço válido."""
    resp = _http_get(URL, timeout=_TIMEOUT_S, follow_redirects=True,
                     headers={"User-Agent": "lodout.com (catalogo)"})
    resp.raise_for_status()
    dados = resp.json()
    if not isinstance(dados, dict):
        raise ValueError("arquivo do CSGOTrader fora do formato")
    out_24: dict[str, float] = {}
    out_tend: dict[str, list] = {}
    for nome, v in dados.items():
        if not isinstance(v, dict):
            continue
        p24 = _num_pos(v.get("last_24h"))
        p7 = _num_pos(v.get("last_7d"))
        p30 = _num_pos(v.get("last_30d"))
        p90 = _num_pos(v.get("last_90d"))
        if p24 is not None:
            out_24[nome] = p24
        if p24 is not None or p7 is not None or p30 is not None or p90 is not None:
            out_tend[nome] = [p24, p7, p30, p90]
    return out_24, out_tend


def baixar() -> "dict[str, float]":
    """{nome: preço em dólar} pelo `last_24h` do arquivo. Também atualiza
    o cache local de tendências (7d/30d/90d) aproveitando o mesmo download."""
    precos, tend = baixar_completo()
    try:
        if tend:
            _gravar_tendencias(tend, time.time())
    except OSError:
        _logger.warning("CSGOTrader: não gravou cache local de tendências", exc_info=True)
    return precos


def atualizar_catalogo(agora: "float | None" = None, forcar: bool = False) -> "dict | None":
    """Baixa (no máximo 1x por `_RENOVA_H`) e renova o preço dos itens
    parados do catálogo. None se não era hora ou se está desligado."""
    if not ligado():
        return None
    agora = time.time() if agora is None else agora
    estado = ler_estado()
    if not forcar and agora - float(estado.get("ultimo_download_ts") or 0) < _RENOVA_H * 3600:
        return None
    estado["ultima_tentativa_ts"] = agora
    try:
        precos = baixar()
    except Exception as e:  # rede, formato: tenta de novo no próximo ciclo
        estado["ultimo_erro"] = f"{type(e).__name__}: {str(e)[:200]}"
        estado["ultimo_erro_ts"] = agora
        _gravar_estado(estado)
        _logger.warning("CSGOTrader: download falhou (%s)", estado["ultimo_erro"])
        return None
    try:
        _gravar_precos(precos, agora)
    except OSError:
        _logger.warning("CSGOTrader: não gravou cache local de preços", exc_info=True)
    from lodout.public_site import catalogo
    res = catalogo.atualizar_parados(precos, agora=agora, fonte="csgotrader")
    estado.update({"ultimo_download_ts": agora, "itens_no_arquivo": len(precos),
                   "ultimo_resultado": res})
    estado.pop("ultimo_erro", None)
    _gravar_estado(estado)
    _logger.info("CSGOTrader: %d preços no arquivo, %s", len(precos), res)
    return res


def precos_recentes(
    agora: "float | None" = None,
    max_idade_h: float = 24.0,
    baixar_se_preciso: bool = True,
) -> "dict[str, float]":
    """Devolve {nome: preco_usd} das últimas 24 h (cache local ou download).
    Usado na reserva gratuita do worker para cobrir itens que o Skinstrack
    não lista (cápsulas, algumas facas/luvas), sem gastar créditos."""
    agora = time.time() if agora is None else agora
    cache = _carregar_precos()
    if cache is not None and agora - cache[0] < max_idade_h * 3600:
        return cache[1]
    if not baixar_se_preciso or not ligado():
        return cache[1] if cache is not None and agora - cache[0] < _EM_USO_H * 3600 else {}
    try:
        precos = baixar()
    except Exception as e:
        _logger.warning("CSGOTrader (reserva): download falhou (%s)", type(e).__name__)
        return cache[1] if cache is not None and agora - cache[0] < _EM_USO_H * 3600 else {}
    try:
        _gravar_precos(precos, agora)
    except OSError:
        pass
    estado = ler_estado()
    estado.update({"ultimo_download_ts": agora, "itens_no_arquivo": len(precos)})
    estado.pop("ultimo_erro", None)
    _gravar_estado(estado)
    return precos


def em_uso(agora: "float | None" = None) -> bool:
    """O catálogo tem preço recente daqui (para o site citar a fonte)."""
    agora = time.time() if agora is None else agora
    ts = ler_estado().get("ultimo_download_ts")
    return isinstance(ts, (int, float)) and agora - ts < _EM_USO_H * 3600


def resumo() -> dict:
    """O que o /api/health mostra (sem nomes nem preços)."""
    e = ler_estado()
    return {k: e[k] for k in ("ultimo_download_ts", "ultima_tentativa_ts",
                              "itens_no_arquivo", "ultimo_resultado",
                              "ultimo_erro", "ultimo_erro_ts") if k in e}


def tendencias_recentes(
    agora: "float | None" = None,
    max_idade_h: float = 36.0,
    baixar_se_preciso: bool = True,
) -> "dict[str, list]":
    """Devolve {nome: [last_24h, last_7d, last_30d, last_90d]} do cache local
    (ou baixa uma única vez se o cache estiver ausente/antigo)."""
    agora = time.time() if agora is None else agora
    cache = _carregar_tendencias()
    if cache is not None and agora - cache[0] < max_idade_h * 3600:
        return cache[1]
    if not baixar_se_preciso:
        return cache[1] if cache is not None else {}
    try:
        precos, tend = baixar_completo()
    except Exception as e:
        _logger.warning("CSGOTrader (tendências): download falhou (%s)", type(e).__name__)
        return cache[1] if cache is not None else {}
    try:
        if precos:
            _gravar_precos(precos, agora)
        if tend:
            _gravar_tendencias(tend, agora)
    except OSError:
        pass
    return tend
