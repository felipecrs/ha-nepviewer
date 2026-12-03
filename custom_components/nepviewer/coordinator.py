"""DataUpdateCoordinator for the NEPViewer integration."""

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo
import logging
from typing import override

from aionepviewer import (
    Device,
    DeviceStatisticsOverview,
    Module,
    NepApiError,
    NepAuthError,
    NepConnectionError,
    NepSessionError,
    NepViewer,
    ParameterReading,
    PowerParameter,
    Site,
    SiteOverview,
)

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
    UpdateFailedUnreachable,
)
from homeassistant.util import dt as dt_util

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

SCAN_INTERVAL = timedelta(minutes=5)

# Inverters normally report every few minutes, but gaps of an hour are common.
# They also stop reporting every night, so they're offline until the morning.
REPORT_TIMEOUT = timedelta(minutes=90)

type NepViewerConfigEntry = ConfigEntry[NepViewerCoordinator]


@dataclass(kw_only=True, slots=True)
class NepViewerData:
    """Data returned by a single coordinator refresh."""

    site_overviews: dict[str, SiteOverview]
    device_overviews: dict[str, DeviceStatisticsOverview]
    # Outer key: device sn. Inner key: module plc_sn.
    device_modules: dict[str, dict[str, Module]]
    # Outer key: device sn. Inner key: parameter name. Only the parameters in use.
    device_readings: dict[str, dict[str, ParameterReading]]


@contextmanager
def _translate_errors() -> Generator[None]:
    """Translate NEPViewer errors to Home Assistant errors."""
    try:
        yield
    except NepAuthError as err:
        raise ConfigEntryAuthFailed(
            translation_domain=DOMAIN, translation_key="auth_failed"
        ) from err
    except NepConnectionError as err:
        raise UpdateFailedUnreachable(
            translation_domain=DOMAIN, translation_key="cannot_connect"
        ) from err
    except NepApiError as err:
        raise UpdateFailed(
            translation_domain=DOMAIN, translation_key="api_error"
        ) from err
    except NepSessionError as err:
        raise UpdateFailed(
            translation_domain=DOMAIN, translation_key="session_rejected"
        ) from err


