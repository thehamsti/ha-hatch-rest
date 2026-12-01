"""Config and reauth flows."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from aiohttp import ClientError
from hatch_rest_api import AuthError, RateError
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.hatch_rest.const import DOMAIN

from .conftest import EMAIL, PASSWORD

LOGIN = "custom_components.hatch_rest.config_flow.Hatch.login"


@pytest.fixture(autouse=True)
def no_setup() -> object:
    """Keep the flows from setting up the entry they create."""
    with patch("custom_components.hatch_rest.async_setup_entry", return_value=True) as setup:
        yield setup


async def test_user_flow_creates_entry(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    with patch(LOGIN, AsyncMock(return_value="token")) as login:
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_EMAIL: f" {EMAIL.upper()} ", CONF_PASSWORD: PASSWORD}
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == EMAIL.upper()
    assert result["data"] == {CONF_EMAIL: EMAIL.upper(), CONF_PASSWORD: PASSWORD}
    assert result["result"].unique_id == EMAIL
    login.assert_awaited_once_with(email=EMAIL.upper(), password=PASSWORD)


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (AuthError("bad password"), "invalid_auth"),
        (RateError("slow down"), "rate_limited"),
        (ClientError("offline"), "cannot_connect"),
        (TimeoutError(), "cannot_connect"),
        (ValueError("surprise"), "unknown"),
    ],
)
async def test_user_flow_errors_then_recovers(
    hass: HomeAssistant, error: Exception, reason: str
) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    with patch(LOGIN, AsyncMock(side_effect=error)):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_EMAIL: EMAIL, CONF_PASSWORD: PASSWORD}
        )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": reason}

    with patch(LOGIN, AsyncMock(return_value="token")):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_EMAIL: EMAIL, CONF_PASSWORD: PASSWORD}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_aborts_for_configured_account(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    with patch(LOGIN, AsyncMock(return_value="token")) as login:
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_EMAIL: EMAIL.upper(), CONF_PASSWORD: PASSWORD}
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    login.assert_not_awaited()


async def test_reauth_updates_password(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"

    with patch(LOGIN, AsyncMock(side_effect=AuthError("still wrong"))):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_PASSWORD: "still wrong"}
        )
    assert result["errors"] == {"base": "invalid_auth"}

    with patch(LOGIN, AsyncMock(return_value="token")):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_PASSWORD: "new-password"}
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data == {CONF_EMAIL: EMAIL, CONF_PASSWORD: "new-password"}
