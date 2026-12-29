from contextlib import contextmanager
import pymysql
import pymysql.cursors
from flask import current_app, g


def get_db_connection():
    """Return a per-request PyMySQL connection using DictCursor and explicit commits."""
    if "db_conn" not in g:
        custom_factory = current_app.config.get("DB_CONNECTION_FACTORY")
        if custom_factory is not None:
            g.db_conn = custom_factory()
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
    return g.db_conn


def close_db_connection(exception=None):
    conn = g.pop("db_conn", None)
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
    """Execute a single parameterised write query and commit immediately."""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            last_id = cur.lastrowid
        conn.commit()
        return last_id
    except Exception:
        conn.rollback()
        raise


@contextmanager
def transaction():
    """Run multiple database operations atomically inside one transaction."""
    conn = get_db_connection()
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
