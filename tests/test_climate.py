"""Tests for the climate entity."""

from __future__ import annotations

from typing import Any

import pytest
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError

from heatit_common import HOST, entity_id, setup_entry


def _state(hass: HomeAssistant) -> State:
    return hass.states.get(entity_id(hass, "climate", "climate"))


def _posted(mock_device) -> dict[str, Any]:
    """Body of the last write sent to the thermostat."""
    posts = [call for call in mock_device.mock_calls if call[0] == "POST"]
    assert posts, "nothing was written"
    return posts[-1][2]


async def _set_temperature(hass: HomeAssistant, **data: Any) -> None:
    await hass.services.async_call(
        "climate",
        "set_temperature",
        {"entity_id": entity_id(hass, "climate", "climate"), **data},
        blocking=True,
    )
    await hass.async_block_till_done()


# --- reading -----------------------------------------------------------------


async def test_state_in_floor_mode(hass: HomeAssistant, mock_device) -> None:
    await setup_entry(hass)
    state = _state(hass)

    assert state.state == "heat"
    assert state.attributes["hvac_action"] == "idle"
    assert state.attributes["preset_mode"] == "none"
    assert state.attributes["current_temperature"] == 24.0  # the floor probe
    assert state.attributes["temperature"] == 23.0
    # Sensor mode F regulates on the floor, so the floor limits apply.
    assert state.attributes["min_temp"] == 5.0
    assert state.attributes["max_temp"] == 27.0


async def test_eco_is_a_preset_over_heat(
    hass: HomeAssistant, mock_device, status: dict[str, Any]
) -> None:
    status["parameters"]["operatingMode"] = 3
    mock_device.clear_requests()
    mock_device.get(f"{HOST}/api/status", json=status)
    await setup_entry(hass)
    state = _state(hass)

    assert state.state == "heat"
    assert state.attributes["preset_mode"] == "eco"
    assert state.attributes["temperature"] == 18.0


async def test_off_has_no_target(
    hass: HomeAssistant, mock_device, status: dict[str, Any]
) -> None:
    status["parameters"]["operatingMode"] = 0
    mock_device.clear_requests()
    mock_device.get(f"{HOST}/api/status", json=status)
    await setup_entry(hass)
    state = _state(hass)

    assert state.state == "off"
    assert state.attributes["hvac_action"] == "off"
    assert state.attributes["temperature"] is None


@pytest.mark.parametrize(
    ("device_state", "action"),
    [("Idle", "idle"), ("Heating", "heating"), ("Cooling", "cooling")],
)
async def test_hvac_action_follows_the_device_state(
    hass: HomeAssistant,
    mock_device,
    status: dict[str, Any],
    device_state: str,
    action: str,
) -> None:
    status["state"] = device_state
    mock_device.clear_requests()
    mock_device.get(f"{HOST}/api/status", json=status)
    await setup_entry(hass)

    assert _state(hass).attributes["hvac_action"] == action


@pytest.mark.parametrize(
    ("sensor_mode", "current", "maximum"),
    [
        (1, 21.5, 40.0),  # internal sensor: internal limits
        (2, 21.5, 27.0),  # internal with floor limitation: floor limits
        (3, 5.0, 40.0),  # external sensor: external limits
        (5, 21.5, 40.0),  # power regulator: no limit, full range
    ],
)
async def test_sensor_mode_picks_reading_and_limits(
    hass: HomeAssistant,
    mock_device,
    status: dict[str, Any],
    sensor_mode: int,
    current: float,
    maximum: float,
) -> None:
    status["parameters"]["sensorMode"] = sensor_mode
    mock_device.clear_requests()
    mock_device.get(f"{HOST}/api/status", json=status)
    await setup_entry(hass)
    state = _state(hass)

    assert state.attributes["current_temperature"] == current
    assert state.attributes["max_temp"] == maximum


async def test_faulted_floor_probe_gives_no_current_temperature(
    hass: HomeAssistant, mock_device, status: dict[str, Any]
) -> None:
    status["floorTemperature"] = 100.0
    mock_device.clear_requests()
    mock_device.get(f"{HOST}/api/status", json=status)
    await setup_entry(hass)

    assert _state(hass).attributes["current_temperature"] is None


# --- writing -----------------------------------------------------------------


async def test_set_temperature_writes_the_active_setpoint(
    hass: HomeAssistant, mock_device
) -> None:
    await setup_entry(hass)
    mock_device.post(
        f"{HOST}/api/parameters",
        json={"status": "Success", "heatingSetpoint": 22.5},
    )

    await _set_temperature(hass, temperature=22.5)

    assert _posted(mock_device) == {"heatingSetpoint": 22.5}
    # The status still answers 23.0; the confirmed value is what shows.
    assert _state(hass).attributes["temperature"] == 22.5


async def test_set_temperature_applies_a_given_hvac_mode(
    hass: HomeAssistant, mock_device, status: dict[str, Any]
) -> None:
    status["parameters"]["operatingMode"] = 0
    mock_device.clear_requests()
    mock_device.get(f"{HOST}/api/status", json=status)
    await setup_entry(hass)
    mock_device.post(
        f"{HOST}/api/parameters",
        json={"status": "Success", "operatingMode": 1, "heatingSetpoint": 21.0},
    )

    await _set_temperature(hass, temperature=21, hvac_mode="heat")

    assert _posted(mock_device) == {"operatingMode": 1, "heatingSetpoint": 21.0}
    state = _state(hass)
    assert state.state == "heat"
    assert state.attributes["temperature"] == 21.0


async def test_set_temperature_while_off_is_kept_for_later(
    hass: HomeAssistant, mock_device, status: dict[str, Any]
) -> None:
    status["parameters"]["operatingMode"] = 0
    mock_device.clear_requests()
    mock_device.get(f"{HOST}/api/status", json=status)
    await setup_entry(hass)
    mock_device.post(
        f"{HOST}/api/parameters",
        json={"status": "Success", "heatingSetpoint": 20.0},
    )

    await _set_temperature(hass, temperature=20)

    assert _posted(mock_device) == {"heatingSetpoint": 20.0}
    assert _state(hass).state == "off"


async def test_set_preset_eco(hass: HomeAssistant, mock_device) -> None:
    await setup_entry(hass)
    mock_device.post(
        f"{HOST}/api/parameters", json={"status": "Success", "operatingMode": 3}
    )

    await hass.services.async_call(
        "climate",
        "set_preset_mode",
        {"entity_id": entity_id(hass, "climate", "climate"), "preset_mode": "eco"},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert _posted(mock_device) == {"operatingMode": 3}
    assert _state(hass).attributes["preset_mode"] == "eco"


async def test_failed_write_raises_and_shows_the_old_value(
    hass: HomeAssistant, mock_device
) -> None:
    await setup_entry(hass)
    mock_device.post(f"{HOST}/api/parameters", status=500)

    with pytest.raises(HomeAssistantError):
        await _set_temperature(hass, temperature=22.5)
    await hass.async_block_till_done()

    assert _state(hass).attributes["temperature"] == 23.0
