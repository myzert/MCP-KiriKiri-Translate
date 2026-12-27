"""
Pure-Python KiriKiri2 / KiriKiriZ XP3 Archive Unpacker & Packer.
Supports XP3 v1 and v2 index headers, zlib-compressed segments,
adlr/segm/info chunks, and partial/patch XP3 generation.
"""

import os
import struct
import zlib
from typing import Dict, List, Optional, Tuple

XP3_MAGIC = b"XP3\r\n \n\x1a\x8bg\x01"


def _read_index_bytes(f) -> bytes:
    f.seek(0)
    magic = f.read(11)
    if magic != XP3_MAGIC:
        raise ValueError(f"Invalid XP3 magic header: {magic!r}")

    idx_off = struct.unpack("<Q", f.read(8))[0]
    # XP3 v2 has 0x17 at offset 11, followed by minor_version(4), flag(1), index_size(8), index_offset(8)
    if idx_off == 0x17:
        _minor = struct.unpack("<I", f.read(4))[0]
        _flag = f.read(1)[0]
        _idx_size = struct.unpack("<Q", f.read(8))[0]
        idx_off = struct.unpack("<Q", f.read(8))[0]

    f.seek(idx_off)
    compressed = f.read(1)[0]
    comp_size = struct.unpack("<Q", f.read(8))[0]
    if compressed:
        _uncomp_size = struct.unpack("<Q", f.read(8))[0]
        return zlib.decompress(f.read(comp_size))
    return f.read(comp_size)


def list_xp3(xp3_path: str) -> List[Dict]:
    """List all file entries in an XP3 archive."""
    entries: List[Dict] = []
    with open(xp3_path, "rb") as f:
        raw = _read_index_bytes(f)

    pos = 0
    raw_len = len(raw)
    while pos + 12 <= raw_len:
        chunk_name = raw[pos : pos + 4]
        chunk_size = struct.unpack("<Q", raw[pos + 4 : pos + 12])[0]
        chunk_data = raw[pos + 12 : pos + 12 + chunk_size]
        pos += 12 + chunk_size

        if chunk_name != b"File":
            continue

        fpos = 0
        fname = ""
        orig_size = 0
        arch_size = 0
        adlr = 0
        segments: List[Tuple[int, int, int, int]] = []

        while fpos + 12 <= len(chunk_data):
            sub_name = chunk_data[fpos : fpos + 4]
            sub_size = struct.unpack("<Q", chunk_data[fpos + 4 : fpos + 12])[0]
            sub_data = chunk_data[fpos + 12 : fpos + 12 + sub_size]
            fpos += 12 + sub_size

            if sub_name == b"info" and len(sub_data) >= 22:
                _flags, orig_size, arch_size, name_len = struct.unpack("<IQQH", sub_data[:22])
                fname = sub_data[22 : 22 + name_len * 2].decode("utf-16-le", errors="replace")
            elif sub_name == b"segm":
                for i in range(0, len(sub_data) - 27, 28):
                    segments.append(struct.unpack("<IQQQ", sub_data[i : i + 28]))
            elif sub_name == b"adlr" and len(sub_data) >= 4:
                adlr = struct.unpack("<I", sub_data[:4])[0]

        if fname:
            entries.append({
                "name": fname,
                "original_size": orig_size,
                "archive_size": arch_size,
                "adlr": adlr,
                "segments": segments,
            })

    return entries


def _safe_rel_path(output_dir: str, rel_name: str) -> Optional[str]:
    # Skip KiriKiri's dummy copyright warning file whose filename exceeds 255 bytes
    if rel_name.startswith("$$$") or len(os.path.basename(rel_name).encode("utf-8")) > 240:
        return None
    norm = rel_name.replace("\\", "/").lstrip("/")
    target = os.path.normpath(os.path.join(output_dir, norm))
    base = os.path.abspath(output_dir)
    if not os.path.abspath(target).startswith(base + os.sep) and os.path.abspath(target) != base:
        return None
    return target


