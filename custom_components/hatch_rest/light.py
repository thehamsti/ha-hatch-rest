"""Night light of a Hatch Rest."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_RGB_COLOR,
    ColorMode,
    LightEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util.color import brightness_to_value, value_to_brightness

from .coordinator import HatchConfigEntry
from .entity import HatchEntity

PARALLEL_UPDATES = 0
BRIGHTNESS_SCALE = (1, 100)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HatchConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a light for each Hatch device."""
    coordinator = entry.runtime_data
    async_add_entities(HatchLight(coordinator, mac, "light") for mac in coordinator.data)


class HatchLight(HatchEntity, LightEntity):
    """The night light; turning it on without a colour restores the last one."""

    _attr_translation_key = "light"
    _attr_color_mode = ColorMode.RGB
    _attr_supported_color_modes = {ColorMode.RGB}

    @property
    def is_on(self) -> bool:
        """Whether the light is on."""
        return self.device.is_light_on

    @property
    def brightness(self) -> int:
        """Brightness, 1-255."""
        return value_to_brightness(BRIGHTNESS_SCALE, self.last_used.brightness_pct)

    @property
    def rgb_color(self) -> tuple[int, int, int]:
        """The colour, or the last one while off."""
        return self.last_used.rgb

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the light on, at the requested or last colour and brightness."""
        red, green, blue = kwargs.get(ATTR_RGB_COLOR, self.last_used.rgb)
        brightness_pct = self.last_used.brightness_pct
        if ATTR_BRIGHTNESS in kwargs:
            brightness_pct = max(
                1, round(brightness_to_value(BRIGHTNESS_SCALE, kwargs[ATTR_BRIGHTNESS]))
            )
        await self.device.async_command(
            self.device.set_color, red, green, blue, brightness=brightness_pct
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the light off; a playing sound keeps playing."""
        await self.device.async_command(self.device.turn_light_off)
