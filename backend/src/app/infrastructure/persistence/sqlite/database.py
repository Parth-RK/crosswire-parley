"""aiosqlite connection management, WAL pragmas, and schema migration runner."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Self

import aiosqlite

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
SCHEMA_VERSION = 5

_MEMORY_MIGRATION_COLUMNS: tuple[tuple[str, str], ...] = (
    ("wins", "INTEGER NOT NULL DEFAULT 0"),
    ("last_call_sid", "TEXT"),
    ("last_story_id", "TEXT"),
    ("last_lead_id", "TEXT"),
    ("last_verdict_code", "TEXT"),
    ("last_intel_released", "INTEGER NOT NULL DEFAULT 0"),
    ("last_intel_verified", "INTEGER NOT NULL DEFAULT 0"),
    ("last_call_ended_at", "TEXT"),
)


class Database:
    """Thin async wrapper around one aiosqlite connection."""

    def __init__(
        self, path: str | Path, schema_path: str | Path | None = None
    ) -> None:
        self._path = Path(path)
        self._schema_path = Path(schema_path) if schema_path else SCHEMA_PATH
        self._conn: aiosqlite.Connection | None = None
        self._lock = asyncio.Lock()

    @property
    def path(self) -> Path:
        return self._path

    @property
    def connection(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError(
                "Database is not connected; call await db.connect() first"
            )
        return self._conn

    @property
    def is_connected(self) -> bool:
        return self._conn is not None

    async def connect(self) -> Self:
        """Open the database, apply WAL pragmas, and run schema migrations."""
        async with self._lock:
            if self._conn is not None:
                return self

            if str(self._path) != ":memory:":
                self._path.parent.mkdir(parents=True, exist_ok=True)

            conn = await aiosqlite.connect(self._path)
            try:
                conn.row_factory = aiosqlite.Row
                await conn.execute("PRAGMA journal_mode=WAL")
                await conn.execute("PRAGMA synchronous=NORMAL")
                await conn.execute("PRAGMA busy_timeout=5000")
                await conn.execute("PRAGMA foreign_keys=ON")
                await conn.executescript(
                    self._schema_path.read_text(encoding="utf-8")
                )
                await self._run_migrations(conn)
                await conn.commit()
            except Exception:
                await conn.close()
                raise

            self._conn = conn
        return self

    async def _run_migrations(self, conn: aiosqlite.Connection) -> None:
        """Ensure legacy v1-v3 databases receive additive columns cleanly."""
        async with conn.execute("PRAGMA table_info(call_sessions)") as cursor:
            session_cols = {row[1] for row in await cursor.fetchall()}
        if "chapter_id" not in session_cols:
            await conn.execute(
                "ALTER TABLE call_sessions ADD COLUMN chapter_id TEXT NOT NULL DEFAULT 'the_broker'"
            )

        async with conn.execute("PRAGMA table_info(caller_chapter_memory)") as cursor:
            memory_cols = {row[1] for row in await cursor.fetchall()}
        for col_name, col_ddl in _MEMORY_MIGRATION_COLUMNS:
            if col_name not in memory_cols:
                await conn.execute(
                    f"ALTER TABLE caller_chapter_memory ADD COLUMN {col_name} {col_ddl}"
                )

        await conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    async def close(self) -> None:
        async with self._lock:
            if self._conn is not None:
                await self._conn.close()
                self._conn = None

    async def execute(
        self, sql: str, params: Iterable[Any] = ()
    ) -> aiosqlite.Cursor:
        return await self.connection.execute(sql, tuple(params))

    async def executemany(
        self, sql: str, params_seq: Iterable[Iterable[Any]]
    ) -> aiosqlite.Cursor:
        return await self.connection.executemany(
            sql, [tuple(params) for params in params_seq]
        )

    async def executescript(self, sql: str) -> None:
        await self.connection.executescript(sql)

    async def fetchone(
        self, sql: str, params: Iterable[Any] = ()
    ) -> aiosqlite.Row | None:
        async with self.connection.execute(sql, tuple(params)) as cursor:
            return await cursor.fetchone()

    async def fetchall(
        self, sql: str, params: Iterable[Any] = ()
    ) -> list[aiosqlite.Row]:
        async with self.connection.execute(sql, tuple(params)) as cursor:
            return list(await cursor.fetchall())

    async def commit(self) -> None:
        async with self._lock:
            await self.connection.commit()

    @asynccontextmanager
    async def read(self) -> AsyncIterator[None]:
        """Serialize reads against open transactions on the shared connection."""
        async with self._lock:
            yield

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[None]:
        """Serialize multi-statement writes and roll back on error/cancel."""
        async with self._lock:
            try:
                yield
            except BaseException:
                await self.connection.rollback()
                raise
            await self.connection.commit()

    async def __aenter__(self) -> Self:
        return await self.connect()

    async def __aexit__(self, *exc_info: object) -> None:
        await self.close()
