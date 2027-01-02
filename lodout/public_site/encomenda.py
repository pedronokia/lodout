"""Comprar por encomenda (pedido do usuário, 16/11).

Na Steam dá para comprar por encomenda: você diz quanto paga e espera
alguém vender por esse preço. Demora mais, mas o preço é você quem
escolhe. Aqui o site mostra:

- "encomende por até R$ X": o máximo a pagar para lucrar a meta da
  pessoa (20% sem login) revendendo pelo preço de hoje, já com a taxa
  (`portfolio.max_buy_price`). É conta com o preço de hoje, não previsão;
- a encomenda sugerida: pelo preço típico de 30 dias do item, com sobra
  depois da taxa (28/12, `sugestao`);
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
dia, e o valor sugerido vem do histórico, não da fila do momento.
"""
from __future__ import annotations

import math
import time
from statistics import median

from lodout import cotacoes, fonte_skinstrack, portfolio, signals
from lodout.public_site import fmt, i18n, variacao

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
    """Menor preço de venda que devolve `valor` depois da taxa. Igual à
    `vendaMinima` do app.js."""
    centavos = math.floor(valor * 115)
    while liquido(centavos / 100) < valor - 1e-9:
        centavos += 1
    return centavos / 100


def simulacao(oferta: "float | None", preco: "float | None") -> "dict | None":
    """As contas do simulador para a oferta que já vem preenchida, iguais às
    do app.js. Sem JavaScript, a página dizia "Lucro hoje R$ 0,00" e a venda
    mínima do preço de hoje, e não a da oferta (02/01/2027)."""
    if not oferta or oferta <= 0 or not preco or preco <= 0:
        return None
    lucro = round(liquido(preco) - oferta, 2)
    return {"empate": venda_minima(oferta), "lucro": lucro,
            "pct": lucro / oferta * 100}


def _maior(dado_scan: "dict | None") -> "float | None":
    return _numero((dado_scan or {}).get("maior"))


MIN_DIAS = 10        # menos dias com preço que isto: não há preço típico
_JANELA_DIAS = 30
_SOBRA_PCT = 5.0     # o que precisa sobrar depois da taxa


