"""Text helpers shared by the services and the agent."""

import unicodedata


def normalize(text: str) -> str:
    """Lowercase without accents, for forgiving name matching."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))
