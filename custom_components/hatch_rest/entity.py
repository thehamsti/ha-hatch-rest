"""Base entity for Hatch devices."""

from __future__ import annotations

from hatch_rest_api import RestIot
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo, format_mac
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import HatchCoordinator, LastUsed


class HatchEntity(CoordinatorEntity[HatchCoordinator]):
    """An entity of one Hatch device, found by MAC address in the coordinator's data."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: HatchCoordinator, mac: str, key: str) -> None:
        """Create the entity for the device with ``mac``."""
        super().__init__(coordinator)
        self._mac = mac
        device = coordinator.data[mac]
        self._attr_unique_id = f"{format_mac(mac)}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, format_mac(mac))},
            connections={(CONNECTION_NETWORK_MAC, format_mac(mac))},
            manufacturer=MANUFACTURER,
            model="Rest 2nd gen",
            name=device.device_name,
            sw_version=device.firmware_version,
        )

    @property
    def device(self) -> RestIot:
        """The device's current ``RestIot`` object."""
        return self.coordinator.data[self._mac]

    @property
    def last_used(self) -> LastUsed:
        """What the device last showed while on."""
        return self.coordinator.last_used.setdefault(self._mac, LastUsed())

    @property
    def available(self) -> bool:
        """Whether the account is connected and the device is online."""
        return (
            super().available
            and self._mac in self.coordinator.data
            and self.coordinator.data[self._mac].is_online
        )
