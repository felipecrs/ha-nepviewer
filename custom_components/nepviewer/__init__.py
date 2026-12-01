"""The NEPViewer integration."""

from aionepviewer import NepViewer

from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import DOMAIN
from .coordinator import NepViewerConfigEntry, NepViewerCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: NepViewerConfigEntry) -> None:
    """Set up NEPViewer from a config entry."""
    client = NepViewer(
        async_get_clientsession(hass),
        entry.data[CONF_EMAIL],
        entry.data[CONF_PASSWORD],
    )
    coordinator = NepViewerCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)


async def async_unload_entry(hass: HomeAssistant, entry: NepViewerConfigEntry) -> None:
    """Unload a config entry."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: NepViewerConfigEntry, device_entry: dr.AnyDeviceEntry
) -> bool:
    """Allow removing a device that NEPViewer no longer reports."""
    data = entry.runtime_data.data
    current = {
        *data.site_overviews,
        *data.device_overviews,
        *(plc_sn for modules in data.device_modules.values() for plc_sn in modules),
    }
    return device_entry.identifiers.isdisjoint(
        (DOMAIN, identifier) for identifier in current
    )
