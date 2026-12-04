import re
import unicodedata


def norm(text):
    """Minuscule, sans accents ni apostrophes, tirets = espaces (recherche et comparaison de noms)."""
    text = unicodedata.normalize("NFD", text or "")
    text = "".join(c for c in text if unicodedata.category(c) != "Mn").casefold()
    text = re.sub(r"['’`]", "", text)
    return re.sub(r"[\s\-]+", " ", text).strip()
