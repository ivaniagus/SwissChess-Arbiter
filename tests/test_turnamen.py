"""
tests/test_turnamen.py
Pengujian unit (unittest) terfokus untuk logika inti SwissChess-Arbiter.
Berjalan tanpa UI dan menggunakan direktori sementara agar data asli aman.
"""

import os
import shutil
import tempfile
import unittest

from src import algoritma
from src.models import InfoTurnamen, PemainCatur
from src.services import TurnamenManager
from src.storage import StorageCSV, StoragePairing, StorageTurnamen
from src.validator import (
    validasi_hasil_babak,
    validasi_jumlah_babak,
    validasi_pemain_baru,
    validasi_rating,
    validasi_skor_babak,
)


class DasarUji(unittest.TestCase):
    """Kelas dasar: menyiapkan folder sementara dan TurnamenManager untuk tiap tes."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.csv_path = os.path.join(self.temp_dir, "peserta.csv")
        self.json_path = os.path.join(self.temp_dir, "info.json")
        self.pairing_path = os.path.join(self.temp_dir, "pairing.json")

        self.storage = StorageCSV(self.csv_path)
        self.storage_info = StorageTurnamen(self.json_path)
        self.storage_pairing = StoragePairing(self.pairing_path)
        self.manager = TurnamenManager(
            self.storage, self.storage_info, self.storage_pairing
        )

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def siapkan_turnamen(self, jumlah_pemain=4, babak=3):
        """Mengatur turnamen dan mendaftarkan sejumlah peserta uji."""
        self.manager.atur_turnamen("LIGA CATUR UNILA", babak)
        return [
            self.manager.daftar_pemain_baru(f"Pemain {i}", "Univ A", 1500 - i * 10)
            for i in range(1, jumlah_pemain + 1)
        ]


class TestFondasiDanStorage(DasarUji):
    """Pengujian algoritma dasar, validasi input, dan penyimpanan CSV/JSON."""

    def test_01_merge_sort_dan_binary_search(self):
        """Menguji Merge Sort (termasuk natural sort ID) dan Binary Search."""
        ids = ["PLYR-10", "PLYR-2", "PLYR-1"]
        urut = algoritma.merge_sort(ids, key=algoritma.kunci_alami)
        self.assertEqual(urut, ["PLYR-1", "PLYR-2", "PLYR-10"])

        angka = [1, 3, 5, 7, 9, 11]
        self.assertEqual(algoritma.binary_search(angka, 7), 3)
        self.assertEqual(algoritma.binary_search(angka, 4), -1)

    def test_02_validasi_batas_input_raise_error(self):
        """Memastikan validasi menolak input tidak sah dengan raise ValueError."""
        for fungsi, nilai in [
            (validasi_rating, 50),
            (validasi_rating, 4000),
            (validasi_jumlah_babak, 0),
            (validasi_jumlah_babak, 16),
            (validasi_skor_babak, 0.3),
        ]:
            with self.subTest(fungsi=fungsi.__name__, nilai=nilai):
                with self.assertRaises(ValueError):
                    fungsi(nilai)

        with self.assertRaises(ValueError):
            validasi_hasil_babak(6, 5, 1.0)
        with self.assertRaises(ValueError):
            validasi_pemain_baru("", "Budi", "Unila", 1500)

    def test_03_persistensi_csv_dan_json(self):
        """Menguji simpan-muat CSV (write & append) serta info turnamen JSON."""
        p1 = PemainCatur("P001", "Budi", "Unila", 1500, 3, [1.0, 0.5, 0.0])
        p2 = PemainCatur("P002", "Ani", "ITERA", 1400, 3)

        self.storage.simpan_semua([p1])
        self.storage.tambah_satu(p2)
        daftar = self.storage.muat_semua()
        self.assertEqual([p.id_pemain for p in daftar], ["P001", "P002"])
        self.assertEqual(daftar[0].total_poin, 1.5)

        self.storage_info.simpan(InfoTurnamen("Open Catur Unila 2026", 5))
        info = self.storage_info.muat()
        self.assertEqual((info.nama, info.jumlah_babak), ("Open Catur Unila 2026", 5))


class TestLogikaTurnamen(DasarUji):
    """Pengujian manajemen peserta, *args/**kwargs, klasemen, dan aturan Swiss."""

    def test_04_pendaftaran_id_otomatis_dan_hapus(self):
        """Menguji auto-ID, pencarian Binary Search & kata kunci, serta hapus peserta."""
        with self.assertRaises(ValueError):  # gagal jika turnamen belum diatur
            self.manager.daftar_pemain_baru("Budi", "Unila")

        p1, p2, p3 = self.siapkan_turnamen(3)
        self.assertEqual(self.manager.cari_pemain_by_id(p2.id_pemain.lower()).nama, "Pemain 2")
        self.assertEqual(len(self.manager.cari_kata_kunci("pemain 3")), 1)

        self.manager.hapus_pemain(p3.id_pemain)
        self.assertIsNone(self.manager.cari_pemain_by_id(p3.id_pemain))
        self.assertEqual(len(self.manager.daftar_pemain), 2)

    def test_05_args_kwargs_filter_dan_update(self):
        """Menguji akumulasi poin (*args) serta filter & update dinamis (**kwargs)."""
        self.assertEqual(self.manager.hitung_akumulasi_poin(1.0, 0.5, 1.0, 0.0, 1.0), 3.5)
        with self.assertRaises(ValueError):
            self.manager.hitung_akumulasi_poin(1.0, 2.0)

        p1, p2, _ = self.siapkan_turnamen(3)
        self.manager.update_atribut_pemain(p2.id_pemain, status="Drop", rating=1650)

        self.assertEqual(len(self.manager.filter_pemain(status="Aktif")), 2)
        self.assertEqual(len(self.manager.filter_pemain(rating_min=1600)), 1)
        self.assertEqual(p2.rating, 1650)

    def test_06_klasemen_sorting_multi_kriteria(self):
        """Menguji pengurutan klasemen: Total Poin -> Tie-Break -> Rating."""
        def buat(idx, rating, tb, skor):
            p = PemainCatur(f"P{idx}", f"Nama {idx}", "Unila", rating, 3, skor)
            p.tie_break = tb
            return p

        self.manager.daftar_pemain = [
            buat(1, 1500, 1.0, [1.0, 0.5, 0.0]),  # poin 1.5, tb 1.0
            buat(2, 1600, 2.0, [1.0, 0.5, 0.0]),  # poin 1.5, tb 2.0 (unggul tie-break)
            buat(3, 1400, 0.0, [1.0, 1.0, 0.0]),  # poin 2.0 (unggul poin)
        ]
        urutan = [p.id_pemain for p in self.manager.get_klasemen()]
        self.assertEqual(urutan, ["P3", "P2", "P1"])

    def test_07_validasi_aturan_swiss_dan_bye(self):
        """Menguji pencegahan rematch, status Drop, dan pencatatan skor BYE."""
        p1, p2, p3, _ = self.siapkan_turnamen(4, babak=3)
        self.manager.catat_hasil_pertandingan(p1.id_pemain, p2.id_pemain, 1, 1.0)

        with self.assertRaises(ValueError):  # rematch ditolak
            self.manager.catat_hasil_pertandingan(p1.id_pemain, p2.id_pemain, 2, 0.5)

        self.manager.update_atribut_pemain(p3.id_pemain, status="Drop")
        with self.assertRaises(ValueError):  # pemain Drop tidak bisa bertanding
            self.manager.catat_hasil_pertandingan(p1.id_pemain, p3.id_pemain, 2, 1.0)

        self.manager.catat_bye(p1.id_pemain, 2)
        self.assertEqual((p1.skor_babak[1], p1.lawan_babak[1]), (1.0, "BYE"))


class TestPairingDanElo(DasarUji):
    """Pengujian alur pairing Swiss per babak dan kalkulasi Elo otomatis."""

    def test_08_pairing_swiss_dan_bye_ganjil(self):
        """Peserta ganjil mendapat BYE bergilir dan tidak ada rematch antarbabak."""
        self.siapkan_turnamen(5, babak=3)
        penerima_bye = set()
        riwayat_pasangan = set()

        for babak in (1, 2):
            papan_babak = self.manager.pairing_babak(babak)
            papan_bye = [pp for pp in papan_babak if pp.bye]
            self.assertEqual(len(papan_bye), 1)
            self.assertNotIn(papan_bye[0].putih, penerima_bye)
            penerima_bye.add(papan_bye[0].putih)

            for pp in papan_babak:
                if not pp.bye:
                    pasangan = frozenset((pp.putih, pp.hitam))
                    self.assertNotIn(pasangan, riwayat_pasangan)
                    riwayat_pasangan.add(pasangan)
                    self.manager.catat_hasil_papan(babak, pp.nomor, 1.0)

    def test_09_elo_otomatis_dan_buchholz_tie_break(self):
        """Mencatat hasil papan otomatis memperbarui Elo kedua pemain dan Buchholz."""
        self.manager.atur_turnamen("Open Catur Unila 2026", 3)
        a = self.manager.daftar_pemain_baru("Pemain A", "Unila", 1800)
        b = self.manager.daftar_pemain_baru("Pemain B", "ITERA", 2000)

        papan = self.manager.pairing_babak(1)[0]
        skor_putih = 1.0 if papan.putih == a.id_pemain else 0.0
        self.manager.catat_hasil_papan(1, papan.nomor, skor_putih)

        self.assertEqual((a.rating, b.rating), (1815, 1985))
        self.assertEqual((a.perubahan_elo, b.perubahan_elo), (15, -15))
        self.assertEqual(b.tie_break, 1.0)  # Buchholz B = total poin lawan (A = 1.0)

    def test_10_reload_turnamen_lengkap(self):
        """Data peserta, rating baru, dan status pairing bertahan setelah dimuat ulang."""
        p1, p2 = self.siapkan_turnamen(2, babak=3)
        papan = self.manager.pairing_babak(1)[0]
        self.manager.catat_hasil_papan(1, papan.nomor, 1.0)

        manager_baru = TurnamenManager(
            StorageCSV(self.csv_path),
            StorageTurnamen(self.json_path),
            StoragePairing(self.pairing_path),
        )
        self.assertEqual(manager_baru.babak_terpairing(), 1)
        self.assertTrue(manager_baru.babak_selesai(1))
        self.assertEqual(len(manager_baru.daftar_pemain), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)