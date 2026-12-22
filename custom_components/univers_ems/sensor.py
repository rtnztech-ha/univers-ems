from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.config_entries import ConfigEntry
from .const import DOMAIN, SENSOR_TYPES, PRICE_TEXT, CONF_SITE_NAME
from homeassistant.const import UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from datetime import timedelta, datetime
import logging

SCAN_INTERVAL = timedelta(seconds=10)

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        async_add_entities: AddEntitiesCallback,
) -> None:
    api = hass.data[DOMAIN][config_entry.entry_id]
    sensors = (
            [UniversEmsSensorKwh(api, sensor_type, config_entry) for sensor_type in SENSOR_TYPES] +
            [UniversEmsSensor(api, sensor_type, config_entry) for sensor_type in SENSOR_TYPES] +
            [
                UniversEmsPriceSensor(hass, config_entry, 'price_solar_export_rate'),
                UniversEmsPriceSensor(hass, config_entry, 'price_usage_rate'),
                UniversEmsFixedPriceSensor(hass, config_entry),
                UniversEmsFixedSensor(config_entry)
            ]
    )

    async_add_entities(sensors, update_before_add=True)


class UniversEmsSensor(SensorEntity):
    _attr_native_unit_of_measurement = UnitOfPower.KILO_WATT
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 3
    _attr_icon = 'mdi:flash'

    def __init__(self, api, sensor_type, config_entry):
        self._type = sensor_type
        self._api = api

        self._attr_unique_id = f'{config_entry.entry_id}_{sensor_type}'
        self._attr_name = f'{SENSOR_TYPES[sensor_type]} Power'
        self._attr_native_value = None

        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, config_entry.entry_id)},
            name=config_entry.data.get(CONF_SITE_NAME, 'Univers EMS'),
            manufacturer='Envision',
            model='Univers EMS Integration',
            configuration_url='https://app-portal-eu2.envisioniot.com',
        )

    async def async_update(self):
        self._attr_native_value = self._api.data.get(self._type)


class UniversEmsSensorKwh(SensorEntity, RestoreEntity):
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_suggested_display_precision = 3
    _attr_icon = 'mdi:lightning-bolt'

    def __init__(self, api, sensor_type, config_entry):
        self._type = sensor_type
        self._last_update = None
        self._api = api

        self._attr_unique_id = f'{config_entry.entry_id}_{sensor_type}_kwh'
        self._attr_name = f'{SENSOR_TYPES[sensor_type]} Energy'
        self._attr_native_value = 0

        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, config_entry.entry_id)},
            name=config_entry.data.get(CONF_SITE_NAME, 'Univers EMS'),
            manufacturer='Envision',
            model='Univers EMS Integration',
            configuration_url='https://app-portal-eu2.envisioniot.com',
        )

    async def async_update(self):
        # UTC, so a daylight saving change does not add or remove an hour
        current_time = dt_util.utcnow()
        rate_kw = self._api.data.get(self._type)

        if self._last_update is not None and rate_kw is not None:
            try:
                delta_hours = (current_time - self._last_update).total_seconds() / 3600
                interval_energy = float(rate_kw) * delta_hours
                self._attr_native_value += interval_energy
            except (TypeError, ValueError):
                _LOGGER.warning(f'Invalid rate value for {self._type}: {rate_kw}')

        self._last_update = current_time

    async def async_added_to_hass(self):
        await super().async_added_to_hass()

        if (old_state := await self.async_get_last_state()) is not None:
            try:
                self._attr_native_value = float(old_state.state)
            except (TypeError, ValueError):
                self._attr_native_value = 0
                _LOGGER.warning(f'Could not restore state for {self._type}')


