"""Sensor platform for the NEPViewer integration."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import override

from aionepviewer import Device, DeviceStatisticsOverview, Module, SiteOverview

from homeassistant.components.sensor import (
    UNIT_CONVERTERS,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    EntityCategory,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import ChildDeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import EnergyConverter, PowerConverter

from .const import DOMAIN
from .coordinator import REPORT_TIMEOUT, NepViewerConfigEntry, NepViewerCoordinator
from .entity import NepViewerEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class NepViewerSensorEntityDescription[_DataT](SensorEntityDescription):
    """Describes a NEPViewer sensor."""

    value_fn: Callable[[_DataT], float]


@dataclass(frozen=True, kw_only=True)
class NepViewerParameterSensorEntityDescription(SensorEntityDescription):
    """Describes a NEPViewer sensor for a parameter that a device reports."""

    parameter: str


def _watts(value: float, unit: str) -> float:
    """Convert a power from the unit NEPViewer reports it in."""
    return PowerConverter.convert(value, unit, UnitOfPower.WATT)


def _kilowatt_hours(value: float, unit: str) -> float:
    """Convert an energy from the unit NEPViewer reports it in."""
    return EnergyConverter.convert(value, unit, UnitOfEnergy.KILO_WATT_HOUR)


SITE_SENSOR_DESCRIPTIONS: tuple[NepViewerSensorEntityDescription[SiteOverview], ...] = (
    NepViewerSensorEntityDescription(
        key="current_power",
        translation_key="current_power",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: _watts(
            data.energy.pv_panel.power, data.energy.pv_panel.power_unit
        ),
    ),
    NepViewerSensorEntityDescription(
        key="energy_today",
        translation_key="energy_today",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda data: _kilowatt_hours(
            data.production.today, data.production.today_unit
        ),
    ),
    NepViewerSensorEntityDescription(
        key="energy_total",
        translation_key="energy_total",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda data: _kilowatt_hours(
            data.production.total, data.production.total_unit
        ),
    ),
)

DEVICE_SENSOR_DESCRIPTIONS: tuple[
    NepViewerSensorEntityDescription[DeviceStatisticsOverview], ...
] = (
    NepViewerSensorEntityDescription(
        key="current_power",
        translation_key="current_power",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: _watts(data.total_now, data.total_now_unit),
    ),
    NepViewerSensorEntityDescription(
        key="energy_today",
        translation_key="energy_today",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda data: _kilowatt_hours(
            data.production.today, data.production.today_unit
        ),
    ),
    NepViewerSensorEntityDescription(
        key="energy_total",
        translation_key="energy_total",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda data: _kilowatt_hours(
            data.production.total, data.production.total_unit
        ),
    ),
)

LAST_REPORTED_DESCRIPTION = SensorEntityDescription(
    key="last_reported",
    translation_key="last_reported",
    device_class=SensorDeviceClass.TIMESTAMP,
    entity_category=EntityCategory.DIAGNOSTIC,
)

PARAMETER_SENSOR_DESCRIPTIONS: tuple[NepViewerParameterSensorEntityDescription, ...] = (
    NepViewerParameterSensorEntityDescription(
        key="ac_voltage",
        translation_key="ac_voltage",
        parameter="AC Voltage",
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    NepViewerParameterSensorEntityDescription(
        key="ac_frequency",
        translation_key="ac_frequency",
        parameter="AC Frequency",
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        device_class=SensorDeviceClass.FREQUENCY,
        state_class=SensorStateClass.MEASUREMENT,
        # NEPViewer reports tenths of a hertz
        suggested_display_precision=1,
    ),
    NepViewerParameterSensorEntityDescription(
        key="temperature",
        parameter="Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        # NEPViewer reports whole degrees
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)

MODULE_SENSOR_DESCRIPTIONS: tuple[NepViewerSensorEntityDescription[Module], ...] = (
    NepViewerSensorEntityDescription(
        key="current_power",
        translation_key="current_power",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: _watts(data.now, data.now_unit),
    ),
    NepViewerSensorEntityDescription(
        key="energy_today",
        translation_key="energy_today",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda data: _kilowatt_hours(data.today_power, data.today_power_unit),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NepViewerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up NEPViewer sensors from a config entry."""
    coordinator = entry.runtime_data
    device_registry = dr.async_get(hass)
    known_identifiers: set[str] = set()
    # Devices whose parameters are known, which can take more than one update
    known_parameters: set[str] = set()

    @callback
    def _async_add_new_entities() -> None:
        """Add the entities of new sites, devices, and panels."""
        # Hardware that was removed is added again if it comes back
        registered = {
            identifier
            for device_entry in (
                *dr.async_entries_for_config_entry(device_registry, entry.entry_id),
                *dr.async_child_entries_for_config_entry(
                    device_registry, entry.entry_id
                ),
            )
            for domain, identifier in device_entry.identifiers
            if domain == DOMAIN
        }
        known_identifiers.intersection_update(registered)
        known_parameters.intersection_update(registered)

        entities: list[SensorEntity] = []
        for site in coordinator.sites:
            if site.sid in known_identifiers:
                continue
            known_identifiers.add(site.sid)
            entities.extend(
                NepViewerSiteSensorEntity(coordinator, site.sid, description)
                for description in SITE_SENSOR_DESCRIPTIONS
            )
        for device in coordinator.devices:
            if device.sn not in known_identifiers:
                known_identifiers.add(device.sn)
                entities.extend(
                    NepViewerDeviceSensorEntity(coordinator, device, description)
                    for description in DEVICE_SENSOR_DESCRIPTIONS
                )
                entities.append(
                    NepViewerLastReportedSensorEntity(
                        coordinator, device, LAST_REPORTED_DESCRIPTION
                    )
                )
            if device.sn not in known_parameters and (
                parameters := coordinator.parameters.get(device.sn)
            ):
                known_parameters.add(device.sn)
                names = {parameter.name for parameter in parameters}
                entities.extend(
                    NepViewerParameterSensorEntity(coordinator, device, description)
                    for description in PARAMETER_SENSOR_DESCRIPTIONS
                    if description.parameter in names
                )
            for module in coordinator.data.device_modules.get(device.sn, {}).values():
                if module.plc_sn in known_identifiers:
                    continue
                known_identifiers.add(module.plc_sn)
                entities.extend(
                    NepViewerModuleSensorEntity(
                        coordinator, device, module, description
                    )
                    for description in MODULE_SENSOR_DESCRIPTIONS
                )
        if entities:
            async_add_entities(entities)

    _async_add_new_entities()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_new_entities))


