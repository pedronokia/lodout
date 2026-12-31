"""Lentidão de 26/12: contas repetidas a cada visita ficam guardadas, e o
backtest sai do horário de visita. Nada do que a página mostra muda."""
from __future__ import annotations

import copy
import re
import time
from datetime import datetime
from pathlib import Path

import pytest

from lodout import _paths, scan_store
from lodout.public_site import backtest_diario, catalogo, fmt, server, worker, wsgi


def _itens(nota=80):
    base = {"verdict": "", "pump_risk": {"level": "low"}, "volume": 30, "supply": 90}
    lista = [dict(base, name=f"AK-47 | Teste {i} (Field-Tested)", score=nota - i, price=20.0 + i,
                  category="Rifles", is_container=False,
                  breakdown=[{"factor": "trend", "delta": 8, "label": "Subindo (+8)"}])
             for i in range(12)]
    lista.append(dict(base, name="Recoil Case", score=60, price=3.0, category="Caixas",
                      is_container=True, breakdown=[]))
    return lista


@pytest.fixture
def cliente(monkeypatch, tmp_path):
    monkeypatch.setattr(scan_store, "_DEFAULT_PATH", tmp_path / "scan.json")
    server._LISTAS_PRONTAS.clear()
    scan_store.save_last_scan("all", _itens(), now=time.time() - 600)
    app = server.create_app()
    app.config["TESTING"] = True
    yield app.test_client()
    server._LISTAS_PRONTAS.clear()


def _miolo(html: str) -> str:
    html = re.sub(r'(nonce|name="csrf_token" value)="[^"]*"', "", html)
    return html.split("<main", 1)[1].split("</main>", 1)[0]


@pytest.mark.parametrize("rota", ["/guias", "/caixas"])
def test_pagina_guardada_sai_igual_e_sem_refazer_a_conta(cliente, monkeypatch, rota):
    primeira = _miolo(cliente.get(rota).get_data(as_text=True))
    contas = []
    original = server._candidatos_filtrados
    monkeypatch.setattr(server, "_candidatos_filtrados",
                        lambda *a, **k: contas.append(1) or original(*a, **k))
    assert _miolo(cliente.get(rota).get_data(as_text=True)) == primeira
    assert contas == []
    server._LISTAS_PRONTAS.clear()
    assert _miolo(cliente.get(rota).get_data(as_text=True)) == primeira
    assert contas


def test_idioma_nao_se_mistura(cliente):
    cliente.get("/caixas")
    cliente.set_cookie("pref_idioma", "en")
    ingles = cliente.get("/caixas").get_data(as_text=True)
    assert "Recoil Case" in _miolo(ingles) and "Caixa do Coice" not in _miolo(ingles)


def test_rodada_do_top_com_o_mesmo_horario_atualiza_as_listas(cliente):
    """A rodada rápida regrava a coleta com o MESMO `ts` (26/12)."""
    scan = scan_store.load_last_scan()
    antes = server._base_candidatos_scan(scan)
    novos = _itens()
    novos[5]["score"] = 99
    scan_store.save_last_scan("all", novos, now=scan["ts"])
    depois = server._base_candidatos_scan(scan_store.load_last_scan())
    assert antes[0]["name"] != novos[5]["name"] == depois[0]["name"]


def test_scan_que_nao_veio_do_arquivo_nao_e_guardado(cliente):
    scan_store.load_last_scan()
    assert scan_store.versao({"ts": 1.0, "results": _itens()}) is None
    assert scan_store.versao(None) is None


def test_consulta_do_catalogo_guardada_ate_o_banco_mudar(monkeypatch, tmp_path):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(catalogo, "CAMBIO_FIXO", 5.0)
    catalogo._consultas.clear()

    def grava(nome):
        conn = catalogo.conectar()
        with conn:
            conn.execute("INSERT INTO itens (nome, nome_pt, busca, preco, a_venda, categoria,"
                         " versao, atualizado_em) VALUES (?,?,?,?,?,?,?,?)",
                         (nome, nome, catalogo.texto_busca(nome), 2.0, 5, "Rifles", "normal", time.time()))
        conn.close()

    grava("AK-47 | Um (Field-Tested)")
    idas = []
    original = catalogo._conectar_leitura
    monkeypatch.setattr(catalogo, "_conectar_leitura", lambda: idas.append(1) or original())
    total, linhas = catalogo.consultar({"busca": "ak-47"})
    assert total == 1 and linhas[0]["preco"] == 10.0
    linhas[0]["preco"] = -1  # quem recebe pode mexer: a guardada não muda
    assert catalogo.consultar({"busca": "ak-47"})[1][0]["preco"] == 10.0
    assert catalogo.contar_por_categoria({"busca": "ak-47"}) == {"Rifles": 1}
    assert catalogo.contar_por_categoria({"busca": "ak-47"}) == {"Rifles": 1}
    assert len(idas) == 2
    grava("AK-47 | Dois (Field-Tested)")
    assert catalogo.consultar({"busca": "ak-47"})[0] == 2
    assert catalogo.consultar({"busca": "ak-47"}, ["AK-47 | Um (Field-Tested)"])[0] == 1
    for i in range(catalogo._CONSULTAS_MAX + 5):
        catalogo.consultar({"busca": f"x{i}"})
    assert len(catalogo._consultas) <= catalogo._CONSULTAS_MAX
    catalogo._consultas.clear()


