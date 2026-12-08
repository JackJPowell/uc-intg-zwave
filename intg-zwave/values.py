"""Stable Z-Wave value identities and conservative capability mappings."""

import json
import math
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, TypeGuard

from ucapi import sensor


@dataclass(frozen=True)
class ValueIdentity:
    """Use raw IDs, never translated display labels, for matching and writes."""

    node_id: int
    endpoint: int
    command_class: int
    property: int | str
    property_key: int | str | None = None

    def __post_init__(self):
        if type(self.node_id) is not int or self.node_id <= 0:
            raise ValueError("node_id must be a positive integer")
        if type(self.endpoint) is not int or self.endpoint < 0:
            raise ValueError("endpoint must be a nonnegative integer")
        if type(self.command_class) is not int or self.command_class < 0:
            raise ValueError("command_class must be an integer")
        if type(self.property) not in (int, str) or type(self.property_key) not in (int, str, type(None)):
            raise ValueError("property and property_key must be raw integer/string IDs")

    @property
    def key(self) -> str:
        """An injective encoding, including the types of property and key."""
        return (
            json.dumps(
                [self.node_id, self.endpoint, self.command_class, self.property, self.property_key],
                separators=(",", ":"),
            )
            .encode()
            .hex()
        )

    @classmethod
    def from_value(cls, node_id: int, value: Any):
        return cls(node_id, value.endpoint or 0, value.command_class, value.property_, value.property_key)

    @classmethod
    def from_event(cls, node_id: int, args: dict):
        return cls(node_id, args.get("endpoint", 0), args["commandClass"], args["property"], args.get("propertyKey"))

    @classmethod
    def from_selector(cls, selector: dict):
        if not isinstance(selector, dict) or set(selector) - {
            "node_id",
            "endpoint",
            "command_class",
            "property",
            "property_key",
        }:
            raise ValueError("Invalid number selector")
        try:
            identity = cls(**{"endpoint": 0, "command_class": 112, **selector})
        except TypeError as ex:
            raise ValueError("A number selector requires node_id and property") from ex
        if identity.command_class != 112 or type(identity.property) is not int:
            raise ValueError("Only explicit Configuration parameter numbers are supported")
        return identity


def parse_number_selectors(text: str) -> list[dict]:
    if not isinstance(text, str):
        raise ValueError("Number parameters must be JSON text")
    selectors = json.loads(text.strip() or "[]")
    if not isinstance(selectors, list):
        raise ValueError("Number parameters must be a JSON array")
    for selector in selectors:
        ValueIdentity.from_selector(selector)
    return selectors


def finite_number(value: Any) -> TypeGuard[int | float]:
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


@dataclass
class ReportedValue:
    identity: ValueIdentity
    name: str
    metadata: dict[str, Any]
    value: Any

    @property
    def label(self) -> str:
        return str(self.metadata.get("label") or self.identity.property)

    @property
    def display_name(self) -> str:
        return f"{self.name} / {self.label}"


@dataclass(frozen=True)
class SensorSpec:
    device_class: sensor.DeviceClasses
    unit: str
    # Only known Notification states are mapped. Others become UNKNOWN.
    binary_states: tuple[tuple[int, str], ...] = ()

    def convert(self, value: Any) -> int | float | str | None:
        if self.device_class == sensor.DeviceClasses.BINARY:
            if self.binary_states:
                return dict(self.binary_states).get(value) if type(value) is int else None
            return ("on" if value else "off") if type(value) is bool else None
        if not finite_number(value):
            return None
        if self.device_class in (sensor.DeviceClasses.BATTERY, sensor.DeviceClasses.HUMIDITY) and not 0 <= value <= 100:
            return None
        return value


