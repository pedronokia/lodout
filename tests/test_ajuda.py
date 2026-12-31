"""A explicação guardada na própria frase (25/12, partials/_ajuda.html)."""
import re
import time
from pathlib import Path

import pytest

from lodout.public_site import estaticos_minificados, server

RAIZ = Path("lodout/public_site")
PREVISAO = "não é previsão de lucro"


@pytest.fixture
def cliente(monkeypatch):
    agora = time.time()
    itens = [{"name": "Fracture Case", "category": "Caixas", "is_container": True,
              "score": 94, "price": 2.38, "case_label": "", "breakdown": [],
              "pump_risk": {"level": "low"}, "volume": 9000, "supply": 900,
              "encomenda": {"maior": 2.33, "pedidos": 500},
              "liquidity_depth": {"days": 7.2, "band": "moderado", "label": "x"}}]
    monkeypatch.setattr(server.scan_store, "load_last_scan",
                        lambda *a, **k: {"ts": agora, "results": [dict(i) for i in itens]})
    fotos = [{"ts": agora - h * 3600,
              "items": [{"name": "Fracture Case", "score": 94, "position": 1}]}
             for h in (12, 6, 0)]
    monkeypatch.setattr(server.ranking, "load_snapshots", lambda *a, **k: fotos)
    monkeypatch.setattr(server.encomenda, "precos_recentes", lambda *a, **k: [2.0] * 30)
    return server.create_app().test_client()


def _sem_paineis(html):
    """O que se vê sem abrir nada: a página sem os painéis."""
    return re.sub(r'<span class="selo-dado-painel ajuda-painel".*?</button></span>', "",
                  html, flags=re.DOTALL)


@pytest.mark.parametrize("rota", ["/ranking", "/comparar?nomes=Fracture%20Case"])
def test_todo_botao_tem_painel_unico_e_nome(cliente, rota):
    # 31/12 (pedido do usuário): Caixas e o item trocaram os botões por um bloco
    # fechado único; ver test_enxugamento.py.
    html = cliente.get(rota).get_data(as_text=True)
    botoes = re.findall(r'<button type="button" class="ajuda-botao[^>]*popovertarget="([^"]+)"[^>]*aria-label="([^"]+)"', html)
    assert botoes, rota
    alvos = [b[0] for b in botoes]
    assert len(alvos) == len(set(alvos))
    for alvo, nome in botoes:
        assert html.count(f'id="{alvo}" popover') == 1
        assert nome.endswith(": ver explicação")
    # 25/12: o usuário achou feio o "?"; a frase é o botão.
    assert not re.search(r'class="ajuda-botao[^>]*>\s*\?\s*<', html)
    assert "ajuda.js" in html
    # Botão dentro de link não funciona no toque.
    for link in re.findall(r"<a [^>]*>.*?</a>", html, re.DOTALL):
        assert "ajuda-botao" not in link


def test_ranking_guarda_a_conta_e_mantem_a_resposta_a_vista(cliente):
    html = cliente.get("/ranking").get_data(as_text=True)
    visivel = _sem_paineis(html)
    # 31/12 (pedido do usuário): a explicação aparece uma vez, e não por linha.
    assert html.count("Vem do preço típico de 30 dias") == 1 and "Vem do preço típico" not in visivel
    # 28/12: o valor e o "Copiar" ficam à vista, sem "Não compensa hoje".
    assert 'data-copiar-preco="1,64"' in visivel and "31% abaixo do preço" not in html
    assert "Não compensa hoje" not in html and 'class="encomenda-steam"' in visivel
    # O aviso de honestidade não pode depender de um toque.
    assert PREVISAO in visivel
    assert "Liquidez e dias no Top 20" in html


def test_ajuda_em_ingles(cliente):
    cliente.set_cookie("pref_idioma", "en")
    html = cliente.get("/ranking").get_data(as_text=True)
    assert "see explanation" in html and "ver explicação" not in html
    assert "Liquidity and days in the Top 20" in html


def test_caixas_no_celular_mostram_o_valor_que_ordena():
    css = (RAIZ / "static/style.css").read_text(encoding="utf-8")
    js = (RAIZ / "static/caixas.js").read_text(encoding="utf-8")
    assert "#caixas-lista:not(.mostra-ref) .linha-container-detalhes" in css
    assert 'toggle("mostra-ref", ordemAtual === "premio")' in js
    assert "ajuda.js" in estaticos_minificados.ARQUIVOS


def test_posicao_do_preco_na_faixa_do_periodo():
    pos = server._posicao_na_faixa
    assert pos(15.0, [10.0, 12.0, 20.0]) == 50.0
    assert pos(10.0, [10.0, 12.0, 20.0]) == 0.0
    assert pos(20.0, [10.0, 12.0, 20.0]) == 100.0
    # Sem como desenhar com verdade: some em vez de chutar.
    assert pos(None, [10.0, 12.0, 20.0]) is None
    assert pos(15.0, [10.0, 20.0]) is None
    assert pos(10.0, [10.0, 10.0, 10.0]) is None
    assert pos(30.0, [10.0, 12.0, 20.0]) is None


def test_sem_sublinhado_pontilhado_no_site():
    css = (RAIZ / "static" / "style.css").read_text(encoding="utf-8")
    assert "underline dotted" not in css
