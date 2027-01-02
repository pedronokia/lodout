"""Idioma da visita (07/12, pedido do usuário: "o site precisa da opção
pra trocar de moeda e idioma"; escolheu inglês e "por partes").

O texto em português é a CHAVE: `t("Início")` devolve "Home" quando a
visita escolheu inglês e a tradução existe; sem tradução, o português
fica (nunca quebra a página). As traduções ficam em `i18n_en.py`.

O idioma vem do cookie `pref_idioma` (`server._idioma_da_visita`) e vale
só durante a requisição; fora de uma página (worker, Discord, API,
imagens) é sempre português. Páginas ainda não traduzidas mostram topo
e rodapé em inglês e um aviso no corpo (`PAGINAS_TRADUZIDAS`).
"""
from __future__ import annotations

import contextvars
import re

from markupsafe import Markup, escape

from lodout.public_site import i18n_en

IDIOMAS = {"pt": "Português", "en": "English"}
# Endpoints cujo corpo já está em inglês. Os demais mostram o aviso
# "This page is only in Portuguese for now" (topo e rodapé traduzidos).
PAGINAS_TRADUZIDAS = frozenset({
    "index", "catalogo_page", "item_detail", "ranking_page", "avaliar",
    "metodo", "faq", "glossario", "sobre", "como_usar", "guias_index", "mercado_page", "guia_detalhe", "caixas_page", "capsulas_page", "calculadora_page", "trade_up", "onde_vender_page", "onde_comprar_page", "loja_confiavel", "skins_index", "skin_page", "float_page", "caixa_do_dia_page", "privacidade", "cookies", "termos", "transparencia",
    "ir_parceiro", "status", "changelog_page", "novidades", "comparar", "api_docs", "offline",
    "account.entrar", "account.conta", "account.excluir_confirmar", "watchlist.listar",
    "history.listar", "rewards.listar",
})

_IDIOMA: "contextvars.ContextVar[str]" = contextvars.ContextVar("lodout_idioma", default="pt")


def usar_idioma(codigo: str) -> contextvars.Token:
    return _IDIOMA.set(codigo if codigo in IDIOMAS else "pt")


def voltar_idioma(token: contextvars.Token) -> None:
    _IDIOMA.reset(token)


def idioma_atual() -> str:
    return _IDIOMA.get()


def ingles() -> bool:
    return _IDIOMA.get() == "en"


def t(texto: str, **valores) -> str:
    """Texto na língua da visita. Com `valores`, preenche `{nome}` depois
    de traduzir (a tradução usa os mesmos nomes)."""
    if not ingles():
        return texto.format(**valores) if valores else texto
    traducao = i18n_en.TEXTOS.get(texto, texto)
    saida = traducao.format(**valores) if valores else traducao
    # "Risco {nivel}" -> "{nivel} risk": a frase começa com o valor, que
    # vem em minúscula; a maiúscula inicial segue a do original.
    if texto[:1].isupper() and saida[:1].islower():
        saida = saida[:1].upper() + saida[1:]
    return saida


def nome_item(nome: str) -> str:
    """Nome do item para mostrar: em português (desgaste e caixa
    traduzidos) ou, com a visita em inglês, o nome original do Mercado.
    Igual ao `server.localize_name`, para as rotas da conta."""
    from lodout.localization import localize_name
    return (nome or "") if ingles() else localize_name(nome)


def tn(singular: str, plural: str, quantidade: int, **valores) -> str:
    """Singular/plural: `tn("{n} item", "{n} itens", n)`. `{n}` é a
    quantidade, a menos que `valores` traga um `n` já formatado. Inteiro
    de 1.000 para cima sai com o separador de milhar do idioma ("1.116
    itens", "1,116 items"), como os outros números do site (13/12)."""
    if "n" not in valores and isinstance(quantidade, int) and not isinstance(quantidade, bool) \
            and abs(quantidade) >= 1000:
        txt = f"{quantidade:,}"
        valores["n"] = txt if ingles() else txt.replace(",", ".")
    valores.setdefault("n", quantidade)
    return t(singular if quantidade == 1 else plural, **valores)


