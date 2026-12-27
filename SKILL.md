---
name: mcp-kirikiri-translate
description: Panduan lengkap untuk AI Agent dalam membongkar, menerjemahkan, menambah bahasa baru, dan mem-pack ulang game engine KiriKiri2 / KiriKiriZ / KAG / PSB (.xp3, .scn, .ks, .tjs) menggunakan MCP server atau CLI MCP-KiriKiri-Translate.
---

# MCP-KiriKiri-Translate — AI Agent Skill

> [!CAUTION]
> **ATURAN WAJIB SEBELUM EKSEKUSI (MANDATORY BACKUP RULE):**
> 1. **WAJIB BACKUP DULU** sebelum mengubah, menimpa, atau mem-pack file game apa pun!
> 2. Sebelum menjalankan proses terjemahan/patching di dalam folder game, AI **HARUS** membuat folder backup (misalnya `./_backup_original/`) dan menyalin file target asli (`.xp3` yang akan dimodifikasi, `savedata/`, atau `*.exe` / `*.dll` terkait) — **atau** gunakan metode overlay `patch.xp3` / `patch2.xp3` tanpa menyentuh `.xp3` asli, namun tetap wajib mem-backup jika ada file asli yang akan ditimpa.
> 3. **DILARANG KERAS** menghapus atau menimpa file `.xp3` asli sebelum backup terverifikasi ada dan ukurannya cocok.

---

## Konteks Kerja AI
- AI bekerja **langsung di dalam direktori game KiriKiri** (tempat `*.exe` dan `*.xp3` berada).
- Jangan pernah memodifikasi file game asli tanpa backup.
- Gunakan folder kerja sementara (misalnya `./_work_tl/extracted/`, `./_work_tl/json/`, `./_work_tl/patched/`) di dalam folder game, lalu bersihkan atau rapikan setelah `patch.xp3` selesai dibuat.

---

## Alur Kerja Standar untuk AI Agent

### Langkah 1: Backup Wajib (WAJIB DILAKUKAN PERTAMA)
Sebelum melakukan apa pun:
```bash
mkdir -p _backup_original
# Contoh jika akan memodifikasi after.xp3 atau data.xp3:
cp -n data.xp3 _backup_original/data.xp3
cp -n after.xp3 _backup_original/after.xp3
ls -lh _backup_original/
```
*(Jika menggunakan metode `patch.xp3` overlay, pastikan tetap cek apakah sudah ada `patch.xp3` sebelumnya—jika ada, backup dulu ke `_backup_original/patch.xp3.bak`!)*

### Langkah 2: Inspeksi Arsip `.xp3`
Gunakan MCP tool `krkr_get_info` atau CLI:
```bash
python3 MCP-KiriKiri-Translate/cli.py info after.xp3
```

### Langkah 3: Unpack File Skenario / Teks Saja
Ekstrak hanya file yang perlu diterjemahkan (`.scn`, `.ks`, `.tjs`, `.csv`) agar cepat dan hemat storage:
```bash
python3 MCP-KiriKiri-Translate/cli.py unpack after.xp3 ./_work_tl/extracted --ext .scn .ks .tjs
```
Atau via MCP: `krkr_unpack_xp3(xp3_path="after.xp3", output_dir="./_work_tl/extracted", extensions=[".scn", ".ks", ".tjs"])`.

### Langkah 4: Decode Skenario ke JSON
- Untuk `.scn` (PSB multi-bahasa / KAGEX / E-mote):
  - Cek jumlah bahasa dengan `krkr_get_info` pada file `.scn`.
  - Decode bahasa sumber (misal slot `0` = Jepang atau `1` = Inggris):
    `krkr_decode_script(script_path="./_work_tl/extracted/after01_02.txt.scn", output_json_path="./_work_tl/json/after01_02.json", lang="1")`
- Untuk `.ks` (KAG Script):
  - `krkr_decode_script(script_path="./_work_tl/extracted/scene01.ks", output_json_path="./_work_tl/json/scene01.json")`

### Langkah 5: Terjemahkan dengan Konteks VN
- Gunakan `krkr_translate` (otomatis bulk batching + proteksi tag `[r]`, `[l]`, `[p]`, `%s`, `\n`, honorifics), **ATAU**
- Gunakan `krkr_generate_llm_prompt` agar AI menerjemahkan langsung dengan kualitas tinggi dan konsistensi karakter/konteks, lalu simpan ke `*_id.json`.
- **Aturan Wajib Terjemahan:**
  - Jangan hapus/ubah tag KiriKiri (`[r]`, `[l]`, `[p]`, `<I>`, `</I>`, `\n`, `%s`).
  - Pertahankan tanda kutip dialog (`「...」` atau `"..."`) sesuai format asli.
  - Pertahankan honorifics (`-san`, `-kun`, `-chan`, `Senpai`, `Sensei`) jika sesuai konteks VN.

