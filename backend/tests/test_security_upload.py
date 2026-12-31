import asyncio
import os
import sys
import uuid
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# app.core.security reads these at import time.
os.environ.setdefault('SECRET_KEY', 'test-secret')
os.environ.setdefault('ALGORITHM', 'HS256')
os.environ.setdefault('ACCESS_TOKEN_EXPIRE_MINUTES', '30')

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.endpoints import meetings, transcripts
from app.api.endpoints.auth import get_current_user
from app.core.settings import settings
from app.db.session import get_db
from app.schemas.user import UserOut
from app.services.storage.base import StorageError
from app.services.storage.local import LocalStorageService
from app.services.stt.phowhisper import resolve_audio_path

USER_ID = uuid.uuid4()
ESCAPING_PATHS = ['../outside.mp3', 'user/../../outside.mp3', '', '.']


class FakeDB:
    def __init__(self):
        self.calls = []

    async def execute(self, sql, *args):
        self.calls.append((sql, args))


@pytest.fixture
def upload_dir(tmp_path, monkeypatch):
    base = tmp_path / 'uploads'
    # Every LocalStorageService() in the app now defaults to the temporary directory.
    monkeypatch.setattr(LocalStorageService.__init__, '__defaults__', (base, 'http://testserver'))
    base.mkdir()
    return base


@pytest.fixture
def db():
    return FakeDB()


@pytest.fixture
def client(upload_dir, db):
    app = FastAPI()
    app.include_router(meetings.router, prefix='/meetings')
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: UserOut(
        id=USER_ID, email='owner@example.com', created_at=datetime(2026, 1, 1)
    )
    return TestClient(app)


def upload(client, filename, content=b'audio-bytes'):
    return client.post(
        '/meetings/upload',
        data={'title': 'Weekly'},
        files={'audio': (filename, content, 'audio/mpeg')},
    )


def stored_files(root):
    return [path for path in root.rglob('*') if path.is_file()]


@pytest.mark.parametrize(
    ('filename', 'display_name'),
    [
        ('../../../evil.mp3', 'evil.mp3'),
        ('..\\..\\..\\evil.mp3', 'evil.mp3'),
        ('/etc/evil.mp3', 'evil.mp3'),
        ('Họp tuần 1.WAV', 'Họp tuần 1.WAV'),
    ],
)
def test_upload_stores_under_server_generated_name(client, db, tmp_path, upload_dir, filename, display_name):
    response = upload(client, filename)

    assert response.status_code == 200
    data = response.json()['data']
    _, args = db.calls[0]
    original_filename, storage_path = args[3], args[5]
    extension = display_name[-3:].lower()
    assert storage_path == f"{USER_ID}/{data['id']}/audio.{extension}"
    assert original_filename == data['filename'] == display_name
    assert stored_files(tmp_path) == [upload_dir / storage_path]
    assert (upload_dir / storage_path).read_bytes() == b'audio-bytes'


def test_display_name_drops_control_and_bidi_characters():
    assert meetings.clean_filename('a\x00b\r\n\x1b[31m\u202e.mp3') == 'ab[31m.mp3'


def test_extension_allow_list_is_kept(client, db, tmp_path):
    assert upload(client, 'notes.exe').status_code == 422
    assert db.calls == []
    assert stored_files(tmp_path) == []


@pytest.mark.parametrize('path', ESCAPING_PATHS)
def test_storage_refuses_paths_outside_its_directory(tmp_path, upload_dir, path):
    outside = tmp_path / 'outside.mp3'
    outside.write_bytes(b'keep')
    storage = LocalStorageService()

    for operation in (storage.resolve, storage.exists, storage.delete, resolve_audio_path):
        with pytest.raises(StorageError):
            operation(path)
    with outside.open('rb') as source, pytest.raises(StorageError):
        storage.save_file(source, path, max_bytes=100)
    assert outside.read_bytes() == b'keep'


def test_storage_refuses_absolute_path(tmp_path, upload_dir):
    outside = tmp_path / 'outside.mp3'
    outside.write_bytes(b'keep')

    with pytest.raises(StorageError):
        LocalStorageService().delete(str(outside))
    assert outside.exists()


