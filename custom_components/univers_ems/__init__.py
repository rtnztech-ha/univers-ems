from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import config_validation as cv
from .api import UniversEmsApi
from .const import DOMAIN, CONF_ORGANIZATION_ID, CONF_MDM_ID, site_unique_id

PLATFORMS = ['text', 'sensor']

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    hass.data.setdefault(DOMAIN, {})
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not entry.data.get(CONF_ORGANIZATION_ID) or not entry.data.get(CONF_MDM_ID):
        raise ConfigEntryError('This entry has no site. Remove it and add the integration again.')

    # Entries made before 1.0.0 have no unique ID, so the same site could be
    # added a second time.
    if entry.unique_id is None:
        unique_id = site_unique_id(entry.data[CONF_ORGANIZATION_ID], entry.data[CONF_MDM_ID])
        if hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, unique_id) is None:
            hass.config_entries.async_update_entry(entry, unique_id=unique_id)

    hass.data[DOMAIN][entry.entry_id] = UniversEmsApi(hass, entry)
    # In this order: the price sensors read the values the text entities restore
    await hass.config_entries.async_forward_entry_setups(entry, ['text'])
    await hass.config_entries.async_forward_entry_setups(entry, ['sensor'])
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        api = hass.data[DOMAIN].pop(entry.entry_id)
        await api.async_close()

    return unload_ok
