from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.components.text import TextEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from .const import DOMAIN, PRICE_TEXT, CONF_SITE_NAME
import logging

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        async_add_entities: AddEntitiesCallback,
) -> None:
    texts = [UniversEmsText(hass, config_entry, name) for name in PRICE_TEXT]
    async_add_entities(texts, update_before_add=True)


class UniversEmsText(TextEntity, RestoreEntity):
    _attr_icon = 'mdi:cash-edit'

    def __init__(self, hass: HomeAssistant, config_entry, name):
        self._attr_unique_id = f'{config_entry.entry_id}_text_{name}'
        self._attr_name = PRICE_TEXT[name]
        self._config_entry = config_entry
        self._hass = hass
        self._name = name

        hass.data.setdefault(DOMAIN, {}) \
            .setdefault('price_values', {}) \
            .setdefault(config_entry.entry_id, {})[name] = '0.00'

        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, config_entry.entry_id)},
            name=config_entry.data.get(CONF_SITE_NAME, 'Univers EMS'),
            manufacturer='Envision',
            model='Univers EMS Integration',
            configuration_url='https://app-portal-eu2.envisioniot.com',
        )

    @property
    def _price_values(self):
        return self._hass.data[DOMAIN]['price_values'][self._config_entry.entry_id]

    async def async_added_to_hass(self):
        await super().async_added_to_hass()

        if (old_state := await self.async_get_last_state()) is not None:
            self._price_values[self._name] = old_state.state
            self._attr_native_value = old_state.state
        else:
            self._price_values[self._name] = '0.00'
            self._attr_native_value = '0.00'
        _LOGGER.debug(f'{self._name} restored to {self._attr_native_value}')

    @property
    def native_value(self):
        return self._attr_native_value

    async def async_set_value(self, value: str) -> None:
        self._attr_native_value = value
        self._price_values[self._name] = value
        self.async_write_ha_state()
