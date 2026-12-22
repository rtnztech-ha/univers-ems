from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives import serialization
from httpx import AsyncClient
import asyncio
import base64


async def fetch_public_key():
    url = 'https://app-portal-eu2.envisioniot.com/app-portal/v1/encrypt/publicKey'
    # Constructing AsyncClient loads the SSL trust store from disk, which blocks -
    # keep it off the event loop, then close it via the context manager.
    client = await asyncio.to_thread(AsyncClient, timeout=10.0)
    async with client:
        response = await client.get(url)
        response.raise_for_status()
        data = response.json()['data']
        return data['publicKey'], data['keyId']


def rsa_encrypt(text: str, public_key_pem: str) -> str:
    public_key = serialization.load_pem_public_key(public_key_pem.encode('utf-8'))
    encrypted = public_key.encrypt(
        text.encode('utf-8'),
        padding.PKCS1v15()
    )
    return base64.b64encode(encrypted).decode('utf-8')


async def build_encrypted_login_payload(username: str, password: str):
    public_key_pem, key_id = await fetch_public_key()
    return {
        # The portal expects the account plain base64-encoded, NOT RSA-encrypted -
        # only the password is RSA-encrypted. Sending an RSA-encrypted account is
        # rejected with "The user name or password is wrong."
        'account': base64.b64encode(username.encode('utf-8')).decode('utf-8'),
        'password': rsa_encrypt(password, public_key_pem),
        'keyId': key_id
    }
