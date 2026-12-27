"""
Pure-Python KiriKiri PSB (Packed Scene Binary) v2/v3 Parser, Compiler & Multi-Language Engine.
Supports:
- Reading and writing PSB\0 (v2/v3) and MDF\0 (zlib-compressed PSB) files
- Full tree decoding/encoding (null, bool, int, float, double, string, resource, list, dict)
- Scenario (.scn) dialogue/speaker/choice extraction & injection
- Adding new languages (e.g. 'id') to multi-language KiriKiri .scn files
"""

import json
import struct
import zlib
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class PSBResource:
    """Represents a binary resource/chunk reference inside a PSB tree."""
    index: int


def _read_uint(data: bytes, pos: int, nbytes: int) -> Tuple[int, int]:
    return int.from_bytes(data[pos : pos + nbytes], "little", signed=False), pos + nbytes


def _read_sint(data: bytes, pos: int, nbytes: int) -> Tuple[int, int]:
    if nbytes == 0:
        return 0, pos
    return int.from_bytes(data[pos : pos + nbytes], "little", signed=True), pos + nbytes


def _read_int_array(data: bytes, pos: int) -> Tuple[List[int], int]:
    tag = data[pos]
    pos += 1
    if not (0x0D <= tag <= 0x10):
        raise ValueError(f"Expected int array count tag 0x0d..0x10, got 0x{tag:02x} at {pos-1}")
    count_bytes = tag - 0x0C
    count, pos = _read_uint(data, pos, count_bytes)
    if count == 0:
        # Still has element-width tag
        _elem_tag = data[pos]
        return [], pos + 1
    elem_tag = data[pos]
    pos += 1
    if not (0x0D <= elem_tag <= 0x10):
        raise ValueError(f"Expected int array elem tag 0x0d..0x10, got 0x{elem_tag:02x} at {pos-1}")
    elem_bytes = elem_tag - 0x0C
    vals = [
        int.from_bytes(data[pos + i * elem_bytes : pos + (i + 1) * elem_bytes], "little", signed=False)
        for i in range(count)
    ]
    return vals, pos + count * elem_bytes


def _min_uint_bytes(val: int) -> int:
    if val <= 0xFF:
        return 1
    if val <= 0xFFFF:
        return 2
    if val <= 0xFFFFFF:
        return 3
    return 4


def _pack_int_array(vals: List[int]) -> bytes:
    count = len(vals)
    c_bytes = _min_uint_bytes(count)
    max_v = max(vals) if vals else 0
    e_bytes = _min_uint_bytes(max_v)
    out = bytearray()
    out.append(0x0C + c_bytes)
    out.extend(count.to_bytes(c_bytes, "little"))
    out.append(0x0C + e_bytes)
    for v in vals:
        out.extend(v.to_bytes(e_bytes, "little"))
    return bytes(out)