class NepViewerSiteSensorEntity(NepViewerEntity, SensorEntity):
    """A sensor entity for a NEPViewer site."""

    entity_description: NepViewerSensorEntityDescription[SiteOverview]

    @property
    @override
    def available(self) -> bool:
        """Return if the site is listed, and reporting for a measurement."""
        return (
            super().available
            and self._identifier in self.coordinator.data.site_overviews
            and (
                self.entity_description.state_class is not SensorStateClass.MEASUREMENT
                or self.coordinator.is_site_reporting(self._identifier)
            )
        )

    @property
    @override
    def native_value(self) -> float:
        """Return the sensor value."""
        return self.entity_description.value_fn(
            self.coordinator.data.site_overviews[self._identifier]
        )


class NepViewerDeviceSensorEntity(NepViewerEntity, SensorEntity):
    """A sensor entity for a NEPViewer gateway or microinverter."""

    entity_description: NepViewerSensorEntityDescription[DeviceStatisticsOverview]

    def __init__(
        self,
        coordinator: NepViewerCoordinator,
        device: Device,
        description: NepViewerSensorEntityDescription[DeviceStatisticsOverview],
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, device.sn, description)
        self._device = device

    @property
    @override
    def available(self) -> bool:
        """Return if the device is listed, and reporting for a measurement."""
        return (
            super().available
            and self._identifier in self.coordinator.data.device_overviews
            and (
                self.entity_description.state_class is not SensorStateClass.MEASUREMENT
                or self.coordinator.is_device_reporting(self._device)
            )
        )

    @property
    @override
    def native_value(self) -> float:
        """Return the sensor value."""
        return self.entity_description.value_fn(
            self.coordinator.data.device_overviews[self._identifier]
        )


