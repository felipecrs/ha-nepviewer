"""Diagnostics support for NEPViewer."""

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant

from .coordinator import NepViewerConfigEntry

TO_REDACT = {
    CONF_EMAIL,
    CONF_PASSWORD,
    # Set by the user
    "alias",
    "logo",
    "siteName",
    # Location
    "city",
    "latitude",
    "longitude",
    "stateName",
    "street",
    "zipCode",
    # Personal information
    "distributorEmail",
    "installerEmail",
    "thirdPartyOwnerEmail",
    "userEmail",
    # Serial numbers
    "plcSN",
    "sn",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: NepViewerConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    data = coordinator.data
    return async_redact_data(
        {
            "entry_data": entry.data,
            "sites": [
                {
                    "site": site.raw_data,
                    "overview": data.site_overviews[site.sid].raw_data,
                }
                for site in coordinator.sites
            ],
            "devices": [
                {
                    "device": device.raw_data,
                    "reporting": coordinator.is_device_reporting(device),
                    "overview": data.device_overviews[device.sn].raw_data,
                    "modules": [
                        module.raw_data
                        for module in data.device_modules.get(device.sn, {}).values()
                    ],
                    "parameters": [
                        parameter.raw_data
                        for parameter in coordinator.parameters.get(device.sn, [])
                    ],
                    "readings": {
                        name: asdict(reading)
                        for name, reading in data.device_readings.get(
                            device.sn, {}
                        ).items()
                    },
                }
                for device in coordinator.devices
            ],
        },
        TO_REDACT,
    )
