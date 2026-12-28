"""Coordinator for the Xtra integration."""

from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import XtraClient
from .const import (
    CONF_B2C_COOKIES,
    CONF_SESSION,
    CONF_SESSION_BFF,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .exceptions import XtraApiError, XtraAuthError

_LOGGER = logging.getLogger(__name__)
STORAGE_VERSION = 1


class XtraCoordinator(DataUpdateCoordinator):
    """Coordinator to fetch data from Xtra API."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: XtraClient,
        entry: ConfigEntry,
        dev_reg: dr.DeviceRegistry,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
            config_entry=entry,
        )
        self.client = client
        self.entry = entry
        self._store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.data")
        self._force_refresh = False

    async def async_load_stored_data(self) -> None:
        """Load persisted data from storage into self.data on startup."""
        stored = await self._store.async_load()
        if isinstance(stored, dict):
            self.data = stored
            _LOGGER.debug("Loaded stored data (%d keys)", len(stored))

    async def async_force_refresh(self) -> None:
        """Force an immediate refresh bypassing cached/throttled state."""
        self._force_refresh = True
        await self.async_request_refresh()

    async def _async_update_data(self):
        """Fetch data from Xtra API."""
        force = getattr(self, "_force_refresh", False)
        self._force_refresh = False
        try:
            data = await self.client.get_data(previous=self.data, force=force)

            # Persist updated session cookies if they changed
            cookies = self.client.get_session_cookies()
            new_session_bff = cookies.get("session_bff")
            new_session = cookies.get("session")
            new_b2c_cookies = cookies.get("b2c_cookies", {})
            if (
                new_session_bff != self.entry.data.get(CONF_SESSION_BFF)
                or new_session != self.entry.data.get(CONF_SESSION)
                or new_b2c_cookies != self.entry.data.get(CONF_B2C_COOKIES)
            ):
                self.hass.config_entries.async_update_entry(
                    self.entry,
                    data={
                        **self.entry.data,
                        CONF_SESSION_BFF: new_session_bff,
                        CONF_SESSION: new_session,
                        CONF_B2C_COOKIES: new_b2c_cookies,
                    },
                )
                _LOGGER.debug("Updated session cookies in config entry")

            # Preserve previously known sections if a section came back empty
            prev = self.data if isinstance(self.data, dict) else {}
            if prev:
                for key in ("profile", "receipts", "gift_cards"):
                    if not data.get(key) and prev.get(key):
                        data[key] = prev[key]
                if not data.get("timestamp") and prev.get("timestamp"):
                    data["timestamp"] = prev["timestamp"]

            # Only persist to Store if at least one real section is present
            if data.get("profile") or data.get("receipts") or data.get("gift_cards"):
                await self._store.async_save(data)
            else:
                _LOGGER.warning("Skipping store save: no valid Xtra data available")

            return data

        except XtraAuthError as err:
            raise ConfigEntryAuthFailed(err) from err
        except XtraApiError as err:
            if self.data:
                _LOGGER.warning("API error, returning stored data: %s", err)
                return self.data
            raise UpdateFailed(f"API error: {err}") from err
        except Exception as err:  # noqa: BLE001
            if self.data:
                _LOGGER.warning("Unexpected error, returning stored data: %s", err)
                return self.data
            raise UpdateFailed(f"Unexpected error: {err}") from err
