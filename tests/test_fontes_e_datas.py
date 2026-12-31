"""Uma fonte e uma cor para cada tipo de informação, e o período do Ranking
dito uma vez só (29/12, pedido do usuário)."""
import re
import time
from pathlib import Path

import pytest

from lodout.public_site import server

_CSS = Path(server.__file__).with_name("static").joinpath("style.css").read_text(encoding="utf-8")
DIA = 86400


def test_fonte_da_apple_so_no_topo_e_no_rodape_e_numero_tem_fonte_propria():
    bloco = _CSS[_CSS.index("/* 54. Uma fonte"):]
    topo = bloco[bloco.index("& header.topo"):]
    assert "--font-sans: var(--font-topo)" in topo[:topo.index("}")]
    # Pedido do usuário: ela fica no topo (29/12) e, desde 30/12, no rodapé.
    usos = [l for l in _CSS.splitlines() if "var(--font-topo)" in l]
    assert usos and all("& header.topo" in l or " footer.rodape" in l for l in usos)
    assert any(" footer.rodape {" in l for l in usos)
    pilhas = {n: re.search(rf"--font-{n}: ([^;]+);", _CSS)[1].split(",")[0] for n in ("topo", "titulo", "display", "sans", "num")}
    assert pilhas == {"titulo": "'Barlow Condensed'", "display": "'Barlow Semi Condensed'", "sans": "'Barlow'", "topo": "'Inter'", "num": "'Geist'"}
    # A licença da SF Pro não permite hospedar o arquivo dela no site.
    assert "SF-Pro" not in _CSS and "sf-pro" not in _CSS


def test_titulo_estreito_em_maiusculas_mas_nome_de_skin_nao():
    bloco = _CSS[_CSS.index("/* 55. Três larguras"):]
    regra = next(l for l in bloco.splitlines() if "var(--font-titulo)" in l)
    assert "text-transform: uppercase" in regra
    assert ".titulo-item" in regra and "summary *" in regra  # item e FAQ são para ler


def test_fonte_do_sistema_so_nos_aparelhos_da_apple(monkeypatch):
    # No Chrome do Windows e do Android, BlinkMacSystemFont vira a fonte do
    # sistema: fora do bloco da Apple, a Inter tem de vir primeiro (29/12).
    css = re.sub(r"/\*.*?\*/", "", _CSS, flags=re.S)
    assert css.count("BlinkMacSystemFont") == 1
    bloco = css[css.index(':root[data-so="apple"]'):]
    assert "--font-topo: -apple-system, BlinkMacSystemFont," in bloco[:bloco.index("}")]
    assert re.search(r"--font-topo: ([^;]+);", css)[1].startswith("'Inter'")
    c = server.create_app().test_client()
    for ua, apple in (("Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/140", False),
                      ("Mozilla/5.0 (Linux; Android 15) Chrome/140 Mobile", False),
                      ("Mozilla/5.0 (iPhone; CPU iPhone OS 19_0 like Mac OS X)", True),
                      ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)", True)):
        html = c.get("/faq", headers={"User-Agent": ua}).get_data(as_text=True)
        assert ('data-so="apple"' in html) is apple
        assert ("inter-latin-opsz" in html) is not apple


def test_texto_comum_nao_e_branco():
    raiz = {n: re.search(rf"--{n}: (#[0-9A-Fa-f]{{6}});", _CSS)[1] for n in
            ("text-bright", "cor-nome", "text", "cor-leitura", "text-muted")}
    claridade = [sum(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in raiz.values()]
    assert claridade == sorted(claridade, reverse=True) and len(set(claridade)) == 5
    assert max(claridade) < 3 * 255


@pytest.fixture
def ranking(monkeypatch):
    agora = time.time()
    nomes = ["AK-47 | Redline (Field-Tested)", "AWP | Asiimov (Field-Tested)", "Fracture Case"]
    monkeypatch.setattr(server.scan_store, "load_last_scan", lambda *a, **k: {"ts": agora, "results": [
        {"name": n, "category": "Rifles", "score": 90, "price": 140.0, "breakdown": []} for n in nomes]})
    monkeypatch.setattr(server.ranking, "load_snapshots", lambda *a, **k: [])
    monkeypatch.setattr(server.notas_historico, "ranking_consistente", lambda *a, **k: {
        "modo": "media", "coletas": 5, "desde": agora - 7 * DIA, "dias_reserva": 0,
        "itens": [{"name": n, "media": 90, "dias_no_top": 5, "presenca_pct": 80} for n in nomes]})
    # 40 dias, de 100 a 140: +5,3% em 7 dias e +27,3% em 30.
    monkeypatch.setattr(server, "_historico_do_item", lambda n: [
        {"ts": agora - (40 - i) * DIA, "price": 100.0 + i} for i in range(41)])
    c = server.create_app().test_client()

    def abrir(periodo):
        html = c.get(f"/ranking?periodo={periodo}").get_data(as_text=True)
        main = html[html.index("<main"):html.index("</main>")]
        visivel = re.sub(r'<span class="visualmente-oculto">.*?</span>', " ", main)
        visivel = re.sub(r'<span class="selo-dado-painel.*?</button></span>', " ", visivel, flags=re.S)
        return main, re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", visivel))
    return abrir


def test_ranking_diz_o_periodo_uma_vez(ranking):
    main, texto = ranking("7d")
    # Só no botão escolhido no topo.
    assert texto.count("7 dias") == 1 and "5 dias" not in texto
    assert "desde" not in texto and "Como a média é feita" in texto
    assert "Média de 5 coletas desde" in main


def test_variacao_do_preco_segue_o_periodo_escolhido(ranking):
    assert "5,3%" in ranking("7d")[1]
    main, texto = ranking("30d")
    assert "27,3%" in texto and "5,3%" not in texto and "Subiu 27,3% em 30 dias" in main
    # Sem 90 dias guardados não há coluna, nem porcentagem de outro período.
    main, texto = ranking("90d")
    assert "%" not in texto and "Preço no período" not in texto
