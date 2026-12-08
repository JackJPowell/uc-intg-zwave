"""Protocol-shaped value tests for discovery, reporting and exact numeric writes."""

import asyncio
import json
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
import ucapi
from ucapi import number, sensor
from ucapi.entities import Entities
from zwave_js_server.const import SetValueStatus
from zwave_js_server.event import Event
from zwave_js_server.model.value import SetValueResult, Value

from bridge import SmartHub
from const import ZWaveConfig, ZWaveLightInfo
from number import ZWaveNumber
from sensor import ZWaveSensor
from values import ReportedValue, ValueIdentity, number_spec, parse_number_selectors, sensor_spec
from zwave_client import ZWaveClient

NUMERIC = {"type": "number", "readable": True, "writeable": False}
CONFIG_META = {**NUMERIC, "writeable": True, "min": 0, "max": 60, "label": "Motion timeout", "unit": "s"}


def report(cc=128, prop="level", key=None, endpoint=0, value=75, metadata=None):
    return ReportedValue(ValueIdentity(2, endpoint, cc, prop, key), "Office", dict(metadata or NUMERIC), value)


@pytest.fixture
def network():
    node = SimpleNamespace(node_id=2, name="Office", status=4, values={}, async_set_value=AsyncMock())
    node.async_set_value.return_value = SetValueResult({"status": SetValueStatus.SUCCESS})
    client = ZWaveClient("ws://example.invalid:3000")
    driver = SimpleNamespace(controller=SimpleNamespace(nodes={2: node}))
    client.client = SimpleNamespace(driver=driver)
    client.connected = True

    def add(item):
        identity = item.identity
        value = Value(
            node,
            {
                "commandClass": identity.command_class,
                "commandClassName": "Display label",
                "endpoint": identity.endpoint,
                "property": identity.property,
                "propertyName": str(identity.property),
                "propertyKey": identity.property_key,
                "metadata": item.metadata,
                "value": item.value,
                "ccVersion": 1,
            },
        )
        node.values[value.value_id] = value
        return value

    def receive(event):
        if event.type in ("value updated", "value added", "metadata updated", "value removed"):
            identity = ValueIdentity.from_event(2, event.data["args"])
            for value in list(node.values.values()):
                if ValueIdentity.from_value(2, value) == identity:
                    if event.type == "value removed":
                        del node.values[value.value_id]
                    else:
                        value.update(event.data["args"])
        return "processed"

    driver.receive_event = receive
    client._setup_event_monitoring()
    return SimpleNamespace(node=node, client=client, driver=driver, add=add)


@pytest.fixture
def hub(network):
    loop = asyncio.new_event_loop()
    config = ZWaveConfig("home", "ws://example.invalid:3000", "Home", "Controller")
    device = SmartHub(config, loop=loop)
    device._client = network.client
    device._is_connected = True
    device.push_update = Mock()
    device._setup_event_handlers()
    yield device
    loop.close()


def configure(entity):
    """Attach the real entity store so framework state publication is exercised."""
    loop = asyncio.new_event_loop()
    store = Entities("configured", loop)
    store.add(entity)
    entity._api = SimpleNamespace(configured_entities=store)
    loop.close()
    return entity


def update(network, value, new_value, event_type="value updated"):
    args = {key: val for key, val in value.data.items() if key not in ("value", "metadata")}
    args["newValue"] = new_value
    return network.driver.receive_event(Event(event_type, {"nodeId": 2, "args": args}))


def test_identity_preserves_every_dimension_and_raw_types():
    identity = ValueIdentity(2, 0, 50, "value", 0)
    variants = [
        identity,
        replace(identity, node_id=3),
        replace(identity, endpoint=1),
        replace(identity, command_class=49),
        replace(identity, property="other"),
        replace(identity, property_key=1),
        replace(identity, property_key="0"),
        replace(identity, property_key=None),
    ]
    assert len({item.key for item in variants}) == len(variants)
    assert ValueIdentity.from_event(2, {"commandClass": 50, "property": "value", "propertyKey": 0}) == identity


