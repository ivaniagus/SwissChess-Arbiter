"""
Modul services.py
Logika turnamen catur:
- Pengaturan turnamen & pembuatan ID pemain otomatis
- CRUD peserta, pencatatan hasil pertandingan & BYE
- Tie-break Buchholz dari lawan yang benar-benar dihadapi
- Sorting (Merge Sort), searching (Binary Search & kata kunci)
- Pairing Swiss otomatis per babak + hasil per papan
- Elo rating otomatis: setiap hasil papan langsung mengubah rating kedua pemain
- *args, **kwargs, dan lambda

Sumber data pertandingan adalah PAPAN (self._babak). Skor, lawan, perubahan Elo,
rating, dan Buchholz pada setiap pemain dihitung ulang dari papan oleh _sinkronkan(),
sehingga mengoreksi hasil lama otomatis menghitung ulang seluruh rating.
"""

import copy
import math

from src import algoritma, pairing
from src.models import (
    LAWAN_BYE,
    InfoTurnamen,
    Papan,
    PemainCatur,
    format_id_pemain,
)
from src.storage import StorageCSV, StoragePairing, StorageTurnamen
from src.validator import (
    validasi_hasil_babak,
    validasi_id_unik,
    validasi_jumlah_babak,
    validasi_nama_turnamen,
    validasi_rating,
    validasi_skor_babak,
    validasi_status,
    validasi_tie_break,
)

# Kunci pengurutan per kolom tabel (lambda). Dipakai oleh urutkan_pemain().
KUNCI_URUT = {
    "rank": lambda p: (p.total_poin, p.tie_break, p.rating),
    "id_pemain": lambda p: algoritma.kunci_alami(p.id_pemain),
    "nama": lambda p: p.nama.lower(),
    "instansi": lambda p: p.instansi.lower(),
    "rating": lambda p: p.rating,
    "delta": lambda p: p.perubahan_elo,
    "poin": lambda p: (p.total_poin, p.tie_break),
    "tie_break": lambda p: p.tie_break,
    "status": lambda p: p.status,
}

# Pengambil teks per bidang untuk pencarian kata kunci
BIDANG_CARI = {
    "id": lambda p: p.id_pemain,
    "nama": lambda p: p.nama,
    "instansi": lambda p: p.instansi,
    "status": lambda p: p.status,
}


def _validasi_teks(nilai):
    """Memastikan nilai filter berupa teks."""
    if not isinstance(nilai, str):
        raise ValueError("Nilai filter harus berupa teks.")


# Aturan filter: nama kriteria -> (fungsi validasi, fungsi pencocokan)
ATURAN_FILTER = {
    "status": (validasi_status, lambda p, v: p.status == v),
    "rating_min": (validasi_rating, lambda p, v: p.rating >= v),
    "rating_max": (validasi_rating, lambda p, v: p.rating <= v),
    "instansi": (_validasi_teks, lambda p, v: v.lower() in p.instansi.lower()),
    "nama_contains": (_validasi_teks, lambda p, v: v.lower() in p.nama.lower()),
}


