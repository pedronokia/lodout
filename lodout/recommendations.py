"""Recomendações -- filtra e ordena candidatos do último scan.

Retorna as melhores notas do último scan, descontando itens já presentes
no portfólio e alertas de subida rápida acima do limite escolhido.

Não inventa sinal novo: só reusa o que `signals.py`/`cases.py` já
calculam. Mesma regra do resto do projeto -- nunca prever futuro, só
descrever dados (AGENTS.md).
"""
from __future__ import annotations

from lodout import signals

_RISK_ORDER = {"low": 0, "medium": 1, "high": 2}


def buy_candidates(scan_results: list[dict],
                   owned_names: "set[str] | None" = None,
                   max_pump_risk: str = "medium",
                   limit: int = 10) -> list[dict]:
    """Candidatos de compra: melhores notas do último scan.

    scan_results: linhas no formato de `ScannerScreen._scan_item`
    (precisa de `name` e `score`; usa `price`/`verdict`/`case_label`/
    `pump_risk`/`breakdown`/`is_container` quando vierem).

    Descarta o que já está no portfólio (`owned_names`) e o que tem
    alerta de subida rápida acima de `max_pump_risk` ("low" exclui
    qualquer alerta; "high" não filtra nada por risco).

    Cada item sai com `reasons`: até 3 motivos factuais (os fatores que
    SOMARAM pontos no score), extraídos do próprio breakdown -- não é
    texto novo, é o que `enhanced_score` já calculou.
    """
    owned = {n.strip().lower() for n in (owned_names or ())}
    max_n = _RISK_ORDER.get(max_pump_risk, 1)
    out = []
    for r in scan_results:
        name = r.get("name")
        if not name or name.strip().lower() in owned:
            continue
        risco = (r.get("pump_risk") or {}).get("level", "low")
        if _RISK_ORDER.get(risco, 0) > max_n:
            continue
        reasons = [b["label"] for b in (r.get("breakdown") or [])
                   if b.get("delta", 0) > 0][:3]
        out.append({**r, "reasons": reasons})
    # Desempate pela nota bruta (antes do clamp em 100) -- sem isso,
    # itens empatados na nota exibida ficavam em ordem arbitrária.
    out.sort(key=lambda r: (
        -(r.get("score") or 0), -signals.raw_score(r.get("breakdown"))))
    return out[:limit]


# ---------------------------------------------------------------------------
# Completude dos fatores da nota (11/12, pedido do usuário)
#
# A nota soma fatores; cada um só entra quando há o dado que ele mede. Um
# item da expansão (só preço, melhor encomenda sem contagem e quantidade à
# venda, com histórico diário curto) chega à mesma nota que um item com
# todos os dados por ter MENOS fatores negativos possíveis, não por ser
# melhor -- e ocupava 10 das 20 primeiras vagas da home. O Top 20 da home
# usa só itens completos; os outros seguem com nota e selo em toda parte.
# O critério é o dado presente, não a data: quando a fonte trouxer o que
# falta, o item volta a disputar sozinho.

# Pontos de histórico que liberam todos os fatores de preço: "maior preço
# recente" (drawdown) só entra com 30 pontos em `signals.enhanced_score`
# (momentum e "maior preço já registrado" pedem 10). Na série diária da
# expansão, 30 pontos são 30 dias de preço.
HIST_MIN_PONTOS = 30
# Último ponto mais velho que isto: tendência e momentum medem um preço
# que já não é o de agora (a mesma idade em que `data_quality` começava a
# descontar a confiança).
HIST_MAX_IDADE_DIAS = 30
# Abaixo disto (ex.: ciclo de reserva, em que nenhum item tem a fila de
# encomendas) a home volta à ordem pura da nota, em vez de mostrar um Top
# 20 pela metade; o aviso da reserva já explica a régua daquele dia.
TOP_MIN_COMPLETOS = 20