@pytest.mark.parametrize(
    "item,kind,unit",
    [
        (report(), sensor.DeviceClasses.BATTERY, "%"),
        (report(49, "Air temperature", metadata={**NUMERIC, "unit": "°C"}), sensor.DeviceClasses.TEMPERATURE, "°C"),
        (report(49, "Air temperature", metadata={**NUMERIC, "unit": "°F"}), sensor.DeviceClasses.TEMPERATURE, "°F"),
        (report(49, "Humidity", metadata={**NUMERIC, "unit": "%"}), sensor.DeviceClasses.HUMIDITY, "%"),
        (report(49, "Power", metadata={**NUMERIC, "unit": "W"}), sensor.DeviceClasses.POWER, "W"),
        (
            report(50, "value", key=0, metadata={**NUMERIC, "ccSpecific": {"meterType": 1}, "unit": "kWh"}),
            sensor.DeviceClasses.ENERGY,
            "kWh",
        ),
        (
            report(50, "value", key=1, metadata={**NUMERIC, "ccSpecific": {"meterType": 1}, "unit": "W"}),
            sensor.DeviceClasses.POWER,
            "W",
        ),
        (
            report(50, "value", key=2, metadata={**NUMERIC, "ccSpecific": {"meterType": 1}, "unit": "Wh"}),
            sensor.DeviceClasses.ENERGY,
            "Wh",
        ),
        (
            report(48, "Door/Window", metadata={"type": "boolean", "readable": True}),
            sensor.DeviceClasses.BINARY,
            "opening",
        ),
        (report(48, "Motion", metadata={"type": "boolean", "readable": True}), sensor.DeviceClasses.BINARY, "motion"),
    ],
)
def test_sensor_capabilities(item, kind, unit):
    spec = sensor_spec(item)
    assert spec.device_class == kind
    assert spec.unit == unit


@pytest.mark.parametrize(
    "item",
    [
        report(128, "isLow"),
        report(50, "value", metadata={**NUMERIC, "unit": "m³", "ccSpecific": {"meterType": 2}}),
        report(50, "previousValue", metadata={**NUMERIC, "unit": "W", "ccSpecific": {"meterType": 1}}),
        report(49, "Illuminance", metadata={**NUMERIC, "unit": "lux"}),
        report(48, "Smoke", metadata={"readable": True, "type": "boolean"}),
        report(113, "Home Security", "Cover status"),
        report(metadata={**NUMERIC, "readable": False}),
        report(metadata={**NUMERIC, "stateful": False}),
    ],
)
def test_unknown_or_unrelated_reports_are_not_mapped(item):
    assert sensor_spec(item) is None


@pytest.mark.parametrize(
    "prop,key,raw,expected",
    [
        ("Access Control", "Door state", 22, "on"),
        ("Access Control", "Door state", 23, "off"),
        ("Access Control", "Door state", 0, None),
        ("Access Control", "Door state", 99, None),
        ("Home Security", "Motion sensor status", 7, "on"),
        ("Home Security", "Motion sensor status", 8, "on"),
        ("Home Security", "Motion sensor status", 0, "off"),
        ("Home Security", "Motion sensor status", True, None),
    ],
)
def test_notification_states(prop, key, raw, expected):
    assert sensor_spec(report(113, prop, key)).convert(raw) == expected


@pytest.mark.parametrize("value", [None, "unknown", True, float("nan"), float("inf"), 255, -1])
def test_invalid_battery_measurements_become_unknown(value):
    assert sensor_spec(report()).convert(value) is None


def test_binary_reports_use_on_off_and_unknown():
    spec = sensor_spec(report(48, "Motion", metadata={"readable": True, "type": "boolean"}))
    assert spec.convert(True) == "on"
    assert spec.convert(False) == "off"
    assert spec.convert(None) is None
    assert spec.convert(255) is None


@pytest.mark.parametrize(
    "metadata",
    [
        {"min": None},
        {"max": None},
        {"min": 61},
        {"step": 0},
        {"step": -1},
        {"step": float("nan")},
        {"max": float("inf")},
        {"states": {"0": "Off", "1": "On"}},
        {"writeable": False},
        {"readable": False},
        {"secret": True},
        {"requiresReInclusion": True},
        {"type": "boolean"},
        {"stateful": False},
        {"allowed": [{"value": 0}, {"value": 10}]},
        {"allowed": [{"from": 1, "to": 9}, {"from": 15, "to": 20}]},
        {"min": 0.5},
        {"step": True},
    ],
)
def test_numbers_require_safe_continuous_metadata(metadata):
    assert number_spec(report(112, 1, metadata={**CONFIG_META, **metadata})) is None


