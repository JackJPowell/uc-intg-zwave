"""Exercise the migrated runtime without contacting a Z-Wave server or remote."""

import asyncio
import importlib
from unittest.mock import AsyncMock

from zwave_client import ZWaveClient


def test_driver_import():
    """Import all driver integrations with the resolved Python 3.14 dependencies."""
    assert callable(importlib.import_module("driver").main)


def test_disconnected_client_has_no_devices():
    client = ZWaveClient("ws://localhost:3000")
    assert client.get_devices() == {}
    assert client.get_controller_info() == {}


def test_disconnect_closes_client_and_http_session():
    client = ZWaveClient("ws://localhost:3000")
    connection = AsyncMock()
    session = AsyncMock()
    client.client = connection
    client.session = session
    client.connected = True

    asyncio.run(client.disconnect())

    connection.disconnect.assert_awaited_once()
    session.close.assert_awaited_once()
    assert client.connected is False
