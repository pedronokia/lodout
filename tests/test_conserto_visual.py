"""Conserto geral do visual (27/12): o que quebrou na folha aberta não volta."""
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1] / "lodout" / "public_site"
CSS = (RAIZ / "static" / "style.css").read_text(encoding="utf-8")
CAMADA = CSS[CSS.index("Conserto geral do visual novo"):]


def _modelo(nome):
    return (RAIZ / "templates" / nome).read_text(encoding="utf-8")


def test_painel_das_cores_nao_e_cortado_pela_tabela():
    assert re.search(r"& \.ranking-top20 \{ overflow: visible; \}", CAMADA)


def test_imagem_do_item_desvanece_sem_cobrir_o_titulo():
    regra = CAMADA[CAMADA.index("& .hero-imagem.item-hero-imagem {"):].split("}", 1)[0]
    assert "mask-composite: intersect" in regra
    assert "overflow: visible" not in regra


def test_nota_fraca_tem_uma_cor_so():
    assert "& .nota-baixa, & .nota-rotulo-baixa { color: var(--danger-selo); }" in CAMADA


def test_item_diz_a_palavra_da_nota():
    assert "{{ nota_rotulo_html(item.score) }}" in _modelo("item.html")


def test_divisor_da_busca_so_diz_sem_nota_quando_nenhum_tem():
    index = _modelo("index.html")
    com_nota = "busca_sel and itens_catalogo|rejectattr('score', 'none')|list"
    assert index.count(com_nota) == index.count("t('Mais resultados.") == 2


def test_veja_tambem_das_caixas_traz_imagem(monkeypatch):
    from lodout.public_site import server
    item = {"name": "Kilowatt Case", "category": "Cases", "price": 2.0}
    scan = {"results": [{"name": "Clutch Case", "category": "Cases", "price": 2.1,
                         "score": 55, "icon": "abc"},
                        {"name": "Recoil Case", "category": "Cases", "price": 2.2,
                         "score": 50}]}
    monkeypatch.setattr(server, "url_for", lambda rota, **k: f"/{rota}/{k.get('hash_icone', '')}")
    itens, _url = server._similares_para_comparar(scan, item)
    assert itens[0]["icon_url"] == "/icone_cache/abc"
    assert itens[1]["icon_url"] is None


def test_exemplo_do_simulador_separa_o_milhar():
    simulador = _modelo("partials/_simulador.html")
    assert simulador.count("'{:,.2f}'.format(") == 2
    # O valor que vai para o campo segue sem ponto de milhar.
    assert 'data-valor="{{ _ex_oferta }}"' in simulador


def test_uma_venda_no_dia_sai_em_ingles():
    from lodout.public_site.i18n_en import PADROES
    achados = [re.fullmatch(p, "Nas últimas 24 h: 1 venda.") for p, _ in PADROES]
    regra = next((f, m) for (_, f), m in zip(PADROES, achados) if m)
    assert regra[0](regra[1]) == "Last 24 h: 1 sale."


def test_celular_pequeno_nao_estoura_a_loja():
    bloco = CAMADA[CAMADA.index("(max-width: 379px)"):]
    assert "& section.onde-comprar .parceiro-compra-link { flex-wrap: wrap; }" in bloco


def test_veja_tambem_e_destaques_dizem_a_palavra_da_nota():
    item = _modelo("item.html")
    assert "{{ nota_rotulo_html(p.score) }}" in item
    assert "{{ nota_rotulo_html(sim.score) }}" in item
    assert "{{ nota_rotulo_html(s.score) }}" in _modelo("partials/_skins_da_coleta.html")


def test_colecao_nao_repete_a_palavra():
    assert "if not origem.colecoes[0].nome.startswith('Coleção')" in _modelo("item.html")


def test_busca_com_nota_em_tudo_usa_uma_grade_so():
    index = _modelo("index.html")
    assert "set tudo_com_nota = busca_sel and not itens_catalogo|selectattr('score', 'none')|list" in index
    fim = index.index("divisor-catalogo-fim")
    assert index.rindex("cartao_catalogo(c)", 0, fim) > index.index("if not tudo_com_nota")


def test_titulo_menor_vale_so_na_busca():
    """A página inicial normal (com a skin em destaque) mantém o título grande."""
    css = (RAIZ / "static" / "style.css").read_text(encoding="utf-8")
    volta = css.split("/* Terceira volta", 1)[1].split("/* Celular pequeno (320 a 379", 1)[0]
    regras = [linha for linha in volta.splitlines() if "home-abertura-enxuta" in linha or "home-tese-enxuta" in linha]
    assert regras
    assert all(":not(:has(.home-abertura-skin))" in linha for linha in regras)
