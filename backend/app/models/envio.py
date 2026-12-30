from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.database import Base


class Envio(Base):
    """Operações já gravadas, para um pedido repetido (rede que caiu) não valer duas vezes."""

    __tablename__ = "envios"

    chave: Mapped[str] = mapped_column(String(64), primary_key=True)
    resumo: Mapped[str] = mapped_column(String(64))
    registro_id: Mapped[int]
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
