"""etiquetas: dados da loja, embalagens, tara, validade, lote e EAN-13

Revision ID: a7c1e9d4b2f0
Revises: 52619ab142ef
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a7c1e9d4b2f0"
down_revision: Union[str, None] = "52619ab142ef"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "loja",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nome", sa.String(60), nullable=False),
        sa.Column("cnpj", sa.String(20), server_default="", nullable=False),
        sa.Column("endereco", sa.String(100), server_default="", nullable=False),
    )
    op.create_table(
        "embalagens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nome", sa.String(60), nullable=False, unique=True),
        sa.Column("tara_kg", sa.Numeric(6, 3), nullable=False),
        sa.CheckConstraint("tara_kg > 0", name="ck_embalagens_tara_positiva"),
    )
    op.add_column("pesagens", sa.Column("codigo_barras", sa.String(13), nullable=True))
    op.add_column("pesagens", sa.Column("tara_kg", sa.Numeric(6, 3), server_default="0", nullable=False))
    op.add_column("pesagens", sa.Column("embalagem_nome", sa.String(60), nullable=True))
    op.add_column("pesagens", sa.Column("validade", sa.Date(), nullable=True))
    op.add_column("pesagens", sa.Column("lote", sa.String(20), nullable=True))
    op.add_column("pesagens", sa.Column("origem", sa.String(60), nullable=True))
    op.add_column("pesagens", sa.Column("conservacao", sa.String(60), nullable=True))


def downgrade() -> None:
    for coluna in ("conservacao", "origem", "lote", "validade", "embalagem_nome", "tara_kg", "codigo_barras"):
        op.drop_column("pesagens", coluna)
    op.drop_table("embalagens")
    op.drop_table("loja")
