# MCP-KiriKiri-Translate

**Model Context Protocol (MCP) Server & CLI Toolkit for KiriKiri2 / KiriKiriZ Visual Novel Translation & Multi-Language Modding.**

Bongkar arsip `.xp3`, dekripsi `.tjs` / `.ks`, parse & recompile skenario `.scn` (PSB), **tambahkan bahasa baru** pada game KiriKiri multi-bahasa (tanpa menimpa bahasa asli), dan terjemahkan dialog berbasis konteks VN.

---

## Fitur Utama

- **Pure-Python XP3 Unpacker & Packer (`kirikiri_core/xp3.py`)**
  - Membongkar arsip `.xp3` (v1 & v2, zlib segments) dengan filter ekstensi atau file spesifik.
  - Mem-pack ulang direktori ke `.xp3` (atau membuat `patch.xp3` ringan yang langsung dibaca KiriKiri).
- **PSB / `.scn` Scenario Engine + Multi-Language Adder (`kirikiri_core/psb_engine.py`)**
  - Parse & rebuild file `PSB\0` / `MDF\0` (v2/v3) secara penuh.
  - Ekstrak dialog, nama pembicara, dan pilihan (`selects`) ke JSON terstruktur.
  - **`krkr_add_language`**: Menambahkan slot bahasa baru (misalnya `id` untuk Bahasa Indonesia) pada game KiriKiri multi-bahasa dengan mengkloning slot bahasa sumber.
- **KAG `.ks` & TJS Crypt Engine (`kirikiri_core/ks_engine.py`, `kirikiri_core/tjs_crypt.py`)**
  - Dekripsi & enkripsi ulang file `.tjs` / `.ks` berformat `FE FE 01/02 FF FE`, UTF-16LE, UTF-8, dan CP932.
  - Ekstrak dan rebuild dialog `.ks` sambil menjaga tag KAG (`[r]`, `[l]`, `[p]`, `[link]`).
- **Context-Aware Translation Engine (`kirikiri_core/translator.py`)**
  - Diambil dari mesin translasi `MCP-Ethornell-Translate`: bulk batching cepat, proteksi tag KiriKiri, glossary & honorifics, serta generator prompt LLM.

---

## Daftar MCP Tools

| Tool Name | Deskripsi |
| :--- | :--- |
| `krkr_unpack_xp3` | Bongkar arsip `.xp3` (mendukung filter `target_file` dan `extensions`). |
| `krkr_pack_xp3` | Pack folder menjadi arsip `.xp3` (atau `patch.xp3`). |
| `krkr_get_info` | Inspeksi metadata `.xp3`, `.scn` (PSB), atau `.ks`. |
| `krkr_decode_script` | Decode `.scn` atau `.ks` ke JSON dialog berkonteks. |
| `krkr_encode_script` | Compile ulang JSON terjemahan ke `.scn` atau `.ks`. |
| `krkr_add_language` | Tambah slot bahasa baru (mis. `id`) di file `.scn` multi-bahasa. |
| `krkr_register_game_language` | Daftarkan bahasa baru (mis. `id`) ke `main/default.tjs` (`.multiLangLanguageTags`, menu, dll.) & kloning `syslangtext_<src>.ini` agar muncul di menu game. |
| `krkr_translate` | Terjemahkan JSON dialog ke bahasa target (`id`, `en`, dll.). |
| `krkr_generate_llm_prompt` | Buat prompt konteks VN untuk diterjemahkan oleh LLM. |

---

## Prompt Setup Otomatis MCP & Skill oleh AI (Claude, Codex, Cursor, Antigravity, dll.)

Salin dan tempel prompt ini ke AI Agent apa pun (**Claude Code, Claude Desktop, OpenAI Codex, Cursor, Windsurf, atau Antigravity `agy`**) **langsung di dalam folder game KiriKiri**:

```text
Kamu bekerja langsung di dalam folder game KiriKiri ini.
Tolong clone dan setup `MCP-KiriKiri-Translate` (MCP server + AI Skill) secara otomatis sesuai client/environment yang kamu gunakan:
1. Jika folder `MCP-KiriKiri-Translate` belum ada di sini, clone dari GitHub:
   `git clone https://github.com/myzert/MCP-KiriKiri-Translate.git`
2. Deteksi path absolut `<PATH_REPO>` dan daftarkan MCP server `mcp-kirikiri-translate` ke client MCP yang aktif:
   - Claude Code: `claude mcp add mcp-kirikiri-translate -e PYTHONIOENCODING=utf-8 -e PYTHONPATH=<PATH_REPO> -- python3 <PATH_REPO>/server.py`
   - OpenAI Codex CLI: `codex mcp add mcp-kirikiri-translate --env PYTHONIOENCODING=utf-8 --env PYTHONPATH=<PATH_REPO> -- python3 <PATH_REPO>/server.py`
   - Antigravity (`agy`): `agy mcp add --env PYTHONIOENCODING=utf-8 --env PYTHONPATH=<PATH_REPO> mcp-kirikiri-translate python3 <PATH_REPO>/server.py`
   - Claude Desktop / Cursor / Windsurf / lainnya: tambahkan konfigurasi dari `<PATH_REPO>/mcp_config.json` dengan path absolut `<PATH_REPO>/server.py` ke file config MCP client-mu.
   - Jika client tidak mendukung MCP, kamu tetap bisa langsung memakai CLI (`python3 <PATH_REPO>/cli.py`).
