#!/usr/bin/env python3
"""
Model Context Protocol (MCP) Server for KiriKiri / KAG / PSB Visual Novel Translation.
Exposes tools over JSON-RPC 2.0 stdio:
- krkr_unpack_xp3
- krkr_pack_xp3
- krkr_get_info
- krkr_decode_script
- krkr_encode_script
- krkr_add_language
- krkr_translate
- krkr_generate_llm_prompt
"""

import json
import logging
import os
import sys
from typing import Any, Dict

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from kirikiri_core.ks_engine import KSScriptEngine
from kirikiri_core.multilang import clone_syslangtext_ini, register_language_in_default_tjs
from kirikiri_core.psb_engine import PSBScenarioEngine
from kirikiri_core.translator import ContextTranslator
from kirikiri_core.xp3 import list_xp3, pack_xp3, unpack_xp3

logging.basicConfig(level=logging.ERROR, stream=sys.stderr)

TOOLS = [
    {
        "name": "krkr_unpack_xp3",
        "description": "Unpack a KiriKiri .xp3 archive (supports XP3 v1/v2 and zlib segments). Can filter by target_file or extensions.",
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "xp3_path": {"type": "string", "description": "Path to the .xp3 archive file."},
                "output_dir": {"type": "string", "description": "Directory where extracted files will be saved."},
                "target_file": {"type": "string", "description": "Optional: extract only this specific file."},
                "extensions": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional: only extract files matching these extensions (e.g. ['.scn', '.ks', '.tjs']).",
                },
            },
            "required": ["xp3_path", "output_dir"],
        },
    },
    {
        "name": "krkr_pack_xp3",
        "description": "Pack a directory of files into a valid KiriKiri XP3 v2 archive (ideal for full archives or lightweight patch.xp3 overlays).",
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_dir": {"type": "string", "description": "Directory containing files to pack."},
                "output_xp3_path": {"type": "string", "description": "Destination path for the compiled .xp3 file."},
                "compress": {"type": "boolean", "description": "Whether to zlib-compress entries (default: true)."},
            },
            "required": ["input_dir", "output_xp3_path"],
        },
    },
    {
        "name": "krkr_get_info",
        "description": "Inspect a KiriKiri .xp3 archive, .scn (PSB) scenario, or .ks KAG script to view metadata, languages, and dialogue counts.",
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "Path to the .xp3, .scn, or .ks file."},
            },
            "required": ["file_path"],
        },
    },
    {
        "name": "krkr_decode_script",
        "description": "Decode a KiriKiri .scn (PSB) or .ks (KAG) script into an editable JSON dialogue file with speakers, choices, and context.",
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "script_path": {"type": "string", "description": "Path to the .scn or .ks script file."},
                "output_json_path": {"type": "string", "description": "Destination JSON path."},
                "lang": {"type": "string", "description": "Optional language code or slot index for multi-language .scn files."},
                "include_context": {"type": "boolean", "description": "Include preceding dialogue lines for context (default: true)."},
            },
            "required": ["script_path", "output_json_path"],
        },
    },
    {
        "name": "krkr_encode_script",
        "description": "Recompile translated JSON dialogue back into a KiriKiri .scn (PSB) or .ks (KAG) script.",
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "original_script_path": {"type": "string", "description": "Original .scn or .ks script file."},
                "translation_json_path": {"type": "string", "description": "Translated JSON file."},
                "output_script_path": {"type": "string", "description": "Destination path for the patched script."},
                "target_lang": {"type": "string", "description": "Optional language code or slot index for multi-language .scn files."},
            },
            "required": ["original_script_path", "translation_json_path", "output_script_path"],
        },
    },
    {
        "name": "krkr_add_language",
        "description": "Add a new language slot (e.g. 'id' for Indonesian) to a multi-language KiriKiri .scn (PSB) script without overwriting existing languages.",
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "original_scn_path": {"type": "string", "description": "Original multi-language .scn PSB file."},
                "output_scn_path": {"type": "string", "description": "Output .scn PSB file with the new language slot."},
                "new_lang": {"type": "string", "description": "New language code to add (e.g. 'id')."},
                "source_lang": {"type": "string", "description": "Existing language code/index to clone from (e.g. 'en' or 'ja')."},
                "translation_json_path": {"type": "string", "description": "Optional: translated JSON to populate the new language slot."},
            },
            "required": ["original_scn_path", "output_scn_path", "new_lang"],
        },
    },
    {
        "name": "krkr_register_game_language",
        "description": "Register a new language code (e.g. 'id') in KiriKiri's main/default.tjs (.multiLangLanguageTags, .multiLangMenuMap, etc.) and clone syslangtext_<src>.ini so the new language appears in the game menu.",
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "default_tjs_path": {"type": "string", "description": "Path to extracted main/default.tjs."},
                "output_tjs_path": {"type": "string", "description": "Output path for patched main/default.tjs."},
                "new_lang": {"type": "string", "description": "New language tag to register (e.g. 'id')."},
                "lang_label": {"type": "string", "description": "Optional menu label (e.g. '&Indonesian')."},
                "source_ini_path": {"type": "string", "description": "Optional path to source main/syslangtext_<src>.ini to clone."},
                "output_ini_path": {"type": "string", "description": "Optional output path for main/syslangtext_<new>.ini."},
            },
            "required": ["default_tjs_path", "output_tjs_path", "new_lang"],
        },
    },
    {
        "name": "krkr_translate",
        "description": "Translate dialogue items in a JSON file to a target language (e.g. 'id', 'en') with context awareness and glossary preservation.",
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_json_path": {"type": "string", "description": "Input dialogue JSON file."},
                "output_json_path": {"type": "string", "description": "Output translated JSON file."},
                "target_lang": {"type": "string", "description": "Target language code (default: 'id')."},
                "source_lang": {"type": "string", "description": "Source language code (default: 'ja')."},
                "glossary": {"type": "object", "description": "Custom key-value dictionary for character names and terms."},
            },
            "required": ["input_json_path", "output_json_path"],
        },
    },
    {
        "name": "krkr_generate_llm_prompt",
        "description": "Generate a context-aware visual novel translation prompt for LLMs from a decoded dialogue JSON file.",
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "json_path": {"type": "string", "description": "Path to dialogue JSON file."},
                "target_lang": {"type": "string", "description": "Target language (default: 'id')."},
                "source_lang": {"type": "string", "description": "Source language (default: 'ja')."},
                "start_id": {"type": "integer", "description": "Start dialogue index (default: 1)."},
                "count": {"type": "integer", "description": "Number of lines to include (default: 25)."},
            },
            "required": ["json_path"],
        },
    },
]