class NepViewerCoordinator(DataUpdateCoordinator[NepViewerData]):
    """Coordinator that polls the NEPViewer cloud API."""

    config_entry: NepViewerConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: NepViewerConfigEntry,
        client: NepViewer,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=SCAN_INTERVAL,
        )
        self._client = client
        self.sites: list[Site] = []
        self.devices: list[Device] = []
        # Key: device sn. Fetched once, as the parameters of a model don't change.
        self.parameters: dict[str, list[PowerParameter]] = {}
        self._time_zones: dict[str, tzinfo | None] = {}
        self._not_reporting: set[str] = set()

    @override
    async def _async_update_data(self) -> NepViewerData:
        """Fetch the sites and devices, and their current overview data."""
        with _translate_errors():
            sites = await self._client.get_sites()
            devices = await self._client.get_devices()
            for site in sites:
                if site.sid in self._time_zones:
                    continue
                try:
                    detail = await self._client.get_site_detail(site.sid)
                except NepConnectionError, NepApiError:
                    _LOGGER.debug("Could not fetch site detail for %s", site.sid)
                else:
                    zone = await dt_util.async_get_time_zone(detail.timezone)
                    if zone is None:
                        _LOGGER.warning(
                            "Unknown time zone %r of %s, so its parameters can't be read",
                            detail.timezone,
                            site.site_name,
                        )
                    self._time_zones[site.sid] = zone

            site_overviews = {
                site.sid: await self._client.get_site_overview(site.sid)
                for site in sites
            }
            device_overviews = {
                device.sn: await self._client.get_device_statistics_overview(device.sn)
                for device in devices
            }
            device_modules: dict[str, dict[str, Module]] = {}
            for site in sites:
                modules_data = await self._client.get_site_modules(site.sid)
                for device_entry in modules_data.devices:
                    device_modules[device_entry.sn] = {
                        module.plc_sn: module for module in device_entry.modules
                    }
            # Disabled sensors don't listen, so only the parameters in use are read.
            # Nothing listens yet to a list fetched now, so it reads all of them.
            in_use = set(self.async_contexts())
            device_readings: dict[str, dict[str, ParameterReading]] = {}
            for device in devices:
                if (parameters := self.parameters.get(device.sn)) is None:
                    try:
                        parameters = await self._client.get_device_power_parameters(
                            device.sn
                        )
                    except NepConnectionError, NepApiError:
                        _LOGGER.debug("Could not fetch the parameters of %s", device.sn)
                        continue
                    self.parameters[device.sn] = parameters
                elif self.data is not None:
                    parameters = [
                        p for p in parameters if (device.sn, p.name) in in_use
                    ]
                time_zone = self._time_zones.get(device.sid)
                # The chart times are in the time zone of the site, and the sensors
                # of a device that isn't reporting are unavailable anyway
                if (
                    not parameters
                    or time_zone is None
                    or not self._is_reporting(device, device_overviews[device.sn])
                ):
                    continue
                try:
                    readings = await self._client.get_device_parameter_readings(
                        device.sn,
                        parameters,
                        dt_util.now(time_zone).date(),
                        time_zone,
                    )
                except NepConnectionError, NepApiError:
                    _LOGGER.debug("Could not fetch the readings of %s", device.sn)
                else:
                    device_readings[device.sn] = readings

        self.sites = sites
        self.devices = devices
        self._async_update_device_registry()

        for device in devices:
            reporting = self._is_reporting(device, device_overviews[device.sn])
            if not reporting and device.sn not in self._not_reporting:
                _LOGGER.info(
                    "%s stopped reporting to NEPViewer", device.alias or device.sn
                )
                self._not_reporting.add(device.sn)
            elif reporting and device.sn in self._not_reporting:
                _LOGGER.info(
                    "%s is reporting to NEPViewer again", device.alias or device.sn
                )
                self._not_reporting.remove(device.sn)

        return NepViewerData(
            site_overviews=site_overviews,
            device_overviews=device_overviews,
            device_modules=device_modules,
            device_readings=device_readings,
        )

    @callback
    def _async_update_device_registry(self) -> None:
        """Add the sites and devices to the device registry, and remove stale ones."""
        device_registry = dr.async_get(self.hass)
        entry_id = self.config_entry.entry_id
        # Parent devices must exist before via_device_id can refer to them
        for site in self.sites:
            device_registry.async_get_or_create(
                config_entry_id=entry_id,
                identifiers={(DOMAIN, site.sid)},
                name=site.site_name,
                entry_type=dr.DeviceEntryType.SERVICE,
                manufacturer="NEP",
            )
        for device in self.devices:
            site_device = device_registry.async_get_device_by_identifier(
                (DOMAIN, device.sid), entry_id
            )
            device_registry.async_get_or_create(
                config_entry_id=entry_id,
                identifiers={(DOMAIN, device.sn)},
                name=device.alias or device.sn,
                manufacturer="NEP",
                model=device.model_name or None,
                serial_number=device.sn,
                sw_version=" / ".join(
                    filter(None, [device.cpu_version, device.wifi_version])
                )
                or None,
                via_device_id=site_device.id if site_device else None,
            )

        # An empty list can be an API hiccup, so it doesn't prove that hardware is gone
        if not self.sites or not self.devices:
            return
        current = {(DOMAIN, site.sid) for site in self.sites} | {
            (DOMAIN, device.sn) for device in self.devices
        }
        for device_entry in dr.async_entries_for_config_entry(
            device_registry, entry_id
        ):
            if device_entry.identifiers.isdisjoint(current):
                _LOGGER.debug("Removing %s, gone from NEPViewer", device_entry.name)
                # Its panels are removed with it
                device_registry.async_remove_device(device_entry.id)

    def _last_reported(
        self, device: Device, overview: DeviceStatisticsOverview
    ) -> datetime | None:
        """Return when the device last reported, according to the overview."""
        if (time_zone := self._time_zones.get(device.sid)) is None:
            return None
        return overview.last_update_datetime(time_zone)

    def _is_reporting(self, device: Device, overview: DeviceStatisticsOverview) -> bool:
        """Return if the overview is recent enough to be trusted."""
        # Without the time zone of the site, the report time can't be read
        if self._time_zones.get(device.sid) is None:
            return True
        # A device that never reported has no report time
        reported = self._last_reported(device, overview)
        return reported is not None and dt_util.utcnow() - reported <= REPORT_TIMEOUT

    def last_reported(self, device: Device) -> datetime | None:
        """Return when the device last reported to the cloud."""
        return self._last_reported(device, self.data.device_overviews[device.sn])

    def is_device_reporting(self, device: Device) -> bool:
        """Return if the device is listed and its values are recent enough to be trusted."""
        return (
            device.sn in self.data.device_overviews
            and device.sn not in self._not_reporting
        )

    def is_site_reporting(self, sid: str) -> bool:
        """Return if the site is listed and any of its devices is reporting."""
        devices = [device for device in self.devices if device.sid == sid]
        return sid in self.data.site_overviews and (
            not devices or any(map(self.is_device_reporting, devices))
        )