3. Baca dan patuhi Skill & Rules dari `<PATH_REPO>/SKILL.md`, `<PATH_REPO>/RULES.md`, `<PATH_REPO>/AGENTS.md`, `<PATH_REPO>/.cursorrules`, dan `<PATH_REPO>/.agents/`.
4. Jalankan `python3 -m unittest discover -s tests -v` di dalam `<PATH_REPO>` untuk memastikan semua modul & MCP server normal.
5. ATURAN WAJIB SEBELUM MODIFIKASI GAME: Sebelum unpack, edit, atau packing file game apa pun, WAJIB backup dulu file `.xp3` target (dan `patch.xp3` jika ada) ke folder `_backup_original/`!
```

---

## Integrasi MCP, Skill & Rules AI

- **Universal AI Agent Support:** Mendukung **Claude Code**, **Claude Desktop**, **OpenAI Codex**, **Cursor**, **Windsurf**, **Antigravity (`agy`)**, maupun mode **CLI mandiri** tanpa MCP.
- **AI Agent Skill (`SKILL.md`):** Lihat [SKILL.md](SKILL.md) (juga tersedia di [.agents/skills/mcp-kirikiri-translate/SKILL.md](.agents/skills/mcp-kirikiri-translate/SKILL.md)) untuk panduan lengkap AI Agent, aturan **wajib backup sebelum eksekusi**, **troubleshooting masalah umum** (root-path `patch.xp3`, `SetUILanguageType`, PSB `arr3`, dan nameplate `700x68 vs 570x68`), serta **command prompt siap paste** yang dijalankan langsung di dalam folder game.
- **Aturan Wajib (`RULES.md` / `AGENTS.md` / `.cursorrules`):** Lihat [RULES.md](RULES.md), [AGENTS.md](AGENTS.md), [.cursorrules](.cursorrules), dan [.agents/rules/kirikiri-translate.md](.agents/rules/kirikiri-translate.md) untuk aturan keselamatan backup, proteksi tag KiriKiri, dan alur multi-bahasa.

### Struktur Repositori
```text
MCP-KiriKiri-Translate/
├── kirikiri_core/
│   ├── xp3.py          # Unpack & pack arsip .xp3 (v1/v2)
│   ├── psb_engine.py   # Parser/compiler PSB (.scn) & add_language
│   ├── ks_engine.py    # Parser/compiler KAG (.ks)
│   ├── tjs_crypt.py    # Dekripsi/enkripsi TJS (FE FE 01/02 FF FE)
│   └── translator.py   # Mesin translasi konteks VN & bulk batching
├── tests/
│   └── test_kirikiri.py
├── .agents/
│   ├── rules/kirikiri-translate.md
│   └── skills/mcp-kirikiri-translate/SKILL.md
├── server.py           # MCP Server (JSON-RPC 2.0 stdio)
├── cli.py              # Antarmuka CLI mandiri
├── mcp_config.json     # Konfigurasi MCP Client
├── SKILL.md            # Skill AI + Prompt siap paste
├── RULES.md            # Aturan wajib backup & workflow
├── AGENTS.md           # Entrypoint instruksi AI Agent
├── .cursorrules        # Aturan untuk Cursor AI
├── LICENSE             # GNU GPL-3.0
└── README.md
```

### Cara Manual per Client MCP

#### Claude Code
```bash
claude mcp add mcp-kirikiri-translate -e PYTHONIOENCODING=utf-8 -e PYTHONPATH=/path/to/MCP-KiriKiri-Translate -- python3 /path/to/MCP-KiriKiri-Translate/server.py
```

#### OpenAI Codex CLI
```bash
codex mcp add mcp-kirikiri-translate --env PYTHONIOENCODING=utf-8 --env PYTHONPATH=/path/to/MCP-KiriKiri-Translate -- python3 /path/to/MCP-KiriKiri-Translate/server.py
```

#### Antigravity CLI (`agy`)
```bash
agy mcp add --env PYTHONIOENCODING=utf-8 --env PYTHONPATH=/path/to/MCP-KiriKiri-Translate mcp-kirikiri-translate python3 /path/to/MCP-KiriKiri-Translate/server.py
```

#### Claude Desktop / Cursor / Windsurf (`mcp_config.json`)
Lihat [mcp_config.json](mcp_config.json) dan sesuaikan path ke folder `MCP-KiriKiri-Translate`.

---

## Penggunaan CLI

```bash
# 1. Cek isi arsip .xp3
python3 cli.py info /path/to/after.xp3

# 2. Bongkar hanya file .scn dan .ks
python3 cli.py unpack /path/to/after.xp3 ./extracted --ext .scn .ks

# 3. Decode skenario .scn ke JSON
python3 cli.py decode ./extracted/after01_02.txt.scn ./after01_02.json

# 4. Terjemahkan ke Bahasa Indonesia
python3 cli.py translate ./after01_02.json ./after01_02_id.json --from ja --to id

# 5a. Timpa slot bahasa tertentu, ATAU
python3 cli.py encode ./extracted/after01_02.txt.scn ./after01_02_id.json ./patched/after01_02.txt.scn

# 5b. Tambah bahasa baru ('id') tanpa menghapus bahasa asli
python3 cli.py add-lang ./extracted/after01_02.txt.scn ./patched/after01_02.txt.scn --new-lang id --from-lang en --trans-json ./after01_02_id.json

# 6. Pack ke patch.xp3
python3 cli.py pack ./patched ./patch.xp3
```
