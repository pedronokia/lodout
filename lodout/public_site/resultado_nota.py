"""Seção "Como a nota se saiu" do Método (Wave 17, Lote 2, RASCUNHO).

Lê o teste "para a frente" que o worker já gravou
(backtest_diario.ler() -> para_frente -> "30") e o traduz para quem não
conhece estatística: uma frase-resumo, uma tabela por faixa de nota e o Top
20 do dia contra todos os itens. Não consulta nada na rede.

Fica DESLIGADA até o usuário ver o resultado de 17/12 e aprovar o texto
(decisão registrada no AGENTS.md, Wave 15): só aparece com
`LODOUT_METODO_RESULTADO=1`. A escala da nota não aparece (pedido de
20/11): as faixas dizem "85 ou mais", nunca o teto.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from lodout._ambiente import ambiente

_HORIZONTE = "30"
_TAXA_PCT = 15
_FUSO_BR = timezone(timedelta(hours=-3))
# Faixas de score_backtest.FAIXAS_NOTA, com rótulos sem o teto da escala.
_FAIXAS = (
    ("85-100", "85 ou mais"),
    ("70-84", "70 a 84"),
    ("50-69", "50 a 69"),
    ("0-49", "Abaixo de 50"),
)
# |Spearman| abaixo disto: a nota "quase não separou" quem subiu de quem caiu.
_LIMIAR_SEPARA = 0.1


def ligada() -> bool:
    return (ambiente("METODO_RESULTADO") or "").strip().lower() in ("1", "true", "sim")


def _data(ts) -> "str | None":
    if not ts:
        return None
    return datetime.fromtimestamp(float(ts), _FUSO_BR).strftime("%d/%m")


def _pct(v) -> "str | None":
    if v is None:
        return None
    sinal = "+" if v > 0 else ("−" if v < 0 else "")
    return f"{sinal}{abs(v):.1f}%".replace(".", ",")


def _frase(spearman) -> str:
    if spearman is None:
        return "Ainda não dá para dizer se a nota alta acompanhou a alta do preço."
    if abs(spearman) < _LIMIAR_SEPARA:
        return ("Até agora, a nota quase não separou os itens que subiram "
                "dos que caíram nos 30 dias seguintes.")
    if spearman > 0:
        return ("Até agora, itens com nota mais alta tenderam a subir mais "
                "nos 30 dias seguintes que os de nota mais baixa.")
    return ("Até agora, itens com nota mais alta tenderam a ir PIOR nos 30 "
            "dias seguintes que os de nota mais baixa.")


def montar(para_frente: "dict | None") -> "dict | None":
    """Dados prontos para o template, ou None se não há teste gravado."""
    r = (para_frente or {}).get(_HORIZONTE)
    if not isinstance(r, dict):
        return None
    out = {
        "notas_desde": _data(r.get("notas_desde")),
        "primeiro_resultado": _data(r.get("primeiro_resultado_ts")),
        "tem_resultado": "spearman" in r and bool(r.get("faixas")),
    }
    if not out["tem_resultado"]:
        return out
    faixas = r.get("faixas") or {}
    out["frase"] = _frase(r.get("spearman"))
    out["pares"] = r.get("pares") or 0
    out["itens"] = r.get("itens") or 0
    out["dias"] = r.get("dias") or 0
    out["linhas"] = [
        {"rotulo": rotulo, "n": f["n"], "mediana": _pct(f.get("mediana_pct")),
         "subiu_taxa": f.get("passou_taxa_pct"), "caiu": f.get("caiu_pct")}
        for chave, rotulo in _FAIXAS if (f := faixas.get(chave))]
    todos, top = r.get("todos") or {}, r.get("top20") or {}
    if top.get("pares") and todos.get("pares"):
        out["top20"] = {"mediana": _pct(top.get("mediana_pct")),
                        "todos": _pct(todos.get("mediana_pct")),
                        "n": top["pares"]}
    regua_nova = (r.get("por_regua") or {}).get("csmarket_livro_completo")
    out["regua_nova_medida"] = bool(regua_nova and regua_nova.get("pares"))
    out["taxa_pct"] = _TAXA_PCT
    return out


def para_o_metodo() -> "dict | None":
    if not ligada():
        return None
    from lodout.public_site import backtest_diario
    return montar(backtest_diario.ler().get("para_frente"))
