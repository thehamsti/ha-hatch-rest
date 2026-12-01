"""Clock display and toddler lock switches of a Hatch Rest."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HatchConfigEntry
from .entity import HatchEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HatchConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the switches for each Hatch device."""
    coordinator = entry.runtime_data
    async_add_entities(
        entity
        for mac in coordinator.data
        for entity in (
            HatchClockSwitch(coordinator, mac, "clock_display"),
            HatchToddlerLockSwitch(coordinator, mac, "toddler_lock"),
        )
    )


class HatchClockSwitch(HatchEntity, SwitchEntity):
    """The clock display; turning it on restores its last brightness."""

    _attr_translation_key = "clock_display"
    _attr_entity_category = EntityCategory.CONFIG

    @property
    def is_on(self) -> bool:
        """Whether the clock is shown."""
        return self.device.is_clock_on

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Show the clock."""
        await self.device.async_command(self.device.set_clock, self.last_used.clock_brightness_pct)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Hide the clock."""
        if self.device.is_clock_on:
            await self.device.async_command(self.device.turn_clock_off)


class HatchToddlerLockSwitch(HatchEntity, SwitchEntity):
    """The toddler lock, which disables the device's buttons."""

    _attr_translation_key = "toddler_lock"
    _attr_entity_category = EntityCategory.CONFIG

    @property
    def is_on(self) -> bool:
        """Whether the toddler lock is on."""
        return self.device.toddler_lock

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Lock the buttons."""
        await self.device.async_command(self.device.set_toddler_lock, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Unlock the buttons."""
        await self.device.async_command(self.device.set_toddler_lock, False)
