"""Skins com página única (/skin/<endereço>, 01/01/2027, plano do pente-fino).

Uma página por skin, com todos os desgastes e versões, no lugar de uma por
desgaste: quem busca "awp dragon lore" quer a skin. A lista é pela procura no
Google no Brasil (média de 12 meses, Google Ads via DataForSEO, lida em
01/01/2027 em 260 nomes): entram as de 110 buscas por mês ou mais, da mais
procurada para a menos. AK-47 | Redline e Butterfly | Fade vieram sem número na
fonte e entraram por serem das mais conhecidas. Fora desta lista não há página:
centenas de páginas iguais e sem procura prejudicam o site no Google.
"""
from __future__ import annotations

import re

SKINS: tuple[str, ...] = (
    "AWP | Dragon Lore",
    "AWP | Gungnir",
    "AWP | Atheris",
    "M4A4 | Howl",
    "AWP | Asiimov",
    "AWP | Printstream",
    "AWP | Mortis",
    "AWP | Duality",
    "AWP | Medusa",
    "AWP | Neo-Noir",
    "AWP | Redline",
    "AWP | Acheron",
    "AK-47 | Slate",
    "M4A4 | Temukau",
    "AWP | Hyper Beast",
    "AWP | PAW",
    "AWP | Phobos",
    "AK-47 | Inheritance",
    "USP-S | Cortex",
    "★ Karambit | Doppler",
    "P90 | Asiimov",
    "AK-47 | Asiimov",
    "AK-47 | Case Hardened",
    "USP-S | Kill Confirmed",
    "★ Karambit | Fade",
    "★ Karambit | Case Hardened",
    "AWP | Pit Viper",
    "AWP | Chrome Cannon",
    "AWP | Worm God",
    "AK-47 | Vulcan",
    "AK-47 | Bloodsport",
    "AK-47 | Nightwish",
    "M4A4 | Neo-Noir",
    "M4A4 | Desolate Space",
    "M4A1-S | Black Lotus",
    "AWP | The Prince",
    "AWP | Lightning Strike",
    "AWP | Wildfire",
    "AWP | Oni Taiji",
    "AWP | Fever Dream",
    "AWP | Exoskeleton",
    "AWP | Sun in Leo",
    "AK-47 | Wild Lotus",
    "AK-47 | Frontside Misty",
    "AK-47 | Ice Coaled",
    "AK-47 | Searing Rage",
    "M4A4 | Tooth Fairy",
    "M4A4 | Etch Lord",
    "M4A1-S | Hyper Beast",
    "M4A1-S | Hot Rod",
    "M4A1-S | Cyrex",
    "M4A1-S | Vaporwave",
    "M4A1-S | Night Terror",
    "Desert Eagle | Printstream",
    "AWP | Man-o'-war",
    "AWP | Desert Hydra",
    "AK-47 | Fire Serpent",
    "AK-47 | Phantom Disruptor",
    "AK-47 | Uncharted",
    "AK-47 | Rat Rod",
    "M4A4 | Spider Lily",
    "Desert Eagle | Blaze",
    "Desert Eagle | Heat Treated",
    "★ Karambit | Gamma Doppler",
    "AWP | Fade",
    "AWP | Chromatic Aberration",
    "AK-47 | Neon Rider",
    "AK-47 | Gold Arabesque",
    "AK-47 | Hydroponic",
    "AK-47 | Cartel",
    "AK-47 | The Outsiders",
    "M4A4 | Poseidon",
    "M4A4 | 龍王 (Dragon King)",
    "M4A1-S | Printstream",
    "M4A1-S | Knight",
    "M4A1-S | Decimator",
    "M4A1-S | Flashback",
    "USP-S | Orion",
    "AWP | BOOM",
    "AWP | Graphite",
    "AK-47 | The Empress",
    "AK-47 | Point Disarray",
    "AK-47 | Aquamarine Revenge",
    "AK-47 | Legion of Anubis",
    "AK-47 | Head Shot",
    "AK-47 | Crossfade",
    "M4A4 | Asiimov",
    "M4A4 | Evil Daimyo",
    "M4A4 | Griffin",
    "M4A1-S | Golden Coil",
    "M4A1-S | Basilisk",
    "Glock-18 | Shinobu",
    "★ Karambit | Lore",
    "★ M9 Bayonet | Doppler",
    "MP9 | Starlight Protector",
    "AK-47 | Fuel Injector",
    "AK-47 | Neon Revolution",
    "M4A4 | Buzz Kill",
    "M4A1-S | Nightmare",
    "M4A1-S | Player Two",
    "M4A1-S | Icarus Fell",
    "USP-S | Ticket to Hell",
    "★ Karambit | Tiger Tooth",
    "★ Karambit | Marble Fade",
    "★ Karambit | Crimson Web",
    "★ Bayonet | Doppler",
    "P250 | Asiimov",
    "AWP | Containment Breach",
    "AWP | Corticera",
    "AK-47 | Jaguar",
    "M4A4 | The Emperor",
    "M4A4 | Hellfire",
    "M4A1-S | Mecha Industries",
    "M4A1-S | Blue Phosphor",
    "M4A1-S | Leaded Glass",
    "M4A1-S | Emphorosaur-S",
    "Desert Eagle | Kumicho Dragon",
    "Desert Eagle | Mecha Industries",
    "Desert Eagle | Conspiracy",
    "Desert Eagle | Trigger Discipline",
    "★ M9 Bayonet | Gamma Doppler",
    "AK-47 | Redline",
    "★ Butterfly Knife | Fade",
)


