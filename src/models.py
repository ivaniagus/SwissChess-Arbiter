"""
Modul models.py
Berisi class data (objek domain) untuk SwissChess-Arbiter:
- PemainCatur   : satu peserta beserta skor, lawan, dan perubahan Elo tiap babak
- Papan         : satu papan pertandingan hasil pairing (Putih vs Hitam / BYE)
- InfoTurnamen  : identitas turnamen (nama, kode, jumlah babak)
- Fungsi pembuat kode turnamen & format ID pemain otomatis
"""

import re

from src.validator import (
    validasi_elo_babak_list,
    validasi_hasil_papan,
    validasi_jumlah_babak,
    validasi_lawan_babak_list,
    validasi_nama_turnamen,
    validasi_pemain_baru,
    validasi_rating,
    validasi_skor_babak_list,
    validasi_status,
    validasi_tie_break,
)

# Penanda lawan pada babak yang mendapat BYE (lolos otomatis)
LAWAN_BYE = "BYE"

# Simbol tampilan hasil satu babak
SIMBOL_SKOR = {1.0: "1", 0.5: "½", 0.0: "0"}

# Tampilan hasil satu papan dari sisi Putih (kolom "Hasil" pada tabel pairing)
TEKS_HASIL = {1.0: "1 - 0", 0.5: "½ - ½", 0.0: "0 - 1"}


