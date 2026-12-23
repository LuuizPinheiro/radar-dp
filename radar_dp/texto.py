"""Utilidades de texto."""
import re
import unicodedata
from functools import lru_cache


def normalizar(texto: str) -> str:
    """Remove acentos e diferenças de maiúsculas para comparação."""
    decomposto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in decomposto if not unicodedata.combining(c)).casefold()


@lru_cache(maxsize=512)
def _padrao(termo: str) -> re.Pattern[str]:
    # Termo casa no início da palavra ("trabalh" → "trabalhista"); sigla casa inteira
    # (senão "RAIS" casaria com "raisa"; e nunca com "gerais").
    fim = r"(?!\w)" if termo.isupper() and termo.isalpha() else ""
    return re.compile(r"(?<!\w)" + re.escape(normalizar(termo)) + fim)


def contem_algum(texto: str, termos: list[str]) -> bool:
    alvo = normalizar(texto)
    return any(_padrao(t).search(alvo) for t in termos)