def test_decimal_steps_and_allowed_range():
    spec = number_spec(report(112, 1, metadata={**CONFIG_META, "allowed": [{"from": 0, "to": 1, "step": 0.1}]}))
    assert spec.accepts(0.3)
    assert not spec.accepts(0.35)
    assert not spec.accepts(True)
    assert not spec.accepts(float("nan"))
    assert not spec.accepts(10**1000)


@pytest.mark.parametrize(
    "text",
    [
        "{}",
        "[{}]",
        "[null]",
        '[{"node_id":2,"property":"targetValue"}]',
        '[{"node_id":2,"property":1,"command_class":38}]',
        '[{"node_id":true,"property":1}]',
        '[{"node_id":2,"property":1,"typo":5}]',
    ],
)
def test_invalid_selectors_are_rejected(text):
    with pytest.raises(ValueError):
        parse_number_selectors(text)


def test_default_configuration_remains_compatible():
    config = ZWaveConfig("home", "ws://example.invalid", "Home", "Controller")
    assert config.number_values == []
    assert parse_number_selectors(" ") == []
    assert parse_number_selectors('[{"node_id":2,"property":1}]') == [{"node_id": 2, "property": 1}]


def test_discovery_opt_in_and_no_duplicate_controls(network, hub):
    parameter = network.add(report(112, 1, metadata=CONFIG_META))
    network.add(report(38, "targetValue", metadata=CONFIG_META))
    network.add(report(128, "level"))
    hub._refresh_values()
    assert len(hub.sensors) == 1
    assert hub.numbers == []
    identity = ValueIdentity.from_value(2, parameter)
    hub._number_ids.add(identity)
    hub._refresh_values()
    assert [v.identity for v in hub.numbers] == [identity]
    assert number_spec(report(38, "targetValue", metadata=CONFIG_META)) is None


def test_sensor_events_never_change_brightness(network, hub):
    battery = network.add(report())
    meter = network.add(report(50, "value", metadata={**NUMERIC, "unit": "W", "ccSpecific": {"meterType": 1}}))
    hub._lights = [ZWaveLightInfo("2", 2, 80, 80, "dimmer", "Office", "Dimmer")]
    hub._refresh_values()
    entity = configure(ZWaveSensor(hub.device_config, hub.sensors[0], hub))
    assert update(network, battery, 40) == "processed"
    update(network, meter, 800)
    asyncio.run(entity.sync_state())
    assert entity.attributes[sensor.Attributes.VALUE] == 40
    assert hub.lights[0].brightness == 80
    assert hub.values[ValueIdentity.from_value(2, meter)].value == 800
    hub.push_update.assert_called()


def test_endpoint_and_scale_updates_stay_independent(network, hub):
    values = [
        network.add(
            report(
                50,
                "value",
                key=key,
                endpoint=ep,
                value=10,
                metadata={**NUMERIC, "unit": "W", "ccSpecific": {"meterType": 1}},
            )
        )
        for ep, key in [(0, 0), (1, 0), (0, 1)]
    ]
    hub._refresh_values()
    entities = [ZWaveSensor(hub.device_config, report, hub) for report in hub.sensors]
    assert len({entity.id for entity in entities}) == 3
    update(network, values[1], 35)
    assert [hub.values[ValueIdentity.from_value(2, v)].value for v in values] == [10, 35, 10]


def test_dead_asleep_removed_and_unknown_reports(network, hub):
    value = network.add(report())
    hub._refresh_values()
    entity = configure(ZWaveSensor(hub.device_config, hub.sensors[0], hub))
    hub._on_node_status_changed({"node_id": 2, "status": "dead"})
    asyncio.run(entity.sync_state())
    assert entity.state == sensor.States.UNAVAILABLE
    hub._on_node_status_changed({"node_id": 2, "status": "asleep"})
    asyncio.run(entity.sync_state())
    assert entity.value == 75
    assert entity.state == sensor.States.ON
    update(network, value, None)
    asyncio.run(entity.sync_state())
    assert entity.state == sensor.States.UNKNOWN
    update(network, value, None, "value removed")
    asyncio.run(entity.sync_state())
    assert entity.state == sensor.States.UNAVAILABLE


def test_new_values_register_dynamically_once(network, hub):
    hub._driver = Mock()
    value = network.add(report())
    update(network, value, 25, "value added")
    update(network, value, 30)
    assert hub.driver.add_entity.call_count == 1
    assert isinstance(hub.driver.add_entity.call_args.args[0], ZWaveSensor)


