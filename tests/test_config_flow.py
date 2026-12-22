from httpx import ConnectError
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
import pytest

from custom_components.univers_ems.const import DOMAIN

LOGIN = {'username': 'someone', 'password': 'pw'}


async def _submit_login(hass):
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={'source': SOURCE_USER})
    return await hass.config_entries.flow.async_configure(flow['flow_id'], LOGIN)


async def _add_site(hass):
    result = await _submit_login(hass)
    assert result['step_id'] == 'site'
    return await hass.config_entries.flow.async_configure(result['flow_id'], {'site': 'org-1::site-1'})


async def test_add_site_once(hass, portal):
    result = await _add_site(hass)
    assert result['type'] is FlowResultType.CREATE_ENTRY
    assert result['title'] == 'Univers EMS - Home'
    assert result['data'] == {
        **LOGIN, 'organization_id': 'org-1', 'mdm_id': 'site-1', 'site_name': 'Home'
    }
    await hass.async_block_till_done()

    result = await _add_site(hass)
    assert result['type'] is FlowResultType.ABORT
    assert result['reason'] == 'already_configured'


@pytest.mark.parametrize('answer', [
    {'code': 401, 'message': 'wrong'},
    {'code': 401, 'data': None},
    {'code': 200, 'data': None},
])
async def test_rejected_login(hass, portal, answer):
    portal.login = answer
    result = await _submit_login(hass)
    assert result['errors'] == {'base': 'invalid_auth'}


async def test_no_sites(hass, portal):
    portal.login = {'code': 200, 'data': {'organizations': []}}
    result = await _submit_login(hass)
    assert result['errors'] == {'base': 'no_sites_found'}


async def test_portal_unreachable(hass, portal):
    portal.error = ConnectError('down')
    result = await _submit_login(hass)
    assert result['errors'] == {'base': 'cannot_connect'}
