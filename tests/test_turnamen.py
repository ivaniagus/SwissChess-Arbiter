"""
tests/test_turnamen.py
Pengujian unit (unittest) untuk logika bisnis SwissChess-Arbiter
(termasuk algoritma pairing Swiss dan perhitungan Elo otomatis).
Semua pengujian berjalan TANPA UI dan memakai folder sementara,
sehingga data asli di folder data/ tidak tersentuh.

"""

import os
import shutil
import tempfile
import unittest

from src import algoritma, pairing
from src.models import InfoTurnamen, Papan, PemainCatur, buat_kode_turnamen, format_poin
from src.pairing import HITAM, PUTIH, PesertaPairing
from src.services import TurnamenManager
from src.storage import StorageCSV, StoragePairing, StorageTurnamen
from src.validator import (
    validasi_hasil_babak,
    validasi_id_unik,
    validasi_jumlah_babak,
    validasi_pemain_baru,
    validasi_rating,
    validasi_skor_babak,
)


class DasarUji(unittest.TestCase):
    """Kelas dasar: menyiapkan folder sementara dan manager baru untuk tiap test."""

    def setUp(self):
        """Membuat folder sementara, storage, dan manager baru untuk setiap test."""
        self.temp_dir = tempfile.mkdtemp()
        self.csv_path = os.path.join(self.temp_dir, "peserta.csv")
        self.json_path = os.path.join(self.temp_dir, "info.json")
        self.pairing_path = os.path.join(self.temp_dir, "pairing.json")
        self.storage = StorageCSV(self.csv_path)
        self.storage_info = StorageTurnamen(self.json_path)
        self.storage_pairing = StoragePairing(self.pairing_path)
        self.manager = TurnamenManager(self.storage, self.storage_info, self.storage_pairing)

    def tearDown(self):
        """Menghapus folder sementara setelah test selesai."""
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def siapkan_turnamen(self, jumlah_pemain=4, babak=3):
        """Mengatur turnamen dan mendaftarkan beberapa pemain."""
        self.manager.atur_turnamen("LIGA CATUR UNILA", babak)
        return [
            self.manager.daftar_pemain_baru(f"Pemain {i}", "Univ A", 1500 - i * 10)
            for i in range(1, jumlah_pemain + 1)
        ]


class TestAlgoritma(unittest.TestCase):
    """Pengujian algoritma sorting & searching murni."""

    def test_merge_sort_urut_dan_stabil(self):
        """Merge Sort menghasilkan urutan benar (naik/turun), stabil, dan tidak mengubah data asli."""
        data = [("b", 2), ("a", 2), ("c", 1), ("d", 3)]
        naik = algoritma.merge_sort(data, key=lambda x: x[1])
        self.assertEqual([x[0] for x in naik], ["c", "b", "a", "d"])  # b sebelum a (stabil)
        turun = algoritma.merge_sort(data, key=lambda x: x[1], reverse=True)
        self.assertEqual([x[0] for x in turun], ["d", "b", "a", "c"])
        self.assertEqual(algoritma.merge_sort([]), [])
        self.assertEqual(data[0], ("b", 2))  # data asli tidak berubah

    def test_merge_sort_sama_dengan_sorted_bawaan(self):
        """Hasil Merge Sort identik dengan sorted() bawaan Python."""
        angka = [5, 3, 9, 1, 5, 7, 2, 8, 0, 4, 6]
        self.assertEqual(algoritma.merge_sort(angka), sorted(angka))
        self.assertEqual(algoritma.merge_sort(angka, reverse=True), sorted(angka, reverse=True))

    def test_binary_search(self):
        """Binary Search menemukan elemen (awal, tengah, akhir) dan mengembalikan -1 bila tidak ada."""
        data = [1, 3, 5, 7, 9, 11]
        self.assertEqual(algoritma.binary_search(data, 7), 3)
        self.assertEqual(algoritma.binary_search(data, 1), 0)
        self.assertEqual(algoritma.binary_search(data, 11), 5)
        self.assertEqual(algoritma.binary_search(data, 4), -1)
        self.assertEqual(algoritma.binary_search([], 4), -1)

    def test_kunci_alami_dan_cari_kata_kunci(self):
        """Kunci natural mengurutkan 'PLYR-2' sebelum 'PLYR-10'; pencarian kata kunci multi-bidang."""
        ids = ["PLYR-10", "PLYR-2", "PLYR-1"]
        urut = algoritma.merge_sort(ids, key=algoritma.kunci_alami)
        self.assertEqual(urut, ["PLYR-1", "PLYR-2", "PLYR-10"])

        orang = [{"n": "ivan", "i": "Unila"}, {"n": "Ani", "i": "ITERA"}]
        hasil = algoritma.cari_kata_kunci(orang, "ter", lambda x: x["n"], lambda x: x["i"])
        self.assertEqual(hasil, [orang[1]])
        self.assertEqual(len(algoritma.cari_kata_kunci(orang, "  ", lambda x: x["n"])), 2)