# Selo "Dado limitado" (11/12): só quando o histórico não deixa os fatores
# de preço rodarem -- média de 15 dias e "maior preço já registrado" pedem
# 10 pontos, que na série diária da expansão são 10 dias. A régua antiga
# (200 pontos para confiança alta) foi feita para a série da Steam, com
# pontos por hora, e marcava 73% da lista até ~março de 2027. Com 10 a 29
# dias, ou faltando fila, vendas ou oferta, o item fica com "Nota parcial".
SELO_MIN_PONTOS = 10
_FALTAS_DE_HISTORICO = ("sem_historico", "historico_velho")

# Ordem fixa de exibição das faltas (a do texto do selo).
FALTAS = ("fila", "vendas", "oferta", "sem_historico", "historico_curto",
          "historico_velho")


def _numero(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def faltas_da_nota(r: dict) -> "list[str]":
    """O que falta para a nota daquele item ter todos os fatores.

    - "fila": sem fila de encomendas com contagem (fator "Mais gente
      querendo comprar/vender"), ou fila de outro desgaste (aproximada);
    - "vendas": sem vendas das últimas 24 h ("Muito negociado" e
      "Vende perto do que tem à venda");
    - "oferta": sem a quantidade à venda;
    - "sem_historico" / "historico_curto": nenhum ponto, ou menos de
      `HIST_MIN_PONTOS`;
    - "historico_velho": último ponto com `HIST_MAX_IDADE_DIAS` ou mais.

    Só conta como falta o campo que o resultado da coleta TRAZ vazio
    (`scan_engine.scan_item` sempre grava `book`, `volume`, `supply` e
    `data_quality`); campo ausente é dado que ninguém mediu (registros
    montados à mão), não fator que ficou de fora.
    """
    faltas = []
    if "book" in r and (not r["book"] or r.get("order_book_approx")):
        faltas.append("fila")
    if "volume" in r and not _numero(r["volume"]):
        faltas.append("vendas")
    if "supply" in r and not _numero(r["supply"]):
        faltas.append("oferta")
    if "data_quality" not in r:
        return faltas
    dq = r.get("data_quality") or {}
    n = dq.get("n") or 0
    if n <= 0:
        faltas.append("sem_historico")
    elif n < HIST_MIN_PONTOS:
        faltas.append("historico_curto")
    idade = dq.get("age_days")
    if n > 0 and _numero(idade) and idade >= HIST_MAX_IDADE_DIAS:
        faltas.append("historico_velho")
    return faltas


def fatores_completos(r: dict) -> bool:
    """A nota do item teve todos os fatores com dado (`faltas_da_nota`)."""
    return not faltas_da_nota(r)


def completos_primeiro(itens: "list[dict]",
                       universo: "list[dict] | None" = None,
                       minimo: int = TOP_MIN_COMPLETOS,
                       vagas: "int | None" = None) -> "list[dict]":
    """Itens completos antes dos outros, cada grupo na ordem que já tinha.

    `universo` (padrão: os próprios itens) decide a reserva: com menos de
    `minimo` itens completos nele, devolve a lista como veio. Uma aba de
    categoria passa o scan inteiro, para não trocar de regra só porque a
    aba tem poucos itens completos.

    Com `vagas` (11/12, lista da home), só os `vagas` primeiros completos
    vão para a frente; todo o resto (completos ou não) segue na ordem em
    que veio -- na lista por nota, a partir da vaga 21 volta a ordem da
    nota para todos."""
    base = itens if universo is None else universo
    if sum(1 for r in base if fatores_completos(r)) < minimo:
        return list(itens)
    if vagas is not None:
        frente = [r for r in itens if fatores_completos(r)][:max(0, vagas)]
        na_frente = {id(r) for r in frente}
        return frente + [r for r in itens if id(r) not in na_frente]
    completos, outros = [], []
    for r in itens:
        (completos if fatores_completos(r) else outros).append(r)
    return completos + outros


def selo_do_dado(r: dict) -> "str | None":
    """"limitado" (selo "Dado limitado"), "parcial" ("Nota parcial") ou
    None (todos os fatores tiveram dado)."""
    faltas = faltas_da_nota(r)
    if not faltas:
        return None
    n = (r.get("data_quality") or {}).get("n") or 0
    if (any(f in faltas for f in _FALTAS_DE_HISTORICO)
            or ("historico_curto" in faltas and n < SELO_MIN_PONTOS)):
        return "limitado"
    return "parcial"
