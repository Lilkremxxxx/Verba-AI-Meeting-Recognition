import os
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# app.core.security reads these at import time.
os.environ.setdefault('SECRET_KEY', 'test-secret')
os.environ.setdefault('ALGORITHM', 'HS256')
os.environ.setdefault('ACCESS_TOKEN_EXPIRE_MINUTES', '30')

from fastapi.testclient import TestClient
from jose import jwt
from starlette.routing import Mount

from app.core.security import ALGORITHM, create_access_token
from app.db.session import get_db
from app.main import app
from app.services.storage.local import LocalStorageService

AUDIO = bytes(range(256)) * 8
OWNER = {'id': uuid.uuid4(), 'email': 'owner@example.com', 'created_at': datetime(2026, 1, 1)}
STRANGER = {'id': uuid.uuid4(), 'email': 'stranger@example.com', 'created_at': datetime(2026, 1, 1)}
MEETING_ID = str(uuid.uuid4())


class FakeDB:
    def __init__(self, storage_path):
        self.meeting = {
            'id': MEETING_ID,
            'user_id': OWNER['id'],
            'title': 'Weekly',
            'status': 'QUEUED',
            'original_filename': 'weekly.mp3',
            'storage_path': storage_path,
            'created_at': datetime(2026, 1, 1),
        }

    async def fetchrow(self, sql, *args):
        if 'FROM users' in sql:
            return next((user for user in (OWNER, STRANGER) if user['email'] == args[0]), None)
        assert 'user_id = $2' in sql
        return self.meeting if args == (MEETING_ID, OWNER['id']) else None


@pytest.fixture
def upload_dir(tmp_path, monkeypatch):
    base = tmp_path / 'uploads'
    # Every LocalStorageService() in the app now defaults to the temporary directory.
    monkeypatch.setattr(LocalStorageService.__init__, '__defaults__', (base, 'http://testserver'))
    base.mkdir()
    return base


# The second name is what rows created before server-generated names look like.
@pytest.fixture(params=['audio.mp3', 'Họp tuần 1.mp3'])
def storage_path(request, upload_dir):
    path = f"{OWNER['id']}/{MEETING_ID}/{request.param}"
    (upload_dir / path).parent.mkdir(parents=True)
    (upload_dir / path).write_bytes(AUDIO)
    return path


@pytest.fixture
def client(storage_path):
    app.dependency_overrides[get_db] = lambda: FakeDB(storage_path)
    yield TestClient(app)
    app.dependency_overrides.clear()


def login(user):
    return {'Authorization': f"Bearer {create_access_token({'sub': user['email']})}"}


def issue_link(client):
    response = client.get(f'/meetings/{MEETING_ID}', headers=login(OWNER))
    assert response.status_code == 200
    return urlsplit(response.json()['audioUrl']).path


def test_owner_can_play_and_seek_without_a_header(client):
    link = issue_link(client)

    full = client.get(link)
    part = client.get(link, headers={'Range': 'bytes=1000-1099'})

    assert (full.status_code, full.content) == (200, AUDIO)
    assert full.headers['accept-ranges'] == 'bytes'
    assert full.headers['cache-control'] == 'private'
    assert (part.status_code, part.content) == (206, AUDIO[1000:1100])
    assert part.headers['content-range'] == f'bytes 1000-1099/{len(AUDIO)}'


def test_link_outlives_a_90_minute_recording_but_not_the_day(client):
    claims = jwt.get_unverified_claims(issue_link(client).rsplit('/', 1)[1])

    lifetime = claims['exp'] - datetime.now().timestamp()
    assert 2 * 3600 < lifetime <= 3 * 3600


def test_link_is_not_issued_without_login(client):
    assert client.get(f'/meetings/{MEETING_ID}').status_code == 401


def test_link_is_not_issued_for_another_users_recording(client):
    assert client.get(f'/meetings/{MEETING_ID}', headers=login(STRANGER)).status_code == 404


@pytest.mark.parametrize('user', [None, STRANGER, OWNER])
def test_storage_path_is_not_a_public_url(client, storage_path, user):
    headers = login(user) if user else {}
    assert client.get(f'/media/{storage_path}', headers=headers).status_code == 404


def test_app_mounts_no_static_directory():
    assert [route.path for route in app.routes if isinstance(route, Mount)] == []


def test_expired_link_is_refused(client, storage_path):
    token = create_access_token({'media': storage_path}, timedelta(seconds=-1))
    assert client.get(f'/media/{token}').status_code == 403


def test_tampered_link_is_refused(client, storage_path):
    head, payload, signature = issue_link(client).rsplit('/', 1)[1].split('.')
    other_payload = create_access_token({'media': 'someone/else/audio.mp3'}).split('.')[1]
    other_key = jwt.encode({'media': storage_path}, 'other-secret', algorithm=ALGORITHM)

    for token in (
        f'{head}.{other_payload}.{signature}',
        f'{head}.{payload}.{signature[::-1]}',
        f'{head}.{payload}.',
        other_key,
        'not-a-token',
    ):
        assert client.get(f'/media/{token}').status_code == 403


def test_login_token_and_media_link_are_not_interchangeable(client):
    login_token = login(OWNER)['Authorization'].split()[1]
    media_token = issue_link(client).rsplit('/', 1)[1]

    assert client.get(f'/media/{login_token}').status_code == 403
    response = client.get('/auth/me', headers={'Authorization': f'Bearer {media_token}'})
    assert response.status_code == 401


@pytest.mark.parametrize('path', ['../secret.txt', 'a/../../secret.txt', '.', 'absolute'])
def test_signed_path_outside_the_upload_directory_is_refused(client, tmp_path, path):
    secret = tmp_path / 'secret.txt'
    secret.write_text('secret')
    token = create_access_token({'media': str(secret) if path == 'absolute' else path})

    assert client.get(f'/media/{token}').status_code == 403


@pytest.mark.parametrize('path', ['../secret.txt', '..%2fsecret.txt', '%2e%2e/secret.txt', '..%5csecret.txt'])
def test_traversal_in_the_url_is_refused(client, tmp_path, path):
    (tmp_path / 'secret.txt').write_text('secret')

    assert client.get(f'/media/{path}').status_code in (403, 404)


def test_link_stops_working_when_the_recording_is_deleted(client, storage_path):
    link = issue_link(client)
    LocalStorageService().delete(storage_path)

    assert client.get(link).status_code == 404
