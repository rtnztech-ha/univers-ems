from homeassistant.const import CONF_USERNAME, CONF_PASSWORD
from homeassistant import config_entries
from .crypto import build_encrypted_login_payload
from .const import DOMAIN, CONF_ORGANIZATION_ID, CONF_MDM_ID, CONF_SITE_NAME, APP_ID, site_unique_id
from httpx import AsyncClient, RequestError
import voluptuous as vol
import asyncio
import logging

_LOGGER = logging.getLogger(__name__)

LOGIN_URL = 'https://app-portal-eu2.envisioniot.com/app-portal/web/v1/login?channel=Web'
SESSION_SET_URL = 'https://app-portal-eu2.envisioniot.com/app-portal/web/v1/session/set?channel=Web'
ASSET_TREE_URL = 'https://app-portal-eu2.envisioniot.com/app-portal/web/v1/user/app/asset/tree'


def _collect_sites(node, organization_id, organization_name, sites):
    """Recursively walk an asset tree, collecting leaf nodes tagged as sites."""
    if node.get('tag') == 'asset':
        sites.append({
            'mdm_id': node['id'],
            'site_name': node.get('name') or node['id'],
            'organization_id': organization_id,
            'organization_name': organization_name,
        })
    for child in node.get('children') or []:
        _collect_sites(child, organization_id, organization_name, sites)


class UniversEmsConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self):
        self._username = None
        self._password = None
        self._sites = []

    async def _discover_sites(self, client: AsyncClient) -> list | None:
        """Log in and return every site the account can see, across all its organizations."""
        login_response = await client.post(
            LOGIN_URL,
            json=await build_encrypted_login_payload(self._username, self._password)
        )
        login_data = login_response.json()

        if login_response.status_code != 200:
            _LOGGER.error(f'Login failed with status code: {login_response.status_code}')
            return None

        # The portal answers a rejected login with HTTP 200 and an error code in
        # the body, so the status code alone is not enough.
        if login_data.get('code') != 200 or not login_data.get('data'):
            _LOGGER.error(f"Login rejected by portal (code {login_data.get('code')})")
            return None

        organizations = login_data['data'].get('organizations') or []
        sites = []

        for org in organizations:
            org_id = org['id']
            org_name = org.get('name') or org_id

            set_response = await client.post(
                SESSION_SET_URL,
                json={'organizationId': org_id},
                cookies=login_response.cookies
            )
            set_data = set_response.json()

            if set_response.status_code != 200 or not set_data.get('data'):
                _LOGGER.warning(
                    f'Could not open a session for one organization (status {set_response.status_code}, '
                    f"code {set_data.get('code')})"
                )
                continue

            access_token = set_data['data']['accessToken']

            # The portal serves this as POST with the args in the query string
            # and an empty body - a GET is rejected with
            # "Request method 'GET' not supported".
            tree_response = await client.post(
                ASSET_TREE_URL,
                params={'appId': APP_ID, 'needAssociateAsset': 'true', 'resourceTypes': 'all'},
                headers={'Authorization': f'Bearer {access_token}'},
                cookies=login_response.cookies
            )
            tree_data = tree_response.json()

            if tree_response.status_code == 200 and tree_data.get('data'):
                _collect_sites(tree_data['data'], org_id, org_name, sites)
            else:
                _LOGGER.warning(
                    f'Could not fetch the site list of one organization (status {tree_response.status_code}, '
                    f"code {tree_data.get('code')})"
                )

        return sites

    async def async_step_user(self, user_input=None):
        errors = {}

        if user_input is not None:
            self._username = user_input[CONF_USERNAME]
            self._password = user_input[CONF_PASSWORD]

            # Constructing AsyncClient loads the SSL trust store from disk,
            # which blocks - keep it off the event loop.
            client = await asyncio.to_thread(AsyncClient, timeout=10.0)
            try:
                sites = await self._discover_sites(client)

                if sites is None:
                    errors['base'] = 'invalid_auth'
                elif not sites:
                    errors['base'] = 'no_sites_found'
                else:
                    self._sites = sites
            except RequestError as e:
                _LOGGER.error(f'Could not reach the portal: {e!r}')
                errors['base'] = 'cannot_connect'
            except Exception:
                _LOGGER.exception('Unexpected exception during login')
                errors['base'] = 'unknown'
            finally:
                await client.aclose()

            if not errors:
                return await self.async_step_site()

        return self.async_show_form(
            step_id='user',
            data_schema=vol.Schema({
                vol.Required(CONF_USERNAME): str,
                vol.Required(CONF_PASSWORD): str,
            }),
            errors=errors,
        )

    async def async_step_site(self, user_input=None):
        by_key = {
            f"{site['organization_id']}::{site['mdm_id']}": site
            for site in self._sites
        }
        multiple_orgs = len({site['organization_id'] for site in self._sites}) > 1
        options = {
            key: (f"{site['site_name']} ({site['organization_name']})" if multiple_orgs else site['site_name'])
            for key, site in by_key.items()
        }

        if user_input is not None:
            selected = by_key[user_input['site']]
            await self.async_set_unique_id(site_unique_id(selected['organization_id'], selected['mdm_id']))
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=f"Univers EMS - {selected['site_name']}",
                data={
                    CONF_USERNAME: self._username,
                    CONF_PASSWORD: self._password,
                    CONF_ORGANIZATION_ID: selected['organization_id'],
                    CONF_MDM_ID: selected['mdm_id'],
                    CONF_SITE_NAME: selected['site_name'],
                }
            )

        return self.async_show_form(
            step_id='site',
            data_schema=vol.Schema({
                vol.Required('site'): vol.In(options),
            }),
        )
