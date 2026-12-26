"""Name value object, transliteration (Uzbek Latin/Cyrillic, Karakalpak, Tajik, Kazakh, Kyrgyz, Russian)
and address-part rules. Pure functions, no I/O."""

from __future__ import annotations

import re
from dataclasses import dataclass

from acnet.domain.errors import ValidationFailed

SLUG_RE = re.compile(r"^[a-z0-9-]{2,40}$")
HEMIS_UNIVERSITY_RE = re.compile(r"[a-z0-9-]{1,40}")
LOCAL_PART_RE = re.compile(r"^[a-z0-9]([a-z0-9.-]{0,62}[a-z0-9])?$")

_CYR_TO_LAT: dict[str, str] = {
    "а": "a", "б": "b", "в": "v", "г": "g", "ғ": "g", "д": "d", "е": "e", "ё": "yo",
    "ж": "j", "җ": "j", "з": "z", "и": "i", "й": "y", "к": "k", "қ": "q", "л": "l",
    "м": "m", "н": "n", "ң": "ng", "о": "o", "ө": "o", "п": "p", "р": "r", "с": "s",
    "т": "t", "у": "u", "ү": "u", "ұ": "u", "ў": "o", "ӯ": "u", "ф": "f", "х": "x",
    "h": "h", "ҳ": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ы": "i",
    "і": "i", "ь": "", "э": "e", "ә": "a", "ю": "yu", "я": "ya", "ї": "yi", "є": "ye",
    "ҷ": "j", "ѓ": "g", "ќ": "k", "ѕ": "s", "ј": "j", "љ": "lj", "њ": "nj", "џ": "dj",
}
_APOSTROPHES = ("\u02bb", "\u02bc", "\u2018", "\u2019", "`", "'", "\u02b9")


def transliterate(text: str) -> str:
    """Return a lowercase ascii approximation of a name. Non [a-z0-9] characters are dropped."""
    lowered = text.lower()
    out: list[str] = []
    for ch in lowered:
        if ch in _CYR_TO_LAT:
            out.append(_CYR_TO_LAT[ch])
        else:
            out.append(ch)
    latin = "".join(out)
    # Uzbek/Karakalpak latin o' and g' (with any apostrophe variant): drop the mark.
    for mark in _APOSTROPHES:
        latin = latin.replace(mark, "")
    return re.sub(r"[^a-z0-9]", "", latin)


def personal_local_part(first: str, last: str) -> str:
    """`first.last` transliterated; raises ValidationFailed when nothing usable remains."""
    first_t = transliterate(first)
    last_t = transliterate(last)
    if not first_t or not last_t:
        raise ValidationFailed("name cannot be transliterated", code="invalid_name")
    return f"{first_t}.{last_t}"


def normalize_local_part(raw: str) -> str:
    value = raw.strip().lower()
    if not LOCAL_PART_RE.match(value):
        raise ValidationFailed("invalid local part", code="invalid_local_part")
    return value


# Addresses that senders and certificate authorities treat as belonging to whoever runs the domain.
RESERVED_LOCAL_KEYS = frozenset(
    {
        "admin", "administrator", "postmaster", "hostmaster", "webmaster", "abuse", "security", "root",
        "noreply", "no-reply", "support",
    }
)
MAX_NAME_LEN = 64


def tidy(raw: str, limit: int) -> str:
    """One line of at most `limit` characters: line breaks could forge lines of a notification."""
    return " ".join(raw.split())[:limit]


def local_key(local_part: str) -> str:
    """Gmail-style identity of a local part: everything from the first `+` and all dots are ignored."""
    return local_part.split("+", 1)[0].replace(".", "").lower()


def validate_slug(raw: str, reserved: frozenset[str] | set[str]) -> str:
    value = raw.strip().lower()
    if not SLUG_RE.match(value):
        raise ValidationFailed("invalid slug", code="invalid_slug")
    if value in reserved:
        raise ValidationFailed("reserved slug", code="reserved_slug")
    return value


def validate_hemis_university(raw: str) -> str:
    """The value becomes part of the HEMIS host name, so nothing but a DNS label may pass (SSRF)."""
    value = raw.strip().lower()
    if not HEMIS_UNIVERSITY_RE.fullmatch(value):
        raise ValidationFailed("invalid hemis university", code="invalid_hemis_university")
    return value


@dataclass(frozen=True, slots=True)
class Name:
    first: str
    last: str

    def __post_init__(self) -> None:
        if not self.first.strip() or not self.last.strip():
            raise ValidationFailed("name requires first and last", code="invalid_name")

    @classmethod
    def requested(cls, first: str, last: str) -> Name:
        """A name typed by a user; too long is an error, not silently cut."""
        if max(len(first), len(last)) > MAX_NAME_LEN:
            raise ValidationFailed("name too long", code="invalid_name")
        return cls(first=tidy(first, MAX_NAME_LEN), last=tidy(last, MAX_NAME_LEN))
