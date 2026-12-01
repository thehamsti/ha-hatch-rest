"""Sound machine of a Hatch Rest."""

from __future__ import annotations

from hatch_rest_api import REST_IOT_AUDIO_TRACKS, RIoTAudioTrack
from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DEFAULT_SOUND, DOMAIN
from .coordinator import HatchConfigEntry
from .entity import HatchEntity

PARALLEL_UPDATES = 0
TRACKS_BY_NAME = {
    track.name: track for track in REST_IOT_AUDIO_TRACKS if track is not RIoTAudioTrack.NONE
}
TRACK_IDS = {track.value for track in TRACKS_BY_NAME.values()}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HatchConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a media player for each Hatch device."""
    coordinator = entry.runtime_data
    async_add_entities(
        HatchMediaPlayer(coordinator, mac, "media_player") for mac in coordinator.data
    )


class HatchMediaPlayer(HatchEntity, MediaPlayerEntity):
    """The sound; play resumes the last sound, stop leaves the light as it is."""

    _attr_name = None
    _attr_device_class = MediaPlayerDeviceClass.SPEAKER
    _attr_supported_features = (
        MediaPlayerEntityFeature.PLAY
        | MediaPlayerEntityFeature.STOP
        | MediaPlayerEntityFeature.VOLUME_SET
        | MediaPlayerEntityFeature.VOLUME_STEP
        | MediaPlayerEntityFeature.SELECT_SOUND_MODE
    )
    _attr_sound_mode_list = sorted(TRACKS_BY_NAME)

    @property
    def state(self) -> MediaPlayerState:
        """Playing while a sound is on, otherwise idle."""
        return MediaPlayerState.PLAYING if self.device.is_playing else MediaPlayerState.IDLE

    @property
    def volume_level(self) -> float:
        """Volume, 0-1."""
        return self.device.volume / 100

    @property
    def sound_mode(self) -> str | None:
        """The playing built-in sound, if it is one."""
        track = self.device.audio_track
        if not self.device.is_playing or track is None or track is RIoTAudioTrack.NONE:
            return None
        return track.name

    async def async_media_play(self) -> None:
        """Play the last sound, or the default one."""
        sound_id = self.last_used.sound_id
        if sound_id in TRACK_IDS:
            await self.device.async_command(self.device.set_audio_track, RIoTAudioTrack(sound_id))
        elif sound_id in self.device.sounds_by_id:
            await self.device.async_command(self.device.set_sound, sound_id)
        else:
            await self.device.async_command(self.device.set_audio_track, DEFAULT_SOUND)

    async def async_media_stop(self) -> None:
        """Stop the sound only."""
        await self.device.async_command(self.device.stop_sound)

    async def async_set_volume_level(self, volume: float) -> None:
        """Set the volume, 0-1."""
        await self.device.async_command(self.device.set_volume, round(volume * 100))

    async def async_select_sound_mode(self, sound_mode: str) -> None:
        """Play a built-in sound by name."""
        track = TRACKS_BY_NAME.get(sound_mode)
        if track is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_sound",
                translation_placeholders={"sound": sound_mode},
            )
        await self.device.async_command(self.device.set_audio_track, track)
