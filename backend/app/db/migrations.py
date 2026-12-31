from __future__ import annotations

import asyncpg


# Never edit a step that has shipped: add a new one with the next version number.
MIGRATIONS: list[tuple[int, str, str]] = [
    (
        1,
        'users_and_meetings',
        '''
        CREATE TABLE IF NOT EXISTS users (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            email VARCHAR(255) NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );

        CREATE TABLE IF NOT EXISTS meetings (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            original_filename TEXT NOT NULL,
            storage_provider VARCHAR(32) NOT NULL,
            storage_path TEXT NOT NULL,
            status VARCHAR(32) NOT NULL,
            transcript TEXT,
            transcript_json JSONB,
            summary JSONB,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );

        CREATE INDEX IF NOT EXISTS idx_meetings_user_id_created_at
            ON meetings(user_id, created_at DESC);
        ''',
    ),
]

MIGRATION_LOCK_ID = 8372001


async def apply_migrations(pool: asyncpg.Pool) -> None:
    async with pool.acquire() as conn, conn.transaction():
        # Two workers starting together must not run the same step.
        await conn.execute(f'SELECT pg_advisory_xact_lock({MIGRATION_LOCK_ID})')
        await conn.execute(
            '''
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            '''
        )
        rows = await conn.fetch('SELECT version FROM schema_migrations')
        applied_versions = {row['version'] for row in rows}

        for version, name, sql in MIGRATIONS:
            if version in applied_versions:
                continue
            await conn.execute(sql)
            await conn.execute(
                'INSERT INTO schema_migrations (version, name) VALUES ($1, $2)',
                version,
                name,
            )
