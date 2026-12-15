"""Guias vivos em pt-BR (e EN) com listas filtradas do último scan para
busca orgânica (Google) e consulta rápida. Zero chamada à Steam: lê apenas
os candidatos já avaliados no último scan em disco."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GuiaDef:
    slug: str
    titulo: str
    titulo_seo: str
    descricao: str
    introducao: str
    link_filtro: dict


GUIAS: tuple[GuiaDef, ...] = (
    GuiaDef(
        slug="caixas-descontinuadas",
        titulo="Caixas descontinuadas para acompanhar",
        titulo_seo="Caixas descontinuadas de Counter-Strike 2 para acompanhar — Lodout",
        descricao="Lista atualizada de caixas descontinuadas e aposentadas de Counter-Strike 2 com preço no Mercado da Steam, ano de retirada e nota explicada.",
        introducao="Caixas descontinuadas deixam de cair com frequência normal no jogo, mantendo a oferta limitada ao que já existe nos inventários e no Mercado da Steam. Abaixo estão as caixas descontinuadas acompanhadas pelo Lodout hoje, ordenadas pela nota.",
        link_filtro={"categoria": "Caixas"},
    ),
    GuiaDef(
        slug="skins-baratas-liquidez",
        titulo="Skins baratas com boa liquidez",
        titulo_seo="Skins baratas de Counter-Strike 2 com boa liquidez — Lodout",
        descricao="Skins de Counter-Strike 2 até R$ 25 com liquidez moderada ou alta no Mercado da Steam, com preço, nota e motivos atualizados.",
        introducao="Itens baratos com boa liquidez costumam ser mais fáceis de comprar e revender no Mercado da Steam sem ficar preso na fila. Esta lista reúne skins até R$ 25 com liquidez moderada ou melhor no último levantamento.",
        link_filtro={"preco_max": 25, "liquidez_min": "moderado"},
    ),
    GuiaDef(
        slug="alta-liquidez",
        titulo="Itens com maior liquidez hoje",
        titulo_seo="Skins e caixas de Counter-Strike 2 com maior liquidez — Lodout",
        descricao="Skins, caixas e cápsulas de Counter-Strike 2 com maior liquidez no Mercado da Steam hoje, ordenados pela nota explicada do Lodout.",
        introducao="Liquidez mede a facilidade de encontrar compradores ativos perto do menor anúncio. Itens marcados como Líquido ou Muito líquido têm giro mais rápido no ritmo atual do Mercado da Steam.",
        link_filtro={"liquidez_min": "liquido"},
    ),
    GuiaDef(
        slug="melhores-rifles",
        titulo="Rifles mais bem avaliados hoje",
        titulo_seo="Melhores rifles de Counter-Strike 2 por nota hoje — Lodout",
        descricao="AK-47, M4A1-S, M4A4, AWP e outros rifles de Counter-Strike 2 com as maiores notas hoje no Lodout, com preço na Steam e explicação de cada ponto.",
        introducao="Rifles como AK-47, M4A1-S, M4A4 e AWP concentram grande parte da procura no Counter-Strike 2. Veja os rifles com maior pontuação hoje (uma variante principal por skin), sempre com o motivo detalhado da nota.",
        link_filtro={"categoria": "Rifles"},
    ),
    GuiaDef(
        slug="mais-baratos-fora-da-steam",
        titulo="Mais baratos fora da Steam hoje",
        titulo_seo="Skins de Counter-Strike 2 mais baratas fora da Steam — Lodout",
        descricao="Skins e caixas de Counter-Strike 2 com menor preço anunciado em lojas parceiras em comparação ao Mercado da Steam hoje, com nota e diferença percentual.",
        introducao="Algumas skins aparecem anunciadas abaixo do menor preço do Mercado da Steam em lojas externas. Abaixo estão os itens acompanhados hoje com maior diferença de preço em lojas parceiras — sempre considerando que taxas, câmbio e a trava de 7 dias na troca podem alterar o custo final.",
        link_filtro={},
    ),
    GuiaDef(
        slug="abaixo-da-media",
        titulo="Itens abaixo da média recente",
        titulo_seo="Skins e caixas de Counter-Strike 2 abaixo da média recente — Lodout",
        descricao="Skins, caixas e cápsulas de Counter-Strike 2 negociados abaixo da média recente de preço no Mercado da Steam, com nota explicada e desvio percentual.",
        introducao="Quando um item negocia abaixo da sua própria média dos últimos 15 a 30 dias, o preço atual destoa do padrão recente. Esta lista reúne os itens acompanhados hoje que estão abaixo da média recente, ordenados pela nota — sem promessa de recuperação.",
        link_filtro={},
    ),
    GuiaDef(
        slug="em-alta-recente",
        titulo="Itens em alta nos últimos dias",
        titulo_seo="Skins e caixas de Counter-Strike 2 em alta nos últimos dias — Lodout",
        descricao="Skins, caixas e cápsulas de Counter-Strike 2 com tendência de alta recente no Mercado da Steam e boa pontuação objetiva hoje no Lodout.",
        introducao="Tendência de alta indica que o preço recente vem subindo em relação à janela anterior. Abaixo estão os itens com tendência de alta e melhor nota hoje no Lodout — lembre-se de conferir liquidez e histórico antes de qualquer decisão.",
        link_filtro={},
    ),
    GuiaDef(
        slug="perto-da-buff163",
        titulo="Mais próximos da referência global hoje",
        titulo_seo="Skins de Counter-Strike 2 na Steam mais próximas da referência global — Lodout",
        descricao="Itens de Counter-Strike 2 negociados no Mercado da Steam com o menor prêmio em relação à referência global de liquidez hoje, com nota e diferença percentual.",
        introducao="No Mercado da Steam, skins costumam custar acima da referência global de liquidez. Abaixo estão os itens acompanhados hoje (dentro da faixa normal da Steam) cuja diferença entre a Steam e a referência global está mais baixa — apenas comparação objetiva, sem promessa de lucro.",
        link_filtro={},
    ),
)

GUIAS_POR_SLUG: dict[str, GuiaDef] = {g.slug: g for g in GUIAS}

_CATS_NAO_SKIN = frozenset({"Caixas", "Cápsulas", "Cápsulas de autógrafo"})
_LIQ_BOA = frozenset({"moderado", "liquido", "muito_liquido"})
_LIQ_ALTA = frozenset({"liquido", "muito_liquido"})


def _eh_descontinuada(item: dict) -> bool:
    rotulo = (item.get("case_label") or "").lower()
    return bool(
        item.get("descontinuada")
        or item.get("case_retired_at")
        or "descontinuada" in rotulo
        or "aposentada" in rotulo
    )


def filtrar_itens(slug: str, candidatos: "list[dict]", limite: int = 30) -> list[dict]:
    """Filtra candidatos (já sem risco alto e ordenados por nota) para o guia."""
    if slug == "caixas-descontinuadas":
        out = [c for c in candidatos if c.get("category") == "Caixas" and _eh_descontinuada(c)]
    elif slug == "skins-baratas-liquidez":
        out = [
            c for c in candidatos
            if c.get("category") not in _CATS_NAO_SKIN
            and c.get("price") is not None and float(c["price"]) <= 25.0
            and ((c.get("liquidity_depth") or {}).get("band") in _LIQ_BOA)
        ]
        # Fallback honesto se a coleta momentaneamente não trouxe profundidade de liquidez
        if not out:
            out = [
                c for c in candidatos
                if c.get("category") not in _CATS_NAO_SKIN
                and c.get("price") is not None and float(c["price"]) <= 25.0
            ]
    elif slug == "alta-liquidez":
        out = [
            c for c in candidatos
            if (c.get("liquidity_depth") or {}).get("band") in _LIQ_ALTA
        ]
        if not out:
            out = [
                c for c in candidatos
                if (c.get("liquidity_depth") or {}).get("band") in _LIQ_BOA
            ]
    elif slug == "melhores-rifles":
        out = [c for c in candidatos if c.get("category") == "Rifles"]
    elif slug == "abaixo-da-media":
        def _z(c: dict) -> float:
            zs = c.get("zscore")
            return float(zs["z"]) if isinstance(zs, dict) and zs.get("z") is not None else 0.0

        def _abaixo(c: dict) -> bool:
            zs = c.get("zscore")
            if not isinstance(zs, dict):
                return False
            mean = zs.get("mean")
            price = c.get("price")
            z = zs.get("z")
            if price and mean and float(mean) > 0 and float(price) <= float(mean) * 0.97:
                return True
            return z is not None and float(z) <= -0.5

        out = [c for c in candidatos if _abaixo(c)]
        out.sort(key=lambda c: (-(c.get("score") or 0), _z(c)))
    elif slug == "em-alta-recente":
        def _z_hi(c: dict) -> float:
            zs = c.get("zscore")
            return float(zs["z"]) if isinstance(zs, dict) and zs.get("z") is not None else 0.0

        out = [
            c for c in candidatos
            if c.get("trend_code") == "rising" and (c.get("score") or 0) >= 60
        ]
        if not out:
            out = [c for c in candidatos if c.get("trend_code") == "rising"]
        out.sort(key=lambda c: (-(c.get("score") or 0), -_z_hi(c)))
    else:
        out = []
    return out[:limite]
