from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.pesagem import StatusPesagem


class CalculoPesagemRequest(BaseModel):
    produto_id: int = Field(gt=0)
    # Peso lido na balança; a tara da embalagem é descontada pelo servidor.
    peso_kg: Decimal = Field(gt=0, max_digits=6, decimal_places=3)
    embalagem_id: int | None = None
    validade: date | None = None
    lote: str | None = Field(default=None, max_length=20)
    origem: str | None = Field(default=None, max_length=60)
    conservacao: str | None = Field(default=None, max_length=60)


class CalculoPesagemResponse(BaseModel):
    produto_id: int
    codigo_interno: str
    produto_nome: str
    peso_kg: Decimal
    preco_kg: Decimal
    total: Decimal
    tara_kg: Decimal = Decimal("0.000")
    embalagem_nome: str | None = None


class PesagemResponse(CalculoPesagemResponse):
    id: int
    codigo_pesagem: str
    status: StatusPesagem
    criado_em: datetime
    codigo_barras: str | None = None
    validade: date | None = None
    lote: str | None = None
    origem: str | None = None
    conservacao: str | None = None

    model_config = ConfigDict(from_attributes=True)