class TestModelDanValidasi(unittest.TestCase):
    """Pengujian validasi input, model data, dan pembuatan kode turnamen."""

    def test_validasi_batas_input(self):
        """Validasi rating, jumlah babak, dan skor menolak nilai di luar batas dengan ValueError."""
        validasi_rating(1200)
        validasi_jumlah_babak(5)
        validasi_skor_babak(0.5)
        validasi_hasil_babak(3, 5, 1.0)
        for fungsi, nilai in [
            (validasi_rating, 50),
            (validasi_rating, 4000),
            (validasi_rating, 1500.5),
            (validasi_jumlah_babak, 0),
            (validasi_jumlah_babak, 16),
            (validasi_skor_babak, 0.3),
        ]:
            with self.subTest(fungsi=fungsi.__name__, nilai=nilai):
                with self.assertRaises(ValueError):
                    fungsi(nilai)
        with self.assertRaises(ValueError):
            validasi_hasil_babak(6, 5, 1.0)

    def test_field_wajib_dan_id_unik(self):
        """Field wajib kosong ditolak dan ID duplikat terdeteksi tanpa peduli huruf besar/kecil."""
        validasi_pemain_baru("P001", "Budi", "Univ A", 1500)
        for args in [("", "Budi", "U", 1500), ("P1", " ", "U", 1500), ("P1", "Budi", "", 1500)]:
            with self.assertRaises(ValueError):
                validasi_pemain_baru(*args)
        p1 = PemainCatur("P001", "Budi", "Univ A", 1500)
        with self.assertRaises(ValueError) as ctx:
            validasi_id_unik("p001", [p1])
        self.assertIn("sudah terdaftar", str(ctx.exception))

    def test_serialisasi_round_trip_dan_csv_lama(self):
        """to_dict/from_dict konsisten (round-trip) dan CSV versi lama tanpa kolom lawan tetap terbaca."""
        p = PemainCatur(
            "P001", "Budi", "Univ A", 1600, 3, [1.0, 0.5, 0.0], 4.5, "Aktif", ["P2", "BYE", ""]
        )
        d = p.to_dict()
        self.assertEqual(d["skor_babak"], "1.0;0.5;0.0")
        self.assertEqual(d["lawan_babak"], "P2;BYE;")
        p2 = PemainCatur.from_dict(d)
        self.assertEqual(p2.skor_babak, p.skor_babak)
        self.assertEqual(p2.lawan_babak, ["P2", "BYE", ""])
        self.assertEqual(p2.total_poin, 1.5)
        self.assertEqual(p2.babak_dimainkan, 2)

        # CSV versi lama (tanpa kolom lawan_babak) tetap terbaca
        lama = PemainCatur.from_dict({
            "id_pemain": "P9", "nama": "Lama", "instansi": "U", "rating": "1300",
            "jumlah_babak": "2", "skor_babak": "1.0;0.0", "tie_break": "0.0", "status": "Aktif",
        })
        self.assertEqual(lama.lawan_babak, ["", ""])

    def test_buat_kode_turnamen(self):
        """Kode turnamen dibuat dari inisial kata dan tahun; nama terlalu pendek ditolak."""
        self.assertEqual(buat_kode_turnamen("Open Catur Unila 2026"), "OCU26")
        self.assertEqual(buat_kode_turnamen("Piala Rektor"), "PR")
        self.assertEqual(buat_kode_turnamen("Unila"), "UNI")
        self.assertEqual(buat_kode_turnamen("a b c d e f 2025"), "ABCD25")
        with self.assertRaises(ValueError):
            InfoTurnamen("ab")  # terlalu pendek


class TestStorage(DasarUji):
    """Pengujian pembacaan/penulisan file dan ketahanan terhadap file rusak."""

    def test_simpan_dan_muat_ulang(self):
        """Data tersimpan ke CSV lalu termuat kembali sama persis; file sementara dibersihkan."""
        p1 = PemainCatur("P001", "Budi", "Univ A", 1500, 5, [1.0, 0.5, 1.0, 0.0, 1.0])
        p2 = PemainCatur("P002", "Ani", "Univ B", 1400)
        self.storage.simpan_semua([p1, p2])
        daftar = self.storage.muat_semua()
        self.assertEqual([p.id_pemain for p in daftar], ["P001", "P002"])
        self.assertEqual(daftar[0].skor_babak, [1.0, 0.5, 1.0, 0.0, 1.0])
        self.assertFalse(os.path.exists(self.csv_path + ".tmp"))  # file sementara dibersihkan

    def test_tambah_satu_mode_append(self):
        """Mode append menambah satu baris tanpa menghapus data lama."""
        self.storage.simpan_semua([PemainCatur("P001", "Budi", "Univ A", 1500)])
        self.storage.tambah_satu(PemainCatur("P002", "Ani", "Univ B", 1400))
        self.assertEqual(len(self.storage.muat_semua()), 2)

    def test_file_hilang_dibuat_otomatis(self):
        """File CSV yang hilang dibuat ulang otomatis tanpa error."""
        if os.path.exists(self.csv_path):
            os.remove(self.csv_path)
        self.assertEqual(self.storage.muat_semua(), [])
        self.assertTrue(os.path.exists(self.csv_path))

    def test_baris_corrupt_dilewati_tanpa_crash(self):
        """Baris rusak dilewati dan dicatat; aplikasi tidak crash."""
        with open(self.csv_path, "w", encoding="utf-8") as f:
            f.write("id_pemain,nama,instansi,rating,skor_babak\n")
            f.write("P001,Budi,Univ A,1500,1.0;0.5\n")        # valid
            f.write("P002,Ani,Univ B,abc,1.0;0.5\n")           # rating bukan angka
            f.write("P003,Cici,Univ C,1500,1.0;9.9\n")         # skor tidak valid
        daftar = self.storage.muat_semua()
        self.assertEqual([p.id_pemain for p in daftar], ["P001"])
        self.assertEqual(len(self.storage.baris_corrupt), 2)

    def test_file_kosong_0_byte_tetap_aman(self):
        """File CSV 0 byte tetap aman untuk ditambah data."""
        with open(self.csv_path, "w", encoding="utf-8"):
            pass  # file 0 byte
        self.storage.tambah_satu(PemainCatur("P001", "Budi", "Univ A", 1500))
        self.assertEqual(len(self.storage.muat_semua()), 1)

    def test_info_turnamen_json(self):
        """Info turnamen tersimpan ke JSON; JSON rusak tidak membuat crash."""
        self.storage_info.simpan(InfoTurnamen("Open Catur Unila 2026", 7))
        info = self.storage_info.muat()
        self.assertEqual((info.nama, info.kode, info.jumlah_babak), ("Open Catur Unila 2026", "OCU26", 7))

        with open(self.json_path, "w", encoding="utf-8") as f:
            f.write("{rusak")
        info = self.storage_info.muat()  # tidak crash
        self.assertFalse(info.sudah_diatur)
        self.assertTrue(self.storage_info.peringatan)


