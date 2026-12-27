# AGENTS.md — Panduan AI Agent

Selamat datang di **MCP-KiriKiri-Translate**.

Sebelum menjalankan tugas apa pun di repositori ini atau di dalam folder game KiriKiri:
1. **Baca dan patuhi [RULES.md](RULES.md)** — terutama **Aturan Wajib Backup** ke `_backup_original/` sebelum menyentuh file game apa pun.
2. **Baca [SKILL.md](SKILL.md)** untuk alur kerja lengkap (`krkr_get_info` -> `krkr_unpack_xp3` -> `krkr_decode_script` -> translate -> `krkr_add_language` / `krkr_register_game_language` + UI `config_game.csv`/`config_pulldown.func` -> `krkr_pack_xp3`) serta prompt siap pakai.
3. Jalankan `python3 -m unittest discover -s tests -v` setelah mengubah kode Python di `kirikiri_core/` atau `server.py`.
