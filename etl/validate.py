
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_ROOT / "etl" / "config" / "config.yaml"

EXPECTED_COLUMNS = [
    "ID Anak",
    "Umur (bulan)",
    "Jenis Kelamin",
    "Kecamatan",
    "Kabupaten",
    "BB (kg)",
    "Panjang/Tinggi Badan (cm)",
    "HB Ibu (g/dL)",
    "Mendapat ASI",
    "Jenis makanan dalam 24 jam terakhir",
    "Frekuensi makan dalam 24 jam terakhir",
    "Sumber Air",
    "Pengelolaan Air (Dimasak)",
    "Cuci tangan",
    "Bulan pengukuran terakhir",
    "Imunisasi Rotavirus",
    "Frekuensi BAB 24 jam",
    "Bentuk feses",
    "Status Diare",
]

NUMERIC_COLUMNS = [
    "Umur (bulan)",
    "BB (kg)",
    "Panjang/Tinggi Badan (cm)",
    "HB Ibu (g/dL)",
    "Frekuensi makan dalam 24 jam terakhir",
    "Frekuensi BAB 24 jam",
]

CATEGORY_DOMAINS = {
    "Jenis Kelamin": {"Laki-laki", "Perempuan"},
    "Mendapat ASI": {"Ya", "Tidak"},
    "Pengelolaan Air (Dimasak)": {"Ya", "Tidak"},
    "Cuci tangan": {"Ya", "Tidak"},
    "Imunisasi Rotavirus": {"Ya", "Tidak"},
    "Bentuk feses": {"Padat/Normal", "Cair", "Lembek"},
    "Status Diare": {"Diare", "Tidak Diare"},
}

MONTHS = {
    "januari", "februari", "maret", "april",
    "mei", "juni", "juli", "agustus",
    "september", "oktober", "november", "desember",
}


def resolve_path(value: str | Path) -> Path:
    path = Path(value).expanduser()

    if not path.is_absolute():
        path = PROJECT_ROOT / path

    return path.resolve()


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(
            f"Konfigurasi tidak ditemukan: {CONFIG_PATH}"
        )

    with CONFIG_PATH.open("r", encoding="utf-8") as file:
        return yaml.safe_load(file) or {}


def load_dataset(config: dict) -> pd.DataFrame:
    source = config.get("source", {})
    input_value = source.get("input")
    sheet_name = source.get("sheet_name", 0)

    if not input_value:
        raise ValueError("Path dataset belum dikonfigurasi.")

    raw_dir = (PROJECT_ROOT / "data" / "raw").resolve()
    input_path = resolve_path(input_value)

    if not input_path.is_relative_to(raw_dir):
        raise ValueError(
            "Dataset hanya boleh dibaca dari folder data/raw."
        )

    if not input_path.exists():
        raise FileNotFoundError(
            f"Dataset tidak ditemukan: {input_path}"
        )

    if input_path.suffix.lower() == ".xlsx":
        return pd.read_excel(
            input_path,
            sheet_name=sheet_name,
            engine="openpyxl",
        )

    if input_path.suffix.lower() == ".csv":
        return pd.read_csv(input_path)

    raise ValueError("Format dataset tidak didukung.")


def check_schema(df: pd.DataFrame) -> dict:
    missing_columns = [
        col for col in EXPECTED_COLUMNS
        if col not in df.columns
    ]

    extra_columns = [
        col for col in df.columns
        if col not in EXPECTED_COLUMNS
    ]

    return {
        "kolom_wajib": len(EXPECTED_COLUMNS),
        "kolom_aktual": len(df.columns),
        "kolom_hilang": missing_columns,
        "kolom_tambahan": extra_columns,
        "sesuai": not missing_columns and not extra_columns,
    }


def check_completeness(df: pd.DataFrame) -> dict:
    result = {}

    for column in df.columns:
        missing = int(df[column].isna().sum())
        total = len(df)

        result[column] = {
            "jumlah_kosong": missing,
            "jumlah_terisi": total - missing,
            "persentase_kosong": round(
                missing / total * 100, 2
            ) if total else 0,
            "persentase_terisi": round(
                (total - missing) / total * 100, 2
            ) if total else 0,
        }

    return result