def test_backtest_so_comeca_de_madrugada(monkeypatch):
    def as_(h, m=0):
        return datetime(2026, 12, 27, h, m, tzinfo=fmt.FUSO_BR).timestamp()
    assert backtest_diario.segundos_ate_a_janela(as_(2)) == 0
    assert backtest_diario.segundos_ate_a_janela(as_(5, 59)) == 0
    assert backtest_diario.segundos_ate_a_janela(as_(6)) == 20 * 3600
    assert backtest_diario.segundos_ate_a_janela(as_(23)) == 3 * 3600

    chamadas, sonos = [], []
    monkeypatch.setenv("LODOUT_BACKTEST_DIARIO", "1")
    monkeypatch.setattr(backtest_diario, "rodar_em_processo_filho", lambda: chamadas.append(1))
    monkeypatch.setattr(worker.time, "sleep", sonos.append)
    monkeypatch.setattr(backtest_diario, "segundos_ate_a_janela", lambda: 9000.0)
    worker._esperar(3600)  # a janela não cai nesta espera
    assert chamadas == [] and len(sonos) == 1
    worker._esperar(6 * 3600)
    assert chamadas == [1] and 9000.0 in sonos


def test_aquecimento_das_listas_vem_depois_do_pronto(cliente):
    wsgi.aquecer_listas(cliente.application)
    assert {c[0] for c in server._LISTAS_PRONTAS} == {"guias", "caixas"}
    wsgi.aquecer_listas(None)  # falha não derruba o vigia
    fonte = Path(wsgi.__file__).read_text(encoding="utf-8")
    assert fonte.index("aquecimento.terminou()") < fonte.index("aquecer_listas(aplicacao)\n")


def test_paginas_tem_prioridade_de_processador():
    compose = (Path(__file__).parent.parent / "docker-compose.oracle.yml").read_text(encoding="utf-8")
    web = compose.split("  web:\n", 1)[1].split("\n  worker:\n", 1)[0]
    assert "cpu_shares: 4096" in web


def test_busca_nao_altera_os_itens_guardados(cliente):
    """A busca lê os itens guardados sem copiar: formatar a página não pode
    mexer neles."""
    scan = scan_store.load_last_scan()
    antes = copy.deepcopy(list(server._base_guardada(scan)))
    for rota in ("/", "/catalogo?q=ak-47", "/catalogo?ver=lista", "/catalogo?nota_min=70",
                 "/catalogo?categoria=Rifles",
                 "/guias", "/caixas", "/comparar", "/api/recommendations"):
        assert cliente.get(rota).status_code == 200
    assert list(server._base_guardada(scan)) == antes
    assert server._base_candidatos_scan(scan)[0] is not server._base_guardada(scan)[0]


def test_indice_da_busca_nao_muda_o_resultado(monkeypatch, tmp_path):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(catalogo, "CAMBIO_FIXO", 5.0)
    catalogo._consultas.clear()
    assert catalogo.preparar_busca() is False  # sem banco, não cria nada
    assert not catalogo._caminho_banco().exists()
    conn = catalogo.conectar()
    with conn:
        for i in range(60):
            nome = f"{'AK-47' if i % 2 else 'AWP'} | Cor {i} ({'Field-Tested' if i % 3 else 'Factory New'})"
            conn.execute("INSERT INTO itens (nome, nome_pt, busca, preco, a_venda, categoria, exterior,"
                         " versao, atualizado_em, icon) VALUES (?,?,?,?,?,?,?,?,?,?)",
                         (nome, nome, catalogo.texto_busca(nome), i % 7, i % 5, "Rifles",
                          "Field-Tested" if i % 3 else "Factory New", "normal", time.time(), f"i{i}"))
    casos = [({"busca": "ak-47"}, "relevancia"), ({"busca": "cor 1"}, "preco"),
             ({"exterior": "Factory New"}, "a_venda"), ({"preco_max": 12.0}, "nota")]

    def tudo():
        catalogo._consultas.clear()
        return [(catalogo.contar_por_categoria(f), catalogo.consultar(f, ["AK-47 | Cor 1 (Field-Tested)"], o, 9, 4))
                for f, o in casos]

    com = tudo()
    plano = " ".join(str(tuple(r)) for r in conn.execute(
        "EXPLAIN QUERY PLAN SELECT categoria, COUNT(*) FROM itens WHERE busca LIKE '%x%'"
        " AND atualizado_em >= 1 AND preco IS NOT NULL GROUP BY categoria"))
    assert f"COVERING INDEX {catalogo._INDICE_BUSCA}" in plano
    with conn:
        conn.execute(f"DROP INDEX {catalogo._INDICE_BUSCA}")
    conn.close()
    assert tudo() == com
    assert catalogo.preparar_busca() is True  # banco antigo ganha o índice
    assert catalogo.preparar_busca() is False
    catalogo._consultas.clear()


def test_busca_vazia_nao_remonta_as_palavras(cliente, monkeypatch):
    """O "Você quis dizer" usa as palavras guardadas e muda com a coleta."""
    server._PALAVRAS_COLETA.clear()
    contas = []
    real = catalogo.palavras_de
    monkeypatch.setattr(catalogo, "palavras_de", lambda t: contas.append(1) or real(t))
    for _ in range(2):
        assert "q=teste" in cliente.get("/catalogo?q=tesste").get_data(as_text=True)
    assert cliente.get("/api/sugestoes?q=tesste").get_json()
    assert len(contas) == 1
    # Em inglês a lista é outra ("Case", não "Caixa").
    cliente.set_cookie("pref_idioma", "en")
    assert "q=recoil" in cliente.get("/catalogo?q=recoill").get_data(as_text=True)
    assert len(contas) == 2
    # Coleta nova: palavra nova já é sugerida.
    novo = dict(_itens()[0], name="AWP | Asiimov (Field-Tested)")
    scan_store.save_last_scan("all", [novo, *_itens()], now=time.time())
    assert "q=asiimov" in cliente.get("/catalogo?q=asimov").get_data(as_text=True)
    server._PALAVRAS_COLETA.clear()
