"""Endereço de perfil com nome (/id/seu-nome) -> SteamID64 (11/12).

Usa o ResolveVanityURL da API oficial da Steam (api.steampowered.com,
que segue respondendo do servidor; o bloqueio de 28/11 é no endereço de
inventário da Steam Community). A chave vem de `LODOUT_STEAM_WEB_API_KEY`
(segredo STEAM_WEB_API_KEY do GitHub, injetado pelo deploy.yml no web) e
é lida no momento da chamada.

Privacidade: nada é guardado. Nem o nome nem o SteamID64 resolvido vão
para disco, cache ou log; o log diz só o resultado e o tempo. A chave vai
na URL da chamada, então nenhuma mensagem de erro inclui a URL.
"""

from __future__ import annotations

import logging
import os
import re
import time

import httpx

log = logging.getLogger(__name__)

_URL = "https://api.steampowered.com/ISteamUser/ResolveVanityURL/v1/"
_TIMEOUT_S = 8.0

# Nome personalizado da Steam: letras, números, "_" e "-", de 2 a 32
# caracteres. Fora disso a Steam não teria esse perfil: responde "não
# achou" sem gastar chamada.
_NOME_RE = re.compile(r"^[A-Za-z0-9_-]{2,32}$")
_STEAMID64_RE = re.compile(r"^7656119\d{10}$")

OK = "ok"
NAO_ENCONTRADO = "nao_encontrado"
SEM_CHAVE = "sem_chave"
ERRO = "erro"


def _chave() -> str:
    return (os.environ.get("LODOUT_STEAM_WEB_API_KEY") or "").strip()


def nome_valido(nome: str) -> bool:
    return bool(nome) and bool(_NOME_RE.match(nome))


def resolver(nome: str) -> tuple[str, str | None]:
    """Devolve (resultado, steamid64). steamid64 só vem com OK."""
    if not nome_valido(nome):
        log.info("Perfil com nome: resultado=%s (formato, sem consulta)",
                 NAO_ENCONTRADO)
        return NAO_ENCONTRADO, None
    chave = _chave()
    if not chave:
        log.warning("Perfil com nome: resultado=%s", SEM_CHAVE)
        return SEM_CHAVE, None
    inicio = time.monotonic()
    try:
        resp = httpx.get(
            _URL,
            params={"key": chave, "vanityurl": nome, "url_type": 1},
            timeout=_TIMEOUT_S,
        )
        status = resp.status_code
        dados = resp.json() if status == 200 else {}
    except Exception as exc:  # rede, timeout, JSON: nunca expor a URL
        log.warning("Perfil com nome: resultado=%s (%s) em %.1fs", ERRO,
                    type(exc).__name__, time.monotonic() - inicio)
        return ERRO, None
    resposta = dados.get("response") if isinstance(dados, dict) else None
    resposta = resposta if isinstance(resposta, dict) else {}
    sucesso = resposta.get("success")
    steamid = str(resposta.get("steamid") or "")
    duracao = time.monotonic() - inicio
    if status == 200 and sucesso == 1 and _STEAMID64_RE.match(steamid):
        log.info("Perfil com nome: resultado=%s em %.1fs", OK, duracao)
        return OK, steamid
    if status == 200 and sucesso == 42:  # "No match"
        log.info("Perfil com nome: resultado=%s em %.1fs", NAO_ENCONTRADO,
                 duracao)
        return NAO_ENCONTRADO, None
    log.warning("Perfil com nome: resultado=%s (HTTP %s, success=%s) em "
                "%.1fs", ERRO, status, sucesso, duracao)
    return ERRO, None
