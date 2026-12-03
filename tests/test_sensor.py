"""Tests for NEPViewer sensor platform."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
import logging
from unittest.mock import MagicMock
from zoneinfo import ZoneInfo

from aionepviewer import (
    Device,
    DeviceStatisticsOverview,
    NepApiError,
    NepAuthError,
    NepConnectionError,
    NepSessionError,
    ParameterReading,
    PowerParameter,
    SiteModulesData,
)
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    snapshot_platform,
)
from syrupy.assertion import SnapshotAssertion

from custom_components.nepviewer.const import DOMAIN
from custom_components.nepviewer.coordinator import REPORT_TIMEOUT, SCAN_INTERVAL
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .conftest import LAST_REPORTED, api_timestamp

pytestmark = pytest.mark.freeze_time(LAST_REPORTED)

SITE_ENTITY_ID = "sensor.test_site_current_power"
DEVICE_ENTITY_ID = "sensor.test_device_current_power"
LAST_REPORTED_ENTITY_ID = "sensor.test_device_last_reported"
PANEL_ENTITY_ID = "sensor.test_device_panel_1_current_power"
PARAMETER_ENTITY_IDS = (
    "sensor.test_device_ac_voltage",
    "sensor.test_device_ac_frequency",
    "sensor.test_device_temperature",
)
VOLTAGE_ENTITY_ID = PARAMETER_ENTITY_IDS[0]
ENERGY_ENTITY_IDS = (
    "sensor.test_site_energy_today",
    "sensor.test_site_lifetime_energy",
    "sensor.test_device_energy_today",
    "sensor.test_device_lifetime_energy",
    "sensor.test_device_panel_1_energy_today",
)


@pytest.mark.usefixtures("mock_nepviewer")
async def test_sensors(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test sensor entity registration and states."""
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    await snapshot_platform(hass, entity_registry, snapshot, mock_config_entry.entry_id)


