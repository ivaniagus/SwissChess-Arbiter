"""
Modul pairing.py
Algoritma pairing sistem Swiss (pendekatan FIDE Dutch yang disederhanakan).
Murni logika: tanpa UI, tanpa file, sehingga mudah diuji.

Aturan yang dipakai:
1. Peserta diurutkan berdasarkan poin (besar -> kecil), lalu nomor awal / SNo.
2. Dalam satu kelompok poin, separuh atas (S1) dipasangkan dengan separuh bawah (S2):
   S1[0] vs S2[0], S1[1] vs S2[1], dst. (Babak 1: semua peserta satu kelompok.)
3. Peserta tersisa dalam satu kelompok "turun" (downfloat) ke kelompok poin berikutnya.
4. Larangan mutlak: dua peserta tidak boleh bertemu dua kali.
5. Warna: peserta yang sama-sama wajib warna sama (selisih ±2 atau 2 kali berturut-turut)
   tidak dipasangkan; warna dibagi sesuai preferensi masing-masing.
6. Jumlah peserta ganjil -> satu BYE: pemain poin terendah, peringkat terbawah,
   yang belum pernah mendapat BYE.
Bila aturan warna membuat pairing mustahil, aturan warna dilonggarkan (dengan peringatan);
aturan "tidak boleh bertemu dua kali" tidak pernah dilanggar.
"""

from dataclasses import dataclass, field

PUTIH = "P"
HITAM = "H"

# Batas langkah pencarian agar aplikasi tidak macet pada kasus yang sangat sulit
BATAS_NODE = 200_000


class PairingGagal(ValueError):
    """Pairing tidak dapat disusun (mis. semua kemungkinan lawan sudah pernah bertemu)."""


class _BatasNodeTercapai(Exception):
    """Pencarian melewati BATAS_NODE; mode pencarian ini dianggap gagal."""


@dataclass
class PesertaPairing:
    """Data satu peserta yang dibutuhkan untuk pairing satu babak."""

    id_pemain: str
    no_awal: int                                   # SNo (peringkat awal, 1 = tertinggi)
    poin: float = 0.0                              # poin sebelum babak ini
    lawan: set = field(default_factory=set)        # ID lawan yang pernah dihadapi
    warna: list = field(default_factory=list)      # PUTIH/HITAM tiap game yang dimainkan
    pernah_bye: bool = False

    @property
    def selisih_warna(self):
        """Jumlah main Putih dikurangi jumlah main Hitam."""
        return self.warna.count(PUTIH) - self.warna.count(HITAM)

    @property
    def preferensi(self):
        """
        (warna_diinginkan, kekuatan): kekuatan 2 = mutlak, 1 = kuat, 0 = ringan.
        (None, 0) bila belum pernah bermain.
        """
        if not self.warna:
            return None, 0
        lawan_warna = {PUTIH: HITAM, HITAM: PUTIH}
        if len(self.warna) >= 2 and self.warna[-1] == self.warna[-2]:
            return lawan_warna[self.warna[-1]], 2
        selisih = self.selisih_warna
        if selisih >= 2:
            return HITAM, 2
        if selisih <= -2:
            return PUTIH, 2
        if selisih == 1:
            return HITAM, 1
        if selisih == -1:
            return PUTIH, 1
        return lawan_warna[self.warna[-1]], 0


@dataclass
class HasilPairing:
    """Keluaran pairing satu babak."""

    pasangan: list                                 # [(PesertaPairing putih, PesertaPairing hitam)]
    bye: object = None                             # PesertaPairing yang mendapat BYE (atau None)
    peringatan: list = field(default_factory=list)


def boleh_bertemu(a, b, ketat=True):
    """Apakah a dan b boleh dipasangkan (belum pernah bertemu; warna mutlak tidak bentrok)."""
    if b.id_pemain in a.lawan or a.id_pemain in b.lawan:
        return False
    if ketat:
        (warna_a, kuat_a), (warna_b, kuat_b) = a.preferensi, b.preferensi
        if kuat_a == 2 and kuat_b == 2 and warna_a == warna_b:
            return False
    return True


def tentukan_warna(a, b):
    """Menentukan (putih, hitam) untuk pasangan a-b berdasarkan preferensi warna keduanya."""
    (warna_a, kuat_a), (warna_b, kuat_b) = a.preferensi, b.preferensi

    if warna_a is None and warna_b is None:
        return (a, b) if a.no_awal < b.no_awal else (b, a)
    if warna_a is None:
        return (b, a) if warna_b == PUTIH else (a, b)
    if warna_b is None:
        return (a, b) if warna_a == PUTIH else (b, a)
    if warna_a != warna_b:                         # keduanya bisa dipenuhi
        return (a, b) if warna_a == PUTIH else (b, a)

    # Sama-sama ingin warna yang sama: yang preferensinya lebih kuat menang,
    # lalu selisih warna terbesar, lalu peringkat lebih tinggi.
    if kuat_a != kuat_b:
        menang = a if kuat_a > kuat_b else b
    elif abs(a.selisih_warna) != abs(b.selisih_warna):
        menang = a if abs(a.selisih_warna) > abs(b.selisih_warna) else b
    else:
        menang = a if a.no_awal < b.no_awal else b
    kalah = b if menang is a else a
    return (menang, kalah) if warna_a == PUTIH else (kalah, menang)


