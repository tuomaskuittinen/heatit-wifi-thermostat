"""Tests for the config flow, reconfigure and the options flow."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import aiohttp
import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData

from heatit_common import DEVICE_ID, DOMAIN, HOST, add_entry, set_status, setup_entry

OTHER_HOST = "http://192.0.2.20"


async def _start(hass: HomeAssistant) -> dict[str, Any]:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    return result


# --- adding ------------------------------------------------------------------


async def test_user_flow_creates_the_entry(hass: HomeAssistant, mock_device) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "192.0.2.10/", "name": "Bathroom"}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Bathroom"
    # The scheme is added and the trailing slash dropped.
    assert result["data"] == {"host": HOST, "name": "Bathroom"}
    assert result["result"].unique_id == DEVICE_ID


@pytest.mark.parametrize(
    ("device_name", "title"),
    [
        ("Thermostat_AB12", "Heatit Thermostat"),  # factory placeholder
        ("", "Heatit Thermostat"),
        ("Kitchen", "Kitchen"),
    ],
)
async def test_blank_name_falls_back_to_the_device_name(
    hass: HomeAssistant,
    mock_device,
    status: dict[str, Any],
    device_name: str,
    title: str,
) -> None:
    status["name"] = device_name
    set_status(mock_device, status)

    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": HOST, "name": ""}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == title


async def test_unreachable_device_shows_an_error(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.get(f"{HOST}/api/status", exc=aiohttp.ClientError("down"))

    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": HOST, "name": "Bathroom"}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_known_device_on_a_new_address_updates_the_entry(
    hass: HomeAssistant, mock_device
) -> None:
    entry = add_entry(hass, host=OTHER_HOST)

    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": HOST, "name": "Bathroom"}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data["host"] == HOST


# --- reconfigure -------------------------------------------------------------


async def test_reconfigure_moves_the_entry_to_a_new_address(
    hass: HomeAssistant, mock_device, status: dict[str, Any]
) -> None:
    entry = await setup_entry(hass)
    mock_device.get(f"{OTHER_HOST}/api/status", json=status)

    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": OTHER_HOST, "name": "Hallway"}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data == {"host": OTHER_HOST, "name": "Hallway"}
    assert entry.title == "Hallway"


async def test_reconfigure_refuses_a_different_thermostat(
    hass: HomeAssistant, mock_device, status: dict[str, Any]
) -> None:
    entry = await setup_entry(hass)
    status["id"] = "SOMEotherdevice00000002"
    mock_device.get(f"{OTHER_HOST}/api/status", json=status)

    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": OTHER_HOST, "name": "Hallway"}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_device"
    assert entry.data["host"] == HOST


# --- options -----------------------------------------------------------------


async def test_options_flow_changes_the_poll_interval(
    hass: HomeAssistant, mock_device
) -> None:
    entry = await setup_entry(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"scan_interval": 30}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"scan_interval": 30}
    assert isinstance(entry.options["scan_interval"], int)
    # Saving reloads the entry, so the running coordinator has the new interval.
    assert entry.runtime_data.coordinator.update_interval == timedelta(seconds=30)


@pytest.mark.parametrize("seconds", [14, 3601])
async def test_options_flow_refuses_an_interval_out_of_range(
    hass: HomeAssistant, mock_device, seconds: int
) -> None:
    entry = await setup_entry(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)

    with pytest.raises(InvalidData):
        await hass.config_entries.options.async_configure(
            result["flow_id"], {"scan_interval": seconds}
        )
