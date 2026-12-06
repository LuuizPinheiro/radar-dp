"""Utilidades de texto."""
import unicodedata


def normalizar(texto: str) -> str:
    """Remove acentos e diferenças de maiúsculas para comparação."""
    decomposto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in decomposto if not unicodedata.combining(c)).casefold()


def contem_algum(texto: str, termos: list[str]) -> bool:
    alvo = normalizar(texto)
    return any(normalizar(t) in alvo for t in termos)
