
import sqlite3
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

DATABASE_PATH = PROJECT_ROOT / "data" / "warehouse.db"
SCHEMA_PATH = PROJECT_ROOT / "warehouse" / "ddl" / "schema.sql"


def initialize_database():
    if not SCHEMA_PATH.exists():
        raise FileNotFoundError(
            f"Schema tidak ditemukan: {SCHEMA_PATH}"
        )

    DATABASE_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    schema_sql = SCHEMA_PATH.read_text(
        encoding="utf-8"
    )

    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(schema_sql)

        tables = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        ).fetchall()

        print("=" * 50)
        print("DATABASE BERHASIL DIINISIALISASI")
        print("=" * 50)
        print(f"Database: {DATABASE_PATH}")
        print("\nDaftar tabel:")

        for table in tables:
            print(f"- {table[0]}")

        print(f"\nJumlah tabel: {len(tables)}")


if __name__ == "__main__":
    initialize_database()
