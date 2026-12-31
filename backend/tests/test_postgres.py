"""Runs every SQL statement of the API against a real Postgres.

Needs an empty database reachable through the PG_* variables. CI provides one; elsewhere set
VERBA_TEST_POSTGRES=1 yourself, otherwise the file is skipped.
"""
import asyncio
import io
import os
import wave

import asyncpg
import pytest
from fastapi.testclient import TestClient

from app.api.endpoints import transcripts
from app.core.settings import settings
from app.db.migrations import MIGRATIONS, apply_migrations
from app.main import app

pytestmark = pytest.mark.skipif(
    os.getenv('VERBA_TEST_POSTGRES') != '1', reason='VERBA_TEST_POSTGRES is not set'
)


async def with_pool(action):
    async with asyncpg.create_pool(
        host=settings.pg_host,
        port=settings.pg_port,
        database=settings.pg_dbname,
        user=settings.pg_user,
        password=settings.pg_password,
        min_size=2,
    ) as pool:
        return await action(pool)


def test_migrations_can_run_again():
    async def action(pool):
        # Two at once: only one may apply the steps.
        await asyncio.gather(apply_migrations(pool), apply_migrations(pool))
        # Forget the history, so the SQL itself runs a second time over existing tables.
        await pool.execute('DELETE FROM schema_migrations')
        await apply_migrations(pool)
        return await pool.fetch('SELECT version, name FROM schema_migrations ORDER BY version')

    rows = asyncio.run(with_pool(action))
    assert [tuple(row) for row in rows] == [(version, name) for version, name, _ in MIGRATIONS]


def wav_file():
    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(b'\x00\x00' * 1600)
    return buffer.getvalue()


def test_meeting_lifecycle(monkeypatch):
    monkeypatch.setattr(
        transcripts,
        'transcribe_file',
        lambda path, language: {
            'text': 'xin chào',
            'segments': [{'start': 0.0, 'end': 1.0, 'speaker': None, 'text': 'xin chào'}],
        },
    )
    credentials = {'email': 'user@example.com', 'password': 'correct horse'}
    summary = {'summary': 'Tóm tắt', 'decisions': ['A'], 'tasks': [], 'deadlines': []}

    with TestClient(app) as client:
        assert client.get('/health').json() == {'status': 'ok'}
        assert client.post('/auth/register', json=credentials).status_code == 200
        token = client.post(
            '/auth/login',
            data={'username': credentials['email'], 'password': credentials['password']},
        ).json()['access_token']
        client.headers['Authorization'] = f'Bearer {token}'

        upload = client.post(
            '/meetings/upload',
            data={'title': 'Họp tuần'},
            files={'audio': ('meeting.wav', wav_file(), 'audio/wav')},
        )
        assert upload.status_code == 200, upload.text
        [meeting] = client.get('/meetings/').json()
        assert (meeting['title'], meeting['status']) == ('Họp tuần', 'QUEUED')
        url = f"/meetings/{meeting['id']}"
        assert client.get(url).status_code == 200

        assert client.post(f'{url}/transcribe', json={}).status_code == 200
        transcript = client.get(f'{url}/transcript').json()
        assert (transcript['status'], transcript['segments'][0]['text']) == ('DONE', 'xin chào')
        edited = client.patch(
            f'{url}/transcript', json={'edits': [{'index': 0, 'text': 'chào bạn'}]}
        )
        assert edited.status_code == 200
        assert client.get(f'{url}/transcript').json()['segments'][0]['text'] == 'chào bạn'

        assert client.patch(f'{url}/summary', json=summary).status_code == 200
        assert client.get(f'{url}/summary').json() == summary

        assert client.delete(url).status_code == 200
        assert client.get(url).status_code == 404
