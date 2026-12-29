"""One-time copy of KOIVALE data from local MariaDB to Supabase PostgreSQL.

Run from the project root after creating the target with sql/schema_postgres.sql.
The script never creates/drops tables and refuses to import if any target table
already contains rows.
"""

from __future__ import annotations

import os
import sys
from typing import Any

import pymysql
import pymysql.cursors
import psycopg
from psycopg import sql
from dotenv import load_dotenv


TABLES_IN_IMPORT_ORDER = (
    "users",
    "tanks",
    "species",
    "batches",
    "mortality_records",
    "stock_adjustments",
    "enquiries",
    "enquiry_items",
    "quotations",
    "quotation_items",
    "contact_messages",
)

POSTGRES_SCHEMA = "public"
FETCH_SIZE = 1000


class TargetNotEmptyError(Exception):
    """Raised when an import could overwrite or mix with target data."""


def mysql_connection() -> pymysql.connections.Connection:
    """Connect to the existing local database using MYSQL_* settings."""
    return pymysql.connect(
        host=os.getenv("MYSQL_HOST", "127.0.0.1"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "koivale_flask"),
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
        connect_timeout=10,
    )


def source_row_counts(conn: pymysql.connections.Connection) -> dict[str, int]:
    counts: dict[str, int] = {}
    with conn.cursor() as cursor:
        for table in TABLES_IN_IMPORT_ORDER:
            # Table names are fixed constants, never user-provided input.
            cursor.execute(f"SELECT COUNT(*) AS row_count FROM `{table}`")
            counts[table] = int(cursor.fetchone()["row_count"])
    return counts


def target_row_counts(conn: psycopg.Connection[Any]) -> dict[str, int]:
    counts: dict[str, int] = {}
    with conn.cursor() as cursor:
        for table in TABLES_IN_IMPORT_ORDER:
            statement = sql.SQL("SELECT COUNT(*) FROM {}.{}").format(
                sql.Identifier(POSTGRES_SCHEMA), sql.Identifier(table)
            )
            cursor.execute(statement)
            counts[table] = int(cursor.fetchone()[0])
    return counts


def lock_target_tables(conn: psycopg.Connection[Any]) -> None:
    """Prevent concurrent writes between the empty check and transaction commit."""
    tables = sql.SQL(", ").join(
        sql.SQL("{}.{}").format(
            sql.Identifier(POSTGRES_SCHEMA), sql.Identifier(table)
        )
        for table in TABLES_IN_IMPORT_ORDER
    )
    with conn.cursor() as cursor:
        cursor.execute(sql.SQL("LOCK TABLE {} IN SHARE ROW EXCLUSIVE MODE").format(tables))


def print_counts(label: str, counts: dict[str, int]) -> None:
    print(label)
    for table in TABLES_IN_IMPORT_ORDER:
        print(f"  {table}: {counts[table]}")


def copy_table(
    source: pymysql.connections.Connection,
    target: psycopg.Connection[Any],
    table: str,
) -> int:
    """Copy one table, retaining source column names, values and IDs."""
    with source.cursor() as source_cursor, target.cursor() as target_cursor:
        source_cursor.execute(f"SELECT * FROM `{table}`")
        columns = tuple(item[0] for item in source_cursor.description)
        if not columns:
            raise RuntimeError(f"Could not read column metadata for table {table}.")

        insert_statement = sql.SQL("INSERT INTO {}.{} ({}) VALUES ({})").format(
            sql.Identifier(POSTGRES_SCHEMA),
            sql.Identifier(table),
            sql.SQL(", ").join(sql.Identifier(column) for column in columns),
            sql.SQL(", ").join(sql.Placeholder() for _ in columns),
        )

        inserted = 0
        while True:
            rows = source_cursor.fetchmany(FETCH_SIZE)
            if not rows:
                break
            values = [tuple(row[column] for column in columns) for row in rows]
            target_cursor.executemany(insert_statement, values)
            inserted += len(values)
        return inserted