class PSBFile:
    """Low-level PSB v2/v3 parser and serializer."""

    def __init__(self) -> None:
        self.version: int = 3
        self.is_mdf: bool = False
        self.names: List[str] = []
        self.strings: List[str] = []
        self.chunks: List[bytes] = []
        self.root: Any = None

    @classmethod
    def from_file(cls, path: str) -> "PSBFile":
        with open(path, "rb") as f:
            return cls.from_bytes(f.read())

    @classmethod
    def from_bytes(cls, raw: bytes) -> "PSBFile":
        inst = cls()
        if raw[:4] == b"mdf\x00" or raw[:4] == b"MDF\x00":
            inst.is_mdf = True
            # MDF header: 4B magic + 4B uncompressed_size + zlib stream
            raw = zlib.decompress(raw[8:])

        if raw[:4] != b"PSB\x00":
            raise ValueError(f"Invalid PSB magic: {raw[:4]!r}")

        version, encrypt = struct.unpack("<HH", raw[4:8])
        if encrypt != 0:
            raise ValueError(f"Encrypted PSB (encrypt={encrypt}) is not supported without key.")
        inst.version = version

        if version >= 3:
            (
                _off_enc,
                off_names,
                off_strs,
                off_str_data,
                off_coff,
                off_clen,
                off_cdata,
                off_entries,
                _checksum,
            ) = struct.unpack("<IIIIIIIII", raw[8:44])
        else:
            (
                _off_enc,
                off_names,
                off_strs,
                off_str_data,
                off_coff,
                off_clen,
                off_cdata,
                off_entries,
            ) = struct.unpack("<IIIIIIII", raw[8:40])

        # 1. Parse names (v2/v3 trie)
        inst.names = inst._parse_names(raw, off_names)

        # 2. Parse strings
        str_offs, _ = _read_int_array(raw, off_strs)
        inst.strings = []
        for s_off in str_offs:
            start = off_str_data + s_off
            end = raw.index(b"\x00", start)
            inst.strings.append(raw[start:end].decode("utf-8", errors="replace"))

        # 3. Parse chunks
        chunk_offs, _ = _read_int_array(raw, off_coff)
        chunk_lens, _ = _read_int_array(raw, off_clen)
        inst.chunks = [
            raw[off_cdata + co : off_cdata + co + cl]
            for co, cl in zip(chunk_offs, chunk_lens)
        ]

        # 4. Parse root object tree
        inst.root, _ = inst._read_value(raw, off_entries)
        return inst

    @staticmethod
    def _parse_names(raw: bytes, off_names: int) -> List[str]:
        # PSB name table is a double-array / compressed trie:
        # charset (int_array), names_offsets (int_array), tree_indices (int_array)
        # Actually in PSB v2/v3:
        # - array1: starts/offsets (or tree)
        # - array2: characters / jumps
        # - array3: terminal name IDs
        arr1, p = _read_int_array(raw, off_names)
        arr2, p = _read_int_array(raw, p)
        arr3, _ = _read_int_array(raw, p)
        if not arr3:
            return []

        names: List[Optional[str]] = [None] * len(arr3)
        # Reconstruct each name by walking backwards from arr3[i]
        # In PSB trie: arr1[node] is base offset; parent[child] can be recovered,
        # OR walk DFS from root (node 0).
        # Let's build children map: for node u, character c is valid if
        # child = arr1[u] + c (Wait: in PSB, arr2[child] == u is the parent check!).
        # Let's verify: arr2[idx] == parent_idx, and c = idx - arr1[parent_idx]!
        children: Dict[int, List[Tuple[int, int]]] = {}
        for idx in range(1, len(arr2)):
            parent = arr2[idx]
            if 0 <= parent < len(arr1):
                c = idx - arr1[parent]
                if 0 <= c <= 255:
                    children.setdefault(parent, []).append((c, idx))

        # Iterative DFS from node 0
        stack: List[Tuple[int, bytearray]] = [(0, bytearray())]
        while stack:
            node, buf = stack.pop()
            for c, child in children.get(node, ()):
                if c == 0:
                    name_id = arr1[child]
                    if 0 <= name_id < len(names):
                        names[name_id] = buf.decode("utf-8", errors="replace")
                else:
                    nxt = bytearray(buf)
                    nxt.append(c)
                    stack.append((child, nxt))

        return [n if n is not None else "" for n in names]

    def _read_value(self, raw: bytes, pos: int) -> Tuple[Any, int]:
        tag = raw[pos]
        pos += 1

        if tag == 0x01:
            return None, pos
        if tag == 0x02:
            return True, pos
        if tag == 0x03:
            return False, pos
        if tag == 0x04:
            return 0, pos
        if 0x05 <= tag <= 0x0C:
            nbytes = tag - 0x04
            return _read_sint(raw, pos, nbytes)
        if 0x0D <= tag <= 0x10:
            # Int array stored as value
            vals, new_pos = _read_int_array(raw, pos - 1)
            return vals, new_pos
        if 0x15 <= tag <= 0x18:
            nbytes = tag - 0x14
            idx, pos = _read_uint(raw, pos, nbytes)
            return self.strings[idx], pos
        if 0x19 <= tag <= 0x1C:
            nbytes = tag - 0x18
            idx, pos = _read_uint(raw, pos, nbytes)
            return PSBResource(idx), pos
        if tag == 0x1D:
            return 0.0, pos
        if tag == 0x1E:
            val = struct.unpack("<f", raw[pos : pos + 4])[0]
            return val, pos + 4
        if tag == 0x1F:
            val = struct.unpack("<d", raw[pos : pos + 8])[0]
            return val, pos + 8
        if tag == 0x20:
            offsets, pos = _read_int_array(raw, pos)
            base = pos
            items = []
            max_end = base
            for off in offsets:
                v, end_p = self._read_value(raw, base + off)
                items.append(v)
                if end_p > max_end:
                    max_end = end_p
            return items, max_end
        if tag == 0x21:
            name_ids, pos = _read_int_array(raw, pos)
            offsets, pos = _read_int_array(raw, pos)
            base = pos
            obj: Dict[str, Any] = {}
            max_end = base
            for nid, off in zip(name_ids, offsets):
                key = self.names[nid] if 0 <= nid < len(self.names) else f"__name_{nid}"
                v, end_p = self._read_value(raw, base + off)
                obj[key] = v
                if end_p > max_end:
                    max_end = end_p
            return obj, max_end

        raise ValueError(f"Unknown PSB value tag 0x{tag:02x} at offset {pos - 1}")

    def to_bytes(self) -> bytes:
        """Serialize the PSB tree back into a valid PSB v3 binary."""
        # 1. Collect all unique dict keys (names) and unique strings
        name_set = set()
        str_set = set()

        def collect(node: Any) -> None:
            if isinstance(node, str):
                str_set.add(node)
            elif isinstance(node, list):
                for item in node:
                    collect(item)
            elif isinstance(node, dict):
                for k, v in node.items():
                    name_set.add(k)
                    collect(v)

        collect(self.root)
        sorted_names = sorted(name_set)
        name_to_id = {n: i for i, n in enumerate(sorted_names)}

        sorted_strs = sorted(str_set)
        str_to_id = {s: i for i, s in enumerate(sorted_strs)}

        # 2. Build name trie
        names_blob = self._build_name_trie(sorted_names)

        # 3. Build string table
        str_data = bytearray()
        str_offs: List[int] = []
        for s in sorted_strs:
            str_offs.append(len(str_data))
            str_data.extend(s.encode("utf-8") + b"\x00")
        str_offs_blob = _pack_int_array(str_offs)

        # 4. Build chunks table
        chunk_data = bytearray()
        chunk_offs: List[int] = []
        chunk_lens: List[int] = []
        for ch in self.chunks:
            chunk_offs.append(len(chunk_data))
            chunk_lens.append(len(ch))
            chunk_data.extend(ch)
        chunk_offs_blob = _pack_int_array(chunk_offs)
        chunk_lens_blob = _pack_int_array(chunk_lens)

        # 5. Serialize object tree
        entries_blob = self._write_value(self.root, name_to_id, str_to_id)

        # 6. Assemble PSB v3 binary
        header_size = 44
        off_enc = header_size
        off_names = header_size
        off_entries = off_names + len(names_blob)
        off_strs = off_entries + len(entries_blob)
        off_str_data = off_strs + len(str_offs_blob)
        off_coff = off_str_data + len(str_data)
        off_clen = off_coff + len(chunk_offs_blob)
        off_cdata = off_clen + len(chunk_lens_blob)

        body = (
            names_blob
            + entries_blob
            + str_offs_blob
            + bytes(str_data)
            + chunk_offs_blob
            + chunk_lens_blob
            + bytes(chunk_data)
        )
        checksum = zlib.adler32(body) & 0xFFFFFFFF
        header = struct.pack(
            "<4sHHIIIIIIIII",
            b"PSB\x00",
            3,
            0,
            off_enc,
            off_names,
            off_strs,
            off_str_data,
            off_coff,
            off_clen,
            off_cdata,
            off_entries,
            checksum,
        )
        psb_bytes = header + body
        if self.is_mdf:
            comp = zlib.compress(psb_bytes, level=6)
            return b"mdf\x00" + struct.pack("<I", len(psb_bytes)) + comp
        return psb_bytes

    def to_file(self, path: str) -> None:
        with open(path, "wb") as f:
            f.write(self.to_bytes())

    @staticmethod
    def _build_name_trie(sorted_names: List[str]) -> bytes:
        if not sorted_names:
            return _pack_int_array([0]) + _pack_int_array([0]) + _pack_int_array([])

        # Build a standard byte-trie first
        # Each node: dict of byte -> child_node_id, and optional terminal name_id
        trie_edges: List[Dict[int, int]] = [{}]
        for name_id, name in enumerate(sorted_names):
            cur = 0
            for b in name.encode("utf-8"):
                if b not in trie_edges[cur]:
                    trie_edges[cur][b] = len(trie_edges)
                    trie_edges.append({})
                cur = trie_edges[cur][b]
            # Terminal edge with byte 0 -> special leaf storing name_id
            leaf_id = len(trie_edges)
            trie_edges.append({"__term__": name_id})  # type: ignore
            trie_edges[cur][0] = leaf_id

        # Pack into double-array (arr1=base/val, arr2=parent, arr3[name_id]=terminal da_idx)
        arr1: List[int] = [0]
        arr2: List[int] = [0]
        arr3: List[int] = [0] * len(sorted_names)
        used = {0}

        def place_node(trie_node: int, da_idx: int) -> None:
            edges = trie_edges[trie_node]
            if "__term__" in edges:
                name_id = edges["__term__"]  # type: ignore
                arr1[da_idx] = name_id
                arr3[name_id] = da_idx
                return
            chars = sorted(edges.keys())
            if not chars:
                return
            # Find smallest base >= 1 such that base + c is unused for all c in chars
            base = 1
            while any((base + c) in used for c in chars):
                base += 1
            arr1[da_idx] = base
            max_idx = base + chars[-1]
            while len(arr1) <= max_idx:
                arr1.append(0)
                arr2.append(0)
            for c in chars:
                child_da = base + c
                used.add(child_da)
                arr2[child_da] = da_idx
            for c in chars:
                place_node(edges[c], base + c)

        place_node(0, 0)
        return _pack_int_array(arr1) + _pack_int_array(arr2) + _pack_int_array(arr3)

    def _write_value(self, val: Any, name_to_id: Dict[str, int], str_to_id: Dict[str, int]) -> bytes:
        if val is None:
            return b"\x01"
        if val is True:
            return b"\x02"
        if val is False:
            return b"\x03"
        if isinstance(val, int):
            if val == 0:
                return b"\x04"
            for nbytes in range(1, 9):
                min_v = -(1 << (nbytes * 8 - 1))
                max_v = (1 << (nbytes * 8 - 1)) - 1
                if min_v <= val <= max_v:
                    return bytes([0x04 + nbytes]) + val.to_bytes(nbytes, "little", signed=True)
            raise ValueError(f"Integer out of 64-bit signed range: {val}")
        if isinstance(val, float):
            if val == 0.0:
                return b"\x1d"
            return b"\x1f" + struct.pack("<d", val)
        if isinstance(val, str):
            sid = str_to_id[val]
            nbytes = _min_uint_bytes(sid)
            return bytes([0x14 + nbytes]) + sid.to_bytes(nbytes, "little")
        if isinstance(val, PSBResource):
            nbytes = _min_uint_bytes(val.index)
            return bytes([0x18 + nbytes]) + val.index.to_bytes(nbytes, "little")
        if isinstance(val, list):
            parts = [self._write_value(item, name_to_id, str_to_id) for item in val]
            offsets: List[int] = []
            body = bytearray()
            for p in parts:
                offsets.append(len(body))
                body.extend(p)
            return b"\x20" + _pack_int_array(offsets) + bytes(body)
        if isinstance(val, dict):
            sorted_keys = sorted(val.keys(), key=lambda k: name_to_id[k])
            name_ids = [name_to_id[k] for k in sorted_keys]
            offsets = []
            body = bytearray()
            for k in sorted_keys:
                offsets.append(len(body))
                body.extend(self._write_value(val[k], name_to_id, str_to_id))
            return b"\x21" + _pack_int_array(name_ids) + _pack_int_array(offsets) + bytes(body)

        raise TypeError(f"Unsupported PSB value type: {type(val)}")


