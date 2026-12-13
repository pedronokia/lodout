"""Raridade da skin (cor da borda no ícone) + ícone/URL a partir de um
candidato bruto do scan.

Fatorado de server.py em 2026-11-07 pra uso também fora das rotas
principais (watchlist, trades) -- `_candidatos_filtrados` já calcula
isso pra home/ranking/comparar/item, mas watchlist/trades não passam
por ali (item persistido por usuário, não candidato do scan), então
cruzam pelo nome com o scan atual usando `icone_raridade`.
"""
from __future__ import annotations

from flask import url_for

# Cor de raridade da skin (linguagem visual nativa do CS2) -- achado
# 2026-11-06: a Steam já entrega `name_color` (hex) e `rarity_id` (enum
# estável). O CSP do site (`style-src 'self'`, sem inline) impede usar a
# cor direto no HTML, então mapeia pra classes fixas em style.css.
#
# CORREÇÃO 2026-11-07: a suposição original de que `name_color` dava
# dourado em facas/luvas/contraband era errada -- checado com uma
# requisição real (lodout.steam_api.get_market_page_data) numa Karambit
# e numas Sport Gloves de verdade: as duas vêm com name_color "eb4b4b" e
# rarity_id "Rarity_Ancient_Weapon"/"Rarity_Ancient" -- EXATAMENTE os
# mesmos valores de uma skin Covert comum. O dourado real do jogo vem da
# `quality_id` ("unusual", o prefixo ★), um campo separado que não tinha
# chegado até aqui -- sem a correção abaixo, toda faca/luva do site saía
# com borda vermelha (Covert) em vez de dourada. Contraband (ex. Howl)
# continua mapeado por via das dúvidas, mas não foi possível confirmar
# com um item real (a listing testada não trazia esse sinal).
_RARIDADE_POR_COR = {
    "b0c3d9": "consumer",
    "5e98d9": "industrial",
    "4b69ff": "milspec",
    "8847ff": "restricted",
    "d32ce6": "classified",
    "eb4b4b": "covert",
    "e4ae39": "dourado",
    "caad74": "dourado",
}
_RARIDADE_POR_ID = {
    "Rarity_Common_Weapon": "consumer",
    "Rarity_Uncommon_Weapon": "industrial",
    "Rarity_Rare_Weapon": "milspec",
    "Rarity_Mythical_Weapon": "restricted",
    "Rarity_Legendary_Weapon": "classified",
    "Rarity_Ancient_Weapon": "covert",
    "Rarity_Contraband": "dourado",
}

# Rótulo da borda de raridade pro atributo `title` (achado 2026-11-07: a
# borda colorida não tinha nenhuma explicação na tela -- quem não manja
# das cores oficiais do CS2 via só uma borda sem significado).
# 2026-11-15: nomes em português, exatamente os da Steam em pt-BR
# (conferidos no filtro do Mercado, /market/appfilters/730?l=brazilian:
# Classified = "Secreto", Covert = "Oculto"), com a cor ao lado. O
# glossário traz o nome em inglês para quem joga com o jogo em inglês.
_RARIDADE_LABELS = {
    "consumer": "Nível Consumidor (cinza)",
    "industrial": "Nível Industrial (azul claro)",
    "milspec": "Nível Militar (azul)",
    "restricted": "Restrito (roxo)",
    "classified": "Secreto (rosa)",
    "covert": "Oculto (vermelho)",
    "dourado": "Item especial — faca, luva ou contrabando (dourado)",
}


def raridade_suffix(item: dict) -> str:
    # Checa ANTES do mapa de cor/raridade comum -- facas e luvas têm
    # name_color/rarity_id iguais aos de uma skin Covert, só a
    # quality_id ("unusual") distingue (ver comentário acima do mapa).
    if item.get("quality_id") == "unusual":
        return "dourado"
    nome_cor = (item.get("name_color") or "").strip().lower()
    if nome_cor in _RARIDADE_POR_COR:
        return _RARIDADE_POR_COR[nome_cor]
    rid = item.get("rarity_id")
    if rid in _RARIDADE_POR_ID:
        return _RARIDADE_POR_ID[rid]
    return ""


def raridade_classe(item: dict) -> str:
    suf = raridade_suffix(item)
    return "raridade-" + suf if suf else ""


def raridade_titulo(item: dict) -> str:
    suf = raridade_suffix(item)
    return "Raridade: " + _RARIDADE_LABELS[suf] if suf else ""


# Nome curto da raridade para a etiqueta do cartão e do destaque (12/12,
# identidade visual). Nomes da Steam em pt-BR; em inglês, os do jogo.
# Tradução própria aqui: no dicionário geral "Secreto"/"Oculto" já são
# selos das recompensas, com outro sentido.
_RARIDADE_CURTA = {
    "consumer": ("Consumidor", "Consumer"),
    "industrial": ("Industrial", "Industrial"),
    "milspec": ("Militar", "Mil-Spec"),
    "restricted": ("Restrito", "Restricted"),
    "classified": ("Secreto", "Classified"),
    "covert": ("Oculto", "Covert"),
    "dourado": ("Especial", "Special"),
}


