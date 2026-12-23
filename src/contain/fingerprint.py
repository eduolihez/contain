"""Hash messages so they can be compared without ever storing their text."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from urllib.parse import urlsplit

MIN_LENGTH = 8

# Cyrillic and Greek letters that look like Latin ones.
_CONFUSABLES = str.maketrans(
    {
        "\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0440": "p", "\u0441": "c",
        "\u0443": "y", "\u0445": "x", "\u0456": "i", "\u0455": "s", "\u0458": "j",
        "\u03bf": "o", "\u03b1": "a", "\u03b5": "e", "\u03b9": "i", "\u03ba": "k",
        "\u03bd": "v", "\u03c1": "p", "\u03c4": "t", "\u03c5": "u", "\u03c7": "x",
    }
)
# No square brackets: "[https://bad.tld](x)" would make urlsplit raise.
_URL = re.compile(r"https?://[^\s<>\"'\[\]]+", re.IGNORECASE)
_SPACES = re.compile(r"\s+")
_HOST = re.compile(r"[\w.-]*")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold().translate(_CONFUSABLES)
    return _SPACES.sub(" ", text).strip()


def fingerprint(text: str) -> str | None:
    norm = normalize(text)
    if len(norm) < MIN_LENGTH:
        return None
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def extract_domains(text: str) -> list[str]:
    seen: list[str] = []
    for url in _URL.findall(text):
        # Markdown and punctuation stick to links: "[text](https://bad.tld)", "bad.tld."
        try:
            hostname = urlsplit(url).hostname or ""
        except ValueError:  # not a readable address: skip it, keep the other links
            continue
        host = _HOST.match(hostname.lower())[0]
        host = host.strip(".").removeprefix("www.")
        if host and host not in seen:
            seen.append(host)
    return seen
