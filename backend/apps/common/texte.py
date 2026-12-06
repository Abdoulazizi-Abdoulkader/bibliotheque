"""Normalisation du texte pour la recherche et le dédoublonnage."""

import re
import unicodedata

# NFKD ne décompose pas les ligatures : « cœur » doit répondre à « coeur ».
_LIGATURES = str.maketrans({"œ": "oe", "Œ": "oe", "æ": "ae", "Æ": "ae", "ß": "ss"})
_SEPARATEURS = re.compile(r"[\s’'\-–—_,;:./()«»\"!?\[\]]+")


def normaliser(texte: str | None) -> str:
    """Minuscules, sans diacritiques, ponctuation réduite à une espace.

    « Mémoire de fin d’études » → « memoire de fin d etudes ».
    """
    if not texte:
        return ""
    sans_accents = "".join(
        c for c in unicodedata.normalize("NFKD", str(texte).translate(_LIGATURES)) if not unicodedata.combining(c)
    )
    return _SEPARATEURS.sub(" ", sans_accents.lower()).strip()
