"""Fatos de cada loja: "Onde comprar skins" e "A loja X é confiável?"
(01/01/2027, plano do pente-fino).

Só entra o que está na página da PRÓPRIA loja (links em `fontes`), lido em
01/01/2027. Não há nota, veredito nem "melhor site": reputação muda toda semana
e opinião nossa não prova nada, ainda mais com link de afiliado. O perfil no
Reclame Aqui vai só como link, sem os números. Mudou uma regra? Releia a fonte,
mude aqui e troque `CONFERIDO_EM` (só nos dados estruturados: nada de data à
vista). Ordem: alfabética, nunca por comissão.
"""
from __future__ import annotations

from dataclasses import dataclass

CONFERIDO_EM = "2027-01-01"
RECEITA_CNPJ = "https://solucoes.receita.fazenda.gov.br/servicos/cnpjreva/cnpjreva_solicitacao.asp"


@dataclass(frozen=True)
class Loja:
    endereco: str
    nome: str
    empresa: str
    pagamento: str
    entrega: str
    reembolso: str
    atencao: "tuple[str, ...]"
    fontes: "tuple[tuple[str, str], ...]"
    cnpj: str = ""
    reclame_aqui: str = ""
    taxa: str = ""
    slug: str = ""  # em afiliados.PARCEIROS
    brasil: bool = True


_TERMOS = "Termos de uso"
_AJUDA = "Ajuda da loja"

