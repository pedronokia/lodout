"""Formatação monetária e de data/hora usada pelos templates do site público."""
from __future__ import annotations

import contextvars
import datetime

# Visitantes são do Brasil e o servidor roda em UTC (sem TZ configurado
# no container) -- horário de Brasília é UTC-3 fixo (sem horário de
# verão desde 2019). Qualquer data/hora mostrada pra quem usa o site
# deve usar este fuso, nunca o fuso "local" ambíguo do servidor.
FUSO_BR = datetime.timezone(datetime.timedelta(hours=-3))


# Troca de moeda (07/12). O banco guarda tudo em reais; a VISITA escolhe
# a moeda (cookie `moeda`, lido em `server._moeda_da_visita`) e `brl()`
# converte só para mostrar. Fora de uma página (worker, Discord, API,
# imagem de compartilhamento) o padrão é real. O que a pessoa digita ou
# copia para a Steam usa `reais()`, sempre em reais.
SIMBOLOS = {"BRL": "R$", "USD": "US$", "EUR": "€"}
_MOEDA: "contextvars.ContextVar[tuple[str, float]]" = contextvars.ContextVar(
    "lodout_moeda", default=("BRL", 1.0))


def usar_moeda(codigo: str, reais_por_unidade: float) -> contextvars.Token:
    """Liga a moeda desta visita; devolve o token para `voltar_moeda`."""
    if codigo not in SIMBOLOS or codigo == "BRL" or not reais_por_unidade or reais_por_unidade <= 0:
        return _MOEDA.set(("BRL", 1.0))
    return _MOEDA.set((codigo, float(reais_por_unidade)))


def voltar_moeda(token: contextvars.Token) -> None:
    _MOEDA.reset(token)


def moeda_atual() -> str:
    return _MOEDA.get()[0]


def _dinheiro(v: float, simbolo: str) -> str:
    # Inglês (07/12): "US$ 1,234.56"; português: "US$ 1.234,56".
    from lodout.public_site import i18n
    texto = f"{simbolo} {abs(v):,.2f}"
    if not i18n.ingles():
        texto = texto.replace(",", "X").replace(".", ",").replace("X", ".")
    return ("\u2212" + texto) if round(v, 2) < 0 else texto


def reais(v: "float | None") -> str:
    """Sempre em reais: "R$ 1.234,56". Negativo como "−R$ 42,50" (sinal de
    menos antes da moeda), não "R$ -42,50" -- é como se escreve prejuízo
    em português (2026-11-15)."""
    if v is None:
        return "—"
    return _dinheiro(v, "R$")


def brl(v: "float | None") -> str:
    """Valor guardado em reais, mostrado na moeda escolhida na visita
    (real fora de uma página)."""
    if v is None:
        return "—"
    codigo, taxa = _MOEDA.get()
    if codigo == "BRL":
        return _dinheiro(v, "R$")
    return _dinheiro(v / taxa, SIMBOLOS[codigo])


def usd(v: "float | None") -> str:
    """Dólar no padrão brasileiro: "US$ 1.234,56" (07/12, preço original
    das lojas parceiras, que cobram em dólar). Não converte."""
    if v is None:
        return "—"
    return _dinheiro(v, "US$")


def pct(v: "float | None") -> str:
    """1 casa decimal, vírgula -- sem o '%' (quem chama decide o rótulo)."""
    if v is None:
        return "—"
    from lodout.public_site import i18n
    return f"{v:.1f}" if i18n.ingles() else f"{v:.1f}".replace(".", ",")


def data_hora_br(ts: float) -> str:
    """'DD/MM/AAAA HH:MM' no horário de Brasília, a partir de um epoch UTC."""
    return datetime.datetime.fromtimestamp(ts, tz=FUSO_BR).strftime(
        "%d/%m/%Y %H:%M")


def dia_mes_br(ts: float) -> str:
    """'DD/MM' no horário de Brasília."""
    return datetime.datetime.fromtimestamp(ts, tz=FUSO_BR).strftime("%d/%m")


def ler_reais(texto: "str | None") -> float:
    """Valor em reais digitado ou colado: aceita "35,10", "35.10",
    "R$ 35,10" e "1.234,56" (ponto de milhar). ValueError se não for um
    número (2026-11-15: colar do histórico da Steam dava erro)."""
    t = (texto or "").replace("R$", "").replace("\u00a0", "").replace(" ", "").strip()
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    return float(t)