class NepViewerLastReportedSensorEntity(NepViewerEntity, SensorEntity):
    """A sensor for when a device last reported, available even if it stopped."""

    def __init__(
        self,
        coordinator: NepViewerCoordinator,
        device: Device,
        description: SensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, device.sn, description)
        self._device = device

    @property
    @override
    def available(self) -> bool:
        """Return if the device is listed."""
        return (
            super().available
            and self._identifier in self.coordinator.data.device_overviews
        )

    @property
    @override
    def native_value(self) -> datetime | None:
        """Return when the device last reported."""
        return self.coordinator.last_reported(self._device)


class NepViewerParameterSensorEntity(NepViewerEntity, SensorEntity):
    """A sensor for a parameter that a gateway or microinverter reports."""

    entity_description: NepViewerParameterSensorEntityDescription

    def __init__(
        self,
        coordinator: NepViewerCoordinator,
        device: Device,
        description: NepViewerParameterSensorEntityDescription,
    ) -> None:
        """Initialize the entity, so the coordinator reads its parameter."""
        super().__init__(
            coordinator, device.sn, description, (device.sn, description.parameter)
        )
        self._device = device

    @property
    @override
    def available(self) -> bool:
        """Return if the device is reporting, and its readings were fetched."""
        return (
            super().available
            and self.coordinator.is_device_reporting(self._device)
            and self._identifier in self.coordinator.data.device_readings
        )

    @property
    @override
    def native_value(self) -> float | None:
        """Return the last value, converted from the unit NEPViewer reports."""
        reading = self.coordinator.data.device_readings[self._identifier].get(
            self.entity_description.parameter
        )
        # The last point of the chart stays if only the chart stops
        if reading is None or dt_util.utcnow() - reading.time > REPORT_TIMEOUT:
            return None
        return UNIT_CONVERTERS[self.entity_description.device_class].convert(
            reading.value,
            reading.unit,
            self.entity_description.native_unit_of_measurement,
        )


class NepViewerModuleSensorEntity(NepViewerEntity, SensorEntity):
    """A sensor entity for a single panel (PLC module) of a microinverter."""

    entity_description: NepViewerSensorEntityDescription[Module]

    def __init__(
        self,
        coordinator: NepViewerCoordinator,
        device: Device,
        module: Module,
        description: NepViewerSensorEntityDescription[Module],
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, module.plc_sn, description)
        self._device = device
        self._attr_device_info = ChildDeviceInfo(
            identifiers={(DOMAIN, module.plc_sn)},
            parent_device_id=dr.async_get_device_id_by_identifier(
                coordinator.hass,
                (DOMAIN, device.sn),
                config_entry_id=coordinator.config_entry.entry_id,
            ),
            translation_key="panel",
            translation_placeholders={"number": str(module.addr)},
        )

    @property
    @override
    def available(self) -> bool:
        """Return if the panel is listed, and reporting for a measurement."""
        return (
            super().available
            and self._identifier
            in self.coordinator.data.device_modules.get(self._device.sn, {})
            and (
                self.entity_description.state_class is not SensorStateClass.MEASUREMENT
                or self.coordinator.is_device_reporting(self._device)
            )
        )

    @property
    @override
    def native_value(self) -> float:
        """Return the sensor value."""
        return self.entity_description.value_fn(
            self.coordinator.data.device_modules[self._device.sn][self._identifier]
        )
