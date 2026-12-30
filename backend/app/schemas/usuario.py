from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field

from app.models.usuario import PerfilUsuario


class UsuarioLogin(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    senha: str = Field(min_length=1)


class UsuarioResponse(BaseModel):
    id: int
    nome: str
    username: str
    perfil: PerfilUsuario
    ativo: bool
    criado_em: datetime
    desconto_maximo_percentual: Decimal = Decimal("5")

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    usuario: UsuarioResponse


class UsuarioCreate(BaseModel):
    nome: str = Field(min_length=2, max_length=100)
    username: str = Field(min_length=3, max_length=50)
    senha: str = Field(min_length=6)
    perfil: PerfilUsuario = PerfilUsuario.OPERADOR
    ativo: bool = True
    desconto_maximo_percentual: Decimal = Field(default=Decimal("5"), ge=0, le=100, decimal_places=2)


class UsuarioUpdate(BaseModel):
    nome: str | None = Field(default=None, min_length=2, max_length=100)
    senha: str | None = Field(default=None, min_length=6)
    perfil: PerfilUsuario | None = None
    ativo: bool | None = None
    desconto_maximo_percentual: Decimal | None = Field(default=None, ge=0, le=100, decimal_places=2)

