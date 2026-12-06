"""
Modul validator.py
Menangani validasi batasan input pengguna menggunakan exception (raise ValueError).
Semua fungsi raise ValueError dengan pesan deskriptif jika validasi gagal.
"""


def validasi_rating(rating):
    """Memvalidasi rating Elo pemain (bilangan bulat 100-3500)."""
    if isinstance(rating, bool) or not isinstance(rating, int):
        raise ValueError("Rating harus berupa bilangan bulat.")

    if rating < 100 or rating > 3500:
        raise ValueError("Rating harus berada di antara 100 hingga 3500.")


def validasi_jumlah_babak(jumlah_babak):
    """Memvalidasi jumlah babak turnamen (1-15)."""
    if (
        isinstance(jumlah_babak, bool)
        or not isinstance(jumlah_babak, int)
        or jumlah_babak < 1
        or jumlah_babak > 15
    ):
        raise ValueError(
            "Jumlah babak harus berupa bilangan bulat antara 1 hingga 15."
        )


def validasi_tie_break(tie_break):
    """Memvalidasi nilai tie-break (harus angka non-negatif)."""
    if (
        isinstance(tie_break, bool)
        or not isinstance(tie_break, (int, float))
        or tie_break < 0
    ):
        raise ValueError("Tie-break harus berupa angka non-negatif.")


def validasi_status(status):
    """Memvalidasi status peserta (Aktif / Drop / Diskualifikasi)."""
    status_valid = {"Aktif", "Drop", "Diskualifikasi"}

    if not isinstance(status, str) or status not in status_valid:
        raise ValueError(
            "Status harus salah satu dari: "
            + ", ".join(sorted(status_valid))
            + "."
        )


def validasi_skor_babak(skor):
    """Memvalidasi skor tunggal babak (0.0, 0.5, atau 1.0)."""
    if (
        isinstance(skor, bool)
        or not isinstance(skor, (int, float))
        or skor not in (0.0, 0.5, 1.0)
    ):
        raise ValueError(
            "Skor harus bernilai 0.0 (Kalah), "
            "0.5 (Remis), atau 1.0 (Menang)."
        )


def validasi_skor_babak_list(skor_babak, jumlah_babak):
    """Memvalidasi panjang list dan nilai setiap skor babak."""
    if not isinstance(skor_babak, list):
        raise ValueError("Skor babak harus berupa list.")

    if len(skor_babak) != jumlah_babak:
        raise ValueError(
            f"Panjang skor_babak ({len(skor_babak)}) harus sama "
            f"dengan jumlah_babak ({jumlah_babak})."
        )

    for i, skor in enumerate(skor_babak, start=1):
        try:
            validasi_skor_babak(skor)
        except ValueError:
            raise ValueError(
                f"Skor babak ke-{i} tidak valid: {skor}. "
                "Harus 0.0, 0.5, atau 1.0."
            ) from None


def validasi_lawan_babak_list(lawan_babak, jumlah_babak):
    """Memvalidasi list lawan per babak ('' = belum main, 'BYE' = bye)."""
    if not isinstance(lawan_babak, list):
        raise ValueError("Lawan babak harus berupa list.")

    if len(lawan_babak) != jumlah_babak:
        raise ValueError(
            f"Panjang lawan_babak ({len(lawan_babak)}) harus sama "
            f"dengan jumlah_babak ({jumlah_babak})."
        )

    if not all(isinstance(x, str) for x in lawan_babak):
        raise ValueError("Setiap lawan babak harus berupa teks.")


def validasi_pemain_baru(id_pemain, nama, instansi, rating):
    """Memvalidasi data pendaftaran peserta baru (field wajib & rating)."""
    if not isinstance(id_pemain, str) or not id_pemain.strip():
        raise ValueError("ID Pemain wajib diisi.")

    if not isinstance(nama, str) or not nama.strip():
        raise ValueError("Nama wajib diisi.")

    if not isinstance(instansi, str) or not instansi.strip():
        raise ValueError("Instansi wajib diisi.")

    validasi_rating(rating)


def validasi_nama_turnamen(nama):
    """Memvalidasi nama turnamen (wajib diisi, 3-60 karakter)."""
    if not isinstance(nama, str) or not nama.strip():
        raise ValueError("Nama turnamen wajib diisi.")

    if not 3 <= len(nama.strip()) <= 60:
        raise ValueError("Nama turnamen harus 3 sampai 60 karakter.")


def validasi_hasil_babak(babak, total_babak, skor):
    """Memvalidasi nomor babak dan nilai skor catur."""
    if (
        isinstance(babak, bool)
        or not isinstance(babak, int)
        or isinstance(total_babak, bool)
        or not isinstance(total_babak, int)
        or babak < 1
        or babak > total_babak
    ):
        raise ValueError(f"Nomor babak harus antara 1 sampai {total_babak}.")

    validasi_skor_babak(skor)


def validasi_id_unik(id_pemain, daftar_pemain):
    """Memvalidasi agar ID pemain tidak duplikat (tidak peka huruf besar/kecil)."""
    if not isinstance(id_pemain, str) or not id_pemain.strip():
        raise ValueError("ID Pemain wajib diisi.")

    target = id_pemain.strip().lower()

    if any(p.id_pemain.strip().lower() == target for p in daftar_pemain):
        raise ValueError(f"ID Pemain '{id_pemain}' sudah terdaftar.")


def validasi_hasil_papan(hasil):
    """Memvalidasi hasil satu papan dari sisi Putih: None (belum ada), 0.0, 0.5, atau 1.0."""
    if hasil is not None:
        validasi_skor_babak(hasil)


def validasi_elo_babak_list(elo_babak, jumlah_babak):
    """Memvalidasi daftar perubahan Elo per babak (bilangan bulat, sepanjang jumlah babak)."""
    if not isinstance(elo_babak, list) or len(elo_babak) != jumlah_babak:
        raise ValueError(f"elo_babak harus berupa list dengan {jumlah_babak} isi.")
    if not all(isinstance(x, int) and not isinstance(x, bool) for x in elo_babak):
        raise ValueError("Setiap perubahan Elo harus berupa bilangan bulat.")
