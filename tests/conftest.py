"""Fixtures: a real hatch_rest_api RestIot on a mocked AWS IoT shadow client."""

from __future__ import annotations

from collections.abc import Callable, Generator
from concurrent.futures import Future
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any
from unittest.mock import MagicMock, patch

from hatch_rest_api import RestIot
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.hatch_rest.const import DOMAIN

EMAIL = "parent@example.invalid"
PASSWORD = "not-a-real-password"
MAC = "aa:bb:cc:dd:ee:01"
THING = "thing-nursery"
NAME = "Nursery"

LIGHT_OFF_STATE: dict[str, Any] = {
    "connected": True,
    "deviceInfo": {"f": "5.1.0", "b": 87, "powerStatus": 5},
    "current": {
        "playing": "none",
        "srId": 0,
        "step": 0,
        "sound": {"id": 19998, "v": 32767},
        "color": {"id": 9998, "r": 0, "g": 0, "b": 0, "w": 0, "i": 0},
    },
    "clock": {"flags": 32768, "i": 19660},
    "toddlerLockOn": False,
}


def done_future(result: Any = None) -> Future[Any]:
    """Return an already completed future, as awscrt hands out."""
    future: Future[Any] = Future()
    future.set_result(result)
    return future


def make_shadow_client() -> MagicMock:
    """Return a shadow client whose every MQTT operation succeeds at once."""
    client = MagicMock()
    client.subscribe_to_update_shadow_accepted.side_effect = lambda **_: (done_future(), "update")
    client.subscribe_to_get_shadow_accepted.side_effect = lambda **_: (done_future(), "get")
    client.publish_get_shadow.side_effect = lambda **_: done_future()
    client.publish_update_shadow.side_effect = lambda *_, **__: done_future()
    client.unsubscribe.side_effect = lambda _: done_future()
    return client


@dataclass
class HatchCloud:
    """The mocked Hatch cloud: every login hands out a fresh device and connection."""

    initial_state: dict[str, Any] = field(default_factory=lambda: deepcopy(LIGHT_OFF_STATE))
    logins: list[tuple[MagicMock, RestIot]] = field(default_factory=list)
    callbacks: dict[str, Callable[..., None]] = field(default_factory=dict)
    login_error: Exception | None = None

    @property
    def device(self) -> RestIot:
        """The device from the latest login."""
        return self.logins[-1][1]

    @property
    def connection(self) -> MagicMock:
        """The MQTT connection from the latest login."""
        return self.logins[-1][0]

    def sent(self) -> list[dict[str, Any]]:
        """Desired states the latest device published."""
        client = self.device.shadow_client
        return [call.args[0].state.desired for call in client.publish_update_shadow.call_args_list]

    async def get_rest_devices(self, **kwargs: Any) -> tuple[Any, Any, list[RestIot], float]:
        if self.login_error is not None:
            raise self.login_error
        self.callbacks = {
            "interrupted": kwargs["on_connection_interrupted"],
            "resumed": kwargs["on_connection_resumed"],
        }
        connection = MagicMock()
        connection.disconnect.side_effect = lambda: done_future()
        device = RestIot(
            device_name=NAME, thing_name=THING, mac=MAC, shadow_client=make_shadow_client()
        )
        device._update_local_state(deepcopy(self.initial_state))
        self.logins.append((connection, device))
        expires = dt_util.utcnow().timestamp() + 3600
        return MagicMock(), connection, [device], expires


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load this custom integration."""


@pytest.fixture
def cloud() -> Generator[HatchCloud]:
    """Patch the library's login with the mocked Hatch cloud."""
    hatch_cloud = HatchCloud()
    with patch(
        "custom_components.hatch_rest.coordinator.get_rest_devices",
        side_effect=hatch_cloud.get_rest_devices,
    ):
        yield hatch_cloud


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    """A config entry for the test account."""
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=EMAIL,
        title=EMAIL,
        data={CONF_EMAIL: EMAIL, CONF_PASSWORD: PASSWORD},
    )
    config_entry.add_to_hass(hass)
    return config_entry


async def push(hass: HomeAssistant, device: RestIot, state: dict[str, Any]) -> None:
    """Deliver a shadow update the way awscrt does: from a worker thread."""
    await hass.async_add_executor_job(device._update_local_state, state)
    await hass.async_block_till_done(wait_background_tasks=True)
