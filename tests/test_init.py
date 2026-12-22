import logging
from datetime import datetime, timedelta

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import State
from homeassistant.util import dt as dt_util
from httpx import ConnectError
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed, mock_restore_cache

from custom_components.univers_ems import api as api_module
from custom_components.univers_ems.const import DOMAIN

DATA = {
    'username': 'someone', 'password': 'pw',
    'organization_id': 'org-1', 'mdm_id': 'site-1', 'site_name': 'Home',
}


async def _setup(hass, data=DATA):
    entry = MockConfigEntry(domain=DOMAIN, data=data)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_setup_reload_unload(hass, portal):
    entry = await _setup(hass)
    assert entry.state is ConfigEntryState.LOADED
    # Entries from before 1.0.0 get their unique ID here
    assert entry.unique_id == 'org-1_site-1'
    assert len(hass.states.async_all('sensor')) == 12
    assert len(hass.states.async_all('text')) == 3

    assert await hass.config_entries.async_reload(entry.entry_id)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_entry_without_site_does_not_load(hass, portal):
    entry = await _setup(hass, {'username': 'someone', 'password': 'pw'})
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert portal.calls == []


async def test_reading(hass, portal):
    entry = await _setup(hass)
    api = hass.data[DOMAIN][entry.entry_id]
    await api.update_data()
    assert api.data == {
        'solar_production': 3.0, 'grid_import': 2.0, 'grid_usage': 2.0, 'grid_export': 0
    }


async def test_old_reading_is_dropped(hass, portal, monkeypatch):
    """The energy sensors must not keep counting while the portal is down."""
    entry = await _setup(hass)
    api = hass.data[DOMAIN][entry.entry_id]
    await api.update_data()

    portal.error = ConnectError('down')
    await api.update_data()
    assert api.data  # one missed poll is fine

    read_at = api._data_time
    monkeypatch.setattr(api_module.time, 'monotonic', lambda: read_at + 61)
    assert api.data == {}


async def test_midnight_timer_stops_on_reload(hass, portal, freezer):
    entry = await _setup(hass)
    text = next(s.entity_id for s in hass.states.async_all('text') if 'fixed' in s.entity_id)
    await hass.services.async_call('text', 'set_value', {'entity_id': text, 'value': '2'}, blocking=True)
    api_sensor = next(
        s.entity_id for s in hass.states.async_all('sensor') if 'fixed_daily_charge' in s.entity_id
    )

    from custom_components.univers_ems.sensor import UniversEmsFixedPriceSensor
    calls = []
    original = UniversEmsFixedPriceSensor._handle_midnight_update

    async def counted(self, now):
        calls.append(now)
        await original(self, now)

    UniversEmsFixedPriceSensor._handle_midnight_update = counted
    try:
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        midnight = dt_util.start_of_local_day(dt_util.now() + timedelta(days=1))
        freezer.move_to(midnight)
        async_fire_time_changed(hass, midnight)
        await hass.async_block_till_done()
    finally:
        UniversEmsFixedPriceSensor._handle_midnight_update = original
    assert len(calls) == 1
    assert hass.states.get(api_sensor) is not None


async def test_no_secrets_in_log(hass, portal, caplog):
    caplog.set_level(logging.DEBUG)
    entry = await _setup(hass)
    api = hass.data[DOMAIN][entry.entry_id]
    await api.update_data()
    portal.login = {'code': 401, 'message': 'someone', 'data': None}
    api._access_token = None
    await api.update_data()
    ours = '\n'.join(r.getMessage() for r in caplog.records if 'univers_ems.' in r.name)
    assert 'Login rejected' in ours
    for secret in ('SECRET-TOKEN', 'org-1', 'site-1', 'someone'):
        assert secret not in ours


@pytest.mark.parametrize(('last_update', 'expected'), [
    ('2026-12-22T15:00:00', 102.0),  # one midnight missed, less than 24 hours ago
    ('2026-12-20T00:00:00', 106.0),  # three missed
    ('2026-12-23T00:00:00', 100.0),  # today's is already counted
    ('2026-12-22T15:00:00+00:00', 102.0),  # saved with a time zone, as from 1.0.0
])
async def test_missed_midnights_are_added(hass, portal, freezer, last_update, expected):
    freezer.move_to(datetime(2026, 12, 23, 8, tzinfo=dt_util.get_default_time_zone()))
    mock_restore_cache(hass, [
        State('text.home_fixed_daily_charge', '2.00'),
        State('sensor.home_fixed_daily_charge', '100', {'last_update': last_update}),
    ])
    await _setup(hass)
    assert float(hass.states.get('sensor.home_fixed_daily_charge').state) == expected


async def test_energy_adds_up(hass, portal, freezer):
    entry = await _setup(hass)
    api = hass.data[DOMAIN][entry.entry_id]
    for _ in range(4):
        await api.update_data()
        freezer.tick(15)
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    # 3 kW for 60 seconds
    assert float(hass.states.get('sensor.home_solar_production_energy').state) == pytest.approx(0.05)
