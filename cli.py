#!/usr/bin/env python3
"""Standalone CLI for MCP-KiriKiri-Translate."""

import argparse
import json
import os
import sys

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from kirikiri_core.ks_engine import KSScriptEngine
from kirikiri_core.multilang import clone_syslangtext_ini, register_language_in_default_tjs
from kirikiri_core.psb_engine import PSBScenarioEngine
from kirikiri_core.translator import ContextTranslator
from kirikiri_core.xp3 import list_xp3, pack_xp3, unpack_xp3


def main() -> None:
    parser = argparse.ArgumentParser(description="KiriKiri / PSB / KAG Translation Toolkit")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_unpack = sub.add_parser("unpack", help="Unpack .xp3 archive")
    p_unpack.add_argument("xp3")
    p_unpack.add_argument("out_dir")
    p_unpack.add_argument("--ext", nargs="*", help="Filter extensions e.g. .scn .ks")

    p_pack = sub.add_parser("pack", help="Pack directory into .xp3")
    p_pack.add_argument("in_dir")
    p_pack.add_argument("out_xp3")
    p_pack.add_argument("--no-compress", action="store_true")

    p_info = sub.add_parser("info", help="Inspect .xp3, .scn, or .ks file")
    p_info.add_argument("file")

    p_dec = sub.add_parser("decode", help="Decode .scn or .ks to JSON")
    p_dec.add_argument("script")
    p_dec.add_argument("out_json")
    p_dec.add_argument("--lang", default=None)

    p_enc = sub.add_parser("encode", help="Encode translated JSON back to .scn or .ks")
    p_enc.add_argument("orig_script")
    p_enc.add_argument("trans_json")
    p_enc.add_argument("out_script")
    p_enc.add_argument("--lang", default=None)

    p_add = sub.add_parser("add-lang", help="Add new language slot to multi-language .scn")
    p_add.add_argument("orig_scn")
    p_add.add_argument("out_scn")
    p_add.add_argument("--new-lang", required=True)
    p_add.add_argument("--from-lang", default=None)
    p_add.add_argument("--trans-json", default=None)

    p_reg = sub.add_parser("register-lang", help="Register new language in main/default.tjs & syslangtext INI")
    p_reg.add_argument("default_tjs")
    p_reg.add_argument("out_tjs")
    p_reg.add_argument("--new-lang", required=True)
    p_reg.add_argument("--label", default=None)
    p_reg.add_argument("--src-ini", default=None)
    p_reg.add_argument("--out-ini", default=None)

    p_tl = sub.add_parser("translate", help="Translate dialogue JSON")
    p_tl.add_argument("in_json")
    p_tl.add_argument("out_json")
    p_tl.add_argument("--from", dest="src", default="ja")
    p_tl.add_argument("--to", dest="dst", default="id")

    args = parser.parse_args()

    if args.cmd == "unpack":
        files = unpack_xp3(args.xp3, args.out_dir, extensions=args.ext)
        print(f"Extracted {len(files)} files to {args.out_dir}")
    elif args.cmd == "pack":
        cnt = pack_xp3(args.in_dir, args.out_xp3, compress=not args.no_compress)
        print(f"Packed {cnt} files into {args.out_xp3}")
    elif args.cmd == "info":
        if args.file.lower().endswith(".xp3"):
            entries = list_xp3(args.file)
            print(f"XP3 files: {len(entries)}")
            for e in entries[:25]:
                print(f"  {e['name']} ({e['original_size']} B)")
        elif args.file.lower().endswith((".scn", ".psb")):
            print(json.dumps(PSBScenarioEngine.from_file(args.file).inspect(), ensure_ascii=False, indent=2))
        else:
            eng = KSScriptEngine.from_file(args.file)
            print(f"KAG items: {len(eng.items)}, format={eng.format_tag}")
    elif args.cmd == "decode":
        if args.script.lower().endswith((".scn", ".psb")):
            items = PSBScenarioEngine.from_file(args.script).dump_to_json_file(args.out_json, lang=args.lang)
            print(f"Decoded {len(items)} items -> {args.out_json}")
        else:
            eng = KSScriptEngine.from_file(args.script)
            eng.dump_to_json_file(args.out_json)
            print(f"Decoded {len(eng.items)} items -> {args.out_json}")
    elif args.cmd == "encode":
        if args.orig_script.lower().endswith((".scn", ".psb")):
            cnt = PSBScenarioEngine.from_file(args.orig_script).build_to_file(args.trans_json, args.out_script, target_lang=args.lang)
            print(f"Rebuilt PSB ({cnt} entries) -> {args.out_script}")
        else:
            KSScriptEngine.from_file(args.orig_script).build_to_file(args.trans_json, args.out_script)
            print(f"Rebuilt KAG -> {args.out_script}")
    elif args.cmd == "add-lang":
        eng = PSBScenarioEngine.from_file(args.orig_scn)
        t_items = None
        if args.trans_json:
            with open(args.trans_json, "r", encoding="utf-8") as f:
                t_items = json.load(f)
        idx = eng.add_language(args.new_lang, source_lang=args.from_lang, translations=t_items)
        eng.psb.to_file(args.out_scn)
        print(f"Added language '{args.new_lang}' at slot {idx} -> {args.out_scn}")
    elif args.cmd == "register-lang":
        mod = register_language_in_default_tjs(args.default_tjs, args.out_tjs, args.new_lang, lang_label=args.label)
        if args.src_ini and args.out_ini:
            clone_syslangtext_ini(args.src_ini, args.out_ini)
        print(f"Registered '{args.new_lang}' in {args.out_tjs} (modified={mod})")
    elif args.cmd == "translate":
        with open(args.in_json, "r", encoding="utf-8") as f:
            items = json.load(f)
        res = ContextTranslator(source_lang=args.src, target_lang=args.dst).translate_items(items)
        with open(args.out_json, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
        print(f"Translated {len(res)} items -> {args.out_json}")


if __name__ == "__main__":
    main()