def unpack_xp3(
    xp3_path: str,
    output_dir: str,
    target_file: Optional[str] = None,
    extensions: Optional[List[str]] = None,
) -> List[str]:
    """
    Unpack files from an XP3 archive into output_dir.
    Optionally filter by exact target_file or list of extensions (e.g. ['.scn', '.ks']).
    """
    os.makedirs(output_dir, exist_ok=True)
    entries = list_xp3(xp3_path)
    ext_set = {e.lower() if e.startswith(".") else f".{e.lower()}" for e in extensions} if extensions else None
    extracted: List[str] = []

    with open(xp3_path, "rb") as f:
        for entry in entries:
            name = entry["name"]
            if target_file and name != target_file and name.replace("\\", "/") != target_file.replace("\\", "/"):
                continue
            if ext_set and os.path.splitext(name)[1].lower() not in ext_set:
                continue

            out_path = _safe_rel_path(output_dir, name)
            if out_path is None:
                continue

            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            buf = bytearray()
            for sflags, soff, _sorig, sarch in entry["segments"]:
                f.seek(soff)
                chunk = f.read(sarch)
                if sflags & 7:
                    chunk = zlib.decompress(chunk)
                buf.extend(chunk)

            with open(out_path, "wb") as out_f:
                out_f.write(buf)
            extracted.append(name)

    return extracted


def pack_xp3(input_dir: str, output_xp3_path: str, compress: bool = True) -> int:
    """
    Pack all files in input_dir into a valid KiriKiri XP3 v2 archive.
    Ideal for creating full archives or lightweight patch.xp3 / patch2.xp3 overlays.
    """
    file_list: List[Tuple[str, str]] = []
    base_dir = os.path.abspath(input_dir)
    for root, _dirs, files in os.walk(base_dir):
        for fn in sorted(files):
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, base_dir).replace(os.sep, "/")
            file_list.append((rel, full))

    out_dir = os.path.dirname(os.path.abspath(output_xp3_path))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    index_buf = bytearray()
    with open(output_xp3_path, "wb") as out:
        # Write XP3 v2 header (33 bytes):
        # 11B magic + 8B (0x17) + 4B minor(1) + 1B flag(0x80) + 8B index_size(0) + 8B index_offset
        out.write(XP3_MAGIC)
        out.write(struct.pack("<QIBQ", 0x17, 1, 0x80, 0))
        index_offset_pos = out.tell()
        out.write(struct.pack("<Q", 0))  # placeholder for index_offset

        for rel_name, full_path in file_list:
            with open(full_path, "rb") as rf:
                raw_data = rf.read()

            orig_size = len(raw_data)
            adlr = zlib.adler32(raw_data) & 0xFFFFFFFF
            if compress and orig_size > 0:
                comp_data = zlib.compress(raw_data, level=6)
                if len(comp_data) < orig_size:
                    seg_flags = 1
                    write_data = comp_data
                else:
                    seg_flags = 0
                    write_data = raw_data
            else:
                seg_flags = 0
                write_data = raw_data

            arch_size = len(write_data)
            data_offset = out.tell()
            out.write(write_data)

            # Build File sub-chunks: info, segm, adlr
            name_u16 = rel_name.encode("utf-16-le")
            info_chunk = struct.pack("<IQQH", 0, orig_size, arch_size, len(rel_name)) + name_u16
            segm_chunk = struct.pack("<IQQQ", seg_flags, data_offset, orig_size, arch_size)
            adlr_chunk = struct.pack("<I", adlr)

            file_body = (
                b"info" + struct.pack("<Q", len(info_chunk)) + info_chunk
                + b"segm" + struct.pack("<Q", len(segm_chunk)) + segm_chunk
                + b"adlr" + struct.pack("<Q", len(adlr_chunk)) + adlr_chunk
            )
            index_buf.extend(b"File" + struct.pack("<Q", len(file_body)) + file_body)

        actual_index_offset = out.tell()
        comp_index = zlib.compress(bytes(index_buf), level=6)
        out.write(struct.pack("<BQQ", 1, len(comp_index), len(index_buf)))
        out.write(comp_index)

        out.seek(index_offset_pos)
        out.write(struct.pack("<Q", actual_index_offset))

    return len(file_list)
