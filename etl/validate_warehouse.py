
import sqlite3
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]

DATABASE_PATH = PROJECT_ROOT / "data" / "warehouse.db"
CSV_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "dataset_diare_balita_clean.csv"
)


def validate_warehouse():
    if not DATABASE_PATH.exists():
        raise FileNotFoundError("Database Data Warehouse tidak ditemukan.")

    if not CSV_PATH.exists():
        raise FileNotFoundError("Dataset hasil transformasi tidak ditemukan.")

    source = pd.read_csv(CSV_PATH)

    with sqlite3.connect(DATABASE_PATH) as connection:
        connection.execute("PRAGMA foreign_keys = ON")

        cursor = connection.cursor()

        tables = [
            "Dim_Balita",
            "Dim_Wilayah",
            "Dim_Waktu",
            "Dim_FaktorKesehatan",
            "Fact_ObservasiBalita",
        ]

        print("=" * 60)
        print("VALIDASI DATA WAREHOUSE")
        print("=" * 60)

        # 1. Periksa jumlah data setiap tabel.
        print("\n1. JUMLAH DATA")

        counts = {}

        for table in tables:
            count = cursor.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

            counts[table] = count
            print(f"{table:28}: {count}")

        expected_fact = len(source)
        actual_fact = counts["Fact_ObservasiBalita"]

        assert actual_fact == expected_fact, (
            f"Jumlah fact tidak sesuai: "
            f"{actual_fact} != {expected_fact}"
        )

        assert counts["Dim_Balita"] == source["id_anak"].nunique()

        # 2. Periksa integritas foreign key.
        print("\n2. INTEGRITAS FOREIGN KEY")

        foreign_key_errors = cursor.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        print(f"Jumlah pelanggaran: {len(foreign_key_errors)}")

        assert not foreign_key_errors, (
            f"Ditemukan pelanggaran foreign key: "
            f"{foreign_key_errors}"
        )

        # 3. Periksa data yatim (orphan records).
        print("\n3. PEMERIKSAAN RELASI")

        orphan_queries = {
            "Balita": """
                SELECT COUNT(*)
                FROM Fact_ObservasiBalita f
                LEFT JOIN Dim_Balita d
                    ON f.balita_key = d.balita_key
                WHERE d.balita_key IS NULL
            """,
            "Wilayah": """
                SELECT COUNT(*)
                FROM Fact_ObservasiBalita f
                LEFT JOIN Dim_Wilayah d
                    ON f.wilayah_key = d.wilayah_key
                WHERE d.wilayah_key IS NULL
            """,
            "Waktu": """
                SELECT COUNT(*)
                FROM Fact_ObservasiBalita f
                LEFT JOIN Dim_Waktu d
                    ON f.waktu_key = d.waktu_key
                WHERE f.waktu_key IS NOT NULL
                  AND d.waktu_key IS NULL
            """,
            "Faktor Kesehatan": """
                SELECT COUNT(*)
                FROM Fact_ObservasiBalita f
                LEFT JOIN Dim_FaktorKesehatan d
                    ON f.faktor_key = d.faktor_key
                WHERE d.faktor_key IS NULL
            """,
        }

        for name, query in orphan_queries.items():
            count = cursor.execute(query).fetchone()[0]
            print(f"{name:20}: {count}")

            assert count == 0, (
                f"Relasi {name} memiliki data yatim."
            )

        # 4. Periksa distribusi status diare.
        print("\n4. DISTRIBUSI STATUS DIARE")

        database_status = dict(
            cursor.execute(
                """
                SELECT status_diare, COUNT(*)
                FROM Fact_ObservasiBalita
                GROUP BY status_diare
                """
            ).fetchall()
        )

        source_status = source["status_diare"].value_counts().to_dict()

        print("Sumber:", source_status)
        print("Warehouse:", database_status)

        assert database_status == source_status, (
            "Distribusi status diare berbeda dari sumber."
        )

        # 5. Periksa ID anak dan duplikasi.
        print("\n5. PEMERIKSAAN ID ANAK")

        unique_ids = cursor.execute(
            """
            SELECT COUNT(DISTINCT d.id_anak)
            FROM Fact_ObservasiBalita f
            JOIN Dim_Balita d
                ON f.balita_key = d.balita_key
            """
        ).fetchone()[0]

        duplicate_ids = cursor.execute(
            """
            SELECT COUNT(*)
            FROM (
                SELECT balita_key
                FROM Fact_ObservasiBalita
                GROUP BY balita_key
                HAVING COUNT(*) > 1
            )
            """
        ).fetchone()[0]

        print(f"ID unik       : {unique_ids}")
        print(f"Duplikat fakta: {duplicate_ids}")

        assert unique_ids == expected_fact
        assert duplicate_ids == 0

        # 6. Periksa nilai NULL.
        print("\n6. PEMERIKSAAN NILAI NULL")

        null_counts = cursor.execute(
            """
            SELECT
                SUM(CASE WHEN waktu_key IS NULL THEN 1 ELSE 0 END),
                SUM(CASE WHEN berat_badan_kg IS NULL THEN 1 ELSE 0 END),
                SUM(CASE WHEN tinggi_badan_cm IS NULL THEN 1 ELSE 0 END),
                SUM(CASE WHEN hb_ibu_g_dl IS NULL THEN 1 ELSE 0 END)
            FROM Fact_ObservasiBalita
            """
        ).fetchone()

        print(f"Waktu tidak tersedia : {null_counts[0]}")
        print(f"Berat badan kosong   : {null_counts[1]}")
        print(f"Tinggi badan kosong  : {null_counts[2]}")
        print(f"HB ibu kosong        : {null_counts[3]}")

        # 7. Kesimpulan.
        print("\n" + "=" * 60)
        print("VALIDASI DATA WAREHOUSE BERHASIL")
        print("Seluruh pemeriksaan wajib telah lolos.")
        print("=" * 60)


if __name__ == "__main__":
    validate_warehouse()
