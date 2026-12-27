import json
import os
import sys
import tempfile
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from kirikiri_core.ks_engine import KSScriptEngine
from kirikiri_core.multilang import register_language_in_default_tjs
from kirikiri_core.psb_engine import PSBFile, PSBScenarioEngine
from kirikiri_core.tjs_crypt import detect_and_decode, encode_with_format
from kirikiri_core.translator import ContextTranslator
from kirikiri_core.xp3 import list_xp3, pack_xp3, unpack_xp3
from server import TOOLS, handle_call_tool


class TestXP3(unittest.TestCase):
    def test_pack_unpack_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "src")
            out = os.path.join(tmp, "out")
            xp3_path = os.path.join(tmp, "patch.xp3")
            os.makedirs(os.path.join(src, "scenario"), exist_ok=True)
            with open(os.path.join(src, "scenario", "test.ks"), "wb") as f:
                f.write("【ショコラ】こんにちは！[r]".encode("utf-8"))

            count = pack_xp3(src, xp3_path)
            self.assertEqual(count, 1)

            entries = list_xp3(xp3_path)
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]["name"], "scenario/test.ks")

            extracted = unpack_xp3(xp3_path, out)
            self.assertEqual(extracted, ["scenario/test.ks"])
            with open(os.path.join(out, "scenario", "test.ks"), "rb") as f:
                self.assertEqual(f.read().decode("utf-8"), "【ショコラ】こんにちは！[r]")


class TestTJSCrypt(unittest.TestCase):
    def test_mode1_roundtrip(self):
        sample = '// KiriKiri Config\r\n.ENV_GameName = "NEKOPARA";\r\n'
        enc = encode_with_format(sample, "tjs_mode1")
        self.assertTrue(enc.startswith(b"\xfe\xfe\x01\xff\xfe"))
        dec, fmt = detect_and_decode(enc)
        self.assertEqual(fmt, "tjs_mode1")
        self.assertEqual(dec, sample)


class TestKSEngine(unittest.TestCase):
    def test_ks_decode_and_encode(self):
        ks_src = (
            "; comment\r\n"
            "*start|Start\r\n"
            "【ショコラ】おはよう、ご主人様！[l][r]\r\n"
            "[link target=*a]はい[endlink]\r\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            ks_path = os.path.join(tmp, "test.ks")
            json_path = os.path.join(tmp, "test.json")
            out_ks = os.path.join(tmp, "out.ks")
            with open(ks_path, "wb") as f:
                f.write(encode_with_format(ks_src, "utf-16-le"))

            eng = KSScriptEngine.from_file(ks_path)
            self.assertEqual(len(eng.items), 2)
            self.assertEqual(eng.items[0]["speaker"], "ショコラ")
            self.assertEqual(eng.items[1]["type"], "choice")

            items = eng.to_json_items()
            items[0]["translated"] = "Selamat pagi, Tuan![l][r]"
            items[1]["translated"] = "Ya"
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(items, f, ensure_ascii=False)

            eng.build_to_file(json_path, out_ks)
            rebuilt = KSScriptEngine.from_file(out_ks)
            self.assertEqual(rebuilt.items[0]["original"], "Selamat pagi, Tuan![l][r]")
            self.assertEqual(rebuilt.items[1]["original"], "Ya")


class TestPSBAndAddLanguage(unittest.TestCase):
    def test_psb_roundtrip_and_add_language(self):
        psb = PSBFile()
        psb.root = {
            "languages": ["ja", "en"],
            "scenes": [
                {
                    "texts": [
                        [
                            "ショコラ",
                            "Chocola",
                            [
                                ["ショコラ", "おはようございます！"],
                                ["Chocola", "Good morning!"],
                            ],
                        ]
                    ],
                    "selects": [
                        {"text": ["はい", "Yes"], "target": "*yes"}
                    ],
                }
            ],
        }
        raw = psb.to_bytes()
        parsed = PSBFile.from_bytes(raw)
        eng = PSBScenarioEngine(parsed)
        self.assertEqual(eng.get_languages(), ["ja", "en"])

        items = eng.extract_dialogues(lang="en")
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["original"], "Good morning!")
        self.assertEqual(items[1]["original"], "Yes")

        items[0]["translated"] = "Selamat pagi!"
        items[1]["translated"] = "Ya"
        new_idx = eng.add_language("id", source_lang="en", translations=items)
        self.assertEqual(new_idx, 2)

        repacked = PSBFile.from_bytes(eng.psb.to_bytes())
        eng2 = PSBScenarioEngine(repacked)
        self.assertEqual(eng2.get_languages(), ["ja", "en", "id"])
        id_items = eng2.extract_dialogues(lang="id")
        self.assertEqual(id_items[0]["original"], "Selamat pagi!")
        self.assertEqual(id_items[1]["original"], "Ya")

    def test_register_language_in_default_tjs(self):
        sample_tjs = (
            '\t.multiLangLanguageTags = [ "jp", "en", "tw"];\n'
            '\t.multiLangTagAliasMap = [\n\t\t"english" => "en",\n\t\t];\n'
            '\t.multiLangMenuMap = %[\n\ten:"&English",\n\t\t];\n'
            '\t.multiLangSingleLineSpaceScaleMap = %[ en: 12/lsp ];\n'
            '\t.PlayLangAchievement = [\n\t\t/*jp*/"日本語でプレイ",\n\t\t/*en*/"英語でプレイ" ];\n'
        )
        with tempfile.TemporaryDirectory() as tmp:
            in_tjs = os.path.join(tmp, "default.tjs")
            out_tjs = os.path.join(tmp, "out_default.tjs")
            with open(in_tjs, "wb") as f:
                f.write(encode_with_format(sample_tjs, "tjs_mode1"))
            mod = register_language_in_default_tjs(in_tjs, out_tjs, "id", "&Indonesian")
            self.assertTrue(mod)
            dec, _ = detect_and_decode(open(out_tjs, "rb").read())
            self.assertIn('"id"', dec)
            self.assertIn('id:"&Indonesian"', dec)
            self.assertIn('"indonesian" => "id"', dec)
            self.assertIn('id: 12/lsp', dec)


class TestTranslator(unittest.TestCase):
    def test_tag_protection_and_prompt(self):
        t = ContextTranslator(source_lang="ja", target_lang="id")
        prot, tags = t._protect_tags("Hello [r] world <I>test</I>")
        self.assertIn("__KTAG0__", prot)
        self.assertEqual(t._restore_tags(prot, tags), "Hello [r] world <I>test</I>")

        prompt = t.create_llm_prompt([
            {"id": 1, "speaker": "Chocola", "original": "おはよう！", "context": {"prev_lines": []}}
        ])
        self.assertIn("Chocola", prompt)
        self.assertIn("おはよう！", prompt)


class TestMCPServer(unittest.TestCase):
    def test_tools_and_annotations(self):
        names = {t["name"] for t in TOOLS}
        self.assertEqual(
            names,
            {
                "krkr_unpack_xp3",
                "krkr_pack_xp3",
                "krkr_get_info",
                "krkr_decode_script",
                "krkr_encode_script",
                "krkr_add_language",
                "krkr_register_game_language",
                "krkr_translate",
                "krkr_generate_llm_prompt",
            },
        )
        for tool in TOOLS:
            ann = tool["annotations"]
            for key in ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint"):
                self.assertIn(key, ann)
                self.assertIsInstance(ann[key], bool)

    def test_unknown_tool_error(self):
        res = handle_call_tool("unknown", {})
        self.assertTrue(res.get("isError"))


if __name__ == "__main__":
    unittest.main()
