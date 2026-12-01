"""Setup, entities and unload."""

from __future__ import annotations

from copy import deepcopy

from hatch_rest_api import AuthError
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components.hatch_rest.const import DOMAIN

from .conftest import LIGHT_OFF_STATE, MAC, HatchCloud

ENTITY_IDS = {
    "light.nursery_light",
    "media_player.nursery",
    "switch.nursery_clock_display",
    "switch.nursery_toddler_lock",
    "sensor.nursery_mode",
    "sensor.nursery_battery",
    "binary_sensor.nursery_connectivity",
}


async def test_setup_creates_entities(
    hass: HomeAssistant, cloud: HatchCloud, entry: MockConfigEntry
) -> None:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    registry = er.async_get(hass)
    assert {
        e.entity_id for e in er.async_entries_for_config_entry(registry, entry.entry_id)
    } == ENTITY_IDS
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, MAC), entry.entry_id)
    assert device is not None
    assert (device.name, device.manufacturer, device.sw_version) == ("Nursery", "Hatch", "5.1.0")

    assert hass.states.get("light.nursery_light").state == "off"
    assert hass.states.get("media_player.nursery").state == "idle"
    assert hass.states.get("switch.nursery_clock_display").state == "on"
    assert hass.states.get("switch.nursery_toddler_lock").state == "off"
    assert hass.states.get("sensor.nursery_mode").state == "none"
    assert hass.states.get("sensor.nursery_battery").state == "87"
    assert hass.states.get("binary_sensor.nursery_connectivity").state == "on"


async def test_no_battery_sensor_until_reported(
    hass: HomeAssistant, cloud: HatchCloud, entry: MockConfigEntry
) -> None:
    cloud.initial_state = deepcopy(LIGHT_OFF_STATE)
    del cloud.initial_state["deviceInfo"]["b"]
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.nursery_battery") is None

    await hass.async_add_executor_job(cloud.device._update_local_state, {"deviceInfo": {"b": 40}})
    await hass.async_block_till_done()
    assert hass.states.get("sensor.nursery_battery").state == "40"


async def test_offline_device_is_unavailable_but_connectivity_reports_it(
    hass: HomeAssistant, cloud: HatchCloud, entry: MockConfigEntry
) -> None:
    cloud.initial_state = {**deepcopy(LIGHT_OFF_STATE), "connected": False}
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("media_player.nursery").state == "unavailable"
    assert hass.states.get("light.nursery_light").state == "unavailable"
    assert hass.states.get("binary_sensor.nursery_connectivity").state == "off"


async def test_unload_closes_session(
    hass: HomeAssistant, cloud: HatchCloud, entry: MockConfigEntry
) -> None:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.NOT_LOADED
    cloud.connection.disconnect.assert_called_once()
    assert cloud.device.shadow_client.unsubscribe.call_count == 2


async def test_rejected_password_starts_reauth(
    hass: HomeAssistant, cloud: HatchCloud, entry: MockConfigEntry
) -> None:
    cloud.login_error = AuthError("bad password")
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_unreachable_cloud_retries_setup(
    hass: HomeAssistant, cloud: HatchCloud, entry: MockConfigEntry
) -> None:
    cloud.login_error = TimeoutError("no route")
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY
