"""Segunda fonte da reserva por item (29/12/2026). DESLIGADA por padrão.

Quando a fonte principal para, `fonte_csmarket.completar_com_reserva` completa
o item com o preço do dia da fonte do catálogo e a média de vendas de 7 dias.
Esta fonte entra ANTES dela, se ligada: preço, maior encomenda e vendas de 24 h
do dia, inclusive de itens que a do catálogo não traz (cápsulas, facas raras).
O NÚMERO de encomendas e o de anúncios vêm item a item (30/12, `_encomendas`),
do plano Dev para cima. No grátis não há cota para isso, e segue a última contagem guardada (até 21 dias), nossa ou daqui.

Fonte: Steam Data API, documentação e termos lidos em 29/12/2026
(steamdataapi.com/docs): plano grátis com 20 consultas em lote por mês (10 por
dia); `GET /items/all` devolve o jogo inteiro e conta como 1; preços em
centavos de dólar; `latest` = menor anúncio na Steam, `buyorder` = maior
encomenda, `sold24h` = vendas de 24 h, `priceUpdatedAt` = hora do dado. Os
termos permitem site de preços e proíbem redistribuir a base: só os itens
pedidos ficam guardados, e nada disto sai na API pública.

Liga com `LODOUT_RESERVA_STEAMDATA=1` e a chave em `LODOUT_STEAMDATA_KEY`, só no
worker, e só com o ok do usuário (muda a nota dos itens completados nos dias em
que a fonte principal falha). Nada aqui consulta a Steam.
"""
from __future__ import annotations

import codecs
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable
from urllib.parse import quote

import httpx

from lodout import _paths, tentativas
from lodout._ambiente import ambiente

_logger = logging.getLogger(__name__)

_API = "https://steamdataapi.com/api/v1"
URL = _API + "/items/all"
# O grátis dá 20 por mês (steamdataapi.com/pricing, relido em 01/01/2027). Sem
# folga: passar do limite só devolve 429, sem cobrança, e cada lote é um dia coberto.
LIMITE_MES = 20
LIMITE_MES_PAGO = 60
_REUSA_H = 12.0          # a nova tentativa do ciclo (1 h, 2 h, 4 h) não gasta outra
_ESPERA_FALHA_H = 6.0
_UTIL_H = 24.0           # a mesma régua de `fonte_csmarket._UTIL_H`
_TIMEOUT_S = 60.0
_PRAZO_S = 300.0
_BUFFER_MAX = 2_000_000
_PAUSA_ITEM_S = 0.65     # o Dev permite 100 itens por minuto
_FILA_GUARDADA_H = 21 * 24.0  # a mesma validade de `fonte_csmarket._FILA_GUARDADA_H`


def ligado() -> bool:
    return str(ambiente("RESERVA_STEAMDATA", "0")).strip() == "1" and bool(_chave())


def principal() -> bool:
    """Conta como fonte principal (01/01/2027, `LODOUT_STEAMDATA_PRINCIPAL=1`):
    o item com os QUATRO dados do dia vale como dado do dia, e não como
    completado pela reserva. A conta da nota não muda."""
    return ligado() and str(ambiente("STEAMDATA_PRINCIPAL", "0")).strip() == "1"


def _tem_contagem(estado: dict) -> bool:
    """A última leitura trouxe as encomendas até o fim: há plano para isso."""
    return str(estado.get("encomendas") or "").endswith(", ok")


def _teto(estado: dict) -> int:
    """O plano pago dá 9.000 lotes por mês: 15 deixaria metade do mês sem."""
    return LIMITE_MES_PAGO if _tem_contagem(estado) else LIMITE_MES


def _adiantada(estado: dict, agora: float) -> bool:
    """No grátis, a cota do mês é repartida pelos dias (01/01/2027): gasta toda na
    primeira quinzena, a segunda ficaria sem vendas do dia."""
    if _tem_contagem(estado):
        return False
    dia = datetime.fromtimestamp(agora, timezone.utc).day
    return chamadas_no_mes(estado, agora) >= 1 + dia * LIMITE_MES / 31


