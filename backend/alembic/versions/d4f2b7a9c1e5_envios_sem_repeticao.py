"""chave de envio para não gravar a mesma operação duas vezes

Revision ID: d4f2b7a9c1e5
Revises: c3e9a1f6d8b4
"""
from alembic import op
import sqlalchemy as sa

revision = "d4f2b7a9c1e5"
down_revision = "c3e9a1f6d8b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "envios",
        sa.Column("chave", sa.String(64), primary_key=True),
        sa.Column("resumo", sa.String(64), nullable=False),
        sa.Column("registro_id", sa.Integer(), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("envios")
