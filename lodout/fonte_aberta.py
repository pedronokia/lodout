"""Contagem de encomendas de graça e sem cadastro (01/01/2027, pedido do usuário:
"tem que ser gratuito" e sem conserto todo dia). Liga com `LODOUT_FONTE_ABERTA=1`
no worker; só é consultada quando a fonte principal não trouxe a coleta.

OpenSkin, API v1, lida em 01/01/2027 (openskin.dev): "free for public use", sem
chave, "commercial use is allowed", sem limite fixo. Os termos são um rascunho.
Medido no dia (`manutencao-vm` -> `medir-contagem`): 286 de 289 itens com
contagem, mediana 1,00 contra a nossa, e o ponto da nota igual em 273 de 273. O
defeito é a idade: metade tinha mais de 4 dias. Por isso ela só COMPLETA: preço e
vendas daqui entram apenas com menos de 24 h; a contagem, até
`fonte_csmarket._FILA_GUARDADA_H`. Sem chave e sem dado de ninguém no pedido.
"""
from __future__ import annotations

import logging
import time

import httpx

from lodout import tentativas
from lodout._ambiente import ambiente

_logger = logging.getLogger(__name__)

URL = "https://api.openskin.dev/v1/prices/batch"
_LOTE = 400
_TIMEOUT_S = 60.0


def ligado() -> bool:
    return str(ambiente("FONTE_ABERTA", "0")).strip() == "1"


def _pedir(nomes: "list[str]") -> dict:
    """Ponto único de rede (os testes trocam por um falso)."""
    r = httpx.post(URL, json={"items": nomes}, timeout=_TIMEOUT_S,
                   headers={"User-Agent": "curl/8"})
    r.raise_for_status()
    dados = r.json()
    return dados.get("data") or {} if isinstance(dados, dict) else {}


def contagens(nomes: "list[str]", agora: "float | None" = None) -> "dict[str, dict]":
    """{nome: {ask, bid, vendas_24h, ts, encomendas, encomendas_ts, anuncios}} em
    dólar, no formato de `fonte_steamdata.precos`, com a idade que vier: quem
    chama decide o que ainda serve. Vazio se desligada ou com falha."""
    from lodout.fonte_steamdata import _inteiro, _ts
    if not ligado():
        return {}
    agora = time.time() if agora is None else agora
    out: "dict[str, dict]" = {}
    for i in range(0, len(nomes), _LOTE):
        lote = nomes[i:i + _LOTE]
        try:
            dados = _pedir(lote)
        except (httpx.HTTPError, ValueError) as exc:
            _logger.warning("Fonte aberta falhou: %s", type(exc).__name__)
            break
        for nome in lote:
            s = (dados.get(nome) or {}).get("steam") if isinstance(dados.get(nome), dict) else None
            if not isinstance(s, dict) or s.get("currency") not in (None, "USD"):
                continue
            ts, n = _ts(s.get("updated_at")), _inteiro(s.get("buy_order_count"))
            ask, bid = _preco(s.get("ask")), _preco(s.get("bid"))
            if not ts or ts > agora + 3600 or not n or not ask or (bid and bid > ask):
                continue
            out[nome] = {"ask": ask, "bid": bid, "ts": ts, "mediana": None,
                         "vendas_24h": _inteiro(s.get("volume_24h")),
                         "encomendas": n, "encomendas_ts": ts,
                         "anuncios": _inteiro(s.get("sell_order_count"))}
    tentativas.registrar("aberta", bool(out), itens=len(out), pedidos=len(nomes))
    _logger.info("Fonte aberta: contagem de %d de %d itens", len(out), len(nomes))
    return out


def _preco(v) -> "float | None":
    """Já vem em dólar (e não em centavos, como na outra fonte)."""
    ok = isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0
    return float(v) if ok else None
