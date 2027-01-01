"""Tests for the HTTP client."""

from __future__ import annotations

import aiohttp
import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.heatit_wifi_thermostat.api import (
    HeatitApiError,
    HeatitThermostatAPI,
)
from heatit_common import HOST, STATUS


def _api(hass: HomeAssistant) -> HeatitThermostatAPI:
    return HeatitThermostatAPI(HOST, async_get_clientsession(hass))


async def test_get_status(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{HOST}/api/status", json=STATUS)
    assert await _api(hass).get_status() == STATUS


async def test_http_error_raises(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{HOST}/api/status", status=500)
    with pytest.raises(HeatitApiError):
        await _api(hass).get_status()


@pytest.mark.parametrize("exc", [TimeoutError(), aiohttp.ClientError("down")])
async def test_connection_failure_raises(
    hass: HomeAssistant, aioclient_mock, exc: Exception
) -> None:
    aioclient_mock.get(f"{HOST}/api/status", exc=exc)
    with pytest.raises(HeatitApiError):
        await _api(hass).get_status()


async def test_malformed_json_raises(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{HOST}/api/status", text="<html>busy</html>")
    with pytest.raises(HeatitApiError):
        await _api(hass).get_status()


async def test_non_object_json_raises(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(f"{HOST}/api/status", json=[1, 2, 3])
    with pytest.raises(HeatitApiError):
        await _api(hass).get_status()


async def test_set_parameters_returns_only_echoed_values(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.post(
        f"{HOST}/api/parameters",
        json={"status": "Success", "heatingSetpoint": 22.5, "unrelated": 1},
    )
    applied = await _api(hass).set_parameters(
        {"heatingSetpoint": 22.5, "disableButtons": True}
    )

    # disableButtons was not echoed, so it is not reported as applied.
    assert applied == {"heatingSetpoint": 22.5}
    method, _url, body, _headers = aioclient_mock.mock_calls[-1]
    assert method == "POST"
    # Booleans go out as JSON booleans in the body, not as query parameters.
    assert body == {"heatingSetpoint": 22.5, "disableButtons": True}


async def test_set_parameters_rejected_raises(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.post(f"{HOST}/api/parameters", json={"status": "Failed"})
    with pytest.raises(HeatitApiError):
        await _api(hass).set_parameters({"heatingSetpoint": 99})


async def test_set_parameters_with_nothing_sends_nothing(
    hass: HomeAssistant, aioclient_mock
) -> None:
    assert await _api(hass).set_parameters({}) == {}
    assert aioclient_mock.call_count == 0


async def test_reset_energy_meter_sends_the_confirmation(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.delete(f"{HOST}/api/reset/kwh", json={"status": "success"})
    await _api(hass).reset_kwh()

    method, url, _body, _headers = aioclient_mock.mock_calls[-1]
    assert method == "DELETE"
    assert url.path == "/api/reset/kwh"
    assert url.query["reset"] == "reset"