class TestTurnamenManager(DasarUji):
    """Pengujian logika bisnis: ID otomatis, CRUD, hasil, tie-break, sorting, searching."""

    def test_id_otomatis_setelah_turnamen_diatur(self):
        """ID dibuat otomatis setelah turnamen diatur, tidak bentrok setelah hapus, dan permanen."""
        with self.assertRaises(ValueError):  # turnamen belum diatur
            self.manager.daftar_pemain_baru("Budi", "Univ A")

        pemain = self.siapkan_turnamen(3)
        self.assertEqual([p.id_pemain for p in pemain], ["OCU26-001", "OCU26-002", "OCU26-003"])

        # Nomor tidak bentrok setelah pemain dihapus
        self.manager.hapus_pemain("OCU26-002")
        baru = self.manager.daftar_pemain_baru("Pemain Baru", "Univ B")
        self.assertEqual(baru.id_pemain, "OCU26-004")

        # Tersimpan permanen: manager baru membaca data & info yang sama
        manager2 = TurnamenManager(StorageCSV(self.csv_path), StorageTurnamen(self.json_path))
        self.assertEqual(manager2.info.kode, "OCU26")
        self.assertEqual(manager2.buat_id_pemain(), "OCU26-005")

    def test_ganti_nama_turnamen_mempertahankan_kode_jika_ada_peserta(self):
        """Mengganti nama turnamen tidak mengubah kode ID bila sudah ada peserta."""
        self.siapkan_turnamen(2)
        self.manager.atur_turnamen("Open Catur Unila 2026 (Revisi)", 3)
        self.assertEqual(self.manager.info.kode, "OCU26")
        self.assertEqual(self.manager.buat_id_pemain(), "OCU26-003")

    def test_ubah_jumlah_babak_dan_proteksi_hasil(self):
        """Jumlah babak dapat ditambah, tetapi tidak boleh dikurangi bila babak sudah berisi hasil."""
        p = self.siapkan_turnamen(2, babak=3)
        self.manager.atur_turnamen("Open Catur Unila 2026", 5)
        self.assertEqual(len(p[0].skor_babak), 5)
        self.manager.catat_hasil_pertandingan(p[0].id_pemain, p[1].id_pemain, 5, 1.0)
        with self.assertRaises(ValueError):  # babak 5 sudah berisi hasil
            self.manager.atur_turnamen("Open Catur Unila 2026", 4)

    def test_binary_search_cari_pemain_by_id(self):
        """Pencarian ID persis memakai Binary Search, tidak peka huruf besar/kecil."""
        self.siapkan_turnamen(10)
        self.assertEqual(self.manager.cari_pemain_by_id("OCU26-005").nama, "Pemain 5")
        self.assertEqual(self.manager.cari_pemain_by_id("ocu26-010").nama, "Pemain 10")  # huruf kecil
        self.assertIsNone(self.manager.cari_pemain_by_id("OCU26-999"))
        with self.assertRaises(ValueError):
            self.manager.cari_pemain_by_id(123)

    def test_cari_kata_kunci_per_bidang(self):
        """Pencarian kata kunci per bidang (termasuk ID) dan penolakan bidang tidak dikenal."""
        self.manager.atur_turnamen("Open Catur Unila 2026", 3)
        self.manager.daftar_pemain_baru("Budi Santoso", "Universitas Lampung")
        self.manager.daftar_pemain_baru("Ani Lestari", "ITERA")
        self.assertEqual(len(self.manager.cari_kata_kunci("budi")), 1)
        self.assertEqual(len(self.manager.cari_kata_kunci("itera", "instansi")), 1)
        self.assertEqual(len(self.manager.cari_kata_kunci("itera", "nama")), 0)
        self.assertEqual(len(self.manager.cari_kata_kunci("ocu26-002", "id")), 1)  # pencarian ID bekerja
        self.assertEqual(len(self.manager.cari_kata_kunci("")), 2)
        with self.assertRaises(ValueError):
            self.manager.cari_kata_kunci("x", "bidang_ngawur")

    def test_sorting_klasemen_multi_kriteria(self):
        """Klasemen terurut berdasarkan poin, lalu tie-break, lalu rating."""
        def pemain(i, rating, tb, skor):
            """Membuat pemain uji dengan skor dan tie-break tertentu."""
            p = PemainCatur(f"P{i}", f"N{i}", "U", rating, 5, skor)
            p.tie_break = tb
            return p

        self.manager.daftar_pemain = [
            pemain(1, 1500, 10.0, [1, 1, 1, 0, 0]),
            pemain(2, 1600, 12.0, [1, 1, 1, 0, 0]),
            pemain(3, 1400, 12.0, [1, 1, 0.5, 0.5, 0]),
            pemain(4, 1700, 12.0, [1, 0.5, 0.5, 0.5, 0.5]),
            pemain(5, 1000, 0.0, [1, 1, 1, 1, 0]),  # poin tertinggi
        ]
        urutan = [p.id_pemain for p in self.manager.get_klasemen()]
        self.assertEqual(urutan, ["P5", "P4", "P2", "P3", "P1"])

    def test_urutkan_per_kolom(self):
        """Pengurutan per kolom naik/turun dan penolakan kolom tidak dikenal."""
        self.siapkan_turnamen(3)
        nama_turun = [p.nama for p in self.manager.urutkan_pemain(kolom="nama", turun=True)]
        self.assertEqual(nama_turun, ["Pemain 3", "Pemain 2", "Pemain 1"])
        rating_naik = [p.rating for p in self.manager.urutkan_pemain(kolom="rating", turun=False)]
        self.assertEqual(rating_naik, sorted(rating_naik))
        with self.assertRaises(ValueError):
            self.manager.urutkan_pemain(kolom="tidak_ada")

    def test_elo_rating(self):
        """Perhitungan expected score dan rating baru Elo, termasuk batas 100-3500."""
        m = self.manager
        self.assertAlmostEqual(m.hitung_expected_score(1500, 1500), 0.5, places=4)
        self.assertAlmostEqual(
            m.hitung_expected_score(1900, 1500) + m.hitung_expected_score(1500, 1900), 1.0, places=4
        )
        self.assertEqual(m.hitung_rating_baru(1500, 1.0, 0.5), 1510)
        self.assertEqual(m.hitung_rating_baru(1500, 0.0, 0.5), 1490)
        self.assertEqual(m.hitung_rating_baru(100, 0.0, 1.0), 100)
        self.assertEqual(m.hitung_rating_baru(3500, 1.0, 0.0), 3500)

    def test_args_kwargs_filter_dan_update(self):
        """Uji *args (akumulasi poin), **kwargs (filter & update), dan validasinya."""
        self.assertEqual(self.manager.hitung_akumulasi_poin(1.0, 0.5, 1.0, 0.0, 1.0), 3.5)
        self.assertEqual(self.manager.hitung_akumulasi_poin(), 0)
        with self.assertRaises(ValueError):
            self.manager.hitung_akumulasi_poin(1.0, 2.0)

        self.manager.atur_turnamen("Open Catur Unila 2026", 3)
        self.manager.daftar_pemain_baru("Budi", "Univ A", 1600)
        self.manager.daftar_pemain_baru("Ani", "Univ B", 1400)
        self.manager.daftar_pemain_baru("Cici", "Univ A", 1500)
        self.manager.update_atribut_pemain("OCU26-002", status="Drop")

        self.assertEqual(len(self.manager.filter_pemain(status="Aktif")), 2)
        self.assertEqual(len(self.manager.filter_pemain(rating_min=1450, instansi="univ a")), 2)
        self.assertEqual(len(self.manager.filter_pemain(nama_contains="ani", status="Drop")), 1)
        with self.assertRaises(ValueError):
            self.manager.filter_pemain(kriteria_ngawur=1)
        with self.assertRaises(ValueError):
            self.manager.update_atribut_pemain("OCU26-001", jumlah_babak=9)  # atribut tidak boleh diubah
        with self.assertRaises(ValueError):
            self.manager.update_atribut_pemain("OCU26-001", rating=99)

    def test_catat_hasil_pertandingan_dan_buchholz(self):
        """Hasil pertandingan mengisi skor kedua pemain dan Buchholz dihitung dari lawan nyata."""
        p1, p2, p3, p4 = self.siapkan_turnamen(4, babak=3)
        m = self.manager
        # Babak 1: P1 menang vs P2, P3 remis vs P4
        m.catat_hasil_pertandingan(p1.id_pemain, p2.id_pemain, 1, 1.0)
        m.catat_hasil_pertandingan(p3.id_pemain, p4.id_pemain, 1, 0.5)
        # Babak 2: P1 menang vs P3, P2 menang vs P4
        m.catat_hasil_pertandingan(p1.id_pemain, p3.id_pemain, 2, 1.0)
        m.catat_hasil_pertandingan(p2.id_pemain, p4.id_pemain, 2, 1.0)

        self.assertEqual(
            (p1.total_poin, p2.total_poin, p3.total_poin, p4.total_poin), (2.0, 1.0, 0.5, 0.5)
        )
        self.assertEqual(p2.skor_babak[0], 0.0)           # lawan otomatis mendapat 1 - skor
        self.assertEqual(p1.lawan_babak[:2], [p2.id_pemain, p3.id_pemain])
        # Buchholz P1 = poin P2 + poin P3 = 1.0 + 0.5 ; P2 = P1 + P4 = 2.0 + 0.5
        self.assertEqual(p1.tie_break, 1.5)
        self.assertEqual(p2.tie_break, 2.5)
        self.assertEqual(m.hitung_tie_break(p1.id_pemain), 1.5)

        # Data tersimpan ke file
        dimuat = {p.id_pemain: p for p in self.storage.muat_semua()}
        self.assertEqual(dimuat[p1.id_pemain].lawan_babak[:2], [p2.id_pemain, p3.id_pemain])

    def test_aturan_swiss_dan_validasi_hasil(self):
        """Aturan Swiss: rematch, bentrok babak, skor tidak valid, dan pemain non-aktif ditolak."""
        p1, p2, p3, _ = self.siapkan_turnamen(4, babak=3)
        m = self.manager
        m.catat_hasil_pertandingan(p1.id_pemain, p2.id_pemain, 1, 1.0)
        with self.assertRaises(ValueError):   # rematch pada babak lain
            m.catat_hasil_pertandingan(p1.id_pemain, p2.id_pemain, 2, 0.5)
        with self.assertRaises(ValueError):   # P1 sudah punya lawan lain di babak 1
            m.catat_hasil_pertandingan(p1.id_pemain, p3.id_pemain, 1, 1.0)
        with self.assertRaises(ValueError):   # melawan diri sendiri
            m.catat_hasil_pertandingan(p1.id_pemain, p1.id_pemain, 2, 1.0)
        with self.assertRaises(ValueError):   # skor tidak valid
            m.catat_hasil_pertandingan(p1.id_pemain, p3.id_pemain, 2, 0.3)
        with self.assertRaises(ValueError):   # babak di luar jumlah
            m.catat_hasil_pertandingan(p1.id_pemain, p3.id_pemain, 9, 1.0)
        # Koreksi hasil pasangan yang sama diperbolehkan
        m.catat_hasil_pertandingan(p1.id_pemain, p2.id_pemain, 1, 0.5)
        self.assertEqual((p1.skor_babak[0], p2.skor_babak[0]), (0.5, 0.5))
        # Pemain non-aktif tidak boleh bertanding
        m.update_atribut_pemain(p3.id_pemain, status="Drop")
        with self.assertRaises(ValueError):
            m.catat_hasil_pertandingan(p1.id_pemain, p3.id_pemain, 2, 1.0)

    def test_catat_bye_dan_skor_manual(self):
        """BYE memberi 1 poin tanpa lawan; pencatatan skor manual divalidasi."""
        p1, p2 = self.siapkan_turnamen(2, babak=3)[:2]
        self.manager.catat_bye(p1.id_pemain, 1)
        self.assertEqual((p1.skor_babak[0], p1.lawan_babak[0]), (1.0, "BYE"))
        self.assertEqual(p1.simbol_babak(0), "1")
        self.assertEqual(p1.simbol_babak(1), "–")
        self.manager.catat_skor_babak(p2.id_pemain, 2, 0.5)
        self.assertEqual(p2.skor_babak[1], 0.5)
        with self.assertRaises(ValueError):
            self.manager.catat_skor_babak(p2.id_pemain, 4, 1.0)
        with self.assertRaises(ValueError):
            self.manager.catat_skor_babak(p2.id_pemain, 1, 0.3)

    def test_hapus_pemain_dan_proteksi(self):
        """Peserta tanpa hasil boleh dihapus; yang sudah bertanding ditolak."""
        p1, p2, p3 = self.siapkan_turnamen(3)
        self.manager.hapus_pemain(p3.id_pemain)
        self.assertEqual(len(self.manager.daftar_pemain), 2)
        self.assertIsNone(self.manager.cari_pemain_by_id(p3.id_pemain))
        self.manager.catat_hasil_pertandingan(p1.id_pemain, p2.id_pemain, 1, 1.0)
        with self.assertRaises(ValueError):  # sudah punya hasil
            self.manager.hapus_pemain(p1.id_pemain)
        with self.assertRaises(ValueError):
            self.manager.hapus_pemain("TIDAK-ADA")

    def test_rollback_jika_penyimpanan_gagal(self):
        """Jika penyimpanan gagal, perubahan di memori dikembalikan (rollback)."""
        p1, p2 = self.siapkan_turnamen(2)

        def gagal(_daftar):
            """Meniru kegagalan penyimpanan (disk penuh)."""
            raise ValueError("disk penuh")

        self.manager.storage.simpan_semua = gagal
        with self.assertRaises(ValueError):
            self.manager.catat_hasil_pertandingan(p1.id_pemain, p2.id_pemain, 1, 1.0)
        self.assertEqual((p1.skor_babak[0], p1.lawan_babak[0], p1.tie_break), (0.0, "", 0.0))
        with self.assertRaises(ValueError):
            self.manager.update_atribut_pemain(p1.id_pemain, rating=1700)
        self.assertEqual(p1.rating, 1490)

    def test_ringkasan(self):
        """Ringkasan jumlah peserta, aktif, dan babak berjalan akurat."""
        self.assertEqual(self.manager.ringkasan()["peserta"], 0)
        p1, p2 = self.siapkan_turnamen(2)
        self.manager.catat_hasil_pertandingan(p1.id_pemain, p2.id_pemain, 1, 1.0)
        info = self.manager.ringkasan()
        self.assertEqual((info["peserta"], info["aktif"], info["babak_berjalan"]), (2, 2, 1))