def th(texto: str, **valores) -> Markup:
    """Como `t`, para texto que já traz HTML (links, <strong>): a chave e
    a tradução são HTML confiável do próprio código; os `valores` são
    escapados."""
    base = Markup(t(texto))
    return base.format(**{k: escape(v) for k, v in valores.items()}) if valores else base


# ------------------------------------------------------- textos prontos
# Motivos da nota (nascem em português no worker, signals.py, e ficam
# gravados assim), "há 3 h" etc.: a tradução é por padrão, na hora de
# mostrar (filtro `|trad`).

# Jargão que o visitante não precisa decifrar (auditoria de 11/12): o
# rótulo do fator nasce em `signals` com "EMA" (média móvel exponencial);
# na tela vira "média". Só a exibição muda; a nota e o rótulo guardado não.
_JARGAO = (
    ("da EMA dos últimos 15 dias", "da média dos últimos 15 dias"),
    # 24/12: o fator compara encomendas EM ABERTO (acumuladas) com unidades
    # à venda (5x ou mais), não gente do dia. `signals` já grava a frase
    # nova; isto cobre as coletas guardadas antes.
    # 26/12: "Desconto curto" não é palavra que se use; diz o que o fator mede.
    ("Desconto curto em skin líquida",
     "Preço bem abaixo da média de 30 dias, em skin fácil de vender"),
    # 29/12: a conta usa o ano de LANÇAMENTO (o da saída quase nunca tem fonte).
    ("Descontinuada há ", "Descontinuada, lançada há "),
    ("Mais gente querendo comprar", "Bem mais encomendas do que itens à venda"),
    ("Mais gente querendo vender", "Bem mais itens à venda do que encomendas"),
)


# O alerta de alta mede as VENDAS, que chegam com até uma semana de atraso; o alto
# da página mede o menor anúncio até hoje. Os dois diziam "em 30 dias" com números
# diferentes (01/01/2027: 67,8% e 21%). Aqui fica a regra do alerta, sem número.
_ALTA_DO_ALERTA = re.compile(
    r"^((?:Sinal de alerta|Alerta de subida rápida): (?:.*, )?)Subiu \d+% em 30 dias")


def sem_jargao(texto: "str | None") -> "str | None":
    if not texto or not isinstance(texto, str):
        return texto
    for antes, depois in _JARGAO:
        if antes in texto:
            texto = texto.replace(antes, depois)
    return _ALTA_DO_ALERTA.sub(r"\1preço de venda subiu 20% ou mais em 30 dias", texto)


def traduzir(texto: "str | None") -> "str | None":
    texto = sem_jargao(texto)
    if not texto or not ingles() or not isinstance(texto, str):
        return texto
    exato = i18n_en.MOTIVOS.get(texto)
    if exato is None:
        exato = i18n_en.TEXTOS.get(texto)
    if exato is not None:
        return exato
    for padrao, troca in _PADROES:
        m = padrao.fullmatch(texto)
        if m:
            return troca(m)
    # Motivo com os pontos no fim ("Caixa rara (+3)", "... · +3 pts"):
    # traduz o texto e devolve os pontos como vieram.
    m = _PONTOS_FIM.search(texto)
    if m and m.start() > 0:
        base = texto[:m.start()]
        traduzido = traduzir(base)
        if traduzido != base:
            return traduzido + texto[m.start():]
    return texto


_PONTOS_FIM = re.compile(r"(?:\s*\([+\-\u2212]?\d+(?:[.,]\d+)?\)|\s·\s[+\-\u2212]?\d+(?:[.,]\d+)?\spts)\s*$")


def _num(s: str) -> str:
    """"1.234,5" (português) -> "1,234.5"."""
    return s.replace(".", "\0").replace(",", ".").replace("\0", ",")


def _compilar():
    """PADROES: (regex, troca). `troca` é texto com {0}, {1}...
    (os grupos, números passados para o formato em inglês) ou uma função
    que recebe o match."""
    saida = []
    for padrao, troca in i18n_en.PADROES:
        if isinstance(troca, str):
            def _f(m, _troca=troca):
                return _troca.format(*(_num(g or "") for g in m.groups()))
            saida.append((re.compile(padrao), _f))
        else:
            saida.append((re.compile(padrao), troca))
    return tuple(saida)


_PADROES = _compilar()
