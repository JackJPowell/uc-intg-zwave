#!/usr/bin/env python3
"""
This module implements a Unfolded Circle integration driver for Z-Wave devices.

:copyright: (c) 2025 by Jack Powell.
:license: Mozilla Public License Version 2.0, see LICENSE for more details.
"""

import asyncio

from ucapi_framework import BaseConfigManager, BaseIntegrationDriver, get_config_path

from bridge import SmartHub
from const import ZWaveConfig
from cover import ZWaveCover
from light import ZWaveLight
from number import ZWaveNumber
from sensor import ZWaveSensor
from setup import ZWaveSetupFlow


async def main():
    """Start the Remote Two/3 integration driver."""
    BaseIntegrationDriver.configure_logging()

    driver = BaseIntegrationDriver(
        device_class=SmartHub,
        entity_classes=[
            lambda cfg, dev: [ZWaveLight(cfg, light, dev) for light in dev.lights],
            lambda cfg, dev: [ZWaveCover(cfg, cover, dev) for cover in dev.covers],
            lambda cfg, dev: [ZWaveSensor(cfg, report, dev) for report in dev.sensors],
            lambda cfg, dev: [ZWaveNumber(cfg, report, dev) for report in dev.numbers],
        ],
        require_connection_before_registry=True,
    )
    try:
        # Initialize configuration manager with device callbacks
        driver.config_manager = BaseConfigManager(
            get_config_path(driver.api.config_dir_path),
            driver.on_device_added,
            driver.on_device_removed,
            config_class=ZWaveConfig,
        )

        await driver.register_all_device_instances()
        setup_handler = ZWaveSetupFlow.create_handler(driver)
        await driver.api.init("driver.json", setup_handler)

        await driver.run()
    finally:
        await driver.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
