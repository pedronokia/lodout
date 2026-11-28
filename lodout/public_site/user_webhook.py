"""Configuração + dedup do webhook Discord pessoal da watchlist.

Reaproveita user_store (kind="webhook" pra URL, kind="webhook_enviado"
pro controle de "já mandei esse alerta recentemente") -- mesmo padrão
genérico por steamid/kind de portfolio/trades/watchlist.
"""
from __future__ import annotations

import time
from pathlib import Path

from lodout.public_site import user_store

_REENVIO_MIN_S = 3600.0  # não repete o mesmo alerta antes de 1h
_FALHA_BACKOFF_S = 300.0  # 5 min sem insistir se o webhook falhar (404/429/rede)
_CHAVE_BACKOFF = "__falha_ate__"


def _podar(enviados: object, agora: float) -> dict:
    """Mantém só timestamps ainda dentro da janela de dedup e o backoff futuro."""
    if not isinstance(enviados, dict):
        return {}
    out: dict[str, float] = {}
    for k, v in enviados.items():
        if not isinstance(k, str) or not isinstance(v, (int, float)):
            continue
        if k == _CHAVE_BACKOFF:
            if float(v) > agora:
                out[k] = float(v)
        elif (agora - float(v)) < _REENVIO_MIN_S:
            out[k] = float(v)
    return out


def get_webhook_url(steamid: str, path: "Path | str | None" = None) -> str:
    data = user_store.load_user_json(steamid, "webhook", {}, path=path)
    return data.get("url", "") if isinstance(data, dict) else ""


def set_webhook_url(steamid: str, url: str,
                    path: "Path | str | None" = None) -> None:
    user_store.save_user_json(steamid, "webhook", {"url": url.strip()}, path=path)


def deve_notificar(steamid: str, item_name: str,
                   path: "Path | str | None" = None,
                   now: "float | None" = None) -> bool:
    """True se esse item não foi notificado nos últimos `_REENVIO_MIN_S`
    segundos pra esse usuário -- evita reenviar o mesmo alerta toda vez
    que a página /conta/watchlist é recarregada."""
    agora = time.time() if now is None else now
    enviados = user_store.load_user_json(steamid, "webhook_enviado", {}, path=path)
    if not isinstance(enviados, dict):
        return True
    backoff = enviados.get(_CHAVE_BACKOFF)
    if isinstance(backoff, (int, float)) and agora < float(backoff):
        return False
    ultimo = enviados.get(item_name)
    return ultimo is None or (agora - ultimo) >= _REENVIO_MIN_S


def marcar_notificado(steamid: str, item_name: str,
                      path: "Path | str | None" = None,
                      now: "float | None" = None) -> None:
    agora = time.time() if now is None else now

    def _mut(atual):
        limpo = _podar(atual, agora)
        limpo[item_name] = agora
        return True, limpo, None

    user_store.update_user_json(steamid, "webhook_enviado", dict, _mut, path=path)


def reservar_notificacoes(steamid: str, item_names: list[str],
                          path: "Path | str | None" = None,
                          now: "float | None" = None) -> list[str]:
    """Seleciona e marca atomicamente os itens ainda elegíveis para envio.

    Retorna a lista (sem duplicatas, na ordem recebida) dos nomes que podem
    ser enviados agora. Se o webhook estiver em backoff após falha recente,
    devolve lista vazia sem reenviar."""
    agora = time.time() if now is None else now

    def _mut(atual):
        limpo = _podar(atual, agora)
        if agora < float(limpo.get(_CHAVE_BACKOFF) or 0.0):
            return False, limpo, []
        selecionados: list[str] = []
        vistos: set[str] = set()
        for nome in item_names:
            if not nome or nome in vistos or nome == _CHAVE_BACKOFF:
                continue
            vistos.add(nome)
            if nome not in limpo:
                selecionados.append(nome)
        if not selecionados:
            # Poda silenciosa só se havia lixo expirado
            precisa_podar = isinstance(atual, dict) and len(limpo) < len(atual)
            return precisa_podar, limpo, []
        for nome in selecionados:
            limpo[nome] = agora
        return True, limpo, selecionados

    _, selecionados = user_store.update_user_json(
        steamid, "webhook_enviado", dict, _mut, path=path)
    return selecionados


def registrar_falha(steamid: str, item_names: list[str],
                    path: "Path | str | None" = None,
                    now: "float | None" = None) -> None:
    """Desfaz a reserva dos itens que falharam e ativa backoff curto para não
    martelar um webhook quebrado/429 a cada recarregamento."""
    agora = time.time() if now is None else now

    def _mut(atual):
        limpo = _podar(atual, agora)
        for nome in item_names:
            limpo.pop(nome, None)
        limpo[_CHAVE_BACKOFF] = agora + _FALHA_BACKOFF_S
        return True, limpo, None

    user_store.update_user_json(steamid, "webhook_enviado", dict, _mut, path=path)
