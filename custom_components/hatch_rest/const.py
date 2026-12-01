"""Constants for the Hatch Rest integration."""

from datetime import timedelta
from typing import Final

from hatch_rest_api import RIoTAudioTrack

DOMAIN: Final = "hatch_rest"
MANUFACTURER: Final = "Hatch"

REFRESH_INTERVAL: Final = timedelta(seconds=60)
SHADOW_SILENCE_LIMIT: Final = timedelta(minutes=3, seconds=30)
RELOGIN_COOLDOWN: Final = timedelta(minutes=15)
CREDENTIAL_RENEW_BEFORE_EXPIRY: Final = timedelta(minutes=10)

DEFAULT_LIGHT_RGB: Final = (255, 120, 40)
DEFAULT_LIGHT_BRIGHTNESS_PCT: Final = 30
DEFAULT_CLOCK_BRIGHTNESS_PCT: Final = 30
DEFAULT_SOUND: Final = RIoTAudioTrack.WhiteNoise
