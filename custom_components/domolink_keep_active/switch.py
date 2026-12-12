"""Switch platform for DomoLink KeepActive."""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_ENTITY_ID,
    EntityCategory,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_ON,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_call_later

from .const import CONF_ENABLE_PANEL, CONF_SOURCE_ENTITY, DOMAIN
from .entity import KeepActiveBaseEntity
from .helpers import get_platform_from_entity, get_rules_from_entry

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the KeepActive switch entries."""
    rules = get_rules_from_entry(entry)
    entities: list[SwitchEntity] = [
        KeepActiveSwitch(entry.entry_id, rule)
        for rule in rules
        if get_platform_from_entity(rule[CONF_SOURCE_ENTITY]) == "switch"
    ]
    entities.append(KeepActivePanelSwitch(hass, entry))
    async_add_entities(entities, True)


class KeepActivePanelSwitch(SwitchEntity):
    """Switch to show/hide the DomoLink KeepActive sidebar panel."""

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:dock-left"
    _attr_name = "Panneau Barre Latérale"

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the sidebar panel toggle switch."""
        self.hass = hass
        self.entry = entry
        self._attr_unique_id = f"{DOMAIN}_panel_switch_{entry.entry_id}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="DomoLink KeepActive",
            manufacturer="DomoLink",
            model="KeepActive Sentinel",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def is_on(self) -> bool:
        """Return True if the sidebar panel is enabled."""
        return bool(
            self.entry.options.get(
                CONF_ENABLE_PANEL, self.entry.data.get(CONF_ENABLE_PANEL, True)
            )
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable sidebar panel."""
        await self._async_set_state(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable sidebar panel."""
        await self._async_set_state(False)

    async def _async_set_state(self, enabled: bool) -> None:
        """Update entry options and refresh panel registration."""
        from . import _async_register_panel, _async_remove_panel

        new_options = dict(self.entry.options)
        new_options[CONF_ENABLE_PANEL] = enabled
        self.hass.config_entries.async_update_entry(self.entry, options=new_options)

        if enabled:
            _async_register_panel(self.hass)
        else:
            _async_remove_panel(self.hass)

        self.async_write_ha_state()


class KeepActiveSwitch(KeepActiveBaseEntity, SwitchEntity):
    """Switch proxy with optimistic toggling, hold duration, and dropout protection."""

    def __init__(self, entry_id: str, config: dict[str, Any]) -> None:
        """Initialize the switch proxy."""
        super().__init__(entry_id, config)
        self._attr_is_on: bool = False

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Forward turn_on to source entity, optimistically holding state."""
        if self._optimistic:
            self._cancel_hold_timer()
            self._attr_is_on = True
            self.async_write_ha_state()

        await self.hass.services.async_call(
            "homeassistant",
            SERVICE_TURN_ON,
            {ATTR_ENTITY_ID: self._source_entity_id},
            blocking=False,
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Forward turn_off to source entity."""
        if self._hold_duration > 0 and self._attr_is_on:
            if self._timer_hold is None:
                self._timer_hold = async_call_later(
                    self.hass,
                    self._hold_duration,
                    self._async_hold_expired,
                )
            self.async_write_ha_state()
            # Also send command to physical device
            await self.hass.services.async_call(
                "homeassistant",
                SERVICE_TURN_OFF,
                {ATTR_ENTITY_ID: self._source_entity_id},
                blocking=False,
            )
            return

        if self._optimistic:
            self._cancel_hold_timer()
            self._attr_is_on = False
            self.async_write_ha_state()

        await self.hass.services.async_call(
            "homeassistant",
            SERVICE_TURN_OFF,
            {ATTR_ENTITY_ID: self._source_entity_id},
            blocking=False,
        )

    @callback
    def _apply_valid_source_state(self, new_state_val: str, attributes: dict[str, Any]) -> None:
        """Handle incoming switch state."""
        is_source_on = (new_state_val == STATE_ON)

        if is_source_on:
            self._cancel_hold_timer()
            self._attr_is_on = True
            self.async_write_ha_state()
            return

        if self._attr_is_on:
            if self._hold_duration > 0:
                if self._timer_hold is None:
                    _LOGGER.debug(
                        "Source %s switched off. Holding active state (%ds) for %s",
                        self._source_entity_id,
                        self._hold_duration,
                        getattr(self, "entity_id", self._attr_name),
                    )
                    self._timer_hold = async_call_later(
                        self.hass,
                        self._hold_duration,
                        self._async_hold_expired,
                    )
                self.async_write_ha_state()
            else:
                self._attr_is_on = False
                self.async_write_ha_state()
        else:
            self._attr_is_on = False
            self.async_write_ha_state()

    @callback
    def _on_hold_expired(self) -> None:
        """Transition switch to off upon hold expiration."""
        self._attr_is_on = False
        self.async_write_ha_state()

    @callback
    def _handle_restored_state(self, restored_val: str, attributes: dict[str, Any]) -> None:
        """Restore previous state."""
        self._attr_is_on = (restored_val == STATE_ON)
