import asyncio
import re

from app.db.migrations import MIGRATIONS, apply_migrations


def all_statements():
    return [
        statement.strip()
        for _, _, sql in MIGRATIONS
        for statement in sql.split(';')
        if statement.strip()
    ]


def test_versions_count_up_from_one_and_names_are_unique():
    assert [version for version, _, _ in MIGRATIONS] == list(range(1, len(MIGRATIONS) + 1))
    names = [name for _, name, _ in MIGRATIONS]
    assert len(set(names)) == len(names)


def test_every_create_statement_can_be_repeated():
    creates = [s for s in all_statements() if s.upper().startswith('CREATE')]
    assert creates
    for statement in creates:
        assert re.match(r'CREATE (TABLE|INDEX) IF NOT EXISTS ', statement), statement


def test_users_id_has_a_default_because_register_does_not_send_one():
    users = next(s for s in all_statements() if 'EXISTS users' in s)
    assert re.search(r'\bid UUID PRIMARY KEY DEFAULT gen_random_uuid\(\)', users)


def test_each_step_runs_once(fake_pool):
    conn = fake_pool.connection

    asyncio.run(apply_migrations(fake_pool))
    assert conn.applied == {version: name for version, name, _ in MIGRATIONS}
    assert [sql for _, _, sql in MIGRATIONS if sql in conn.executed] == [sql for _, _, sql in MIGRATIONS]

    conn.executed.clear()
    asyncio.run(apply_migrations(fake_pool))
    assert not [sql for _, _, sql in MIGRATIONS if sql in conn.executed]


def test_runner_takes_a_lock_before_reading_applied_versions(fake_pool):
    asyncio.run(apply_migrations(fake_pool))
    assert 'pg_advisory_xact_lock' in fake_pool.connection.executed[0]
