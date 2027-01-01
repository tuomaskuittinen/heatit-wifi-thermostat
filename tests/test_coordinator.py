"""Tests for polling: the retry and the hold on confirmed writes."""

from __future__ import annotations

import copy
from datetime import timedelta
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant

from custom_components.heatit_wifi_thermostat import coordinator as coordinator_module
from custom_components.heatit_wifi_thermostat.api import (
    HeatitApiError,
    HeatitThermostatAPI,
)
from heatit_common import add_entry, entity_id, set_status, setup_entry


@pytest.fixture(autouse=True)
def no_retry_pause():
    """Do not really wait between the two attempts of a poll."""
    with patch.object(coordinator_module, "POLL_RETRY_DELAY", 0):
        yield


def _climate_state(hass: HomeAssistant) -> str:
    return hass.states.get(entity_id(hass, "climate", "climate")).state


# --- retry -------------------------------------------------------------------


async def test_one_failed_poll_is_retried(
    hass: HomeAssistant, mock_device, status: dict[str, Any]
) -> None:
    entry = await setup_entry(hass)
    coordinator = entry.runtime_data.coordinator

    with patch.object(
        HeatitThermostatAPI,
        "get_status",
        side_effect=[HeatitApiError("lost"), status],
    ) as get_status:
        await coordinator.async_refresh()

    assert get_status.call_count == 2
    assert coordinator.last_update_success
    assert _climate_state(hass) != STATE_UNAVAILABLE


async def test_two_failed_polls_go_unavailable(
    hass: HomeAssistant, mock_device
) -> None:
    entry = await setup_entry(hass)
    coordinator = entry.runtime_data.coordinator

    with patch.object(
        HeatitThermostatAPI, "get_status", side_effect=HeatitApiError("down")
    ) as get_status:
        await coordinator.async_refresh()
        await hass.async_block_till_done()

    assert get_status.call_count == 2
    assert not coordinator.last_update_success
    assert _climate_state(hass) == STATE_UNAVAILABLE


async def test_setup_does_not_retry(hass: HomeAssistant) -> None:
    entry = add_entry(hass)

    with patch.object(
        HeatitThermostatAPI, "get_status", side_effect=HeatitApiError("down")
    ) as get_status:
        assert not await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    # Home Assistant retries the setup itself; the coordinator must not wait.
    assert get_status.call_count == 1
    assert entry.state is ConfigEntryState.SETUP_RETRY


# --- poll interval -------------------------------------------------------------


async def test_default_poll_interval(hass: HomeAssistant, mock_device) -> None:
    entry = await setup_entry(hass)
    assert entry.runtime_data.coordinator.update_interval == timedelta(seconds=60)


async def test_poll_interval_from_options(hass: HomeAssistant, mock_device) -> None:
    entry = await setup_entry(hass, {"scan_interval": 30})
    assert entry.runtime_data.coordinator.update_interval == timedelta(seconds=30)


# --- hold on confirmed writes ----------------------------------------------------


async def test_confirmed_write_survives_a_stale_poll(
    hass: HomeAssistant, mock_device
) -> None:
    entry = await setup_entry(hass)
    coordinator = entry.runtime_data.coordinator

    coordinator.apply_parameter_updates({"heatingSetpoint": 25.0})
    await coordinator.async_refresh()  # the device still answers 23.0

    assert coordinator.data["parameters"]["heatingSetpoint"] == 25.0


async def test_hold_ends_when_the_device_agrees(
    hass: HomeAssistant, mock_device, status: dict[str, Any]
) -> None:
    entry = await setup_entry(hass)
    coordinator = entry.runtime_data.coordinator
    coordinator.apply_parameter_updates({"heatingSetpoint": 25.0})

    status["parameters"]["heatingSetpoint"] = 25.0
    set_status(mock_device, status)
    await coordinator.async_refresh()

    # A later change at the wall must show, not the value that was held.
    status["parameters"]["heatingSetpoint"] = 21.0
    set_status(mock_device, status)
    await coordinator.async_refresh()

    assert coordinator.data["parameters"]["heatingSetpoint"] == 21.0


async def test_hold_expires_when_the_device_never_agrees(
    hass: HomeAssistant, mock_device, status: dict[str, Any]
) -> None:
    entry = await setup_entry(hass)
    coordinator = entry.runtime_data.coordinator

    with patch.object(coordinator_module.time, "monotonic", return_value=1000.0):
        coordinator.apply_parameter_updates({"heatingSetpoint": 25.0})

    stale = copy.deepcopy(status)
    expired = 1000.0 + coordinator_module.PENDING_WRITE_TTL + 1
    with patch.object(coordinator_module.time, "monotonic", return_value=expired):
        coordinator._reconcile_pending(stale)

    assert stale["parameters"]["heatingSetpoint"] == 23.0
    assert not coordinator._pending


async def test_open_window_detection_is_held_where_it_is_reported(
    hass: HomeAssistant, mock_device
) -> None:
    entry = await setup_entry(hass)
    coordinator = entry.runtime_data.coordinator

    # Written flat, reported nested under parameters.OWD.
    coordinator.apply_parameter_updates({"openWindowDetection": True})
    await coordinator.async_refresh()

    parameters = coordinator.data["parameters"]
    assert parameters["OWD"]["openWindowDetection"] is True
    assert "openWindowDetection" not in parameters


async def test_discarded_write_is_not_held(hass: HomeAssistant, mock_device) -> None:
    entry = await setup_entry(hass)
    coordinator = entry.runtime_data.coordinator

    coordinator.apply_parameter_updates({"heatingSetpoint": 25.0})
    coordinator.discard_pending(["heatingSetpoint"])
    await coordinator.async_refresh()

    assert coordinator.data["parameters"]["heatingSetpoint"] == 23.0