def format_poin(nilai):
    """Format poin gaya papan catur: 3.0 -> '3', 3.5 -> '3½', 0.5 -> '½'."""
    utuh = int(nilai // 1)
    if round(nilai - utuh, 2) == 0.5:
        return f"{utuh}½" if utuh else "½"
    return str(int(round(nilai)))


def buat_kode_turnamen(nama):
    """
    Membuat kode singkat turnamen dari namanya (dipakai sebagai awalan ID).

    Aturan:
    - Huruf pertama tiap kata (maksimal 4 huruf), huruf kapital.
    - Kata berupa angka 4 digit (tahun) -> 2 digit terakhir.
    - Jika inisial kurang dari 2 huruf, pakai 3 huruf pertama kata pertama.

    Contoh: 'Open Catur Unila 2026' -> 'OCU26'
    """
    kata_list = re.findall(r"[A-Za-z]+|\d+", str(nama))
    huruf = [k[0].upper() for k in kata_list if k.isalpha()][:4]
    tahun = [k[-2:] for k in kata_list if k.isdigit() and len(k) == 4]

    if len(huruf) < 2:
        kata_alfa = [k for k in kata_list if k.isalpha()]
        huruf = list(kata_alfa[0][:3].upper()) if kata_alfa else ["S", "C"]

    return "".join(huruf) + (tahun[0] if tahun else "")


def format_id_pemain(kode, nomor):
    """Menyusun ID pemain dari kode turnamen dan nomor urut. Contoh: OCU26-007."""
    return f"{kode}-{nomor:03d}"


class InfoTurnamen:
    """Identitas turnamen yang sedang dikelola."""

    def __init__(self, nama="", jumlah_babak=5, kode=None):
        """Membuat InfoTurnamen; `kode` otomatis dari nama bila tidak diberikan."""
        if nama:
            validasi_nama_turnamen(nama)
        validasi_jumlah_babak(jumlah_babak)

        self.nama = nama.strip()
        self.jumlah_babak = jumlah_babak
        # Kode dibekukan saat dibuat agar ID lama tetap konsisten
        self.kode = kode if kode else (buat_kode_turnamen(self.nama) if self.nama else "")

    @property
    def sudah_diatur(self):
        """True jika nama turnamen sudah diisi pengguna."""
        return bool(self.nama)

    def to_dict(self):
        """Mengonversi ke dictionary untuk disimpan sebagai JSON."""
        return {
            "nama": self.nama,
            "kode": self.kode,
            "jumlah_babak": self.jumlah_babak,
        }

    @classmethod
    def from_dict(cls, data):
        """Membuat InfoTurnamen dari dictionary JSON."""
        return cls(
            nama=str(data.get("nama", "")),
            jumlah_babak=int(data.get("jumlah_babak", 5)),
            kode=data.get("kode") or None,
        )


class PemainCatur:
    """Mewakili satu peserta dalam turnamen catur."""

    def __init__(
        self,
        id_pemain,
        nama,
        instansi,
        rating=1200,
        jumlah_babak=5,
        skor_babak=None,
        tie_break=0.0,
        status="Aktif",
        lawan_babak=None,
        rating_awal=None,
        elo_babak=None,
    ):
        # Validasi data pemain
        """Membuat pemain dan memvalidasi seluruh atribut sebelum disimpan."""
        validasi_pemain_baru(id_pemain, nama, instansi, rating)
        validasi_jumlah_babak(jumlah_babak)
        validasi_tie_break(tie_break)
        validasi_status(status)

        if skor_babak is not None:
            validasi_skor_babak_list(skor_babak, jumlah_babak)
        if lawan_babak is not None:
            validasi_lawan_babak_list(lawan_babak, jumlah_babak)
        if rating_awal is not None:
            validasi_rating(rating_awal)
        if elo_babak is not None:
            validasi_elo_babak_list(elo_babak, jumlah_babak)

        # Menyimpan data pemain
        self.id_pemain = id_pemain.strip()
        self.nama = nama.strip()
        self.instansi = instansi.strip()
        # rating = rating saat ini (berubah mengikuti Elo); rating_awal = rating sebelum turnamen
        self.rating = rating
        self.rating_awal = rating if rating_awal is None else rating_awal
        self.jumlah_babak = jumlah_babak
        self.skor_babak = skor_babak if skor_babak is not None else [0.0] * jumlah_babak
        # '' = belum dimainkan, 'BYE' = bye, selain itu = ID lawan
        self.lawan_babak = lawan_babak if lawan_babak is not None else [""] * jumlah_babak
        # Perubahan Elo hasil tiap babak (0 = belum main / BYE)
        self.elo_babak = elo_babak if elo_babak is not None else [0] * jumlah_babak
        self.tie_break = float(tie_break)
        self.status = status

    @property
    def total_poin(self):
        """Menghitung total poin dari seluruh babak."""
        return round(sum(self.skor_babak), 2)

    @property
    def perubahan_elo(self):
        """Selisih rating saat ini terhadap rating awal turnamen."""
        return self.rating - self.rating_awal

    @property
    def babak_dimainkan(self):
        """Jumlah babak yang sudah memiliki hasil (punya lawan atau BYE)."""
        return sum(1 for lawan in self.lawan_babak if lawan)

    def simbol_babak(self, indeks):
        """Teks ringkas hasil satu babak: '1', '½', '0', atau '–' bila belum main."""
        if not self.lawan_babak[indeks] and self.skor_babak[indeks] == 0.0:
            return "–"
        return SIMBOL_SKOR.get(self.skor_babak[indeks], "?")

    def sesuaikan_jumlah_babak(self, baru):
        """Menambah (diisi kosong) atau memangkas daftar skor & lawan ke jumlah baru."""
        validasi_jumlah_babak(baru)
        selisih = baru - self.jumlah_babak
        if selisih > 0:
            self.skor_babak.extend([0.0] * selisih)
            self.lawan_babak.extend([""] * selisih)
            self.elo_babak.extend([0] * selisih)
        elif selisih < 0:
            self.skor_babak = self.skor_babak[:baru]
            self.lawan_babak = self.lawan_babak[:baru]
            self.elo_babak = self.elo_babak[:baru]
        self.jumlah_babak = baru

    def to_dict(self):
        """Mengonversi atribut objek menjadi dictionary untuk CSV."""
        return {
            "id_pemain": self.id_pemain,
            "nama": self.nama,
            "instansi": self.instansi,
            "rating": self.rating,
            "rating_awal": self.rating_awal,
            "jumlah_babak": self.jumlah_babak,
            "skor_babak": ";".join(str(s) for s in self.skor_babak),
            "lawan_babak": ";".join(self.lawan_babak),
            "elo_babak": ";".join(str(e) for e in self.elo_babak),
            "tie_break": self.tie_break,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, data):
        """
        Membuat objek PemainCatur dari dictionary CSV.
        Kolom lawan_babak, rating_awal, dan elo_babak bersifat opsional agar CSV
        versi lama tetap terbaca (rating_awal lama = rating saat itu).
        """
        skor_mentah = data.get("skor_babak") or ""
        if skor_mentah:
            skor = [float(x) for x in skor_mentah.split(";")]
        else:
            skor = [0.0] * int(data.get("jumlah_babak") or 5)

        lawan_mentah = data.get("lawan_babak") or ""
        lawan = lawan_mentah.split(";") if lawan_mentah else []
        # Samakan panjang dengan jumlah babak (data lama / kolom tidak ada)
        lawan = (lawan + [""] * len(skor))[: len(skor)]

        elo_mentah = data.get("elo_babak") or ""
        elo = [int(x) for x in elo_mentah.split(";")] if elo_mentah else []
        elo = (elo + [0] * len(skor))[: len(skor)]
        rating = int(data["rating"])
        rating_awal = int(data.get("rating_awal") or rating)

        return cls(
            id_pemain=data["id_pemain"],
            nama=data["nama"],
            instansi=data["instansi"],
            rating=rating,
            jumlah_babak=len(skor),
            skor_babak=skor,
            tie_break=float(data.get("tie_break") or 0.0),
            status=data.get("status") or "Aktif",
            lawan_babak=lawan,
            rating_awal=rating_awal,
            elo_babak=elo,
        )


class Papan:
    """
    Satu papan pertandingan pada satu babak.
    - hitam None  -> BYE (Putih lolos otomatis, hasil selalu 1.0)
    - hasil       -> skor Putih: 1.0 / 0.5 / 0.0, atau None bila belum dimainkan
    """

    def __init__(self, nomor, putih, hitam=None, hasil=None):
        """Membuat papan; `nomor` adalah nomor papan (Ppn.) pada babak itu."""
        validasi_hasil_papan(hasil)
        self.nomor = nomor
        self.putih = putih
        self.hitam = hitam
        self.hasil = 1.0 if hitam is None else hasil

    @property
    def bye(self):
        """True bila papan ini BYE (tanpa lawan)."""
        return self.hitam is None

    @property
    def selesai(self):
        """True bila hasil papan sudah diisi."""
        return self.hasil is not None

    def pemain_ids(self):
        """Daftar ID pemain pada papan ini."""
        return [self.putih] if self.bye else [self.putih, self.hitam]

    def skor_untuk(self, id_pemain):
        """Skor pemain tertentu pada papan ini (None bila hasil belum ada)."""
        if self.hasil is None:
            return None
        return self.hasil if id_pemain == self.putih else round(1.0 - self.hasil, 1)

    def to_dict(self):
        """Mengonversi papan menjadi dictionary JSON."""
        return {"papan": self.nomor, "putih": self.putih, "hitam": self.hitam, "hasil": self.hasil}

    @classmethod
    def from_dict(cls, data):
        """Membuat Papan dari dictionary JSON (ValueError bila tidak valid)."""
        try:
            return cls(int(data["papan"]), str(data["putih"]), data.get("hitam"), data.get("hasil"))
        except (KeyError, TypeError) as error:
            raise ValueError(f"Data papan tidak valid: {error}") from error