def _chave() -> str:
    return str(ambiente("STEAMDATA_KEY", "") or "").strip()


def _arq_estado() -> Path:
    return _paths.DATA_DIR / "steamdata" / "estado.json"


def _arq_precos() -> Path:
    return _paths.DATA_DIR / "steamdata" / "precos.json"


def _ler(arq: Path) -> dict:
    dados = _paths.load_json_record(arq, {})
    return dados if isinstance(dados, dict) else {}


def _gravar(arq: Path, dados: dict) -> None:
    arq.parent.mkdir(parents=True, exist_ok=True)
    _paths.atomic_write_text(arq, json.dumps(dados, ensure_ascii=False))


def _mes(agora: float) -> str:
    return datetime.fromtimestamp(agora, timezone.utc).strftime("%Y-%m")


def chamadas_no_mes(estado: dict, agora: float) -> int:
    return int(estado.get("chamadas") or 0) if estado.get("mes") == _mes(agora) else 0


def _stream(url: str, **kw):
    """Ponto único de rede (os testes trocam por um falso). O httpx não segue
    desvio por padrão: o cabeçalho com a chave não vai para outro endereço."""
    return httpx.stream("GET", url, **kw)


def _pedir(caminho: str, params: dict) -> "tuple[int, dict]":
    """(código, corpo) de um item; 0 = falha de rede ou de formato."""
    try:
        r = httpx.get(_API + caminho, params=params, timeout=_TIMEOUT_S, headers={
            "Authorization": f"Bearer {_chave()}"})
        corpo = r.json() if r.status_code == 200 else {}
    except (httpx.HTTPError, ValueError):
        return 0, {}  # sem registrar a exceção: pode citar a requisição
    return r.status_code, corpo if isinstance(corpo, dict) else {}


def _objetos(partes: "Iterable[bytes]"):
    """Os itens de `"data": [...]`, um por vez: o arquivo aberto passa de 9 MB
    e o worker roda perto do limite de memória."""
    leitor, texto = json.JSONDecoder(), codecs.getincrementaldecoder("utf-8")()
    buf, dentro = "", False
    for parte in partes:
        buf += texto.decode(parte)
        if not dentro:
            i = buf.find('"data"')
            j = buf.find("[", i) if i >= 0 else -1
            if j < 0:
                if len(buf) > 10_000:
                    raise ValueError("resposta fora do formato")
                continue
            buf, dentro = buf[j + 1:], True
        pos = 0
        while True:
            while pos < len(buf) and buf[pos] in " \t\r\n,":
                pos += 1
            if pos < len(buf) and buf[pos] == "]":
                return
            try:
                obj, pos = leitor.raw_decode(buf, pos)
            except ValueError:
                break
            if isinstance(obj, dict):
                yield obj
        buf = buf[pos:]
        if len(buf) > _BUFFER_MAX:
            raise ValueError("resposta fora do formato")
    raise ValueError("resposta cortada no meio")


def _usd(centavos) -> "float | None":
    ok = isinstance(centavos, (int, float)) and not isinstance(centavos, bool)
    return round(centavos / 100, 4) if ok and centavos > 0 else None


