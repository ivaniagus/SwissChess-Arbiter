"""
Modul algoritma.py
Kumpulan algoritma murni (tanpa UI & tanpa file) untuk:
- Pengurutan : Merge Sort (stabil, O(n log n))
- Pencarian  : Binary Search (O(log n)) dan pencarian kata kunci linear
- Natural key: pengurutan teks yang mengandung angka (P2 < P10)
Dipisahkan dari services.py agar mudah diuji dan dipakai ulang.
"""

import re


def kunci_alami(teks):
    """
    Mengubah teks menjadi kunci urut 'natural'.
    Contoh: 'OCU26-010' -> ['ocu', 26, '-', 10, '']
    Sehingga 'OCU26-2' diurutkan sebelum 'OCU26-10'.
    """
    potongan = re.split(r"(\d+)", str(teks).lower())
    return [int(p) if p.isdigit() else p for p in potongan]


def merge_sort(data, key=lambda x: x, reverse=False):
    """
    Mengurutkan data dengan algoritma Merge Sort (divide and conquer).

    Parameter:
        data    : iterable yang akan diurutkan (tidak diubah, mengembalikan list baru)
        key     : fungsi (boleh lambda) untuk mengambil nilai pembanding
        reverse : True untuk urutan menurun

    Sifat: stabil (elemen dengan kunci sama tetap pada urutan semula).
    """
    data = list(data)
    if len(data) <= 1:
        return data

    tengah = len(data) // 2
    kiri = merge_sort(data[:tengah], key, reverse)
    kanan = merge_sort(data[tengah:], key, reverse)
    return _gabung(kiri, kanan, key, reverse)


def _gabung(kiri, kanan, key, reverse):
    """Menggabungkan dua list yang sudah terurut menjadi satu list terurut."""
    hasil = []
    i = j = 0
    while i < len(kiri) and j < len(kanan):
        a, b = key(kiri[i]), key(kanan[j])
        # '>=' / '<=' (bukan '>' / '<') menjaga kestabilan sort
        ambil_kiri = (a >= b) if reverse else (a <= b)
        if ambil_kiri:
            hasil.append(kiri[i])
            i += 1
        else:
            hasil.append(kanan[j])
            j += 1
    hasil.extend(kiri[i:])
    hasil.extend(kanan[j:])
    return hasil


def binary_search(data_terurut, target, key=lambda x: x):
    """
    Binary Search pada data yang SUDAH terurut berdasarkan `key`.

    Mengembalikan indeks elemen, atau -1 jika tidak ditemukan.
    `target` harus sudah dalam bentuk kunci (hasil key(...)).
    """
    kiri, kanan = 0, len(data_terurut) - 1
    while kiri <= kanan:
        tengah = (kiri + kanan) // 2
        nilai = key(data_terurut[tengah])
        if nilai == target:
            return tengah
        if nilai < target:
            kiri = tengah + 1
        else:
            kanan = tengah - 1
    return -1


def cari_kata_kunci(data, kata, *pengambil_teks):
    """
    Pencarian kata kunci linear (substring, tidak peka huruf besar/kecil).

    *pengambil_teks : satu atau lebih fungsi yang mengambil teks dari satu
                      elemen, mis. lambda p: p.nama, lambda p: p.instansi.
    Elemen lolos jika kata kunci muncul pada salah satu teks.
    """
    kata = str(kata).strip().lower()
    if not kata:
        return list(data)
    return [
        item for item in data
        if any(kata in str(ambil(item)).lower() for ambil in pengambil_teks)
    ]
