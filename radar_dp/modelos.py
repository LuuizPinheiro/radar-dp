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


@dataclass(frozen=True)
class AlertaPrazo:
    """Prazo próximo. `limite_pratico` < `vencimento` só quando o vencimento cai em dia sem expediente local."""

    obrigacao: str
    vencimento: date
    limite_pratico: date
    dias_uteis: int
    base_legal: str
    link: str

    def to_dict(self) -> dict:
        return {
            "obrigacao": self.obrigacao,
            "vencimento": self.vencimento.isoformat(),
            "limite_pratico": self.limite_pratico.isoformat(),
            "dias_uteis": self.dias_uteis,
            "base_legal": self.base_legal,
            "link": self.link,
        }

    @classmethod
    def from_dict(cls, d: dict) -> AlertaPrazo:
        return cls(d["obrigacao"], date.fromisoformat(d["vencimento"]), date.fromisoformat(d["limite_pratico"]),
                   int(d["dias_uteis"]), d["base_legal"], d["link"])


@dataclass(frozen=True)
class Falha:
    """Fonte que não pôde ser lida (o erro nunca traz URL nem segredo)."""
    fonte: str
    erro: str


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
    prazos: list[AlertaPrazo] = field(default_factory=list)  # alertas do calendário de prazos
    falhas: list[Falha] = field(default_factory=list)
    sem_fontes: bool = False  # nenhuma fonte abriu: não dá para dizer "sem novidades"
    aviso_tecnico_enviado: bool = False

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
            "prazos": [a.to_dict() for a in self.prazos],
            "falhas": [{"fonte": f.fonte, "erro": f.erro} for f in self.falhas],
            "sem_fontes": self.sem_fontes,
            "aviso_tecnico_enviado": self.aviso_tecnico_enviado,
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
            [AlertaPrazo.from_dict(a) for a in d.get("prazos", [])],
            [Falha(f["fonte"], f["erro"]) for f in d.get("falhas", [])],
            bool(d.get("sem_fontes", False)),
            bool(d.get("aviso_tecnico_enviado", False)),
        )
