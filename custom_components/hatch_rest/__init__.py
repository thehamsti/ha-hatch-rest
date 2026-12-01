"""The Hatch Rest integration."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import HatchConfigEntry, HatchCoordinator

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.LIGHT,
    Platform.MEDIA_PLAYER,
    Platform.SENSOR,
    Platform.SWITCH,
]


async def async_setup_entry(hass: HomeAssistant, entry: HatchConfigEntry) -> bool:
    """Log in, connect to the device shadows and set up the platforms."""
    coordinator = HatchCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HatchConfigEntry) -> bool:
    """Unload the platforms; the coordinator closes the MQTT session on unload."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
