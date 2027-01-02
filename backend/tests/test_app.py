import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db import session
from app.db.migrations import MIGRATIONS
from app.main import app

CREDENTIALS = {'email': 'user@example.com', 'password': 'correct horse'}


@pytest.fixture
def client(monkeypatch, fake_pool):
    monkeypatch.setattr(session, '_pool', fake_pool)
    with TestClient(app) as test_client:
        yield test_client


def register(client):
    return client.post('/auth/register', json=CREDENTIALS)


def login(client, password=CREDENTIALS['password']):
    return client.post(
        '/auth/login', data={'username': CREDENTIALS['email'], 'password': password}
    )


def test_startup_applies_migrations_and_shutdown_closes_the_pool(monkeypatch, fake_pool):
    monkeypatch.setattr(session, '_pool', fake_pool)
    with TestClient(app) as client:
        assert len(fake_pool.connection.applied) == len(MIGRATIONS)
        response = client.get('/health')
        assert (response.status_code, response.json()) == (200, {'status': 'ok'})
    assert fake_pool.closed


def test_register_login_and_me(client, fake_pool):
    registered = register(client)
    assert registered.status_code == 200
    assert 'password' not in registered.text
    stored = fake_pool.connection.users[CREDENTIALS['email']]['password_hash']
    assert stored.startswith('$argon2')

    token = login(client).json()['access_token']
    me = client.get('/auth/me', headers={'Authorization': f'Bearer {token}'})
    assert me.status_code == 200
    assert me.json() == registered.json()


def test_duplicate_email_is_rejected(client):
    register(client)
    assert register(client).status_code == 400


def test_wrong_password_and_unknown_user_are_rejected(client):
    assert login(client).status_code == 401
    register(client)
    assert login(client, password='wrong').status_code == 401


@pytest.mark.parametrize('headers', [{}, {'Authorization': 'Bearer not-a-token'}])
def test_protected_route_needs_a_valid_token(client, headers):
    assert client.get('/meetings/', headers=headers).status_code == 401


def test_missing_secret_key_stops_startup_with_a_clear_message():
    # An empty value also stops load_dotenv from filling it in from a local .env.
    result = subprocess.run(
        [sys.executable, '-c', 'import app.core.security'],
        cwd=Path(__file__).resolve().parents[1],
        env={**os.environ, 'SECRET_KEY': ''},
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert 'SECRET_KEY is not set' in result.stderr


@pytest.mark.parametrize(
    'segments',
    [
        [],
        [{'start': -1, 'end': 1, 'text': 'a'}],
        [{'start': 0, 'end': 1, 'text': ''}],
        [{'start': 0, 'end': 1, 'text': 'a' * 5_001}],
        [{'start': 0, 'end': 1, 'text': 'a'}] * 20_001,
    ],
)
def test_a_transcript_from_the_browser_is_checked(client, segments):
    register(client)
    headers = {'Authorization': f"Bearer {login(client).json()['access_token']}"}
    url = '/meetings/8c1f0c1e-0000-4000-8000-000000000000/transcript'
    assert client.put(url, json={'segments': segments}).status_code == 401
    assert client.put(url, json={'segments': segments}, headers=headers).status_code == 422
