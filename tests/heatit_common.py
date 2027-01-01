"""Test data and helpers shared by the test modules."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

DOMAIN = "heatit_wifi_thermostat"
HOST = "http://192.0.2.10"
DEVICE_ID = "TESTdevice0000000000001"

# Shaped like /api/status on firmware 2.26, with made-up identifiers.
STATUS: dict[str, Any] = {
    "id": DEVICE_ID,
    "name": "Thermostat_AB12",
    "room": "",
    "firmware": "2.26",
    "state": "Idle",
    "currentPower": 0,
    "totalConsumption": 12.3,
    "internalTemperature": 21.5,
    "floorTemperature": 24.0,
    "externalTemperature": 5.0,
    "network": {
        "SSID": "test-ssid",
        "ipAddress": "192.0.2.10",
        "mac": "AA:BB:CC:DD:EE:FF",
        "wifiSignalStrength": "-60dBm",
    },
    "parameters": {
        "operatingMode": 1,
        "sensorMode": 0,
        "heatingSetpoint": 23.0,
        "coolingSetpoint": 26.0,
        "ecoSetpoint": 18.0,
        "internalMinimumTemperatureLimit": 5.0,
        "internalMaximumTemperatureLimit": 40.0,
        "floorMinimumTemperatureLimit": 5.0,
        "floorMaximumTemperatureLimit": 27.0,
        "externalMinimumTemperatureLimit": 5.0,
        "externalMaximumTemperatureLimit": 40.0,
        "internalCalibration": 0.0,
        "floorCalibration": 0.0,
        "externalCalibration": 0.0,
        "temperatureControlHysteresis": 0.5,
        "activeDisplayBrightness": 10,
        "standbyDisplayBrightness": 5,
        "sizeOfLoad": 0,
        "powerRegulatorActiveTime": 5,
        "actionAfterError": 0,
        "regulationMode": False,
        "sensorValue": 0,
        "temperatureDisplay": False,
        "disableButtons": False,
        "localControl": 0,
        "OWD": {"openWindowDetection": False, "activeNow": False},
    },
}


def add_entry(
    hass: HomeAssistant,
    options: dict[str, Any] | None = None,
    host: str = HOST,
) -> MockConfigEntry:
    """Add a config entry for the mocked thermostat without loading it."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Test room",
        unique_id=DEVICE_ID,
        data={"host": host, "name": "Test room"},
        options=options or {},
    )
    entry.add_to_hass(hass)
    return entry


async def setup_entry(
    hass: HomeAssistant, options: dict[str, Any] | None = None
) -> MockConfigEntry:
    """Add and load a config entry for the mocked thermostat."""
    entry = add_entry(hass, options)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def set_status(aioclient_mock, status: dict[str, Any]) -> None:
    """Replace what the mocked thermostat answers, forgetting earlier calls."""
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{HOST}/api/status", json=status)


def entity_id(hass: HomeAssistant, platform: str, key: str) -> str:
    """Entity ID of the entity with unique ID key `key`, whatever its name."""
    found = er.async_get(hass).async_get_entity_id(
        platform, DOMAIN, f"{DEVICE_ID}_{key}"
    )
    assert found is not None, f"no {platform} entity for {key}"
    return found
