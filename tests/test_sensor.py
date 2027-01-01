"""Tests for the sensors."""

from __future__ import annotations

from typing import Any

import pytest
from homeassistant.core import HomeAssistant

from custom_components.heatit_wifi_thermostat.entity import read_temperature
from custom_components.heatit_wifi_thermostat.sensor import _parse_rssi
from heatit_common import HOST, entity_id, setup_entry


async def test_floor_temperature(hass: HomeAssistant, mock_device) -> None:
    await setup_entry(hass)
    state = hass.states.get(entity_id(hass, "sensor", "floor_temperature"))
    assert float(state.state) == 24.0


async def test_faulted_floor_probe_is_unknown(
    hass: HomeAssistant, mock_device, status: dict[str, Any]
) -> None:
    status["floorTemperature"] = 100.0
    mock_device.clear_requests()
    mock_device.get(f"{HOST}/api/status", json=status)
    await setup_entry(hass)

    state = hass.states.get(entity_id(hass, "sensor", "floor_temperature"))
    assert state.state == "unknown"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Idle", "idle"),
        ("Heating", "heating"),
        ("Cooling", "cooling"),
        ("Defrosting", "unknown"),  # not a state this integration knows
        (None, "unknown"),
    ],
)
async def test_thermostat_state_is_lowercase(
    hass: HomeAssistant,
    mock_device,
    status: dict[str, Any],
    raw: str | None,
    expected: str,
) -> None:
    status["state"] = raw
    mock_device.clear_requests()
    mock_device.get(f"{HOST}/api/status", json=status)
    await setup_entry(hass)

    state = hass.states.get(entity_id(hass, "sensor", "thermostat_state"))
    assert state.state == expected


@pytest.mark.parametrize(
    ("key", "value", "expected"),
    [
        ("floorTemperature", 100.0, None),
        ("externalTemperature", 100.0, None),
        ("externalTemperature", 100, None),
        # Only the wired probes have a fault value.
        ("internalTemperature", 100.0, 100.0),
        # 5.0 is what an unused input reads, and also a real temperature.
        ("externalTemperature", 5.0, 5.0),
        ("floorTemperature", 99.9, 99.9),
    ],
)
def test_read_temperature(key: str, value: float, expected: float | None) -> None:
    assert read_temperature({key: value}, key) == expected


def test_read_temperature_missing_field() -> None:
    assert read_temperature({}, "floorTemperature") is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("-67dBm", -67), ("-60 dBm", -60), ("67", 67), ("garbage", None), (None, None)],
)
def test_parse_rssi(raw: str | None, expected: int | None) -> None:
    assert _parse_rssi({"network": {"wifiSignalStrength": raw}}) == expected
