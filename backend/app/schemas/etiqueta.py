from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LojaDados(BaseModel):
    nome: str = Field(min_length=2, max_length=60)
    cnpj: str = Field(default="", max_length=20)
    endereco: str = Field(default="", max_length=100)

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class EmbalagemCreate(BaseModel):
    nome: str = Field(min_length=2, max_length=60)
    tara_kg: Decimal = Field(gt=0, max_digits=6, decimal_places=3)

    model_config = ConfigDict(str_strip_whitespace=True)


class EmbalagemResponse(EmbalagemCreate):
    id: int

    model_config = ConfigDict(from_attributes=True)