def _ts(texto) -> "float | None":
    try:
        d = datetime.fromisoformat(str(texto).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp()


def _resumo(obj: dict) -> "dict | None":
    p = obj.get("prices") if isinstance(obj.get("prices"), dict) else {}
    ask, bid, ts = _usd(p.get("latest")), _usd(p.get("buyorder")), _ts(obj.get("priceUpdatedAt"))
    # Encomenda acima do anúncio = leituras de horas diferentes: não serve.
    if not ask or not ts or (bid and bid > ask):
        return None
    v = obj.get("sold24h")
    vendas = int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else None
    return {"ask": ask, "bid": bid, "vendas_24h": vendas, "ts": ts,
            "mediana": _usd(p.get("median"))}


def _inteiro(v) -> "int | None":
    ok = isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0
    return int(v) if ok else None


def _encomendas(nomes: "list[str]",
                completos: "dict[str, dict] | None" = None) -> "tuple[dict[str, dict], str]":
    """({nome: {encomendas, encomendas_ts, anuncios}}, como veio), um item por
    vez. Para no primeiro "sem cota": o grátis só dá 2 consultas por minuto.
    O lote `/buy-orders` (Scale) traz a mesma contagem (242 de 242 em 30/12),
    mas sem os anúncios; por isso não é usado. `completos` recebe também o
    preço e as vendas da mesma resposta."""
    out: "dict[str, dict]" = {}
    falhas, fim = 0, time.monotonic() + _PRAZO_S
    for nome in nomes:
        inicio = time.monotonic()
        codigo, corpo = _pedir("/items/" + quote(nome, safe=""), {"game": "cs2"})
        falhas = 0 if codigo in (200, 404) else falhas + 1
        if codigo in (401, 403, 429) or falhas >= 5 or inicio > fim:
            return out, f"parou (HTTP {codigo})"
        v = corpo.get("volume") if isinstance(corpo.get("volume"), dict) else {}
        n, ts = _inteiro(v.get("buyorderVolume")), _ts(corpo.get("priceUpdatedAt"))
        if n and ts:
            out[nome] = {"encomendas": n, "encomendas_ts": ts,
                         "anuncios": _inteiro(v.get("offerVolume"))}
            r = (_resumo({**corpo, "sold24h": v.get("sold24h")})
                 if completos is not None else None)
            if r:
                completos[nome] = {**r, **out[nome]}
        time.sleep(max(0.0, _PAUSA_ITEM_S - (time.monotonic() - inicio)))
    return out, "ok"


def _com_encomendas(itens: "dict[str, dict]", agora: float) -> str:
    """Põe a contagem em `itens`. O que não veio agora herda a que esta fonte
    já tinha dado, com a hora dela: o teste do plano pode acabar numa parada."""
    novas, como = _encomendas(sorted(itens))
    antigas = _ler(_arq_precos()).get("itens")
    for nome, i in itens.items():
        velha = (antigas or {}).get(nome) if isinstance(antigas, dict) else None
        if nome in novas:
            i.update(novas[nome])
        elif (isinstance(velha, dict) and velha.get("encomendas")
              and -3600 < agora - float(velha.get("encomendas_ts") or 0) < _FILA_GUARDADA_H * 3600):
            i.update(encomendas=velha["encomendas"], encomendas_ts=velha["encomendas_ts"])
    return f"{len(novas)} de {len(itens)}, {como}"


def _baixar(nomes: "set[str]", agora: float, estado: dict) -> "dict | None":
    # Conta ANTES de pedir: se o worker cair no meio, a consulta foi gasta.
    estado = {"mes": _mes(agora), "chamadas": chamadas_no_mes(estado, agora) + 1,
              "ultima_tentativa": agora, "ultimo_ok": estado.get("ultimo_ok")}
    _gravar(_arq_estado(), estado)
    itens: "dict[str, dict]" = {}
    motivo = None
    try:
        fim = time.monotonic() + _PRAZO_S

        def partes(resp):
            for p in resp.iter_bytes(65536):
                if time.monotonic() > fim:
                    raise ValueError("prazo esgotado")
                yield p
        with _stream(URL, params={"game": "cs2"}, timeout=_TIMEOUT_S, headers={
                "Authorization": f"Bearer {_chave()}"}) as resp:
            if resp.status_code != 200:
                motivo = f"HTTP {resp.status_code}"
            else:
                for obj in _objetos(partes(resp)):
                    nome = obj.get("marketHashName")
                    if nome in nomes:
                        r = _resumo(obj)
                        if r:
                            itens[nome] = r
    except (httpx.HTTPError, ValueError) as exc:
        motivo = type(exc).__name__  # sem a mensagem: pode citar a requisição
    if motivo is None and not itens:
        motivo = "sem itens"
    if motivo:
        _gravar(_arq_estado(), {**estado, "motivo": motivo})
        _logger.warning("Segunda fonte da reserva falhou: %s", motivo)
        tentativas.registrar("segunda", False, motivo=motivo, no_mes=estado["chamadas"])
        return None
    fila = None
    try:
        fila = _com_encomendas(itens, agora)
    except Exception as exc:  # o preço e as vendas já vieram: valem sozinhos
        fila = type(exc).__name__
        _logger.warning("Encomendas da segunda fonte falharam: %s", fila)
    _gravar(_arq_precos(), {"ts": agora, "itens": itens})
    _gravar(_arq_estado(), {**estado, "ultimo_ok": agora, "itens": len(itens),
                            "encomendas": fila})
    tentativas.registrar("segunda", True, itens=len(itens), pedidos=len(nomes),
                         encomendas=fila, no_mes=estado["chamadas"])
    return itens


def vale_tentar_de_novo(agora: "float | None" = None) -> bool:
    """A última consulta falhou (rede, servidor) e já dá para repetir dentro da
    cota (01/01/2027)? Sem isso, uma falha de segundos custava o dia inteiro."""
    agora = time.time() if agora is None else agora
    estado = _ler(_arq_estado())
    tentou = float(estado.get("ultima_tentativa") or 0)
    return (ligado() and tentou > float(estado.get("ultimo_ok") or 0)
            and agora - tentou >= _ESPERA_FALHA_H * 3600
            and chamadas_no_mes(estado, agora) < _teto(estado)
            and not _adiantada(estado, agora))


def precos(nomes: "Iterable[str]", agora: "float | None" = None) -> "dict[str, dict]":
    """{nome: {ask, bid, vendas_24h, ts[, encomendas, encomendas_ts, anuncios]}}
    em dólar, só com preço de menos de 24 h. Usa o arquivo guardado de até 12 h; senão gasta 1 consulta, dentro do
    teto do mês. Vazio se desligada, sem cota ou com falha."""
    agora = time.time() if agora is None else agora
    if not ligado():
        return {}
    nomes = set(nomes)
    guardado, estado = _ler(_arq_precos()), _ler(_arq_estado())
    itens = guardado.get("itens") if 0 <= agora - float(guardado.get("ts") or 0) < _REUSA_H * 3600 else None
    if not isinstance(itens, dict):
        if chamadas_no_mes(estado, agora) >= _teto(estado):
            _logger.warning("Segunda fonte da reserva: teto do mês (%d)", _teto(estado))
            return {}
        if (_adiantada(estado, agora)
                or agora - float(estado.get("ultima_tentativa") or 0) < _ESPERA_FALHA_H * 3600):
            return {}
        itens = _baixar(nomes, agora, estado) or {}
    return {n: i for n, i in itens.items() if n in nomes and isinstance(i, dict)
            and -3600 < agora - float(i.get("ts") or 0) < _UTIL_H * 3600}


def guardados() -> "dict[str, dict]":
    """O que a última consulta trouxe, de qualquer idade (sem rede), com a hora
    dela em `busca_ts`."""
    dados = _ler(_arq_precos())
    itens = dados.get("itens")
    return {n: {**i, "busca_ts": dados.get("ts")} for n, i in itens.items()
            if isinstance(i, dict)} if isinstance(itens, dict) else {}


def rapida(nomes: "list[str]") -> "dict[str, dict]":
    """Os quatro dados de poucos itens, um a um, para a rodada do Top 20 com a
    outra fonte parada (01/01/2027). Não gasta lote nem mexe no que a coleta
    guardou. Vazio sem plano para a contagem: o grátis só dá 20 por mês."""
    if not principal() or not _tem_contagem(_ler(_arq_estado())):
        return {}
    out: "dict[str, dict]" = {}
    _encomendas(nomes, out)
    return out


def painel(agora: "float | None" = None) -> dict:
    """Para o /admin/saude: uso do mês e última tentativa (sem a chave)."""
    agora = time.time() if agora is None else agora
    e = _ler(_arq_estado())
    return {"chamadas_no_mes": chamadas_no_mes(e, agora), "teto_do_mes": _teto(e), "principal": principal(),
            **{k: e.get(k) for k in ("ultima_tentativa", "ultimo_ok", "itens", "encomendas", "motivo")}}
