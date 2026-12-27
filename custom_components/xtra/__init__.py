"""Xtra (Colruyt Group) integration."""

import hashlib
import logging
from pathlib import Path
import shutil

from homeassistant.components.http import StaticPathConfig
from homeassistant.components.lovelace import DOMAIN as LOVELACE_DOMAIN
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv, device_registry as dr

from .client import XtraClient
from .const import (
    CARD_FILENAME,
    CARD_ICON_FILENAME,
    CARD_ICON_URL,
    CARD_REGISTERED,
    CARD_URL,
    CONF_B2C_COOKIES,
    CONF_SESSION,
    CONF_SESSION_BFF,
    DOMAIN,
)
from .coordinator import XtraCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR, Platform.BUTTON]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
BLUEPRINT_HASHES_STORAGE_KEY = f"{DOMAIN}_blueprint_hashes"
STORAGE_VERSION = 1


def _md5(path: Path) -> str:
    """Return the MD5 hex digest of a file."""
    return hashlib.md5(path.read_bytes()).hexdigest()  # noqa: S324


def _install_blueprints(
    hass: HomeAssistant, stored_hashes: dict[str, str]
) -> dict[str, str]:
    """Copy bundled blueprints to the HA blueprints folder."""
    src = Path(__file__).parent / "blueprints"
    dst = Path(hass.config.config_dir) / "blueprints"
    hashes = dict(stored_hashes)
    if not src.exists():
        return hashes
    for blueprint in src.rglob("*.yaml"):
        relative = str(blueprint.relative_to(src))
        target = dst / relative
        bundled_hash = _md5(blueprint)
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(blueprint, target)
            hashes[relative] = bundled_hash
            _LOGGER.debug("Installed new blueprint: %s", relative)
        elif hashes.get(relative) == bundled_hash:
            _LOGGER.debug("Blueprint already up to date, skipping: %s", relative)
        elif _md5(target) != hashes.get(relative):
            _LOGGER.debug(
                "Blueprint %s was modified by the user, skipping update", relative
            )
        else:
            shutil.copy2(blueprint, target)
            hashes[relative] = bundled_hash
            _LOGGER.debug("Updated blueprint: %s", relative)
    return hashes


async def _async_register_card(hass: HomeAssistant) -> None:
    """Serve the bundled Lovelace card and register it as a Lovelace resource."""
    if hass.data.setdefault(DOMAIN, {}).get(CARD_REGISTERED):
        return

    card_path = Path(__file__).parent / "frontend" / CARD_FILENAME
    if not await hass.async_add_executor_job(card_path.is_file):
        _LOGGER.warning("Lovelace card %s not found", card_path)
        return

    try:
        await hass.http.async_register_static_paths(
            [
                StaticPathConfig(CARD_URL, str(card_path), False),
                StaticPathConfig(
                    CARD_ICON_URL,
                    str(Path(__file__).parent / "frontend" / CARD_ICON_FILENAME),
                    True,
                ),
            ]
        )
    except (HomeAssistantError, RuntimeError, ValueError) as err:
        _LOGGER.error("Lovelace card could not be served: %s", err)
        return

    hass.data[DOMAIN][CARD_REGISTERED] = True

    from homeassistant.loader import async_get_integration

    integration = await async_get_integration(hass, DOMAIN)
    url = f"{CARD_URL}?v={integration.version}"

    data = hass.data.get(LOVELACE_DOMAIN)
    resources = (
        (
            data.get("resources")
            if isinstance(data, dict)
            else getattr(data, "resources", None)
        )
        if data
        else None
    )

    if resources is None or not hasattr(resources, "async_create_item"):
        _LOGGER.warning(
            "Could not register Lovelace card automatically. Add %s as a JavaScript module under Settings -> Dashboards -> Resources",
            url,
        )
        return

    try:
        await resources.async_get_info()
        existing = [
            i
            for i in (resources.async_items() or [])
            if str(i.get("url", "")).split("?", 1)[0] == CARD_URL
        ]
        if not existing:
            await resources.async_create_item({"res_type": "module", "url": url})
            _LOGGER.debug("Lovelace card registered: %s", url)
        elif existing[0].get("url") != url:
            await resources.async_update_item(existing[0]["id"], {"url": url})
            _LOGGER.debug("Lovelace card updated: %s", url)
    except (HomeAssistantError, KeyError, TypeError, ValueError) as err:
        _LOGGER.warning(
            "Could not register Lovelace card (%s). Add %s manually.", err, url
        )


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Set up Xtra integration."""
    from homeassistant.helpers.storage import Store

    store = Store(hass, STORAGE_VERSION, BLUEPRINT_HASHES_STORAGE_KEY)
    stored_hashes: dict[str, str] = await store.async_load() or {}
    updated_hashes = await hass.async_add_executor_job(
        _install_blueprints, hass, stored_hashes
    )
    if updated_hashes != stored_hashes:
        await store.async_save(updated_hashes)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Xtra from a config entry."""
    await _async_register_card(hass)

    client = XtraClient(
        hass,
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
        session_bff=entry.data.get(CONF_SESSION_BFF),
        session=entry.data.get(CONF_SESSION),
    )
    if b2c_cookies := entry.data.get(CONF_B2C_COOKIES):
        client.set_b2c_cookies(b2c_cookies)

    dev_reg = dr.async_get(hass)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator = XtraCoordinator(
        hass, client, entry, dev_reg
    )

    await coordinator.async_load_stored_data()
    if coordinator.data:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        hass.async_create_task(coordinator.async_request_refresh())
    else:
        await coordinator.async_config_entry_first_refresh()
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinator: XtraCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.client.close()
    return unload_ok


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove a config entry and clean up stored data."""
    from homeassistant.helpers.storage import Store

    store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.data")
    await store.async_remove()
    blueprint_store = Store(hass, STORAGE_VERSION, BLUEPRINT_HASHES_STORAGE_KEY)
    await blueprint_store.async_remove()
