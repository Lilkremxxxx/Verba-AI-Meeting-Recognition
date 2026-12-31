"""Shared fakes. No test here needs the network, a speech model or a database."""
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid4

# app.core.security reads these at import time, so they must exist before any test imports the app.
os.environ['SECRET_KEY'] = 'test-secret'
os.environ['ALGORITHM'] = 'HS256'
os.environ['ACCESS_TOKEN_EXPIRE_MINUTES'] = '30'

import pytest


class FakeConnection:
    """Answers the SQL of the auth endpoints and the migration runner, and records every statement."""

    def __init__(self):
        self.executed = []
        self.applied = {}
        self.users = {}

    @asynccontextmanager
    async def transaction(self):
        yield

    async def execute(self, sql, *args):
        self.executed.append(sql)
        if 'INSERT INTO schema_migrations' in sql:
            version, name = args
            assert version not in self.applied, 'version is the primary key'
            self.applied[version] = name

    async def fetch(self, sql, *args):
        assert 'FROM schema_migrations' in sql
        return [{'version': version} for version in self.applied]

    async def fetchrow(self, sql, *args):
        if sql.startswith('INSERT INTO users'):
            email, password_hash = args
            self.users[email] = {
                'id': uuid4(),
                'email': email,
                'password_hash': password_hash,
                'created_at': datetime.now(timezone.utc),
            }
            return self.users[email]
        assert 'FROM users WHERE email = $1' in sql
        return self.users.get(args[0])


class FakePool:
    def __init__(self):
        self.connection = FakeConnection()
        self.closed = False

    @asynccontextmanager
    async def acquire(self):
        yield self.connection

    async def close(self):
        self.closed = True


@pytest.fixture
def fake_pool():
    return FakePool()