def muat_ulang(dasar):
    """Membuat manager baru dari file yang sama (meniru membuka aplikasi kembali)."""
    return TurnamenManager(
        StorageCSV(dasar.csv_path), StorageTurnamen(dasar.json_path), StoragePairing(dasar.pairing_path)
    )


class TestAlgoritmaPairing(unittest.TestCase):
    """Pengujian algoritma pairing Swiss murni (tanpa file)."""

    @staticmethod
    def buat(n):
        """Membuat n peserta bernomor awal 1..n dengan poin 0."""
        return [PesertaPairing(f"P{i}", i) for i in range(1, n + 1)]

    def test_babak_1_separuh_atas_lawan_separuh_bawah(self):
        """Babak 1: S1[i] vs S2[i] (1-5, 2-6, 3-7, 4-8); warna Putih bergantian per papan."""
        hasil = pairing.buat_pairing(self.buat(8))
        self.assertEqual(
            [(a.id_pemain, b.id_pemain) for a, b in hasil.pasangan],
            [("P1", "P5"), ("P6", "P2"), ("P3", "P7"), ("P8", "P4")],
        )
        self.assertIsNone(hasil.bye)

    def test_bye_pemain_terbawah_dan_tidak_berulang(self):
        """Jumlah ganjil: BYE untuk poin terendah/peringkat terbawah, tidak berulang pada pemain sama."""
        peserta = self.buat(5)
        pernah = set()
        for _ in range(3):
            hasil = pairing.buat_pairing(peserta)
            self.assertIsNotNone(hasil.bye)
            self.assertNotIn(hasil.bye.id_pemain, pernah)
            pernah.add(hasil.bye.id_pemain)
            hasil.bye.pernah_bye = True
            hasil.bye.poin += 1
            for putih, hitam in hasil.pasangan:
                putih.lawan.add(hitam.id_pemain)
                hitam.lawan.add(putih.id_pemain)
                putih.warna.append(PUTIH)
                hitam.warna.append(HITAM)
                putih.poin += 1
        self.assertEqual(len(pernah), 3)

    def test_turnamen_penuh_tanpa_rematch_dan_warna_seimbang(self):
        """12 peserta x 5 babak (hasil acak-tetap): tak ada rematch, tak ada warna sama 3x berturut."""
        peserta = self.buat(12)
        hasil_urut = [1.0, 0.5, 0.0, 1.0, 0.0, 0.5]
        k = 0
        for _ in range(5):
            hasil = pairing.buat_pairing(peserta)
            self.assertEqual(hasil.peringatan, [])
            for putih, hitam in hasil.pasangan:
                self.assertNotIn(hitam.id_pemain, putih.lawan)
                skor = hasil_urut[k % len(hasil_urut)]
                k += 1
                putih.poin += skor
                hitam.poin += 1 - skor
                putih.lawan.add(hitam.id_pemain)
                hitam.lawan.add(putih.id_pemain)
                putih.warna.append(PUTIH)
                hitam.warna.append(HITAM)
        for p in peserta:
            semua = "".join(p.warna)
            self.assertNotIn("PPP", semua)
            self.assertNotIn("HHH", semua)
            self.assertLessEqual(abs(p.selisih_warna), 2)

    def test_warna_mengikuti_preferensi(self):
        """Pemain yang sebelumnya Putih mendapat Hitam bila lawannya tidak keberatan."""
        a, b = PesertaPairing("A", 1, warna=[PUTIH]), PesertaPairing("B", 2, warna=[HITAM])
        putih, hitam = pairing.tentukan_warna(a, b)
        self.assertEqual((putih.id_pemain, hitam.id_pemain), ("B", "A"))
        # Dua pemain wajib warna sama (sama-sama harus Putih) tidak boleh dipasangkan pada mode ketat
        c, d = PesertaPairing("C", 3, warna=[HITAM, HITAM]), PesertaPairing("D", 4, warna=[HITAM, HITAM])
        self.assertFalse(pairing.boleh_bertemu(c, d, ketat=True))
        self.assertTrue(pairing.boleh_bertemu(c, d, ketat=False))

    def test_tidak_ada_pairing_bila_semua_sudah_bertemu(self):
        """Dua peserta yang sudah pernah bertemu tidak dipasangkan lagi (PairingGagal)."""
        a, b = PesertaPairing("A", 1, lawan={"B"}), PesertaPairing("B", 2, lawan={"A"})
        with self.assertRaises(pairing.PairingGagal):
            pairing.buat_pairing([a, b])
        with self.assertRaises(pairing.PairingGagal):
            pairing.buat_pairing([a])

    def test_urutan_papan_seperti_swiss_manager(self):
        """Papan diurutkan: poin tertinggi dulu, lalu jumlah poin, lalu SNo terkecil."""
        def p(no, poin):
            return PesertaPairing(f"P{no}", no, poin=poin)

        pasangan = [
            (p(8, 2), p(12, 2)), (p(2, 1), p(1, 0.5)), (p(5, 3), p(10, 3.5)),
            (p(9, 3), p(7, 2.5)), (p(4, 2), p(6, 2)), (p(3, 1.5), p(11, 1)),
        ]
        urut = [(a.no_awal, b.no_awal) for a, b in pairing.urutkan_papan(pasangan)]
        self.assertEqual(urut, [(5, 10), (9, 7), (4, 6), (8, 12), (3, 11), (2, 1)])


