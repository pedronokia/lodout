"""Último recurso grátis da coleta: só o item que ninguém trouxe (01/01/2027)."""
import time

import httpx
import pytest

from lodout import _paths, fonte_apiskins as ap, fonte_csmarket as fc, tentativas
from lodout.public_site import worker

DIA = 86400


@pytest.fixture(autouse=True)
def dados(tmp_path, monkeypatch):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setenv("LODOUT_RESERVA_POR_ITEM", "1")
    monkeypatch.setenv("LODOUT_RESERVA_APISKINS", "1")
    monkeypatch.setenv("LODOUT_APISKINS_KEY", "segredo")
    fc._CONTEXTO.clear()
    yield tmp_path
    fc._CONTEXTO.clear()


def _rede(monkeypatch, mudou_h=1, ask=3.0, bid=2.8):
    pedidos = []

    def pedir(rota, nomes):
        pedidos.append((rota, list(nomes)))
        preco = ask if rota == "offers" else bid
        return [{"market_hash_name": n, rota: [
            {"provider": "dmarket", "price": 1.0, "changed_ms": None},
            {"provider": "steam", "price": preco, "changed_ms": (time.time() - mudou_h * 3600) * 1000}]}
            for n in nomes]
    monkeypatch.setattr(ap, "_pedir", pedir)
    return pedidos


def _lst(ts, **kw):
    return {"disponivel": True, "ask": 3.1, "bid": 2.9, "anuncios": 55, "encomendas": 400,
            "vendas_24h": 9, "mediana": 3.0, "ts": ts, "busca_ts": ts, **kw}


@pytest.mark.parametrize("var", ["LODOUT_RESERVA_APISKINS", "LODOUT_APISKINS_KEY"])
def test_desligada_ou_sem_chave_nao_toca_na_rede(monkeypatch, var):
    pedidos = _rede(monkeypatch)
    monkeypatch.delenv(var)
    assert ap.precos(["A"]) == {} and not pedidos


def test_le_a_steam_e_nao_pede_de_novo_no_mesmo_dia(monkeypatch):
    pedidos, agora = _rede(monkeypatch), time.time()
    r = ap.precos(["A", "B"], agora)
    assert (r["A"]["ask"], r["A"]["bid"], r["A"]["origem"]) == (3.0, 2.8, "terceira")
    assert set(ap.precos(["A"], agora + 3600)) == {"A"} and len(pedidos) == 2
    assert "segredo" not in "".join(p.read_text() for p in _paths.DATA_DIR.rglob("*.json"))


@pytest.mark.parametrize("rede", [dict(mudou_h=30), dict(bid=9.0)])
def test_fonte_parada_ou_preco_cruzado_nao_entra(monkeypatch, rede):
    _rede(monkeypatch, **rede)
    assert ap.precos(["A", "B"]) == {} and tentativas.ler()[-1]["ok"] is False


def test_nunca_passa_da_cota(monkeypatch):
    # O preço "muda" sempre: aqui só a cota interessa.
    pedidos, agora = _rede(monkeypatch, mudou_h=-24 * 40), time.time()
    nomes = [f"i{n}" for n in range(150)]  # 2 lotes x 2 rotas
    for d in range(30):
        ap.precos(nomes, agora + d * DIA)
    assert len(pedidos) == 88 <= ap.LIMITE_30_DIAS  # 22 dias cobertos
    assert tentativas.ler()[-1]["motivo"] == "sem cota"
    assert ap.precos(nomes, agora + 31 * DIA)


def test_falha_de_rede_conta_na_cota_e_nao_derruba(monkeypatch):
    def cai(rota, nomes):
        raise httpx.ConnectError("https://api.apiskins.com")
    monkeypatch.setattr(ap, "_pedir", cai)
    assert ap.precos(["A"]) == {} and len(ap._ler()["consultas"]) == 1
    assert tentativas.ler()[-1]["motivo"] == "ConnectError"


@pytest.mark.parametrize("frescos,pede", [(18, False), (17, True)])
def test_worker_pede_so_o_que_ninguem_trouxe(monkeypatch, frescos, pede):
    agora, ordem = time.time(), [f"i{n}" for n in range(20)]
    pedidos = _rede(monkeypatch)
    fc.gravar_livro_do_dia({n: _lst(agora - 3 * DIA) for n in ordem}, agora - 3 * DIA)
    fc._CONTEXTO.update(ts=agora, cambio=5.0, listagens={n: _lst(agora) for n in ordem[:frescos]})
    n = worker._terceira_fonte(ordem)
    assert n == (20 - frescos if pede else 0)
    if pede:
        assert pedidos[0][1] == ordem[frescos:]
        x = fc._CONTEXTO["listagens"][ordem[-1]]
        assert (x["ask"], x["bid"], x["encomendas"], x["anuncios"]) == (3.0, 2.8, 400, 55)
        # A página diz de quando é a contagem; o dado do dia anterior não vira novo.
        assert x["fila_guardada_ts"] == pytest.approx(agora - 3 * DIA)
        assert set(fc.inteiros(fc._CONTEXTO, ordem)) <= set(ordem[frescos:])


def test_sem_contagem_guardada_nao_inventa(monkeypatch):
    _rede(monkeypatch)
    fc._CONTEXTO.update(cambio=5.0, listagens={})
    assert worker._terceira_fonte(["Novo"]) == 0


def test_publico_nao_cita_a_fonte():
    site = _paths.Path(__file__).resolve().parent.parent / "lodout" / "public_site"
    for arq in (*site.rglob("*.html"), site / "changelog.py", *site.glob("i18n*.py")):
        assert "apiskins" not in arq.read_text(encoding="utf-8").lower(), arq.name


def test_producao_liga_e_leva_a_chave():
    raiz = _paths.Path(__file__).resolve().parent.parent
    assert "LODOUT_RESERVA_APISKINS=1" in (raiz / "docker-compose.oracle.yml").read_text(encoding="utf-8")
    assert "LODOUT_APISKINS_KEY=${LODOUT_APISKINS_KEY:-}" in (raiz / "docker-compose.public-site.yml").read_text(encoding="utf-8")
    deploy = (raiz / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
    assert 'LODOUT_APISKINS_KEY="${APISKINS_KEY:-}"' in deploy and ",APISKINS_KEY" in deploy
