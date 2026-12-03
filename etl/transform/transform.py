
from pathlib import Path
import re

import pandas as pd

from etl.extract.extract import extract_data, PROJECT_ROOT


OUTPUT_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "dataset_diare_balita_clean.csv"
)


COLUMN_MAPPING = {
    "ID Anak": "id_anak",
    "Umur (bulan)": "umur_bulan",
    "Jenis Kelamin": "jenis_kelamin",
    "Kecamatan": "kecamatan",
    "Kabupaten": "kabupaten",
    "BB (kg)": "berat_badan_kg",
    "Panjang/Tinggi Badan (cm)": "tinggi_badan_cm",
    "HB Ibu (g/dL)": "hb_ibu_g_dl",
    "Mendapat ASI": "mendapat_asi",
    "Jenis makanan dalam 24 jam terakhir": "jenis_makanan",
    "Frekuensi makan dalam 24 jam terakhir": "frekuensi_makan_24_jam",
    "Sumber Air": "sumber_air",
    "Pengelolaan Air (Dimasak)": "pengelolaan_air_dimasak",
    "Cuci tangan": "cuci_tangan",
    "Imunisasi Rotavirus": "imunisasi_rotavirus",
    "Frekuensi BAB 24 jam": "frekuensi_bab_24_jam",
    "Bentuk feses": "bentuk_feses",
    "Status Diare": "status_diare",
}

NUMERIC_COLUMNS = [
    "umur_bulan",
    "berat_badan_kg",
    "tinggi_badan_cm",
    "hb_ibu_g_dl",
    "frekuensi_makan_24_jam",
    "frekuensi_bab_24_jam",
]

MONTHS = {
    "januari": 1,
    "februari": 2,
    "maret": 3,
    "april": 4,
    "mei": 5,
    "juni": 6,
    "juli": 7,
    "agustus": 8,
    "september": 9,
    "oktober": 10,
    "november": 11,
    "desember": 12,
}


def clean_text(value):
    """Membersihkan spasi tanpa mengubah makna kategori."""
    if pd.isna(value):
        return pd.NA

    value = str(value).strip()

    if value == "":
        return pd.NA

    return value


def parse_month_year(value):
    """
    Memisahkan nama bulan dan tahun.
    Tahun tetap kosong jika tidak tersedia pada sumber.
    """
    if pd.isna(value):
        return pd.NA, pd.NA

    value = str(value).strip().lower()

    match = re.fullmatch(
        r"([a-z]+)(?:\s+(\d{4}))?",
        value
    )

    if not match:
        raise ValueError(
            f"Format bulan tidak dikenali: {value}"
        )

    month_name = match.group(1)
    year = match.group(2)

    if month_name not in MONTHS:
        raise ValueError(
            f"Nama bulan tidak dikenali: {month_name}"
        )

    return (
        month_name.title(),
        int(year) if year else pd.NA
    )


def transform_data(df):
    """Melakukan transformasi dataset mentah."""

    original_row_count = len(df)

    # Pastikan seluruh kolom sumber tersedia.
    expected_columns = list(COLUMN_MAPPING.keys())
    expected_columns.append("Bulan pengukuran terakhir")

    missing_columns = [
        column
        for column in expected_columns
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Kolom sumber tidak ditemukan: {missing_columns}"
        )

    # Hitung kelengkapan berdasarkan 19 kolom asli.
    completeness_count = df[expected_columns].notna().sum(axis=1)

    completeness_percentage = (
        completeness_count / len(expected_columns) * 100
    )

    # Ganti nama kolom.
    transformed = df.rename(columns=COLUMN_MAPPING).copy()

    # Bersihkan nilai teks.
    text_columns = [
        column
        for column in transformed.columns
        if column not in NUMERIC_COLUMNS
        and column != "Bulan pengukuran terakhir"
    ]

    for column in text_columns:
        transformed[column] = transformed[column].apply(clean_text)

    # Konversi kolom numerik.
    for column in NUMERIC_COLUMNS:
        original_values = transformed[column]

        converted = pd.to_numeric(
            original_values,
            errors="coerce"
        )

        invalid_values = (
            original_values.notna()
            & converted.isna()
        )

        if invalid_values.any():
            raise ValueError(
                f"Nilai numerik tidak valid pada kolom {column}"
            )

        transformed[column] = converted

    # Pisahkan bulan dan tahun.
    month_year = transformed[
        "Bulan pengukuran terakhir"
    ].apply(parse_month_year)

    transformed["bulan_pengukuran"] = month_year.apply(
        lambda value: value[0]
    )

    transformed["tahun_pengukuran"] = pd.array(
        month_year.apply(lambda value: value[1]),
        dtype="Int64"
    )

    transformed = transformed.drop(
        columns=["Bulan pengukuran terakhir"]
    )

    # Tambahkan metadata kelengkapan.
    transformed["jumlah_kolom_terisi"] = (
        completeness_count.astype("int64")
    )

    transformed["persentase_kelengkapan"] = (
        completeness_percentage.round(2)
    )

    # Pastikan tidak ada baris yang terhapus.
    if len(transformed) != original_row_count:
        raise ValueError(
            "Jumlah baris berubah setelah transformasi."
        )

    if transformed["id_anak"].isna().any():
        raise ValueError(
            "Terdapat ID Anak kosong setelah transformasi."
        )

    if transformed["id_anak"].duplicated().any():
        raise ValueError(
            "Terdapat ID Anak duplikat setelah transformasi."
        )

    return transformed


def save_transformed_data(df):
    """Menyimpan hasil transformasi ke CSV."""

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    df.to_csv(
        OUTPUT_PATH,
        index=False,
        encoding="utf-8-sig"
    )

    print(f"File tersimpan: {OUTPUT_PATH}")


def run_transform():
    print("=" * 55)
    print("PROSES TRANSFORMASI DATA")
    print("=" * 55)

    raw_data = extract_data()

    transformed_data = transform_data(raw_data)

    save_transformed_data(transformed_data)

    print("\nTRANSFORMASI BERHASIL")
    print("-" * 55)
    print(f"Jumlah baris       : {len(transformed_data)}")
    print(f"Jumlah kolom       : {len(transformed_data.columns)}")
    print(
        "Jumlah ID unik    : "
        f"{transformed_data['id_anak'].nunique()}"
    )
    print(
        "Rata-rata kelengkapan: "
        f"{transformed_data['persentase_kelengkapan'].mean():.2f}%"
    )
    print("\nPreview hasil transformasi:")
    print(transformed_data.head())

    return transformed_data


if __name__ == "__main__":
    run_transform()