def check_uniqueness(df: pd.DataFrame) -> dict:
    return {
        "duplikat_baris": int(df.duplicated().sum()),
        "id_kosong": int(df["ID Anak"].isna().sum()),
        "id_duplikat": int(
            df.loc[df["ID Anak"].notna(), "ID Anak"]
            .duplicated()
            .sum()
        ),
        "id_unik": int(df["ID Anak"].nunique()),
    }


def check_numeric_validity(df: pd.DataFrame) -> dict:
    findings = {}

    for column in NUMERIC_COLUMNS:
        values = pd.to_numeric(df[column], errors="coerce")

        non_numeric = int(
            (df[column].notna() & values.isna()).sum()
        )

        negative = int((values.dropna() < 0).sum())

        findings[column] = {
            "nilai_non_numerik": non_numeric,
            "nilai_negatif": negative,
            "minimum": (
                float(values.min())
                if values.notna().any() else None
            ),
            "maksimum": (
                float(values.max())
                if values.notna().any() else None
            ),
        }

    for column in [
        "BB (kg)",
        "Panjang/Tinggi Badan (cm)",
    ]:
        values = pd.to_numeric(df[column], errors="coerce")

        findings[column]["nilai_nol_atau_negatif"] = int(
            (values.dropna() <= 0).sum()
        )

    return findings


def check_categories(df: pd.DataFrame) -> dict:
    findings = {}

    for column, allowed_values in CATEGORY_DOMAINS.items():
        values = df[column].dropna().astype(str).str.strip()

        invalid = values[
            ~values.isin(allowed_values)
        ]

        findings[column] = {
            "nilai_tidak_valid": int(len(invalid)),
            "daftar_nilai_tidak_valid": sorted(
                invalid.unique().tolist()
            ),
            "nilai_unik": sorted(values.unique().tolist()),
        }

    return findings


def check_month_format(df: pd.DataFrame) -> dict:
    column = "Bulan pengukuran terakhir"
    invalid = []

    for value in df[column].dropna().astype(str).str.strip():
        parts = value.split()

        valid = False

        if len(parts) == 1:
            valid = parts[0].casefold() in MONTHS

        elif len(parts) == 2:
            month, year = parts

            valid = (
                month.casefold() in MONTHS
                and year.isdigit()
                and len(year) == 4
            )

        if not valid:
            invalid.append(value)

    return {
        "jumlah_tidak_valid": len(invalid),
        "nilai_tidak_valid": sorted(set(invalid)),
    }


def check_completeness_by_prefix(df: pd.DataFrame) -> dict:
    temp = df.copy()

    temp["prefix_id"] = (
        temp["ID Anak"]
        .astype("string")
        .str.extract(r"^([A-Za-z]+)", expand=False)
    )

    temp["jumlah_kolom_terisi"] = (
        df[EXPECTED_COLUMNS].notna().sum(axis=1)
    )

    result = {}

    for prefix, group in temp.groupby(
        "prefix_id", dropna=False
    ):
        key = str(prefix) if pd.notna(prefix) else "UNKNOWN"

        result[key] = {
            "jumlah_observasi": int(len(group)),
            "rata_rata_kolom_terisi": round(
                float(group["jumlah_kolom_terisi"].mean()), 2
            ),
            "jumlah_data_lengkap": int(
                (group["jumlah_kolom_terisi"] == len(EXPECTED_COLUMNS)).sum()
            ),
        }

    return result


def check_target_distribution(df: pd.DataFrame) -> dict:
    counts = (
        df["Status Diare"]
        .value_counts(dropna=False)
    )

    diare = int(counts.get("Diare", 0))
    tidak_diare = int(counts.get("Tidak Diare", 0))

    total = diare + tidak_diare

    return {
        "Diare": diare,
        "Tidak Diare": tidak_diare,
        "total": total,
        "persentase_diare": round(
            diare / total * 100, 2
        ) if total else 0,
        "persentase_tidak_diare": round(
            tidak_diare / total * 100, 2
        ) if total else 0,
    }


