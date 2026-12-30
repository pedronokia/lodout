"""Pedido do usuário (30/12): o histórico da Steam só mostra o que o vendedor
recebeu; a conta aceita esse valor e calcula o que o comprador pagou."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from lodout import portfolio, trades
from lodout.public_site import server, user_portfolio, user_store, user_vendidos
from tests.test_inventario import _logado, client  # noqa: F401

SID = "76561198000009302"
JS = Path(server.__file__).parent / "static" / "conta.js"


def _pago(centavos):
    return (centavos + max(1, centavos // 20) + max(1, centavos // 10)) / 100


def test_recebido_vira_pago_e_volta_igual():
    """R$ 2,13 é o print do usuário."""
    assert _pago(213) == 2.44
    for c in range(1, 20_000):
        assert portfolio.recebe(_pago(c)) == c / 100
    venda = trades.build_trade("Cápsula", 0.0, _pago(213), 4, recebido=portfolio.recebe(_pago(213)))
    assert venda["net_received"] == 8.52 and venda["pnl"] == 8.52


@pytest.mark.skipif(shutil.which("node") is None, reason="sem node")
def test_conta_do_navegador_igual_a_do_servidor():
    js = JS.read_text(encoding="utf-8")
    funcoes = js[js.index("  function pagaPara("):js.index("  // Dois campos ligados")]
    saida = subprocess.run(
        ["node", "-e", funcoes + "for (var c = 1; c < 5000; c++) console.log(pagaPara(c / 100) + ' ' + recebeDe(c / 100));"],
        capture_output=True, text=True, check=True).stdout.split("\n")
    for c, linha in enumerate(saida[:-1], start=1):
        paga, recebe = map(float, linha.split())
        assert (paga, recebe) == (_pago(c), portfolio.recebe(c / 100)), c


def test_historico_mostra_o_valor_da_steam(client):  # noqa: F811
    user_store.save_user_json(SID, "portfolio", [
        {"name": "Caixa R", "cost": 1.0, "quantity": 4, "source": "steam",
         "fora_desde": 1_794_800_000.0}])
    _logado(client, SID)
    pagina = client.get("/conta").data.decode("utf-8")
    for texto in ("Você recebeu", "data-janela-vendi-recebeu", "data-janela-anuncio-recebe",
                  "No histórico da Steam aparece o que você recebeu"):
        assert texto in pagina, texto
    token = re.search(r'name="csrf_token" value="([^"]+)"', pagina).group(1)
    # Anúncio sem valor: só marca.
    client.post("/conta/posicoes/Caixa R/anunciado",
                data={"csrf_token": token, "anunciado": "1", "anuncio_preco": ""})
    [p] = user_portfolio.load_positions(SID)
    assert p["anunciado"] is True and not p.get("anuncio_preco")
    client.post("/conta/posicoes/Caixa R/vendido",
                data={"csrf_token": token, "sell_price": "2,44", "quantidade": "1", "confirmado": "1"})
    [v] = user_vendidos.load(SID)
    assert v["net_received"] == 2.13 and v["pnl"] == 1.13
    hist = client.get("/conta/historico").data.decode("utf-8")
    assert "R$ 2,13" in hist and "+R$ 1,13" in hist
