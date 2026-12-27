"""Ficha do item novo do catálogo (27/12): aba, raridade e imagem, sem rede."""
from __future__ import annotations

import json

import httpx
import pytest

from lodout import fichas_itens as fi, fonte_skinstrack as fs
from lodout.public_site import catalogo

AGORA = 1_800_000_000.0
_IMG = "https://community.akamai.steamstatic.com/economy/image/"
_H = "i0CoZ81Ui0m-9KwlBY1L_18myuGuq1wfhWSaZgMttyVfPaERSR0"


def _skin(nome, tipo="csgo_inventory_weapon_category_rifles", arma="AK-47",
          cor="#d32ce6", imagem=_IMG + _H):
    return {"market_hash_name": nome, "category": {"id": tipo}, "weapon": {"name": arma},
            "rarity": {"color": cor}, "image": imagem, "description": "é \"[x]\" }, {"}


class _Resp:
    def __init__(self, dados, status=200, etag='W/"a"', passo=7):
        self.corpo = dados if isinstance(dados, bytes) else json.dumps(
            dados, ensure_ascii=False, indent=1).encode()
        self.status_code, self.headers, self.passo = status, {"etag": etag}, passo

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPError("erro")

    def iter_bytes(self):
        for i in range(0, len(self.corpo), self.passo):
            yield self.corpo[i:i + self.passo]


@pytest.fixture
def rede(monkeypatch):
    for arq in (catalogo._caminho_banco(), fi._arq_estado(), fs._arq_estado()):
        for extra in ("", "-wal", "-shm"):
            arq.with_name(arq.name + extra).unlink(missing_ok=True)
    monkeypatch.setenv("LODOUT_FICHAS_ITENS", "1")
    arquivos, chamadas = {}, []

    def stream(url, headers=None, **kw):
        nome = url.rsplit("/", 1)[1]
        chamadas.append((nome, (headers or {}).get("If-None-Match")))
        r = arquivos[nome]
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(fi, "_stream", stream)
    return arquivos, chamadas


def test_leitura_por_partes_aguenta_acento_e_colchete_no_texto():
    dados = [_skin("A"), _skin("★ Faca | É (Factory New)")]
    for passo in (1, 3, 5000):
        assert list(fi.objetos(_Resp(dados, passo=passo).iter_bytes())) == dados
    for ruim in (b'{"a": 1}', b'[{"a": 1}', b'<html>'):
        with pytest.raises(ValueError):
            list(fi.objetos([ruim]))


def test_item_novo_entra_na_aba_certa_com_imagem_e_raridade(rede):
    arquivos, chamadas = rede
    pesada = "csgo_inventory_weapon_category_heavy"
    arquivos["skins_not_grouped.json"] = _Resp([
        _skin("Souvenir AK-47 | Nova Skin (Factory New)"),
        _skin("Nova | Teste (Field-Tested)", pesada, "Nova", "#4b69ff"),
        _skin("Negev | Teste (Field-Tested)", pesada, "Negev", "#4b69ff"),
        _skin("★ Karambit | Teste (Factory New)", "sfui_invpanel_filter_melee",
              "Karambit", "#eb4b4b"),
    ])
    precos = {n: {"usd": 2.0, "anuncios": 3} for n in (
        "Souvenir AK-47 | Nova Skin (Factory New)", "Nova | Teste (Field-Tested)",
        "Negev | Teste (Field-Tested)", "★ Karambit | Teste (Factory New)",
        "AK-47 | Ninguem Conhece (Factory New)",
        "Zeus x27 | Olympus (Factory New)", "Charm | Baby Karat T")}
    fs.atualizar_catalogo(precos, AGORA)
    abas = {n: (catalogo.item(n) or {}).get("categoria") for n in precos}
    assert abas == {
        "Souvenir AK-47 | Nova Skin (Factory New)": "Rifles",
        "Nova | Teste (Field-Tested)": "Escopetas",
        "Negev | Teste (Field-Tested)": "Metralhadoras",
        "★ Karambit | Teste (Factory New)": "Facas",
        # Sem ficha, ou sem aba no site: segue de fora, nunca palpite.
        "AK-47 | Ninguem Conhece (Factory New)": None,
        "Zeus x27 | Olympus (Factory New)": None, "Charm | Baby Karat T": None}
    ak = catalogo.item("Souvenir AK-47 | Nova Skin (Factory New)")
    assert (ak["icon"], ak["raridade"], ak["versao"]) == (_H, "classified", "souvenir")
    assert catalogo.item("★ Karambit | Teste (Factory New)")["raridade"] == "dourado"
    assert fs._ler_estado()["catalogo_novos"] == {
        "inseridos": 4, "sem_categoria": 3, "imagens": 0}
    assert chamadas == [("skins_not_grouped.json", None)]


def test_completa_a_imagem_que_falta_e_nao_troca_a_que_existe(rede):
    arquivos, _ = rede
    conn = catalogo.conectar()
    catalogo.gravar(conn, "Caixas e cápsulas", [
        {"hash_name": "Teste Case", "price": 1.0, "icon": None},
        {"hash_name": "Outra Case", "price": 1.0, "icon": "da-steam"}], agora=AGORA)
    conn.close()
    arquivos["crates.json"] = _Resp([
        _skin("Teste Case", cor="#b0c3d9"), _skin("Outra Case")])
    fs.atualizar_catalogo({"Teste Case": {"usd": 1.0, "anuncios": 1}}, AGORA)
    assert catalogo.item("Teste Case")["icon"] == _H
    assert catalogo.item("Outra Case")["icon"] == "da-steam"
    assert catalogo.completar_imagens(
        {"Outra Case": {"icon": _H, "cor": "eb4b4b"}}) == 0


def test_imagem_de_outro_endereco_nao_entra():
    for url in ("https://exemplo.com/economy/image/" + _H, _IMG + _H + "/../x", None,
                "https://cdn.steamstatic.com/apps/730/icons/x.png"):
        assert fi.ficha(_skin("A", imagem=url), "skins_not_grouped.json")["icon"] is None


def test_nao_le_de_novo_o_que_ja_procurou(rede):
    arquivos, chamadas = rede
    nome = "AK-47 | Sem Ficha (Factory New)"
    arquivos["skins_not_grouped.json"] = _Resp([_skin("Outra (Factory New)")])
    assert fi.buscar([nome]) == {}
    arquivos["skins_not_grouped.json"] = _Resp(b"", status=304)
    assert fi.buscar([nome]) == {}
    # Nome novo na lista: precisa ler o arquivo inteiro outra vez.
    novo = "AK-47 | Chegou (Factory New)"
    arquivos["skins_not_grouped.json"] = _Resp([_skin(novo)])
    assert set(fi.buscar([nome, novo])) == {novo}
    assert [c[1] for c in chamadas] == [None, 'W/"a"', None]


def test_falha_ou_desligado_nao_atrapalha_os_precos(rede, monkeypatch):
    arquivos, chamadas = rede
    arquivos["skins_not_grouped.json"] = httpx.ConnectError("sem rede")
    precos = {"AK-47 | X (Factory New)": {"usd": 1.0, "anuncios": 1},
              "Teste Case": {"usd": 1.0, "anuncios": 1}}
    arquivos["crates.json"] = _Resp(b"[{", status=200)
    fs.atualizar_catalogo(precos, AGORA)
    assert catalogo.item("Teste Case") and not catalogo.item("AK-47 | X (Factory New)")
    chamadas.clear()
    monkeypatch.setenv("LODOUT_FICHAS_ITENS", "0")
    assert fi.buscar(precos) == {} and chamadas == []
