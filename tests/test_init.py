"""Test the NEPViewer integration setup."""

from unittest.mock import MagicMock, patch

from aionepviewer import (
    Device,
    NepApiError,
    NepAuthError,
    NepConnectionError,
    NepSessionError,
    Site,
)
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant.typing import WebSocketGenerator
from syrupy.assertion import SnapshotAssertion

from custom_components.nepviewer.const import DOMAIN
from custom_components.nepviewer.coordinator import SCAN_INTERVAL
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.setup import async_setup_component

from .conftest import LAST_REPORTED

SITE_ENTITY_ID = "sensor.test_site_current_power"
DEVICE_ENTITY_ID = "sensor.test_device_current_power"
NEW_SITE_ENTITY_ID = "sensor.new_site_current_power"
NEW_DEVICE_ENTITY_ID = "sensor.new_device_current_power"
NEW_PANEL_ENTITY_ID = "sensor.new_device_panel_1_current_power"


@pytest.mark.usefixtures("mock_nepviewer")
async def test_load_unload_entry(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Test that a config entry can be set up and unloaded."""
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.LOADED

    await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.parametrize("method", ["get_sites", "get_site_overview"])
@pytest.mark.parametrize(
    ("side_effect", "expected_state"),
    [
        pytest.param(
            NepAuthError,
            ConfigEntryState.SETUP_ERROR,
            id="auth_failure_setup_error",
        ),
        pytest.param(
            NepConnectionError,
            ConfigEntryState.SETUP_RETRY,
            id="connection_error_setup_retry",
        ),
        pytest.param(
            NepApiError(500, "error"),
            ConfigEntryState.SETUP_RETRY,
            id="api_error_setup_retry",
        ),
        pytest.param(
            NepSessionError,
            ConfigEntryState.SETUP_RETRY,
            id="session_rejected_setup_retry",
        ),
    ],
)
async def test_setup_entry_raises(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    method: str,
    side_effect: Exception | type[Exception],
    expected_state: ConfigEntryState,
) -> None:
    """Test that setup fails gracefully on API errors."""
    getattr(mock_nepviewer, method).side_effect = side_effect

    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is expected_state


async def test_devices(
    hass: HomeAssistant,
    device_registry: dr.DeviceRegistry,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    snapshot: SnapshotAssertion,
) -> None:
    """Test the registered devices and how they are linked."""
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    devices = {
        name: device_registry.async_get_device_by_identifier(
            (DOMAIN, identifier), mock_config_entry.entry_id
        )
        for name, identifier in (("site", "test_sid"), ("gateway", "TEST_SN"))
    }
    devices["panel"] = device_registry.async_get_child_device_by_identifier(
        (DOMAIN, "TEST_SN_1"), mock_config_entry.entry_id
    )
    assert devices == snapshot


@pytest.mark.parametrize("side_effect", [NepConnectionError, NepApiError(500, "error")])
async def test_site_detail_is_optional(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    side_effect: Exception | type[Exception],
) -> None:
    """Test that setup succeeds without the site details."""
    mock_nepviewer.get_site_detail.side_effect = side_effect

    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.LOADED


async def test_gateway_of_unknown_site(
    hass: HomeAssistant,
    device_registry: dr.DeviceRegistry,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
) -> None:
    """Test that a gateway is set up when its site is not listed."""
    mock_nepviewer.get_sites.return_value = []

    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.LOADED
    gateway = device_registry.async_get_device_by_identifier(
        (DOMAIN, "TEST_SN"), mock_config_entry.entry_id
    )
    assert gateway is not None
    assert gateway.via_device_id is None


def _add_new_hardware(mock_nepviewer: MagicMock) -> None:
    """Add a site with a device and a panel to the account."""
    mock_nepviewer.get_sites.return_value.append(
        Site({"sid": "new_sid", "siteName": "New Site"})
    )
    mock_nepviewer.get_devices.return_value.append(
        Device({"sid": "new_sid", "sn": "NEW_SN", "alias": "New Device"})
    )
    mock_nepviewer.get_site_modules.return_value.raw_data["list"].append(
        {"sn": "NEW_SN", "modules": [{"plcSN": "NEW_SN_1", "addr": 1, "now": 500.0}]}
    )


async def _async_update(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Let the coordinator poll NEPViewer."""
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


@pytest.mark.freeze_time(LAST_REPORTED)
async def test_new_hardware(
    hass: HomeAssistant,
    device_registry: dr.DeviceRegistry,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that new sites, devices, and panels are added without a reload."""
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(NEW_DEVICE_ENTITY_ID) is None

    _add_new_hardware(mock_nepviewer)
    (device,) = mock_nepviewer.get_site_modules.return_value.raw_data["list"][:1]
    device["modules"].append({"plcSN": "TEST_SN_2", "addr": 2, "now": 250.0})
    await _async_update(hass, freezer)

    for entity_id, state in (
        (NEW_SITE_ENTITY_ID, "1500.0"),
        (NEW_DEVICE_ENTITY_ID, "1500.0"),
        ("sensor.new_device_last_reported", LAST_REPORTED.isoformat()),
        (NEW_PANEL_ENTITY_ID, "500.0"),
        ("sensor.test_device_panel_2_current_power", "250.0"),
    ):
        assert hass.states.get(entity_id).state == state, entity_id
    site = device_registry.async_get_device_by_identifier(
        (DOMAIN, "new_sid"), mock_config_entry.entry_id
    )
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, "NEW_SN"), mock_config_entry.entry_id
    )
    panel = device_registry.async_get_child_device_by_identifier(
        (DOMAIN, "NEW_SN_1"), mock_config_entry.entry_id
    )
    assert site is not None
    assert device is not None
    assert device.via_device_id == site.id
    assert panel is not None
    assert panel.parent_device_id == device.id


@pytest.mark.freeze_time(LAST_REPORTED)
async def test_stale_hardware(
    hass: HomeAssistant,
    device_registry: dr.DeviceRegistry,
    entity_registry: er.EntityRegistry,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that hardware gone from the account is removed, and added back."""
    mock_config_entry.add_to_hass(hass)
    removed_while_stopped = device_registry.async_get_or_create(
        config_entry_id=mock_config_entry.entry_id, identifiers={(DOMAIN, "OLD_SN")}
    )
    _add_new_hardware(mock_nepviewer)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert device_registry.async_get(removed_while_stopped.id) is None
    assert hass.states.get(NEW_PANEL_ENTITY_ID).state == "500.0"

    sites = mock_nepviewer.get_sites.return_value
    devices = mock_nepviewer.get_devices.return_value
    mock_nepviewer.get_sites.return_value = sites[:1]
    mock_nepviewer.get_devices.return_value = devices[:1]
    await _async_update(hass, freezer)

    for identifier in ("new_sid", "NEW_SN"):
        assert not device_registry.async_get_device_by_identifier(
            (DOMAIN, identifier), mock_config_entry.entry_id
        )
    assert not device_registry.async_get_child_device_by_identifier(
        (DOMAIN, "NEW_SN_1"), mock_config_entry.entry_id
    )
    for entity_id in (NEW_SITE_ENTITY_ID, NEW_DEVICE_ENTITY_ID, NEW_PANEL_ENTITY_ID):
        assert entity_registry.async_get(entity_id) is None
        assert hass.states.get(entity_id) is None
    assert hass.states.get(DEVICE_ENTITY_ID).state == "1500.0"

    mock_nepviewer.get_sites.return_value = sites
    mock_nepviewer.get_devices.return_value = devices
    await _async_update(hass, freezer)

    for entity_id in (NEW_SITE_ENTITY_ID, NEW_DEVICE_ENTITY_ID):
        assert hass.states.get(entity_id).state == "1500.0"
    assert hass.states.get(NEW_PANEL_ENTITY_ID).state == "500.0"


@pytest.mark.freeze_time(LAST_REPORTED)
@pytest.mark.parametrize(
    ("method", "return_value", "side_effect", "entity_id"),
    [
        pytest.param(
            "get_sites", None, NepConnectionError, SITE_ENTITY_ID, id="sites_failed"
        ),
        pytest.param(
            "get_devices",
            None,
            NepConnectionError,
            DEVICE_ENTITY_ID,
            id="devices_failed",
        ),
        pytest.param("get_sites", [], None, SITE_ENTITY_ID, id="no_sites"),
        pytest.param("get_devices", [], None, DEVICE_ENTITY_ID, id="no_devices"),
    ],
)
async def test_hardware_kept_on_bad_refresh(
    hass: HomeAssistant,
    device_registry: dr.DeviceRegistry,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
    method: str,
    return_value: list[Site | Device] | None,
    side_effect: type[Exception] | None,
    entity_id: str,
) -> None:
    """Test that nothing is removed when a list fails or comes back empty."""
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    devices = dr.async_entries_for_config_entry(
        device_registry, mock_config_entry.entry_id
    )

    mock = getattr(mock_nepviewer, method)
    previous = mock.return_value
    mock.return_value = return_value
    mock.side_effect = side_effect
    await _async_update(hass, freezer)

    assert (
        dr.async_entries_for_config_entry(device_registry, mock_config_entry.entry_id)
        == devices
    )
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE

    mock.return_value = previous
    mock.side_effect = None
    await _async_update(hass, freezer)

    for state in hass.states.async_all():
        assert state.state != STATE_UNAVAILABLE, state.entity_id
    assert "already exists" not in caplog.text
    assert "Unexpected error" not in caplog.text


@pytest.mark.freeze_time(LAST_REPORTED)
@pytest.mark.parametrize(
    ("sids", "sns"),
    [
        pytest.param(["new_sid", "other_sid"], ["NEW_SN"], id="full_sites"),
        pytest.param(["new_sid"], ["NEW_SN", "OTHER_SN"], id="full_devices"),
    ],
)
async def test_hardware_kept_on_full_page(
    hass: HomeAssistant,
    device_registry: dr.DeviceRegistry,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    freezer: FrozenDateTimeFactory,
    sids: list[str],
    sns: list[str],
) -> None:
    """Test that nothing is removed when a list can continue on another page."""
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    mock_nepviewer.get_sites.return_value = [Site({"sid": sid}) for sid in sids]
    mock_nepviewer.get_devices.return_value = [
        Device({"sid": "new_sid", "sn": sn}) for sn in sns
    ]
    with patch("custom_components.nepviewer.coordinator.PAGE_SIZE", 2):
        await _async_update(hass, freezer)

    for identifier in ("test_sid", "TEST_SN", *sids, *sns):
        assert device_registry.async_get_device_by_identifier(
            (DOMAIN, identifier), mock_config_entry.entry_id
        ), identifier


@pytest.mark.freeze_time(LAST_REPORTED)
async def test_remove_device(
    hass: HomeAssistant,
    device_registry: dr.DeviceRegistry,
    mock_config_entry: MockConfigEntry,
    mock_nepviewer: MagicMock,
    freezer: FrozenDateTimeFactory,
    hass_ws_client: WebSocketGenerator,
) -> None:
    """Test that only hardware NEPViewer no longer reports can be removed."""
    assert await async_setup_component(hass, "config", {})
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)

    site = device_registry.async_get_device_by_identifier(
        (DOMAIN, "test_sid"), mock_config_entry.entry_id
    )
    assert site is not None
    response = await client.remove_device(site.id)
    assert not response["success"]

    panel = device_registry.async_get_child_device_by_identifier(
        (DOMAIN, "TEST_SN_1"), mock_config_entry.entry_id
    )
    assert panel is not None
    response = await client.remove_device(panel.id)
    assert not response["success"]

    modules = mock_nepviewer.get_site_modules.return_value.raw_data
    mock_nepviewer.get_site_modules.return_value.raw_data = {"list": []}
    await _async_update(hass, freezer)
    response = await client.remove_device(panel.id)
    assert response["success"]
    assert hass.states.get("sensor.test_device_panel_1_current_power") is None

    mock_nepviewer.get_site_modules.return_value.raw_data = modules
    await _async_update(hass, freezer)
    assert hass.states.get("sensor.test_device_panel_1_current_power").state == "750.0"