def _cinza_de_container(suf: str, nome: str) -> bool:
    """No jogo, o cinza vale para armas "Consumidor" e para caixas, cápsulas
    e pacotes "Nível Básico" (Base Grade): mesma cor, nomes diferentes."""
    if suf != "consumer" or not nome:
        return False
    from lodout import cases
    return cases.is_container(nome)


def raridade_curta(classe: "str | None", nome: str = "") -> str:
    """'raridade-covert' -> 'Oculto' ('Covert' em inglês); '' se não houver.
    Com o nome do item, caixa/cápsula cinza vira 'Básico' ('Base Grade')."""
    suf = (classe or "").removeprefix("raridade-")
    par = _RARIDADE_CURTA.get(suf)
    if not par:
        return ""
    if _cinza_de_container(suf, nome):
        par = ("Básico", "Base Grade")
    from lodout.public_site import i18n
    return par[1] if i18n.ingles() else par[0]


def raridade_cinza_basico(classe: "str | None", nome: str = "") -> str:
    """Classe extra ' raridade-basico' para a caixa/cápsula cinza (13/12,
    pedido do usuário: "Básico e Consumidor com tons distinguíveis"). A cor
    do jogo é a mesma; o tom do Básico é só um cinza neutro no cartão."""
    suf = (classe or "").removeprefix("raridade-")
    return " raridade-basico" if _cinza_de_container(suf, nome) else ""


def raridade_titulo_exibido(classe: "str | None", titulo: str, nome: str = "") -> str:
    """Título (dica) da etiqueta, em português; corrige o cinza de container."""
    suf = (classe or "").removeprefix("raridade-")
    if _cinza_de_container(suf, nome):
        return "Raridade: Nível Básico (cinza)"
    return titulo or ""


def legenda_raridade() -> list:
    """As 7 raridades, na ordem (cinza -> dourado), pro popover de legenda
    perto da tabela -- lê de `_RARIDADE_LABELS` em vez de duplicar a
    lista à mão num template, pra nunca dessincronizar do mapeamento
    real usado nos ícones."""
    return [{"classe": "raridade-" + suf, "titulo": label}
            for suf, label in _RARIDADE_LABELS.items()]


def icone_raridade(raw: "dict | None") -> dict:
    """icon_url (2x incluso) + classe/título de raridade a partir de um
    candidato bruto do scan (campos `icon`/`name_color`/`rarity_id`).

    `raw=None` (item fora do scan atual, ou ainda não há scan) cai no
    mesmo "sem imagem"/sem borda que index.html já trata -- não quebra
    a página de quem chama.
    """
    raw = raw or {}
    icon = raw.get("icon")
    icon_url = url_for("icone_cache", hash_icone=icon, v=3) if icon else None
    # 384px (2x de 192) pro srcset "2x" -- mesma correção de server.py
    # _candidatos_filtrados (2026-11-08): icon_url_2x não pode ser cópia
    # do icon_url de 192px, senão o srcset nunca entrega imagem mais nítida.
    icon_url_2x = (
        url_for("icone_cache", hash_icone=icon, v=3, tam=384)
        if icon else None)
    return {
        "icon_url": icon_url,
        "icon_url_2x": icon_url_2x,
        "raridade_classe": raridade_classe(raw),
        "raridade_titulo": raridade_titulo(raw),
    }


def cor_da_raridade(suf: str) -> "str | None":
    """Uma cor (name_color) que `raridade_suffix` reconhece como `suf` --
    pra montar um item a partir do catálogo, que guarda só o sufixo."""
    for cor, s in _RARIDADE_POR_COR.items():
        if s == suf:
            return cor
    return None


def completar_com_catalogo(por_nome: dict, nomes: "list[str]") -> dict:
    """Devolve `por_nome` ({nome: item bruto}) com imagem e cor de
    raridade do catálogo do Mercado para os nomes que não têm imagem.
    Leitura local, sem rede. Usado na watchlist e nos trades, que
    mostram itens fora da coleta (2026-11-15)."""
    faltam = [n for n in nomes if not (por_nome.get(n) or {}).get("icon")]
    if not faltam:
        return por_nome
    from lodout.public_site import catalogo
    meta = catalogo.metadados(faltam)
    saida = dict(por_nome)
    for n in faltam:
        m = meta.get(n)
        if not m or not m.get("icon"):
            continue
        base = dict(saida.get(n) or {})
        base["icon"] = m["icon"]
        if not base.get("name_color") and not base.get("rarity_id"):
            cor = cor_da_raridade(m.get("raridade") or "")
            if cor:
                base["name_color"] = cor
        saida[n] = base
    return saida

