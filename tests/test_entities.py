"""Shadow pushes from the MQTT thread, and the commands each entity sends."""

from __future__ import annotations

from hatch_rest_api import RIoTAudioTrack
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.hatch_rest.const import DEFAULT_LIGHT_BRIGHTNESS_PCT, DEFAULT_LIGHT_RGB

from .conftest import HatchCloud, push

LIT_AND_PLAYING = {
    "current": {
        "playing": "remote",
        "sound": {"id": RIoTAudioTrack.Ocean.value, "v": 13107},
        "color": {"id": 9999, "r": 65535, "g": 0, "b": 0, "i": 6553},
    }
}
ALL_OFF = {
    "current": {
        "playing": "none",
        "sound": {"id": 19998},
        "color": {"id": 9998, "r": 0, "g": 0, "b": 0, "i": 0},
    }
}


@pytest.fixture
async def loaded(hass: HomeAssistant, cloud: HatchCloud, entry: MockConfigEntry) -> HatchCloud:
    """The integration, set up against the mocked cloud."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return cloud


async def test_push_from_mqtt_thread_updates_states(
    hass: HomeAssistant, loaded: HatchCloud
) -> None:
    await push(hass, loaded.device, LIT_AND_PLAYING)

    light = hass.states.get("light.nursery_light")
    assert light.state == "on"
    assert light.attributes["rgb_color"] == (255, 0, 0)
    assert light.attributes["brightness"] == 26
    player = hass.states.get("media_player.nursery")
    assert player.state == "playing"
    assert player.attributes["sound_mode"] == "Ocean"
    assert player.attributes["volume_level"] == 0.2
    assert hass.states.get("sensor.nursery_mode").state == "remote"


async def test_start_from_off_restores_last_light_and_sound(
    hass: HomeAssistant, loaded: HatchCloud
) -> None:
    await push(hass, loaded.device, LIT_AND_PLAYING)
    await push(hass, loaded.device, ALL_OFF)
    assert hass.states.get("light.nursery_light").state == "off"

    await hass.services.async_call(
        "light", "turn_on", {"entity_id": "light.nursery_light"}, blocking=True
    )
    await hass.services.async_call(
        "media_player", "media_play", {"entity_id": "media_player.nursery"}, blocking=True
    )

    color, sound = loaded.sent()
    assert color["current"]["color"]["r"] == 65535
    assert (color["current"]["color"]["g"], color["current"]["color"]["b"]) == (0, 0)
    assert color["current"]["color"]["i"] == round(10 * 65535 / 100)
    assert color["current"]["playing"] == "remote"
    assert sound["current"]["sound"]["id"] == RIoTAudioTrack.Ocean.value
    assert sound["current"]["sound"]["url"].startswith("https://")


async def test_start_without_history_uses_defaults(hass: HomeAssistant, loaded: HatchCloud) -> None:
    await hass.services.async_call(
        "light", "turn_on", {"entity_id": "light.nursery_light"}, blocking=True
    )
    await hass.services.async_call(
        "media_player", "media_play", {"entity_id": "media_player.nursery"}, blocking=True
    )

    color, sound = loaded.sent()
    red, _, blue = DEFAULT_LIGHT_RGB
    assert color["current"]["color"]["r"] == round(red * 65535 / 255)
    assert color["current"]["color"]["b"] == round(blue * 65535 / 255)
    assert color["current"]["color"]["i"] == round(DEFAULT_LIGHT_BRIGHTNESS_PCT * 65535 / 100)
    assert sound["current"]["sound"]["id"] == RIoTAudioTrack.WhiteNoise.value


async def test_light_turn_on_with_colour_and_off(hass: HomeAssistant, loaded: HatchCloud) -> None:
    await hass.services.async_call(
        "light",
        "turn_on",
        {"entity_id": "light.nursery_light", "rgb_color": (0, 0, 255), "brightness": 255},
        blocking=True,
    )
    await push(hass, loaded.device, LIT_AND_PLAYING)
    await hass.services.async_call(
        "light", "turn_off", {"entity_id": "light.nursery_light"}, blocking=True
    )

    turn_on, turn_off = loaded.sent()
    assert turn_on["current"]["color"]["b"] == 65535
    assert turn_on["current"]["color"]["i"] == 65535
    assert turn_off == {"current": {"color": {"id": 9998, "r": 0, "g": 0, "b": 0, "w": 0}}}


async def test_media_player_stop_volume_and_sound_mode(
    hass: HomeAssistant, loaded: HatchCloud
) -> None:
    await push(hass, loaded.device, LIT_AND_PLAYING)
    await hass.services.async_call(
        "media_player",
        "volume_set",
        {"entity_id": "media_player.nursery", "volume_level": 0.5},
        blocking=True,
    )
    await hass.services.async_call(
        "media_player",
        "select_sound_mode",
        {"entity_id": "media_player.nursery", "sound_mode": "Rain"},
        blocking=True,
    )
    await hass.services.async_call(
        "media_player", "media_stop", {"entity_id": "media_player.nursery"}, blocking=True
    )

    volume, sound, stop = loaded.sent()
    assert volume == {"current": {"sound": {"v": 32768}}}
    assert sound["current"]["sound"]["id"] == RIoTAudioTrack.Rain.value
    assert stop["current"]["sound"]["id"] == 19998
    assert stop["current"]["color"]["r"] == 65535


async def test_switches(hass: HomeAssistant, loaded: HatchCloud) -> None:
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": "switch.nursery_clock_display"}, blocking=True
    )
    await push(hass, loaded.device, {"clock": {"flags": 0, "i": 655}})
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": "switch.nursery_clock_display"}, blocking=True
    )
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.nursery_clock_display"}, blocking=True
    )
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.nursery_toddler_lock"}, blocking=True
    )

    clock_off, clock_on, lock = loaded.sent()
    assert clock_off == {"clock": {"flags": 0, "i": 655}}
    assert clock_on == {"clock": {"flags": 32768, "i": 19660}}
    assert lock == {"toddlerLock": {"turnOnMode": "always"}}
