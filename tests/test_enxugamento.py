"""Enxugamento de texto (31/12, pedido do usuário): "verdade curta na superfície,
prova atrás de um toque, detalhe operacional no painel interno"."""
import re
import time

import pytest
from werkzeug.security import generate_password_hash

from lodout import _paths, scan_store
from lodout.public_site import reserva, server

FC = "/item/Fracture%20Case"


def _sem_blocos(html):
    html = re.sub(r"<details.*?</details>", "", html, flags=re.S)
    return re.sub(r'<span class="selo-dado-painel ajuda-painel".*?</button></span>', "", html, flags=re.S)


@pytest.fixture
def cliente(monkeypatch, tmp_path):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(scan_store, "_HISTORICO_PATH", tmp_path / "historico.json")
    agora = time.time()
    res = [{"name": n, "category": "Caixas", "price": p, "score": 80, "supply": 90, "coletado_em": agora, "fonte": "csmarket",
            "case_label": "Descontinuada", "pump_risk": {"level": "low"}, "breakdown": []}
           for n, p in (("Fracture Case", 2.7), ("Clutch Case", 3.1))]
    monkeypatch.setattr(scan_store, "load_last_scan",
                        lambda *a, **k: {"ts": agora, "label": "x", "results": [dict(r) for r in res]})
    monkeypatch.setattr(server.encomenda, "precos_recentes", lambda *a, **k: [2.7] * 30)
    reserva.limpar_cache()
    yield server.create_app().test_client()
    reserva.limpar_cache()


def test_caixas_explicam_empate_e_ref_uma_vez(cliente):
    html = cliente.get("/caixas").get_data(as_text=True)
    lista = html.split('id="caixas-lista"', 1)[1].split("</ol>", 1)[0]
    assert lista.count("linha-container\"") == 2
    assert "Empate" not in lista and "ajuda-botao" not in lista and "popover" not in lista
    assert html.count("Os números ficam na página de cada item.") == 1


def test_item_mostra_numeros_e_explica_num_bloco_so(cliente):
    html = cliente.get(FC).get_data(as_text=True)
    visivel = _sem_blocos(html)
    for rotulo in ("Encomenda sugerida", "Empate com a taxa"):
        assert f"<dt>{rotulo}</dt>" in visivel
    assert "cobrir a taxa de" in html and "cobrir a taxa de" not in visivel
    assert html.count('id="detalhes-do-preco"') == 1 and "não a última venda" not in visivel
    assert "coletado agora há pouco" in visivel
    assert not re.search(r"<details[^>]*item-(detalhes-preco|contas-explica)[^>]* open", html)


def test_admin_guarda_a_conta_inteira_de_cada_coleta(cliente, monkeypatch):
    monkeypatch.setattr(server, "_ADMIN_PASSWORD_HASH", generate_password_hash("segredo"))
    scan_store.registrar_ciclo(282, 4.0, alvos=288, mantidos=9,
                               extras={"reserva": False, "do_dia": 200, "completados_por_item": 19})
    scan_store.registrar_ciclo(275, 1.0, alvos=288, mantidos=7, extras={"reserva": True})
    cliente.post("/admin/login", data={"senha": "segredo"})
    tab = cliente.get("/admin").get_data(as_text=True).split('class="admin-coletas"', 1)[1].split("</table>", 1)[0]
    linhas = [re.findall(r"<td[^>]*>(.*?)</td>", x) for x in tab.split("<tbody>", 1)[1].split("</tr>") if "<td" in x]
    por = {x[0]: x[1:-1] for x in linhas}
    assert set(por) == {"Parcial", "Sem a fila"}
    for nums in por.values():
        n = [int(v) for v in nums]
        assert n[0] == 288 == sum(n[1:]), nums


def test_saiba_mais_da_coleta_cinza_e_sem_linha():
    """31/12 (pedido do usuário): "Saiba mais" sem sublinhado e em cinza; clareia
    com o mouse, e o selo inteiro abre a explicação."""
    from pathlib import Path

    from lodout.public_site import server
    css = (Path(server.__file__).parent / "static" / "style.css").read_text(encoding="utf-8")
    assert "& .aviso-coleta-mais { color: var(--text-muted); text-decoration: none; }" in css
    assert "summary:hover .aviso-coleta-mais { color: var(--text-bright); }" in css


def test_sem_linha_no_mouse_e_ranking_so_com_o_numero():
    """31/12 (pedidos do usuário): no lugar da linha, o nome da skin
    fica na cor da raridade dela e acende, com luz em volta, ao passar o mouse; no Ranking, medalha menor e a nota sem a palavra à vista."""
    from pathlib import Path

    from lodout.public_site import server
    base = Path(server.__file__).parent
    css = (base / "static" / "style.css").read_text(encoding="utf-8")
    bloco = css.split("/* 77. Sem linha ao passar o mouse", 1)[1]
    assert "& footer.rodape a, & footer.rodape a:hover { text-decoration: none; }" in bloco
    assert "& .link-item:hover { color: var(--texto-mouse); }" in bloco
    for rar in ("consumer", "industrial", "milspec", "restricted", "classified", "covert", "dourado"):
        assert f":is(.raridade-{rar}, :has(.raridade-{rar})) {{ --nome-luz:" in bloco
    assert "color: var(--nome-rar, var(--cor-nome));" in bloco
    # Mais tarde, no mesmo dia: "achando ele muito forte". Um halo só, a 35%.
    assert "text-shadow: 0 0 10px color-mix(in srgb, var(--nome-luz, transparent) 35%, transparent);" in bloco
    assert "0 0 22px" not in bloco
    # 01/01/2027 (pedido do usuário): a medalha solta virou a pílula da seção 85.
    assert "ranking-medalha" not in css
    assert "&.pagina-ranking .nota-rotulo { position: absolute;" in bloco
    # A palavra continua no HTML, para leitor de tela.
    assert "nota_rotulo_html(it.media_int)" in (base / "templates" / "ranking.html").read_text(encoding="utf-8")
