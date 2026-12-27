"""Preço das lojas parceiras na página do item (07/12, pedido do usuário:
"no preço do item já precisa aparecer o preço de outras lojas").

Só lojas parceiras (`public_site/afiliados.PARCEIROS`) e só o menor anúncio
visto, em dólar, com a hora em que o site o viu. Duas fontes:

- DMarket pela mesma API de preços da coleta (1 crédito por item). Roda
  DEPOIS da coleta e só com a sobra do mês: guarda `_POR_DIA_COLETA`
  créditos por dia que falta para a coleta da nota, mais a reserva da
  própria fonte. A coleta da nota nunca fica sem crédito por causa disto.
- Skinport e CSFloat pelos arquivos públicos por loja (mesma família do
  arquivo do catálogo), 1 download a cada `_RENOVA_H`. Só aparecem no site
  quando o código de afiliado da loja estiver configurado.

A Tradeit fica só com o link (decisão do usuário em 07/12: o preço dela
costuma ser quase o dobro do da Steam).

Liga com `LODOUT_PRECOS_LOJAS=1` no worker. A página só LÊ o banco: abrir
o item nunca consulta loja nenhuma. O site não diz de onde vem o preço
(decisão de 05/12); diz só a loja, que é para onde o link leva.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import time
from pathlib import Path

import httpx

from lodout import _paths
from lodout._ambiente import ambiente

_logger = logging.getLogger(__name__)

# slug do parceiro -> código da loja na API de preços
LOJAS_API = {"dmarket": "DMARKET"}
# slug do parceiro -> arquivo público por loja
LOJAS_ARQUIVO = {
    "skinport": "https://prices.csgotrader.app/latest/skinport.json",
    "csfloat": "https://prices.csgotrader.app/latest/csfloat.json",
}
_RENOVA_H = 20.0
_FRESCO_H = 36.0          # mais velho que isto não aparece no site
_POR_DIA_COLETA = 400     # créditos/dia guardados para a coleta da nota
_PARA_FALTANTES = 180     # da sobra, para buscar de novo quem faltou na coleta (27/12)
_SONDA_N = 5              # respostas sem preço fresco seguidas antes de parar
URL_PRICEMPIRE = "https://api.pricempire.com/v4/trader/items/prices?app_id=730"
_TIMEOUT_S = 90.0
_FAIXA_USD = (0.01, 200_000.0)


def _chave_pricempire() -> str:
    return str(ambiente("PRICEMPIRE_KEY", "") or "").strip()


def ligado() -> bool:
    return str(ambiente("PRECOS_LOJAS", "0")).strip() == "1"


def _pasta() -> Path:
    return _paths.DATA_DIR / "lojas"


def _arq_banco() -> Path:
    return _pasta() / "precos.sqlite3"


def _arq_estado() -> Path:
    return _pasta() / "estado.json"


def ler_estado() -> dict:
    dados = _paths.load_json_record(_arq_estado(), {})
    return dados if isinstance(dados, dict) else {}


def _gravar_estado(estado: dict) -> None:
    _arq_estado().parent.mkdir(parents=True, exist_ok=True)
    _paths.atomic_write_text(_arq_estado(), json.dumps(estado, ensure_ascii=False))


def _conectar() -> sqlite3.Connection:
    arq = _arq_banco()
    arq.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(arq), timeout=10)
    conn.execute("PRAGMA busy_timeout=10000")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""CREATE TABLE IF NOT EXISTS preco (
        loja TEXT NOT NULL,
        nome TEXT NOT NULL,
        usd REAL NOT NULL,
        anuncios INTEGER,
        ts REAL NOT NULL,
        PRIMARY KEY (loja, nome)
    )""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_preco_nome ON preco (nome, ts)")
    return conn


def _conectar_leitura() -> "sqlite3.Connection | None":
    arq = _arq_banco()
    if not arq.exists():
        return None
    try:
        conn = sqlite3.connect(f"file:{arq}?mode=ro", uri=True, timeout=5)
        conn.execute("PRAGMA busy_timeout=5000")
        return conn
    except sqlite3.Error:
        return None


def _usd(v) -> "float | None":
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    v = float(v)
    return v if _FAIXA_USD[0] <= v <= _FAIXA_USD[1] else None


def gravar(loja: str, precos: "dict[str, tuple]", ts: float) -> int:
    """Grava {nome: (usd, anúncios[, ts da fonte])} da loja; devolve quantos
    entraram. Sem o 3º campo, vale `ts` (hora da busca)."""
    linhas = [(loja, nome, v[0], v[1], v[2] if len(v) > 2 and v[2] else ts)
              for nome, v in precos.items()]
    if not linhas:
        return 0
    conn = _conectar()
    try:
        with conn:
            conn.executemany(
                "INSERT INTO preco (loja, nome, usd, anuncios, ts) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(loja, nome) DO UPDATE SET usd=excluded.usd, "
                "anuncios=excluded.anuncios, ts=excluded.ts", linhas)
    finally:
        conn.close()
    return len(linhas)


def precos_do_item(nome: str, lojas: "list[str] | None" = None,
                   agora: "float | None" = None) -> "dict[str, dict]":
    """{loja: {usd, anuncios, ts}} só com preço de até `_FRESCO_H`. Sem banco
    (worker nunca rodou isto) devolve {} sem criar arquivo."""
    agora = time.time() if agora is None else agora
    if not nome or not _arq_banco().exists():
        return {}
    conn = _conectar_leitura()
    if conn is None:
        return {}
    try:
        linhas = conn.execute(
            "SELECT loja, usd, anuncios, ts FROM preco WHERE nome = ? AND ts >= ?",
            (nome, agora - _FRESCO_H * 3600)).fetchall()
    except sqlite3.Error:
        _logger.warning("preço das lojas: leitura falhou", exc_info=True)
        return {}
    finally:
        conn.close()
    saida = {}
    for loja, usd, anuncios, ts in linhas:
        if lojas is not None and loja not in lojas:
            continue
        saida[loja] = {"usd": float(usd), "anuncios": anuncios, "ts": float(ts)}
    return saida


def precos_dos_itens(nomes: "list[str]", lojas: "list[str] | None" = None,
                     agora: "float | None" = None) -> "dict[str, dict[str, dict]]":
    """Consulta em lote `{nome: {loja: {usd, anuncios, ts}}}` (até `_FRESCO_H`).
    Uma única leitura SQLite para listas e páginas de guias (evita N+1)."""
    unicos = [n for n in dict.fromkeys(nomes or ()) if n]
    if not unicos or not _arq_banco().exists():
        return {}
    agora = time.time() if agora is None else agora
    corte = agora - _FRESCO_H * 3600
    lojas_set = set(lojas) if lojas is not None else None
    conn = _conectar_leitura()
    if conn is None:
        return {}
    saida: dict[str, dict[str, dict]] = {}
    try:
        # Fatia em blocos de 400 para respeitar o limite de parâmetros do SQLite
        for i in range(0, len(unicos), 400):
            bloco = unicos[i:i + 400]
            ph = ",".join("?" * len(bloco))
            linhas = conn.execute(
                f"SELECT nome, loja, usd, anuncios, ts FROM preco "
                f"WHERE nome IN ({ph}) AND ts >= ?",
                (*bloco, corte),
            ).fetchall()
            for nome, loja, usd, anuncios, ts in linhas:
                if lojas_set is not None and loja not in lojas_set:
                    continue
                saida.setdefault(str(nome), {})[str(loja)] = {
                    "usd": float(usd),
                    "anuncios": anuncios,
                    "ts": float(ts),
                }
    except sqlite3.Error:
        _logger.warning("preço das lojas (lote): leitura falhou", exc_info=True)
        return {}
    finally:
        conn.close()
    return saida

# ---------------------------------------------------------------- pela API

def _conta() -> "tuple[int | None, int | None]":
    """(créditos que restam, dias até renovar). Não gasta crédito."""
    from lodout import fonte_csmarket
    status, dados = fonte_csmarket._get("/v2/account", {})
    if status != 200 or not isinstance(dados, dict):
        return None, None
    uso = dados.get("usage") or {}
    resta, dias = uso.get("remaining"), uso.get("resets_in_days")
    return (int(resta) if isinstance(resta, (int, float)) else None,
            int(dias) if isinstance(dias, (int, float)) else None)


def orcamento(resta: "int | None", dias: "int | None") -> int:
    """Créditos que a loja pode gastar agora sem tirar da coleta da nota."""
    from lodout import fonte_csmarket
    if resta is None:
        return 0
    guardar = fonte_csmarket._RESERVA + _POR_DIA_COLETA * max(1, dias if dias is not None else 30)
    return max(0, resta - guardar)


def sobra_do_mes() -> int:
    """Créditos livres agora, sem tirar da coleta diária até o fim do mês."""
    return orcamento(*_conta())


def _buscar_api(nome: str, codigo: str, agora: "float | None" = None
                ) -> "tuple[int, tuple[float, int | None, float] | None]":
    """(status, (usd, anúncios, hora do dado na fonte) ou None). Preço com
    dado da fonte de mais de `_FRESCO_H` é descartado: em 07/12 a fonte
    congelou e o site mostraria preço velho como "visto há 2 h"."""
    from lodout import fonte_csmarket
    agora = time.time() if agora is None else agora
    status, dados = fonte_csmarket._get("/v2/listings/latest/aggregate", {
        "market_hash_name": nome, "markets": codigo, "currency": "USD"})
    if status != 200 or not isinstance(dados, dict):
        return status, None
    linha = next((l for l in dados.get("listings") or []
                  if isinstance(l, dict) and l.get("market") == codigo), None)
    if not linha or not linha.get("available"):
        return status, None
    usd = _usd(linha.get("ask_price"))
    if usd is None:
        return status, None
    ts = fonte_csmarket._ts_iso(linha.get("timestamp"))
    ts = agora if ts is None else min(ts, agora)
    if agora - ts >= _FRESCO_H * 3600:
        return status, None
    anuncios = linha.get("listings")
    return status, (usd, int(anuncios) if isinstance(anuncios, (int, float)) else None, ts)


def atualizar_pela_api(nomes: "list[str]", agora: "float | None" = None) -> "dict | None":
    """Menor anúncio da DMarket para os `nomes` (na ordem dada), 1x a cada
    `_RENOVA_H` por item e só dentro do `orcamento`. None se desligado."""
    from lodout import fonte_csmarket
    if not ligado() or not fonte_csmarket._chave():
        return None
    agora = time.time() if agora is None else agora
    resta, dias = _conta()
    # 26/12: a loja gastou a sobra inteira (1.706) logo depois da coleta e
    # `worker.rodada_faltantes`, que só roda com sobra, ficou sem nada.
    # 180 = 3 rodadas de até 60 itens.
    verba = max(0, orcamento(resta, dias) - _PARA_FALTANTES)
    gastos = {"consultas": 0, "com_preco": 0, "sem_preco": 0, "verba": verba,
              "parada": []}
    if verba > 0 and fonte_csmarket.fonte_parada():
        # A sondagem da coleta achou a fonte parada neste ciclo: a loja vem
        # pela mesma API, então nem tenta (o crédito iria para dado velho).
        _logger.warning("preço das lojas: fonte parada; sem consultas neste ciclo")
        verba = gastos["verba"] = 0
        gastos["parada"] = list(LOJAS_API)
    estado = ler_estado()
    vistos = estado.get("api_vistos") if isinstance(estado.get("api_vistos"), dict) else {}
    for slug, codigo in LOJAS_API.items():
        ja = vistos.get(slug) if isinstance(vistos.get(slug), dict) else {}
        novos: "dict[str, tuple]" = {}
        teste = frescos = 0
        for nome in nomes:
            if verba <= 0:
                break
            if agora - float(ja.get(nome) or 0) < _RENOVA_H * 3600:
                continue
            if teste >= _SONDA_N and not frescos:
                # As `_SONDA_N` primeiras respostas da loja vieram sem preço
                # fresco: o dado dela parou; o resto do crédito fica guardado.
                _logger.warning("preço das lojas: %s sem dado fresco nas %d "
                                "primeiras; parando", slug, _SONDA_N)
                gastos["parada"].append(slug)
                break
            status, preco = _buscar_api(nome, codigo, agora)
            time.sleep(fonte_csmarket._PAUSA_S)
            if status == 429:
                _logger.warning("preço das lojas: limite (429); parando")
                verba = 0
                break
            if status in (200, 404):
                # 404 = a loja não tem o item; também conta como visto
                # (custo 0 ou 1 crédito, sem repetir no mesmo dia).
                ja[nome] = agora
                if status == 200:
                    verba -= 1
                    gastos["consultas"] += 1
                    teste += 1
                    frescos += preco is not None
            if preco is not None:
                novos[nome] = preco
                gastos["com_preco"] += 1
            else:
                gastos["sem_preco"] += 1
        gravar(slug, novos, agora)
        # Só guarda quem foi visto nos últimos 2 dias (o arquivo não cresce).
        vistos[slug] = {n: t for n, t in ja.items() if agora - float(t) < 2 * 86400}
    estado["api_vistos"] = vistos
    estado["ultima_api"] = {"ts": agora, **gastos, "creditos_restantes": resta}
    _gravar_estado(estado)
    _logger.info("preço das lojas (API): %s", gastos)
    return gastos


# ------------------------------------------------------------ pelos arquivos

def _http_get(url: str, **kw) -> httpx.Response:
    """Ponto único de rede (os testes trocam por um falso)."""
    return httpx.get(url, **kw)


def ler_arquivo(slug: str, dados) -> "dict[str, tuple[float, int | None]]":
    """{nome: (usd, None)} pelo menor anúncio de cada formato de loja."""
    if not isinstance(dados, dict):
        raise ValueError(f"arquivo de {slug} fora do formato")
    out = {}
    for nome, v in dados.items():
        if not isinstance(v, dict):
            continue
        bruto = v.get("starting_at")
        if isinstance(bruto, dict):
            bruto = bruto.get("price")
        usd = _usd(bruto)
        if usd is not None:
            out[nome] = (usd, None)
    return out


def atualizar_pelos_arquivos(agora: "float | None" = None, forcar: bool = False) -> "dict | None":
    """Baixa o arquivo de cada loja (no máximo 1x por `_RENOVA_H`). Falha
    numa loja não impede a outra; None se desligado ou se não era hora."""
    if not ligado():
        return None
    agora = time.time() if agora is None else agora
    estado = ler_estado()
    if not forcar and agora - float(estado.get("ultimo_arquivo_ts") or 0) < _RENOVA_H * 3600:
        return None
    res = {}
    for slug, url in LOJAS_ARQUIVO.items():
        try:
            resp = _http_get(url, timeout=_TIMEOUT_S, follow_redirects=True,
                             headers={"User-Agent": "lodout.com (lojas)"})
            resp.raise_for_status()
            res[slug] = gravar(slug, ler_arquivo(slug, resp.json()), agora)
        except Exception as e:  # rede, formato: tenta de novo no próximo ciclo
            res[slug] = f"erro: {type(e).__name__}"
            _logger.warning("preço das lojas: arquivo de %s falhou (%s)", slug, type(e).__name__)
    estado["ultimo_arquivo_ts"] = agora
    estado["ultimo_arquivo"] = res
    _gravar_estado(estado)
    _logger.info("preço das lojas (arquivos): %s", res)
    return res


def ler_pricempire(dados) -> "dict[str, tuple[float, int | None]]":
    """Extrai {nome: (usd, anuncios)} da referência Buff163 do payload v4
    trader do Pricempire (`price` vem em centavos de dólar)."""
    if not isinstance(dados, list):
        raise ValueError("resposta do Pricempire fora do formato (esperava lista)")
    out: dict[str, tuple[float, int | None]] = {}
    for item in dados:
        if not isinstance(item, dict):
            continue
        nome = item.get("market_hash_name")
        if not nome or not isinstance(nome, str):
            continue
        for p in item.get("prices") or ():
            if not isinstance(p, dict) or p.get("provider_key") != "buff163":
                continue
            bruto = p.get("price")
            if isinstance(bruto, bool) or not isinstance(bruto, (int, float)):
                continue
            usd = _usd(float(bruto) / 100.0)
            if usd is None:
                continue
            cnt = p.get("count")
            anuncios = int(cnt) if isinstance(cnt, int) and not isinstance(cnt, bool) and cnt >= 0 else None
            out[nome] = (usd, anuncios)
            break
    return out


def atualizar_pricempire(agora: "float | None" = None, forcar: bool = False) -> "dict | None":
    """Baixa a referência global Buff163 em 1 chamada bulk pelo plano Trader
    grátis do Pricempire (no máximo 1x por `_RENOVA_H` ~ 36 req/mês de 1.000).
    Grava em `precos.sqlite3` sob `loja='buff163'`."""
    chave = _chave_pricempire()
    if not chave:
        return None
    agora = time.time() if agora is None else agora
    estado = ler_estado()
    if not forcar and agora - float(estado.get("ultimo_pricempire_ts") or 0) < _RENOVA_H * 3600:
        return None
    try:
        resp = _http_get(
            URL_PRICEMPIRE,
            timeout=120.0,
            follow_redirects=True,
            headers={
                "Authorization": f"Bearer {chave}",
                "User-Agent": "lodout.com (referencia)",
                "Accept": "application/json",
            },
        )
        resp.raise_for_status()
        precos = ler_pricempire(resp.json())
        n = gravar("buff163", precos, agora)
        res = {"buff163": n}
    except Exception as e:
        res = {"erro": type(e).__name__}
        _logger.warning("preço de referência (Pricempire) falhou (%s)", type(e).__name__)
    estado["ultimo_pricempire_ts"] = agora
    estado["ultimo_pricempire"] = res
    _gravar_estado(estado)
    _logger.info("preço de referência (Pricempire/Buff163): %s", res)
    return res


def resumo() -> dict:
    """Para o /admin (sem nomes nem preços)."""
    e = ler_estado()
    out = {k: e[k] for k in (
        "ultima_api", "ultimo_arquivo", "ultimo_arquivo_ts",
        "ultimo_pricempire", "ultimo_pricempire_ts",
    ) if k in e}
    if _arq_banco().exists():
        try:
            conn = _conectar()
            try:
                out["itens_por_loja"] = dict(conn.execute(
                    "SELECT loja, COUNT(*) FROM preco WHERE ts >= ? GROUP BY loja",
                    (time.time() - _FRESCO_H * 3600,)).fetchall())
            finally:
                conn.close()
        except sqlite3.Error:
            pass
    return out
