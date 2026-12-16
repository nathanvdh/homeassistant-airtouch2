"""The airtouch2 integration."""

from __future__ import annotations

from airtouch2.at2 import At2Client
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .const import DOMAIN
from .helpers import async_wait_for_units

PLATFORMS: list[Platform] = [Platform.CLIMATE, Platform.FAN]

# Unique ID prefixes used before entities were scoped to their config entry.
LEGACY_UNIQUE_ID_PREFIXES = {"airtouch2_group_": "group", "at2_ac_": "ac"}


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up airtouch2 from a config entry."""

    hass.data.setdefault(DOMAIN, {})
    client = At2Client(entry.data[CONF_HOST])
    if not await client.connect():
        await client.stop()
        raise ConfigEntryNotReady(
            f"Airtouch2 client failed to connect to {entry.data[CONF_HOST]}"
        )
    client.run()
    if not await async_wait_for_units(client):
        await client.stop()
        raise ConfigEntryNotReady("No AC units or zones were found")
    hass.data[DOMAIN][entry.entry_id] = client
    await _async_migrate_unique_ids(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _async_remove_legacy_devices(hass, entry)

    # Reload entry when its updated.
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        client: At2Client = hass.data[DOMAIN][entry.entry_id]
        await client.stop()
        hass.data[DOMAIN].pop(entry.entry_id)

    return unload_ok


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the config entry when it changed."""
    await hass.config_entries.async_reload(entry.entry_id)


async def _async_migrate_unique_ids(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Move entities from the old global unique IDs to per-entry unique IDs.

    Entities keep their entity IDs, history and customisations.
    """

    @callback
    def _migrate(entity_entry: er.RegistryEntry) -> dict[str, str] | None:
        for prefix, kind in LEGACY_UNIQUE_ID_PREFIXES.items():
            if entity_entry.unique_id.startswith(prefix):
                number = entity_entry.unique_id.removeprefix(prefix)
                return {"new_unique_id": f"{entry.entry_id}_{kind}_{number}"}
        return None

    await er.async_migrate_entries(hass, entry.entry_id, _migrate)


@callback
def _async_remove_legacy_devices(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove the old one-device-per-entity devices once they are empty.

    Entities now belong to a single device per controller.
    """
    device_registry = dr.async_get(hass)
    entity_registry = er.async_get(hass)
    for device in dr.async_entries_for_config_entry(device_registry, entry.entry_id):
        if not any(
            identifier[0] == DOMAIN
            and identifier[1].startswith(tuple(LEGACY_UNIQUE_ID_PREFIXES))
            for identifier in device.identifiers
        ):
            continue
        if er.async_entries_for_device(
            entity_registry, device.id, include_disabled_entities=True
        ):
            continue
        device_registry.async_remove_device(device.id)