def test_old_style_paths_still_work(upload_dir):
    storage_path = f'{USER_ID}/{uuid.uuid4()}/Họp tuần 1.mp3'
    recording = upload_dir / storage_path
    recording.parent.mkdir(parents=True)
    recording.write_bytes(b'old')
    storage = LocalStorageService()

    assert storage.exists(storage_path)
    assert Path(resolve_audio_path(storage_path)).read_bytes() == b'old'
    assert storage.delete(storage_path)
    assert not recording.exists()


def test_transcribing_an_escaping_path_marks_the_meeting_failed(upload_dir, db, monkeypatch):
    class FakePool:
        @asynccontextmanager
        async def acquire(self):
            yield db

    monkeypatch.setattr(transcripts, 'get_pool', FakePool)

    with pytest.raises(StorageError):
        asyncio.run(transcripts.process_transcription('m1', '../outside.mp3', 'vi'))
    assert db.calls[-1][1] == ('FAILED', 'm1')


class RecordingSource:
    def __init__(self, chunks):
        self.chunks = list(chunks)
        self.sizes = []

    def read(self, size=-1):
        self.sizes.append(size)
        chunk = self.chunks.pop(0) if self.chunks else b''
        if isinstance(chunk, Exception):
            raise chunk
        return chunk


def test_upload_at_the_limit_is_accepted(client, monkeypatch):
    monkeypatch.setattr(meetings, 'settings', replace(settings, max_upload_bytes=1000))

    response = upload(client, 'a.mp3', b'x' * 1000)

    assert response.status_code == 200
    assert response.json()['data']['size'] == 1000


def test_upload_over_the_limit_is_refused_and_leaves_no_file(client, db, tmp_path, monkeypatch):
    monkeypatch.setattr(meetings, 'settings', replace(settings, max_upload_bytes=1000))

    response = upload(client, 'a.mp3', b'x' * 1001)

    assert response.status_code == 413
    assert db.calls == []
    assert stored_files(tmp_path) == []


def test_storage_stops_reading_and_deletes_the_partial_file(tmp_path, upload_dir):
    source = RecordingSource([b'x' * 60, b'x' * 60, b'x' * 60])

    with pytest.raises(StorageError):
        LocalStorageService().save_file(source, 'user/meeting/audio.mp3', max_bytes=100)
    assert len(source.sizes) == 2
    assert all(0 < size <= 1024 * 1024 for size in source.sizes)
    assert stored_files(tmp_path) == []


def test_storage_deletes_the_partial_file_when_the_copy_fails(tmp_path, upload_dir):
    source = RecordingSource([b'x' * 60, OSError('disk full')])

    with pytest.raises(StorageError):
        LocalStorageService().save_file(source, 'user/meeting/audio.mp3', max_bytes=100)
    assert stored_files(tmp_path) == []


def test_endless_request_body_is_cut_off(client, db, tmp_path, monkeypatch):
    monkeypatch.setattr(meetings, 'settings', replace(settings, max_upload_bytes=1000))
    head = (
        b'--b\r\nContent-Disposition: form-data; name="audio"; filename="a.mp3"\r\n'
        b'Content-Type: audio/mpeg\r\n\r\n'
    )
    received = 0
    sent = []

    async def receive():
        nonlocal received
        body = b'x' * 65536 if received else head
        received += len(body)
        assert received < 10 * 1024 * 1024, 'the server keeps reading past the limit'
        return {'type': 'http.request', 'body': body, 'more_body': True}

    async def send(message):
        sent.append(message)

    scope = {
        'type': 'http',
        'asgi': {'version': '3.0'},
        'http_version': '1.1',
        'method': 'POST',
        'scheme': 'http',
        'path': '/meetings/upload',
        'raw_path': b'/meetings/upload',
        'root_path': '',
        'query_string': b'',
        'headers': [(b'content-type', b'multipart/form-data; boundary=b')],
        'client': ('testclient', 1),
        'server': ('testserver', 80),
    }
    asyncio.run(client.app(scope, receive, send))

    assert sent[0]['status'] == 413
    assert db.calls == []
    assert stored_files(tmp_path) == []
