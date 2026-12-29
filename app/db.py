from contextlib import contextmanager
import re

import pymysql
import pymysql.cursors
import psycopg
from psycopg.rows import dict_row
from flask import current_app, g


def _is_insert(sql):
    return isinstance(sql, str) and re.match(r"^\s*INSERT\s+INTO\b", sql, re.IGNORECASE) is not None


def _with_returning_id(statement):
    """Add PostgreSQL's generated-ID retrieval to an ordinary INSERT."""
    clean_statement = statement.rstrip().rstrip(";")
    if re.search(r"\bRETURNING\b", clean_statement, re.IGNORECASE):
        return clean_statement
    return f"{clean_statement} RETURNING id"


class _PostgresCursorCompat:
    """Small cursor adapter preserving the routes' PyMySQL lastrowid usage."""

    def __init__(self, cursor):
        self._cursor = cursor
        self.lastrowid = None

    def execute(self, statement, params=None, **kwargs):
        self.lastrowid = None
        is_insert = _is_insert(statement)
        if is_insert:
            statement = _with_returning_id(statement)

        if params is None:
            self._cursor.execute(statement, **kwargs)
        else:
            self._cursor.execute(statement, params, **kwargs)

        if is_insert:
            row = self._cursor.fetchone()
            if row is not None:
                self.lastrowid = row.get("id") if isinstance(row, dict) else row[0]
        return self

    def __getattr__(self, name):
        return getattr(self._cursor, name)

    def close(self):
        self._cursor.close()


def get_db_connection():
    """Return one per-request PostgreSQL or local MySQL connection."""
    if "db_conn" not in g:
        custom_factory = current_app.config.get("DB_CONNECTION_FACTORY")
        if custom_factory is not None:
            g.db_conn = custom_factory()
            g.db_backend = "custom"
        elif current_app.config.get("SUPABASE_DATABASE_URL"):
            g.db_conn = psycopg.connect(
                current_app.config["SUPABASE_DATABASE_URL"],
                row_factory=dict_row,
                connect_timeout=5,
            )
            g.db_backend = "postgres"
        else:
            g.db_conn = pymysql.connect(
                host=current_app.config["MYSQL_HOST"],
                port=current_app.config["MYSQL_PORT"],
                user=current_app.config["MYSQL_USER"],
                password=current_app.config["MYSQL_PASSWORD"],
                database=current_app.config["MYSQL_DATABASE"],
                charset="utf8mb4",
                cursorclass=pymysql.cursors.DictCursor,
                autocommit=False,
                connect_timeout=5,
            )
            g.db_backend = "mysql"
    return g.db_conn


def close_db_connection(exception=None):
    conn = g.pop("db_conn", None)
    g.pop("db_backend", None)
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass


def query_all(sql, params=()):
    """Execute a parameterised SELECT query and return a list of dicts."""
    conn = get_db_connection()
    with conn.cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()
    return list(rows) if rows else []


def query_one(sql, params=()):
    """Execute a parameterised SELECT query and return a single dict or None."""
    conn = get_db_connection()
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def execute(sql, params=()):
    """Execute one parameterised write and commit; return an inserted ID if present."""
    conn = get_db_connection()
    is_postgres = g.get("db_backend") == "postgres"
    try:
        with conn.cursor() as raw_cursor:
            cur = _PostgresCursorCompat(raw_cursor) if is_postgres else raw_cursor
            cur.execute(sql, params)
            last_id = cur.lastrowid if is_postgres else raw_cursor.lastrowid
        conn.commit()
        return last_id
    except Exception:
        conn.rollback()
        raise


@contextmanager
def transaction():
    """Run multiple database operations atomically for either backend."""
    conn = get_db_connection()
    if g.get("db_backend") == "postgres":
        # PostgreSQL starts a transaction for reads too. End any earlier
        # request-local read transaction so this block owns a real transaction
        # and commits the route's writes when the context exits successfully.
        conn.commit()
        cur = _PostgresCursorCompat(conn.cursor())
        try:
            with conn.transaction():
                yield cur
        finally:
            cur.close()
        return

    cur = conn.cursor()
    try:
        conn.begin()
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