def test_multilevel_sensor_is_not_a_light(network, hub):
    network.add(report(49, "Air temperature", metadata={**NUMERIC, "unit": "°C"}))
    network.node.device_class = SimpleNamespace(
        generic=SimpleNamespace(label="Multilevel Sensor"), specific=SimpleNamespace(label="Routing Sensor")
    )
    assert asyncio.run(hub.get_lights()) == []


def test_number_write_uses_exact_endpoint_property_and_key(network, hub):
    other = network.add(report(112, 1, endpoint=0, metadata=CONFIG_META))
    target = network.add(report(112, 1, key=0, endpoint=1, value=10, metadata=CONFIG_META))
    identity = ValueIdentity.from_value(2, target)
    hub._number_ids.add(identity)
    hub._refresh_values()
    entity = configure(ZWaveNumber(hub.device_config, hub.numbers[0], hub))
    assert asyncio.run(entity.cmd_handler(entity, number.Commands.SET_VALUE, {"value": 15})) == ucapi.StatusCodes.OK
    network.node.async_set_value.assert_awaited_once_with(target, 15, wait_for_result=True)
    assert other.value == 75
    assert target.value == 10  # No optimistic state on sleeping/queued devices.
    update(network, target, 15)
    asyncio.run(entity.sync_state())
    assert entity.value == 15


@pytest.mark.parametrize(
    "params",
    [
        {"value": -1},
        {"value": 61},
        {"value": 0.5},
        {"value": True},
        {"value": float("nan")},
        {"value": "5"},
        {},
        {"value": 5, "duration": 100},
    ],
)
def test_invalid_number_commands_never_write(network, hub, params):
    target = network.add(report(112, 1, value=10, metadata=CONFIG_META))
    hub._number_ids.add(ValueIdentity.from_value(2, target))
    hub._refresh_values()
    entity = configure(ZWaveNumber(hub.device_config, hub.numbers[0], hub))
    assert asyncio.run(entity.cmd_handler(entity, "set_value", params)) == ucapi.StatusCodes.BAD_REQUEST
    network.node.async_set_value.assert_not_awaited()


@pytest.mark.parametrize("command,params,expected", [("increment", None, 60), ("decrement", {"step": 3}, 57)])
def test_number_increment_decrement_clamp(network, hub, command, params, expected):
    target = network.add(report(112, 1, value=60, metadata=CONFIG_META))
    hub._number_ids.add(ValueIdentity.from_value(2, target))
    hub._refresh_values()
    entity = configure(ZWaveNumber(hub.device_config, hub.numbers[0], hub))
    assert asyncio.run(entity.cmd_handler(entity, command, params)) == ucapi.StatusCodes.OK
    network.node.async_set_value.assert_awaited_once_with(target, expected, wait_for_result=True)


def test_changed_metadata_and_revoked_allowlist_block_writes(network, hub):
    target = network.add(report(112, 1, value=10, metadata=CONFIG_META))
    identity = ValueIdentity.from_value(2, target)
    hub._number_ids.add(identity)
    hub._refresh_values()
    entity = configure(ZWaveNumber(hub.device_config, hub.numbers[0], hub))
    target.metadata.data["writeable"] = False
    # Even if the hub cache is stale, the final write gate reads live metadata.
    assert asyncio.run(entity.cmd_handler(entity, "set_value", {"value": 15})) == ucapi.StatusCodes.SERVICE_UNAVAILABLE
    network.node.async_set_value.assert_not_awaited()
    target.metadata.data["writeable"] = True
    hub._number_ids.clear()
    assert asyncio.run(entity.cmd_handler(entity, "set_value", {"value": 15})) == ucapi.StatusCodes.SERVICE_UNAVAILABLE


@pytest.mark.parametrize("failure", ["result", "exception"])
def test_failed_writes_do_not_report_success(network, hub, failure):
    target = network.add(report(112, 1, value=10, metadata=CONFIG_META))
    hub._number_ids.add(ValueIdentity.from_value(2, target))
    hub._refresh_values()
    entity = configure(ZWaveNumber(hub.device_config, hub.numbers[0], hub))
    if failure == "result":
        network.node.async_set_value.return_value = SetValueResult({"status": SetValueStatus.FAIL})
    else:
        network.node.async_set_value.side_effect = ConnectionError("offline")
    assert asyncio.run(entity.cmd_handler(entity, "set_value", {"value": 15})) == ucapi.StatusCodes.SERVICE_UNAVAILABLE
    assert target.value == 10


