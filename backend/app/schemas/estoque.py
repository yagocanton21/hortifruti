from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.estoque import TipoMovimentacaoEstoque
from app.models.produto import UnidadeVenda


class MovimentacaoEstoqueCreate(BaseModel):
    produto_id: int
    tipo: TipoMovimentacaoEstoque
    quantidade: Decimal = Field(..., ge=0, description="Quantidade da movimentação")
    motivo: Optional[str] = Field(None, max_length=255)
    chave_envio: Optional[str] = Field(None, min_length=8, max_length=64)

    @model_validator(mode="after")
    def validar_quantidade(self):
        # Apenas o balanço (AJUSTE) pode informar estoque zero.
        if self.quantidade == 0 and self.tipo != TipoMovimentacaoEstoque.AJUSTE:
            raise ValueError("A quantidade deve ser maior que zero.")
        return self


class MovimentacaoEstoqueResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    produto_id: int
    tipo: TipoMovimentacaoEstoque
    quantidade: Decimal
    estoque_anterior: Decimal
    estoque_posterior: Decimal
    motivo: Optional[str] = None
    usuario_id: Optional[int] = None
    criado_em: datetime


class ConfiguracaoEstoqueUpdate(BaseModel):
    estoque_minimo: Optional[Decimal] = Field(None, ge=0)
    controla_estoque: Optional[bool] = None


class ItemEstoqueResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    codigo_interno: str
    nome: str
    unidade_venda: UnidadeVenda
    preco_atual: Decimal
    estoque_atual: Decimal
    estoque_minimo: Decimal
    controla_estoque: bool
    status_estoque: str  # NORMAL, BAIXO, ZERADO
    valor_estoque_estimado: Decimal


class ResumoEstoqueResponse(BaseModel):
    total_produtos_controlados: int
    total_baixo_ou_critico: int
    total_zerados: int
    valor_total_estoque: Decimal
