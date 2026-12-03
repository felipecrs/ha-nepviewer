"""Common fixtures for the NEPViewer tests."""

from collections.abc import Generator
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch
from zoneinfo import ZoneInfo

from aionepviewer import (
    AuthData,
    Device,
    DeviceStatisticsOverview,
    ParameterReading,
    PowerParameter,
    Site,
    SiteDetail,
    SiteModulesData,
    SiteOverview,
)
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    load_json_object_fixture,
)

from custom_components.nepviewer.const import DOMAIN
from custom_components.nepviewer.coordinator import SCAN_INTERVAL
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant

LAST_REPORTED = datetime(2026, 11, 25, 15, tzinfo=UTC)


async def async_poll(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Let the coordinator poll NEPViewer, and wait until it's done."""
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    # The scheduled refresh runs as a background task
    await hass.async_block_till_done(wait_background_tasks=True)


def api_timestamp(value: datetime) -> int:
    """Return a timestamp like the API does, with the local time of the site as UTC."""
    local = value.astimezone(ZoneInfo("America/Sao_Paulo"))
    return int(local.replace(tzinfo=UTC).timestamp())


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Return a mock config entry."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="test@example.com",
        data={
            CONF_EMAIL: "test@example.com",
            CONF_PASSWORD: "test_password",
        },
        unique_id="test_uid",
    )


@pytest.fixture
def mock_setup_entry() -> Generator[AsyncMock]:
    """Override async_setup_entry."""
    with patch(
        "custom_components.nepviewer.async_setup_entry", return_value=None
    ) as mock_setup_entry:
        yield mock_setup_entry


@pytest.fixture
def mock_nepviewer() -> Generator[MagicMock]:
    """Return a mock NepViewer client."""

    device_overview = load_json_object_fixture(
        "device_statistics_overview.json", DOMAIN
    )
    device_overview["lastUpdateTime"] = api_timestamp(LAST_REPORTED)

    with (
        patch("custom_components.nepviewer.NepViewer", autospec=True) as mock_cls,
        patch("custom_components.nepviewer.config_flow.NepViewer", new=mock_cls),
    ):
        mock_client = mock_cls.return_value
        mock_client.authenticate.return_value = AuthData(
            load_json_object_fixture("auth.json", DOMAIN)
        )
        mock_client.get_sites.return_value = [
            Site(load_json_object_fixture("site.json", DOMAIN))
        ]
        mock_client.get_devices.return_value = [
            Device(load_json_object_fixture("device.json", DOMAIN))
        ]
        mock_client.get_site_overview.return_value = SiteOverview(
            load_json_object_fixture("site_overview.json", DOMAIN)
        )
        mock_client.get_device_statistics_overview.return_value = (
            DeviceStatisticsOverview(device_overview)
        )
        mock_client.get_site_modules.return_value = SiteModulesData(
            load_json_object_fixture("site_modules.json", DOMAIN)
        )
        mock_client.get_site_detail.return_value = SiteDetail(
            load_json_object_fixture("site_detail.json", DOMAIN)
        )
        mock_client.get_device_power_parameters.return_value = [
            PowerParameter(parameter)
            for parameter in load_json_object_fixture(
                "device_power_parameters.json", DOMAIN
            )["list"]
        ]
        mock_client.get_device_parameter_readings.return_value = {
            name: ParameterReading(value=value, unit=unit, time=LAST_REPORTED)
            for name, value, unit in (
                ("Production", 1500, "W"),
                ("AC Voltage", 230, "V"),
                ("AC Frequency", 60.1, "Hz"),
                ("Temperature", 45, "°C"),
            )
        }
        yield mock_client