def reset_identity_sequences(target: psycopg.Connection[Any]) -> None:
    """Set each identity sequence so the next generated ID follows imported IDs."""
    with target.cursor() as cursor:
        for table in TABLES_IN_IMPORT_ORDER:
            qualified_table = f"{POSTGRES_SCHEMA}.{table}"
            cursor.execute(
                "SELECT pg_get_serial_sequence(%s, 'id')",
                (qualified_table,),
            )
            sequence_name = cursor.fetchone()[0]
            if sequence_name is None:
                raise RuntimeError(f"No identity sequence found for {qualified_table}.")

            max_id_query = sql.SQL("SELECT MAX(id) FROM {}.{}").format(
                sql.Identifier(POSTGRES_SCHEMA), sql.Identifier(table)
            )
            cursor.execute(max_id_query)
            max_id = cursor.fetchone()[0]

            # For an empty table, is_called=false makes its next generated ID 1.
            cursor.execute(
                "SELECT setval(%s::regclass, %s, %s)",
                (sequence_name, max_id if max_id is not None else 1, max_id is not None),
            )


def migrate() -> None:
    load_dotenv()
    database_url = os.getenv("SUPABASE_DATABASE_URL")
    if not database_url:
        raise RuntimeError("SUPABASE_DATABASE_URL is not set.")

    # Open the source read transaction so the count and copied rows share a
    # consistent MariaDB snapshot under its normal InnoDB isolation settings.
    # MySQL TIMESTAMP values are returned in the session timezone; UTC ensures
    # they reach PostgreSQL's timezone-free TIMESTAMP columns as UTC clock values.
    with mysql_connection() as source:
        with source.cursor() as cursor:
            cursor.execute("SET time_zone = '+00:00'")
        source.begin()
        source_counts = source_row_counts(source)

        # The connection context owns the import transaction. It commits on
        # successful exit and rolls back if copying or sequence reset fails.
        with psycopg.connect(database_url, connect_timeout=15) as target:
            lock_target_tables(target)
            existing_counts = target_row_counts(target)
            print_counts("Source row counts:", source_counts)
            print_counts("Target row counts before import:", existing_counts)

            populated = {name: count for name, count in existing_counts.items() if count > 0}
            if populated:
                tables = ", ".join(populated)
                raise TargetNotEmptyError(
                    "Target tables already contain records; no data was imported. "
                    f"Non-empty tables: {tables}"
                )

            for table in TABLES_IN_IMPORT_ORDER:
                inserted = copy_table(source, target, table)
                if inserted != source_counts[table]:
                    raise RuntimeError(
                        f"Source count changed for {table}; expected "
                        f"{source_counts[table]}, copied {inserted}."
                    )

            reset_identity_sequences(target)

        # The import connection has exited successfully, so the transaction is
        # committed. Verify from a fresh connection before reporting success.
        with psycopg.connect(database_url, connect_timeout=15) as verify_target:
            final_counts = target_row_counts(verify_target)

        print_counts("Target row counts after committed import:", final_counts)
        mismatches = [
            table
            for table in TABLES_IN_IMPORT_ORDER
            if final_counts[table] != source_counts[table]
        ]
        if mismatches:
            raise RuntimeError(
                "Post-import row count verification failed for: "
                + ", ".join(mismatches)
            )


def main() -> int:
    try:
        migrate()
    except TargetNotEmptyError as exc:
        print(f"Stopped safely: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        # Deliberately omit exception text because third-party connection errors
        # can include connection details. Never print passwords or URLs.
        print(
            "Migration did not complete successfully "
            f"(error type: {type(exc).__name__}). No success was reported; "
            "copy or commit failures roll back the PostgreSQL import transaction.",
            file=sys.stderr,
        )
        return 1

    print("Migration completed and row counts match.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
