"""Shared fixtures for the Heatit WiFi6 Thermostat tests."""

from __future__ import annotations

import copy
import sys
from pathlib import Path
from typing import Any

import pytest

# The repository root is the integration folder itself, so the package is only
# importable as custom_components.heatit_wifi_thermostat when the checkout sits
# at <somewhere>/custom_components/heatit_wifi_thermostat. Put <somewhere> on the
# path before anything imports the integration.
_INTEGRATION_DIR = Path(__file__).resolve().parents[1]
if (
    _INTEGRATION_DIR.name != "heatit_wifi_thermostat"
    or _INTEGRATION_DIR.parent.name != "custom_components"
):
    raise RuntimeError(
        "Run the tests from a checkout at "
        "<dir>/custom_components/heatit_wifi_thermostat, not " + str(_INTEGRATION_DIR)
    )
sys.path.insert(0, str(_INTEGRATION_DIR.parents[1]))

from heatit_common import HOST, STATUS  # noqa: E402


@pytest.fixture
def status() -> dict[str, Any]:
    """A status document a test can change before the device is set up."""
    return copy.deepcopy(STATUS)


@pytest.fixture
def mock_device(aioclient_mock, status: dict[str, Any]):
    """A thermostat that answers /api/status with the `status` fixture."""
    aioclient_mock.get(f"{HOST}/api/status", json=status)
    return aioclient_mock
