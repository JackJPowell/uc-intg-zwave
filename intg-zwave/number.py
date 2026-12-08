"""Explicitly selected, bounded Z-Wave Configuration parameters."""

import asyncio
import logging
from typing import Any

import ucapi
from ucapi import EntityTypes, number
from ucapi_framework import NumberEntity, create_entity_id

from const import ZWaveConfig
from values import ReportedValue, finite_number, number_spec

_LOG = logging.getLogger(__name__)


class ZWaveNumber(NumberEntity):
    """A numeric setting with exact addressing and live metadata validation."""

    def __init__(self, config: ZWaveConfig, report: ReportedValue, device):
        self.identity = report.identity
        self.device = device
        self._command_lock = asyncio.Lock()
        spec = number_spec(report)
        if spec is None:
            raise ValueError("Unsupported numeric parameter")
        self.spec = spec
        super().__init__(
            create_entity_id(EntityTypes.NUMBER, config.identifier, self.identity.key),
            report.display_name,
            features=[number.Features.VALUE],
            attributes={number.Attributes.STATE: number.States.UNKNOWN, number.Attributes.VALUE: None},
            options={
                number.Options.MIN: spec.minimum,
                number.Options.MAX: spec.maximum,
                number.Options.STEP: spec.step,
                number.Options.UNIT: spec.unit,
            },
            cmd_handler=self.cmd_handler,
        )
        self.subscribe_to_device(device)

    async def sync_state(self) -> None:
        report = self.device.values.get(self.identity)
        spec = number_spec(report) if report else None
        if spec != self.spec or not self.device.number_available(self.identity):
            self.update({number.Attributes.STATE: number.States.UNAVAILABLE, number.Attributes.VALUE: None})
            return
        value = report.value if spec.accepts(report.value) else None
        self.update(
            {
                number.Attributes.STATE: number.States.ON if value is not None else number.States.UNKNOWN,
                number.Attributes.VALUE: value,
            }
        )

    async def cmd_handler(self, _entity, cmd_id: str, params: dict[str, Any] | None, *_args) -> ucapi.StatusCodes:
        async with self._command_lock:
            if not self.device.number_available(self.identity):
                return ucapi.StatusCodes.SERVICE_UNAVAILABLE
            report = self.device.values.get(self.identity)
            spec = number_spec(report) if report else None
            if spec != self.spec:
                return ucapi.StatusCodes.SERVICE_UNAVAILABLE
            if params is not None and not isinstance(params, dict):
                return ucapi.StatusCodes.BAD_REQUEST
            params = params or {}
            # Transitions are not advertised; never silently discard them.
            if set(params) - ({"value"} if cmd_id == number.Commands.SET_VALUE else {"step"}):
                return ucapi.StatusCodes.BAD_REQUEST
            if cmd_id == number.Commands.SET_VALUE:
                value = params.get("value")
            elif cmd_id in (number.Commands.INCREMENT, number.Commands.DECREMENT):
                step = params.get("step", spec.step)
                if not spec.accepts(report.value) or not finite_number(step) or step <= 0:
                    return ucapi.StatusCodes.BAD_REQUEST
                direction = 1 if cmd_id == number.Commands.INCREMENT else -1
                # Round arithmetic noise, keeping the API's six-digit precision.
                value = max(spec.minimum, min(spec.maximum, round(report.value + direction * step, 6)))
            else:
                return ucapi.StatusCodes.BAD_REQUEST
            if not spec.accepts(value):
                return ucapi.StatusCodes.BAD_REQUEST
            try:
                if not await self.device.control_number(self.identity, value):
                    return ucapi.StatusCodes.SERVICE_UNAVAILABLE
            except Exception:
                _LOG.exception("Failed to write Configuration value %s", self.identity)
                return ucapi.StatusCodes.SERVICE_UNAVAILABLE
            # Wait for a real report, including for sleeping nodes with queued writes.
            return ucapi.StatusCodes.OK
