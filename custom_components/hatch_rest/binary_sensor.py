"""Connectivity of a Hatch Rest."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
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
    """Add a connectivity sensor for each Hatch device."""
    coordinator = entry.runtime_data
    async_add_entities(
        HatchConnectivitySensor(coordinator, mac, "connectivity") for mac in coordinator.data
    )


class HatchConnectivitySensor(HatchEntity, BinarySensorEntity):
    """Whether the device is connected to the Hatch cloud; stays available while offline."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self) -> bool:
        """Available while the account is connected, even if the device is offline."""
        return self.coordinator.last_update_success and self._mac in self.coordinator.data

    @property
    def is_on(self) -> bool:
        """Whether the device is online."""
        return self.device.is_online