def _kandidat_lawan(a, lain):
    """
    Urutan calon lawan untuk `a` (pemain teratas yang belum berpasangan):
    S2 kelompoknya (Dutch), sisa S1, lalu kelompok poin di bawahnya (downfloat).
    `lain` sudah terurut dan seluruhnya berpoin <= poin a.
    """
    kelompok = [a] + [p for p in lain if p.poin == a.poin]
    separuh = len(kelompok) // 2
    s2 = kelompok[separuh:] if len(kelompok) > 1 else []
    sisa_s1 = kelompok[1:separuh]
    bawah = [p for p in lain if p.poin != a.poin]
    return s2 + sisa_s1 + bawah


def _cari_pasangan(urut, ketat, batas_node):
    """
    Pencarian runut-balik (backtracking) menurut urutan preferensi Dutch.
    Mengembalikan [(a, b), ...] (a lebih tinggi peringkatnya) atau None bila mustahil.
    Kegagalan disimpan per himpunan sisa pemain (memoization) agar cepat.
    """
    gagal = set()
    cacah = [0]

    def rekursi(sisa):
        if not sisa:
            return []
        kunci = tuple(p.id_pemain for p in sisa)
        if kunci in gagal:
            return None
        cacah[0] += 1
        if cacah[0] > batas_node:
            raise _BatasNodeTercapai()

        a, lain = sisa[0], sisa[1:]
        for b in _kandidat_lawan(a, lain):
            if not boleh_bertemu(a, b, ketat):
                continue
            hasil = rekursi([p for p in lain if p is not b])
            if hasil is not None:
                return [(a, b)] + hasil
        gagal.add(kunci)
        return None

    return rekursi(list(urut))


def _periksa_warna(pasangan, bye, ketat):
    """Menyusun peringatan bila hasil pairing membuat warna seorang pemain tidak ideal."""
    peringatan = []
    if not ketat:
        peringatan.append("Aturan warna dilonggarkan agar semua peserta bisa dipasangkan.")
    for putih, hitam in pasangan:
        for pemain, warna in ((putih, PUTIH), (hitam, HITAM)):
            baru = pemain.warna + [warna]
            if len(baru) >= 3 and baru[-1] == baru[-2] == baru[-3]:
                peringatan.append(f"{pemain.id_pemain} mendapat warna yang sama 3 kali berturut-turut.")
            elif abs(baru.count(PUTIH) - baru.count(HITAM)) > 2:
                peringatan.append(f"{pemain.id_pemain} selisih warnanya lebih dari 2.")
    if bye is not None and bye.pernah_bye:
        peringatan.append(f"{bye.id_pemain} sudah pernah mendapat BYE (tidak ada kandidat lain).")
    return peringatan


def buat_pairing(peserta, batas_node=BATAS_NODE):
    """
    Menyusun pairing satu babak untuk daftar `peserta` (PesertaPairing, status Aktif saja).
    Mengembalikan HasilPairing; melempar PairingGagal bila tidak ada pairing tanpa rematch.
    """
    if len(peserta) < 2:
        raise PairingGagal("Pairing membutuhkan minimal 2 peserta berstatus Aktif.")

    urut = sorted(peserta, key=lambda p: (-p.poin, p.no_awal))
    pertama = not any(p.warna for p in urut)

    # Kandidat BYE: belum pernah BYE dulu, lalu poin terendah, lalu peringkat terbawah
    if len(urut) % 2:
        kandidat_bye = sorted(urut, key=lambda p: (p.pernah_bye, p.poin, -p.no_awal))
    else:
        kandidat_bye = [None]

    for ketat in (True, False):
        for bye in kandidat_bye:
            try:
                pasangan = _cari_pasangan([p for p in urut if p is not bye], ketat, batas_node)
            except _BatasNodeTercapai:
                pasangan = None
            if pasangan is None:
                continue

            if pertama:
                # Babak 1: pemain S1 berpapan ganjil memegang Putih, papan genap Hitam
                berwarna = [(a, b) if i % 2 == 0 else (b, a) for i, (a, b) in enumerate(pasangan)]
            else:
                berwarna = [tentukan_warna(a, b) for a, b in pasangan]
            return HasilPairing(berwarna, bye, _periksa_warna(berwarna, bye, ketat))

    raise PairingGagal(
        "Tidak ada pairing yang valid tanpa mempertemukan lawan yang sama dua kali. "
        "Kurangi jumlah babak atau ubah status peserta."
    )


def urutkan_papan(pasangan, bye=None):
    """
    Mengurutkan papan seperti Swiss-Manager: poin tertinggi di papan pertama
    (poin tertinggi salah satu pemain, lalu jumlah poin kedua pemain, lalu SNo terkecil).
    BYE selalu di papan terakhir.
    """
    def kunci(pasang):
        putih, hitam = pasang
        return (-max(putih.poin, hitam.poin), -(putih.poin + hitam.poin), min(putih.no_awal, hitam.no_awal))

    daftar = sorted(pasangan, key=kunci)
    return daftar
