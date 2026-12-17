import re
import unicodedata

WHITESPACE_RE = re.compile(r"\s+")


def clean_text(value: str) -> str:
    if not value.isprintable():
        value = "".join(
            " " if char.isspace() else char
            for char in value
            if char.isspace() or unicodedata.category(char) not in ("Cc", "Cf")
        )
    return WHITESPACE_RE.sub(" ", value).strip()


def display_name(value: str) -> str:
    return clean_text(value).lower()


def normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.strip().lower())
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", stripped)