class TestEloOtomatis(DasarUji):
    """Elo kedua pemain berubah otomatis setiap hasil pertandingan dicatat."""

    def buat_dua_pemain(self, rating_a=1800, rating_b=2000):
        """Mendaftarkan A dan B, memasangkan babak 1, mengembalikan (A, B, papan)."""
        self.manager.atur_turnamen("Open Catur Unila 2026", 3)
        a = self.manager.daftar_pemain_baru("Pemain A", "Univ A", rating_a)
        b = self.manager.daftar_pemain_baru("Pemain B", "Univ B", rating_b)
        papan = self.manager.pairing_babak(1)[0]
        return a, b, papan

    def skor_putih_untuk_menang(self, papan, pemenang):
        """Skor Putih agar `pemenang` yang menang pada papan tersebut."""
        return 1.0 if papan.putih == pemenang.id_pemain else 0.0

    def test_a_1800_menang_lawan_b_2000(self):
        """Contoh utama: A (1800) menang vs B (2000) -> A +15 = 1815, B -15 = 1985."""
        a, b, papan = self.buat_dua_pemain()
        self.assertAlmostEqual(self.manager.hitung_expected_score(1800, 2000), 0.2403, places=4)
        self.manager.catat_hasil_papan(1, papan.nomor, self.skor_putih_untuk_menang(papan, a))
        self.assertEqual((a.rating, b.rating), (1815, 1985))
        self.assertEqual((a.elo_babak[0], b.elo_babak[0]), (15, -15))
        self.assertEqual((a.perubahan_elo, b.perubahan_elo), (15, -15))
        self.assertEqual((a.rating_awal, b.rating_awal), (1800, 2000))

    def test_b_2000_menang_dan_remis(self):
        """Unggulan menang: sedikit naik (+5/-5); remis: yang lemah naik (+5), yang kuat turun (-5)."""
        a, b, papan = self.buat_dua_pemain()
        self.manager.catat_hasil_papan(1, papan.nomor, self.skor_putih_untuk_menang(papan, b))
        self.assertEqual((a.rating, b.rating), (1795, 2005))
        self.manager.catat_hasil_papan(1, papan.nomor, 0.5)  # koreksi menjadi remis
        self.assertEqual((a.rating, b.rating), (1805, 1995))

    def test_total_elo_nol_dan_hasil_dihapus_mengembalikan_rating(self):
        """Elo zero-sum; menghapus hasil mengembalikan rating awal kedua pemain."""
        a, b, papan = self.buat_dua_pemain(1650, 1720)
        for skor in (1.0, 0.5, 0.0):
            self.manager.catat_hasil_papan(1, papan.nomor, skor)
            self.assertEqual(a.rating + b.rating, 1650 + 1720)
        self.manager.catat_hasil_papan(1, papan.nomor, None)
        self.assertEqual((a.rating, b.rating), (1650, 1720))
        self.assertEqual((a.elo_babak, b.elo_babak), ([0, 0, 0], [0, 0, 0]))

    def test_elo_tersimpan_dan_dimuat_ulang(self):
        """Rating, rating awal, dan perubahan Elo bertahan setelah aplikasi dibuka kembali."""
        a, b, papan = self.buat_dua_pemain()
        self.manager.catat_hasil_papan(1, papan.nomor, self.skor_putih_untuk_menang(papan, a))
        baru = muat_ulang(self)
        a2, b2 = baru.cari_pemain_by_id(a.id_pemain), baru.cari_pemain_by_id(b.id_pemain)
        self.assertEqual((a2.rating, b2.rating, a2.rating_awal, a2.elo_babak[0]), (1815, 1985, 1800, 15))

    def test_elo_beberapa_babak_memakai_rating_awal_babak(self):
        """Babak 2 memakai rating hasil babak 1 sebagai dasar perhitungan expected score."""
        m = self.manager
        m.atur_turnamen("Open Catur Unila 2026", 3)
        pemain = [m.daftar_pemain_baru(f"P{i}", "U", r) for i, r in enumerate([2000, 1900, 1800, 1700], 1)]
        harapan = {p.id_pemain: p.rating for p in pemain}
        for babak in (1, 2):
            papan_babak = m.pairing_babak(babak)
            awal = dict(harapan)
            for papan in papan_babak:
                m.catat_hasil_papan(babak, papan.nomor, 1.0)  # Putih selalu menang
                baru_p, baru_h = m.hitung_rating_pasangan(awal[papan.putih], awal[papan.hitam], 1.0)
                harapan[papan.putih], harapan[papan.hitam] = baru_p, baru_h
        for p in pemain:
            self.assertEqual(p.rating, harapan[p.id_pemain])
            self.assertEqual(p.rating, p.rating_awal + sum(p.elo_babak))

    def test_ubah_rating_awal_menghitung_ulang_elo(self):
        """Mengubah rating awal pemain menghitung ulang Elo seluruh pertandingannya."""
        a, b, papan = self.buat_dua_pemain()
        self.manager.catat_hasil_papan(1, papan.nomor, self.skor_putih_untuk_menang(papan, a))
        self.manager.update_atribut_pemain(a.id_pemain, rating_awal=2000)  # kini setara 2000 vs 2000
        self.assertEqual((a.rating, b.rating), (2010, 1990))


