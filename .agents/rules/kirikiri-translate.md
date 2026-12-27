---
trigger: always_on
---

# KiriKiri Translation & Backup Rules

- **WAJIB BACKUP DULU:** Sebelum memodifikasi atau mem-pack file game KiriKiri apa pun, wajib buat backup di `./_backup_original/` dan pastikan file backup berhasil dibuat.
- **LOKASI KERJA:** Bekerja langsung di dalam folder game KiriKiri (tempat `*.exe` dan `*.xp3`), gunakan `./_work_tl/` untuk file kerja sementara, dan hasilkan `patch.xp3` sebagai overlay.
- **MULTI-BAHASA:** Pada file `.scn` (PSB) multi-bahasa, prioritaskan `krkr_add_language` untuk menambah slot bahasa baru (`id`), lalu **wajib** daftarkan di `main/default.tjs` + `main/syslangtext_<lang>.ini` (`krkr_register_game_language`) serta lengkapi `main/config_pulldown.func`, `uipsd/config_pulldown.csv`, `uipsd/config_game.csv`, dan PNG tombol bahasa (`SetUILanguageType(1)` jika tidak ada `config_<lang>.csv`).
- **PROTEKSI TAG:** Jaga semua tag KiriKiri (`[r]`, `[l]`, `[p]`, `%s`, `\n`, `<I>`, `</I>`) dan kutip dialog (`「...」`).
- **REFERENSI:** Selalu ikuti prosedur lengkap di `SKILL.md` dan `RULES.md`.