def build_report(df: pd.DataFrame) -> dict:
    return {
        "tanggal_run": datetime.now().astimezone().isoformat(
            timespec="seconds"
        ),
        "nama_dataset": "dataset_diare_balita.xlsx",
        "jumlah_baris": int(len(df)),
        "jumlah_kolom": int(len(df.columns)),
        "schema": check_schema(df),
        "completeness": check_completeness(df),
        "uniqueness": check_uniqueness(df),
        "validitas_numerik": check_numeric_validity(df),
        "validitas_kategori": check_categories(df),
        "validitas_bulan": check_month_format(df),
        "kelengkapan_berdasarkan_prefix": (
            check_completeness_by_prefix(df)
        ),
        "distribusi_status_diare": (
            check_target_distribution(df)
        ),
    }


def build_summary_csv(report: dict) -> pd.DataFrame:
    rows = []

    for column, values in report["completeness"].items():
        rows.append({
            "kategori": "completeness",
            "kolom": column,
            "metrik": "jumlah_kosong",
            "nilai": values["jumlah_kosong"],
        })

        rows.append({
            "kategori": "completeness",
            "kolom": column,
            "metrik": "persentase_kosong",
            "nilai": values["persentase_kosong"],
        })

    for metric, value in report["uniqueness"].items():
        rows.append({
            "kategori": "uniqueness",
            "kolom": "-",
            "metrik": metric,
            "nilai": value,
        })

    for column, values in report["validitas_numerik"].items():
        for metric, value in values.items():
            rows.append({
                "kategori": "validitas_numerik",
                "kolom": column,
                "metrik": metric,
                "nilai": value,
            })

    for column, values in report["validitas_kategori"].items():
        rows.append({
            "kategori": "validitas_kategori",
            "kolom": column,
            "metrik": "nilai_tidak_valid",
            "nilai": values["nilai_tidak_valid"],
        })

    for prefix, values in report[
        "kelengkapan_berdasarkan_prefix"
    ].items():
        for metric, value in values.items():
            rows.append({
                "kategori": "kelengkapan_prefix",
                "kolom": prefix,
                "metrik": metric,
                "nilai": value,
            })

    return pd.DataFrame(rows)


def main() -> int:
    try:
        config = load_config()
        df = load_dataset(config)

        report = build_report(df)

        reports_config = config.get("reports", {})

        json_path = resolve_path(
            reports_config.get(
                "json", "etl/reports/laporan_kualitas.json"
            )
        )

        csv_path = resolve_path(
            reports_config.get(
                "csv", "etl/reports/laporan_kualitas.csv"
            )
        )

        json_path.parent.mkdir(parents=True, exist_ok=True)
        csv_path.parent.mkdir(parents=True, exist_ok=True)

        with json_path.open("w", encoding="utf-8") as file:
            json.dump(
                report,
                file,
                ensure_ascii=False,
                indent=2,
            )

        summary = build_summary_csv(report)
        summary.to_csv(
            csv_path,
            index=False,
            encoding="utf-8-sig",
        )

        print("=" * 60)
        print("VALIDASI KUALITAS DATA SELESAI")
        print("=" * 60)
        print(f"Jumlah baris       : {report['jumlah_baris']}")
        print(f"Jumlah kolom       : {report['jumlah_kolom']}")
        print(
            f"Duplikat baris     : "
            f"{report['uniqueness']['duplikat_baris']}"
        )
        print(
            f"ID duplikat        : "
            f"{report['uniqueness']['id_duplikat']}"
        )
        print(
            f"Kolom sesuai       : "
            f"{report['schema']['sesuai']}"
        )
        print(
            f"Status Diare       : "
            f"{report['distribusi_status_diare']['Diare']}"
        )
        print(
            f"Status Tidak Diare : "
            f"{report['distribusi_status_diare']['Tidak Diare']}"
        )
        print(f"Laporan JSON       : {json_path}")
        print(f"Laporan CSV        : {csv_path}")
        print("=" * 60)

        # Validasi gagal jika struktur atau identitas utama bermasalah.
        if not report["schema"]["sesuai"]:
            return 1

        if (
            report["uniqueness"]["id_kosong"] > 0
            or report["uniqueness"]["id_duplikat"] > 0
        ):
            return 1

        if report["distribusi_status_diare"]["total"] != len(df):
            return 1

        return 0

    except Exception as error:
        print(f"VALIDASI GAGAL: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