class PSBScenarioEngine:
    """
    High-level KiriKiri .scn (PSB) Scenario Extractor, Compiler & Multi-Language Adder.
    Supports both single-language and multi-language KAGEX/E-mote/KiriKiri .scn files.
    """

    def __init__(self, psb: PSBFile):
        self.psb = psb

    @classmethod
    def from_file(cls, path: str) -> "PSBScenarioEngine":
        return cls(PSBFile.from_file(path))

    def get_languages(self) -> List[str]:
        """Return list of language codes if multi-language metadata exists."""
        root = self.psb.root
        if isinstance(root, dict):
            langs = root.get("languages")
            if isinstance(langs, list) and all(isinstance(x, str) for x in langs):
                return list(langs)
        return []

    @staticmethod
    def _get_lang_slots(entry: Any) -> Optional[List[Any]]:
        if not isinstance(entry, list):
            return None
        # KAGEX / NEKOPARA format: [speaker_base, [[spk, text, len], ...], voices, ...]
        if len(entry) >= 2 and isinstance(entry[1], list):
            return entry[1]
        # Variant format: [speaker_base, disp_speaker, [[spk, text], ...], ...]
        if len(entry) >= 3 and isinstance(entry[2], list):
            return entry[2]
        return None

    def _detect_lang_count(self) -> int:
        langs = self.get_languages()
        if langs:
            return len(langs)
        root = self.psb.root
        if not isinstance(root, dict):
            return 0
        for scene in root.get("scenes", []):
            if not isinstance(scene, dict):
                continue
            for entry in scene.get("texts", []):
                slots = self._get_lang_slots(entry)
                if slots is not None:
                    return len(slots)
        return 0

    def _resolve_lang_index(self, lang: Optional[str]) -> int:
        langs = self.get_languages()
        if lang is None:
            return 0
        if isinstance(lang, int):
            return lang
        if langs and lang in langs:
            return langs.index(lang)
        # Fallback common order
        try:
            return int(lang)
        except ValueError:
            return 0

    def inspect(self) -> Dict[str, Any]:
        root = self.psb.root if isinstance(self.psb.root, dict) else {}
        scenes = root.get("scenes", [])
        langs = self.get_languages()
        lang_count = self._detect_lang_count()
        items = self.extract_dialogues(include_context=False)
        speakers = sorted({it["speaker"] for it in items if it.get("speaker")})
        return {
            "psb_version": self.psb.version,
            "is_mdf": self.psb.is_mdf,
            "languages": langs if langs else [f"slot_{i}" for i in range(lang_count)],
            "scene_count": len(scenes) if isinstance(scenes, list) else 0,
            "dialogue_count": len(items),
            "speakers": speakers,
            "string_count": len(self.psb.strings),
        }

    def extract_dialogues(
        self,
        lang: Optional[str] = None,
        include_context: bool = True,
    ) -> List[Dict[str, Any]]:
        """Extract dialogues and choices from PSB scenes into editable JSON items."""
        root = self.psb.root
        if not isinstance(root, dict):
            return []

        lang_idx = self._resolve_lang_index(lang)
        items: List[Dict[str, Any]] = []
        item_id = 1

        scenes = root.get("scenes", [])
        if not isinstance(scenes, list):
            return items

        for s_idx, scene in enumerate(scenes):
            if not isinstance(scene, dict):
                continue

            # 1. Dialogues in scene["texts"]
            texts = scene.get("texts", [])
            if isinstance(texts, list):
                for t_idx, entry in enumerate(texts):
                    lang_slots = self._get_lang_slots(entry)
                    if not lang_slots:
                        continue
                    speaker = entry[0] if isinstance(entry[0], str) and entry[0] else None
                    disp_speaker = entry[1] if len(entry) >= 2 and isinstance(entry[1], str) and entry[1] else speaker

                    slot = lang_slots[lang_idx] if lang_idx < len(lang_slots) else lang_slots[0]
                    # Slot can be [speaker_loc, text, ...] or a plain string
                    orig_text = ""
                    loc_speaker = disp_speaker
                    if isinstance(slot, list):
                        if len(slot) >= 2 and isinstance(slot[1], str):
                            orig_text = slot[1]
                            if isinstance(slot[0], str) and slot[0]:
                                loc_speaker = slot[0]
                        elif len(slot) >= 1 and isinstance(slot[0], str):
                            orig_text = slot[0]
                    elif isinstance(slot, str):
                        orig_text = slot

                    if orig_text:
                        items.append({
                            "id": item_id,
                            "type": "dialogue",
                            "scene_index": s_idx,
                            "text_index": t_idx,
                            "lang_index": lang_idx,
                            "speaker": loc_speaker,
                            "original": orig_text,
                            "translated": "",
                        })
                        item_id += 1

            # 2. Choices in scene["selects"]
            selects = scene.get("selects", [])
            if isinstance(selects, list):
                for c_idx, sel in enumerate(selects):
                    if not isinstance(sel, dict):
                        continue
                    sel_text = sel.get("text")
                    # Multi-language choice text can be a list per language or a string
                    orig_choice = ""
                    if isinstance(sel_text, list) and sel_text:
                        orig_choice = sel_text[lang_idx] if lang_idx < len(sel_text) else sel_text[0]
                    elif isinstance(sel_text, str):
                        orig_choice = sel_text
                    if isinstance(orig_choice, str) and orig_choice:
                        items.append({
                            "id": item_id,
                            "type": "choice",
                            "scene_index": s_idx,
                            "select_index": c_idx,
                            "lang_index": lang_idx,
                            "speaker": None,
                            "original": orig_choice,
                            "translated": "",
                        })
                        item_id += 1

        if include_context:
            for idx, item in enumerate(items):
                prev = []
                for p in items[max(0, idx - 3) : idx]:
                    spk = f"{p['speaker']}: " if p.get("speaker") else ""
                    prev.append(f"{spk}{p['original']}")
                item["context"] = {"prev_lines": prev}

        return items

    def dump_to_json_file(
        self,
        output_json_path: str,
        lang: Optional[str] = None,
        include_context: bool = True,
    ) -> List[Dict[str, Any]]:
        items = self.extract_dialogues(lang=lang, include_context=include_context)
        with open(output_json_path, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=2)
        return items

    def apply_translations(
        self,
        items: List[Dict[str, Any]],
        target_lang: Optional[str] = None,
    ) -> int:
        """Apply translated strings from JSON items into the PSB tree."""
        root = self.psb.root
        if not isinstance(root, dict):
            return 0

        scenes = root.get("scenes", [])
        default_idx = self._resolve_lang_index(target_lang) if target_lang is not None else None
        applied = 0

        for it in items:
            trans = it.get("translated")
            if not trans:
                continue
            s_idx = it.get("scene_index")
            if s_idx is None or not (0 <= s_idx < len(scenes)):
                continue
            scene = scenes[s_idx]
            l_idx = default_idx if default_idx is not None else it.get("lang_index", 0)

            if it.get("type") == "choice":
                c_idx = it.get("select_index")
                selects = scene.get("selects", [])
                if c_idx is not None and 0 <= c_idx < len(selects):
                    sel = selects[c_idx]
                    if isinstance(sel.get("text"), list) and l_idx < len(sel["text"]):
                        sel["text"][l_idx] = trans
                        applied += 1
                    elif isinstance(sel.get("text"), str):
                        sel["text"] = trans
                        applied += 1
            else:
                t_idx = it.get("text_index")
                texts = scene.get("texts", [])
                if t_idx is not None and 0 <= t_idx < len(texts):
                    entry = texts[t_idx]
                    lang_slots = self._get_lang_slots(entry)
                    if lang_slots is not None and l_idx < len(lang_slots):
                        slot = lang_slots[l_idx]
                        if isinstance(slot, list) and len(slot) >= 2:
                            slot[1] = trans
                            if len(slot) >= 3 and isinstance(slot[2], int):
                                slot[2] = len(trans)
                            applied += 1
                        elif isinstance(slot, list) and len(slot) == 1:
                            slot[0] = trans
                            applied += 1
                        elif isinstance(slot, str):
                            lang_slots[l_idx] = trans
                            applied += 1

        return applied

    def add_language(
        self,
        new_lang_code: str,
        source_lang: Optional[str] = None,
        translations: Optional[List[Dict[str, Any]]] = None,
    ) -> int:
        """
        Add a new language slot (e.g. 'id') to a multi-language KiriKiri .scn PSB file.
        Clones the source_lang slot across all scenes (texts & selects), registers new_lang_code
        in root['languages'] if present, and optionally applies translated items into the new slot.
        Returns the new language slot index.
        """
        root = self.psb.root
        if not isinstance(root, dict):
            raise ValueError("PSB root is not a dictionary.")

        src_idx = self._resolve_lang_index(source_lang)
        langs = root.get("languages")
        if isinstance(langs, list):
            if new_lang_code in langs:
                new_idx = langs.index(new_lang_code)
            else:
                langs.append(new_lang_code)
                new_idx = len(langs) - 1
        else:
            new_idx = self._detect_lang_count()

        import copy
        for scene in root.get("scenes", []):
            if not isinstance(scene, dict):
                continue
            for entry in scene.get("texts", []):
                slots = self._get_lang_slots(entry)
                if slots is not None:
                    while len(slots) <= new_idx:
                        clone_src = slots[src_idx] if src_idx < len(slots) else (slots[0] if slots else "")
                        slots.append(copy.deepcopy(clone_src))
            for sel in scene.get("selects", []):
                if isinstance(sel, dict) and isinstance(sel.get("text"), list):
                    st = sel["text"]
                    while len(st) <= new_idx:
                        clone_src = st[src_idx] if src_idx < len(st) else (st[0] if st else "")
                        st.append(copy.deepcopy(clone_src))

        if translations:
            self.apply_translations(translations, target_lang=str(new_idx))

        return new_idx

    def build_to_file(
        self,
        translation_json_path: str,
        output_scn_path: str,
        target_lang: Optional[str] = None,
    ) -> int:
        with open(translation_json_path, "r", encoding="utf-8") as f:
            items = json.load(f)
        count = self.apply_translations(items, target_lang=target_lang)
        self.psb.to_file(output_scn_path)
        return count
