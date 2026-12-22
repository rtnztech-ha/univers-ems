"""A fake Envision portal, so no test touches the network."""
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

ORG = 'org-1'
SITE = 'site-1'


class FakePortal:
    def __init__(self):
        self.login = {'code': 200, 'data': {'organizations': [{'id': ORG, 'name': 'Org'}]}}
        self.error = None
        self.calls = []
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.public_key = key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        ).decode()

    def client(self, **_kwargs):
        return FakeClient(self)

    def answer(self, url):
        self.calls.append(url)
        if self.error is not None:
            raise self.error
        if 'publicKey' in url:
            body = {'data': {'publicKey': self.public_key, 'keyId': 'k'}}
        elif '/login' in url:
            body = self.login
        elif '/session/set' in url:
            body = {'code': 200, 'data': {'accessToken': 'SECRET-TOKEN'}}
        elif '/asset/tree' in url:
            body = {'code': 200, 'data': {'children': [{'tag': 'asset', 'id': SITE, 'name': 'Home'}]}}
        else:
            body = {'data': {SITE: {'measurementPoints': {
                'PUB_SITE.PVOutputPower': {'value': 3.0},
                'ConsPower': {'value': 5.0},
                'PUB_SITE.METERActivePW': {'value': -2.0},
            }}}}
        return SimpleNamespace(
            status_code=200, cookies={}, json=lambda: body, raise_for_status=lambda: None
        )


class FakeClient:
    def __init__(self, portal):
        self._portal = portal

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        pass

    async def aclose(self):
        pass

    async def get(self, url, **_kwargs):
        return self._portal.answer(url)

    async def post(self, url, **_kwargs):
        return self._portal.answer(url)


@pytest.fixture
def portal(monkeypatch):
    fake = FakePortal()
    for module in ('api', 'config_flow', 'crypto'):
        monkeypatch.setattr(f'custom_components.univers_ems.{module}.AsyncClient', fake.client)
    return fake
