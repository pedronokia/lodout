"""Caixa do dia (02/01/2027, ideia do usuário): algo de graça que chame.

O que vem dentro é fato, e não prêmio: o bônus que uma loja parceira já dá e
duas skins escolhidas pelos dados guardados. Não há sorteio: a Lei 5.768/1971
pede autorização para distribuir prêmio, e ela só sai para pessoa jurídica
(perguntas da Secretaria de Prêmios e Apostas, gov.br/fazenda, lidas em
02/01/2027). Quem abre no mesmo dia vê a mesma caixa.
"""
from __future__ import annotations

import hashlib
import time

from lodout import recommendations

# Bônus da Tradeit para conta nova aberta por link de indicação: 5% da primeira
# troca, até US$ 5 (cheio a partir de US$ 100), pago depois que ela termina. Só
# na página de trocas; compra na loja e recarga da loja não contam. Fonte:
# support.tradeit.gg/en/articles/8266955, lida em 02/01/2027. Releia de vez em
# quando: se ela tirar o bônus, tire daqui.
LOJA_DO_BONUS = "tradeit"

DESCONTO_MIN, DESCONTO_MAX = 8, 40     # acima disso, desconfie do preço
PRECO_MIN, BARATA_MAX = 10.0, 10.0
NOTA_BOA = 70
_FILA = 15


def dia(agora: "float | None" = None) -> str:
    """O dia em Brasília, que não tem horário de verão."""
    return time.strftime("%Y-%m-%d", time.gmtime((agora or time.time()) - 3 * 3600))


def _arma(nome: str) -> str:
    """"StatTrak™ AK-47 | Redline (Field-Tested)" -> "AK-47"."""
    return nome.split(" | ")[0].replace("★", "").replace("StatTrak™", "").strip()


def _do_dia(itens: "list[dict]", hoje: str) -> "dict | None":
    """Um dos itens, o mesmo o dia inteiro enquanto ele seguir na lista."""
    return max(itens, default=None, key=lambda c: hashlib.sha256(
        f"{hoje}|{c['name']}".encode()).hexdigest())


def skins(candidatos: "list[dict]") -> "list[dict]":
    """Só skins, com preço, sem alerta de alta e com todos os dados da nota."""
    return [c for c in candidatos
            if " | " in c["name"] and not c.get("is_container")
            and not c["name"].startswith(("Sticker", "Souvenir"))
            and (c.get("price") or 0) > 0
            and (c.get("pump_risk") or {}).get("level", "low") == "low"
            and not recommendations.faltas_da_nota(c)]


def mais_barata_fora(itens: "list[dict]", lojas: "dict[str, list[dict]]",
                     hoje: str) -> "dict | None":
    """Uma skin que custa menos numa parceira do que na Steam. A escolha olha
    só o tamanho da diferença, nunca a comissão da loja."""
    boas = []
    for c in itens:
        linhas = lojas.get(c["name"]) or []
        if (c["price"] >= PRECO_MIN and linhas and linhas[0]["slug"]
                and DESCONTO_MIN <= -linhas[0]["pct"] <= DESCONTO_MAX):
            boas.append({**c, "loja": linhas[0]})
    boas.sort(key=lambda c: (c["loja"]["pct"], c["name"]))
    return _do_dia(boas[:_FILA], hoje)


def boa_e_barata(itens: "list[dict]", hoje: str, fora: "str | None" = None) -> "dict | None":
    """Uma skin de R$ 1 a R$ 10 entre as de maior nota, sempre de outra arma que
    não a de `fora` (pedido do usuário, 02/01/2027)."""
    boas = [c for c in itens if 1 <= c["price"] <= BARATA_MAX
            and (c.get("score") or 0) >= NOTA_BOA and _arma(c["name"]) != _arma(fora or "")]
    boas.sort(key=lambda c: (-c["score"], c["name"]))
    return _do_dia(boas[:_FILA], hoje)
