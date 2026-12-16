"""Helpers for the airtouch2 integration."""

from __future__ import annotations

import asyncio

from airtouch2.at2 import At2Client
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo

from .const import DOMAIN

DISCOVERY_TIMEOUT = 10


async def async_wait_for_units(
    client: At2Client, timeout: float = DISCOVERY_TIMEOUT
) -> bool:
    """Wait until the controller reports at least one AC or zone group.

    Some AirTouch 2 systems control zones only, with no AC gateway connected,
    so zone groups alone are enough for a usable system.
    Return True if anything was found.
    """
    found = asyncio.Event()
    unsub_ac = client.add_new_ac_callback(found.set)
    unsub_group = client.add_new_group_callback(found.set)
    try:
        if not (client.aircons_by_id or client.groups_by_id):
            try:
                await asyncio.wait_for(found.wait(), timeout)
            except TimeoutError:
                pass
    finally:
        unsub_ac()
        unsub_group()
    return bool(client.aircons_by_id or client.groups_by_id)


def controller_device_info(entry: ConfigEntry) -> DeviceInfo:
    """Return the device that all entities of one controller belong to."""
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer="Polyaire",
        model="AirTouch 2",
    )
