"""
Context-Aware Multi-Language Translation Engine for Visual Novels.
Ported from MCP-Ethornell-Translate with KiriKiri tag protection and batch item translation.
Supports:
- Multi-language translation (id, en, ja, es, zh, ko, ru, etc.)
- Context awareness (speaker persona, preceding dialogue history)
- Glossary & Honorifics preservation
- Automatic online translation via lightweight HTTP + bulk batching
- LLM translation prompt formatting
"""

import json
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_GLOSSARY = {
    "お兄ちゃん": "Kakak",
    "先輩": "Senpai",
    "先生": "Sensei",
    "ちゃん": "-chan",
    "さん": "-san",
    "くん": "-kun",
}

# Protect KiriKiri inline tags like [r], [l], [p], %s, \n, <I>...</I>
KRKR_TAG_RE = re.compile(r"(\[[a-zA-Z0-9_]+(?:\s+[^\]]*)?\]|<[^>]+>|\\n|%[sd])")


class ContextTranslator:
    def __init__(
        self,
        source_lang: str = "ja",
        target_lang: str = "id",
        glossary: Optional[Dict[str, str]] = None,
    ):
        self.source_lang = source_lang
        self.target_lang = target_lang
        self.glossary = DEFAULT_GLOSSARY.copy()
        if glossary:
            self.glossary.update(glossary)

    def set_glossary(self, term_map: Dict[str, str]) -> None:
        self.glossary.update(term_map)

    def _clean_for_translation(self, text: str) -> Tuple[str, str, str]:
        """Separates leading/trailing punctuation/quotes/indentation from the core text."""
        leading = ""
        trailing = ""

        if text.startswith("\u3000"):
            leading += "\u3000"
            text = text[1:]

        if text.startswith(("「", '"', "“")):
            leading += text[0]
            text = text[1:]
        if text.endswith(("」", '"', "”", "<")):
            trailing = text[-1] + trailing
            text = text[:-1]
        if text.endswith("\u3000"):
            trailing = "\u3000" + trailing
            text = text[:-1]

        return leading, text, trailing

    def _protect_tags(self, text: str) -> Tuple[str, List[str]]:
        tags: List[str] = []

        def repl(m: re.Match) -> str:
            idx = len(tags)
            tags.append(m.group(0))
            return f"__KTAG{idx}__"

        return KRKR_TAG_RE.sub(repl, text), tags

    def _restore_tags(self, text: str, tags: List[str]) -> str:
        for idx, tag in enumerate(tags):
            text = text.replace(f"__KTAG{idx}__", tag)
            text = text.replace(f"__ KTAG{idx} __", tag)
        return text

    def _apply_glossary_hints(self, text: str) -> str:
        for src, dst in self.glossary.items():
            if src in text:
                text = text.replace(src, dst)
        return text

    def translate_text_online(
        self,
        text: str,
        source: Optional[str] = None,
        target: Optional[str] = None,
    ) -> str:
        """
        Translates single string via resilient endpoints (Google Chrome endpoint & MyMemory fallback).
        Fast, robust, zero credentials required.
        """
        source = source or self.source_lang
        target = target or self.target_lang

        if not text.strip():
            return text

        leading, core_text, trailing = self._clean_for_translation(text)
        if not core_text.strip():
            return text

        protected, tags = self._protect_tags(core_text)

        # 1. Primary: Google Client5 API
        try:
            url1 = (
                f"https://clients5.google.com/translate_a/t?client=dict-chrome-ex"
                f"&sl={source}&tl={target}&q={urllib.parse.quote(protected)}"
            )
            req1 = urllib.request.Request(url1, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
            with urllib.request.urlopen(req1, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if isinstance(data, list) and len(data) > 0:
                    translated_core = data[0] if isinstance(data[0], str) else data[0][0]
                    return leading + self._restore_tags(translated_core, tags) + trailing
        except Exception:
            pass

        # 2. Fallback: MyMemory API
        try:
            url2 = (
                f"https://api.mymemory.translated.net/get?"
                f"q={urllib.parse.quote(protected)}&langpair={source}|{target}"
            )
            req2 = urllib.request.Request(url2, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req2, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                trans = data.get("responseData", {}).get("translatedText")
                if trans:
                    return leading + self._restore_tags(trans, tags) + trailing
        except Exception:
            pass

        # 3. Fallback: Google GTX API
        try:
            url3 = (
                f"https://translate.googleapis.com/translate_a/single?client=gtx"
                f"&sl={source}&tl={target}&dt=t&q={urllib.parse.quote(protected)}"
            )
            req3 = urllib.request.Request(url3, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req3, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                translated_core = "".join(part[0] for part in data[0] if part[0])
                return leading + self._restore_tags(translated_core, tags) + trailing
        except Exception:
            pass

        return text

    def translate_batch_bulk(
        self,
        texts: List[str],
        source: Optional[str] = None,
        target: Optional[str] = None,
    ) -> Dict[str, str]:
        """
        Ultra-fast bulk batch translation: groups sentences into newline-separated chunks.
        """
        source = source or self.source_lang
        target = target or self.target_lang
        result_map: Dict[str, str] = {}

        to_translate = []
        for t in texts:
            if not t.strip():
                result_map[t] = t
            else:
                to_translate.append(t)

        if not to_translate:
            return result_map

        chunks: List[List[str]] = []
        current_chunk: List[str] = []
        current_len = 0
        for item in to_translate:
            cleaned = item.replace("\r", "").replace("\n", " ")
            if len(current_chunk) >= 30 or (current_len + len(cleaned)) > 2000:
                chunks.append(current_chunk)
                current_chunk = [item]
                current_len = len(cleaned)
            else:
                current_chunk.append(item)
                current_len += len(cleaned)
        if current_chunk:
            chunks.append(current_chunk)

        def process_chunk(chunk_items: List[str]) -> Dict[str, str]:
            mapping: Dict[str, str] = {}
            cleaned_list: List[str] = []
            meta: List[Tuple[str, str, List[str]]] = []
            for it in chunk_items:
                lead, core, trail = self._clean_for_translation(it)
                cleaned_core = core.replace("\r", "").replace("\n", " ")
                prot, tags = self._protect_tags(cleaned_core)
                cleaned_list.append(prot if prot.strip() else "...")
                meta.append((lead, trail, tags))

            payload = "\n".join(cleaned_list)
            try:
                url = (
                    f"https://clients5.google.com/translate_a/t?client=dict-chrome-ex"
                    f"&sl={source}&tl={target}&q={urllib.parse.quote(payload)}"
                )
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    if isinstance(data, list) and len(data) > 0:
                        raw_trans = data[0] if isinstance(data[0], str) else data[0][0]
                        split_trans = raw_trans.split("\n")
                        if len(split_trans) == len(chunk_items):
                            for orig_it, (lead, trail, tags), trans_core in zip(chunk_items, meta, split_trans):
                                restored = self._restore_tags(trans_core.strip(), tags)
                                mapping[orig_it] = lead + restored + trail
                            return mapping
            except Exception:
                pass

            for it in chunk_items:
                mapping[it] = self.translate_text_online(it, source=source, target=target)
            return mapping

        with ThreadPoolExecutor(max_workers=8) as pool:
            for chunk_res in pool.map(process_chunk, chunks):
                result_map.update(chunk_res)

        return result_map

    def translate_items(
        self,
        items: List[Dict[str, Any]],
        target_lang: Optional[str] = None,
        source_lang: Optional[str] = None,
        skip_translated: bool = True,
    ) -> List[Dict[str, Any]]:
        """Translate a list of dialogue JSON items in bulk and return updated items."""
        target = target_lang or self.target_lang
        source = source_lang or self.source_lang

        pending_texts: List[str] = []
        for it in items:
            if skip_translated and it.get("translated"):
                continue
            orig = it.get("original", "")
            if orig and orig not in pending_texts:
                pending_texts.append(orig)

        trans_map = self.translate_batch_bulk(pending_texts, source=source, target=target) if pending_texts else {}

        out: List[Dict[str, Any]] = []
        for it in items:
            new_it = dict(it)
            if not (skip_translated and new_it.get("translated")):
                orig = new_it.get("original", "")
                if orig in trans_map:
                    new_it["translated"] = trans_map[orig]
            out.append(new_it)
        return out

    def create_llm_prompt(self, items: List[Dict[str, Any]], target_lang: Optional[str] = None) -> str:
        """
        Generates a rich, context-aware prompt for LLM models to perform professional
        visual novel translation.
        """
        target = target_lang or self.target_lang
        target_name = {
            "id": "Indonesian (Bahasa Indonesia santai, alami, sesuai karakter VN)",
            "en": "English (natural visual novel localization)",
            "es": "Spanish (Español neutro)",
            "zh": "Simplified Chinese",
            "ru": "Russian",
            "fr": "French",
            "de": "German",
            "ja": "Japanese",
        }.get(target, target)

        lines = [
            f"You are a professional Visual Novel localization specialist translating from {self.source_lang} to {target_name}.",
            "Maintain dialogue tone, personality, banter, comedic timing, and relationship intimacy.",
            "Do NOT remove or alter KiriKiri engine control tags like [r], [l], [p], <I>, </I>, \\n, %s, or quotes.",
            "",
            "Here is the dialogue sequence with surrounding conversation context:",
            "",
        ]

        for item in items:
            spk = item.get("speaker") or "Narrator"
            ctx = item.get("context", {})
            prev = ctx.get("prev_lines", [])
            lines.append(f"--- Line ID: {item.get('id')} ---")
            if prev:
                lines.append("Context [Previous lines]:")
                for p in prev:
                    lines.append(f"  {p}")
            lines.append(f"Speaker: {spk}")
            lines.append(f"Original: {item.get('original')}")
            lines.append("")

        lines.append("Please output a valid JSON array of objects with keys 'id' and 'translated':")
        lines.append("```json")
        lines.append("[")
        lines.append('  { "id": 1, "translated": "..." }')
        lines.append("]")
        lines.append("```")

        return "\n".join(lines)
