"""Read-only Z-Wave measurements and binary reports."""

from typing import Any

from ucapi import EntityTypes, sensor
from ucapi_framework import SensorEntity, create_entity_id

from const import ZWaveConfig
from values import ReportedValue, sensor_spec


class ZWaveSensor(SensorEntity):
    """A single value, independent of a node's other measurements or controls."""

    def __init__(self, config: ZWaveConfig, report: ReportedValue, device):
        self.identity = report.identity
        self.device = device
        spec = sensor_spec(report)
        if spec is None:
            raise ValueError("Unsupported sensor value")
        self.spec = spec
        options = {sensor.Options.DECIMALS: 2}
        if spec.device_class == sensor.DeviceClasses.TEMPERATURE:
            options[sensor.Options.NATIVE_UNIT] = spec.unit
        super().__init__(
            create_entity_id(EntityTypes.SENSOR, config.identifier, self.identity.key),
            report.display_name,
            features=[],
            attributes={sensor.Attributes.STATE: sensor.States.UNKNOWN},
            device_class=spec.device_class,
            options=options,
        )
        self.subscribe_to_device(device)

    async def sync_state(self) -> None:
        report = self.device.values.get(self.identity)
        spec = sensor_spec(report) if report else None
        if (
            spec is None
            or spec.device_class != self.spec.device_class
            or not self.device.value_available(self.identity)
        ):
            self.update({sensor.Attributes.STATE: sensor.States.UNAVAILABLE})
            return
        value = spec.convert(report.value)
        unit = spec.unit
        if spec.device_class == sensor.DeviceClasses.TEMPERATURE and spec.unit != self.spec.unit:
            # native_unit is part of the static definition; preserve it if the node switches scales.
            if isinstance(value, (int, float)):
                value = (value - 32) * 5 / 9 if spec.unit == "°F" else value * 9 / 5 + 32
            unit = self.spec.unit
        attributes: dict[str, Any] = {
            sensor.Attributes.STATE: sensor.States.ON if value is not None else sensor.States.UNKNOWN,
            sensor.Attributes.UNIT: unit,
        }
        if value is not None:
            attributes[sensor.Attributes.VALUE] = value
        self.update(attributes)