### Langkah 6: Build / Tambah Bahasa Baru
- **Opsi A — Tambah Bahasa Baru (Unik KiriKiri Multi-Bahasa):**
  1. Tambahkan slot bahasa baru di setiap file `.scn` dengan `krkr_add_language`:
     `krkr_add_language(original_scn_path=..., output_scn_path=..., new_lang="id", source_lang="1", translation_json_path=...)`
  2. **WAJIB JUGA** daftarkan bahasa baru ke konfigurasi game (`main/default.tjs` & `main/syslangtext_<src>.ini`) menggunakan `krkr_register_game_language` (atau `cli.py register-lang`):
     `krkr_register_game_language(default_tjs_path="./_work_tl/extracted/main/default.tjs", output_tjs_path="./_work_tl/patched/main/default.tjs", new_lang="id", lang_label="&Indonesian", source_ini_path="./_work_tl/extracted/main/syslangtext_en.ini", output_ini_path="./_work_tl/patched/main/syslangtext_id.ini")`
  3. **WAJIB JUGA** lengkapi UI tombol bahasa di `patch.xp3` agar muncul di menu *Language Select* & *Config* tanpa crash:
     - `main/config_pulldown.func`: tambahkan `<lang>_ui`, `<lang>_tx`, `<lang>_up`, `<lang>_lsui`, `<lang>_lstx`, `<lang>_lssb` (jika tidak membuat UI full `config_<lang>.csv`, arahkan `<lang>_ui` dan `<lang>_lsui` ke `SetUILanguageType(1)` / UI Inggris, sedangkan `<lang>_tx` dan `<lang>_up` ke index slot bahasa baru).
     - `uipsd/config_pulldown.csv` & gambar `uipsd/config_pulldown@__<lang>%button;{normal,over,on,nosave}.png`.
     - `uipsd/config_game.csv` (tambahkan `<lang>_defo`, `<lang>_over`, `<lang>_on`) & gambar `uipsd/config_game@language%button;<lang>__defo.png`, `<lang>__over.png`, `<lang>__on.png`.
     - Jika game memakai gambar nameplate per bahasa (`GetNameLayerImageFile` di `main/custom.tjs` mencari `<lang>_name_<tag>.png`), tambahkan fallback ke `en_name_<tag>` agar tidak error `Transition layer size mismatch 700x68 and 570x68`.
- **Opsi B — Timpa Slot Bahasa Tertentu:**
  Gunakan `krkr_encode_script(original_script_path=..., translation_json_path=..., output_script_path=..., target_lang="1")`.

### Langkah 7: Pack ke `patch.xp3`
> [!IMPORTANT]
> **Aturan Path `patch.xp3`:** Banyak game KiriKiri (`Initialize.tjs`) hanya memanggil `Storages.addAutoPath("patch.xp3>")` pada **root** arsip. Karena itu, file yang dipanggil tanpa nama folder (seperti `default.tjs`, `config_pulldown.func`, `syslangtext_<lang>.ini`, `config_pulldown.csv`, `config_game.csv`, dan aset PNG-nya) **WAJIB disalin ke root `./_work_tl/patched/`** (selain di `main/` atau `uipsd/`) sebelum di-pack ke `patch.xp3`.

Pack folder `./_work_tl/patched` menjadi `patch.xp3` (atau `patch2.xp3` jika `patch.xp3` sudah ada) di direktori utama game:
```bash
python3 MCP-KiriKiri-Translate/cli.py pack ./_work_tl/patched ./patch.xp3
```

---

## Command Prompt Siap Paste untuk AI

Salin dan tempel salah satu prompt di bawah ini ke AI Agent saat berada **langsung di dalam folder game KiriKiri**:

