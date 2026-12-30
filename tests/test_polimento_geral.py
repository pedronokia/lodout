"""Polimento geral (30/12): textos que passavam por cima de outros."""
from pathlib import Path

from lodout.public_site import changelog

SITE = Path(__file__).resolve().parent.parent / "lodout" / "public_site"
CSS = (SITE / "static" / "style.css").read_text(encoding="utf-8")
SECAO = CSS[CSS.index("/* 57. Polimento geral"):]
INDEX = (SITE / "templates" / "index.html").read_text(encoding="utf-8")


def test_ref_global_da_lista_e_pequena_e_quebra_dentro_da_coluna():
    regra = SECAO[SECAO.index("& table.tabela-itens .card-ref-buff163 {"):].split("}")[0]
    assert "var(--fs-2xs)" in regra and "white-space: normal" in regra and "display: block" in regra
    assert '<span class="sem-quebra">{{ c.ref_buff163.preco_txt }}</span>' in INDEX


def test_lista_do_celular_nao_mostra_celula_so_com_traco():
    assert INDEX.count("celula-vazia") == 2
    assert "td.celula-vazia { display: none; }" in SECAO[SECAO.index("max-width: 640px"):]


def test_aviso_no_alto_nao_desmonta_a_pagina_de_entrar():
    assert "main.entrar-painel:has(> .sugestao-idioma, > .aviso-idioma, > p.status) > .skins-coleta { grid-row: 2 / span 2; }" in SECAO


def test_icone_de_alerta_e_o_desenho_da_biblioteca():
    icones = (SITE / "templates" / "partials" / "_icons.html").read_text(encoding="utf-8")
    assert '{% elif nome in ("aviso", "alerta") %}' in icones and 'nome == "alerta"' not in icones


def test_changelog_do_polimento_tem_ingles():
    dia = next(e for e in changelog.ENTRADAS if e["data"] == "2026-12-30")
    assert len(dia["itens"]) == len(dia["itens_en"])
