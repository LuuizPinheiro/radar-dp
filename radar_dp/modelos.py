"""Modelos de dados do Radar DP."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True)
class ItemBruto:
    """Publicação como veio da fonte oficial (título e link nunca vêm da IA)."""

    fonte: str
    titulo: str
    orgao: str
    data: date
    link: str
    texto: str

    def to_dict(self) -> dict:
        return {
            "fonte": self.fonte,
            "titulo": self.titulo,
            "orgao": self.orgao,
            "data": self.data.isoformat(),
            "link": self.link,
            "texto": self.texto,
        }

    @classmethod
    def from_dict(cls, d: dict) -> ItemBruto:
        return cls(d["fonte"], d["titulo"], d["orgao"], date.fromisoformat(d["data"]), d["link"], d["texto"])


@dataclass(frozen=True)
class ItemResumido:
    """Item com resumo da IA. `resumo == ""` significa "sem resumo"."""

    item: ItemBruto
    resumo: str
    na_pratica: str

    def to_dict(self) -> dict:
        return {"item": self.item.to_dict(), "resumo": self.resumo, "na_pratica": self.na_pratica}

    @classmethod
    def from_dict(cls, d: dict) -> ItemResumido:
        return cls(ItemBruto.from_dict(d["item"]), d["resumo"], d["na_pratica"])


@dataclass
class Boletim:
    data: date
    itens: list[ItemResumido]
    avisos: list[str] = field(default_factory=list)
    enviado_telegram: bool = False
    enviado_email: bool = False
    telegram_ok: list[str] = field(default_factory=list)  # hashes dos chats que já receberam
    semana: list[ItemResumido] = field(default_factory=list)  # resumo semanal (1º dia útil da semana)
    semana_inicio: date | None = None
    destaques_semana: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "data": self.data.isoformat(),
            "itens": [i.to_dict() for i in self.itens],
            "avisos": list(self.avisos),
            "enviado_telegram": self.enviado_telegram,
            "enviado_email": self.enviado_email,
            "telegram_ok": list(self.telegram_ok),
            "semana": [i.to_dict() for i in self.semana],
            "semana_inicio": self.semana_inicio.isoformat() if self.semana_inicio else None,
            "destaques_semana": list(self.destaques_semana),
        }

    @classmethod
    def from_dict(cls, d: dict) -> Boletim:
        return cls(
            date.fromisoformat(d["data"]),
            [ItemResumido.from_dict(i) for i in d.get("itens", [])],
            list(d.get("avisos", [])),
            bool(d.get("enviado_telegram", False)),
            bool(d.get("enviado_email", False)),
            list(d.get("telegram_ok", [])),
            [ItemResumido.from_dict(i) for i in d.get("semana", [])],
            date.fromisoformat(d["semana_inicio"]) if d.get("semana_inicio") else None,
            list(d.get("destaques_semana", [])),
        )
