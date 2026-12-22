from homeassistant.const import CONF_USERNAME, CONF_PASSWORD
from .crypto import build_encrypted_login_payload
from .const import CONF_ORGANIZATION_ID, CONF_MDM_ID
from httpx import AsyncClient, RequestError
import asyncio
import logging
import time

_LOGGER = logging.getLogger(__name__)

LOGIN_URL = 'https://app-portal-eu2.envisioniot.com/app-portal/web/v1/login?channel=Web'
SESSION_SET_URL = 'https://app-portal-eu2.envisioniot.com/app-portal/web/v1/session/set?channel=Web'
DETAIL_URL = 'https://app-portal-eu2.envisioniot.com/hossain-bff/monitor/v1.0/asset/detail'

SCAN_INTERVAL_SECONDS = 10
MAX_BACKOFF_SECONDS = 1800

# A reading older than this is dropped. Without it, the energy sensors keep
# adding up the last known power for as long as the portal is unreachable.
MAX_DATA_AGE_SECONDS = 60


class UniversEmsApi:
    def __init__(self, hass=None, config_entry=None):
        self.config_entry = config_entry
        self._username = None
        self._password = None
        self._organization_id = None
        self._mdm_id = None
        self._client = None
        self._data = {}
        self._data_time = None
        self._access_token = None
        self._update_task = None
        self._auth_failures = 0

        if config_entry:
            self._username = config_entry.data[CONF_USERNAME]
            self._password = config_entry.data[CONF_PASSWORD]
            self._organization_id = config_entry.data[CONF_ORGANIZATION_ID]
            self._mdm_id = config_entry.data[CONF_MDM_ID]

        if hass is not None:
            self._update_task = hass.loop.create_task(self._auto_update_loop())

    async def async_close(self):
        if self._update_task is not None:
            self._update_task.cancel()
            self._update_task = None
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _auto_update_loop(self):
        while True:
            await self.update_data()
            await asyncio.sleep(self._poll_interval)

    @property
    def _poll_interval(self) -> int:
        """Normal cadence, but back off hard once the portal starts rejecting logins.

        The portal rate-limits logins per account, and retrying a rejected
        credential every 10s keeps the account locked out instead of letting
        the limit expire. Back off 1m, 2m, 4m ... up to 30m.
        """
        if self._auth_failures == 0:
            return SCAN_INTERVAL_SECONDS
        return min(60 * (2 ** (self._auth_failures - 1)), MAX_BACKOFF_SECONDS)

    async def _get_client(self) -> AsyncClient:
        if self._client is None:
            # Constructing AsyncClient loads the SSL trust store from disk, which
            # blocks - keep it off the event loop.
            self._client = await asyncio.to_thread(AsyncClient, timeout=10.0)
        return self._client

    @property
    def data(self):
        """The latest reading, or nothing once it is too old to trust."""
        if self._data_time is None or time.monotonic() - self._data_time > MAX_DATA_AGE_SECONDS:
            return {}
        return self._data

    async def _login(self, client: AsyncClient) -> str | None:
        login_response = await client.post(
            LOGIN_URL,
            json=await build_encrypted_login_payload(self._username, self._password)
        )
        login_data = login_response.json()

        if login_response.status_code != 200:
            _LOGGER.error(f'Login failed with status code: {login_response.status_code}')
            self._auth_failures += 1
            return None

        # The portal answers a rejected credential with HTTP 200 and an error
        # code in the body, so the status code alone is not enough. Treat it as
        # an auth failure so the caller backs off instead of retrying every 10s.
        if login_data.get('code') != 200 or not login_data.get('data'):
            self._auth_failures += 1
            _LOGGER.error(
                f"Login rejected by portal (code {login_data.get('code')}) - "
                f"backing off {self._poll_interval}s"
            )
            return None

        set_request = await client.post(
            SESSION_SET_URL,
            json={'organizationId': self._organization_id},
            cookies=login_response.cookies
        )
        set_data = set_request.json()

        if set_request.status_code != 200 or not set_data.get('data'):
            _LOGGER.error(
                f"Could not open a session (status {set_request.status_code}, code {set_data.get('code')})"
            )
            self._auth_failures += 1
            return None

        self._auth_failures = 0
        return set_data['data']['accessToken']

    async def _fetch_detail(self, client: AsyncClient, access_token: str):
        return await client.post(
            DETAIL_URL,
            headers={'Authorization': f'Bearer {access_token}'},
            json={
                'mdmIds': self._mdm_id,
                'attributes': 'gmtAmount,batteryStorageAmount,strInvAmount,powerDirection',
                'measurementPoints': 'PUB_SITE.PVOutputPower,PUB_SITE.METERActivePW,PUB_SITE.BSActivePW,ConsPower,SITE.GenActivePW,PUB_SITE.Soc'
            }
        )

    async def update_data(self):
        if not self._username or not self._password:
            _LOGGER.error('Username or password not configured')
            return

        client = await self._get_client()

        try:
            if self._access_token is None:
                self._access_token = await self._login(client)
                if self._access_token is None:
                    return

            detail_response = await self._fetch_detail(client, self._access_token)
            detail_data = detail_response.json()

            if detail_response.status_code == 200 and 'data' in detail_data and self._mdm_id in detail_data['data']:
                measurement = detail_data['data'][self._mdm_id]['measurementPoints']

                solar_production = measurement.get('PUB_SITE.PVOutputPower', {}).get('value', 0)
                grid_import = measurement.get('ConsPower', {}).get('value', 0) - solar_production

                self._data = {
                    'grid_export': max(0, measurement.get('PUB_SITE.METERActivePW', {}).get('value', 0)),
                    'solar_production': max(0, solar_production),
                    'grid_import': max(0, grid_import),
                    'grid_usage': grid_import
                }
                self._data_time = time.monotonic()
                _LOGGER.debug(f'Data: {self._data}')
            else:
                # Cached token is likely expired/invalid - drop it so the next
                # 10s cycle logs in again instead of repeating this failure forever.
                _LOGGER.warning(
                    f'No usable reading from the portal (status {detail_response.status_code}, '
                    f"code {detail_data.get('code')})"
                )
                self._access_token = None

        except RequestError as e:
            _LOGGER.error(f'Univers EMS HTTP error: {e!r}')
            self._access_token = None
        except KeyError as e:
            _LOGGER.error(f'Invalid response format - missing key: {e}')
            self._access_token = None
        except Exception as e:
            _LOGGER.error(f'Unexpected error during update: {e!r}')
            self._access_token = None