def sensor_spec(report: ReportedValue) -> SensorSpec | None:
    identity, meta = report.identity, report.metadata
    if meta.get("readable") is not True or meta.get("stateful") is False:
        return None
    cc = meta.get("ccSpecific", {})
    unit = meta.get("unit", "")
    if identity.command_class == 128 and identity.property == "level":
        return SensorSpec(sensor.DeviceClasses.BATTERY, "%")
    if identity.command_class == 49:
        sensor_type = cc.get("sensorType", identity.property)
        if sensor_type in (1, "Air temperature") and unit in ("°C", "°F"):
            return SensorSpec(sensor.DeviceClasses.TEMPERATURE, unit)
        if sensor_type in (5, "Humidity") and unit == "%":
            return SensorSpec(sensor.DeviceClasses.HUMIDITY, unit)
        if sensor_type in (4, "Power") and unit in ("W", "kW"):
            return SensorSpec(sensor.DeviceClasses.POWER, unit)
    if identity.command_class == 50 and cc.get("meterType") == 1 and identity.property == "value":
        if unit in ("W", "kW"):
            return SensorSpec(sensor.DeviceClasses.POWER, unit)
        if unit in ("Wh", "kWh"):
            return SensorSpec(sensor.DeviceClasses.ENERGY, unit)
    if identity.command_class == 48 and meta.get("type") == "boolean":
        sensor_type = cc.get("sensorType", identity.property)
        if sensor_type in (10, "Door/Window"):
            return SensorSpec(sensor.DeviceClasses.BINARY, "opening")
        if sensor_type in (12, "Motion"):
            return SensorSpec(sensor.DeviceClasses.BINARY, "motion")
    if identity.command_class == 113:
        if identity.property == "Access Control" and identity.property_key == "Door state":
            return SensorSpec(sensor.DeviceClasses.BINARY, "opening", ((22, "on"), (23, "off")))
        if identity.property == "Home Security" and identity.property_key == "Motion sensor status":
            return SensorSpec(sensor.DeviceClasses.BINARY, "motion", ((0, "off"), (7, "on"), (8, "on")))
    return None


@dataclass(frozen=True)
class NumberSpec:
    minimum: int | float
    maximum: int | float
    step: int | float
    unit: str

    def accepts(self, value: Any) -> bool:
        if not finite_number(value) or not self.minimum <= value <= self.maximum:
            return False
        # Decimal arithmetic avoids rejecting steps such as 0.1 through float error.
        return (Decimal(str(value)) - Decimal(str(self.minimum))) % Decimal(str(self.step)) == 0


def number_spec(report: ReportedValue) -> NumberSpec | None:
    """Only continuous, bounded Configuration values are numeric controls."""
    meta = report.metadata
    if report.identity.command_class != 112 or type(report.identity.property) is not int:
        return None
    if meta.get("type") != "number" or meta.get("readable") is not True or meta.get("writeable") is not True:
        return None
    if meta.get("states") or meta.get("secret") or meta.get("requiresReInclusion") or meta.get("stateful") is False:
        return None
    low, high = meta.get("min"), meta.get("max")
    # Configuration CC numeric parameters are integers unless an explicit range/step is supplied.
    step = meta.get("step", 1)
    if "allowed" in meta:
        allowed = meta["allowed"]
        if (
            not isinstance(allowed, list)
            or len(allowed) != 1
            or not isinstance(allowed[0], dict)
            or set(allowed[0]) - {"from", "to", "step"}
        ):
            return None
        low, high = allowed[0].get("from"), allowed[0].get("to")
        if not finite_number(low) or not finite_number(high):
            return None
        if finite_number(meta.get("min")) and low < meta["min"]:
            return None
        if finite_number(meta.get("max")) and high > meta["max"]:
            return None
        step = allowed[0].get("step", 1)
    if not finite_number(low) or not finite_number(high) or not finite_number(step):
        return None
    if low >= high or step < 0.000001 or step > high - low:
        return None
    if "step" not in meta and not meta.get("allowed") and (int(low) != low or int(high) != high):
        return None
    return NumberSpec(low, high, step, str(meta.get("unit") or ""))
