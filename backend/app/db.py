from __future__ import annotations

from contextlib import contextmanager

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import get_database_url, get_trial_database_url, has_database_config, has_trial_database_config

_pool: ConnectionPool | None = None
_trial_pool: ConnectionPool | None = None


def _make_pool(conninfo: str) -> ConnectionPool:
    return ConnectionPool(
        conninfo=conninfo,
        min_size=1,
        max_size=5,
        kwargs={"autocommit": True, "row_factory": dict_row},
    )


def get_pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        _pool = _make_pool(get_database_url())
    return _pool


def get_trial_pool() -> ConnectionPool:
    global _trial_pool
    if _trial_pool is None:
        _trial_pool = _make_pool(get_trial_database_url())
    return _trial_pool


@contextmanager
def get_trial_connection():
    with get_trial_pool().connection() as connection:
        yield connection


def has_trial_db() -> bool:
    return has_trial_database_config()


def close_trial_pool() -> None:
    global _trial_pool
    if _trial_pool is not None:
        _trial_pool.close()
        _trial_pool = None


@contextmanager
def get_connection():
    with get_pool().connection() as connection:
        yield connection


def has_optional_db() -> bool:
    return has_database_config()


def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None
    close_trial_pool()
