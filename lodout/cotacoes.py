"""Cotação do dólar e do euro para a troca de moeda do site (07/12, pedido
do usuário: "o site precisa da opção pra trocar de moeda").

Fonte: PTAX de venda do Banco Central (a mesma do dólar da coleta), pelo
serviço público Olinda. Só o WORKER consulta (no máximo 1x a cada
`_RENOVA_H`); a página lê `data/cotacoes.json` e nunca vai à rede. Se a
consulta falhar, o valor anterior fica; sem valor nenhum, a moeda some
do seletor e o site mostra reais.
"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from lodout import _paths

_logger = logging.getLogger(__name__)

URL = ("https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
       "CotacaoMoedaPeriodo(moeda=@moeda,dataInicial=@dataInicial,"
       "dataFinalCotacao=@dataFinalCotacao)")
MOEDAS = ("USD", "EUR")
# Reais por 1 unidade da moeda; fora da faixa é erro de leitura.
_FAIXA = {"USD": (3.0, 9.0), "EUR": (3.0, 10.0)}
_RENOVA_H = 12.0
# Cotação mais velha que isto não é usada (o Banco Central não publica no
# fim de semana nem em feriado, então 1 semana cobre qualquer pausa).
_VALIDA_DIAS = 10
_TIMEOUT_S = 30.0
_CACHE: dict = {"mtime": None, "dados": {}}


def _arquivo() -> Path:
    return _paths.DATA_DIR / "cotacoes.json"


def _http_get(url: str, **kw) -> httpx.Response:
    """Ponto único de rede (os testes trocam por um falso)."""
    return httpx.get(url, **kw)


def _consultar(moeda: str, agora: float) -> "tuple[float, str] | None":
    """(reais por unidade, data da cotação) do último boletim dos últimos
    7 dias. Prefere o boletim de fechamento do dia mais recente."""
    fim = datetime.fromtimestamp(agora, timezone.utc)
    ini = fim - timedelta(days=7)
    params = {
        "@moeda": f"'{moeda}'",
        "@dataInicial": ini.strftime("'%m-%d-%Y'"),
        "@dataFinalCotacao": fim.strftime("'%m-%d-%Y'"),
        "$format": "json",
        "$select": "cotacaoVenda,dataHoraCotacao,tipoBoletim",
    }
    try:
        resp = _http_get(URL, params=params, timeout=_TIMEOUT_S)
        if resp.status_code != 200:
            return None
        valores = [v for v in (resp.json().get("value") or []) if isinstance(v, dict)]
    except (httpx.HTTPError, ValueError, AttributeError):
        return None
    validos = []
    for v in valores:
        cot = v.get("cotacaoVenda")
        quando = str(v.get("dataHoraCotacao") or "")
        if isinstance(cot, bool) or not isinstance(cot, (int, float)) or not quando:
            continue
        lo, hi = _FAIXA[moeda]
        if lo <= float(cot) <= hi:
            fechamento = "fechamento" in str(v.get("tipoBoletim") or "").lower()
            validos.append((quando[:10], fechamento, quando, float(cot)))
    if not validos:
        return None
    # Dia mais recente; nele, o fechamento antes dos boletins intermediários.
    dia, _, quando, cot = max(validos)
    return cot, quando


def atualizar(agora: "float | None" = None, forcar: bool = False) -> "dict | None":
    """Busca as cotações (worker). None se ainda não era hora."""
    agora = time.time() if agora is None else agora
    atual = _paths.load_json_record(_arquivo(), {})
    atual = atual if isinstance(atual, dict) else {}
    if not forcar and agora - float(atual.get("ts") or 0) < _RENOVA_H * 3600:
        return None
    novo = dict(atual)
    for moeda in MOEDAS:
        r = _consultar(moeda, agora)
        if r is None:
            _logger.warning("cotação %s: consulta falhou; fica a anterior", moeda)
            continue
        novo[moeda] = {"brl": round(r[0], 4), "data": r[1], "visto": agora}
    novo["ts"] = agora
    _arquivo().parent.mkdir(parents=True, exist_ok=True)
    _paths.atomic_write_text(_arquivo(), json.dumps(novo, ensure_ascii=False))
    _logger.info("cotações: %s", {m: (novo.get(m) or {}).get("brl") for m in MOEDAS})
    return novo


def ler(agora: "float | None" = None) -> "dict[str, dict]":
    """{moeda: {brl, data}} só com cotação válida (página; sem rede)."""
    agora = time.time() if agora is None else agora
    arq = _arquivo()
    try:
        st = arq.stat()
    except OSError:
        return {}
    # Caminho + mtime em ns + tamanho: dois arquivos gravados no mesmo
    # instante (testes, troca de DATA_DIR) não se confundem.
    mtime = (str(arq), st.st_mtime_ns, st.st_size)
    if _CACHE["mtime"] != mtime:
        dados = _paths.load_json_record(arq, {})
        _CACHE["dados"] = dados if isinstance(dados, dict) else {}
        _CACHE["mtime"] = mtime
    saida = {}
    for moeda in MOEDAS:
        v = _CACHE["dados"].get(moeda)
        if not isinstance(v, dict):
            continue
        brl, visto = v.get("brl"), v.get("visto")
        if (isinstance(brl, (int, float)) and brl > 0 and isinstance(visto, (int, float))
                and agora - visto < _VALIDA_DIAS * 86400):
            saida[moeda] = {"brl": float(brl), "data": str(v.get("data") or "")[:10]}
    return saida
