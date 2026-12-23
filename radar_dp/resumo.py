"""Classificação de relevância e resumo das publicações com IA."""
from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable

from radar_dp.ia import ErroIA
from radar_dp.modelos import ItemBruto, ItemResumido

log = logging.getLogger(__name__)

AVISO_SEM_RESUMO = "Resumo automático indisponível hoje."
LIMITE_TEXTO = 1500
MAX_RESUMO = 500
MAX_PRATICA = 250


def _cortar(texto: str, limite: int) -> str:
    texto = str(texto).strip()
    return texto if len(texto) <= limite else texto[: limite - 1].rstrip() + "…"

PROMPT = """Você ajuda profissionais de RH e Departamento Pessoal no Brasil (em especial de \
cooperativas de crédito, mas o boletim serve a qualquer empresa).

Abaixo estão publicações oficiais numeradas. Para cada uma, decida se é relevante para a rotina \
de DP: legislação trabalhista ou previdenciária, eSocial, DCTFWeb, FGTS Digital, CAGED/RAIS, \
folha de pagamento, igualdade salarial, saúde e segurança do trabalho, jurisprudência trabalhista \
ou previdenciária vinculante, ou regras que afetem empregadores e empregados.

Regras:
- Use SOMENTE o que está no texto da publicação. Não invente normas, artigos, datas, valores ou prazos.
- Projeto de lei, proposta ou consulta pública ainda NÃO vale como regra: diga isso com clareza no resumo e, em \
"na_pratica", não mande aplicar nada; diga só o que acompanhar.
- Campanhas, eventos, cerimônias, nomeações e casos de uma única empresa sem efeito geral são irrelevantes.
- "resumo": até 3 linhas, em português simples.
- "na_pratica": 1 frase dizendo o que muda para o DP. Se o texto não permite dizer, escreva "Conferir a publicação.".
- Para itens irrelevantes, "relevante": false e textos vazios.

Responda APENAS com JSON válido, sem comentários, no formato:
[{{"indice": 0, "relevante": true, "resumo": "...", "na_pratica": "..."}}]

Publicações:
{itens}
"""


def _montar_prompt(lote: list[ItemBruto]) -> str:
    blocos = [
        f"[{i}] {item.titulo}\nÓrgão: {item.orgao}\nTexto: {item.texto[:LIMITE_TEXTO]}"
        for i, item in enumerate(lote)
    ]
    return PROMPT.format(itens="\n\n".join(blocos))


def _ler_json(resposta: str) -> list[dict]:
    texto = resposta.strip()
    cerca = re.search(r"```(?:json)?\s*(.*?)```", texto, re.S)
    if cerca:
        texto = cerca.group(1).strip()
    dados = json.loads(texto)
    if not isinstance(dados, list):
        raise ValueError("JSON não é uma lista")
    return dados


def resumir(itens: list[ItemBruto], gerar_fn: Callable[[str], str], lote: int = 10) -> tuple[list[ItemResumido], list[str]]:
    resultado: list[ItemResumido] = []
    falhou = False
    for inicio in range(0, len(itens), lote):
        parte = itens[inicio:inicio + lote]
        try:
            respostas = _ler_json(gerar_fn(_montar_prompt(parte)))
        except (ErroIA, ValueError) as erro:  # json.JSONDecodeError é ValueError
            log.warning("Resumo indisponível para um lote: %r", erro)
            falhou = True
            resultado.extend(ItemResumido(item, "", "") for item in parte)
            continue
        for r in respostas:
            if not isinstance(r, dict):
                continue
            indice = r.get("indice")
            if not isinstance(indice, int) or not (0 <= indice < len(parte)) or not r.get("relevante"):
                continue
            resultado.append(ItemResumido(parte[indice], _cortar(r.get("resumo", ""), MAX_RESUMO),
                                          _cortar(r.get("na_pratica", ""), MAX_PRATICA)))
    return resultado, ([AVISO_SEM_RESUMO] if falhou else [])
