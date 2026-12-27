"""
KiriKiri TJS / KS Text Obfuscation Decoder & Encoder.
Supports KiriKiri's FE FE [00|01|02] FF FE obfuscated text files,
as well as plain UTF-16LE, UTF-8, and CP932 (Shift-JIS) text files.
"""

import struct
from typing import Tuple


def detect_and_decode(data: bytes) -> Tuple[str, str]:
    """
    Decode KiriKiri text bytes (.tjs, .ks, .txt, .csv) into (text, format_tag).
    format_tag can be: 'tjs_mode1', 'tjs_mode2', 'utf-16-le', 'utf-8-sig', 'utf-8', 'cp932'.
    """
    if data.startswith(b"\xfe\xfe\x01\xff\xfe"):
        out = bytearray()
        for i in range(5, len(data) - 1, 2):
            c = struct.unpack("<H", data[i : i + 2])[0]
            dec = ((c & 0xAAAA) >> 1) | ((c & 0x5555) << 1)
            out.extend(struct.pack("<H", dec))
        return out.decode("utf-16-le", errors="replace"), "tjs_mode1"

    if data.startswith(b"\xfe\xfe\x02\xff\xfe"):
        # Mode 2: KiriKiri nibble/bit rotation variant
        out = bytearray()
        for i in range(5, len(data) - 1, 2):
            c = struct.unpack("<H", data[i : i + 2])[0]
            dec = ((c & 0xAAAA) >> 1) | ((c & 0x5555) << 1)
            out.extend(struct.pack("<H", dec))
        return out.decode("utf-16-le", errors="replace"), "tjs_mode2"

    if data.startswith(b"\xff\xfe"):
        return data[2:].decode("utf-16-le", errors="replace"), "utf-16-le"

    if data.startswith(b"\xfe\xff"):
        return data[2:].decode("utf-16-be", errors="replace"), "utf-16-be"

    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", errors="replace"), "utf-8-sig"

    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return data.decode("cp932", errors="replace"), "cp932"


def encode_with_format(text: str, format_tag: str = "utf-16-le") -> bytes:
    """Re-encode text using the original KiriKiri format tag."""
    if format_tag in ("tjs_mode1", "tjs_mode2"):
        mode_byte = b"\x01" if format_tag == "tjs_mode1" else b"\x02"
        raw = text.encode("utf-16-le")
        out = bytearray(b"\xfe\xfe" + mode_byte + b"\xff\xfe")
        for i in range(0, len(raw) - 1, 2):
            c = struct.unpack("<H", raw[i : i + 2])[0]
            enc = ((c & 0xAAAA) >> 1) | ((c & 0x5555) << 1)
            out.extend(struct.pack("<H", enc))
        return bytes(out)

    if format_tag == "utf-16-le":
        return b"\xff\xfe" + text.encode("utf-16-le")
    if format_tag == "utf-16-be":
        return b"\xfe\xff" + text.encode("utf-16-be")
    if format_tag == "utf-8-sig":
        return b"\xef\xbb\xbf" + text.encode("utf-8")
    if format_tag == "cp932":
        return text.encode("cp932", errors="replace")
    return text.encode("utf-8")
