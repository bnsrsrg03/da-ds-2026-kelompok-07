PRAGMA foreign_keys = ON;

-- =========================================
-- 1. DIMENSI BALITA
-- =========================================
CREATE TABLE IF NOT EXISTS Dim_Balita (
    balita_key INTEGER PRIMARY KEY AUTOINCREMENT,
    id_anak TEXT NOT NULL UNIQUE,
    umur_bulan REAL,
    jenis_kelamin TEXT
);

-- =========================================
-- 2. DIMENSI WILAYAH
-- =========================================
CREATE TABLE IF NOT EXISTS Dim_Wilayah (
    wilayah_key INTEGER PRIMARY KEY AUTOINCREMENT,
    kecamatan TEXT,
    kabupaten TEXT
);

-- =========================================
-- 3. DIMENSI WAKTU
-- =========================================
CREATE TABLE IF NOT EXISTS Dim_Waktu (
    waktu_key INTEGER PRIMARY KEY AUTOINCREMENT,
    bulan_pengukuran TEXT NOT NULL,
    nomor_bulan INTEGER NOT NULL,
    tahun_pengukuran INTEGER,
    CHECK (nomor_bulan BETWEEN 1 AND 12)
);

-- =========================================
-- 4. DIMENSI FAKTOR KESEHATAN
-- =========================================
CREATE TABLE IF NOT EXISTS Dim_FaktorKesehatan (
    faktor_key INTEGER PRIMARY KEY AUTOINCREMENT,
    mendapat_asi TEXT,
    jenis_makanan TEXT,
    sumber_air TEXT,
    pengelolaan_air_dimasak TEXT,
    cuci_tangan TEXT,
    imunisasi_rotavirus TEXT,
    bentuk_feses TEXT
);

-- =========================================
-- 5. TABEL FAKTA OBSERVASI BALITA
-- =========================================
CREATE TABLE IF NOT EXISTS Fact_ObservasiBalita (
    observasi_key INTEGER PRIMARY KEY AUTOINCREMENT,

    balita_key INTEGER NOT NULL,
    wilayah_key INTEGER NOT NULL,
    waktu_key INTEGER,
    faktor_key INTEGER NOT NULL,

    berat_badan_kg REAL,
    tinggi_badan_cm REAL,
    hb_ibu_g_dl REAL,
    frekuensi_makan_24_jam REAL,
    frekuensi_bab_24_jam REAL,

    status_diare TEXT NOT NULL,

    jumlah_kolom_terisi INTEGER,
    persentase_kelengkapan REAL,

    FOREIGN KEY (balita_key)
        REFERENCES Dim_Balita(balita_key),

    FOREIGN KEY (wilayah_key)
        REFERENCES Dim_Wilayah(wilayah_key),

    FOREIGN KEY (waktu_key)
        REFERENCES Dim_Waktu(waktu_key),

    FOREIGN KEY (faktor_key)
        REFERENCES Dim_FaktorKesehatan(faktor_key),

    UNIQUE (balita_key),

    CHECK (status_diare IN ('Diare', 'Tidak Diare'))
);

-- =========================================
-- 6. INDEX UNTUK KEBUTUHAN ANALISIS
-- =========================================
CREATE INDEX IF NOT EXISTS idx_fact_balita
ON Fact_ObservasiBalita(balita_key);

CREATE INDEX IF NOT EXISTS idx_fact_wilayah
ON Fact_ObservasiBalita(wilayah_key);

CREATE INDEX IF NOT EXISTS idx_fact_waktu
ON Fact_ObservasiBalita(waktu_key);

CREATE INDEX IF NOT EXISTS idx_fact_faktor
ON Fact_ObservasiBalita(faktor_key);

CREATE INDEX IF NOT EXISTS idx_fact_status_diare
ON Fact_ObservasiBalita(status_diare);