"""Sensors for the Xtra integration."""

from __future__ import annotations

import logging

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CURRENCY_EURO
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import XtraCoordinator
from .entity import XtraEntity

_LOGGER = logging.getLogger(__name__)


def _fmt_dob(iso: str | None) -> str | None:
    """Format ISO date (YYYY-MM-DD) to dd/mm/yyyy."""
    if not iso:
        return None
    try:
        y, m, d = iso.split("-")
        return f"{d}/{m}/{y}"
    except (ValueError, AttributeError):
        return iso


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Xtra sensors."""
    coordinator: XtraCoordinator = hass.data[DOMAIN][entry.entry_id]

    async_add_entities([
        XtraProfileSensor(coordinator),
        XtraReceiptCountSensor(coordinator),
        XtraLastReceiptSensor(coordinator),
        XtraLastReceiptDiscountSensor(coordinator),
        XtraGiftCardCountSensor(coordinator),
        XtraGiftCardBalanceSensor(coordinator),
    ])


class XtraProfileSensor(XtraEntity, SensorEntity):
    """Sensor for Xtra profile info."""

    _attr_name = "Profile"
    _attr_icon = "mdi:account-card"

    def __init__(self, coordinator: XtraCoordinator):
        super().__init__(coordinator, "profile")

    @property
    def native_value(self):
        profile = (self.coordinator.data or {}).get("profile", {})
        return profile.get("cbhId")

    @property
    def extra_state_attributes(self):
        profile = (self.coordinator.data or {}).get("profile", {})
        phone = next(iter(profile.get("phone", [])), {})
        addr = profile.get("formattedAddress", {})
        return {
            "first_name": profile.get("firstName"),
            "last_name": profile.get("lastName"),
            "date_of_birth": _fmt_dob(profile.get("dateOfBirth")),
            "gender": profile.get("genderCode"),
            "phone": profile.get("formattedPhone", [""])[0],
            "address": f"{addr.get('streetAddress', '').strip()}, {addr.get('livingPlace', '').strip()}",
            "eco_id": profile.get("ecoId"),
            "cbh_id": profile.get("cbhId"),
            "language": profile.get("communicationLanguage"),
        }


class XtraReceiptCountSensor(XtraEntity, SensorEntity):
    """Sensor for total number of receipts."""

    _attr_name = "Receipt Count"
    _attr_icon = "mdi:receipt-text"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: XtraCoordinator):
        super().__init__(coordinator, "receipt_count")

    @property
    def native_value(self):
        receipts = (self.coordinator.data or {}).get("receipts", {})
        return receipts.get("totalCount")


class XtraLastReceiptSensor(XtraEntity, SensorEntity):
    """Sensor for last receipt total amount."""

    _attr_name = "Last Receipt Amount"
    _attr_icon = "mdi:receipt"
    _attr_native_unit_of_measurement = CURRENCY_EURO
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: XtraCoordinator):
        super().__init__(coordinator, "last_receipt")

    def _get_latest(self):
        receipts = (self.coordinator.data or {}).get("receipts", {})
        sections = receipts.get("sections", [])
        if sections and sections[0].get("items"):
            return sections[0]["items"][0]
        return {}

    @property
    def native_value(self):
        item = self._get_latest()
        return item.get("totalPriceInclVAT")

    @property
    def extra_state_attributes(self):
        item = self._get_latest()
        return {
            "shop": item.get("commercialName"),
            "date": item.get("timestampCreatedOnBill"),
            "discount": item.get("totalDiscountInclVAT"),
            "receipt_id": item.get("receiptIdentifier"),
        }


class XtraLastReceiptDiscountSensor(XtraEntity, SensorEntity):
    """Sensor for last receipt discount."""

    _attr_name = "Last Receipt Discount"
    _attr_icon = "mdi:tag-outline"
    _attr_native_unit_of_measurement = CURRENCY_EURO
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: XtraCoordinator):
        super().__init__(coordinator, "last_receipt_discount")

    @property
    def native_value(self):
        receipts = (self.coordinator.data or {}).get("receipts", {})
        sections = receipts.get("sections", [])
        if sections and sections[0].get("items"):
            return sections[0]["items"][0].get("totalDiscountInclVAT")
        return None


class XtraGiftCardCountSensor(XtraEntity, SensorEntity):
    """Sensor for number of active gift cards."""

    _attr_name = "Gift Cards"
    _attr_icon = "mdi:ticket-percent"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: XtraCoordinator):
        super().__init__(coordinator, "gift_card_count")

    @property
    def native_value(self):
        gift_cards = (self.coordinator.data or {}).get("gift_cards", {})
        valid = gift_cards.get("validGiftCards", [])
        return len(valid) if isinstance(valid, list) else None


class XtraGiftCardBalanceSensor(XtraEntity, SensorEntity):
    """Sensor for total gift card balance."""

    _attr_name = "Gift Card Balance"
    _attr_icon = "mdi:ticket-percent-outline"
    _attr_native_unit_of_measurement = CURRENCY_EURO
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: XtraCoordinator):
        super().__init__(coordinator, "gift_card_balance")

    def _valid_cards(self):
        gift_cards = (self.coordinator.data or {}).get("gift_cards", {})
        valid = gift_cards.get("validGiftCards", [])
        return valid if isinstance(valid, list) else []

    @property
    def native_value(self):
        total = sum(c.get("availableBudget", 0) or 0 for c in self._valid_cards())
        return round(total, 2)

    @property
    def extra_state_attributes(self):
        return {
            "cards": [
                {
                    "name": c.get("languageDetails", {}).get("name") if isinstance(c.get("languageDetails"), dict) else None,
                    "available_budget": c.get("availableBudget"),
                    "original_budget": c.get("originalBudget"),
                    "reference": c.get("referenceNumber"),
                    "id": c.get("giftCardId"),
                    "valid_until": c.get("validUntil"),
                    "days_until_expiration": c.get("daysUntilExpiration"),
                }
                for c in self._valid_cards()
            ]
        }