def _um_por_dia(pontos, agora: float) -> "list[float]":
    """Último preço de cada dia (UTC) da janela."""
    por_dia: "dict[int, tuple[float, float]]" = {}
    for ts, preco in pontos:
        if ts and preco and preco > 0 and 0 <= agora - ts <= _JANELA_DIAS * 86400:
            dia = int(ts // 86400)
            if dia not in por_dia or ts >= por_dia[dia][0]:
                por_dia[dia] = (ts, float(preco))
    return [por_dia[d][1] for d in sorted(por_dia)]


def precos_recentes(nome: str, agora: "float | None" = None) -> "list[float]":
    """Um preço por dia dos últimos 30 dias, em reais, só com o que já está
    guardado: o histórico do item e, se ele parou, a série diária."""
    agora = time.time() if agora is None else agora
    precos = _um_por_dia(((variacao._ts(p.get("ts")), p.get("price"))
                          for p in signals.load_item_history(nome)), agora)
    if len(precos) >= MIN_DIAS:
        return precos
    try:
        serie = fonte_skinstrack.serie(nome)
    except Exception:
        return precos
    diaria = _um_por_dia(((p[0], p[1]) for p in serie), agora)
    return diaria if len(diaria) > len(precos) else precos


def sugestao(preco_hoje: "float | None", dado_scan: "dict | None",
             precos: "list[float]") -> "dict | None":
    """Encomenda sugerida pelo histórico (28/12, pedido do usuário: "análise
    de um preço médio do item, de acordo com o histórico, e indicar um valor
    que compensa"). Substitui a conta que partia da maior encomenda: como a
    fila costuma estar a 7% do preço e a taxa leva 13%, ela dizia "Não
    compensa hoje" em 18 dos 20 itens do Ranking.

    Preço típico = a mediana de 30 dias, ou o preço de hoje se estiver
    abaixo dela. O valor deixa `_SOBRA_PCT` depois da taxa para quem revende
    por esse preço. A fila não muda o valor; só avisa se já oferecem mais.

    Medido em 28/12 com as vendas diárias (`scripts/simular_encomenda.py`),
    contando como atendida só no dia em que metade das vendas saiu por ele:
    cerca de 3 em 10 em 90 dias. Depois disso o preço voltou ao que paga a
    encomenda e a taxa, em 90 dias, em 83% das vezes nas caixas e 49% nas
    skins (perto do preço do dia: 47% e 63%). Não é previsão."""
    preco = _numero(preco_hoje)
    if preco is None or len(precos) < MIN_DIAS:
        return None
    mediana = median(precos)
    tipico = round(min(mediana, preco), 2)
    recebe = liquido(tipico)
    valor = math.floor(recebe / (1 + _SOBRA_PCT / 100) * 100 + 1e-6) / 100
    sobra = round(recebe - valor, 2)
    if valor <= 0 or sobra <= 0:
        return None
    maior = _maior(dado_scan)
    pedidos = (dado_scan or {}).get("pedidos")
    return {
        "valor": valor,
        "valor_fmt": fmt.reais(valor),
        "copiar": f"{valor:.2f}".replace(".", ","),
        "abaixo_pct": max(1, int(round(100 * (1 - valor / preco)))),
        "tipico_fmt": fmt.reais(tipico),
        "tipico_e_hoje": preco < mediana,
        "sobra": sobra,
        "sobra_fmt": fmt.reais(sobra),
        "dias": len(precos),
        "dias_no_valor": sum(1 for p in precos if p <= valor),
        "maior_fmt": fmt.reais(maior) if maior else None,
        "acima_da_fila": bool(maior and valor > maior),
        "pedidos": int(pedidos) if isinstance(pedidos, (int, float)) else None,
    }


def explicacao(s: dict) -> "list[str]":
    """As frases do painel da encomenda, na língua da visita."""
    def v(texto: str) -> str:
        return texto.replace(" ", "\u00a0")
    frases = [
        i18n.t("O preço de hoje está abaixo do típico de 30 dias. Revendendo por {tipico}, sobram {sobra} depois da taxa da Steam.",
               tipico=v(s["tipico_fmt"]), sobra=v(s["sobra_fmt"]))
        if s["tipico_e_hoje"] else
        i18n.t("Preço típico de 30 dias: {tipico}. Revendendo por ele, sobram {sobra} depois da taxa da Steam.",
               tipico=v(s["tipico_fmt"]), sobra=v(s["sobra_fmt"])),
        i18n.t("Em {dias} dias com preço guardado, chegou a esse valor em {n}.",
               dias=s["dias"], n=s["dias_no_valor"])
        if s["dias_no_valor"] else
        i18n.t("Em {dias} dias com preço guardado, não chegou a esse valor.", dias=s["dias"]),
    ]
    if s["maior_fmt"] and not s["acima_da_fila"]:
        frases.append(i18n.t("Já oferecem {maior}: a sua pode demorar ou não ser atendida. Não é previsão.",
                             maior=v(s["maior_fmt"])))
    else:
        frases.append(i18n.t("Ela pode demorar ou não ser atendida. Não é previsão."))
    return frases


_MAX_ANUNCIO_USD = 1800   # teto do anúncio na Steam (mesma FAQ, lida em 28/12)


# Pedir um pouco acima do preço de hoje (01/01, `_para_esperar_mais`).
_PEDE_A_MAIS = 1.05
_DROP_EM_ALTA = 1.10


def _para_esperar_mais(preco: float, mediana: float, cai_no_drop: bool) -> "float | None":
    """O segundo valor quando a venda sugerida é o próprio preço de hoje (01/01,
    usuário: "a venda sugerida é o mesmo valor do último preço"): 5% a mais.

    Medido com as vendas diárias (`scripts/medir_venda.py`, último ano): pelo
    preço de hoje saiu em 7 dias em 67 a 83% das vezes; com 5% a mais, saiu em 30
    dias em 46 a 55% (skins) e 40 a 53% (caixas). Acima disso cai rápido (15% a
    mais: 14 a 34%). Caixa que ainda cai no drop: 25 a 28%, e por isso só recebe
    o segundo valor quando está 10% ou mais acima do típico (54 a 72%, poucos
    casos). Na média, esperar não rendeu mais que vender logo: é uma escolha."""
    if cai_no_drop and preco < mediana * _DROP_EM_ALTA:
        return None
    return math.ceil(preco * _PEDE_A_MAIS * 100 - 1e-6) / 100


def sugestao_venda(preco_hoje: "float | None", precos: "list[float]",
                   pago: "float | None" = None, cai_no_drop: bool = False) -> "dict | None":
    """Por quanto anunciar um item da conta (28/12, pedido do usuário: "assim
    como o site me recomenda um preço por encomenda, quero que na aba conta
    ele me recomende um valor para que eu venda").

    Preço típico = a mediana de 30 dias, ou o de hoje se já estiver acima. Se
    não cobre o valor pago e a taxa, sobe até o empate, mas só quando o item
    chegou a esse preço nos 30 dias; senão fica no típico e diz a perda.

    A Steam vende primeiro o anúncio mais barato (FAQ 61F0-72B7-9A18-C70B,
    lida em 28/12): acima do preço de hoje, só vende se o preço subir.

    Medido em 28/12 com as vendas diárias (`scripts/simular_encomenda.py`,
    período recente). Com o preço abaixo do típico, anunciar pelo típico vendeu
    em 30 dias em 48% (caixas) e 52% (skins) das vezes, e em 62% em 90 dias;
    pelo maior preço do mês, 19% e 24%. Com o preço já no típico: 80% e 88%.
    Não é previsão.

    Veio de graça (`pago` = 0; 30/12, pedido do usuário): o preço de hoje, sem
    esperar o típico. Medido com as caixas e skins do drop semanal no último ano
    (`scripts/simular_drop.py`, preço abaixo do típico): pelo de hoje vendeu em
    30 dias em 70% das vezes; pelo típico, em 12% e 13%, e rendeu menos.
    Fora do drop semanal (`cai_no_drop`), esperar já rendeu mais e já rendeu
    menos, conforme o ano: vai junto o típico (`esperar`), para a pessoa escolher."""
    preco = _numero(preco_hoje)
    gratis = pago is not None and pago == 0
    if preco is None or (len(precos) < MIN_DIAS and not gratis):
        return None
    mediana = round(median(precos), 2) if len(precos) >= MIN_DIAS else None
    if gratis:
        valor, motivo = round(preco, 2), "gratis"
    else:
        valor = max(mediana, round(preco, 2))
        motivo = "tipico" if valor > preco + 0.005 else "hoje"
    custo = _numero(pago)
    empate = perda = None
    if custo is not None and portfolio.recebe(valor) < custo - 0.005:
        empate = math.ceil(portfolio.break_even_price(custo) * 100 - 1e-6) / 100
        while portfolio.recebe(empate) < custo - 0.005:
            empate = round(empate + 0.01, 2)
        if empate <= max(precos):
            valor, motivo = empate, "empate"
        else:
            perda = round(custo - portfolio.recebe(valor), 2)
    recebe = portfolio.recebe(valor)
    if recebe <= 0:
        return None
    dolar = (cotacoes.ler().get("USD") or {}).get("brl")
    teto = _MAX_ANUNCIO_USD * dolar if dolar else None
    esperar = None
    if gratis and not cai_no_drop and mediana and mediana > valor + 0.005 and not (teto and mediana > teto):
        esperar = {"valor": mediana, "valor_fmt": fmt.reais(mediana),
                   "copiar": f"{mediana:.2f}".replace(".", ","),
                   "recebe_fmt": fmt.reais(portfolio.recebe(mediana))}
    no_preco = mediana is not None and abs(valor - round(preco, 2)) < 0.005 and motivo != "empate"
    mais = _para_esperar_mais(preco, mediana, cai_no_drop) if no_preco and not esperar else None
    if mais and mais > valor and not (teto and mais > teto):
        esperar = {"valor": mais, "valor_fmt": fmt.reais(mais),
                   "copiar": f"{mais:.2f}".replace(".", ","),
                   "recebe_fmt": fmt.reais(portfolio.recebe(mais)), "a_mais": True}
    return {
        "valor": valor,
        "valor_fmt": fmt.reais(valor),
        "copiar": f"{valor:.2f}".replace(".", ","),
        "motivo": motivo,
        "recebe_fmt": fmt.reais(recebe),
        "tipico_fmt": fmt.reais(mediana) if mediana is not None else None,
        "acima_de_hoje": valor > preco + 0.005,
        "perda_fmt": fmt.reais(perda) if perda else None,
        "empate_fmt": fmt.reais(empate) if perda else None,
        "acima_do_teto": bool(teto and valor > teto),
        "cai_no_drop": bool(gratis and cai_no_drop),
        "esperar": esperar,
        "so_hoje": bool(no_preco and cai_no_drop and not esperar),
    }


def explicacao_venda(s: dict, antigo: bool = False) -> str:
    """O porquê do valor de venda, em frases curtas, na língua da visita.
    `antigo`: o preço guardado não é de hoje; aí não se diz "hoje", e também não
    se põe a data (30/12, pedido do usuário: o site já tem data demais)."""
    def v(texto: str) -> str:
        return texto.replace(" ", "\u00a0")
    frases = [{
        "tipico": i18n.t("Preço típico de 30 dias."),
        "hoje": (i18n.t("Último preço que temos, já no típico ou acima.") if antigo else
                 i18n.t("Preço de hoje, já no típico ou acima.")),
        "empate": i18n.t("Cobre o que você pagou e a taxa."),
        "gratis": i18n.t("Último preço que temos.") if antigo else i18n.t("Preço de hoje."),
    }[s["motivo"]], i18n.t("Você recebe {recebe}.", recebe=v(s["recebe_fmt"]))]
    if s["so_hoje"] or (s["esperar"] or {}).get("a_mais"):
        frases[0] = (i18n.t("Para vender logo, pelo último preço.") if antigo else
                     i18n.t("Para vender logo, pelo preço de hoje."))
    if s["so_hoje"]:
        frases.append(i18n.t("Com 5% a mais, só 1 em cada 4 vendeu em 30 dias."))
    if s["motivo"] == "gratis" and s["tipico_fmt"] and not s["esperar"]:
        frases.append(i18n.t("Típico de 30 dias: {tipico}.", tipico=v(s["tipico_fmt"])))
    if s["perda_fmt"]:
        frases.append(i18n.t("Perde {perda} por unidade.", perda=v(s["perda_fmt"])))
    if s["acima_do_teto"]:
        frases.append(i18n.t("A Steam não aceita anúncio acima de cerca de US$ 1.800."))
    if antigo:
        frases.append(i18n.t("Confira na Steam antes."))
    frases.append(i18n.t("Pode demorar ou não vender. Não é previsão.")
                  if s["acima_de_hoje"] else i18n.t("Não é previsão."))
    return " ".join(frases)


def explicacao_esperar(s: dict) -> str:
    """O outro preço: o típico de 30 dias (item de graça fora do drop) ou 5%
    acima do de hoje (`_para_esperar_mais`)."""
    if s["esperar"].get("a_mais"):
        return i18n.t("Você recebe {recebe}. Em casos assim, cerca de metade vendeu em 30 dias.",
                      recebe=s["esperar"]["recebe_fmt"].replace(" ", "\u00a0"))
    return i18n.t("Você recebe {recebe}. Pode demorar ou não vender.",
                  recebe=s["esperar"]["recebe_fmt"].replace(" ", "\u00a0"))
