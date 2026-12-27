"""Ficha (aba, raridade e imagem) do item novo do catálogo (27/12/2026).

Por quê: com a varredura da Steam parada desde 26/11, item novo entra pela
lista de preços do dia (`catalogo.inserir_novos`), que só traz nome e preço.
Sem saber a aba, o item ficava de fora: em 27/12 eram 738 nomes por dia.

Fonte: ByMykel/CSGO-API (licença MIT, lida em 27/12), JSON gerado dos arquivos
do jogo e publicado no GitHub, sem chave. Conferido no mesmo dia: os 738 nomes
têm ficha e imagem ali. O site não nomeia a fonte.

Só baixa quando há nome sem ficha, e só o arquivo que o tipo do nome pede. O
de skins tem ~35 MB (1,3 MB na rede), então a leitura é por partes: um objeto
por vez, sem carregar o arquivo inteiro na memória do worker. Se os nomes já
foram procurados e o arquivo não mudou (ETag), nada é lido de novo.

Agente, chaveiro, emblema, música, broche e Zeus não têm aba no site: seguem
de fora, contados em `sem_categoria`.
"""
from __future__ import annotations

import codecs
import json
import logging
import re
import time
from pathlib import Path
from typing import Iterable, Iterator

import httpx

from lodout import _paths
from lodout._ambiente import ambiente

_logger = logging.getLogger(__name__)

_BASE = "https://raw.githubusercontent.com/ByMykel/CSGO-API/main/public/api/en/"
_ARQ_SKINS = "skins_not_grouped.json"
_ARQ_ADESIVOS = "stickers.json"
_ARQ_CAIXAS = "crates.json"
_TIMEOUT_S = 60.0
_PRAZO_S = 300.0           # por arquivo, já com a VM lenta
_BUFFER_MAX = 8_000_000    # um objeto maior que isto = arquivo fora do formato

_ABA_POR_TIPO = {
    "csgo_inventory_weapon_category_rifles": "Rifles",
    "csgo_inventory_weapon_category_pistols": "Pistolas",
    "csgo_inventory_weapon_category_smgs": "SMGs",
    "sfui_invpanel_filter_melee": "Facas",
    "sfui_invpanel_filter_gloves": "Luvas",
}
# O jogo junta escopetas e metralhadoras em "Heavy"; o site separa.
_ABA_PESADAS = {
    "MAG-7": "Escopetas", "Nova": "Escopetas", "Sawed-Off": "Escopetas",
    "XM1014": "Escopetas", "M249": "Metralhadoras", "Negev": "Metralhadoras",
}
# O mesmo endereço de imagem que a Steam usa no Mercado; o site guarda o final.
_IMAGEM_RE = re.compile(
    r"https://community\.[a-z.]*steamstatic\.com/economy/image/([A-Za-z0-9_-]{40,400})")
_COR_RE = re.compile(r"#?([0-9a-fA-F]{6})")


def ligado() -> bool:
    return (ambiente("FICHAS_ITENS") or "").strip().lower() in ("1", "true", "sim")


def _arq_estado() -> Path:
    return _paths.DATA_DIR / "fichas_itens.json"


def _stream(url: str, **kw):
    """Ponto único de rede (os testes trocam por um falso)."""
    return httpx.stream("GET", url, **kw)


def arquivo_do_nome(nome: str) -> "str | None":
    """Qual arquivo pode ter a ficha deste nome (None = tipo sem aba)."""
    if nome.startswith("Sticker | "):
        return _ARQ_ADESIVOS
    if "Zeus x27" in nome:
        return None
    if nome.startswith("★") or re.search(
            r" \((Factory New|Minimal Wear|Field-Tested|Well-Worn|Battle-Scarred)\)$", nome):
        return _ARQ_SKINS
    if nome.endswith(" Case") or "Capsule" in nome or "Souvenir Package" in nome:
        return _ARQ_CAIXAS
    return None


