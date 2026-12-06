"""
Modul ui.py
Antarmuka grafis (Tkinter + ttk) SwissChess-Arbiter.

Alur pemakaian:
1. Atur Turnamen (nama + jumlah babak)  -> kode & ID peserta dibuat otomatis
2. Daftarkan SEMUA peserta (ID terisi otomatis, tidak perlu diketik)
3. Tab Pairing: pilih babak -> klik "Pairing Otomatis" -> isi hasil tiap papan
   (Elo, klasemen & tie-break Buchholz terhitung otomatis), lalu babak berikutnya.
Logika bisnis TIDAK ada di sini; semuanya dipanggil dari TurnamenManager.
"""

import os
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk

from src.models import TEKS_HASIL, buat_kode_turnamen, format_poin
from src.services import TurnamenManager
from src.storage import StorageCSV, StoragePairing, StorageTurnamen

# ---------- Lokasi data (relatif terhadap folder proyek, bukan folder kerja) ----------
FOLDER_PROYEK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH_CSV = os.path.join(FOLDER_PROYEK, "data", "data_turnamen.csv")
PATH_JSON = os.path.join(FOLDER_PROYEK, "data", "info_turnamen.json")
PATH_PAIRING = os.path.join(FOLDER_PROYEK, "data", "pairing_turnamen.json")

# ---------- Palet warna ----------
WARNA = {
    "bg": "#f4f6f8",
    "header": "#22313f",
    "kartu": "#31465a",
    "teks": "#1f2933",
    "redup": "#b8c4ce",
    "aksen": "#2b7a78",
    "aksen_gelap": "#205e5c",
    "emas": "#f0c75e",
    "garis": "#d5dce2",
    "ganjil": "#f2f6f8",
    "genap": "#ffffff",
    "podium": "#fff3cc",
    "selesai": "#e6f4ea",
    "bye": "#eef0f2",
}

# (kunci kolom, judul, lebar, rata) -- kolom babak disisipkan secara dinamis
KOLOM_AWAL = [
    ("rank", "#", 50, "center"),
    ("id_pemain", "ID", 100, "center"),
    ("nama", "Nama", 170, "w"),
    ("instansi", "Instansi", 150, "w"),
    ("rating", "Rating", 70, "center"),
    ("delta", "Elo", 62, "center"),
]
KOLOM_AKHIR = [
    ("poin", "Poin", 64, "center"),
    ("tie_break", "Buchholz", 80, "center"),
    ("status", "Status", 110, "center"),
]
KOLOM_MENURUN_DULU = {"rank", "rating", "delta", "poin", "tie_break"}

# Kolom tabel Pairing (sama seperti Swiss-Manager): kunci, judul, lebar, rata
KOLOM_PAIRING = [
    ("ppn", "Ppn.", 55, "center"),
    ("sno_putih", "SNo.", 62, "center"),
    ("putih", "White", 210, "w"),
    ("pts_putih", "Pts", 60, "center"),
    ("hasil", "Hasil", 110, "center"),
    ("pts_hitam", "Pts", 60, "center"),
    ("hitam", "Black", 210, "w"),
    ("sno_hitam", "SNo.", 62, "center"),
]

BIDANG_CARI = {"Semua": "semua", "ID": "id", "Nama": "nama", "Instansi": "instansi", "Status": "status"}
STATUS_PEMAIN = ["Aktif", "Drop", "Diskualifikasi"]


