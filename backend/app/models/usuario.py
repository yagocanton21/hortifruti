from datetime import datetime
from decimal import Decimal
from enum import Enum

from sqlalchemy import Boolean, DateTime, Enum as SqlEnum, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.database import Base


class PerfilUsuario(str, Enum):
    GERENTE = "GERENTE"
    OPERADOR = "OPERADOR"


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(100))
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    senha_hash: Mapped[str] = mapped_column(String(255))
    desconto_maximo_percentual: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("5"), server_default="5"
    )
    tentativas_falhas: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    bloqueado_ate: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    perfil: Mapped[PerfilUsuario] = mapped_column(
        SqlEnum(PerfilUsuario, name="perfil_usuario_enum"),
        default=PerfilUsuario.OPERADOR,
        server_default="OPERADOR",
    )
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    alterado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
