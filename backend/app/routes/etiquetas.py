from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.models.etiqueta import Embalagem, Loja
from app.routes.auth import exigir_gerente, obter_usuario_logado
from app.schemas.etiqueta import EmbalagemCreate, EmbalagemResponse, LojaDados

router = APIRouter(prefix="/api", tags=["etiquetas"], dependencies=[Depends(obter_usuario_logado)])
DbSession = Annotated[Session, Depends(get_db)]
SOMENTE_GERENTE = [Depends(exigir_gerente)]


@router.get("/loja", response_model=LojaDados | None)
def obter_loja(db: DbSession):
    return db.get(Loja, 1)


@router.put("/loja", response_model=LojaDados, dependencies=SOMENTE_GERENTE)
def salvar_loja(dados: LojaDados, db: DbSession):
    loja = db.get(Loja, 1) or Loja(id=1)
    for campo, valor in dados.model_dump().items():
        setattr(loja, campo, valor)
    db.add(loja)
    db.commit()
    return loja


@router.get("/embalagens", response_model=list[EmbalagemResponse])
def listar_embalagens(db: DbSession):
    return db.scalars(select(Embalagem).order_by(Embalagem.nome)).all()


@router.post(
    "/embalagens",
    response_model=EmbalagemResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=SOMENTE_GERENTE,
)
def criar_embalagem(dados: EmbalagemCreate, db: DbSession):
    embalagem = Embalagem(**dados.model_dump())
    db.add(embalagem)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="Já existe uma embalagem com este nome.") from error
    return embalagem


@router.delete("/embalagens/{embalagem_id}", dependencies=SOMENTE_GERENTE)
def excluir_embalagem(embalagem_id: int, db: DbSession) -> dict:
    embalagem = db.get(Embalagem, embalagem_id)
    if not embalagem:
        raise HTTPException(status_code=404, detail="Embalagem não encontrada.")
    db.delete(embalagem)
    db.commit()
    return {"status": "ok"}
