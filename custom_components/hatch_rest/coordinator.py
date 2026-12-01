"""Connection to the Hatch cloud and its AWS IoT device shadows."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from functools import partial
import logging
from typing import Any

from awscrt import mqtt
from hatch_rest_api import AuthError, RestDevice, RestIot, RIoTAudioTrack, get_rest_devices
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    CREDENTIAL_RENEW_BEFORE_EXPIRY,
    DEFAULT_CLOCK_BRIGHTNESS_PCT,
    DEFAULT_LIGHT_BRIGHTNESS_PCT,
    DEFAULT_LIGHT_RGB,
    DEFAULT_SOUND,
    DOMAIN,
    REFRESH_INTERVAL,
    RELOGIN_COOLDOWN,
    SHADOW_SILENCE_LIMIT,
)

_LOGGER = logging.getLogger(__name__)

MQTT_DISCONNECT_TIMEOUT = 10

type HatchConfigEntry = ConfigEntry[HatchCoordinator]


@dataclass
class LastUsed:
    """What a device last showed while on, so turning it back on restores it."""

    rgb: tuple[int, int, int] = DEFAULT_LIGHT_RGB
    brightness_pct: int = DEFAULT_LIGHT_BRIGHTNESS_PCT
    sound_id: int = DEFAULT_SOUND.value
    clock_brightness_pct: int = DEFAULT_CLOCK_BRIGHTNESS_PCT

    def remember(self, device: RestIot) -> None:
        """Record the parts of ``device`` that are currently on."""
        rgb = (device.red, device.green, device.blue)
        if device.is_light_on and any(rgb) and device.brightness > 0:
            self.rgb = rgb
            self.brightness_pct = device.brightness
        if device.is_playing and device.sound_id != RIoTAudioTrack.NONE.value:
            self.sound_id = device.sound_id
        if device.is_clock_on and device.clock:
            self.clock_brightness_pct = device.clock


class HatchCoordinator(DataUpdateCoordinator[dict[str, RestIot]]):
    """Own the MQTT session and hand shadow pushes to Home Assistant's event loop.

    Data maps each supported device's MAC address to its live ``RestIot`` object.
    Every login replaces those objects, so entities look devices up by MAC.
    """

    config_entry: HatchConfigEntry

    def __init__(self, hass: HomeAssistant, entry: HatchConfigEntry) -> None:
        """Create the coordinator for one Hatch account."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=REFRESH_INTERVAL,
        )
        self.last_used: dict[str, LastUsed] = {}
        self._connection: mqtt.Connection | None = None
        self._devices: list[RestDevice] = []
        self._generation = 0
        self._credentials_expire_at = dt_util.utcnow()
        self._last_login_attempt = dt_util.utcnow()
        self._last_shadow = dt_util.utcnow()
        self._session_lost = False

    async def _async_update_data(self) -> dict[str, RestIot]:
        if self._connection is None or self._renewal_due() or self._relogin_wanted():
            await self._async_login()
        else:
            await self._async_request_shadows()
        return self._supported_devices()

    def _supported_devices(self) -> dict[str, RestIot]:
        return {device.mac: device for device in self._devices if isinstance(device, RestIot)}

    def _renewal_due(self) -> bool:
        renew_at = self._credentials_expire_at - CREDENTIAL_RENEW_BEFORE_EXPIRY
        return dt_util.utcnow() >= renew_at > self._last_login_attempt

    def _relogin_wanted(self) -> bool:
        now = dt_util.utcnow()
        if not self._session_lost and now - self._last_shadow <= SHADOW_SILENCE_LIMIT:
            return False
        if now - self._last_login_attempt < RELOGIN_COOLDOWN:
            _LOGGER.debug("Hatch session looks stale; logging in again after the cooldown")
            return False
        return True

    async def _async_login(self) -> None:
        self._last_login_attempt = dt_util.utcnow()
        generation = self._generation + 1
        try:
            _, connection, devices, expiration = await get_rest_devices(
                email=self.config_entry.data[CONF_EMAIL],
                password=self.config_entry.data[CONF_PASSWORD],
                client_session=async_get_clientsession(self.hass),
                on_connection_interrupted=partial(self._on_connection_interrupted, generation),
                on_connection_resumed=partial(self._on_connection_resumed, generation),
                rate_limit_retries=0,
            )
        except AuthError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="auth_failed"
            ) from err
        except Exception as err:
            if self._connection is None:
                raise UpdateFailed(
                    translation_domain=DOMAIN,
                    translation_key="login_failed",
                    translation_placeholders={"error": str(err)},
                ) from err
            _LOGGER.warning("Hatch login failed, keeping the current session: %s", err)
            await self._async_request_shadows()
            return

        previous_connection, previous_devices = self._connection, self._devices
        self._generation = generation
        self._connection = connection
        self._devices = devices
        self._credentials_expire_at = dt_util.utc_from_timestamp(float(expiration))
        self._last_shadow = dt_util.utcnow()
        self._session_lost = False
        for device in devices:
            if isinstance(device, RestIot):
                device.register_callback(partial(self._on_shadow_pushed, generation))
            else:
                _LOGGER.warning(
                    "Hatch device %s (%s) is not supported yet and was skipped",
                    device.device_name,
                    type(device).__name__,
                )
        self._remember_last_used()
        await self._async_close(previous_connection, previous_devices)

    async def _async_request_shadows(self) -> None:
        devices = self._supported_devices().values()
        results = await asyncio.gather(
            *(device.async_refresh() for device in devices), return_exceptions=True
        )
        failures = [result for result in results if isinstance(result, BaseException)]
        if failures:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="refresh_failed",
                translation_placeholders={"error": str(failures[0])},
            ) from failures[0]

    def _remember_last_used(self) -> None:
        for mac, device in self._supported_devices().items():
            self.last_used.setdefault(mac, LastUsed()).remember(device)

    def _on_shadow_pushed(self, generation: int) -> None:
        self.hass.loop.call_soon_threadsafe(self._async_shadow_pushed, generation)

    @callback
    def _async_shadow_pushed(self, generation: int) -> None:
        if generation != self._generation:
            return
        self._last_shadow = dt_util.utcnow()
        self._remember_last_used()
        self.async_update_listeners()

    def _on_connection_interrupted(
        self, generation: int, connection: mqtt.Connection, error: Exception, **kwargs: Any
    ) -> None:
        _LOGGER.info("Hatch MQTT connection interrupted: %s", error)

    def _on_connection_resumed(
        self,
        generation: int,
        connection: mqtt.Connection,
        return_code: mqtt.ConnectReturnCode,
        session_present: bool,
        **kwargs: Any,
    ) -> None:
        self.hass.loop.call_soon_threadsafe(
            self._async_connection_resumed, generation, session_present
        )

    @callback
    def _async_connection_resumed(self, generation: int, session_present: bool) -> None:
        if generation != self._generation:
            return
        _LOGGER.info("Hatch MQTT connection resumed (session present: %s)", session_present)
        if not session_present:
            self._session_lost = True
        self.config_entry.async_create_background_task(
            self.hass, self.async_request_refresh(), "hatch_rest resumed refresh"
        )

    async def async_shutdown(self) -> None:
        """Stop polling and close the MQTT session."""
        await super().async_shutdown()
        self._generation += 1
        connection, devices = self._connection, self._devices
        self._connection, self._devices = None, []
        await self._async_close(connection, devices)

    async def _async_close(
        self, connection: mqtt.Connection | None, devices: list[RestDevice]
    ) -> None:
        for device in devices:
            await device.async_unsubscribe()
        if connection is not None:
            await self.hass.async_add_executor_job(_disconnect, connection)


def _disconnect(connection: mqtt.Connection) -> None:
    try:
        connection.disconnect().result(timeout=MQTT_DISCONNECT_TIMEOUT)
    except Exception as err:  # noqa: BLE001 - a dead connection is already closed
        _LOGGER.debug("Closing the old Hatch MQTT connection failed: %s", err)
