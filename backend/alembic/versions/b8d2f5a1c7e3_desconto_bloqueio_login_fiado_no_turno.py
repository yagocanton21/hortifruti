"""limite de desconto, bloqueio de login e fiado eletronico no fechamento

Revision ID: b8d2f5a1c7e3
Revises: a7c1e9d4b2f0
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b8d2f5a1c7e3"
down_revision: Union[str, None] = "a7c1e9d4b2f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TOTAIS = ("total_fiado_pix", "total_fiado_debito", "total_fiado_credito")


def upgrade() -> None:
    op.add_column("usuarios", sa.Column("desconto_maximo_percentual", sa.Numeric(5, 2), server_default="5", nullable=False))
    op.add_column("usuarios", sa.Column("tentativas_falhas", sa.Integer(), server_default="0", nullable=False))
    op.add_column("usuarios", sa.Column("bloqueado_ate", sa.DateTime(timezone=True), nullable=True))
    op.add_column("vendas", sa.Column("desconto_autorizado_por_id", sa.Integer(), sa.ForeignKey("usuarios.id"), nullable=True))
    op.add_column("registros_fiado", sa.Column("forma_pagamento", sa.String(20), nullable=True))
    op.add_column("registros_fiado", sa.Column("turno_id", sa.Integer(), sa.ForeignKey("turnos_caixa.id"), nullable=True))
    for coluna in TOTAIS:
        op.add_column("turnos_caixa", sa.Column(coluna, sa.Numeric(12, 2), server_default="0", nullable=False))


def downgrade() -> None:
    for coluna in TOTAIS:
        op.drop_column("turnos_caixa", coluna)
    op.drop_column("registros_fiado", "turno_id")
    op.drop_column("registros_fiado", "forma_pagamento")
    op.drop_column("vendas", "desconto_autorizado_por_id")
    for coluna in ("bloqueado_ate", "tentativas_falhas", "desconto_maximo_percentual"):
        op.drop_column("usuarios", coluna)