LOJAS: tuple[Loja, ...] = (
    Loja(
        endereco="bleik-store", nome="Bleik Store",
        empresa="Bleik Serviços de Games Ltda., em Barueri (SP).",
        cnpj="29.468.914/0001-63",
        pagamento="Pix, Pix em 4 vezes ou cartão em até 12 vezes. Você coloca saldo na loja e compra com ele.",
        entrega="Na hora ou em até 12 horas, conforme o item. Skin ainda bloqueada pela Steam sai no dia em que for liberada.",
        reembolso="Se a entrega falhar, o valor volta como saldo da loja. Depois de entregue, não há reembolso.",
        atencao=("O saldo colocado na loja não pode ser sacado.",),
        fontes=((_AJUDA, "https://bleikstore.com/faq"), ("Sobre a empresa", "https://bleikstore.com/aboutus")),
        reclame_aqui="https://www.reclameaqui.com.br/empresa/bleik-store/",
    ),
    Loja(
        endereco="brskins", nome="BRSKINS",
        empresa="Brskins Serviços Digitais Ltda., em Hortolândia (SP).",
        cnpj="51.654.404/0001-30",
        pagamento="Pix, cartão em até 12 vezes ou criptomoedas.",
        taxa="Sem taxa no Pix. No cartão, de 3,99% a 4,99%.",
        entrega="Skin guardada na loja e já liberada sai na hora. A de outro jogador chega em até 12 horas.",
        reembolso="Se o vendedor não enviar em 12 horas, o valor volta como saldo. Depois da entrega, a compra é final.",
        atencao=(
            "Comprando de outro jogador (etiqueta azul no anúncio), os termos não garantem reembolso se ele desfizer a troca na Steam. O filtro de entrega mostra só as skins guardadas na loja.",
            "A loja não garante devolver o saldo colocado nela.",
        ),
        fontes=((_TERMOS, "https://brskins.gg/terms-of-use"), ("Como comprar", "https://brskins.gg/faq/como-comprar-itens")),
        reclame_aqui="https://www.reclameaqui.com.br/empresa/brskins-gg/",
    ),
    Loja(
        endereco="dashskins", nome="DashSkins",
        empresa="DashSkins Technologies LLC, registrada em Delaware, nos Estados Unidos.",
        pagamento="Pix, cartão ou criptomoedas. Você coloca saldo na loja e compra com ele.",
        entrega="A skin vai para o seu inventário na loja, e você pede o envio para a Steam. A que está em proteção de troca só sai na data mostrada.",
        reembolso="Se quem enviou a skin desfizer a troca, o valor volta como saldo da loja, e não para o Pix ou o cartão.",
        atencao=(
            "O perfil no Reclame Aqui ainda mostra um CNPJ de Curitiba, mas os termos do site são da empresa dos Estados Unidos.",
            "Saldo colocado com cartão não pode ser sacado em dinheiro. O saque tem taxa, mostrada na tela.",
            "Cupom com mais de 2% de bônus trava o saque daquele depósito.",
        ),
        fontes=((_TERMOS, "https://dashskins.com.br/tos"), (_AJUDA, "https://dashskins.com.br/help")),
        reclame_aqui="https://www.reclameaqui.com.br/empresa/dash-skins/",
        slug="dashskins",
    ),
    Loja(
        endereco="neshastore", nome="NeshaStore",
        empresa="Neshastore Serviços de Games Ltda., em Natal (RN).",
        cnpj="34.076.152/0001-90",
        pagamento="Pix ou cartão em até 12 vezes.",
        entrega="A skin fica no seu inventário na loja até você pedir o envio para a Steam.",
        reembolso="A loja não devolve o dinheiro da compra. A exceção: se quem vendeu a skin para ela desfizer a troca durante o bloqueio, a loja devolve o valor ou dá saldo.",
        atencao=(
            "O saldo colocado na loja não pode ser sacado.",
            "Skin parada na loja por mais de 180 dias pode virar saldo.",
            "Não desfaça a troca na Steam depois de receber: a loja diz que não devolve o valor pago.",
        ),
        fontes=((_TERMOS, "https://neshastore.com/sobre/termos"), ("Formas de pagamento", "https://blog.neshastore.com/parcelar-neshastore")),
        reclame_aqui="https://www.reclameaqui.com.br/empresa/neshastore/",
        slug="neshastore",
    ),
    Loja(
        endereco="csfloat", nome="CSFloat", brasil=False,
        empresa="CSFloat, Inc. Não achamos CNPJ no Brasil.",
        pagamento="Você coloca saldo na loja e compra com ele. Não achamos Pix na ajuda dela: confira na tela de depósito.",
        taxa="Quem compra não paga comissão. O meio de pagamento pode cobrar a parte dele.",
        entrega="Quem vende tem 30 minutos para aceitar e mais 2 horas para enviar a skin direto para você.",
        reembolso="Antes da entrega, você pode cancelar depois de 30 minutos. Depois de entregue, não há reembolso.",
        atencao=(
            "O valor cancelado volta como saldo. Para voltar ao seu meio de pagamento, é preciso pedir ao suporte.",
            "Em geral, a loja só devolve um depósito que ainda não foi usado.",
        ),
        fontes=(("Política de reembolso", "https://csfloat.com/legal/refund-policy"), (_AJUDA, "https://csfloat.com/faq"), (_TERMOS, "https://csfloat.com/terms-of-service")),
        slug="csfloat",
    ),
    Loja(
        endereco="dmarket", nome="DMarket", brasil=False,
        empresa="DMarket Inc., registrada em Delaware, nos Estados Unidos. Não achamos CNPJ no Brasil.",
        pagamento="Você coloca saldo na loja e compra com ele. Os meios aceitos aparecem na tela de depósito.",
        entrega="A skin fica guardada na loja até você pedir o envio. A que está em proteção de troca só sai quando o prazo acaba.",
        reembolso="Se a troca for desfeita na Steam, o valor volta como saldo da loja.",
        atencao=(
            "Dinheiro depositado não pode ser sacado. Só o que veio de vendas pode.",
            "Conta sem uso por 12 meses pode ser suspensa.",
        ),
        fontes=((_TERMOS, "https://dmarket.com/terms-of-use"), ("Como comprar", "https://support.dmarket.com/hc/en-us/articles/25199677344017-Buy-an-item-on-DMarket")),
        reclame_aqui="https://www.reclameaqui.com.br/empresa/dmarket-com/",
        slug="dmarket",
    ),
    Loja(
        endereco="skinport", nome="Skinport", brasil=False,
        empresa="Skinport GmbH, em Stuttgart, na Alemanha. Não achamos CNPJ no Brasil.",
        pagamento="Você paga cada compra na hora, sem colocar saldo antes. Os meios aceitos mudam conforme o país.",
        taxa="Sem taxa para quem compra.",
        entrega="A skin vai para o seu inventário na loja. A que está em proteção de troca só sai quando o prazo acaba.",
        reembolso="Se quem vendeu desfizer a troca, você recebe o valor todo de volta. Compra por engano não é desfeita.",
        atencao=("Skin parada na loja por um ano pode ser posta à venda por ela, com aviso por e-mail antes.",),
        fontes=((_TERMOS, "https://skinport.com/tos"), ("Proteção de troca", "https://skinport.com/faq/trade-protection-skin-trading"), (_AJUDA, "https://skinport.com/faq")),
        slug="skinport",
    ),
)

POR_ENDERECO = {l.endereco: l for l in LOJAS}

# Proteção de troca de 7 dias: ajuda da Steam 365F-4BEE-2AE2-7BDD (lida em 29/12).
PERGUNTAS: tuple[tuple[str, str], ...] = (
    ("Dá para comprar skin com Pix?",
     "Sim. As quatro lojas da primeira lista aceitam Pix. Na Steam, você compra com o saldo da carteira."),
    ("Por que a skin demora a ser liberada?",
     "Quem envia uma skin pode desfazer a troca por 7 dias. Nesse prazo, a skin não pode ser trocada de novo, e muitas lojas a vendem antes de liberar a retirada."),
    ("E se o vendedor desfizer a troca?",
     "Cada loja tem a sua regra: umas devolvem o dinheiro, outras dão saldo. Veja a linha “Se der errado” antes de pagar."),
    ("Comprar fora da Steam sai mais barato?",
     "Muitas vezes sim. Antes de comparar, some a taxa do cartão e, em loja de fora do Brasil, o câmbio e o imposto."),
)