class UniversEmsPriceSensor(SensorEntity):
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_state_class = SensorStateClass.TOTAL
    _attr_suggested_display_precision = 4
    _attr_icon = 'mdi:cash'

    def __init__(self, hass, config_entry, name):
        self._attr_native_unit_of_measurement = f'{hass.config.currency or 'USD'}/kWh'
        self._attr_unique_id = f'{config_entry.entry_id}_sensor_{name}'
        self._attr_name = PRICE_TEXT[name]
        self._attr_native_value = None
        self._name = name
        self._hass = hass
        self._config_entry = config_entry

        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, config_entry.entry_id)},
            name=config_entry.data.get(CONF_SITE_NAME, 'Univers EMS'),
            manufacturer='Envision',
            model='Univers EMS Integration',
            configuration_url='https://app-portal-eu2.envisioniot.com',
        )

    async def async_update(self):
        value = self._hass.data.get(DOMAIN, {}).get('price_values', {}) \
            .get(self._config_entry.entry_id, {}).get(self._name)
        try:
            self._attr_native_value = float(value)
        except (TypeError, ValueError):
            self._attr_native_value = None


class UniversEmsFixedSensor(SensorEntity):
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL
    _attr_suggested_display_precision = 0
    _attr_icon = 'mdi:lightning-bolt'

    def __init__(self, config_entry):
        self._attr_unique_id = f'{config_entry.entry_id}_fixed'
        self._attr_native_value = 0
        self._attr_name = 'Daily Charge'

        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, config_entry.entry_id)},
            name=config_entry.data.get(CONF_SITE_NAME, 'Univers EMS'),
            manufacturer='Envision',
            model='Univers EMS Integration',
            configuration_url='https://app-portal-eu2.envisioniot.com',
        )


class UniversEmsFixedPriceSensor(SensorEntity, RestoreEntity):
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_state_class = SensorStateClass.TOTAL
    _attr_suggested_display_precision = 4
    _attr_icon = 'mdi:cash'

    def __init__(self, hass, config_entry):
        self._name = name = 'price_fixed_daily_charge'

        self._attr_native_unit_of_measurement = hass.config.currency or 'USD'
        self._attr_unique_id = f'{config_entry.entry_id}_sensor_{name}'
        self._attr_name = PRICE_TEXT[name]
        self._attr_native_value = 0
        self._last_update = None
        self._hass = hass
        self._config_entry = config_entry

        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, config_entry.entry_id)},
            name=config_entry.data.get(CONF_SITE_NAME, 'Univers EMS'),
            manufacturer='Envision',
            model='Univers EMS Integration',
            configuration_url='https://app-portal-eu2.envisioniot.com',
        )

    async def async_added_to_hass(self):
        await super().async_added_to_hass()

        if (old_state := await self.async_get_last_state()) is not None:
            try:
                self._attr_native_value = float(old_state.state)
                if 'last_update' in old_state.attributes:
                    last_update = datetime.fromisoformat(old_state.attributes['last_update'])
                    # Before 1.0.0 this was saved without a time zone
                    if last_update.tzinfo is None:
                        last_update = last_update.replace(tzinfo=dt_util.get_default_time_zone())
                    self._last_update = last_update
            except (ValueError, TypeError):
                self._attr_native_value = 0
                self._last_update = None

        self.async_on_remove(
            async_track_time_change(
                self.hass,
                self._handle_midnight_update,
                hour=0,
                minute=0,
                second=0
            )
        )
        await self._catch_up_missed_days()

        if self._attr_native_value == 0:
            self._attr_native_value = self._daily_increment

        _LOGGER.debug(f'{self._name} restored to {self._attr_native_value}')

    @property
    def _daily_increment(self) -> float:
        value = self._hass.data.get(DOMAIN, {}).get('price_values', {}) \
            .get(self._config_entry.entry_id, {}).get(self._name, '0.00')
        try:
            return float(value)
        except (ValueError, TypeError):
            _LOGGER.error(f'Invalid daily increment value: {value}')
            return 0

    async def _handle_midnight_update(self, _now):
        self._attr_native_value += self._daily_increment
        self._last_update = dt_util.now()
        self.async_write_ha_state()

    async def _catch_up_missed_days(self):
        if self._last_update is None:
            self._last_update = dt_util.now()
            return

        now = dt_util.now()
        # Count midnights, not full 24-hour periods
        days_missed = (now.date() - dt_util.as_local(self._last_update).date()).days

        if days_missed > 0:
            self._attr_native_value += (self._daily_increment * days_missed)
            self._last_update = now
            self.async_write_ha_state()

    @property
    def extra_state_attributes(self):
        return {
            'last_update': self._last_update.isoformat() if self._last_update else None,
            'daily_increment': self._daily_increment
        }