def objetos(partes: "Iterable[bytes]") -> "Iterator[dict]":
    """Os objetos de uma lista JSON que chega em pedaços, um por vez."""
    leitor = json.JSONDecoder()
    texto = codecs.getincrementaldecoder("utf-8")()
    buf, comecou = "", False
    for parte in partes:
        buf += texto.decode(parte)
        if not comecou:
            buf = buf.lstrip()
            if not buf:
                continue
            if buf[0] != "[":
                raise ValueError("arquivo de fichas fora do formato")
            buf, comecou = buf[1:], True
        pos = 0
        while True:
            while pos < len(buf) and buf[pos] in " \t\r\n,":
                pos += 1
            if pos >= len(buf):
                break
            if buf[pos] == "]":
                return
            try:
                obj, pos = leitor.raw_decode(buf, pos)
            except ValueError:
                break       # objeto ainda incompleto: espera o próximo pedaço
            if isinstance(obj, dict):
                yield obj
        buf = buf[pos:]
        if len(buf) > _BUFFER_MAX:
            raise ValueError("arquivo de fichas fora do formato")
    raise ValueError("arquivo de fichas cortado no meio")


def ficha(obj: dict, arquivo: str) -> "dict | None":
    """{"categoria", "cor", "icon"} de um objeto; None se não tem aba."""
    from lodout.public_site import catalogo
    nome = obj.get("market_hash_name")
    if not nome:
        return None
    if arquivo == _ARQ_ADESIVOS:
        categoria = "Adesivos"
    elif arquivo == _ARQ_CAIXAS:
        categoria = catalogo.categoria_do_item("Caixas e cápsulas", nome)
    else:
        categoria = (_ABA_POR_TIPO.get((obj.get("category") or {}).get("id"))
                     or _ABA_PESADAS.get((obj.get("weapon") or {}).get("name")))
    if not categoria:
        return None
    imagem = _IMAGEM_RE.fullmatch(str(obj.get("image") or ""))
    cor = _COR_RE.fullmatch(str((obj.get("rarity") or {}).get("color") or ""))
    return {"categoria": categoria,
            "cor": cor.group(1).lower() if cor else None,
            "icon": imagem.group(1) if imagem else None}


def _procurar(arquivo: str, nomes: "set[str]", etag: "str | None") -> "tuple[dict, str | None]":
    """({nome: ficha}, etag). Com `etag`, arquivo igual devolve ({}, etag)."""
    achadas: "dict[str, dict]" = {}
    limite = time.monotonic() + _PRAZO_S
    with _stream(_BASE + arquivo, timeout=_TIMEOUT_S, follow_redirects=True,
                 headers={"If-None-Match": etag} if etag else {}) as resp:
        if resp.status_code == 304:
            return {}, etag
        resp.raise_for_status()
        for obj in objetos(resp.iter_bytes()):
            if time.monotonic() > limite:
                raise TimeoutError("leitura das fichas passou do prazo")
            nome = obj.get("market_hash_name")
            # Doppler e afins: o mesmo nome aparece 1x por fase; vale a primeira.
            if nome in nomes and nome not in achadas:
                f = ficha(obj, arquivo)
                if f:
                    achadas[nome] = f
                    if len(achadas) == len(nomes):
                        break
        return achadas, resp.headers.get("etag")


def buscar(nomes: "Iterable[str]") -> "dict[str, dict]":
    """Fichas dos nomes pedidos. Falha de rede ou formato: sem ficha, sem erro
    (o item espera o próximo dia, como antes)."""
    if not ligado():
        return {}
    por_arquivo: "dict[str, set[str]]" = {}
    for nome in nomes:
        arquivo = arquivo_do_nome(nome)
        if arquivo:
            por_arquivo.setdefault(arquivo, set()).add(nome)
    if not por_arquivo:
        return {}
    estado = _paths.load_json_record(_arq_estado(), {})
    estado = estado if isinstance(estado, dict) else {}
    saida: "dict[str, dict]" = {}
    for arquivo, pedidos in por_arquivo.items():
        antes = estado.get(arquivo)
        antes = antes if isinstance(antes, dict) else {}
        repetido = pedidos <= set(antes.get("sem_ficha") or [])
        try:
            achadas, etag = _procurar(arquivo, pedidos,
                                      antes.get("etag") if repetido else None)
        except Exception as e:
            _logger.warning("fichas: %s falhou (%s)", arquivo, type(e).__name__)
            continue
        saida.update(achadas)
        estado[arquivo] = {"etag": etag, "ts": time.time(), "achadas": len(achadas),
                           "sem_ficha": sorted(pedidos - set(achadas))}
    _paths.atomic_write_text(_arq_estado(), json.dumps(estado, ensure_ascii=False))
    _logger.info("fichas: %d de %d nomes", len(saida),
                 sum(len(p) for p in por_arquivo.values()))
    return saida
