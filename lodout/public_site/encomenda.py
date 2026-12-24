"""Comprar por encomenda (pedido do usuário, 16/11).

Na Steam dá para comprar por encomenda: você diz quanto paga e espera
alguém vender por esse preço. Demora mais, mas o preço é você quem
escolhe. Aqui o site mostra:

- "encomende por até R$ X": o máximo a pagar para lucrar a meta da
  pessoa (20% sem login) revendendo pelo preço de hoje, já com a taxa
  (`portfolio.max_buy_price`). É conta com o preço de hoje, não previsão;
- a encomenda sugerida: R$ 0,01 acima da maior, só quando sobra dinheiro
  depois da taxa (24/12);
- a maior encomenda que já existe na Steam (`scan_engine._encomenda`).

Regras da Steam (FAQ oficial, help.steampowered.com, 61F0-72B7-9A18-C70B,
lidas em 24/12 depois do aviso do usuário: "a encomenda ela não é diária"):

- a encomenda não vence no fim do dia. Fica aberta até ser atendida, até a
  pessoa cancelar ou até a Steam cancelar (falta de saldo na carteira,
  mudança no item ou na conta). A Steam não informa prazo fixo;
- o valor é o MÁXIMO: se aparecer um anúncio mais barato, paga-se o menor;
- o total aberto pode chegar a 10x o saldo da carteira;
- se mais de uma encomenda serve para o mesmo anúncio, vale a MAIS ANTIGA,
  não a maior. O valor maior só alcança anúncios que as outras não pagam.

Por isso `pedidos` é um estoque de encomendas acumuladas, não a procura do
dia, e a sugestão traz `rever_abaixo`: ela segue aberta enquanto o preço muda.
"""
from __future__ import annotations

import math

from lodout import portfolio
from lodout.public_site import fmt

def info(preco_hoje: "float | None", dado_scan: "dict | None", meta: int) -> "dict | None":
    """Textos do bloco "Comprar por encomenda". None sem preço de hoje."""
    if not isinstance(preco_hoje, (int, float)) or preco_hoje <= 0:
        return None
    ate = round(portfolio.max_buy_price(float(preco_hoje), meta), 2)
    maior = (dado_scan or {}).get("maior")
    pedidos = (dado_scan or {}).get("pedidos")
    if isinstance(maior, (int, float)) and maior > 0:
        situacao = ("acima" if ate > maior + 0.005 else
                    "igual" if abs(ate - maior) <= 0.005 else "abaixo")
    else:
        maior, situacao = None, None
    return {
        "ate": ate,
        "ate_fmt": fmt.reais(ate),
        "copiar": f"{ate:.2f}".replace(".", ","),
        "meta": meta,
        "maior_fmt": fmt.reais(maior) if maior else None,
        "pedidos": pedidos if isinstance(pedidos, int) else None,
        "situacao": situacao,
    }


def _numero(v) -> "float | None":
    return float(v) if isinstance(v, (int, float)) and v > 0 else None


def liquido(preco: float) -> float:
    """O que sobra para quem vende por `preco`, em centavos inteiros e
    arredondado para baixo. Mesma taxa do resto do site (15% sobre o que o
    vendedor recebe), com o mínimo da Steam: R$ 0,01 em cada uma das duas
    taxas, que pesa nos itens de poucos centavos."""
    centavos = min(portfolio.net_proceeds(preco) * 100, preco * 100 - 2)
    return max(0, math.floor(centavos + 1e-6)) / 100


def venda_minima(valor: float) -> float:
    """Menor preço de venda, em centavos inteiros, que devolve `valor`
    depois da taxa: o inverso de `liquido`."""
    preco = math.floor(portfolio.break_even_price(valor) * 100) / 100
    while liquido(preco) < valor:
        preco = round(preco + 0.01, 2)
    return preco


def _maior(dado_scan: "dict | None") -> "float | None":
    return _numero((dado_scan or {}).get("maior"))


def sugestao(preco_hoje: "float | None", dado_scan: "dict | None") -> "dict | None":
    """Encomenda sugerida: R$ 0,01 acima da maior encomenda que já existe
    (escolha do usuário, 17/11: alcança anúncios que as outras não pagam), e SÓ
    quando revender pelo preço de hoje deixa sobra depois da taxa da Steam
    (24/12, pedido do usuário: "precisa ser vantajoso"). Em 24/12, a frente
    da fila dava prejuízo nos 20 itens do Top 20.

    `sobra` é a conta com o preço de HOJE, não previsão. Como a encomenda
    fica aberta, `rever_abaixo` é o menor preço de venda que ainda a paga:
    com o item abaixo dele, vale cancelar ou refazer. None sem preço, sem
    a fila ou quando não sobra nada (`sem_vantagem` diz até quanto
    compensaria)."""
    preco, maior = _numero(preco_hoje), _maior(dado_scan)
    if preco is None or maior is None:
        return None
    valor = round(maior + 0.01, 2)
    sobra = round(liquido(preco) - valor, 2)
    if sobra <= 0:
        return None
    pedidos = (dado_scan or {}).get("pedidos")
    rever = venda_minima(valor)
    return {
        "valor": valor,
        "rever_abaixo": rever,
        "rever_abaixo_fmt": fmt.reais(rever),
        "valor_fmt": fmt.reais(valor),
        "copiar": f"{valor:.2f}".replace(".", ","),
        "abaixo_pct": max(1, int(round(100 * (1 - valor / preco)))),
        "sobra": sobra,
        "sobra_fmt": fmt.reais(sobra),
        "sobra_pct": round(100 * sobra / valor, 1),
        "maior_fmt": fmt.reais(maior),
        "pedidos": int(pedidos) if isinstance(pedidos, (int, float)) else None,
    }


def sem_vantagem(preco_hoje: "float | None", dado_scan: "dict | None") -> "dict | None":
    """A fila é conhecida, mas a frente dela já passa do que compensa pagar:
    até quanto a encomenda sairia sem prejuízo, com a taxa. None quando há
    sugestão ou quando falta o preço ou a fila."""
    preco, maior = _numero(preco_hoje), _maior(dado_scan)
    if preco is None or maior is None or sugestao(preco_hoje, dado_scan):
        return None
    limite = liquido(preco)
    if limite <= 0:
        return None
    return {"limite": limite, "limite_fmt": fmt.reais(limite),
            "maior_fmt": fmt.reais(maior)}