def handle_call_tool(name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    try:
        if name == "krkr_unpack_xp3":
            extracted = unpack_xp3(
                arguments["xp3_path"],
                arguments["output_dir"],
                target_file=arguments.get("target_file"),
                extensions=arguments.get("extensions"),
            )
            return {
                "content": [{
                    "type": "text",
                    "text": (
                        f"Extracted {len(extracted)} files to '{arguments['output_dir']}'.\n"
                        f"Samples: {', '.join(extracted[:10])}{'...' if len(extracted) > 10 else ''}"
                    ),
                }]
            }

        elif name == "krkr_pack_xp3":
            count = pack_xp3(
                arguments["input_dir"],
                arguments["output_xp3_path"],
                compress=arguments.get("compress", True),
            )
            return {
                "content": [{
                    "type": "text",
                    "text": f"Packed {count} files into XP3 archive: '{arguments['output_xp3_path']}'.",
                }]
            }

        elif name == "krkr_get_info":
            fpath = arguments["file_path"]
            if not os.path.exists(fpath):
                return {"isError": True, "content": [{"type": "text", "text": f"File not found: {fpath}"}]}
            lower = fpath.lower()
            if lower.endswith(".xp3"):
                entries = list_xp3(fpath)
                return {
                    "content": [{
                        "type": "text",
                        "text": (
                            f"XP3 Archive: {os.path.basename(fpath)}\n"
                            f"Total Files: {len(entries)}\n"
                            + "\n".join(f"  - {e['name']} ({e['original_size']} B)" for e in entries[:15])
                        ),
                    }]
                }
            elif lower.endswith(".scn") or lower.endswith(".psb"):
                info = PSBScenarioEngine.from_file(fpath).inspect()
                return {
                    "content": [{
                        "type": "text",
                        "text": (
                            f"PSB Scenario: {os.path.basename(fpath)}\n"
                            f"PSB Version: v{info['psb_version']} (MDF={info['is_mdf']})\n"
                            f"Languages: {', '.join(info['languages']) or 'None'}\n"
                            f"Scenes: {info['scene_count']}, Dialogues/Choices: {info['dialogue_count']}\n"
                            f"Speakers: {', '.join(info['speakers']) if info['speakers'] else 'None'}"
                        ),
                    }]
                }
            else:
                engine = KSScriptEngine.from_file(fpath)
                speakers = sorted({i["speaker"] for i in engine.items if i.get("speaker")})
                return {
                    "content": [{
                        "type": "text",
                        "text": (
                            f"KAG Script: {os.path.basename(fpath)} (format={engine.format_tag})\n"
                            f"Translatable Items: {len(engine.items)}\n"
                            f"Speakers: {', '.join(speakers) if speakers else 'None'}"
                        ),
                    }]
                }

        elif name == "krkr_decode_script":
            spath = arguments["script_path"]
            out_json = arguments["output_json_path"]
            include_ctx = arguments.get("include_context", True)
            if spath.lower().endswith(".scn") or spath.lower().endswith(".psb"):
                eng = PSBScenarioEngine.from_file(spath)
                items = eng.dump_to_json_file(out_json, lang=arguments.get("lang"), include_context=include_ctx)
            else:
                eng = KSScriptEngine.from_file(spath)
                eng.dump_to_json_file(out_json, include_context=include_ctx)
                items = eng.items
            return {
                "content": [{
                    "type": "text",
                    "text": f"Decoded {len(items)} items from '{spath}' -> '{out_json}'.",
                }]
            }

        elif name == "krkr_encode_script":
            orig = arguments["original_script_path"]
            trans_json = arguments["translation_json_path"]
            out_script = arguments["output_script_path"]
            if orig.lower().endswith(".scn") or orig.lower().endswith(".psb"):
                eng = PSBScenarioEngine.from_file(orig)
                applied = eng.build_to_file(trans_json, out_script, target_lang=arguments.get("target_lang"))
                msg = f"Rebuilt PSB '{out_script}' with {applied} translated entries."
            else:
                eng = KSScriptEngine.from_file(orig)
                eng.build_to_file(trans_json, out_script)
                msg = f"Rebuilt KAG script '{out_script}'."
            return {"content": [{"type": "text", "text": msg}]}

        elif name == "krkr_add_language":
            eng = PSBScenarioEngine.from_file(arguments["original_scn_path"])
            trans_items = None
            tpath = arguments.get("translation_json_path")
            if tpath:
                with open(tpath, "r", encoding="utf-8") as f:
                    trans_items = json.load(f)
            slot_idx = eng.add_language(
                new_lang_code=arguments["new_lang"],
                source_lang=arguments.get("source_lang"),
                translations=trans_items,
            )
            eng.psb.to_file(arguments["output_scn_path"])
            return {
                "content": [{
                    "type": "text",
                    "text": (
                        f"Added language '{arguments['new_lang']}' at slot index {slot_idx} "
                        f"-> saved to '{arguments['output_scn_path']}'."
                    ),
                }]
            }

        elif name == "krkr_register_game_language":
            modified = register_language_in_default_tjs(
                arguments["default_tjs_path"],
                arguments["output_tjs_path"],
                new_lang=arguments["new_lang"],
                lang_label=arguments.get("lang_label"),
            )
            ini_msg = ""
            if arguments.get("source_ini_path") and arguments.get("output_ini_path"):
                clone_syslangtext_ini(arguments["source_ini_path"], arguments["output_ini_path"])
                ini_msg = f" Cloned syslangtext INI -> '{arguments['output_ini_path']}'."
            return {
                "content": [{
                    "type": "text",
                    "text": (
                        f"Registered language '{arguments['new_lang']}' in '{arguments['output_tjs_path']}' "
                        f"(modified={modified}).{ini_msg}"
                    ),
                }]
            }

        elif name == "krkr_translate":
            with open(arguments["input_json_path"], "r", encoding="utf-8") as f:
                items = json.load(f)
            target_lang = arguments.get("target_lang", "id")
            source_lang = arguments.get("source_lang", "ja")
            translator = ContextTranslator(
                source_lang=source_lang,
                target_lang=target_lang,
                glossary=arguments.get("glossary"),
            )
            translated = translator.translate_items(items, target_lang=target_lang, source_lang=source_lang)
            with open(arguments["output_json_path"], "w", encoding="utf-8") as f:
                json.dump(translated, f, ensure_ascii=False, indent=2)
            return {
                "content": [{
                    "type": "text",
                    "text": f"Translated {len(translated)} items ({source_lang} -> {target_lang}) -> '{arguments['output_json_path']}'.",
                }]
            }

        elif name == "krkr_generate_llm_prompt":
            with open(arguments["json_path"], "r", encoding="utf-8") as f:
                items = json.load(f)
            start_id = arguments.get("start_id", 1)
            count = arguments.get("count", 25)
            selected = [i for i in items if i.get("id", 0) >= start_id][:count]
            translator = ContextTranslator(
                source_lang=arguments.get("source_lang", "ja"),
                target_lang=arguments.get("target_lang", "id"),
            )
            prompt = translator.create_llm_prompt(selected, target_lang=arguments.get("target_lang", "id"))
            return {"content": [{"type": "text", "text": prompt}]}

        else:
            return {"isError": True, "content": [{"type": "text", "text": f"Unknown tool: {name}"}]}

    except Exception as exc:
        return {"isError": True, "content": [{"type": "text", "text": f"Error executing {name}: {exc}"}]}


def run_stdio_server() -> None:
    """Main JSON-RPC 2.0 stdio event loop."""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue

        req_id = req.get("id")
        method = req.get("method")
        params = req.get("params", {})

        if method == "initialize":
            resp = {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "mcp-kirikiri-translate", "version": "1.0.0"},
                },
            }
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
        elif method == "notifications/initialized":
            pass
        elif method == "ping":
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": req_id, "result": {}}) + "\n")
            sys.stdout.flush()
        elif method == "tools/list":
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}) + "\n")
            sys.stdout.flush()
        elif method == "tools/call":
            call_res = handle_call_tool(params.get("name", ""), params.get("arguments", {}))
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": req_id, "result": call_res}) + "\n")
            sys.stdout.flush()
        elif req_id is not None:
            resp = {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    run_stdio_server()