class TestPairingManager(DasarUji):
    """Alur pairing per babak pada TurnamenManager."""

    def siapkan(self, jumlah=8, babak=3):
        """Mengatur turnamen dan mendaftarkan `jumlah` pemain dengan rating menurun."""
        self.manager.atur_turnamen("Open Catur Unila 2026", babak)
        return [self.manager.daftar_pemain_baru(f"Pemain {i}", "Univ A", 1700 - i * 25) for i in range(1, jumlah + 1)]

    def selesaikan_babak(self, babak, skor=1.0):
        """Mengisi semua papan babak dengan skor Putih yang sama."""
        for papan in self.manager.daftar_papan(babak):
            if not papan.bye:
                self.manager.catat_hasil_papan(babak, papan.nomor, skor)

    def test_pairing_harus_berurutan_dan_menunggu_hasil(self):
        """Babak 2 tidak bisa dipairing sebelum babak 1 dipairing dan seluruh hasilnya lengkap."""
        self.siapkan()
        m = self.manager
        with self.assertRaises(ValueError):
            m.pairing_babak(2)
        m.pairing_babak(1)
        with self.assertRaises(ValueError):
            m.pairing_babak(1)       # sudah dipairing
        with self.assertRaises(ValueError):
            m.pairing_babak(2)       # hasil babak 1 belum lengkap
        self.assertIn("babak 1", m.alasan_belum_bisa_pairing(2))
        self.selesaikan_babak(1)
        self.assertIsNone(m.alasan_belum_bisa_pairing(2))
        with self.assertRaises(ValueError):
            m.pairing_babak(3)       # melompati babak 2
        with self.assertRaises(ValueError):
            m.pairing_babak(4)       # di luar jumlah babak
        m.pairing_babak(2)
        self.assertEqual(m.babak_terpairing(), 2)

    def test_tidak_ada_rematch_antar_babak(self):
        """Pasangan pada tiap babak berbeda dari babak-babak sebelumnya."""
        self.siapkan(10, babak=5)
        sudah = set()
        for babak in range(1, 6):
            for papan in self.manager.pairing_babak(babak):
                if not papan.bye:
                    kunci = frozenset((papan.putih, papan.hitam))
                    self.assertNotIn(kunci, sudah)
                    sudah.add(kunci)
            self.selesaikan_babak(babak, 0.5 if babak % 2 else 1.0)
        self.assertEqual(len(sudah), 25)

    def test_pendaftaran_ditutup_setelah_babak_1_dan_dibuka_saat_pairing_dihapus(self):
        """Peserta baru tidak diterima setelah babak 1 dipairing; menghapus pairing membukanya lagi."""
        self.siapkan(4)
        m = self.manager
        self.assertTrue(m.pendaftaran_dibuka())
        m.pairing_babak(1)
        self.assertFalse(m.pendaftaran_dibuka())
        with self.assertRaises(ValueError):
            m.daftar_pemain_baru("Terlambat", "Univ Z", 1500)
        with self.assertRaises(ValueError):
            m.hapus_pemain("OCU26-001")        # sudah masuk pairing
        m.hapus_pairing_babak(1)
        self.assertTrue(m.pendaftaran_dibuka())
        self.assertEqual(m.nomor_awal("OCU26-001"), 0)
        m.daftar_pemain_baru("Terlambat", "Univ Z", 1500)

    def test_hapus_pairing_hanya_babak_terakhir_dan_elo_kembali(self):
        """Hanya babak terakhir yang bisa dihapus; hasil & Elo babak itu ikut dibatalkan."""
        self.siapkan(4)
        m = self.manager
        m.pairing_babak(1)
        self.selesaikan_babak(1)
        rating_setelah_b1 = {p.id_pemain: p.rating for p in m.daftar_pemain}
        m.pairing_babak(2)
        self.selesaikan_babak(2)
        with self.assertRaises(ValueError):
            m.hapus_pairing_babak(1)
        m.hapus_pairing_babak(2)
        self.assertEqual(m.babak_terpairing(), 1)
        for p in m.daftar_pemain:
            self.assertEqual(p.rating, rating_setelah_b1[p.id_pemain])
            self.assertEqual((p.skor_babak[1], p.lawan_babak[1], p.elo_babak[1]), (0.0, "", 0))

    def test_bye_ganjil_satu_poin_dan_tidak_berulang(self):
        """Peserta ganjil: BYE bernilai 1 poin tanpa Elo dan tidak jatuh ke pemain yang sama."""
        self.siapkan(5, babak=3)
        m = self.manager
        penerima = []
        for babak in (1, 2, 3):
            papan_bye = [pp for pp in m.pairing_babak(babak) if pp.bye]
            self.assertEqual(len(papan_bye), 1)
            pemain = m.cari_pemain_by_id(papan_bye[0].putih)
            penerima.append(pemain.id_pemain)
            self.assertEqual((pemain.skor_babak[babak - 1], pemain.lawan_babak[babak - 1]), (1.0, "BYE"))
            self.assertEqual(pemain.elo_babak[babak - 1], 0)
            self.selesaikan_babak(babak)
        self.assertEqual(len(set(penerima)), 3)

    def test_peserta_drop_tidak_dipairing(self):
        """Pemain berstatus Drop dilewati pada pairing babak berikutnya."""
        self.siapkan(6)
        m = self.manager
        m.pairing_babak(1)
        self.selesaikan_babak(1)
        m.update_atribut_pemain("OCU26-003", status="Drop")
        ids = {i for pp in m.pairing_babak(2) for i in pp.pemain_ids()}
        self.assertNotIn("OCU26-003", ids)
        self.assertEqual(len(ids), 5)

    def test_urutan_papan_dan_poin_sebelum_babak(self):
        """Papan 1 berisi poin tertinggi; Pts yang tampil adalah poin SEBELUM babak itu."""
        self.siapkan(8)
        m = self.manager
        m.pairing_babak(1)
        self.selesaikan_babak(1)                       # semua Putih menang
        papan = m.pairing_babak(2)
        for babak_ke_n, daftar in ((2, papan),):
            poin_atas = [
                max(m.poin_sebelum_babak(m.cari_pemain_by_id(pp.putih), babak_ke_n),
                    m.poin_sebelum_babak(m.cari_pemain_by_id(pp.hitam), babak_ke_n))
                for pp in daftar
            ]
            self.assertEqual(poin_atas, sorted(poin_atas, reverse=True))
        self.assertEqual([pp.nomor for pp in papan], list(range(1, len(papan) + 1)))

    def test_pairing_tersimpan_dan_dimuat_ulang(self):
        """Papan, hasil, dan SNo bertahan setelah aplikasi dibuka kembali."""
        self.siapkan(6)
        m = self.manager
        m.pairing_babak(1)
        m.catat_hasil_papan(1, 1, 0.5)
        baru = muat_ulang(self)
        self.assertEqual(baru.babak_terpairing(), 1)
        self.assertEqual(
            [(pp.nomor, pp.putih, pp.hitam, pp.hasil) for pp in baru.daftar_papan(1)],
            [(pp.nomor, pp.putih, pp.hitam, pp.hasil) for pp in m.daftar_papan(1)],
        )
        self.assertEqual(baru.nomor_awal("OCU26-001"), 1)
        self.assertFalse(baru.babak_selesai(1))

    def test_rollback_pairing_jika_penyimpanan_gagal(self):
        """Pairing/hasil dibatalkan di memori bila penyimpanan file gagal."""
        self.siapkan(4)
        m = self.manager

        def gagal(_data):
            """Meniru kegagalan penyimpanan pairing."""
            raise ValueError("disk penuh")

        m.storage_pairing.simpan = gagal
        with self.assertRaises(ValueError):
            m.pairing_babak(1)
        self.assertEqual(m.babak_terpairing(), 0)
        self.assertTrue(m.pendaftaran_dibuka())

    def test_hasil_papan_bye_dan_papan_tak_ada_ditolak(self):
        """Papan BYE tidak bisa diubah; papan yang tidak ada atau skor tidak valid ditolak."""
        self.siapkan(3)
        m = self.manager
        papan = m.pairing_babak(1)
        papan_bye = next(pp for pp in papan if pp.bye)
        with self.assertRaises(ValueError):
            m.catat_hasil_papan(1, papan_bye.nomor, 1.0)
        with self.assertRaises(ValueError):
            m.catat_hasil_papan(1, 99, 1.0)
        with self.assertRaises(ValueError):
            m.catat_hasil_papan(1, 1, 0.3)

    def test_jumlah_babak_tidak_boleh_di_bawah_babak_terpairing(self):
        """Jumlah babak tidak bisa dikurangi di bawah babak yang sudah dipairing."""
        self.siapkan(4, babak=4)
        self.manager.pairing_babak(1)
        self.manager.atur_turnamen("Open Catur Unila 2026", 5)
        with self.assertRaises(ValueError):
            self.manager.atur_turnamen("Open Catur Unila 2026", 0)

    def test_riwayat_pemain_dan_saran_babak(self):
        """Riwayat pemain memuat warna, lawan, skor, Elo; saran babak = ceil(log2 peserta)."""
        self.siapkan(8)
        m = self.manager
        self.assertEqual(m.saran_jumlah_babak(), 3)
        papan = m.pairing_babak(1)[0]
        m.catat_hasil_papan(1, papan.nomor, 1.0)
        r = m.riwayat_pemain(papan.putih)[0]
        self.assertEqual((r["babak"], r["warna"], r["lawan"], r["skor"]), (1, "Putih", papan.hitam, 1.0))
        self.assertGreater(r["elo"], 0)
        self.assertEqual(format_poin(3.5), "3½")
        self.assertEqual(format_poin(0.5), "½")
        self.assertEqual(format_poin(2.0), "2")


