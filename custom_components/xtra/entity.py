"""Base entity for Xtra integration."""

from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import XtraCoordinator


class XtraEntity(CoordinatorEntity[XtraCoordinator]):
    """Base entity for Xtra."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: XtraCoordinator, unique_id_suffix: str):
        """Initialize the entity."""
        super().__init__(coordinator)
        profile = (coordinator.data or {}).get("profile", {})
        card_number = profile.get("xtraCardNumber") or profile.get("cbhId") or "unknown"
        name = f"{profile.get('firstName', '')} {profile.get('lastName', '')}".strip()
        self._attr_unique_id = f"{DOMAIN}_{card_number}_{unique_id_suffix}"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, card_number)},
            "name": f"Xtra ({name})" if name else "Xtra",
            "manufacturer": "Colruyt Group",
            "model": "Xtra Card",
        }
