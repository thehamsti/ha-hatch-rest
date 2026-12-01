"""Keeping the session alive: periodic shadow requests, watchdog and renewal logins."""

from __future__ import annotations

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from .conftest import HatchCloud, push


@pytest.fixture
async def loaded(hass: HomeAssistant, cloud: HatchCloud, entry: MockConfigEntry) -> HatchCloud:
    """The integration, set up against the mocked cloud."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return cloud


async def tick(hass: HomeAssistant, freezer: FrozenDateTimeFactory, minutes: float) -> None:
    """Let ``minutes`` pass, one coordinator interval (plus its jitter) at a time."""
    for _ in range(round(minutes)):
        freezer.tick(timedelta(seconds=61))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)


async def test_full_shadow_requested_every_minute(
    hass: HomeAssistant, loaded: HatchCloud, freezer: FrozenDateTimeFactory
) -> None:
    client = loaded.device.shadow_client
    requests_at_setup = client.publish_get_shadow.call_count
    await tick(hass, freezer, 3)
    assert client.publish_get_shadow.call_count == requests_at_setup + 3


async def test_silence_logs_in_again_at_most_every_15_minutes(
    hass: HomeAssistant, loaded: HatchCloud, freezer: FrozenDateTimeFactory
) -> None:
    first_connection = loaded.connection
    await tick(hass, freezer, 14)
    assert len(loaded.logins) == 1

    await tick(hass, freezer, 1)
    assert len(loaded.logins) == 2
    first_connection.disconnect.assert_called_once()
    assert hass.states.get("media_player.nursery").state == "idle"

    await tick(hass, freezer, 14)
    assert len(loaded.logins) == 2


async def test_pushes_keep_the_session(
    hass: HomeAssistant, loaded: HatchCloud, freezer: FrozenDateTimeFactory
) -> None:
    for _ in range(40):
        await push(hass, loaded.device, {"connected": True})
        await tick(hass, freezer, 1)
    assert len(loaded.logins) == 1


async def test_renews_before_credentials_expire(
    hass: HomeAssistant, loaded: HatchCloud, freezer: FrozenDateTimeFactory
) -> None:
    for _ in range(49):
        await push(hass, loaded.device, {"connected": True})
        await tick(hass, freezer, 1)
    assert len(loaded.logins) == 1
    await tick(hass, freezer, 1)
    assert len(loaded.logins) == 2


async def test_resume_without_session_logs_in_again(
    hass: HomeAssistant, loaded: HatchCloud, freezer: FrozenDateTimeFactory
) -> None:
    for _ in range(15):
        await push(hass, loaded.device, {"connected": True})
        await tick(hass, freezer, 1)
    await hass.async_add_executor_job(
        lambda: loaded.callbacks["resumed"](
            connection=loaded.connection, return_code=0, session_present=False
        )
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    freezer.tick(timedelta(seconds=15))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(loaded.logins) == 2


async def test_pushes_from_a_replaced_session_do_not_feed_the_watchdog(
    hass: HomeAssistant, loaded: HatchCloud, freezer: FrozenDateTimeFactory
) -> None:
    old_device = loaded.device
    await tick(hass, freezer, 15)
    assert len(loaded.logins) == 2

    for _ in range(15):
        await push(hass, old_device, {"connected": True})
        await tick(hass, freezer, 1)
    assert len(loaded.logins) == 3
