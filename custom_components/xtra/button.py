"""Button platform for the Xtra integration."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import XtraCoordinator
from .entity import XtraEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Xtra buttons."""
    coordinator: XtraCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([XtraRefreshButton(coordinator)])


class XtraRefreshButton(XtraEntity, ButtonEntity):
    """Button to trigger a data refresh."""

    _attr_translation_key = "refresh"
    _attr_icon = "mdi:refresh"

    def __init__(self, coordinator: XtraCoordinator) -> None:
        """Initialize the refresh button."""
        super().__init__(coordinator, "refresh")

    async def async_press(self) -> None:
        """Handle button press."""
        await self.coordinator.async_force_refresh()
