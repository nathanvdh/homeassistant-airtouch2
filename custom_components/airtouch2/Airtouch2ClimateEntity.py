import logging
from typing import final

from airtouch2.at2 import ACMode, At2Aircon
from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, PRECISION_WHOLE, UnitOfTemperature
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity import DeviceInfo

from .helpers import controller_device_info
from .conversions import (
    AT2_TO_HA_FAN_SPEED,
    AT2_TO_HA_MODE,
    HA_FAN_SPEED_TO_AT2,
    HA_MODE_TO_AT2,
)

_LOGGER = logging.getLogger(__name__)


@final
class Airtouch2ClimateEntity(ClimateEntity):
    """Representation of an AirTouch 2 AC."""

    #
    # Entity attributes:
    #
    _attr_should_poll: bool = False
    _attr_has_entity_name: bool = True

    #
    # ClimateEntity attributes:
    #
    _attr_precision: float = PRECISION_WHOLE
    _attr_target_temperature_step: float = 1.0
    _attr_native_temperature_unit: str = UnitOfTemperature.CELSIUS

    def __init__(self, airtouch2_aircon: At2Aircon, entry: ConfigEntry) -> None:
        """Initialize the climate device."""
        _LOGGER.debug(f"Initializing climate device '{airtouch2_aircon.info.name}'")
        self._ac = airtouch2_aircon
        self._entry = entry
        self._entry_id = entry.entry_id

    #
    # Entity overrides:
    #

    @property
    def unique_id(self) -> str:
        """Return unique ID for this device."""
        return f"{self._entry_id}_ac_{self._ac.info.number}"

    @property
    def name(self):
        """Return the name of the entity."""
        return f"AC {self._ac.info.name}"

    @property
    def device_info(self) -> DeviceInfo:
        """Return device info for this device."""
        return controller_device_info(self._entry)

    async def async_added_to_hass(self) -> None:
        """Call when entity is added."""
        # Add callback for when aircon receives new data.
        # Removes callback on remove.
        self.async_on_remove(self._ac.add_callback(self.async_write_ha_state))

    #
    # ClimateEntity overrides:
    #

    @property
    def hvac_mode(self) -> str:
        """Return hvac operation ie. heat, cool mode."""
        if not self._ac.info.active:
            return HVACMode.OFF

        return AT2_TO_HA_MODE[self._ac.info.mode]

    @property
    def hvac_modes(self) -> list[HVACMode]:
        """Return the list of available hvac operation modes."""
        return list(AT2_TO_HA_MODE.values()) + [HVACMode.OFF]

    @property
    def native_current_temperature(self) -> float:
        """Return the current temperature."""
        return self._ac.info.measured_temp

    @property
    def native_target_temperature(self) -> float:
        """Return the temperature we try to reach."""
        return self._ac.info.set_temp

    @property
    def fan_mode(self) -> str:
        """Return fan mode of this AC."""
        return AT2_TO_HA_FAN_SPEED[self._ac.info.fan_speed]

    @property
    def fan_modes(self) -> list[str]:
        """Return the list of available fan modes."""
        return [AT2_TO_HA_FAN_SPEED[s] for s in self._ac.info.supported_fan_speeds]

    async def async_set_temperature(self, **kwargs) -> None:
        """Set new target temperature."""
        temp = int(kwargs.get(ATTR_TEMPERATURE, 0))
        await self._ac.set_set_temp(temp)

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        """Set new target fan mode."""
        await self._ac.set_fan_speed(HA_FAN_SPEED_TO_AT2[fan_mode])

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Set new target hvac mode."""
        if hvac_mode == HVACMode.OFF:
            if self._ac.info.active:
                await self.async_turn_off()
        else:
            if not self._ac.info.active:
                await self.async_turn_on()
            await self._ac.set_mode(HA_MODE_TO_AT2[hvac_mode])

    async def async_turn_on(self):
        """Turn on."""
        await self._ac.turn_on()

    async def async_turn_off(self):
        """Turn off."""
        await self._ac.turn_off()

    @property
    def supported_features(self) -> ClimateEntityFeature:
        """Return the list of supported features."""
        mode: ACMode = self._ac.info.mode

        # Dry mode supports no features
        if mode == ACMode.DRY:
            # only because there's no ClimateEntityFeature.NONE
            return ClimateEntityFeature.TARGET_TEMPERATURE

        # Fan mode doesn't support target temperature
        if mode == ACMode.FAN:
            return ClimateEntityFeature.FAN_MODE

        return (
            ClimateEntityFeature.TURN_OFF
            | ClimateEntityFeature.TURN_ON
            | ClimateEntityFeature.TARGET_TEMPERATURE
            | ClimateEntityFeature.FAN_MODE
        )
