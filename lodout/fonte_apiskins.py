"""Último recurso da coleta (01/01/2027, pedido do usuário: só fonte grátis): o menor
anúncio e a maior encomenda da Steam do item que NENHUMA outra fonte trouxe no dia.
Liga com `LODOUT_RESERVA_APISKINS=1` no worker e a chave em `LODOUT_APISKINS_KEY`.

API Skins, plano grátis, lido em 01/01/2027 (apiskins.com/api-docs e /terms): sem cartão,
100 consultas a cada 30 dias, até 100 itens por consulta; permite o uso em site próprio
e proíbe revender os dados como lista de preços. Por isso só fica guardado o que foi
pedido, por pouco tempo, e a API pública do site não diz a fonte.

Medido no dia (`manutencao-vm` -> `simular-apiskins`, 30 itens fora do catálogo): erro da
nota 4,5 pontos contra 6,4 com o dado do dia anterior; erro do preço 2,2% contra 5,8%.
Onde o catálogo já cobre, não melhora: por isso ela só recebe o que faltou.

Ela não traz quantidade (à venda, encomendas, vendas), que vem do que já guardamos, nem a hora
da conferência, só a da última MUDANÇA de preço. Se quase nenhum preço mudou em 24 h, a
fonte está parada e a resposta inteira é descartada.
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import httpx

from lodout import _paths, tentativas
from lodout._ambiente import ambiente

_logger = logging.getLogger(__name__)

URL = "https://api.apiskins.com/v1/{}/batch"
_LOTE = 100
_JANELA_S = 30 * 86400
LIMITE_30_DIAS = 90      # o grátis dá 100; a folga é dos testes feitos à mão
_REUSA_H = 12.0          # a coleta refeita no mesmo dia não gasta de novo
_VIVA_FRACAO = 0.1
_TIMEOUT_S = 40.0


def _arq() -> Path:
    return _paths.DATA_DIR / "apiskins" / "estado.json"


def _ler() -> dict:
    dados = _paths.load_json_record(_arq(), {})
    return dados if isinstance(dados, dict) else {}


def _gravar(estado: dict) -> None:
    _arq().parent.mkdir(parents=True, exist_ok=True)
    _paths.atomic_write_text(_arq(), json.dumps(estado, ensure_ascii=False))


def _chave() -> str:
    return str(ambiente("APISKINS_KEY", "")).strip()


def ligado() -> bool:
    return str(ambiente("RESERVA_APISKINS", "0")).strip() == "1" and bool(_chave())


def usadas(estado: dict, agora: float) -> "list[float]":
    return [t for t in estado.get("consultas") or [] if agora - t < _JANELA_S]


def _pedir(rota: str, nomes: "list[str]") -> list:
    """Ponto único de rede (os testes trocam por um falso)."""
    r = httpx.post(URL.format(rota), timeout=_TIMEOUT_S, headers={"X-API-KEY": _chave()},
                   json={"market_hash_names": nomes, "providers": ["steam"]})
    r.raise_for_status()
    dados = r.json()
    return dados if isinstance(dados, list) else []


def _steam(itens: list, campo: str) -> "dict[str, dict]":
    out = {}
    for x in itens:
        for o in (x.get(campo) or []) if isinstance(x, dict) else []:
            preco = o.get("price") if isinstance(o, dict) and o.get("provider") == "steam" else None
            if isinstance(preco, (int, float)) and not isinstance(preco, bool) and preco > 0:
                out[x.get("market_hash_name")] = o
    return out


def precos(nomes: "list[str]", agora: "float | None" = None) -> "dict[str, dict]":
    """{nome: {ask, bid, ts, ...}} em dólar, no formato de `fonte_steamdata.precos`.
    Vazio se desligada, sem cota, parada ou com falha. Nunca levanta erro de rede."""
    agora = time.time() if agora is None else agora
    nomes = list(dict.fromkeys(nomes))
    if not nomes or not ligado():
        return {}
    estado = _ler()
    guardado = estado.get("itens") or {}
    if agora - float(estado.get("ts") or 0) < _REUSA_H * 3600:
        return {n: guardado[n] for n in nomes if n in guardado}
    lotes = [nomes[i:i + _LOTE] for i in range(0, len(nomes), _LOTE)]
    consultas = usadas(estado, agora)
    if len(consultas) + 2 * len(lotes) > LIMITE_30_DIAS:
        tentativas.registrar("terceira", False, motivo="sem cota", em_30_dias=len(consultas))
        return {}
    anuncios, encomendas, motivo = {}, {}, None
    try:
        for lote in lotes:
            for rota, destino in (("offers", anuncios), ("orders", encomendas)):
                consultas.append(agora)  # a falha também conta: nunca passar da cota
                destino.update(_steam(_pedir(rota, lote), rota))
    except (httpx.HTTPError, ValueError) as exc:
        # Só o tipo e o código: o texto do erro pode trazer o endereço.
        codigo = getattr(getattr(exc, "response", None), "status_code", None)
        motivo = f"HTTP {codigo}" if codigo else type(exc).__name__
    mudou = [o["changed_ms"] / 1000 for o in (*anuncios.values(), *encomendas.values())
             if isinstance(o.get("changed_ms"), (int, float))]
    if not motivo and sum(agora - t < 86400 for t in mudou) < max(1, _VIVA_FRACAO * len(mudou)):
        motivo = "parada"
    itens = {} if motivo else {
        n: {"ask": float(o["price"]), "bid": float(encomendas[n]["price"]), "ts": agora,
            "mediana": None, "vendas_24h": None, "origem": "terceira"}
        for n, o in anuncios.items()
        if n in encomendas and encomendas[n]["price"] <= o["price"]}
    _gravar({"consultas": consultas, **({"ts": agora, "itens": itens} if itens else {})})
    tentativas.registrar("terceira", bool(itens), itens=len(itens), pedidos=len(nomes),
                         em_30_dias=len(consultas), **({"motivo": motivo} if motivo else {}))
    _logger.info("Terceira fonte: %d de %d itens%s", len(itens), len(nomes),
                 f" ({motivo})" if motivo else "")
    return itens
