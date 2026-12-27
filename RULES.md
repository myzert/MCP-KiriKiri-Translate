# RULES — MCP-KiriKiri-Translate

Aturan wajib bagi AI Agent dan operator saat menggunakan **MCP-KiriKiri-Translate**.

---

## 1. ATURAN WAJIB BACKUP (NON-NEGOTIABLE)
- **WAJIB BACKUP SEBELUM EKSEKUSI:** Sebelum melakukan unpack, dekripsi, edit, encode, atau packing apa pun di folder game, **wajib** membuat folder `_backup_original/` di root folder game dan menyalin file `.xp3` target (serta `patch.xp3` / `patch2.xp3` jika sudah ada).
- **VERIFIKASI BACKUP:** Pastikan file backup ada di `_backup_original/` dengan ukuran byte yang sama sebelum melanjutkan langkah berikutnya.
- **DILARANG MENIMPA ARSIP ASLI:** Utamakan membuat arsip overlay `patch.xp3` / `patch2.xp3` daripada menimpa `data.xp3` atau `after.xp3` asli.

## 2. SYARAT LOKASI KERJA (LANGSUNG DI FOLDER GAME)
- AI harus bekerja **langsung di dalam direktori utama game KiriKiri** (direktori tempat `*.exe` dan `*.xp3` berada).
- Simpan file sementara di `./_work_tl/` (`extracted/`, `json/`, `patched/`) agar tidak mengotori root game.

## 3. ATURAN KEAMANAN SCRIPT & TAG KIRIKIRI
- **Jangan ubah atau hapus tag KiriKiri/KAG:** `[r]`, `[l]`, `[p]`, `[cm]`, `[ruby ...]`, `<I>`, `</I>`, `\n`, `%s`, `%d`.
- **Pertahankan tanda kutip & format pembicara:** `「...」`, `"..."`, `【Nama】`.
- **Jaga konsistensi istilah & honorifics:** `-san`, `-kun`, `-chan`, `Senpai`, `Sensei`, serta nama karakter sesuai glossary.

## 4. ATURAN MULTI-BAHASA (`krkr_add_language` & `krkr_register_game_language`)
- Jika file `.scn` (PSB) memiliki beberapa slot bahasa (mis. `ja`, `en`, `zh`), **prioritaskan `krkr_add_language`** untuk menambahkan slot bahasa baru (`id`) tanpa menghapus atau merusak bahasa asli.
- **WAJIB DAFTARKAN KE KONFIGURASI & UI GAME:** Menambah slot di `.scn` saja tidak cukup. Wajib daftarkan bahasa baru di `main/default.tjs` + `main/syslangtext_<lang>.ini` (`krkr_register_game_language`), serta lengkapi `main/config_pulldown.func`, `uipsd/config_pulldown.csv`, `uipsd/config_game.csv`, dan aset PNG tombol bahasa (`config_pulldown@__<lang>%button;*.png` & `config_game@language%button;<lang>__*.png`). Jika tidak membuat file UI `config_<lang>.csv`, arahkan `SetUILanguageType` untuk `<lang>_ui`/`<lang>_lsui` ke bahasa UI yang sudah ada (mis. `1` = English). **Salin juga file-file tersebut ke root `patch.xp3`** agar terbaca oleh `Storages.addAutoPath("patch.xp3>")`.
- Jika game hanya memiliki 1 bahasa atau menggunakan `.ks`, gunakan `krkr_encode_script` setelah backup aman.

## 5. ATURAN PENGGUNAAN MCP TOOLS
- Gunakan `krkr_get_info` terlebih dahulu untuk inspeksi `.xp3`, `.scn`, atau `.ks`.
- Gunakan `krkr_unpack_xp3` dengan filter `extensions=[".scn", ".ks", ".tjs"]` agar tidak mengekstrak aset audio/gambar bergiga-byte yang tidak perlu diterjemahkan.
- Selalu verifikasi hasil rebuild (`.scn` / `.ks` / `patch.xp3`) menggunakan `krkr_get_info` sebelum menyatakan selesai.