def test_setup_rejects_invalid_allowlist_before_connecting():
    from setup import ZWaveSetupFlow

    result = asyncio.run(
        ZWaveSetupFlow.query_device(None, {"address": "ws://example.invalid", "number_values": json.dumps({})})
    )
    assert isinstance(result, ucapi.SetupError)


def test_removed_sensor_reappears_without_duplicate_subscription(network, hub):
    hub._driver = Mock()
    value = network.add(report())
    update(network, value, 25, "value added")
    entity = configure(hub.driver.add_entity.call_args.args[0])
    update(network, value, None, "value removed")
    replacement = network.add(report(value=45))
    update(network, replacement, 50, "value added")
    asyncio.run(entity.sync_state())
    assert hub.driver.add_entity.call_count == 1
    assert entity.value == 50


def test_temperature_unit_changes_preserve_static_native_unit(network, hub):
    value = network.add(report(49, "Air temperature", value=20, metadata={**NUMERIC, "unit": "°C"}))
    hub._refresh_values()
    entity = configure(ZWaveSensor(hub.device_config, hub.sensors[0], hub))
    assert entity.options[sensor.Options.NATIVE_UNIT] == "°C"
    value.metadata.data["unit"] = "°F"
    update(network, value, 77)
    asyncio.run(entity.sync_state())
    assert entity.value == pytest.approx(25)
    assert entity.unit == "°C"


def test_existing_light_reports_still_update(network, hub):
    value = network.add(report(38, "currentValue", value=50))
    hub._lights = [ZWaveLightInfo("2", 2, 80, 80, "dimmer", "Office", "Dimmer")]
    update(network, value, 100)
    assert hub.lights[0].brightness == 255


def test_configuration_diagnostics_preserve_exact_selector(network):
    value = network.add(report(112, 1, endpoint=2, key=0, metadata=CONFIG_META))
    diagnostics = asyncio.run(network.client.get_device_properties(2))
    entry = diagnostics[ValueIdentity.from_value(2, value).key]
    assert entry["endpoint"] == 2
    assert entry["property_key"] == 0
    assert entry["metadata"]["max"] == 60


@pytest.mark.parametrize("allowed", [[], [{"from": 0, "to": 100}], [{"from": -1, "to": 5}], "bad"])
def test_allowed_values_cannot_expand_declared_bounds(allowed):
    assert number_spec(report(112, 1, metadata={**CONFIG_META, "allowed": allowed})) is None


def test_live_metadata_change_is_published_and_disables_numeric_commands(network, hub):
    value = network.add(report(112, 1, value=10, metadata=CONFIG_META))
    hub._number_ids.add(ValueIdentity.from_value(2, value))
    hub._refresh_values()
    entity = configure(ZWaveNumber(hub.device_config, hub.numbers[0], hub))
    args = {**value.data, "metadata": {**CONFIG_META, "max": 30}}
    network.driver.receive_event(Event("metadata updated", {"nodeId": 2, "args": args}))
    asyncio.run(entity.sync_state())
    assert entity.state == number.States.UNAVAILABLE
    assert entity.value is None
    assert asyncio.run(entity.cmd_handler(entity, "set_value", {"value": 15})) == ucapi.StatusCodes.SERVICE_UNAVAILABLE
    network.node.async_set_value.assert_not_awaited()


def test_basic_only_light_discovery_is_preserved(network, hub):
    network.add(report(32, "currentValue", value=50))
    network.node.device_class = SimpleNamespace(
        generic=SimpleNamespace(label="Binary Switch"), specific=SimpleNamespace(label="Power Switch")
    )
    assert len(asyncio.run(hub.get_lights())) == 1


def test_hub_reconnect_refreshes_measurements(network, hub):
    value = network.add(report(value=90))
    network.client.connect = AsyncMock(return_value=True)
    asyncio.run(hub.connect_client())
    entity = configure(ZWaveSensor(hub.device_config, hub.sensors[0], hub))
    value.update({"newValue": 20})
    asyncio.run(hub.connect_client())
    asyncio.run(entity.sync_state())
    assert entity.value == 20
