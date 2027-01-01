"""Página "Onde vender skins" (/onde-vender-skins, 01/01/2027, ok do usuário).

Só entram taxas e prazos lidos na página da PRÓPRIA loja, em 01/01/2027 (o link
de cada uma está em `fonte`). Mudou a taxa? Releia a fonte, mude aqui e troque
`CONFERIDO_EM`, que vai só nos dados estruturados: o usuário não quer mais datas
à vista no site. A ordem é pelo que sobra para quem vende, nunca por comissão.

O que ficou de fora de propósito: nota de reputação e "melhor site" (opinião), e
quanto cada loja oferece na compra direta (só aparece com login nela).
Pagamento no Brasil da CSFloat, DMarket e Skinport: a lista de países da CSFloat
(blog dela, 2023) não traz o Brasil, a Skinport não publica a lista e a DMarket
mostra os meios só na conta. Por isso a página manda confirmar antes.
"""
from __future__ import annotations

from dataclasses import dataclass

from lodout import portfolio

CONFERIDO_EM = "2027-01-01"
VALOR_PADRAO = 100.0
VALOR_MAXIMO = 1_000_000.0


@dataclass(frozen=True)
class Loja:
    nome: str
    fonte: str
    taxas: str
    prazo: str
    # (taxa de venda, taxa de saque), em fração, do pior e do melhor caso.
    # Vazio: a loja compra pelo preço que ela mesma oferece.
    pior: "tuple[float, float] | None" = None
    melhor: "tuple[float, float] | None" = None
    observacao: str = ""
    slug: str = ""  # em afiliados.PARCEIROS


ANUNCIAR: tuple[Loja, ...] = (
    Loja(
        nome="DashSkins.gg",
        fonte="https://dashskins.gg/faq",
        taxas="5% na venda e 1% no saque.",
        prazo="O dinheiro é liberado 8 dias depois de você enviar a skin. O Pix leva até 1 dia útil.",
        pior=(0.05, 0.01), melhor=(0.05, 0.01),
    ),
    Loja(
        nome="DashSkins.com.br",
        fonte="https://dashskins.com.br/help",
        taxas="10% na primeira venda. Cai até 5% conforme você vende mais.",
        prazo="A skin fica cerca de 8 dias com a loja antes de ser anunciada.",
        pior=(0.10, 0.0), melhor=(0.05, 0.0),
        observacao="A loja também cobra taxa de saque, que não entra nesta conta.",
        slug="dashskins",
    ),
    Loja(
        nome="BRSKINS",
        fonte="https://brskins.gg/faq/precos-e-taxas",
        taxas="De 7,99% a 20% na venda, conforme o item, e 2% no saque.",
        prazo="Depois da venda, o Pix leva cerca de 3 horas, em média.",
        pior=(0.20, 0.02), melhor=(0.0799, 0.02),
        # Termos de uso dela (brskins.gg/terms-of-use, lidos em 01/01/2027).
        observacao="Nos termos, a venda entre jogadores pede a sua chave de API da Steam.",
    ),
)

VENDER_DIRETO: tuple[Loja, ...] = (
    Loja(
        nome="NeshaStore",
        fonte="https://neshastore.com/vender",
        taxas="Sem taxa: você recebe o valor da cotação.",
        prazo="O Pix cai em cerca de 7 dias, em dia útil.",
        slug="neshastore",
    ),
    Loja(
        nome="Bleik Store",
        fonte="https://bleikstore.com/como-vender-suas-skins",
        taxas="Sem taxa no Pix. Venda mínima de R$ 20.",
        prazo="O Pix cai em 7 dias.",
    ),
    Loja(
        nome="BRSKINS",
        fonte="https://brskins.gg/faq/vender-skins-cs2-e-receber-no-pix",
        taxas="2% no saque.",
        prazo="R$ 50 adiantados na hora. O resto é liberado depois de 7 dias.",
    ),
)

DE_FORA: tuple[Loja, ...] = (
    Loja(
        nome="CSFloat",
        fonte="https://blog.csfloat.com/changes-to-fees-on-csgofloat-market/",
        taxas="2% na venda e de 0,5% a 2,5% no saque.",
        prazo="", pior=(0.02, 0.025), melhor=(0.02, 0.005),
    ),
    Loja(
        nome="Skinport",
        fonte="https://skinport.com/faq/sales-fee",
        taxas="8% na venda. Em skins de valor alto, 6%.",
        prazo="", pior=(0.08, 0.0), melhor=(0.08, 0.0),
    ),
    Loja(
        nome="DMarket",
        fonte="https://support.dmarket.com/hc/en-us/articles/25141430592401-DMarket-Fees",
        taxas="De 2% a 10% na venda, conforme a procura pela skin.",
        prazo="", pior=(0.10, 0.0), melhor=(0.02, 0.0),
    ),
)


def sobra(valor: float, taxas: "tuple[float, float]") -> float:
    """Quanto chega a quem vende por `valor`: o saque incide no que já entrou."""
    venda, saque = taxas
    return round(valor * (1 - venda) * (1 - saque), 2)


def sobra_na_steam(valor: float) -> float:
    return portfolio.recebe(valor)


def ler_valor(bruto: "str | None") -> float:
    """"1.234,56", "1234.56" ou "R$ 50" em reais; inválido volta ao padrão."""
    s = (bruto or "").replace("R$", "").replace("\u00a0", "").replace(" ", "")
    if not s or len(s) > 20:
        return VALOR_PADRAO
    if "," in s and "." in s:
        # O último dos dois separa os centavos ("1.234,56" ou "1,234.56").
        milhar = "." if s.rfind(",") > s.rfind(".") else ","
        s = s.replace(milhar, "")
    elif s.count(".") == 1 and len(s.split(".")[1]) == 3:
        s = s.replace(".", "")  # "1.234" em português é mil e tantos
    s = s.replace(",", ".")
    if not s.replace(".", "", 1).isdigit() or not s.isascii():
        return VALOR_PADRAO
    v = round(float(s), 2)
    return v if 0.03 <= v <= VALOR_MAXIMO else VALOR_PADRAO


PERGUNTAS: tuple[tuple[str, str], ...] = (
    ("Dá para vender a skin e receber o Pix na hora?",
     "O valor inteiro, não. A Steam deixa desfazer uma troca por 7 dias, e as lojas esperam esse prazo para pagar. Saldo na própria loja costuma cair na hora, mas só serve para comprar lá."),
    ("Dá para sacar o saldo da Steam?",
     "Não. O que você recebe no Mercado da Steam fica na carteira da Steam e só compra jogos e itens."),
    ("É melhor anunciar ou vender direto para a loja?",
     "Anunciando, você escolhe o preço, mas depende de alguém comprar. Vendendo direto, a loja compra logo, mas costuma pagar menos do que um anúncio."),
    ("Qual loja paga mais?",
     "Depende da skin. Taxa menor não basta: compare o preço de venda em cada loja e veja quanto sobra."),
)
