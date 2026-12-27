"""
KiriKiri KAG Script (.ks) & TJS (.tjs) Dialogue Extractor / Rebuilder.
Handles standard KAG dialogue lines, 【Speaker】 markers, [name]/[nm] tags,
and [link]/[seladd] choices while preserving KAG control tags.
"""

import json
import re
from typing import Any, Dict, List, Optional

from .tjs_crypt import detect_and_decode, encode_with_format

# Match KAG inline tags like [r], [l], [p], [cm], [ruby text="..."], etc.
KAG_TAG_RE = re.compile(r"\[[^\]]+\]")
SPEAKER_BRACKET_RE = re.compile(r"^【([^】]+)】(.*)$")
NAME_TAG_RE = re.compile(r'\[(?:name|nm|speaker)\s+(?:text|name|t)="([^"]*)"\]', re.IGNORECASE)
LINK_TEXT_RE = re.compile(r'(\[(?:link|seladd)\b[^\]]*\])(.*?)(\[endlink\])', re.IGNORECASE)


class KSScriptEngine:
    """Disassembles and rebuilds KiriKiri .ks KAG scripts."""

    def __init__(self, text: str, format_tag: str = "utf-16-le"):
        self.raw_text = text
        self.format_tag = format_tag
        self.lines = text.splitlines(keepends=True)
        self.items: List[Dict[str, Any]] = []
        self._parse()

    @classmethod
    def from_file(cls, path: str) -> "KSScriptEngine":
        with open(path, "rb") as f:
            raw = f.read()
        text, fmt = detect_and_decode(raw)
        return cls(text, fmt)

    def _parse(self) -> None:
        self.items = []
        current_speaker: Optional[str] = None
        item_id = 1
        in_iscript = False

        for line_idx, raw_line in enumerate(self.lines):
            stripped = raw_line.strip()
            if not stripped:
                continue

            if stripped.startswith("@iscript") or stripped.startswith("[iscript]"):
                in_iscript = True
                continue
            if stripped.startswith("@endscript") or stripped.startswith("[endscript]"):
                in_iscript = False
                continue
            if in_iscript:
                continue

            # Comments or labels
            if stripped.startswith(";") or stripped.startswith("*"):
                continue

            # Check for speaker tag on command line
            name_m = NAME_TAG_RE.search(stripped)
            if name_m:
                current_speaker = name_m.group(1)

            # Check for [link ...]Choice[endlink]
            link_m = LINK_TEXT_RE.search(stripped)
            if link_m and link_m.group(2).strip():
                self.items.append({
                    "id": item_id,
                    "type": "choice",
                    "line_index": line_idx,
                    "speaker": None,
                    "original": link_m.group(2).strip(),
                    "translated": "",
                })
                item_id += 1
                continue

            # Skip pure command lines (@cmd or lines that are only [tags])
            if stripped.startswith("@"):
                continue
            no_tags = KAG_TAG_RE.sub("", stripped).strip()
            if not no_tags:
                continue

            # Handle 【Speaker】Dialogue format
            spk_m = SPEAKER_BRACKET_RE.match(stripped)
            if spk_m:
                current_speaker = spk_m.group(1).strip()
                rest = spk_m.group(2).strip()
                if rest and KAG_TAG_RE.sub("", rest).strip():
                    self.items.append({
                        "id": item_id,
                        "type": "dialogue",
                        "line_index": line_idx,
                        "speaker": current_speaker,
                        "original": rest,
                        "translated": "",
                        "has_speaker_prefix": True,
                    })
                    item_id += 1
                continue

            self.items.append({
                "id": item_id,
                "type": "dialogue",
                "line_index": line_idx,
                "speaker": current_speaker,
                "original": stripped,
                "translated": "",
                "has_speaker_prefix": False,
            })
            item_id += 1

    def to_json_items(self, include_context: bool = True) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for idx, item in enumerate(self.items):
            entry = dict(item)
            if include_context:
                prev = []
                for p in self.items[max(0, idx - 3) : idx]:
                    spk = f"{p['speaker']}: " if p.get("speaker") else ""
                    prev.append(f"{spk}{p['original']}")
                entry["context"] = {"prev_lines": prev}
            out.append(entry)
        return out

    def dump_to_json_file(self, output_json_path: str, include_context: bool = True) -> None:
        with open(output_json_path, "w", encoding="utf-8") as f:
            json.dump(self.to_json_items(include_context=include_context), f, ensure_ascii=False, indent=2)

    def build_bytes(self, items: List[Dict[str, Any]]) -> bytes:
        by_line: Dict[int, Dict[str, Any]] = {
            it["line_index"]: it for it in items if "line_index" in it and it.get("translated")
        }
        new_lines = list(self.lines)
        for line_idx, it in by_line.items():
            if not (0 <= line_idx < len(new_lines)):
                continue
            orig_line = new_lines[line_idx]
            eol = "\r\n" if orig_line.endswith("\r\n") else ("\n" if orig_line.endswith("\n") else "")
            trans = it["translated"]

            if it.get("type") == "choice":
                new_lines[line_idx] = LINK_TEXT_RE.sub(rf"\1{trans}\3", orig_line.rstrip("\r\n")) + eol
            elif it.get("has_speaker_prefix") and it.get("speaker"):
                new_lines[line_idx] = f"【{it['speaker']}】{trans}{eol}"
            else:
                new_lines[line_idx] = f"{trans}{eol}"

        return encode_with_format("".join(new_lines), self.format_tag)

    def build_to_file(self, translation_json_path: str, output_ks_path: str) -> None:
        with open(translation_json_path, "r", encoding="utf-8") as f:
            items = json.load(f)
        data = self.build_bytes(items)
        with open(output_ks_path, "wb") as f:
            f.write(data)
