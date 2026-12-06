"""
Modul storage.py
Mengelola penyimpanan data permanen:
- StorageCSV       : data peserta (tabular) di file CSV
- StorageTurnamen  : identitas turnamen di file JSON
- StoragePairing   : papan pairing semua babak + nomor awal (SNo) di file JSON
Semua operasi file memakai context manager with open() dan penanganan exception.
"""

import csv
import json
import os

from src.models import InfoTurnamen, PemainCatur

FIELDNAMES = [
    "id_pemain",
    "nama",
    "instansi",
    "rating",
    "rating_awal",
    "jumlah_babak",
    "skor_babak",
    "lawan_babak",
    "elo_babak",
    "tie_break",
    "status",
]


def _buat_folder(filepath):
    """Membuat folder induk dari filepath bila belum ada."""
    folder = os.path.dirname(filepath)
    if folder:
        os.makedirs(folder, exist_ok=True)


class StorageCSV:
    """Kelas pengelola penyimpanan data peserta dalam file CSV."""

    def __init__(self, filepath="data/data_turnamen.csv"):
        """Menyiapkan lokasi file CSV dan folder penyimpanannya."""
        self.filepath = filepath
        # Baris CSV yang rusak dan dilewati saat pemuatan terakhir
        self.baris_corrupt = []
        _buat_folder(self.filepath)

    def _pastikan_file_ada(self):
        """Membuat file CSV beserta header bila belum ada atau masih kosong."""
        try:
            # mode 'x' = buat file baru, gagal jika sudah ada
            with open(self.filepath, mode="x", encoding="utf-8", newline="") as file:
                csv.DictWriter(file, fieldnames=FIELDNAMES).writeheader()
        except FileExistsError:
            # File sudah ada; isi header jika ternyata kosong (0 byte)
            if os.path.getsize(self.filepath) == 0:
                self.simpan_semua([])
        except OSError as error:
            raise ValueError(f"Gagal membuat file CSV: {error}") from error

    def _header_sesuai(self):
        """Mengecek apakah header file sama dengan FIELDNAMES terbaru."""
        with open(self.filepath, mode="r", encoding="utf-8", newline="") as file:
            return next(csv.reader(file), []) == FIELDNAMES

    def muat_semua(self):
        """
        Memuat seluruh data peserta dari CSV.
        File hilang -> dibuat baru. Baris rusak -> dilewati dan dicatat di
        self.baris_corrupt (aplikasi tidak crash).
        """
        self.baris_corrupt = []
        daftar = []
        try:
            with open(self.filepath, mode="r", encoding="utf-8", newline="") as file:
                for nomor, row in enumerate(csv.DictReader(file), start=2):
                    try:
                        daftar.append(PemainCatur.from_dict(row))
                    except (ValueError, KeyError, TypeError, AttributeError) as error:
                        self.baris_corrupt.append(f"Baris {nomor}: {error}")
        except FileNotFoundError:
            self._pastikan_file_ada()
        except (OSError, csv.Error) as error:
            raise ValueError(f"Gagal membaca file CSV: {error}") from error
        return daftar

    def simpan_semua(self, daftar_pemain):
        """
        Menyimpan ulang seluruh data peserta (mode 'w').
        Ditulis ke file sementara lalu diganti (atomic) agar file asli
        tidak rusak bila proses terhenti di tengah penulisan.
        """
        sementara = self.filepath + ".tmp"
        try:
            _buat_folder(self.filepath)
            with open(sementara, mode="w", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(file, fieldnames=FIELDNAMES)
                writer.writeheader()
                for pemain in daftar_pemain:
                    writer.writerow(pemain.to_dict())
            os.replace(sementara, self.filepath)
        except (OSError, csv.Error) as error:
            raise ValueError(f"Gagal menyimpan file CSV: {error}") from error

    def tambah_satu(self, pemain):
        """Menambahkan satu peserta di akhir file (mode 'a')."""
        self._pastikan_file_ada()
        try:
            # CSV versi lama (kolom berbeda) dimigrasi dulu agar kolom sejajar
            if not self._header_sesuai():
                self.simpan_semua(self.muat_semua())

            with open(self.filepath, mode="a", encoding="utf-8", newline="") as file:
                csv.DictWriter(file, fieldnames=FIELDNAMES).writerow(pemain.to_dict())
        except (OSError, csv.Error) as error:
            raise ValueError(f"Gagal menambah data ke CSV: {error}") from error


class StorageTurnamen:
    """Kelas pengelola identitas turnamen dalam file JSON."""

    def __init__(self, filepath="data/info_turnamen.json"):
        """Menyiapkan lokasi file JSON info turnamen."""
        self.filepath = filepath
        # Pesan bila file info rusak sehingga dipakai pengaturan default
        self.peringatan = ""
        _buat_folder(self.filepath)

    def muat(self):
        """Memuat InfoTurnamen; file hilang/rusak -> InfoTurnamen kosong."""
        self.peringatan = ""
        try:
            with open(self.filepath, mode="r", encoding="utf-8") as file:
                return InfoTurnamen.from_dict(json.load(file))
        except FileNotFoundError:
            return InfoTurnamen()
        except (json.JSONDecodeError, ValueError, TypeError, AttributeError) as error:
            self.peringatan = f"File info turnamen rusak, memakai pengaturan baru ({error})."
            return InfoTurnamen()
        except OSError as error:
            raise ValueError(f"Gagal membaca info turnamen: {error}") from error

    def simpan(self, info):
        """Menyimpan InfoTurnamen ke JSON (mode 'w')."""
        try:
            _buat_folder(self.filepath)
            with open(self.filepath, mode="w", encoding="utf-8") as file:
                json.dump(info.to_dict(), file, indent=2, ensure_ascii=False)
        except OSError as error:
            raise ValueError(f"Gagal menyimpan info turnamen: {error}") from error


class StoragePairing:
    """Kelas pengelola data pairing (papan tiap babak & nomor awal) dalam file JSON."""

    def __init__(self, filepath="data/pairing_turnamen.json"):
        """Menyiapkan lokasi file JSON pairing."""
        self.filepath = filepath
        # Pesan bila file pairing rusak sehingga dibangun ulang dari data peserta
        self.peringatan = ""
        _buat_folder(self.filepath)

    def muat(self):
        """
        Memuat data pairing sebagai dictionary {"nomor_awal": {...}, "babak": {...}}.
        Mengembalikan None bila file belum ada atau rusak (peringatan terisi bila rusak).
        """
        self.peringatan = ""
        try:
            with open(self.filepath, mode="r", encoding="utf-8") as file:
                data = json.load(file)
            if not isinstance(data, dict) or not isinstance(data.get("babak", {}), dict):
                raise ValueError("struktur tidak dikenal")
            return data
        except FileNotFoundError:
            return None
        except (json.JSONDecodeError, ValueError, TypeError) as error:
            self.peringatan = f"File pairing rusak, pairing dibangun ulang dari data peserta ({error})."
            return None
        except OSError as error:
            raise ValueError(f"Gagal membaca file pairing: {error}") from error

    def simpan(self, data):
        """Menyimpan data pairing ke JSON; ditulis ke file sementara lalu diganti (atomic)."""
        sementara = self.filepath + ".tmp"
        try:
            _buat_folder(self.filepath)
            with open(sementara, mode="w", encoding="utf-8") as file:
                json.dump(data, file, indent=2, ensure_ascii=False)
            os.replace(sementara, self.filepath)
        except OSError as error:
            raise ValueError(f"Gagal menyimpan file pairing: {error}") from error

    @staticmethod
    def ekspor_csv(path, baris):
        """Menulis daftar baris (list of list) ke file CSV untuk dicetak / dibuka di Excel."""
        try:
            with open(path, mode="w", encoding="utf-8-sig", newline="") as file:
                csv.writer(file).writerows(baris)
        except OSError as error:
            raise ValueError(f"Gagal menulis file ekspor: {error}") from error
