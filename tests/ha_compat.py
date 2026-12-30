"""Adapt the test plugin, which follows Home Assistant 2026.10, to 2026.12.

Loaded with `-p ha_compat` before the plugin. Delete it when the plugin catches up.
"""

import habluetooth.util

import homeassistant  # noqa: F401  before the plugin: it replaces httpx
from homeassistant.components import logger
from homeassistant.components.logger import helpers

logger._clear_logger_overwrites = helpers._clear_logger_overwrites
if not hasattr(habluetooth.util, "recover_adapter"):
    habluetooth.util.recover_adapter = None