class TurnamenManager:
    """Manajer logika bisnis turnamen catur."""

    K_FAKTOR = 20

    def __init__(
        self,
        storage: StorageCSV,
        storage_info: StorageTurnamen = None,
        storage_pairing: StoragePairing = None,
    ):
        """Memuat info turnamen, data peserta, dan pairing dari penyimpanan."""
        self.storage = storage
        self.storage_info = storage_info
        self.storage_pairing = storage_pairing
        self.info = storage_info.muat() if storage_info else InfoTurnamen()

        self._daftar = storage.muat_semua()
        self._indeks_id = []
        self._indeks_valid = False
        self._babak = {}            # nomor babak -> list[Papan]
        self._nomor_awal = {}       # ID pemain -> SNo (nomor awal, dibekukan saat babak 1)
        self.peringatan_pairing = []   # peringatan dari pairing terakhir
        self.peringatan_muat = []      # peringatan saat memuat data pairing
        self._selaraskan_jumlah_babak()
        self._muat_pairing()

    def _selaraskan_jumlah_babak(self):
        """Menyamakan jumlah babak semua pemain dengan info turnamen (di memori)."""
        if not self._daftar:
            return
        if not self.info.sudah_diatur:
            # Data lama tanpa info turnamen: ikuti jumlah babak pada data
            self.info.jumlah_babak = self._daftar[0].jumlah_babak
            return
        for pemain in self._daftar:
            if pemain.jumlah_babak != self.info.jumlah_babak:
                pemain.sesuaikan_jumlah_babak(self.info.jumlah_babak)

    # ==================== AKSES DATA & INDEKS ====================

    @property
    def daftar_pemain(self):
        """Daftar seluruh pemain (urutan pendaftaran)."""
        return self._daftar

    @daftar_pemain.setter
    def daftar_pemain(self, nilai):
        """Mengganti seluruh daftar pemain dan menandai indeks ID perlu dibangun ulang."""
        self._daftar = nilai
        self._indeks_valid = False

    def _indeks(self):
        """
        Indeks pemain terurut berdasarkan ID (untuk Binary Search).
        Dibangun ulang hanya jika data berubah, bukan di setiap pencarian.
        """
        if not self._indeks_valid or len(self._indeks_id) != len(self._daftar):
            self._indeks_id = algoritma.merge_sort(
                self._daftar, key=lambda p: algoritma.kunci_alami(p.id_pemain)
            )
            self._indeks_valid = True
        return self._indeks_id

    def _simpan(self, pulihkan=None):
        """Menyimpan ke CSV; jika gagal, jalankan `pulihkan` lalu lempar ulang error."""
        try:
            self.storage.simpan_semua(self._daftar)
        except Exception:
            if pulihkan:
                pulihkan()
            raise

    def _wajib_pemain(self, id_pemain):
        """Mengambil pemain berdasarkan ID atau melempar ValueError jika tidak ada."""
        pemain = self.cari_pemain_by_id(id_pemain)
        if pemain is None:
            raise ValueError(f"Pemain dengan ID '{id_pemain}' tidak ditemukan.")
        return pemain

    # ==================== TRANSAKSI, SINKRONISASI, PENYIMPANAN PAIRING ====================

    def _cadangan(self):
        """Salinan seluruh keadaan yang bisa berubah (untuk rollback)."""
        return {
            "babak": copy.deepcopy(self._babak),
            "nomor_awal": dict(self._nomor_awal),
            "pemain": [
                (p, list(p.skor_babak), list(p.lawan_babak), list(p.elo_babak),
                 p.rating, p.rating_awal, p.tie_break, p.nama, p.instansi, p.status)
                for p in self._daftar
            ],
        }

    def _pulihkan_cadangan(self, cadangan):
        """Mengembalikan keadaan dari salinan `cadangan`."""
        self._babak = cadangan["babak"]
        self._nomor_awal = cadangan["nomor_awal"]
        for (p, skor, lawan, elo, rating, awal, tie, nama, instansi, status) in cadangan["pemain"]:
            p.skor_babak, p.lawan_babak, p.elo_babak = skor, lawan, elo
            p.rating, p.rating_awal, p.tie_break = rating, awal, tie
            p.nama, p.instansi, p.status = nama, instansi, status

    def _data_pairing(self):
        """Data pairing dalam bentuk dictionary siap-JSON."""
        return {
            "nomor_awal": self._nomor_awal,
            "babak": {
                str(babak): [papan.to_dict() for papan in daftar]
                for babak, daftar in sorted(self._babak.items())
            },
        }

    def _tulis(self):
        """Menulis pairing (sumber data) lalu data peserta (turunan) ke file."""
        if self.storage_pairing:
            self.storage_pairing.simpan(self._data_pairing())
        self.storage.simpan_semua(self._daftar)

    def _terapkan(self, ubah):
        """
        Menjalankan perubahan `ubah()` secara transaksional: ubah -> sinkronkan -> simpan.
        Bila ada error di tahap mana pun, seluruh keadaan di memori dikembalikan.
        """
        cadangan = self._cadangan()
        try:
            hasil = ubah()
            self._sinkronkan()
        except Exception:
            self._pulihkan_cadangan(cadangan)
            raise
        try:
            self._tulis()
        except Exception:
            self._pulihkan_cadangan(cadangan)
            try:  # upaya terakhir menyamakan file dengan memori yang sudah dipulihkan
                self._tulis()
            except Exception:  # pylint: disable=broad-except
                pass
            raise
        return hasil

    def _sinkronkan(self):
        """
        Menghitung ulang semua data turunan dari papan:
        skor & lawan tiap babak, perubahan Elo, rating, dan Buchholz.
        """
        jumlah = self.info.jumlah_babak
        for babak, daftar in self._babak.items():
            indeks = babak - 1
            if indeks >= jumlah:
                continue
            for papan in daftar:
                pemain_papan = [self._wajib_pemain(i) for i in papan.pemain_ids()]
                for pemain in pemain_papan:          # reset dulu (hasil bisa dihapus/dikoreksi)
                    pemain.skor_babak[indeks], pemain.lawan_babak[indeks] = 0.0, ""
                if papan.hasil is None:
                    continue
                if papan.bye:
                    pemain_papan[0].skor_babak[indeks] = 1.0
                    pemain_papan[0].lawan_babak[indeks] = LAWAN_BYE
                else:
                    putih, hitam = pemain_papan
                    putih.skor_babak[indeks] = papan.hasil
                    hitam.skor_babak[indeks] = round(1.0 - papan.hasil, 1)
                    putih.lawan_babak[indeks], hitam.lawan_babak[indeks] = hitam.id_pemain, putih.id_pemain

        self._hitung_ulang_elo()
        self._terapkan_tie_break_semua()
        for pemain in self._daftar:                   # hasil dihapus -> Buchholz kembali 0
            if self._ada_papan(pemain.id_pemain) and not self._lawan_nyata(pemain):
                pemain.tie_break = 0.0

    def _hitung_ulang_elo(self):
        """
        Replay Elo dari rating awal, babak demi babak. Dalam satu babak, kedua pemain
        memakai rating mereka di AWAL babak itu (tiap pemain hanya main satu game per babak).
        """
        jumlah = self.info.jumlah_babak
        for pemain in self._daftar:
            pemain.rating = pemain.rating_awal
            pemain.elo_babak = [0] * jumlah
        for babak in sorted(self._babak):
            if babak > jumlah:
                continue
            awal = {p.id_pemain: p.rating for p in self._daftar}
            for papan in self._babak[babak]:
                if papan.bye or papan.hasil is None:
                    continue
                putih, hitam = self._wajib_pemain(papan.putih), self._wajib_pemain(papan.hitam)
                baru_p, baru_h = self.hitung_rating_pasangan(
                    awal[putih.id_pemain], awal[hitam.id_pemain], papan.hasil
                )
                for pemain, baru, lama in ((putih, baru_p, awal[putih.id_pemain]), (hitam, baru_h, awal[hitam.id_pemain])):
                    pemain.elo_babak[babak - 1] = baru - lama
                    pemain.rating += baru - lama

    def _ada_papan(self, id_pemain):
        """True bila pemain tercantum pada papan babak mana pun."""
        return any(id_pemain in papan.pemain_ids() for daftar in self._babak.values() for papan in daftar)

    def _muat_pairing(self):
        """
        Memuat papan dari file pairing. Bila file belum ada / rusak, papan dibangun dari
        `lawan_babak` data peserta (migrasi data versi lama), lalu disimpan.
        """
        data = self.storage_pairing.muat() if self.storage_pairing else None
        if self.storage_pairing and self.storage_pairing.peringatan:
            self.peringatan_muat.append(self.storage_pairing.peringatan)

        diterima = False
        if data is not None:
            try:
                babak_dimuat = {}
                for kunci, daftar in data.get("babak", {}).items():
                    papan_babak = [Papan.from_dict(d) for d in daftar]
                    # Papan yang merujuk pemain yang sudah tidak ada dibuang
                    babak_dimuat[int(kunci)] = [
                        pp for pp in papan_babak if all(self.cari_pemain_by_id(i) for i in pp.pemain_ids())
                    ]
                self._babak = {b: d for b, d in babak_dimuat.items() if d}
                self._nomor_awal = {
                    k: int(v) for k, v in data.get("nomor_awal", {}).items() if self.cari_pemain_by_id(k)
                }
                diterima = True
            except (ValueError, TypeError, AttributeError) as error:
                self.peringatan_muat.append(f"Data pairing tidak valid, dibangun ulang ({error}).")
                self._babak, self._nomor_awal = {}, {}

        migrasi = not diterima and any(any(p.lawan_babak) for p in self._daftar)
        if migrasi:
            self._migrasi_dari_lawan_babak()

        if self._babak:
            try:
                self._sinkronkan()
            except ValueError as error:
                self.peringatan_muat.append(f"Sinkronisasi data pairing gagal: {error}")
            if migrasi:
                try:
                    self._tulis()
                except ValueError as error:
                    self.peringatan_muat.append(str(error))

    def _migrasi_dari_lawan_babak(self):
        """Membangun papan dari `lawan_babak`/`skor_babak` (data versi sebelum ada pairing)."""
        self._buat_nomor_awal()
        selisih = {p.id_pemain: 0 for p in self._daftar}      # putih - hitam (untuk membagi warna)
        self._babak = {}
        for indeks in range(self.info.jumlah_babak):
            terpakai, papan_babak = set(), []
            for pemain in self._daftar:
                lawan = pemain.lawan_babak[indeks] if indeks < len(pemain.lawan_babak) else ""
                if not lawan or pemain.id_pemain in terpakai:
                    continue
                if lawan == LAWAN_BYE:
                    papan_babak.append(Papan(0, pemain.id_pemain, None, 1.0))
                    terpakai.add(pemain.id_pemain)
                    continue
                rival = self.cari_pemain_by_id(lawan)
                if rival is None or rival.id_pemain in terpakai:
                    continue
                putih, hitam = (pemain, rival) if selisih[pemain.id_pemain] <= selisih[rival.id_pemain] else (rival, pemain)
                selisih[putih.id_pemain] += 1
                selisih[hitam.id_pemain] -= 1
                papan_babak.append(Papan(0, putih.id_pemain, hitam.id_pemain, putih.skor_babak[indeks]))
                terpakai.update((putih.id_pemain, hitam.id_pemain))
            if papan_babak:
                self._babak[indeks + 1] = self._susun_papan(indeks + 1, papan_babak)

    # ==================== PENGATURAN TURNAMEN & ID OTOMATIS ====================

    def atur_turnamen(self, nama, jumlah_babak):
        """
        Menyimpan nama & jumlah babak turnamen. Kode turnamen (awalan ID)
        dibuat otomatis dari nama. Jika sudah ada peserta, kode dipertahankan
        agar ID lama dan baru tetap konsisten.
        """
        validasi_nama_turnamen(nama)
        validasi_jumlah_babak(jumlah_babak)
        nama = nama.strip()

        # Pengurangan babak tidak boleh menghapus babak yang sudah dipairing / berhasil
        if self._babak and max(self._babak) > jumlah_babak:
            raise ValueError(
                f"Jumlah babak tidak bisa dikurangi di bawah {max(self._babak)}: "
                f"babak tersebut sudah dipairing (hapus pairing-nya dulu)."
            )
        for pemain in self._daftar:
            for i in range(jumlah_babak, pemain.jumlah_babak):
                if pemain.lawan_babak[i] or pemain.skor_babak[i]:
                    raise ValueError(
                        f"Jumlah babak tidak bisa dikurangi: babak {i + 1} "
                        f"sudah memiliki hasil."
                    )

        info_lama = self.info
        cadangan = [
            (p, p.jumlah_babak, list(p.skor_babak), list(p.lawan_babak), list(p.elo_babak))
            for p in self._daftar
        ]
        pertahankan_kode = info_lama.kode and (nama == info_lama.nama or self._daftar)
        self.info = InfoTurnamen(
            nama, jumlah_babak, kode=info_lama.kode if pertahankan_kode else None
        )
        for pemain in self._daftar:
            pemain.sesuaikan_jumlah_babak(jumlah_babak)

        def pulihkan():
            """Rollback: mengembalikan kondisi sebelum perubahan bila penyimpanan gagal."""
            self.info = info_lama
            for p, babak, skor, lawan, elo in cadangan:
                p.jumlah_babak, p.skor_babak, p.lawan_babak, p.elo_babak = babak, skor, lawan, elo

        self._simpan(pulihkan)
        if self.storage_info:
            try:
                self.storage_info.simpan(self.info)
            except Exception:
                pulihkan()
                raise
        return self.info

    def buat_id_pemain(self):
        """
        Membuat ID pemain berikutnya: <KODE>-<NOMOR 3 DIGIT>, mis. OCU26-013.
        Nomor diambil dari nomor tertinggi yang ada (bukan jumlah pemain),
        sehingga tidak bentrok walau ada pemain yang dihapus.
        """
        if not self.info.sudah_diatur:
            raise ValueError("Atur nama turnamen terlebih dahulu.")

        awalan = self.info.kode.upper() + "-"
        terbesar = 0
        for pemain in self._daftar:
            id_besar = pemain.id_pemain.upper()
            if id_besar.startswith(awalan) and id_besar[len(awalan):].isdigit():
                terbesar = max(terbesar, int(id_besar[len(awalan):]))
        return format_id_pemain(self.info.kode, terbesar + 1)

    # ==================== ELO RATING ====================

    def hitung_expected_score(self, rating_a, rating_b):
        """Menghitung nilai expected score berdasarkan rating Elo."""
        return 1 / (1 + 10 ** ((rating_b - rating_a) / 400))

    def hitung_rating_baru(self, rating_lama, skor_aktual, skor_diharapkan):
        """Menghitung rating baru menggunakan rumus Elo (dibatasi 100-3500)."""
        hasil = round(rating_lama + self.K_FAKTOR * (skor_aktual - skor_diharapkan))
        return max(100, min(3500, hasil))

    def hitung_rating_pasangan(self, rating_putih, rating_hitam, skor_putih):
        """
        Rating baru kedua pemain setelah satu game (rumus Elo, K = K_FAKTOR).
        Contoh: A 1800 menang vs B 2000 -> A 1815 (+15), B 1985 (-15).
        Mengembalikan (rating_baru_putih, rating_baru_hitam).
        """
        return (
            self.hitung_rating_baru(
                rating_putih, skor_putih, self.hitung_expected_score(rating_putih, rating_hitam)
            ),
            self.hitung_rating_baru(
                rating_hitam, 1.0 - skor_putih, self.hitung_expected_score(rating_hitam, rating_putih)
            ),
        )

    # ==================== *args & **kwargs ====================

    def hitung_akumulasi_poin(self, *skor_babak):
        """
        Menjumlahkan skor babak menggunakan *args.
        Contoh: hitung_akumulasi_poin(1.0, 0.5, 1.0) -> 2.5
        """
        for skor in skor_babak:
            validasi_skor_babak(skor)
        return round(sum(skor_babak), 2)

    def filter_pemain(self, **kriteria):
        """
        Memfilter pemain menggunakan **kwargs.
        Kriteria: status, rating_min, rating_max, instansi, nama_contains.
        """
        for kunci in kriteria:
            if kunci not in ATURAN_FILTER:
                raise ValueError(f"Kriteria '{kunci}' tidak dikenal.")

        hasil = list(self._daftar)
        for kunci, nilai in kriteria.items():
            validasi, cocok = ATURAN_FILTER[kunci]
            validasi(nilai)
            hasil = [p for p in hasil if cocok(p, nilai)]
        return hasil

    def update_atribut_pemain(self, id_pemain, **perubahan):
        """
        Memperbarui atribut pemain secara dinamis menggunakan **kwargs.
        Atribut yang boleh diubah: nama, instansi, rating, rating_awal, status, tie_break.
        - rating_awal : rating sebelum turnamen; seluruh Elo dihitung ulang darinya.
        - rating      : rating saat ini; rating_awal disesuaikan agar cocok.
        """
        pemain = self._wajib_pemain(id_pemain)
        atribut_boleh = {"nama", "instansi", "rating", "rating_awal", "status", "tie_break"}

        # Validasi seluruh perubahan sebelum mengubah objek
        for kunci, nilai in perubahan.items():
            if kunci not in atribut_boleh:
                raise ValueError(f"Atribut '{kunci}' tidak boleh diubah.")
            if kunci in ("rating", "rating_awal"):
                validasi_rating(nilai)
            elif kunci == "status":
                validasi_status(nilai)
            elif kunci == "tie_break":
                validasi_tie_break(nilai)
            elif not isinstance(nilai, str) or not nilai.strip():
                raise ValueError(kunci.capitalize() + " wajib diisi.")

        def ubah():
            """Menerapkan perubahan; rating memengaruhi rating_awal lalu Elo dihitung ulang."""
            for kunci, nilai in perubahan.items():
                if kunci == "rating":
                    awal = nilai - sum(pemain.elo_babak)
                    validasi_rating(awal)
                    pemain.rating_awal = awal
                elif kunci in ("nama", "instansi"):
                    setattr(pemain, kunci, nilai.strip())
                else:
                    setattr(pemain, kunci, nilai)

        self._terapkan(ubah)
        return pemain

    # ==================== SORTING ====================

    def urutkan_pemain(self, daftar=None, kolom="rank", turun=True):
        """
        Mengurutkan pemain berdasarkan kolom tabel memakai Merge Sort.
        `kolom` adalah salah satu kunci pada KUNCI_URUT.
        """
        if kolom not in KUNCI_URUT:
            raise ValueError(f"Kolom '{kolom}' tidak dapat diurutkan.")
        data = daftar if daftar is not None else self._daftar
        return algoritma.merge_sort(data, key=KUNCI_URUT[kolom], reverse=turun)

    def get_klasemen(self, daftar_pemain=None):
        """Klasemen: total poin tertinggi, lalu tie-break, lalu rating."""
        return self.urutkan_pemain(daftar_pemain, "rank", turun=True)

    # ==================== SEARCHING ====================

    def cari_pemain_by_id(self, id_pemain):
        """
        Mencari pemain berdasarkan ID persis dengan Binary Search O(log n)
        pada indeks yang sudah terurut. Mengembalikan None bila tidak ada.
        """
        if not isinstance(id_pemain, str):
            raise ValueError("ID pemain harus berupa teks.")

        indeks = self._indeks()
        posisi = algoritma.binary_search(
            indeks,
            algoritma.kunci_alami(id_pemain.strip()),
            key=lambda p: algoritma.kunci_alami(p.id_pemain),
        )
        return indeks[posisi] if posisi != -1 else None

    def cari_kata_kunci(self, kata, bidang="semua"):
        """
        Mencari pemain yang mengandung kata kunci pada ID, nama, instansi,
        atau status (bidang='semua'), atau pada satu bidang tertentu.
        """
        if bidang == "semua":
            pengambil = tuple(BIDANG_CARI.values())
        elif bidang in BIDANG_CARI:
            pengambil = (BIDANG_CARI[bidang],)
        else:
            raise ValueError(f"Bidang pencarian '{bidang}' tidak dikenal.")
        return algoritma.cari_kata_kunci(self._daftar, kata, *pengambil)

    # ==================== CRUD PESERTA ====================

    def daftar_pemain_baru(self, nama, instansi, rating=1200, id_pemain=None):
        """
        Mendaftarkan pemain baru. ID dibuat otomatis dari kode turnamen
        (kecuali `id_pemain` diberikan secara eksplisit).
        """
        if not self.pendaftaran_dibuka():
            raise ValueError(
                "Pendaftaran ditutup karena babak 1 sudah dipairing. "
                "Hapus pairing babak 1 bila ingin menambah peserta."
            )
        id_final = id_pemain if id_pemain else self.buat_id_pemain()
        validasi_id_unik(id_final, self._daftar)

        pemain = PemainCatur(
            id_pemain=id_final,
            nama=nama,
            instansi=instansi,
            rating=rating,
            jumlah_babak=self.info.jumlah_babak,
        )

        self._daftar.append(pemain)
        self._indeks_valid = False
        try:
            self.storage.tambah_satu(pemain)
        except Exception:
            self._daftar.remove(pemain)
            self._indeks_valid = False
            raise
        return pemain

    def hapus_pemain(self, id_pemain):
        """
        Menghapus pemain. Pemain yang sudah punya hasil pertandingan tidak
        boleh dihapus (data lawan akan rusak); ubah statusnya menjadi Drop.
        """
        pemain = self._wajib_pemain(id_pemain)
        if self._ada_papan(pemain.id_pemain):
            raise ValueError(
                f"{pemain.nama} sudah masuk pairing dan tidak bisa dihapus. "
                f"Ubah statusnya menjadi Drop."
            )
        if pemain.babak_dimainkan or pemain.total_poin:
            raise ValueError(
                f"{pemain.nama} sudah memiliki hasil pertandingan dan tidak bisa "
                f"dihapus. Ubah statusnya menjadi Drop."
            )

        posisi = self._daftar.index(pemain)
        self._daftar.remove(pemain)
        self._indeks_valid = False

        def pulihkan():
            """Rollback: mengembalikan kondisi sebelum perubahan bila penyimpanan gagal."""
            self._daftar.insert(posisi, pemain)
            self._indeks_valid = False

        self._simpan(pulihkan)
        return pemain

    # ==================== HASIL PERTANDINGAN ====================

    def catat_skor_babak(self, id_pemain, nomor_babak, skor):
        """Mencatat skor satu pemain pada babak tertentu (tanpa data lawan)."""
        pemain = self._wajib_pemain(id_pemain)
        validasi_hasil_babak(nomor_babak, pemain.jumlah_babak, skor)

        indeks = nomor_babak - 1
        skor_lama = pemain.skor_babak[indeks]
        pemain.skor_babak[indeks] = skor
        tie_lama = self._terapkan_tie_break_semua()

        def pulihkan():
            """Rollback: mengembalikan kondisi sebelum perubahan bila penyimpanan gagal."""
            pemain.skor_babak[indeks] = skor_lama
            self._pulihkan_tie_break(tie_lama)

        self._simpan(pulihkan)
        return pemain

    def catat_hasil_pertandingan(self, id_a, id_b, nomor_babak, skor_a):
        """
        Mencatat hasil satu pertandingan secara manual: skor A = `skor_a`, skor B = 1 - skor_a.
        Bila pasangan ini sudah ada pada papan babak tersebut, hasilnya diperbarui; bila belum,
        papan baru dibuat (A Putih). Rating Elo kedua pemain ikut diperbarui otomatis.
        Aturan Swiss: tidak boleh bertemu dua kali.
        """
        a = self._wajib_pemain(id_a)
        b = self._wajib_pemain(id_b)

        if a is b:
            raise ValueError("Pemain tidak boleh melawan dirinya sendiri.")
        validasi_hasil_babak(nomor_babak, min(a.jumlah_babak, b.jumlah_babak), skor_a)
        for pemain in (a, b):
            if pemain.status != "Aktif":
                raise ValueError(f"{pemain.nama} berstatus {pemain.status}, tidak dapat bertanding.")

        papan_babak = self._babak.get(nomor_babak, [])
        papan_ini = next(
            (pp for pp in papan_babak if {a.id_pemain, b.id_pemain} == set(pp.pemain_ids())), None
        )
        for pemain, lawan in ((a, b), (b, a)):
            if papan_ini is None and any(pemain.id_pemain in pp.pemain_ids() for pp in papan_babak):
                raise ValueError(f"{pemain.nama} sudah memiliki hasil pada babak {nomor_babak}.")
            if self._pernah_bertemu(pemain.id_pemain, lawan.id_pemain, kecuali_babak=nomor_babak):
                raise ValueError(f"{a.nama} dan {b.nama} sudah pernah bertemu pada babak lain.")

        def ubah():
            """Mengisi hasil pada papan yang ada, atau membuat papan manual baru."""
            if papan_ini is not None:
                papan_ini.hasil = skor_a if papan_ini.putih == a.id_pemain else round(1.0 - skor_a, 1)
            else:
                daftar = self._babak.setdefault(nomor_babak, [])
                if not self._nomor_awal:
                    self._buat_nomor_awal()
                daftar.append(Papan(len(daftar) + 1, a.id_pemain, b.id_pemain, skor_a))

        self._terapkan(ubah)
        return a, b

    def catat_bye(self, id_pemain, nomor_babak):
        """Mencatat BYE: pemain lolos otomatis dengan skor 1.0 pada babak tersebut."""
        pemain = self._wajib_pemain(id_pemain)
        validasi_hasil_babak(nomor_babak, pemain.jumlah_babak, 1.0)
        if pemain.status != "Aktif":
            raise ValueError(f"{pemain.nama} berstatus {pemain.status}, tidak dapat bertanding.")

        papan_babak = self._babak.get(nomor_babak, [])
        if any(pemain.id_pemain in pp.pemain_ids() for pp in papan_babak):
            if not any(pp.bye and pp.putih == pemain.id_pemain for pp in papan_babak):
                raise ValueError(f"{pemain.nama} sudah memiliki hasil pada babak {nomor_babak}.")
            return pemain  # sudah BYE pada babak ini

        def ubah():
            """Membuat papan BYE untuk pemain."""
            daftar = self._babak.setdefault(nomor_babak, [])
            if not self._nomor_awal:
                self._buat_nomor_awal()
            daftar.append(Papan(len(daftar) + 1, pemain.id_pemain, None, 1.0))

        self._terapkan(ubah)
        return pemain

    def _pernah_bertemu(self, id_a, id_b, kecuali_babak=None):
        """True bila dua pemain sudah berhadapan pada papan babak mana pun (selain `kecuali_babak`)."""
        return any(
            babak != kecuali_babak and not pp.bye and {id_a, id_b} == set(pp.pemain_ids())
            for babak, daftar in self._babak.items()
            for pp in daftar
        )

    # ==================== PAIRING SWISS ====================

    def pendaftaran_dibuka(self):
        """Pendaftaran peserta baru hanya dibuka sebelum babak 1 dipairing."""
        return not self._babak

    def babak_terpairing(self):
        """Nomor babak terakhir yang sudah dipairing (0 bila belum ada)."""
        return max(self._babak, default=0)

    def daftar_papan(self, babak):
        """Papan pada babak tertentu, terurut menurut nomor papan (Ppn.)."""
        return sorted(self._babak.get(babak, []), key=lambda pp: pp.nomor)

    def babak_selesai(self, babak):
        """True bila babak sudah dipairing dan semua papannya sudah berhasil."""
        papan_babak = self._babak.get(babak)
        return bool(papan_babak) and all(pp.selesai for pp in papan_babak)

    def status_babak(self, babak):
        """Ringkasan satu babak: terpairing?, jumlah papan (tanpa BYE), hasil terisi, selesai?"""
        papan_babak = self._babak.get(babak, [])
        pertandingan = [pp for pp in papan_babak if not pp.bye]
        return {
            "terpairing": bool(papan_babak),
            "papan": len(pertandingan),
            "terisi": sum(1 for pp in pertandingan if pp.selesai),
            "bye": sum(1 for pp in papan_babak if pp.bye),
            "selesai": self.babak_selesai(babak),
        }

    def alasan_belum_bisa_pairing(self, babak):
        """Teks alasan babak belum bisa dipairing; None bila boleh dipairing sekarang."""
        if not self.info.sudah_diatur:
            return "Atur turnamen terlebih dahulu."
        if babak in self._babak:
            return f"Babak {babak} sudah dipairing."
        terakhir = self.babak_terpairing()
        if babak != terakhir + 1:
            return f"Pairing harus berurutan: pairing babak {terakhir + 1} terlebih dahulu."
        if terakhir and not self.babak_selesai(terakhir):
            return f"Lengkapi dulu semua hasil babak {terakhir}."
        if len(self.filter_pemain(status="Aktif")) < 2:
            return "Minimal 2 peserta berstatus Aktif."
        return None

    def saran_jumlah_babak(self):
        """Saran jumlah babak Swiss: ceil(log2(jumlah peserta)), minimal 1."""
        n = len(self._daftar)
        return max(1, math.ceil(math.log2(n))) if n > 1 else 1

    def nomor_awal(self, id_pemain):
        """SNo pemain (nomor awal berdasarkan rating awal); 0 bila belum ditetapkan."""
        return self._nomor_awal.get(id_pemain, 0)

    def poin_sebelum_babak(self, pemain, babak):
        """Total poin pemain sebelum babak `babak` dimulai (kolom Pts pada tabel pairing)."""
        return round(sum(pemain.skor_babak[: babak - 1]), 2)

    def _buat_nomor_awal(self):
        """Menetapkan SNo semua pemain: rating awal tertinggi = 1, lalu nama, lalu ID."""
        urut = algoritma.merge_sort(
            self._daftar,
            key=lambda p: (-p.rating_awal, p.nama.lower(), algoritma.kunci_alami(p.id_pemain)),
        )
        self._nomor_awal = {p.id_pemain: n for n, p in enumerate(urut, start=1)}

    def _lengkapi_nomor_awal(self):
        """Memberi SNo bagi pemain yang belum punya (data lama), di urutan paling bawah."""
        berikut = max(self._nomor_awal.values(), default=0) + 1
        for pemain in self._daftar:
            if pemain.id_pemain not in self._nomor_awal:
                self._nomor_awal[pemain.id_pemain] = berikut
                berikut += 1

    def _peserta_pairing(self, pemain, babak):
        """Membangun data pairing seorang pemain dari papan babak-babak sebelumnya."""
        peserta = pairing.PesertaPairing(
            pemain.id_pemain,
            self.nomor_awal(pemain.id_pemain),
            self.poin_sebelum_babak(pemain, babak),
        )
        for nomor in sorted(b for b in self._babak if b < babak):
            for papan in self._babak[nomor]:
                if pemain.id_pemain not in papan.pemain_ids():
                    continue
                if papan.bye:
                    peserta.pernah_bye = True
                    continue
                putih = papan.putih == pemain.id_pemain
                peserta.warna.append(pairing.PUTIH if putih else pairing.HITAM)
                peserta.lawan.add(papan.hitam if putih else papan.putih)
        return peserta

    def _susun_papan(self, babak, daftar_papan):
        """Mengurutkan papan (poin tertinggi di papan 1, BYE terakhir) dan menomorinya."""
        def kunci(papan):
            if papan.bye:
                return (1, 0, 0, 0)
            putih, hitam = self._wajib_pemain(papan.putih), self._wajib_pemain(papan.hitam)
            poin_p, poin_h = self.poin_sebelum_babak(putih, babak), self.poin_sebelum_babak(hitam, babak)
            return (
                0, -max(poin_p, poin_h), -(poin_p + poin_h),
                min(self.nomor_awal(putih.id_pemain), self.nomor_awal(hitam.id_pemain)),
            )

        urut = sorted(daftar_papan, key=kunci)
        for nomor, papan in enumerate(urut, start=1):
            papan.nomor = nomor
        return urut

    def pairing_babak(self, babak):
        """
        Menyusun pairing otomatis (Swiss/Dutch) untuk satu babak dan menyimpannya.
        Syarat: babak berurutan dan hasil babak sebelumnya sudah lengkap.
        Mengembalikan daftar Papan; peringatan (bila ada) di self.peringatan_pairing.
        """
        validasi_hasil_babak(babak, self.info.jumlah_babak, 1.0)
        alasan = self.alasan_belum_bisa_pairing(babak)
        if alasan:
            raise ValueError(alasan)

        def ubah():
            """Membangun papan dari algoritma pairing dan menyimpannya pada babak ini."""
            if babak == 1 or not self._nomor_awal:
                self._buat_nomor_awal()
            else:
                self._lengkapi_nomor_awal()
            aktif = [p for p in self._daftar if p.status == "Aktif"]
            hasil = pairing.buat_pairing([self._peserta_pairing(p, babak) for p in aktif])

            urut = pairing.urutkan_papan(hasil.pasangan)
            papan_baru = [Papan(0, putih.id_pemain, hitam.id_pemain) for putih, hitam in urut]
            if hasil.bye is not None:
                papan_baru.append(Papan(0, hasil.bye.id_pemain, None, 1.0))
            self._babak[babak] = self._susun_papan(babak, papan_baru)
            self.peringatan_pairing = hasil.peringatan

        self._terapkan(ubah)
        return self.daftar_papan(babak)

    def hapus_pairing_babak(self, babak):
        """
        Menghapus pairing babak TERAKHIR beserta hasilnya (rating Elo dihitung ulang).
        Bila yang dihapus babak 1, pendaftaran peserta dibuka kembali.
        """
        terakhir = self.babak_terpairing()
        if not terakhir or babak != terakhir:
            raise ValueError(
                "Hanya pairing babak terakhir yang dapat dihapus"
                + (f" (babak {terakhir})." if terakhir else ", dan belum ada pairing.")
            )

        def ubah():
            """Menghapus papan babak dan mengosongkan skor/lawan pemain pada babak itu."""
            for papan in self._babak[babak]:
                for id_pemain in papan.pemain_ids():
                    pemain = self._wajib_pemain(id_pemain)
                    pemain.skor_babak[babak - 1], pemain.lawan_babak[babak - 1] = 0.0, ""
            del self._babak[babak]
            if not self._babak:
                self._nomor_awal = {}

        self._terapkan(ubah)

    def catat_hasil_papan(self, babak, nomor_papan, skor_putih):
        """
        Mengisi hasil sebuah papan dari sisi Putih (1.0 / 0.5 / 0.0), atau menghapusnya (None).
        Rating Elo kedua pemain langsung diperbarui. Mengoreksi hasil lama diperbolehkan:
        seluruh Elo dihitung ulang dari rating awal.
        """
        papan = next((pp for pp in self._babak.get(babak, []) if pp.nomor == nomor_papan), None)
        if papan is None:
            raise ValueError(f"Papan {nomor_papan} pada babak {babak} tidak ditemukan.")
        if papan.bye:
            raise ValueError("Papan BYE otomatis bernilai 1 poin dan tidak dapat diubah.")
        if skor_putih is not None:
            validasi_skor_babak(skor_putih)

        def ubah():
            """Mengisi atau menghapus hasil papan."""
            papan.hasil = skor_putih

        self._terapkan(ubah)
        return papan

    def riwayat_pemain(self, id_pemain):
        """Riwayat tiap babak seorang pemain: papan, warna, lawan, skor, dan perubahan Elo."""
        self._wajib_pemain(id_pemain)
        riwayat = []
        for babak in sorted(self._babak):
            for papan in self._babak[babak]:
                if id_pemain not in papan.pemain_ids():
                    continue
                putih = papan.putih == id_pemain
                riwayat.append({
                    "babak": babak,
                    "papan": papan.nomor,
                    "warna": "BYE" if papan.bye else ("Putih" if putih else "Hitam"),
                    "lawan": None if papan.bye else (papan.hitam if putih else papan.putih),
                    "skor": papan.skor_untuk(id_pemain),
                    "elo": self._wajib_pemain(id_pemain).elo_babak[babak - 1],
                })
        return riwayat

    # ==================== TIE-BREAK (BUCHHOLZ) ====================

    def _hitung_buchholz(self, pemain, daftar_id_lawan):
        """Jumlah total poin seluruh lawan; validasi lawan ada, bukan diri sendiri, tanpa duplikat."""
        total = 0.0
        tercatat = set()
        for id_lawan in daftar_id_lawan:
            lawan = self.cari_pemain_by_id(id_lawan)
            if lawan is None:
                raise ValueError(f"Lawan dengan ID '{id_lawan}' tidak ditemukan.")
            if lawan is pemain:
                raise ValueError("Pemain tidak boleh menjadi lawan dirinya sendiri.")
            if lawan.id_pemain in tercatat:
                raise ValueError(f"Lawan '{id_lawan}' tercatat lebih dari sekali.")
            tercatat.add(lawan.id_pemain)
            total += lawan.total_poin
        return round(total, 2)

    @staticmethod
    def _lawan_nyata(pemain):
        """ID lawan sebenarnya pada lawan_babak (tanpa babak kosong dan BYE)."""
        return [x for x in pemain.lawan_babak if x and x != LAWAN_BYE]

    def _terapkan_tie_break_semua(self):
        """
        Menghitung ulang tie-break semua pemain yang sudah punya lawan (di memori).
        Mengembalikan nilai lama untuk keperluan rollback.
        """
        lama = {p.id_pemain: p.tie_break for p in self._daftar}
        for pemain in self._daftar:
            lawan = self._lawan_nyata(pemain)
            if lawan:
                pemain.tie_break = self._hitung_buchholz(pemain, lawan)
        return lama

    def _pulihkan_tie_break(self, lama):
        """Mengembalikan tie-break dari salinan `lama` (id -> nilai)."""
        for pemain in self._daftar:
            if pemain.id_pemain in lama:
                pemain.tie_break = lama[pemain.id_pemain]

    def hitung_tie_break(self, id_pemain, daftar_id_lawan=None):
        """
        Menghitung Buchholz satu pemain. Jika `daftar_id_lawan` tidak diberikan,
        dipakai lawan yang tercatat pada hasil pertandingannya.
        """
        pemain = self._wajib_pemain(id_pemain)
        if daftar_id_lawan is None:
            daftar_id_lawan = self._lawan_nyata(pemain)
        elif not isinstance(daftar_id_lawan, list):
            raise ValueError("Daftar lawan harus berupa list ID pemain.")

        lama = pemain.tie_break
        pemain.tie_break = self._hitung_buchholz(pemain, daftar_id_lawan)

        def pulihkan():
            """Rollback: mengembalikan kondisi sebelum perubahan bila penyimpanan gagal."""
            pemain.tie_break = lama

        self._simpan(pulihkan)
        return pemain.tie_break

    def hitung_tie_break_semua(self):
        """Menghitung ulang tie-break seluruh pemain dari data lawan, lalu menyimpan."""
        lama = self._terapkan_tie_break_semua()
        self._simpan(lambda: self._pulihkan_tie_break(lama))

    # ==================== RINGKASAN & PENYIMPANAN ====================

    def ringkasan(self):
        """Statistik singkat untuk dashboard: jumlah peserta, aktif, rata-rata rating, babak berjalan."""
        total = len(self._daftar)
        return {
            "peserta": total,
            "aktif": len(self.filter_pemain(status="Aktif")),
            "rata_rating": round(sum(p.rating for p in self._daftar) / total) if total else 0,
            "babak_berjalan": max(
                [self.babak_terpairing()] + [p.babak_dimainkan for p in self._daftar]
            ),
        }

    def simpan_semua(self):
        """Menyimpan seluruh data peserta (dan info turnamen) ke file."""
        self._tulis()
        if self.storage_info:
            self.storage_info.simpan(self.info)