class TurnamenUI:
    """Kelas utama antarmuka pengguna turnamen."""

    def __init__(self, root):
        """Membangun jendela utama: memuat data, menyusun gaya, menu, header, isi, lalu menampilkan tabel."""
        self.root = root
        self.root.title("SwissChess-Arbiter")
        self.root.geometry("1320x780")
        self.root.minsize(1120, 660)

        # Inisialisasi penyimpanan & manager; gagal baca file -> tampilkan pesan, bukan crash
        self.storage = StorageCSV(PATH_CSV)
        self.storage_info = StorageTurnamen(PATH_JSON)
        self.storage_pairing = StoragePairing(PATH_PAIRING)
        try:
            self.manager = TurnamenManager(self.storage, self.storage_info, self.storage_pairing)
        except ValueError as error:
            messagebox.showerror("Gagal memuat data", str(error))
            self.root.destroy()
            raise SystemExit(1) from error

        # Variabel UI
        self.search_var = tk.StringVar()
        self.bidang_var = tk.StringVar(value="Semua")
        self.status_var = tk.StringVar(value="Siap")
        self.id_berikutnya_var = tk.StringVar()
        self.saran_babak_var = tk.StringVar()
        self.info_babak_var = tk.StringVar()
        self.petunjuk_pairing_var = tk.StringVar()
        self.langkah_vars = [tk.StringVar() for _ in range(3)]
        self.sort_kolom = "rank"
        self.sort_turun = True
        self._widget_daftar = []

        self._siapkan_gaya()
        self._buat_menu()
        self._buat_status_bar()
        self._buat_header()
        self._buat_isi()
        self._pasang_pintasan()

        self._segarkan_semua(ulang_kolom=True)
        self.root.after(300, self._pemeriksaan_awal)

    # ==================== GAYA ====================

    def _siapkan_gaya(self):
        """Mengatur tema ttk, font, dan warna seluruh widget."""
        keluarga = (
            "Segoe UI"
            if "Segoe UI" in tkfont.families()
            else tkfont.nametofont("TkDefaultFont").actual("family")
        )
        self.font = (keluarga, 10)
        self.font_tebal = (keluarga, 10, "bold")

        gaya = ttk.Style()
        gaya.theme_use("clam")
        self.root.configure(bg=WARNA["bg"])

        gaya.configure(".", background=WARNA["bg"], foreground=WARNA["teks"], font=self.font)
        gaya.configure("TLabelframe", background=WARNA["bg"], bordercolor=WARNA["garis"])
        gaya.configure("TLabelframe.Label", background=WARNA["bg"], font=self.font_tebal)
        gaya.configure("TNotebook", background=WARNA["bg"], borderwidth=0)
        gaya.configure("TNotebook.Tab", padding=(16, 7), font=self.font_tebal)
        gaya.map("TNotebook.Tab", background=[("selected", "#ffffff")])
        gaya.configure("TEntry", padding=5)
        gaya.configure("TCombobox", padding=5)
        gaya.configure("TSpinbox", padding=5)

        gaya.configure("Header.TFrame", background=WARNA["header"])
        gaya.configure("Kartu.TFrame", background=WARNA["kartu"])
        gaya.configure("Judul.TLabel", background=WARNA["header"], foreground="#ffffff", font=(keluarga, 17, "bold"))
        gaya.configure("Sub.TLabel", background=WARNA["header"], foreground=WARNA["redup"])
        gaya.configure("KartuAngka.TLabel", background=WARNA["kartu"], foreground=WARNA["emas"], font=(keluarga, 18, "bold"))
        gaya.configure("KartuJudul.TLabel", background=WARNA["kartu"], foreground=WARNA["redup"], font=(keluarga, 9))
        gaya.configure("Status.TLabel", background="#e3e8ec", padding=(10, 5))
        gaya.configure("Petunjuk.TLabel", foreground="#66737f", font=(keluarga, 9))
        gaya.configure("IdBaru.TLabel", foreground=WARNA["aksen"], font=(keluarga, 15, "bold"))
        gaya.configure("Judul2.TLabel", font=(keluarga, 13, "bold"))

        gaya.configure("Aksen.TButton", background=WARNA["aksen"], foreground="#ffffff", padding=(12, 7), font=self.font_tebal, borderwidth=0)
        gaya.map("Aksen.TButton", background=[("active", WARNA["aksen_gelap"]), ("disabled", "#a9b7b6")])
        gaya.configure("TButton", padding=(10, 6))
        gaya.configure("Header.TButton", padding=(12, 7), font=self.font_tebal)

        gaya.configure("Treeview", rowheight=29, background="#ffffff", fieldbackground="#ffffff", bordercolor=WARNA["garis"])
        gaya.configure("Treeview.Heading", font=self.font_tebal, background="#e3e8ec", padding=(4, 7))
        gaya.map("Treeview.Heading", background=[("active", "#d3dbe1")])
        gaya.map("Treeview", background=[("selected", WARNA["aksen"])], foreground=[("selected", "#ffffff")])

    # ==================== MENU, HEADER, STATUS ====================

    def _buat_menu(self):
        """Menyusun menu File, Turnamen, dan Bantuan."""
        menubar = tk.Menu(self.root)

        menu_file = tk.Menu(menubar, tearoff=0)
        menu_file.add_command(label="Simpan Sekarang   Ctrl+S", command=self._simpan_semua)
        menu_file.add_separator()
        menu_file.add_command(label="Keluar", command=self.root.destroy)
        menubar.add_cascade(label="File", menu=menu_file)

        menu_turnamen = tk.Menu(menubar, tearoff=0)
        menu_turnamen.add_command(label="Atur Turnamen...", command=self._dialog_turnamen)
        menu_turnamen.add_command(label="Ke Tab Pairing", command=lambda: self.notebook_kanan.select(1))
        menu_turnamen.add_command(label="Hitung Ulang Tie-Break", command=self._hitung_tie_break_semua)
        menubar.add_cascade(label="Turnamen", menu=menu_turnamen)

        menu_bantuan = tk.Menu(menubar, tearoff=0)
        menu_bantuan.add_command(label="Cara Pakai", command=self._tampilkan_bantuan)
        menubar.add_cascade(label="Bantuan", menu=menu_bantuan)

        self.root.config(menu=menubar)

    def _buat_status_bar(self):
        """Menyusun status bar di bagian bawah jendela."""
        ttk.Label(self.root, textvariable=self.status_var, style="Status.TLabel", anchor="w").pack(
            side=tk.BOTTOM, fill=tk.X
        )

    def _buat_header(self):
        """Banner atas: nama turnamen + kartu statistik + tombol pengaturan."""
        header = ttk.Frame(self.root, style="Header.TFrame", padding=(20, 14))
        header.pack(fill=tk.X)

        kiri = ttk.Frame(header, style="Header.TFrame")
        kiri.pack(side=tk.LEFT)
        self.judul_var = tk.StringVar()
        self.sub_var = tk.StringVar()
        ttk.Label(kiri, textvariable=self.judul_var, style="Judul.TLabel").pack(anchor="w")
        ttk.Label(kiri, textvariable=self.sub_var, style="Sub.TLabel").pack(anchor="w", pady=(2, 0))

        ttk.Button(header, text="Atur Turnamen", style="Header.TButton", command=self._dialog_turnamen).pack(
            side=tk.RIGHT, padx=(14, 0)
        )

        self.kartu = {}
        for kunci, judul in [
            ("babak_berjalan", "Babak berjalan"),
            ("rata_rating", "Rata-rata rating"),
            ("aktif", "Peserta aktif"),
            ("peserta", "Total peserta"),
        ]:
            self.kartu[kunci] = self._buat_kartu(header, judul)

    def _buat_kartu(self, parent, judul):
        """Membuat satu kartu statistik; mengembalikan StringVar angkanya."""
        kartu = ttk.Frame(parent, style="Kartu.TFrame", padding=(16, 8))
        kartu.pack(side=tk.RIGHT, padx=5)
        nilai = tk.StringVar(value="0")
        ttk.Label(kartu, textvariable=nilai, style="KartuAngka.TLabel").pack()
        ttk.Label(kartu, text=judul, style="KartuJudul.TLabel").pack()
        return nilai

    # ==================== ISI UTAMA ====================

    def _buat_isi(self):
        """Menyusun area utama: panel input di kiri dan tabel klasemen di kanan."""
        isi = ttk.Frame(self.root, padding=(14, 12, 14, 8))
        isi.pack(fill=tk.BOTH, expand=True)
        isi.columnconfigure(1, weight=1)
        isi.rowconfigure(0, weight=1)

        kiri = ttk.Frame(isi, width=350)
        kiri.pack_propagate(False)
        kiri.grid(row=0, column=0, sticky="ns", padx=(0, 14))
        self._buat_panel_kiri(kiri)

        kanan = ttk.Frame(isi)
        kanan.grid(row=0, column=1, sticky="nsew")
        self._buat_panel_kanan(kanan)

    def _baris_form(self, parent, baris, label, widget):
        """Menaruh pasangan label + widget pada satu baris grid."""
        ttk.Label(parent, text=label).grid(row=baris, column=0, sticky="w", pady=5, padx=(0, 10))
        widget.grid(row=baris, column=1, sticky="ew", pady=5)

    def _buat_panel_kiri(self, parent):
        """Menyusun panel kiri: tab Peserta (pendaftaran) dan ringkasan alur turnamen."""
        notebook = ttk.Notebook(parent)
        notebook.pack(fill=tk.BOTH, expand=True)

        # ---------- Tab 1: Peserta ----------
        tab_peserta = ttk.Frame(notebook, padding=16)
        tab_peserta.columnconfigure(1, weight=1)
        notebook.add(tab_peserta, text="Peserta")

        ttk.Label(tab_peserta, text="ID peserta berikutnya", style="Petunjuk.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w"
        )
        ttk.Label(tab_peserta, textvariable=self.id_berikutnya_var, style="IdBaru.TLabel").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(0, 12)
        )

        self.entry_nama = ttk.Entry(tab_peserta)
        self.entry_instansi = ttk.Entry(tab_peserta)
        self.spin_rating = ttk.Spinbox(tab_peserta, from_=100, to=3500, increment=50)
        self.spin_rating.set("1200")
        self._baris_form(tab_peserta, 2, "Nama", self.entry_nama)
        self._baris_form(tab_peserta, 3, "Instansi", self.entry_instansi)
        self._baris_form(tab_peserta, 4, "Rating awal", self.spin_rating)

        self.btn_daftar = ttk.Button(tab_peserta, text="Daftarkan Peserta", style="Aksen.TButton", command=self._daftar_pemain)
        self.btn_daftar.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(14, 6))
        ttk.Label(
            tab_peserta,
            text="Daftarkan semua peserta dulu; pendaftaran\nditutup begitu babak 1 dipairing.",
            style="Petunjuk.TLabel",
        ).grid(row=6, column=0, columnspan=2, sticky="w")

        self._widget_daftar = [self.entry_nama, self.entry_instansi, self.spin_rating, self.btn_daftar]
        for entri in (self.entry_nama, self.entry_instansi, self.spin_rating):
            entri.bind("<Return>", lambda _e: self._daftar_pemain())

        # ---------- Alur turnamen (ringkasan langkah) ----------
        alur = ttk.LabelFrame(tab_peserta, text="Alur turnamen", padding=10)
        alur.grid(row=7, column=0, columnspan=2, sticky="ew", pady=(22, 0))
        for var in self.langkah_vars:
            ttk.Label(alur, textvariable=var, wraplength=290, justify="left").pack(anchor="w", pady=2)
        ttk.Button(alur, text="Lanjut ke Pairing  ▶", style="Aksen.TButton", command=lambda: self.notebook_kanan.select(1)).pack(
            fill=tk.X, pady=(10, 0)
        )

    def _buat_panel_kanan(self, parent):
        """Menyusun panel kanan: tab Klasemen dan tab Pairing."""
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)
        self.notebook_kanan = ttk.Notebook(parent)
        self.notebook_kanan.grid(row=0, column=0, sticky="nsew")

        tab_klasemen = ttk.Frame(self.notebook_kanan, padding=(10, 10, 10, 6))
        tab_pairing = ttk.Frame(self.notebook_kanan, padding=(10, 10, 10, 6))
        self.notebook_kanan.add(tab_klasemen, text="Klasemen")
        self.notebook_kanan.add(tab_pairing, text="Pairing")
        self._buat_tab_klasemen(tab_klasemen)
        self._buat_tab_pairing(tab_pairing)

    def _buat_tab_klasemen(self, parent):
        """Menyusun tab Klasemen: toolbar pencarian, tabel klasemen, dan scrollbar."""
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)

        # ---------- Toolbar: judul + pencarian ----------
        toolbar = ttk.Frame(parent)
        toolbar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        ttk.Label(toolbar, text="Klasemen", style="Judul2.TLabel").pack(side=tk.LEFT)

        ttk.Button(toolbar, text="⟳", width=3, command=lambda: self._segarkan_semua()).pack(side=tk.RIGHT)
        combo_bidang = ttk.Combobox(
            toolbar, textvariable=self.bidang_var, values=list(BIDANG_CARI), state="readonly", width=9
        )
        combo_bidang.pack(side=tk.RIGHT, padx=(6, 6))
        ttk.Button(toolbar, text="✕", width=3, command=lambda: self.search_var.set("")).pack(side=tk.RIGHT, padx=(4, 0))
        self.entry_cari = ttk.Entry(toolbar, textvariable=self.search_var, width=30)
        self.entry_cari.pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Label(toolbar, text="Cari").pack(side=tk.RIGHT)

        # Pencarian langsung (live) saat mengetik atau mengganti bidang
        self.search_var.trace_add("write", lambda *_: self._refresh_tabel())
        combo_bidang.bind("<<ComboboxSelected>>", lambda _e: self._refresh_tabel())

        # ---------- Tabel ----------
        self.tree = ttk.Treeview(parent, show="headings", selectmode="browse")
        vsb = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=self.tree.yview)
        hsb = ttk.Scrollbar(parent, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=1, column=0, sticky="nsew")
        vsb.grid(row=1, column=1, sticky="ns")
        hsb.grid(row=2, column=0, sticky="ew")

        self.tree.tag_configure("ganjil", background=WARNA["ganjil"])
        self.tree.tag_configure("genap", background=WARNA["genap"])
        self.tree.tag_configure("podium", background=WARNA["podium"])
        self.tree.tag_configure("drop", foreground="#8a949c")
        self.tree.tag_configure("dq", foreground="#c0392b")

        ttk.Label(
            parent,
            text="Klik dua kali/klik kanan pada peserta untuk mengubah / menghapus",
            style="Petunjuk.TLabel",
        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))

        self._buat_context_menu()

    def _buat_tab_pairing(self, parent):
        """
        Menyusun tab Pairing: jumlah babak, pilihan babak, tombol Pairing Otomatis,
        tabel papan (Ppn., SNo., White, Pts, Hasil, Pts, Black, SNo.) dan tombol hasil.
        """
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(3, weight=1)

        # ---------- Baris 0: jumlah babak turnamen ----------
        atur = ttk.Frame(parent)
        atur.grid(row=0, column=0, columnspan=2, sticky="ew")
        ttk.Label(atur, text="Jumlah babak turnamen").pack(side=tk.LEFT)
        self.spin_jumlah_babak = ttk.Spinbox(atur, from_=1, to=15, width=4)
        self.spin_jumlah_babak.pack(side=tk.LEFT, padx=(8, 6))
        ttk.Button(atur, text="Terapkan", command=self._terapkan_jumlah_babak).pack(side=tk.LEFT)
        ttk.Label(atur, textvariable=self.saran_babak_var, style="Petunjuk.TLabel").pack(side=tk.LEFT, padx=14)

        # ---------- Baris 1: pilih babak + aksi ----------
        kontrol = ttk.Frame(parent)
        kontrol.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 4))
        ttk.Label(kontrol, text="Babak", style="Judul2.TLabel").pack(side=tk.LEFT)
        self.combo_babak = ttk.Combobox(kontrol, state="readonly", width=5, font=self.font_tebal)
        self.combo_babak.pack(side=tk.LEFT, padx=(8, 14))
        self.combo_babak.bind("<<ComboboxSelected>>", lambda _e: self._refresh_pairing())
        self.btn_pairing = ttk.Button(kontrol, text="▶  Pairing Otomatis", style="Aksen.TButton", command=self._lakukan_pairing)
        self.btn_pairing.pack(side=tk.LEFT)
        self.btn_hapus_pairing = ttk.Button(kontrol, text="Hapus Pairing", command=self._hapus_pairing)
        self.btn_hapus_pairing.pack(side=tk.LEFT, padx=(8, 0))
        self.btn_ekspor = ttk.Button(kontrol, text="Ekspor CSV", command=self._ekspor_pairing)
        self.btn_ekspor.pack(side=tk.RIGHT)

        # ---------- Baris 2: ringkasan babak ----------
        ringkas = ttk.Frame(parent)
        ringkas.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        ttk.Label(ringkas, textvariable=self.info_babak_var, font=self.font_tebal).pack(side=tk.LEFT)
        ttk.Label(ringkas, textvariable=self.petunjuk_pairing_var, style="Petunjuk.TLabel").pack(side=tk.LEFT, padx=14)

        # ---------- Baris 3: tabel papan ----------
        self.tree_pairing = ttk.Treeview(parent, show="headings", selectmode="browse", columns=[k[0] for k in KOLOM_PAIRING])
        for kunci, judul, lebar, rata in KOLOM_PAIRING:
            self.tree_pairing.heading(kunci, text=judul)
            self.tree_pairing.column(kunci, width=lebar, minwidth=lebar, anchor=rata, stretch=kunci in ("putih", "hitam"))
        vsb = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=self.tree_pairing.yview)
        self.tree_pairing.configure(yscrollcommand=vsb.set)
        self.tree_pairing.grid(row=3, column=0, sticky="nsew")
        vsb.grid(row=3, column=1, sticky="ns")
        self.tree_pairing.tag_configure("ganjil", background=WARNA["ganjil"])
        self.tree_pairing.tag_configure("genap", background=WARNA["genap"])
        self.tree_pairing.tag_configure("selesai", background=WARNA["selesai"])
        self.tree_pairing.tag_configure("bye", background=WARNA["bye"], foreground="#66737f")

        # ---------- Baris 4: tombol hasil ----------
        hasil = ttk.Frame(parent)
        hasil.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        ttk.Label(hasil, text="Hasil papan terpilih:").pack(side=tk.LEFT, padx=(0, 10))
        self.btn_hasil = []
        for teks, skor in (
            ("1 – 0   Putih menang  [1]", 1.0),
            ("½ – ½   Remis  [2]", 0.5),
            ("0 – 1   Hitam menang  [0]", 0.0),
            ("Hapus hasil  [Del]", None),
        ):
            tombol = ttk.Button(hasil, text=teks, command=lambda nilai=skor: self._set_hasil(nilai))
            tombol.pack(side=tk.LEFT, padx=(0, 6))
            self.btn_hasil.append(tombol)

        ttk.Label(
            parent,
            text="Pts = poin sebelum babak ini  •  Pilih papan lalu klik tombol hasil atau tekan 1 / 2 / 0  •",
            style="Petunjuk.TLabel",
        ).grid(row=5, column=0, columnspan=2, sticky="w", pady=(6, 0))

        # Menu klik kanan, pintasan keyboard, dan perubahan pilihan baris
        menu = tk.Menu(self.root, tearoff=0)
        for teks, skor in (("Putih menang  (1 – 0)", 1.0), ("Remis  (½ – ½)", 0.5), ("Hitam menang  (0 – 1)", 0.0)):
            menu.add_command(label=teks, command=lambda nilai=skor: self._set_hasil(nilai))
        menu.add_separator()
        menu.add_command(label="Hapus hasil", command=lambda: self._set_hasil(None))

        def tampil_menu(event):
            """Menampilkan menu hasil pada papan yang diklik kanan."""
            baris = self.tree_pairing.identify_row(event.y)
            if baris:
                self.tree_pairing.selection_set(baris)
                menu.tk_popup(event.x_root, event.y_root)

        for tombol in ("<Button-3>", "<Button-2>", "<Control-Button-1>"):
            self.tree_pairing.bind(tombol, tampil_menu)
        for tuts, skor in (("1", 1.0), ("2", 0.5), ("equal", 0.5), ("0", 0.0), ("Delete", None), ("BackSpace", None)):
            self.tree_pairing.bind(f"<Key-{tuts}>", lambda _e, nilai=skor: (self._set_hasil(nilai), "break")[1])
        self.tree_pairing.bind("<<TreeviewSelect>>", lambda _e: self._perbarui_tombol_hasil())

    def _buat_context_menu(self):
        """Menyusun menu klik kanan dan pengikat event tabel (klik ganda, Delete)."""
        self.context_menu = tk.Menu(self.root, tearoff=0)
        self.context_menu.add_command(label="Detail Peserta", command=self._detail_pemain)
        self.context_menu.add_command(label="Edit Peserta", command=self._edit_pemain_dialog)
        self.context_menu.add_command(label="Hitung Tie-Break", command=self._hitung_tie_break_terpilih)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="Hapus Peserta", command=self._hapus_pemain)

        def tampil_menu(event):
            """Menampilkan menu klik kanan pada baris yang diklik."""
            baris = self.tree.identify_row(event.y)
            if baris:
                self.tree.selection_set(baris)
                self.context_menu.tk_popup(event.x_root, event.y_root)

        for tombol in ("<Button-3>", "<Button-2>", "<Control-Button-1>"):
            self.tree.bind(tombol, tampil_menu)
        self.tree.bind("<Double-1>", self._klik_ganda)
        self.tree.bind("<Delete>", lambda _e: self._hapus_pemain())

    def _pasang_pintasan(self):
        """Memasang pintasan keyboard Ctrl+F, Ctrl+S, dan F5."""
        self.root.bind("<Control-f>", lambda _e: self.entry_cari.focus_set())
        self.root.bind("<Control-s>", lambda _e: self._simpan_semua())
        self.root.bind("<F5>", lambda _e: self._segarkan_semua())

    # ==================== PENYEGARAN TAMPILAN ====================

    def _atur_kolom(self):
        """Menyusun kolom tabel: dasar + satu kolom per babak (mengikuti jumlah babak)."""
        babak = self.manager.info.jumlah_babak
        kolom_babak = [(f"b{i}", f"B{i}", 46, "center") for i in range(1, babak + 1)]
        semua = KOLOM_AWAL + kolom_babak + KOLOM_AKHIR

        self.tree["columns"] = [k[0] for k in semua]
        self.tree["displaycolumns"] = [k[0] for k in semua]
        for kunci, judul, lebar, rata in semua:
            self.tree.column(
                kunci,
                width=lebar,
                minwidth=lebar if kunci.startswith("b") and kunci[1:].isdigit() else 50,
                anchor=rata,
                stretch=kunci in ("nama", "instansi"),
            )
            if kunci.startswith("b") and kunci[1:].isdigit():
                self.tree.heading(kunci, text=judul)  # kolom babak tidak bisa diurutkan
            else:
                self.tree.heading(kunci, command=lambda c=kunci: self._klik_header(c))
        self._perbarui_judul_kolom()

    def _perbarui_judul_kolom(self):
        """Memberi tanda panah ▲/▼ pada kolom yang sedang menjadi dasar pengurutan."""
        for kunci, judul, _lebar, _rata in KOLOM_AWAL + KOLOM_AKHIR:
            tanda = (" ▼" if self.sort_turun else " ▲") if kunci == self.sort_kolom else ""
            self.tree.heading(kunci, text=judul + tanda)

    def _segarkan_semua(self, ulang_kolom=False):
        """Menyegarkan header, form, daftar pilihan, dan tabel sekaligus."""
        if ulang_kolom:
            self._atur_kolom()
        self._refresh_header()
        self._refresh_form()
        self._refresh_tabel()
        self._refresh_pengaturan_babak()
        self._refresh_pairing()
        self._refresh_alur()

    def _refresh_header(self):
        """Memperbarui judul turnamen dan kartu statistik di header."""
        info = self.manager.info
        ringkas = self.manager.ringkasan()
        if info.sudah_diatur:
            self.judul_var.set(info.nama)
            self.sub_var.set(f"Kode ID: {info.kode}   •   {info.jumlah_babak} babak   •   Sistem Swiss")
        else:
            self.judul_var.set("Belum ada turnamen")
            self.sub_var.set("Klik “Atur Turnamen” untuk memulai")

        self.kartu["peserta"].set(str(ringkas["peserta"]))
        self.kartu["aktif"].set(str(ringkas["aktif"]))
        self.kartu["rata_rating"].set(str(ringkas["rata_rating"]))
        self.kartu["babak_berjalan"].set(f"{ringkas['babak_berjalan']} / {info.jumlah_babak}")

    def _refresh_form(self):
        """Memperbarui ID berikutnya dan status form pendaftaran (ditutup setelah babak 1 dipairing)."""
        info = self.manager.info
        if not info.sudah_diatur:
            self.id_berikutnya_var.set("Atur turnamen dulu")
            status = "disabled"
        elif not self.manager.pendaftaran_dibuka():
            self.id_berikutnya_var.set("Pendaftaran ditutup")
            status = "disabled"
        else:
            self.id_berikutnya_var.set(self.manager.buat_id_pemain())
            status = "!disabled"
        for widget in self._widget_daftar:
            widget.state([status])

    def _refresh_tabel(self):
        """Mengisi ulang tabel: cari kata kunci -> urutkan (Merge Sort) -> tampilkan."""
        manajer = self.manager
        jumlah_babak = manajer.info.jumlah_babak

        try:
            daftar = manajer.cari_kata_kunci(self.search_var.get(), BIDANG_CARI[self.bidang_var.get()])
        except ValueError:
            daftar = list(manajer.daftar_pemain)

        # Peringkat selalu dari klasemen penuh, apa pun kolom pengurutan yang dipilih
        peringkat = {p.id_pemain: n for n, p in enumerate(manajer.get_klasemen(), start=1)}
        daftar = manajer.urutkan_pemain(daftar, self.sort_kolom, self.sort_turun)

        terpilih = self.tree.selection()
        self.tree.delete(*self.tree.get_children())

        for baris, pemain in enumerate(daftar):
            hasil_babak = [
                pemain.simbol_babak(i) if i < pemain.jumlah_babak else "–" for i in range(jumlah_babak)
            ]
            nilai = (
                peringkat[pemain.id_pemain],
                pemain.id_pemain,
                pemain.nama,
                pemain.instansi,
                pemain.rating,
                self._teks_delta(pemain),
                *hasil_babak,
                f"{pemain.total_poin:.1f}",
                f"{pemain.tie_break:.1f}",
                pemain.status,
            )
            tags = []
            if pemain.status == "Diskualifikasi":
                tags.append("dq")
            elif pemain.status == "Drop":
                tags.append("drop")
            if peringkat[pemain.id_pemain] <= 3 and pemain.babak_dimainkan > 0:
                tags.append("podium")
            else:
                tags.append("genap" if baris % 2 == 0 else "ganjil")
            # iid = ID pemain, sehingga ID tidak pernah salah dibaca (mis. "007" menjadi 7)
            self.tree.insert("", tk.END, iid=pemain.id_pemain, values=nilai, tags=tags)

        if terpilih and self.tree.exists(terpilih[0]):
            self.tree.selection_set(terpilih[0])

        total = len(manajer.daftar_pemain)
        if self.search_var.get().strip():
            self.status_var.set(f"Ditemukan {len(daftar)} dari {total} peserta")
        else:
            self.status_var.set(f"Menampilkan {len(daftar)} peserta" if total else "Belum ada peserta")

    @staticmethod
    def _teks_delta(pemain):
        """Perubahan Elo pemain dibanding rating awal: '+15', '-8', '0', atau '–' bila belum main."""
        if not pemain.babak_dimainkan:
            return "–"
        return f"{pemain.perubahan_elo:+d}" if pemain.perubahan_elo else "0"

    def _klik_header(self, kolom):
        """Klik judul kolom: urutkan; klik lagi pada kolom yang sama membalik arah."""
        if self.sort_kolom == kolom:
            self.sort_turun = not self.sort_turun
        else:
            self.sort_kolom = kolom
            self.sort_turun = kolom in KOLOM_MENURUN_DULU
        self._perbarui_judul_kolom()
        self._refresh_tabel()

    # ==================== BANTUAN UMUM ====================

    def _coba(self, aksi, judul="Tidak dapat diproses"):
        """
        Menjalankan `aksi`. Mengembalikan (berhasil, hasil).
        ValueError (validasi/penyimpanan) ditampilkan sebagai dialog, bukan crash.
        """
        try:
            return True, aksi()
        except ValueError as error:
            messagebox.showerror(judul, str(error), parent=self.root)
        except Exception as error:  # pylint: disable=broad-except
            messagebox.showerror("Kesalahan tak terduga", f"{type(error).__name__}: {error}", parent=self.root)
        return False, None

    def _id_terpilih(self):
        """ID pemain yang dipilih di tabel (None bila tidak ada pilihan)."""
        pilihan = self.tree.selection()
        return pilihan[0] if pilihan else None

    def _pusatkan(self, dialog):
        """Menaruh dialog di tengah jendela utama."""
        dialog.update_idletasks()
        x = self.root.winfo_x() + (self.root.winfo_width() - dialog.winfo_width()) // 2
        y = self.root.winfo_y() + (self.root.winfo_height() - dialog.winfo_height()) // 3
        dialog.geometry(f"+{max(x, 0)}+{max(y, 0)}")

    def _buat_dialog(self, judul):
        """Membuat jendela dialog modal standar (Esc untuk menutup)."""
        dialog = tk.Toplevel(self.root)
        dialog.title(judul)
        dialog.configure(bg=WARNA["bg"])
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.bind("<Escape>", lambda _e: dialog.destroy())
        return dialog

    def _pemeriksaan_awal(self):
        """Dijalankan setelah jendela tampil: peringatan data rusak & ajakan atur turnamen."""
        pesan = []
        if self.storage.baris_corrupt:
            pesan.append(f"{len(self.storage.baris_corrupt)} baris data rusak dilewati:\n- " + "\n- ".join(self.storage.baris_corrupt[:5]))
        if self.storage_info.peringatan:
            pesan.append(self.storage_info.peringatan)
        pesan.extend(self.manager.peringatan_muat)
        if pesan:
            messagebox.showwarning("Perhatian saat memuat data", "\n\n".join(pesan), parent=self.root)
        if not self.manager.info.sudah_diatur:
            self._dialog_turnamen()

    # ==================== TURNAMEN ====================

    def _dialog_turnamen(self):
        """Dialog pengaturan turnamen; kode & ID peserta dibuat otomatis dari nama."""
        info = self.manager.info
        sudah_ada_peserta = bool(self.manager.daftar_pemain)
        dialog = self._buat_dialog("Atur Turnamen")
        bingkai = ttk.Frame(dialog, padding=22)
        bingkai.pack()
        bingkai.columnconfigure(1, weight=1)

        ttk.Label(bingkai, text="Pengaturan Turnamen", style="Judul2.TLabel").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))

        nama_var = tk.StringVar(value=info.nama)
        entry_nama = ttk.Entry(bingkai, textvariable=nama_var, width=38)
        spin_babak = ttk.Spinbox(bingkai, from_=1, to=15, width=6)
        spin_babak.set(str(info.jumlah_babak))
        self._baris_form(bingkai, 1, "Nama turnamen", entry_nama)
        self._baris_form(bingkai, 2, "Jumlah babak", spin_babak)

        ttk.Label(bingkai, text="Kode ID").grid(row=3, column=0, sticky="w", pady=5)
        kode_var = tk.StringVar()
        ttk.Label(bingkai, textvariable=kode_var, style="IdBaru.TLabel").grid(row=3, column=1, sticky="w", pady=5)

        def perbarui_pratinjau(*_):
            """Memperbarui pratinjau kode ID dari nama turnamen yang sedang diketik."""
            if sudah_ada_peserta and info.kode:
                kode_var.set(f"{info.kode}-001, {info.kode}-002, …   (tetap)")
            elif nama_var.get().strip():
                kode = buat_kode_turnamen(nama_var.get())
                kode_var.set(f"{kode}-001, {kode}-002, …")
            else:
                kode_var.set("—")

        nama_var.trace_add("write", perbarui_pratinjau)
        perbarui_pratinjau()

        ttk.Label(
            bingkai,
            text="ID peserta dibuat otomatis dari nama turnamen.\nBila sudah ada peserta, kode lama dipertahankan agar ID tetap konsisten.",
            style="Petunjuk.TLabel",
        ).grid(row=4, column=0, columnspan=2, sticky="w", pady=(6, 14))

        def simpan():
            """Menyimpan pengaturan turnamen lalu menyegarkan seluruh tampilan."""
            try:
                babak = int(spin_babak.get())
            except ValueError:
                messagebox.showerror("Tidak valid", "Jumlah babak harus berupa bilangan bulat.", parent=dialog)
                return
            berhasil, _ = self._coba(lambda: self.manager.atur_turnamen(nama_var.get(), babak), "Pengaturan tidak valid")
            if berhasil:
                dialog.destroy()
                self._segarkan_semua(ulang_kolom=True)
                self.status_var.set(f"Turnamen “{self.manager.info.nama}” disimpan. ID berikutnya: {self.manager.buat_id_pemain()}")

        tombol = ttk.Frame(bingkai)
        tombol.grid(row=5, column=0, columnspan=2, sticky="e")
        ttk.Button(tombol, text="Batal", command=dialog.destroy).pack(side=tk.RIGHT, padx=(8, 0))
        ttk.Button(tombol, text="Simpan", style="Aksen.TButton", command=simpan).pack(side=tk.RIGHT)

        dialog.bind("<Return>", lambda _e: simpan())
        self._pusatkan(dialog)
        entry_nama.focus_set()

    # ==================== PESERTA ====================

    def _daftar_pemain(self):
        """Handler tombol Daftarkan: validasi isian, daftarkan peserta, lalu segarkan tampilan."""
        nama = self.entry_nama.get().strip()
        instansi = self.entry_instansi.get().strip()
        if not nama or not instansi:
            messagebox.showwarning("Data belum lengkap", "Nama dan Instansi wajib diisi.", parent=self.root)
            return
        try:
            rating = int(self.spin_rating.get().strip())
        except ValueError:
            messagebox.showerror("Tidak valid", "Rating harus berupa bilangan bulat.", parent=self.root)
            return

        berhasil, pemain = self._coba(lambda: self.manager.daftar_pemain_baru(nama, instansi, rating), "Pendaftaran gagal")
        if berhasil:
            self.entry_nama.delete(0, tk.END)
            self.entry_instansi.delete(0, tk.END)
            self.spin_rating.set("1200")
            self._segarkan_semua()
            self.status_var.set(f"{pemain.nama} terdaftar dengan ID {pemain.id_pemain}")
            self.tree.see(pemain.id_pemain)
            self.entry_nama.focus_set()

    def _klik_ganda(self, event):
        """Klik ganda pada baris tabel membuka dialog edit peserta."""
        if self.tree.identify_region(event.x, event.y) == "cell":
            self._edit_pemain_dialog()

    def _edit_pemain_dialog(self):
        """Membuka dialog untuk mengubah nama, instansi, rating, dan status peserta terpilih."""
        id_pemain = self._id_terpilih()
        pemain = self.manager.cari_pemain_by_id(id_pemain) if id_pemain else None
        if pemain is None:
            return

        dialog = self._buat_dialog(f"Edit Peserta — {pemain.id_pemain}")
        bingkai = ttk.Frame(dialog, padding=22)
        bingkai.pack()
        bingkai.columnconfigure(1, weight=1)

        ttk.Label(bingkai, text=pemain.id_pemain, style="IdBaru.TLabel").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))

        e_nama = ttk.Entry(bingkai, width=34)
        e_nama.insert(0, pemain.nama)
        e_instansi = ttk.Entry(bingkai)
        e_instansi.insert(0, pemain.instansi)
        s_rating = ttk.Spinbox(bingkai, from_=100, to=3500, increment=50)
        s_rating.set(str(pemain.rating_awal))
        c_status = ttk.Combobox(bingkai, values=STATUS_PEMAIN, state="readonly")
        c_status.set(pemain.status)
        self._baris_form(bingkai, 1, "Nama", e_nama)
        self._baris_form(bingkai, 2, "Instansi", e_instansi)
        self._baris_form(bingkai, 3, "Rating awal", s_rating)
        self._baris_form(bingkai, 4, "Status", c_status)

        def simpan():
            """Menyimpan perubahan data peserta lalu menyegarkan tampilan."""
            try:
                rating = int(s_rating.get())
            except ValueError:
                messagebox.showerror("Tidak valid", "Rating harus berupa bilangan bulat.", parent=dialog)
                return
            berhasil, _ = self._coba(
                lambda: self.manager.update_atribut_pemain(
                    pemain.id_pemain,
                    nama=e_nama.get(),
                    instansi=e_instansi.get(),
                    rating_awal=rating,
                    status=c_status.get(),
                ),
                "Perubahan tidak valid",
            )
            if berhasil:
                dialog.destroy()
                self._segarkan_semua()
                self.status_var.set(f"Peserta {pemain.id_pemain} diperbarui")

        ttk.Label(
            bingkai,
            text=f"Rating saat ini {pemain.rating}. Mengubah rating awal\nmenghitung ulang Elo seluruh pertandingan.",
            style="Petunjuk.TLabel",
        ).grid(row=5, column=0, columnspan=2, sticky="w", pady=(4, 0))

        tombol = ttk.Frame(bingkai)
        tombol.grid(row=6, column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(tombol, text="Batal", command=dialog.destroy).pack(side=tk.RIGHT, padx=(8, 0))
        ttk.Button(tombol, text="Simpan", style="Aksen.TButton", command=simpan).pack(side=tk.RIGHT)

        dialog.bind("<Return>", lambda _e: simpan())
        self._pusatkan(dialog)
        e_nama.focus_set()

    def _hapus_pemain(self):
        """Menghapus peserta terpilih setelah konfirmasi (ditolak jika sudah punya hasil)."""
        id_pemain = self._id_terpilih()
        pemain = self.manager.cari_pemain_by_id(id_pemain) if id_pemain else None
        if pemain is None:
            return
        if not messagebox.askyesno("Konfirmasi hapus", f"Hapus peserta {pemain.nama} ({pemain.id_pemain})?", parent=self.root):
            return
        berhasil, _ = self._coba(lambda: self.manager.hapus_pemain(pemain.id_pemain), "Tidak dapat menghapus")
        if berhasil:
            self._segarkan_semua()
            self.status_var.set(f"Peserta {pemain.id_pemain} dihapus")

    def _detail_pemain(self):
        """Menampilkan rincian hasil, lawan, poin, dan Buchholz peserta terpilih."""
        id_pemain = self._id_terpilih()
        pemain = self.manager.cari_pemain_by_id(id_pemain) if id_pemain else None
        if pemain is None:
            return
        baris = [
            f"{pemain.nama}  —  {pemain.instansi}",
            f"Rating awal {pemain.rating_awal}  →  sekarang {pemain.rating} ({pemain.perubahan_elo:+d})   •   Status {pemain.status}",
            "",
        ]
        riwayat = {r["babak"]: r for r in self.manager.riwayat_pemain(pemain.id_pemain)}
        for i in range(1, pemain.jumlah_babak + 1):
            r = riwayat.get(i)
            if r is None:
                baris.append(f"Babak {i}:  belum dipairing")
            elif r["warna"] == "BYE":
                baris.append(f"Babak {i}:  BYE  (+1 poin)")
            else:
                rival = self.manager.cari_pemain_by_id(r["lawan"])
                lawan_teks = f"{r['lawan']} ({rival.nama})" if rival else r["lawan"]
                if r["skor"] is None:
                    hasil_teks = "belum dimainkan"
                else:
                    hasil_teks = f"{format_poin(r['skor'])}   Elo {r['elo']:+d}"
                baris.append(f"Babak {i}:  papan {r['papan']}, {r['warna']}  vs {lawan_teks}   →  {hasil_teks}")
        baris += ["", f"Total poin {pemain.total_poin:.1f}   •   Buchholz {pemain.tie_break:.1f}"]
        messagebox.showinfo(f"Detail {pemain.id_pemain}", "\n".join(baris), parent=self.root)

    # ==================== PAIRING ====================

    def _babak_terpilih(self):
        """Nomor babak yang dipilih di tab Pairing (None bila belum ada)."""
        try:
            return int(self.combo_babak.get())
        except ValueError:
            return None

    def _babak_awal(self):
        """Babak yang paling relevan: berikutnya bila babak terakhir sudah selesai, selain itu terakhir."""
        manajer = self.manager
        terakhir = manajer.babak_terpairing()
        if terakhir == 0:
            return 1
        if manajer.babak_selesai(terakhir) and terakhir < manajer.info.jumlah_babak:
            return terakhir + 1
        return terakhir

    def _refresh_pengaturan_babak(self):
        """Memperbarui kotak jumlah babak dan teks saran jumlah babak."""
        manajer = self.manager
        self.spin_jumlah_babak.set(str(manajer.info.jumlah_babak))
        peserta = len(manajer.daftar_pemain)
        teks = f"Saran Swiss untuk {peserta} peserta: {manajer.saran_jumlah_babak()} babak"
        if peserta >= 2 and manajer.info.jumlah_babak >= peserta:
            teks += "  •  jumlah babak sebaiknya lebih kecil dari jumlah peserta"
        self.saran_babak_var.set(teks)

    def _baris_pairing(self, babak):
        """Baris tabel pairing satu babak: [(Ppn., SNo, White, Pts, Hasil, Pts, Black, SNo), ...]."""
        manajer = self.manager
        baris = []
        for papan in manajer.daftar_papan(babak):
            putih = manajer.cari_pemain_by_id(papan.putih)
            if papan.bye:
                baris.append((
                    papan.nomor, manajer.nomor_awal(putih.id_pemain), putih.nama,
                    format_poin(manajer.poin_sebelum_babak(putih, babak)), "BYE (+1)", "", "—", "",
                ))
                continue
            hitam = manajer.cari_pemain_by_id(papan.hitam)
            baris.append((
                papan.nomor, manajer.nomor_awal(putih.id_pemain), putih.nama,
                format_poin(manajer.poin_sebelum_babak(putih, babak)),
                TEKS_HASIL.get(papan.hasil, ""),
                format_poin(manajer.poin_sebelum_babak(hitam, babak)),
                hitam.nama, manajer.nomor_awal(hitam.id_pemain),
            ))
        return baris

    def _refresh_pairing(self):
        """Memperbarui pilihan babak, tabel pairing, ringkasan, dan status tombol."""
        manajer = self.manager
        total_babak = manajer.info.jumlah_babak
        daftar_babak = [str(i) for i in range(1, total_babak + 1)]
        self.combo_babak.configure(values=daftar_babak)
        if self.combo_babak.get() not in daftar_babak:
            self.combo_babak.set(str(self._babak_awal()))
        babak = self._babak_terpilih()

        # Isi tabel (pilihan baris dipertahankan)
        terpilih = self.tree_pairing.selection()
        self.tree_pairing.delete(*self.tree_pairing.get_children())
        for urut, nilai in enumerate(self._baris_pairing(babak)):
            papan = manajer.daftar_papan(babak)[urut]
            if papan.bye:
                tag = "bye"
            elif papan.selesai:
                tag = "selesai"
            else:
                tag = "genap" if urut % 2 == 0 else "ganjil"
            self.tree_pairing.insert("", tk.END, iid=str(papan.nomor), values=nilai, tags=(tag,))
        if terpilih and self.tree_pairing.exists(terpilih[0]):
            self.tree_pairing.selection_set(terpilih[0])

        # Ringkasan & petunjuk
        status = manajer.status_babak(babak)
        alasan = manajer.alasan_belum_bisa_pairing(babak)
        if status["terpairing"]:
            teks = f"Babak {babak}  •  {status['papan']} papan  •  {status['terisi']}/{status['papan']} hasil terisi"
            if status["bye"]:
                teks += f"  •  {status['bye']} BYE"
            self.info_babak_var.set(teks + ("   ✓ selesai" if status["selesai"] else ""))
            if not status["selesai"]:
                petunjuk = "Pilih papan, lalu tekan 1 (Putih menang), 2 (remis) atau 0 (Hitam menang)."
            elif babak < total_babak:
                petunjuk = f"Babak {babak} selesai. Pilih babak {babak + 1} lalu klik Pairing Otomatis."
            else:
                petunjuk = "Semua babak selesai. Lihat klasemen akhir di tab Klasemen."
        else:
            self.info_babak_var.set(f"Babak {babak}  •  belum dipairing")
            petunjuk = alasan or "Klik Pairing Otomatis untuk memasangkan peserta."
        self.petunjuk_pairing_var.set(petunjuk)

        self.btn_pairing.state(["!disabled" if alasan is None else "disabled"])
        self.btn_hapus_pairing.state(
            ["!disabled" if status["terpairing"] and babak == manajer.babak_terpairing() else "disabled"]
        )
        self.btn_ekspor.state(["!disabled" if status["terpairing"] else "disabled"])
        self._perbarui_tombol_hasil()

    def _perbarui_tombol_hasil(self):
        """Tombol hasil aktif hanya bila ada papan (bukan BYE) yang dipilih."""
        aktif = False
        pilihan = self.tree_pairing.selection()
        babak = self._babak_terpilih()
        if pilihan and babak:
            papan = next((p for p in self.manager.daftar_papan(babak) if str(p.nomor) == pilihan[0]), None)
            aktif = papan is not None and not papan.bye
        for tombol in self.btn_hasil:
            tombol.state(["!disabled" if aktif else "disabled"])

    def _refresh_alur(self):
        """Memperbarui ringkasan tiga langkah alur turnamen pada panel kiri."""
        manajer = self.manager
        info = manajer.info
        peserta = len(manajer.daftar_pemain)
        terakhir = manajer.babak_terpairing()
        selesai = sum(1 for b in range(1, info.jumlah_babak + 1) if manajer.babak_selesai(b))

        langkah1 = f"{'✓' if peserta >= 2 else '①'}  Daftarkan peserta: {peserta} terdaftar"
        if not manajer.pendaftaran_dibuka():
            langkah1 += " (ditutup)"
        langkah2 = f"{'✓' if info.sudah_diatur else '②'}  Jumlah babak: {info.jumlah_babak} (saran {manajer.saran_jumlah_babak()})"
        langkah3 = f"{'✓' if selesai == info.jumlah_babak and selesai else '③'}  Pairing & hasil: {terakhir}/{info.jumlah_babak} dipairing, {selesai} selesai"
        for var, teks in zip(self.langkah_vars, (langkah1, langkah2, langkah3)):
            var.set(teks)

    def _terapkan_jumlah_babak(self):
        """Mengubah jumlah babak turnamen dari tab Pairing."""
        if not self.manager.info.sudah_diatur:
            messagebox.showinfo("Info", "Atur nama turnamen terlebih dahulu.", parent=self.root)
            self._dialog_turnamen()
            return
        try:
            babak = int(self.spin_jumlah_babak.get())
        except ValueError:
            messagebox.showerror("Tidak valid", "Jumlah babak harus berupa bilangan bulat.", parent=self.root)
            return
        berhasil, _ = self._coba(lambda: self.manager.atur_turnamen(self.manager.info.nama, babak), "Pengaturan tidak valid")
        self._segarkan_semua(ulang_kolom=berhasil)
        if berhasil:
            self.status_var.set(f"Jumlah babak turnamen diatur menjadi {babak}")

    def _lakukan_pairing(self):
        """Handler tombol Pairing Otomatis untuk babak yang dipilih."""
        babak = self._babak_terpilih()
        manajer = self.manager
        if not babak:
            return
        if babak == 1:
            peserta = len(manajer.daftar_pemain)
            pesan = (
                f"Memasangkan babak 1 untuk {len(manajer.filter_pemain(status='Aktif'))} peserta aktif.\n\n"
                "Setelah babak 1 dipairing, pendaftaran peserta baru DITUTUP\n"
                "(bisa dibuka lagi dengan menghapus pairing babak 1)."
            )
            if peserta >= 2 and manajer.info.jumlah_babak >= peserta:
                pesan += (
                    f"\n\nPerhatian: {manajer.info.jumlah_babak} babak untuk {peserta} peserta terlalu banyak "
                    f"untuk sistem Swiss; pairing bisa gagal di babak akhir karena lawan habis."
                )
            if not messagebox.askyesno("Mulai pairing babak 1", pesan + "\n\nLanjutkan?", parent=self.root):
                return

        berhasil, papan = self._coba(lambda: manajer.pairing_babak(babak), "Pairing gagal")
        if not berhasil:
            return
        self.combo_babak.set(str(babak))
        self._segarkan_semua()
        pertandingan = [p for p in papan if not p.bye]
        self.status_var.set(f"Babak {babak} dipairing: {len(pertandingan)} papan" + (", 1 peserta BYE" if len(pertandingan) < len(papan) else ""))
        if manajer.peringatan_pairing:
            messagebox.showwarning("Catatan pairing", "\n".join(manajer.peringatan_pairing), parent=self.root)
        anak = self.tree_pairing.get_children()
        if anak:
            self.tree_pairing.selection_set(anak[0])
            self.tree_pairing.focus(anak[0])
            self.tree_pairing.focus_set()

    def _hapus_pairing(self):
        """Menghapus pairing babak terakhir (beserta hasilnya) setelah konfirmasi."""
        babak = self._babak_terpilih()
        status = self.manager.status_babak(babak) if babak else None
        if not status or not status["terpairing"]:
            return
        pesan = f"Hapus pairing babak {babak}?"
        if status["terisi"]:
            pesan += f"\n\n{status['terisi']} hasil yang sudah diisi ikut terhapus dan rating Elo dihitung ulang."
        if babak == 1:
            pesan += "\n\nPendaftaran peserta akan dibuka kembali."
        if not messagebox.askyesno("Konfirmasi hapus pairing", pesan, parent=self.root):
            return
        berhasil, _ = self._coba(lambda: self.manager.hapus_pairing_babak(babak), "Tidak dapat menghapus pairing")
        if berhasil:
            self._segarkan_semua()
            self.status_var.set(f"Pairing babak {babak} dihapus")

    def _set_hasil(self, skor_putih):
        """Mengisi (1.0 / 0.5 / 0.0) atau menghapus (None) hasil papan terpilih; Elo ikut diperbarui."""
        pilihan = self.tree_pairing.selection()
        babak = self._babak_terpilih()
        if not pilihan or not babak:
            return
        nomor = int(pilihan[0])
        manajer = self.manager
        papan = next((p for p in manajer.daftar_papan(babak) if p.nomor == nomor), None)
        if papan is None or papan.bye:
            return
        if babak < manajer.babak_terpairing() and not messagebox.askyesno(
            "Koreksi babak sebelumnya",
            f"Babak {babak} bukan babak terakhir. Mengubah hasilnya menghitung ulang rating Elo "
            f"semua babak berikutnya, tetapi pairing babak berikutnya tidak berubah.\n\nLanjutkan?",
            parent=self.root,
        ):
            return

        berhasil, _ = self._coba(lambda: manajer.catat_hasil_papan(babak, nomor, skor_putih), "Hasil tidak valid")
        if not berhasil:
            return
        self._segarkan_semua()

        putih, hitam = manajer.cari_pemain_by_id(papan.putih), manajer.cari_pemain_by_id(papan.hitam)
        if skor_putih is None:
            pesan = f"Hasil papan {nomor} dihapus; rating {putih.nama} dan {hitam.nama} dikembalikan"
        else:
            pesan = (
                f"Papan {nomor}: {putih.nama} {putih.rating} ({putih.elo_babak[babak - 1]:+d})  "
                f"{TEKS_HASIL[skor_putih]}  {hitam.nama} {hitam.rating} ({hitam.elo_babak[babak - 1]:+d})"
            )
        if manajer.babak_selesai(babak) and babak == manajer.babak_terpairing() and babak < manajer.info.jumlah_babak:
            self.combo_babak.set(str(babak + 1))
            self._refresh_pairing()
            pesan += f"   •   Babak {babak} selesai, lanjut pairing babak {babak + 1}"
        else:
            self._pilih_papan_berikutnya(nomor)
        self.status_var.set(pesan)

    def _pilih_papan_berikutnya(self, nomor_sekarang):
        """Memilih papan berikutnya yang belum berhasil (melingkar); bila semua terisi, tetap di papan ini."""
        babak = self._babak_terpilih()
        papan_babak = [p for p in self.manager.daftar_papan(babak) if not p.bye]
        urutan = [p for p in papan_babak if p.nomor > nomor_sekarang] + [p for p in papan_babak if p.nomor <= nomor_sekarang]
        tujuan = next((p for p in urutan if not p.selesai), None)
        iid = str((tujuan or next(p for p in papan_babak if p.nomor == nomor_sekarang)).nomor)
        self.tree_pairing.selection_set(iid)
        self.tree_pairing.focus(iid)
        self.tree_pairing.see(iid)

    def _ekspor_pairing(self):
        """Menyimpan pairing babak terpilih ke file CSV (untuk dicetak / dibuka di Excel)."""
        babak = self._babak_terpilih()
        if not babak or not self.manager.status_babak(babak)["terpairing"]:
            return
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title=f"Ekspor pairing babak {babak}",
            defaultextension=".csv",
            initialfile=f"pairing_babak_{babak}.csv",
            filetypes=[("CSV", "*.csv"), ("Semua file", "*.*")],
        )
        if not path:
            return
        judul = [k[1] for k in KOLOM_PAIRING]
        berhasil, _ = self._coba(
            lambda: StoragePairing.ekspor_csv(path, [judul] + [list(b) for b in self._baris_pairing(babak)]),
            "Gagal mengekspor",
        )
        if berhasil:
            self.status_var.set(f"Pairing babak {babak} diekspor ke {path}")

    # ==================== TIE-BREAK ====================

    def _hitung_tie_break_semua(self):
        """Menghitung ulang Buchholz seluruh peserta dari data lawan."""
        if not self.manager.daftar_pemain:
            messagebox.showinfo("Info", "Belum ada peserta.", parent=self.root)
            return
        berhasil, _ = self._coba(self.manager.hitung_tie_break_semua, "Gagal menghitung tie-break")
        if berhasil:
            self._segarkan_semua()
            self.status_var.set("Tie-break (Buchholz) dihitung ulang dari hasil pertandingan")

    def _hitung_tie_break_terpilih(self):
        """Menghitung ulang Buchholz peserta yang dipilih pada tabel."""
        id_pemain = self._id_terpilih()
        if not id_pemain:
            return
        berhasil, nilai = self._coba(lambda: self.manager.hitung_tie_break(id_pemain), "Gagal menghitung tie-break")
        if berhasil:
            self._segarkan_semua()
            self.status_var.set(f"Buchholz {id_pemain}: {nilai:.1f}")

    # ==================== FILE & BANTUAN ====================

    def _simpan_semua(self):
        """Menyimpan seluruh data ke file CSV dan JSON (Ctrl+S)."""
        berhasil, _ = self._coba(self.manager.simpan_semua, "Gagal menyimpan")
        if berhasil:
            self.status_var.set("Semua data tersimpan ke file CSV & JSON")

    def _tampilkan_bantuan(self):
        """Menampilkan panduan singkat penggunaan aplikasi."""
        messagebox.showinfo(
            "Cara Pakai",
            "1. Klik “Atur Turnamen”: isi nama & jumlah babak.\n"
            "    Kode dan ID peserta dibuat otomatis (contoh OCU26-001).\n\n"
            "2. Tab Peserta: daftarkan SEMUA peserta (nama, instansi, rating).\n\n"
            "3. Tab Pairing: tentukan jumlah babak (ada saran), pilih Babak 1,\n"
            "    lalu klik “Pairing Otomatis”. Pendaftaran ditutup setelah ini.\n\n"
            "4. Isi hasil tiap papan: pilih baris, tekan 1 (Putih menang),\n"
            "    2 (remis) atau 0 (Hitam menang). Elo kedua pemain, klasemen\n"
            "    dan Buchholz langsung diperbarui.\n\n"
            "5. Setelah semua hasil terisi, pilih babak berikutnya lalu Pairing\n"
            "    Otomatis lagi — satu babak per satu babak.\n\n"
            "Pintasan: Ctrl+F cari  •  Ctrl+S simpan  •  F5 segarkan  •  Del hapus",
            parent=self.root,
        )


def main():
    """Menjalankan aplikasi."""
    try:  # Tampilan lebih tajam di Windows dengan layar DPI tinggi
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except (ImportError, AttributeError, OSError):
        pass

    root = tk.Tk()
    TurnamenUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
