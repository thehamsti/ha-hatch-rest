"""Mode and battery sensors of a Hatch Rest."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HatchConfigEntry
from .entity import HatchEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HatchConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a mode sensor per device, and a battery sensor once a device reports one."""
    coordinator = entry.runtime_data
    async_add_entities(HatchModeSensor(coordinator, mac, "mode") for mac in coordinator.data)
    with_battery: set[str] = set()

    @callback
    def add_battery_sensors() -> None:
        reporting = {
            mac for mac, device in coordinator.data.items() if device.battery_level is not None
        }
        new = reporting - with_battery
        with_battery.update(new)
        async_add_entities(HatchBatterySensor(coordinator, mac, "battery") for mac in new)

    add_battery_sensors()
    entry.async_on_unload(coordinator.async_add_listener(add_battery_sensors))


class HatchModeSensor(HatchEntity, SensorEntity):
    """What drives the device: none, remote (app or Home Assistant) or routine."""

    _attr_translation_key = "mode"

    @property
    def native_value(self) -> str:
        """The current mode."""
        return self.device.current_playing


class HatchBatterySensor(HatchEntity, SensorEntity):
    """Battery level of devices that report one."""

    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> int | None:
        """Battery percentage."""
        return self.device.battery_level
