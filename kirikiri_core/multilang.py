"""
KiriKiri / KAGEX Multi-Language Game Registry Patcher.
Registers a new language code (e.g. 'id') in KiriKiri's TJS config (main/default.tjs)
and clones system language INI files (main/syslangtext_<lang>.ini) so the new language
actually appears in the game's language menu and option screens.
"""

import os
import re
from typing import Dict, Optional

from .tjs_crypt import detect_and_decode, encode_with_format

LANG_NAMES_DEFAULT: Dict[str, str] = {
    "id": "&Indonesian",
    "en": "&English",
    "jp": "&Japanese",
    "ja": "&Japanese",
    "tw": "&Traditional Chinese",
    "cn": "Simplified &Chinese",
    "ko": "&Korean",
    "es": "&Spanish",
    "fr": "&French",
    "de": "&German",
    "ru": "&Russian",
}

LANG_ALIAS_DEFAULT: Dict[str, str] = {
    "id": "indonesian",
    "en": "english",
    "jp": "japanese",
    "ja": "japanese",
    "tw": "chinese",
    "cn": "schinese",
    "ko": "korean",
    "es": "spanish",
}


def register_language_in_default_tjs(
    default_tjs_path: str,
    output_tjs_path: str,
    new_lang: str,
    lang_label: Optional[str] = None,
    source_lang: str = "en",
) -> bool:
    """
    Patch main/default.tjs to register `new_lang` in:
    - .multiLangLanguageTags
    - .multiLangTagAliasMap
    - .multiLangMenuMap
    - .multiLangSingleLineSpaceScaleMap
    - .PlayLangAchievement
    Returns True if modified, False if already present or pattern not found.
    """
    with open(default_tjs_path, "rb") as f:
        raw = f.read()
    text, fmt = detect_and_decode(raw)
    orig_text = text

    label = lang_label or LANG_NAMES_DEFAULT.get(new_lang, f"&{new_lang.upper()}")
    alias_key = LANG_ALIAS_DEFAULT.get(new_lang, new_lang)

    # 1. .multiLangLanguageTags = [ "jp", "en", "tw"];
    tags_re = re.compile(r'(\.multiLangLanguageTags\s*=\s*\[)([^\]]*)(\])')
    m_tags = tags_re.search(text)
    if m_tags and f'"{new_lang}"' not in m_tags.group(2) and f"'{new_lang}'" not in m_tags.group(2):
        inner = m_tags.group(2).rstrip()
        sep = ", " if inner and not inner.endswith(",") else " "
        new_inner = f'{inner}{sep}"{new_lang}"'
        text = text[: m_tags.start(2)] + new_inner + text[m_tags.end(2) :]

    # 2. .multiLangTagAliasMap = [ ... ];
    alias_re = re.compile(r'(\.multiLangTagAliasMap\s*=\s*\[)([^\]]*)(\])', re.DOTALL)
    m_alias = alias_re.search(text)
    if m_alias and f'"{new_lang}"' not in m_alias.group(2):
        inner = m_alias.group(2).rstrip()
        addition = f'\n\t\t"{alias_key}" => "{new_lang}",'
        text = text[: m_alias.start(2)] + inner + addition + "\n\t\t" + text[m_alias.end(2) :]

    # 3. .multiLangMenuMap = %[ ... ];
    menu_re = re.compile(r'(\.multiLangMenuMap\s*=\s*%\[)([^\]]*)(\])', re.DOTALL)
    m_menu = menu_re.search(text)
    if m_menu and not re.search(rf'\b{re.escape(new_lang)}\s*:', m_menu.group(2)):
        inner = m_menu.group(2).rstrip()
        addition = f'\n\t{new_lang}:"{label}",'
        text = text[: m_menu.start(2)] + inner + addition + "\n\t\t" + text[m_menu.end(2) :]

    # 4. .multiLangSingleLineSpaceScaleMap = %[ en: 12/lsp ];
    lsp_re = re.compile(r'(\.multiLangSingleLineSpaceScaleMap\s*=\s*%\[)([^\]]*)(\])', re.DOTALL)
    m_lsp = lsp_re.search(text)
    if m_lsp and not re.search(rf'\b{re.escape(new_lang)}\s*:', m_lsp.group(2)):
        inner = m_lsp.group(2).strip()
        if source_lang == "en" or "12/lsp" in inner:
            sep = ", " if inner and not inner.endswith(",") else ""
            new_inner = f" {inner}{sep} {new_lang}: 12/lsp "
            text = text[: m_lsp.start(2)] + new_inner + text[m_lsp.end(2) :]

    # 5. .PlayLangAchievement = [ ... ];
    ach_re = re.compile(r'(\.PlayLangAchievement\s*=\s*\[)([^\]]*)(\])', re.DOTALL)
    m_ach = ach_re.search(text)
    if m_ach and f"/*{new_lang}*/" not in m_ach.group(2):
        inner = m_ach.group(2).rstrip()
        addition = f',\n\t\t/*{new_lang}*/"{label.lstrip("&")}でプレイ"'
        text = text[: m_ach.start(2)] + inner + addition + " " + text[m_ach.end(2) :]

    out_dir = os.path.dirname(os.path.abspath(output_tjs_path))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(output_tjs_path, "wb") as f:
        f.write(encode_with_format(text, fmt))

    return text != orig_text


def clone_syslangtext_ini(
    source_ini_path: str,
    output_ini_path: str,
) -> None:
    """Clone main/syslangtext_<src>.ini to main/syslangtext_<new>.ini preserving format."""
    with open(source_ini_path, "rb") as f:
        raw = f.read()
    out_dir = os.path.dirname(os.path.abspath(output_ini_path))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(output_ini_path, "wb") as f:
        f.write(raw)
