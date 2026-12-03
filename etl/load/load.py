
import sqlite3
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]

CSV_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "dataset_diare_balita_clean.csv"
)

DATABASE_PATH = (
    PROJECT_ROOT
    / "data"
    / "warehouse.db"
)

MONTHS = {
    "Januari": 1,
    "Februari": 2,
    "Maret": 3,
    "April": 4,
    "Mei": 5,
    "Juni": 6,
    "Juli": 7,
    "Agustus": 8,
    "September": 9,
    "Oktober": 10,
    "November": 11,
    "Desember": 12,
}


def to_db_value(value):
    """Mengubah nilai Pandas menjadi nilai yang diterima SQLite."""
    if pd.isna(value):
        return None

    if hasattr(value, "item"):
        return value.item()

    return value


def make_key(values):
    """Membuat kunci tuple yang konsisten, termasuk untuk NULL."""
    return tuple(to_db_value(value) for value in values)


def load_data():
    if not CSV_PATH.exists():
        raise FileNotFoundError(
            f"Dataset hasil transformasi tidak ditemukan: {CSV_PATH}"
        )

    if not DATABASE_PATH.exists():
        raise FileNotFoundError(
            f"Database belum dibuat: {DATABASE_PATH}"
        )

    df = pd.read_csv(CSV_PATH)

    required_columns = [
        "id_anak",
        "umur_bulan",
        "jenis_kelamin",
        "kecamatan",
        "kabupaten",
        "bulan_pengukuran",
        "tahun_pengukuran",
        "mendapat_asi",
        "jenis_makanan",
        "sumber_air",
        "pengelolaan_air_dimasak",
        "cuci_tangan",
        "imunisasi_rotavirus",
        "bentuk_feses",
        "berat_badan_kg",
        "tinggi_badan_cm",
        "hb_ibu_g_dl",
        "frekuensi_makan_24_jam",
        "frekuensi_bab_24_jam",
        "status_diare",
        "jumlah_kolom_terisi",
        "persentase_kelengkapan",
    ]

    missing_columns = [
        col for col in required_columns if col not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Kolom dataset tidak lengkap: {missing_columns}"
        )

    if df["id_anak"].isna().any():
        raise ValueError("Terdapat ID anak kosong.")

    if df["id_anak"].duplicated().any():
        raise ValueError("Terdapat ID anak duplikat.")

    invalid_status = ~df["status_diare"].isin(
        ["Diare", "Tidak Diare"]
    )

    if invalid_status.any():
        raise ValueError("Terdapat status diare yang tidak valid.")

    # Membuat koneksi database.
    connection = sqlite3.connect(DATABASE_PATH)
    connection.execute("PRAGMA foreign_keys = ON")

    try:
        with connection:
            cursor = connection.cursor()

            # =====================================
            # 1. BERSIHKAN DATA LAMA
            # =====================================
            # Penghapusan dilakukan dari tabel fakta
            # terlebih dahulu karena memiliki foreign key.

            cursor.execute("DELETE FROM Fact_ObservasiBalita")
            cursor.execute("DELETE FROM Dim_Balita")
            cursor.execute("DELETE FROM Dim_Wilayah")
            cursor.execute("DELETE FROM Dim_Waktu")
            cursor.execute("DELETE FROM Dim_FaktorKesehatan")

            # =====================================
            # 2. LOAD DIM_Balita
            # =====================================
            balita_map = {}

            for row in df[
                ["id_anak", "umur_bulan", "jenis_kelamin"]
            ].itertuples(index=False, name=None):

                key = make_key(row)

                cursor.execute(
                    """
                    INSERT INTO Dim_Balita (
                        id_anak,
                        umur_bulan,
                        jenis_kelamin
                    )
                    VALUES (?, ?, ?)
                    """,
                    key
                )

                balita_map[key[0]] = cursor.lastrowid

            # =====================================
            # 3. LOAD DIM_Wilayah
            # =====================================
            wilayah_map = {}

            for row in df[
                ["kecamatan", "kabupaten"]
            ].itertuples(index=False, name=None):

                key = make_key(row)

                if key not in wilayah_map:
                    cursor.execute(
                        """
                        INSERT INTO Dim_Wilayah (
                            kecamatan,
                            kabupaten
                        )
                        VALUES (?, ?)
                        """,
                        key
                    )

                    wilayah_map[key] = cursor.lastrowid

            # =====================================
            # 4. LOAD DIM_Waktu
            # =====================================
            waktu_map = {}

            for row in df[
                ["bulan_pengukuran", "tahun_pengukuran"]
            ].itertuples(index=False, name=None):

                month, year = make_key(row)

                if month is None:
                    continue

                if month not in MONTHS:
                    raise ValueError(
                        f"Nama bulan tidak valid: {month}"
                    )

                key = (month, year)

                if key not in waktu_map:
                    cursor.execute(
                        """
                        INSERT INTO Dim_Waktu (
                            bulan_pengukuran,
                            nomor_bulan,
                            tahun_pengukuran
                        )
                        VALUES (?, ?, ?)
                        """,
                        (month, MONTHS[month], year)
                    )

                    waktu_map[key] = cursor.lastrowid

            # =====================================
            # 5. LOAD DIM_FaktorKesehatan
            # =====================================
            factor_columns = [
                "mendapat_asi",
                "jenis_makanan",
                "sumber_air",
                "pengelolaan_air_dimasak",
                "cuci_tangan",
                "imunisasi_rotavirus",
                "bentuk_feses",
            ]

            faktor_map = {}

            for row in df[factor_columns].itertuples(
                index=False,
                name=None
            ):
                key = make_key(row)

                if key not in faktor_map:
                    cursor.execute(
                        """
                        INSERT INTO Dim_FaktorKesehatan (
                            mendapat_asi,
                            jenis_makanan,
                            sumber_air,
                            pengelolaan_air_dimasak,
                            cuci_tangan,
                            imunisasi_rotavirus,
                            bentuk_feses
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        key
                    )

                    faktor_map[key] = cursor.lastrowid

            # =====================================
            # 6. LOAD FACT_ObservasiBalita
            # =====================================
            fact_count = 0

            for _, row in df.iterrows():

                balita_key = balita_map[
                    to_db_value(row["id_anak"])
                ]

                wilayah_tuple = make_key([
                    row["kecamatan"],
                    row["kabupaten"],
                ])

                wilayah_key = wilayah_map[wilayah_tuple]

                month = to_db_value(row["bulan_pengukuran"])
                year = to_db_value(row["tahun_pengukuran"])

                waktu_key = (
                    waktu_map.get((month, year))
                    if month is not None
                    else None
                )

                faktor_tuple = make_key([
                    row[column] for column in factor_columns
                ])

                faktor_key = faktor_map[faktor_tuple]

                cursor.execute(
                    """
                    INSERT INTO Fact_ObservasiBalita (
                        balita_key,
                        wilayah_key,
                        waktu_key,
                        faktor_key,
                        berat_badan_kg,
                        tinggi_badan_cm,
                        hb_ibu_g_dl,
                        frekuensi_makan_24_jam,
                        frekuensi_bab_24_jam,
                        status_diare,
                        jumlah_kolom_terisi,
                        persentase_kelengkapan
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        balita_key,
                        wilayah_key,
                        waktu_key,
                        faktor_key,
                        to_db_value(row["berat_badan_kg"]),
                        to_db_value(row["tinggi_badan_cm"]),
                        to_db_value(row["hb_ibu_g_dl"]),
                        to_db_value(row["frekuensi_makan_24_jam"]),
                        to_db_value(row["frekuensi_bab_24_jam"]),
                        to_db_value(row["status_diare"]),
                        to_db_value(row["jumlah_kolom_terisi"]),
                        to_db_value(row["persentase_kelengkapan"]),
                    )
                )

                fact_count += 1

            # =====================================
            # 7. LAPORAN HASIL LOAD
            # =====================================
            print("=" * 55)
            print("PROSES LOAD BERHASIL")
            print("=" * 55)
            print(f"Dim_Balita             : {len(balita_map)}")
            print(f"Dim_Wilayah            : {len(wilayah_map)}")
            print(f"Dim_Waktu              : {len(waktu_map)}")
            print(f"Dim_FaktorKesehatan    : {len(faktor_map)}")
            print(f"Fact_ObservasiBalita   : {fact_count}")
            print("=" * 55)

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    load_data()
