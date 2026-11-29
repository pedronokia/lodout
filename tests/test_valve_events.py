"""Testes do catalogo de eventos da Valve."""
from __future__ import annotations

from datetime import date

from lodout import valve_events


_REF = date(2026, 6, 8)


def test_latest_regime_change_capsulas():
    ev = valve_events.latest_regime_change("Cápsulas", reference_date=_REF)
    assert ev is not None
    assert ev["id"] == "capsule_abolition_2026_05"


def test_latest_regime_change_caixas():
    ev = valve_events.latest_regime_change("Caixas", reference_date=_REF)
    assert ev is not None
    assert ev["date"] == date(2025, 12, 17)


def test_latest_regime_change_unknown_returns_none():
    assert valve_events.latest_regime_change(
        "Inexistente", reference_date=_REF,
    ) is None


def test_latest_regime_change_excludes_future_events():
    # Em 2025-01-01, Cologne 2026 ainda nao aconteceu
    assert valve_events.latest_regime_change(
        "Cápsulas", reference_date=date(2025, 1, 1),
    ) is None


def test_events_have_required_fields():
    required = {"id", "date", "type", "categories", "impact",
                "magnitude", "title", "summary"}
    for ev in valve_events.EVENTS:
        missing = required - set(ev.keys())
        assert not missing, f"Evento {ev.get('id')} sem campos: {missing}"


def test_event_ids_are_unique():
    ids = [e["id"] for e in valve_events.EVENTS]
    assert len(ids) == len(set(ids))