def endereco(nome: str) -> str:
    """"★ Karambit | Doppler" -> "karambit-doppler"."""
    limpo = re.sub(r"[^a-z0-9\- ]", "", nome.replace("|", " ").lower())
    return "-".join(limpo.split())


POR_ENDERECO: "dict[str, str]" = {endereco(n): n for n in SKINS}


def arma(nome: str) -> str:
    return nome.removeprefix("★ ").partition(" | ")[0]


def por_arma() -> "list[tuple[str, list[str]]]":
    """Grupos na ordem da skin mais procurada de cada arma."""
    grupos: "dict[str, list[str]]" = {}
    for n in SKINS:
        grupos.setdefault(arma(n), []).append(n)
    return list(grupos.items())

# Skins que não aparecem no catálogo: custam mais do que a Steam aceita num
# anúncio, e sem anúncio não há imagem guardada. A imagem é a da própria Steam,
# pelo endereço do conjunto ByMykel/CSGO-API (MIT), lido em 01/01/2027.
ICONES: dict[str, str] = {
    "AWP | Dragon Lore": (
        "i0CoZ81Ui0m-9KwlBY1L_18myuGuq1wfhWSaZgMttyVfPaERSR0Wqmu7LAocGIGz3UqlXOLrxM-vMGmW8VNxu5Dx60noTyLwiYbf_jdk4veqYaF7IfysCnWRxuF4j-B-Xxa_nBovp3Pdwtj9cC_GaAd0DZdwQu9fuhS4kNy0NePntVTbjYpCyyT_3CgY5i9j_a9cBkcCWUKV"),
    "AWP | Gungnir": (
        "i0CoZ81Ui0m-9KwlBY1L_18myuGuq1wfhWSaZgMttyVfPaERSR0Wqmu7LAocGIGz3UqlXOLrxM-vMGmW8VNxu5Dx60noTyLwiYbf-jFk7uW-V6N4LvedB3WvzedxuPUnHnjnzUl0sWrdztitI3rDZgJzAsZ1QOFY4UPqldDgMO_l41HXit9AmTK-0H227dAsvQ"),
    "M4A4 | Howl": (
        "i0CoZ81Ui0m-9KwlBY1L_18myuGuq1wfhWSaZgMttyVfPaERSR0Wqmu7LAocGIGz3UqlXOLrxM-vMGmW8VNxu5Dx60noTyL8ypexwiFO0P_6afVSKP-EAm6extF6ueZhW2exwkl2tmTXwt39eCiUPQR2DMN4TOVetUK8xoLgM-K341eM2otDnC6okGoXufBz_TAB"),
    "AWP | Medusa": (
        "i0CoZ81Ui0m-9KwlBY1L_18myuGuq1wfhWSaZgMttyVfPaERSR0Wqmu7LAocGIGz3UqlXOLrxM-vMGmW8VNxu5Dx60noTyLwiYbf_jdk4veqfbdsH_GEHlicyOl-pK85TC23wk12tWSGnNr6JXqRPVUnA5J5RLIKshS-l4HuYbji7lfajdgU02yg2bOcOBD3"),
    "★ Karambit | Fade": (
        "i0CoZ81Ui0m-9KwlBY1L_18myuGuq1wfhWSaZgMttyVfPaERSR0Wqmu7LAocGIGz3UqlXOLrxM-vMGmW8VNxu5Dx60noTyL6kJ_m-B1Q7uCvZaZkNM-SD1iWwOpzj-1gSCGn20tztm_UyIn_JHKUbgYlWMcmQ-ZcskSwldS0MOnntAfd3YlMzH35jntXrnE8SOGRGG8"),
    "AWP | The Prince": (
        "i0CoZ81Ui0m-9KwlBY1L_18myuGuq1wfhWSaZgMttyVfPaERSR0Wqmu7LAocGIGz3UqlXOLrxM-vMGmW8VNxu5Dx60noTyLwiYbf-jFk7uW-V6FjIf2WAlicyOl-pK9qHXHkw093sGvTw4uqJSnDPQAkCsNyEbZcshiwxtK0Yumz4gbX2o9C02yg2f5NtC8l"),
    "AK-47 | Wild Lotus": (
        "i0CoZ81Ui0m-9KwlBY1L_18myuGuq1wfhWSaZgMttyVfPaERSR0Wqmu7LAocGIGz3UqlXOLrxM-vMGmW8VNxu5Dx60noTyLwlcK3wiFO0POlV61-LPGdCliWzeFkse1WQyC0nQlpsDuGyt-pdnyRPA4hDcYkR-QPuhi-wdPuYbyx5AaMidkQnC_-2ilIuzErvbi4ijV5Mw"),
    "M4A1-S | Knight": (
        "i0CoZ81Ui0m-9KwlBY1L_18myuGuq1wfhWSaZgMttyVfPaERSR0Wqmu7LAocGIGz3UqlXOLrxM-vMGmW8VNxu5Dx60noTyL8ypexwjFS4_ega6F_H_GeMWqV1e96o95lRi67gVNwsWTQzdn4JHyQZ1QhWMZyQe5YsxK-ktPnZOiwtVDcjo9ExS393ytB8G81tGXpYjdX"),
    "★ Butterfly Knife | Fade": (
        "i0CoZ81Ui0m-9KwlBY1L_18myuGuq1wfhWSaZgMttyVfPaERSR0Wqmu7LAocGIGz3UqlXOLrxM-vMGmW8VNxu5Dx60noTyL6kJ_m-B1Z-ua6bbZrLOmsD2avx-9ytd5lRi67gVNwsDvSwtqqc3iXZg4kCZYjReYLtRbum9XgYuvm5wbWjtgUzCn3iSsf8G81tFEeH9rw"),
}