### 1. Prompt Terjemah Otomatis + Tambah Bahasa Baru (`id`)
```text
Kamu bekerja langsung di dalam folder game KiriKiri ini.
ATURAN WAJIB: Sebelum melakukan unpack, edit, atau packing apa pun, WAJIB buat backup terlebih dahulu ke folder `_backup_original/` (backup file `.xp3` target dan `patch.xp3` jika sudah ada). Jangan pernah menimpa file asli tanpa backup!

Setelah backup aman:
1. Baca `MCP-KiriKiri-Translate/SKILL.md` dan `RULES.md`, lalu gunakan MCP/CLI `MCP-KiriKiri-Translate`.
2. Inspeksi file `.xp3` di folder game ini dan ekstrak hanya file skenario (`.scn` / `.ks`) serta file konfigurasi/UI bahasa (`main/default.tjs`, `main/custom.tjs`, `main/config_pulldown.func`, `main/syslangtext_en.ini`, `uipsd/config_pulldown.csv`, `uipsd/config_game.csv`).
3. Decode skenario ke JSON, terjemahkan ke Bahasa Indonesia (`id`) dengan gaya VN yang alami (jaga tag `[r]`, `[l]`, `[p]`, `%s`, kutip `「...」`, dan honorifics).
4. Jika game mendukung multi-bahasa (`.scn`), gunakan `krkr_add_language` untuk menambahkan slot bahasa `id` tanpa menghapus bahasa asli. Jika tidak, gunakan `krkr_encode_script`.
5. Daftarkan bahasa `id` ke `main/default.tjs` + `main/syslangtext_id.ini` (`krkr_register_game_language`), lengkapi `main/config_pulldown.func` (`id_ui`/`id_lsui` -> `SetUILanguageType(1)`), `uipsd/config_pulldown.csv`, `uipsd/config_game.csv`, PNG tombol `id`, serta fallback nameplate `id_name_` -> `en_name_` di `main/custom.tjs` (`GetNameLayerImageFile`).
6. Salin file konfigurasi/UI dari `main/` dan `uipsd/` ke **root** `./_work_tl/patched/` (karena `Storages.addAutoPath("patch.xp3>")` membaca root arsip), lalu pack ke `patch.xp3` di root folder game dan verifikasi hasilnya.
```

---

## Troubleshooting & Masalah Umum (Wajib Diketahui AI)

1. **Bahasa baru (`id`) tidak muncul di menu Game / Config:**
   - **Penyebab:** `Initialize.tjs` sering hanya memanggil `Storages.addAutoPath("patch.xp3>")` pada **root** arsip, bukan subfolder `main/` atau `uipsd/`.
   - **Solusi:** Salin `default.tjs`, `custom.tjs`, `config_pulldown.func`, `syslangtext_<lang>.ini`, `config_pulldown.csv`, `config_game.csv`, dan semua PNG tombolnya ke **root** `patch.xp3` (selain di `main/` dan `uipsd/`).
2. **Crash saat memilih bahasa baru di Config UI:**
   - **Penyebab:** `SetUILanguageType(3)` mencari file UI lengkap `config_id.csv`, `title_id.csv`, dll. yang tidak ada.
   - **Solusi:** Arahkan `<lang>_ui` dan `<lang>_lsui` di `config_pulldown.func` ke `SetUILanguageType(1)` (UI English), sedangkan `<lang>_tx` dan `<lang>_up` tetap ke slot indeks bahasa baru (`3`).
3. **Crash saat New Game / Load Game setelah rebuild `.scn` (PSB):**
   - **Penyebab:** `arr3` pada PSB name-trie harus berisi indeks node terminal (`da_idx`), bukan `[0, 1, 2, ...]`.
   - **Solusi:** Sudah diperbaiki di `kirikiri_core/psb_engine.py` (`_build_name_trie`). Pastikan selalu memakai versi terbaru `MCP-KiriKiri-Translate`.
4. **Error `Transition layer size mismatch 700x68 and 570x68` saat dialog muncul:**
   - **Penyebab:** `GetNameLayerImageFile` di `main/custom.tjs` mencari `id_name_<karakter>.png` (`700x68`), lalu fallback ke teks nameplate (`570x68`) saat file tidak ada.
   - **Solusi:** Tambahkan fallback di `GetNameLayerImageFile` (`main/custom.tjs`): jika `image == "" && CurrentLanguageTag == "id"`, gunakan `getExistImageName("en_name_" + tag)`.

### 2. Prompt Terjemah Pakai Otak LLM (Kualitas Maksimal)
```text
Kamu bekerja langsung di dalam folder game KiriKiri ini.
PERINGATAN WAJIB: Lakukan BACKUP dulu ke `_backup_original/` sebelum menyentuh file game apa pun!

Tugasmu:
1. Backup `.xp3` target / `patch.xp3` (jika ada) ke `_backup_original/`.
2. Unpack file `.scn` / `.ks` dari arsip `.xp3` ke `./_work_tl/extracted/`.
3. Decode ke JSON menggunakan `krkr_decode_script` / `cli.py decode`.
4. Terjemahkan dialognya langsung oleh kamu sendiri (perhatikan speaker, konteks baris sebelumnya, nada bicara karakter, serta pertahankan semua tag KiriKiri dan honorifics) lalu simpan ke `*_id.json`.
5. Compile ulang ke `./_work_tl/patched/` dan pack menjadi `patch.xp3`.
```

### 3. Prompt Cepat Cek & Bongkar Saja (Tanpa Modifikasi Game)
```text
Kamu berada langsung di dalam folder game KiriKiri ini.
Jangan ubah atau timpa file game apa pun.
Gunakan `MCP-KiriKiri-Translate` untuk menginspeksi semua file `.xp3` di folder ini, daftar file skenario (`.scn`, `.ks`, `.tjs`), serta bahasa apa saja yang tersedia di dalam skenarionya.
```
