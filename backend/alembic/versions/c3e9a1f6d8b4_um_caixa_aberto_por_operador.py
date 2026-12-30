"""um caixa aberto por operador

Revision ID: c3e9a1f6d8b4
Revises: b8d2f5a1c7e3
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c3e9a1f6d8b4"
down_revision: Union[str, None] = "b8d2f5a1c7e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A versão antiga deixava um duplo clique abrir dois caixas. Fica aberto o que tem as
    # vendas; o outro é fechado sem conferência, com o motivo anotado.
    op.execute("""
        UPDATE turnos_caixa t
           SET status = 'FECHADO', fechado_em = now(),
               observacoes = 'Fechado na atualização: havia outro caixa aberto deste operador.'
         WHERE t.status = 'ABERTO'
           AND t.id <> (
               SELECT k.id FROM turnos_caixa k
                WHERE k.status = 'ABERTO' AND k.usuario_abertura_id = t.usuario_abertura_id
                ORDER BY (SELECT count(*) FROM vendas v WHERE v.turno_id = k.id) DESC, k.id DESC
                LIMIT 1)
    """)
    # Impede dois caixas abertos para o mesmo usuário, mesmo com cliques simultâneos.
    op.create_index(
        "uq_turno_aberto_por_usuario",
        "turnos_caixa",
        ["usuario_abertura_id"],
        unique=True,
        postgresql_where=sa.text("status = 'ABERTO'"),
    )


def downgrade() -> None:
    op.drop_index("uq_turno_aberto_por_usuario", "turnos_caixa")
