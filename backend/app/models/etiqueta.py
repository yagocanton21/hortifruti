from decimal import Decimal

from sqlalchemy import CheckConstraint, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.database import Base


class Loja(Base):
    """Dados impressos nas etiquetas (registro único, id=1)."""

    __tablename__ = "loja"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(60))
    cnpj: Mapped[str] = mapped_column(String(20), default="", server_default="")
    endereco: Mapped[str] = mapped_column(String(100), default="", server_default="")


class Embalagem(Base):
    __tablename__ = "embalagens"
    __table_args__ = (CheckConstraint("tara_kg > 0", name="ck_embalagens_tara_positiva"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(60), unique=True)
    tara_kg: Mapped[Decimal] = mapped_column(Numeric(6, 3))
