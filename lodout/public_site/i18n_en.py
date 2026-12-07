"""Traduções para inglês (07/12). Chave = texto em português, exatamente
como aparece no template ou no código; valor = o texto em inglês.

Tom: o mesmo do site em português -- simples, para quem está começando
em skins de Counter-Strike 2, sem prometer lucro. "Nota" é "score";
"encomenda" (buy order da Steam) é "buy order"; "Mercado da Steam" é
"Steam Community Market" ou "Steam Market".
"""
from __future__ import annotations

TEXTOS: "dict[str, str]" = {
    # ---- topo, menu da conta, busca rápida
    "Navegação principal": "Main navigation",
    "Navegação principal no celular": "Main navigation on mobile",
    "Início": "Home",
    "Método": "Method",
    "Buscar skin ou caixa": "Search for a skin or case",
    "Buscar": "Search",
    "Filtros do catálogo": "Catalog filters",
    "Filtros": "Filters",
    "Menu da conta": "Account menu",
    "Conta": "Account",
    "{n} novidade nos favoritos": "{n} update in your favorites",
    "{n} novidades nos favoritos": "{n} updates in your favorites",
    "Páginas da conta": "Account pages",
    "Conectado como": "Signed in as",
    "sua conta Steam": "your Steam account",
    "Inventário": "Inventory",
    "Favoritos": "Favorites",
    "{n} favorito mudou desde a sua última visita": "{n} favorite changed since your last visit",
    "{n} favoritos mudaram desde a sua última visita": "{n} favorites changed since your last visit",
    "{n} novidade": "{n} update",
    "{n} novidades": "{n} updates",
    "Histórico": "History",
    "Recompensas": "Rewards",
    "Sair": "Sign out",
    "Entrar com Steam": "Sign in with Steam",
    "Entrar": "Sign in",
    "com Steam": "with Steam",
    "Busca rápida": "Quick search",
    "Buscar entre 33.000 skins e caixas... (ex.: redline, asiimov)": "Search 33,000 skins and cases... (e.g. redline, asiimov)",
    "Digite o nome da skin ou caixa": "Type the name of the skin or case",
    "Filtrar catálogo": "Filter the catalog",
    "Fechar busca rápida": "Close quick search",
    "Resultados da busca rápida": "Quick search results",
    "Digite o nome em português ou inglês para buscar instantaneamente no catálogo e nas notas do Lodout.": "Type the name in English or Portuguese to search the catalog and the Lodout scores instantly.",
    "navegar": "move",
    "abrir item": "open item",
    "fechar": "close",
    # ---- rodapé
    "Lodout — página inicial": "Lodout — home page",
    'Análise do mercado de skins de <span class="sem-quebra">Counter-Strike 2</span>, com dados públicos do Mercado da Steam. Não é afiliado à Valve nem recomendação de investimento.': 'Analysis of the <span class="sem-quebra">Counter-Strike 2</span> skin market, using public data from the Steam Community Market. Not affiliated with Valve and not investment advice.',
    "Conta também a atualização rápida do Top 20, feita entre as coletas completas.": "Also counts the quick Top 20 update made between full collections.",
    "Dados atrasados: última atualização {quando}": "Data delayed: last updated {quando}",
    "Última atualização {quando}": "Last updated {quando}",
    "Dados atualizados {quando}": "Data updated {quando}",
    "Idioma": "Language",
    "Moeda": "Currency",
    "Aplicar": "Apply",
    "Real (R$)": "Brazilian real (R$)",
    "Dólar (US$)": "US dollar (US$)",
    "Euro (€)": "Euro (€)",
    "Preços convertidos de reais pela cotação do Banco Central de {data}.": "Prices converted from Brazilian reais at the Central Bank of Brazil rate of {data}.",
    "Encomenda, simulador e sua conta seguem em reais, como no Mercado da Steam no Brasil.": "Buy orders, the simulator and your account stay in reais, as on the Steam Market in Brazil.",
    "Nesta página os valores ficam em reais, como no Mercado da Steam no Brasil.": "On this page values stay in reais, as on the Steam Market in Brazil.",
    "Navegação do site": "Site navigation",
    "Explorar": "Explore",
    "Novidades": "Game updates",
    "Mudanças": "Changelog",
    "Entenda": "Learn",
    "Como usar": "How to use",
    "Glossário": "Glossary",
    "Sobre": "About",
    "Mais": "More",
    "Privacidade": "Privacy",
    "Criado por": "Made by",
    "Pessoas com o Lodout aberto nos últimos 3 minutos": "People with Lodout open in the last 3 minutes",
    "{n} visita hoje": "{n} visit today",
    "{n} visitas hoje": "{n} visits today",
    "{n} no total": "{n} in total",
}

# Textos prontos (motivos da nota, frases do servidor) sem números.
MOTIVOS: "dict[str, str]" = {
    "agora há pouco": "just now",
}

def _dias(m) -> str:
    d = int(m.group(1))
    base = f"{d} day{'s' if d != 1 else ''}"
    if m.lastindex and m.lastindex >= 2 and m.group(2):
        base += f" and {m.group(2)} h"
    return base + " ago"


# Textos com números: (regex do texto em português, texto em inglês com
# {0}, {1}... para os grupos, já no formato de número em inglês, ou uma
# função que recebe o match).
PADROES: "list[tuple[str, object]]" = [
    # scan_store.idade_txt
    (r"há (\d+) min", "{0} min ago"),
    (r"há (\d+) h", "{0} h ago"),
    (r"há (\d+) dias?(?: e (\d+) h)?", _dias),
]