class TestMigrasiDataLama(DasarUji):
    """Data versi lama (tanpa file pairing, tanpa kolom rating_awal/elo_babak) tetap terbaca."""

    def test_migrasi_dari_lawan_babak(self):
        """Papan dibangun dari lawan_babak; Elo dihitung dari hasil yang tercatat; babak berikutnya bisa dipairing."""
        awal = TurnamenManager(StorageCSV(self.csv_path), StorageTurnamen(self.json_path))
        awal.atur_turnamen("Open Catur Unila 2026", 3)
        for i in range(1, 5):
            awal.daftar_pemain_baru(f"Lama {i}", "U", 1600 - i * 50)
        # Meniru data lama: hasil tertulis langsung di skor/lawan, tanpa papan & tanpa file pairing
        a, b, c, d = awal.daftar_pemain
        for x, y, sx in ((a, c, 1.0), (b, d, 0.5)):
            x.skor_babak[0], x.lawan_babak[0] = sx, y.id_pemain
            y.skor_babak[0], y.lawan_babak[0] = 1 - sx, x.id_pemain
        awal.simpan_semua()
        os.remove(self.pairing_path) if os.path.exists(self.pairing_path) else None

        baru = muat_ulang(self)
        self.assertTrue(baru.babak_selesai(1))
        self.assertEqual(len(baru.daftar_papan(1)), 2)
        self.assertGreater(baru.cari_pemain_by_id(a.id_pemain).rating, a.rating_awal)
        self.assertTrue(os.path.exists(self.pairing_path))   # hasil migrasi disimpan
        baru.pairing_babak(2)                                # lanjut seperti biasa
        self.assertEqual(baru.babak_terpairing(), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
