"""
metrics/language_tags.py
------------------------
Language tag checks shared by the metrics that read language tags.

A tag is valid when it follows the BCP 47 syntax and every part of it is
in the IANA Language Subtag Registry, so "english", "eng" and "en-UK"
are refused although they look like tags. The registry is kept as
language_subtags.json, built by tools/build_language_subtags.py.

The script check is separate and only ever a hint: it compares the
alphabet of a text with the one its language is normally written in.
"""

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

_SUBTAGS_FILE = Path(__file__).parent / "language_subtags.json"

_PRIVATE_USE = re.compile(r"x(-[a-z0-9]{1,8})+")

_TAG = re.compile(
    r"(?P<language>[a-z]{2,8})"
    r"(-(?P<extlang>[a-z]{3}))?"
    r"(-(?P<script>[a-z]{4}))?"
    r"(-(?P<region>[a-z]{2}|[0-9]{3}))?"
    r"(?P<variants>(-([a-z0-9]{5,8}|[0-9][a-z0-9]{3}))*)"
    r"(-[a-wyz0-9](-[a-z0-9]{2,8})+)*"
    r"(-x(-[a-z0-9]{1,8})+)?"
)

# Script code -> how the Unicode names of its letters start. Text in a
# script not listed here is never reported.
_SCRIPT_LETTER_NAMES = {
    "latn": ("LATIN",),
    "cyrl": ("CYRILLIC",),
    "grek": ("GREEK",),
    "arab": ("ARABIC",),
    "hebr": ("HEBREW",),
    "armn": ("ARMENIAN",),
    "geor": ("GEORGIAN",),
    "deva": ("DEVANAGARI",),
    "beng": ("BENGALI",),
    "taml": ("TAMIL",),
    "thai": ("THAI",),
    "hira": ("HIRAGANA",),
    "kana": ("KATAKANA",),
    "hang": ("HANGUL",),
    "hani": ("CJK", "IDEOGRAPHIC"),
    "hans": ("CJK", "IDEOGRAPHIC"),
    "hant": ("CJK", "IDEOGRAPHIC"),
    "jpan": ("CJK", "IDEOGRAPHIC", "HIRAGANA", "KATAKANA"),
    "kore": ("HANGUL", "CJK"),
}

# Centuries and rulers are numbered with Latin letters in every script.
_ROMAN_NUMERAL = re.compile(r"\b[IVXLCDM]+\b")

# A text is reported when fewer than this share of its letters belong to
# the expected script, so a foreign name inside a text is not.
_MIN_SCRIPT_SHARE = 0.5


@lru_cache(maxsize=1)
def _subtags() -> dict:
    """Load the registry lists once, as sets."""
    data = json.loads(_SUBTAGS_FILE.read_text(encoding="utf-8"))
    for kind in ("language", "extlang", "script", "region", "variant",
                 "grandfathered"):
        data[kind] = frozenset(data[kind])
    return data


def _is_registered(kind: str, subtag: str) -> bool:
    """Return True if the subtag is listed, or in a private-use range."""
    data = _subtags()
    return subtag in data[kind] or any(
        len(first) == len(subtag) and first <= subtag <= last
        for first, last in data["ranges"][kind]
    )


@lru_cache(maxsize=4096)
def language_tag_problem(tag: str) -> str | None:
    """
    Explain why a language tag is not valid BCP 47.

    Parameters
    ----------
    tag : str
        The language tag to validate, in any letter case.

    Returns
    -------
    str | None
        A human-readable reason, or None when the tag is valid.
    """
    tag = tag.lower()
    if tag in _subtags()["grandfathered"] or _PRIVATE_USE.fullmatch(tag):
        return None

    match = _TAG.fullmatch(tag)
    if match is None:
        return "Not well-formed"

    for kind in ("language", "extlang", "script", "region"):
        subtag = match[kind]
        if subtag and not _is_registered(kind, subtag):
            return f"Unknown {kind} '{subtag}'"
    for variant in match["variants"].split("-")[1:]:
        if not _is_registered("variant", variant):
            return f"Unknown variant '{variant}'"
    return None


@lru_cache(maxsize=4096)
def _expected_script(tag: str) -> str | None:
    """
    Return the script a tag implies: the one it names, else the one its
    language is normally written in, else None.
    """
    match = _TAG.fullmatch(tag.lower())
    if match is None:
        return None
    return match["script"] or _subtags()["default_script"].get(match["language"])


def has_script_mismatch(tag: str, text: str) -> bool:
    """
    Check whether a text is mostly in another script than its tag implies.

    Languages with no single usual script, such as Chinese or Serbian,
    are only checked when the tag names the script.

    Parameters
    ----------
    tag : str
        A valid language tag.
    text : str
        The text carrying the tag.

    Returns
    -------
    bool
        False also when there is nothing to compare.
    """
    script = _expected_script(tag)
    names = _SCRIPT_LETTER_NAMES.get(script)
    if names is None or (script == "latn" and text.isascii()):
        return False
    if script != "latn":
        text = _ROMAN_NUMERAL.sub("", text)

    # NFKC turns full-width and half-width letters into ordinary ones.
    letters = [c for c in unicodedata.normalize("NFKC", text) if c.isalpha()]
    if not letters:
        return False
    matching = sum(unicodedata.name(c, "").startswith(names) for c in letters)
    return matching / len(letters) < _MIN_SCRIPT_SHARE