@pytest.mark.usefixtures("mock_nepviewer")
async def test_sensor_names_unique_per_device(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """Test that no two sensors of a device have the same name."""
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    names_by_device: dict[str | None, list[str | None]] = {}
    for entry in er.async_entries_for_config_entry(
        entity_registry, mock_config_entry.entry_id
    ):
        assert entry.translation_key or entry.original_device_class, entry.entity_id
        names_by_device.setdefault(entry.device_id, []).append(entry.original_name)
    for names in names_by_device.values():
        assert len(names) == len(set(names)), names


async def test_update_failed(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test that sensors become unavailable when the API cannot be reached."""
    caplog.set_level(logging.INFO)
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(SITE_ENTITY_ID).state == "1500.0"

    mock_nepviewer.get_site_overview.side_effect = NepConnectionError
    for _ in range(2):
        freezer.tick(SCAN_INTERVAL)
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
        assert hass.states.get(SITE_ENTITY_ID).state == STATE_UNAVAILABLE
    assert caplog.text.count("nepviewer is unavailable") == 1

    mock_nepviewer.get_site_overview.side_effect = None
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(SITE_ENTITY_ID).state == "1500.0"
    assert caplog.text.count("Fetching nepviewer data recovered") == 1


async def test_missing_panel(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that only the panel becomes unavailable when it is no longer reported."""
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(PANEL_ENTITY_ID).state == "750.0"

    mock_nepviewer.get_site_modules.return_value = SiteModulesData({"list": []})
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(PANEL_ENTITY_ID).state == STATE_UNAVAILABLE
    assert hass.states.get(SITE_ENTITY_ID).state == "1500.0"


async def test_auth_failed(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that sensors become unavailable when the credentials are rejected."""
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    mock_nepviewer.get_site_overview.side_effect = NepAuthError
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)

    assert hass.states.get(SITE_ENTITY_ID).state == STATE_UNAVAILABLE

    flows = hass.config_entries.flow.async_progress()
    assert len(flows) == 1
    assert flows[0]["step_id"] == "reauth_confirm"
    assert flows[0]["context"]["entry_id"] == mock_config_entry.entry_id


async def test_session_rejected(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that polling goes on when another client takes over the session."""
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    mock_nepviewer.get_site_overview.side_effect = NepSessionError
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(SITE_ENTITY_ID).state == STATE_UNAVAILABLE

    mock_nepviewer.get_site_overview.side_effect = None
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(SITE_ENTITY_ID).state == "1500.0"


@pytest.mark.parametrize(
    "power", [pytest.param(1500.0, id="producing"), pytest.param(0.0, id="night")]
)
async def test_not_reporting(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
    power: float,
) -> None:
    """Test that measurements are unavailable while the inverter doesn't report."""
    caplog.set_level(logging.INFO)
    overview = mock_nepviewer.get_device_statistics_overview.return_value
    overview.raw_data["totalNow"] = power
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    freezer.move_to(LAST_REPORTED + REPORT_TIMEOUT - timedelta(minutes=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(SITE_ENTITY_ID).state == "1500.0"
    assert hass.states.get(DEVICE_ENTITY_ID).state == str(power)
    assert hass.states.get(PANEL_ENTITY_ID).state == "750.0"
    assert hass.states.get(VOLTAGE_ENTITY_ID).state == "230"

    for _ in range(2):
        freezer.tick(SCAN_INTERVAL)
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
    for entity_id in (
        SITE_ENTITY_ID,
        DEVICE_ENTITY_ID,
        PANEL_ENTITY_ID,
        *PARAMETER_ENTITY_IDS,
    ):
        assert hass.states.get(entity_id).state == STATE_UNAVAILABLE, entity_id
    # NEPViewer still has the energy produced and when the device last reported
    for entity_id in ENERGY_ENTITY_IDS:
        assert hass.states.get(entity_id).state != STATE_UNAVAILABLE, entity_id
    assert hass.states.get(LAST_REPORTED_ENTITY_ID).state == LAST_REPORTED.isoformat()
    assert caplog.text.count("Test Device stopped reporting to NEPViewer") == 1

    # No readings are requested while the device doesn't report
    readings_requests = mock_nepviewer.get_device_parameter_readings.call_count
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert mock_nepviewer.get_device_parameter_readings.call_count == readings_requests

    overview.raw_data["lastUpdateTime"] = api_timestamp(dt_util.utcnow())
    readings = mock_nepviewer.get_device_parameter_readings.return_value
    for name, reading in readings.items():
        readings[name] = replace(reading, time=dt_util.utcnow())
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(SITE_ENTITY_ID).state == "1500.0"
    assert hass.states.get(DEVICE_ENTITY_ID).state == str(power)
    assert hass.states.get(PANEL_ENTITY_ID).state == "750.0"
    assert hass.states.get(VOLTAGE_ENTITY_ID).state == "230"
    assert caplog.text.count("Test Device is reporting to NEPViewer again") == 1


async def test_one_device_not_reporting(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that the site stays available while another inverter reports."""
    freezer.move_to(LAST_REPORTED + timedelta(hours=2))
    stale = mock_nepviewer.get_device_statistics_overview.return_value
    fresh = DeviceStatisticsOverview(
        {**stale.raw_data, "lastUpdateTime": api_timestamp(dt_util.utcnow())}
    )
    mock_nepviewer.get_devices.return_value.append(
        Device({"sid": "test_sid", "sn": "FRESH_SN", "alias": "Fresh Device"})
    )
    mock_nepviewer.get_device_statistics_overview.side_effect = {
        "TEST_SN": stale,
        "FRESH_SN": fresh,
    }.get
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get(DEVICE_ENTITY_ID).state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.fresh_device_current_power").state == "1500.0"
    assert hass.states.get(SITE_ENTITY_ID).state == "1500.0"


@pytest.mark.parametrize(
    ("overview", "site_detail", "power"),
    [
        pytest.param({"lastUpdateTime": 0}, {}, STATE_UNAVAILABLE, id="never_reported"),
        pytest.param({}, {"timezone": ""}, "1500.0", id="no_time_zone"),
    ],
)
async def test_unknown_last_reported(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    caplog: pytest.LogCaptureFixture,
    overview: dict[str, int],
    site_detail: dict[str, str],
    power: str,
) -> None:
    """Test a device that never reported, and a time zone that can't be loaded."""
    mock_nepviewer.get_device_statistics_overview.return_value.raw_data.update(overview)
    mock_nepviewer.get_site_detail.return_value.raw_data.update(site_detail)
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get(LAST_REPORTED_ENTITY_ID).state == STATE_UNKNOWN
    # Without a time zone, the report time can't be read, so the values are kept
    assert hass.states.get(DEVICE_ENTITY_ID).state == power
    assert hass.states.get(SITE_ENTITY_ID).state == power
    mock_nepviewer.get_device_parameter_readings.assert_not_called()
    assert hass.states.get(VOLTAGE_ENTITY_ID).state == STATE_UNAVAILABLE
    assert ("Unknown time zone" in caplog.text) == bool(site_detail)


async def test_site_detail_retried(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that a site detail that failed to load is fetched on later updates."""
    mock_nepviewer.get_site_detail.side_effect = NepConnectionError
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(LAST_REPORTED_ENTITY_ID).state == STATE_UNKNOWN
    # Without the time zone of the site, the chart times are unknown
    mock_nepviewer.get_device_parameter_readings.assert_not_called()
    assert hass.states.get(VOLTAGE_ENTITY_ID).state == STATE_UNAVAILABLE

    mock_nepviewer.get_site_detail.side_effect = None
    for _ in range(2):
        freezer.tick(SCAN_INTERVAL)
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(LAST_REPORTED_ENTITY_ID).state == LAST_REPORTED.isoformat()
    assert hass.states.get(VOLTAGE_ENTITY_ID).state == "230"
    assert mock_nepviewer.get_site_detail.call_count == 2


async def test_reported_units(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
) -> None:
    """Test that values are converted from the units NEPViewer reports."""
    production = {
        "today": "0.005",
        "todayUnit": "MWh",
        "total": "0.1",
        "totalUnit": "MWh",
    }
    mock_nepviewer.get_site_overview.return_value.raw_data.update(
        statisticsProduction=production,
        energy={"PVPanel": {"power": 1.5, "powerUnit": "kW"}},
    )
    mock_nepviewer.get_device_statistics_overview.return_value.raw_data.update(
        totalNow=1.5, totalNowUnit="kW", production=production
    )
    (device,) = mock_nepviewer.get_site_modules.return_value.raw_data["list"]
    device["modules"][0].update(
        now=0.75, nowUnit="kW", todayPower=0.0025, todayPowerUnit="MWh"
    )
    mock_nepviewer.get_device_parameter_readings.return_value["Temperature"] = (
        ParameterReading(value=113, unit="°F", time=LAST_REPORTED)
    )
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    for entity_id, state in (
        (SITE_ENTITY_ID, "1500.0"),
        ("sensor.test_site_energy_today", "5.0"),
        ("sensor.test_site_lifetime_energy", "100.0"),
        (DEVICE_ENTITY_ID, "1500.0"),
        ("sensor.test_device_energy_today", "5.0"),
        ("sensor.test_device_lifetime_energy", "100.0"),
        (PANEL_ENTITY_ID, "750.0"),
        ("sensor.test_device_panel_1_energy_today", "2.5"),
        ("sensor.test_device_temperature", "45.0"),
    ):
        assert hass.states.get(entity_id).state == state, entity_id


async def test_disabled_parameter_sensors_not_read(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    entity_registry: er.EntityRegistry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that the parameters of disabled sensors aren't read."""
    mock_config_entry.add_to_hass(hass)
    for key in ("ac_voltage", "ac_frequency", "temperature"):
        entity_registry.async_get_or_create(
            Platform.SENSOR,
            DOMAIN,
            f"TEST_SN_{key}",
            config_entry=mock_config_entry,
            disabled_by=er.RegistryEntryDisabler.USER,
        )
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    # Only the first refresh, before any sensor listens
    assert mock_nepviewer.get_device_parameter_readings.call_count == 1


async def test_parameters_retried(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that a failed parameter list only delays the parameter sensors."""
    mock_nepviewer.get_device_power_parameters.side_effect = NepApiError(500, "error")
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(DEVICE_ENTITY_ID).state == "1500.0"
    assert hass.states.get(VOLTAGE_ENTITY_ID) is None

    mock_nepviewer.get_device_power_parameters.side_effect = None
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(VOLTAGE_ENTITY_ID).state == "230"


async def test_parameters_not_reported(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
) -> None:
    """Test that only the parameters that a device reports get a sensor."""
    mock_nepviewer.get_device_power_parameters.return_value = [
        PowerParameter({"name": "Production", "unit": "W"}),
        PowerParameter({"name": "Temperature", "unit": "°C"}),
    ]
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.test_device_ac_voltage") is None
    assert hass.states.get("sensor.test_device_ac_frequency") is None
    assert hass.states.get("sensor.test_device_temperature").state == "45"


# Noon at the site, and already the next day in Tokyo
@pytest.mark.freeze_time(datetime(2026, 11, 25, 15, 30, tzinfo=UTC))
async def test_parameter_readings_requests(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that readings are of the day at the site, and parameters are fetched once."""
    # A day ahead of the site
    await hass.config.async_set_time_zone("Asia/Tokyo")
    mock_nepviewer.get_device_parameter_readings.return_value = {}
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)

    assert mock_nepviewer.get_device_power_parameters.call_count == 1
    assert mock_nepviewer.get_device_parameter_readings.call_count == 2
    # Only the parameters that sensors use, without the production
    mock_nepviewer.get_device_parameter_readings.assert_called_with(
        "TEST_SN",
        mock_nepviewer.get_device_power_parameters.return_value[1:],
        date(2026, 11, 25),
        ZoneInfo("America/Sao_Paulo"),
    )
    # The device reports, but has no readings yet
    for entity_id in PARAMETER_ENTITY_IDS:
        assert hass.states.get(entity_id).state == STATE_UNKNOWN


async def test_parameter_readings_outdated(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that a reading older than the timeout is unknown while the device reports."""
    overview = mock_nepviewer.get_device_statistics_overview.return_value
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    freezer.move_to(LAST_REPORTED + REPORT_TIMEOUT + timedelta(minutes=1))
    overview.raw_data["lastUpdateTime"] = api_timestamp(dt_util.utcnow())
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(DEVICE_ENTITY_ID).state == "1500.0"
    for entity_id in PARAMETER_ENTITY_IDS:
        assert hass.states.get(entity_id).state == STATE_UNKNOWN, entity_id


@pytest.mark.parametrize("error", [NepConnectionError, NepApiError(500, "error")])
async def test_parameter_readings_failed(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    freezer: FrozenDateTimeFactory,
    error: Exception,
) -> None:
    """Test that only the parameter sensors become unavailable when readings fail."""
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    mock_nepviewer.get_device_parameter_readings.side_effect = error
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(VOLTAGE_ENTITY_ID).state == STATE_UNAVAILABLE
    assert hass.states.get(DEVICE_ENTITY_ID).state == "1500.0"

    mock_nepviewer.get_device_parameter_readings.side_effect = None
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(VOLTAGE_ENTITY_ID).state == "230"
