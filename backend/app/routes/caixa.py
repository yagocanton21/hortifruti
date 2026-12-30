from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.models.usuario import Usuario
from app.routes.auth import exigir_gerente, obter_usuario_logado
from app.schemas.caixa import (
    AberturaCaixaCreate,
    FechamentoCaixaCreate,
    MovimentacaoCaixaCreate,
    MovimentacaoCaixaResponse,
    StatusCaixaResponse,
    TurnoCaixaResponse,
)
from app.services import caixa_service

router = APIRouter(
    prefix="/api/caixa",
    tags=["caixa"],
    dependencies=[Depends(obter_usuario_logado)],
)
DbSession = Annotated[Session, Depends(get_db)]
UsuarioAtual = Annotated[Usuario, Depends(obter_usuario_logado)]


@router.get("/status", response_model=StatusCaixaResponse)
def status_caixa(db: DbSession, usuario: UsuarioAtual) -> StatusCaixaResponse:
    info = caixa_service.obter_status_caixa(db, usuario.id)
    return StatusCaixaResponse.model_validate(info)


@router.post("/abrir", response_model=TurnoCaixaResponse, status_code=status.HTTP_201_CREATED)
def abrir_caixa(
    dados: AberturaCaixaCreate,
    db: DbSession,
    usuario: UsuarioAtual,
) -> TurnoCaixaResponse:
    try:
        turno = caixa_service.abrir_caixa(db, usuario.id, dados)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error
    # Fora do try: falha ao montar a resposta já é depois da gravação, não é recusa.
    return TurnoCaixaResponse.model_validate(turno)


@router.post("/movimentacoes", response_model=MovimentacaoCaixaResponse, status_code=status.HTTP_201_CREATED)
def registrar_movimentacao(
    dados: MovimentacaoCaixaCreate,
    db: DbSession,
    usuario: UsuarioAtual,
) -> MovimentacaoCaixaResponse:
    try:
        mov = caixa_service.registrar_movimentacao(db, usuario.id, dados)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error
    # Fora do try: falha ao montar a resposta já é depois da gravação, não é recusa.
    return MovimentacaoCaixaResponse.model_validate(mov)


@router.post("/fechar", response_model=TurnoCaixaResponse)
def fechar_caixa(
    dados: FechamentoCaixaCreate,
    db: DbSession,
    usuario: UsuarioAtual,
) -> TurnoCaixaResponse:
    try:
        turno = caixa_service.fechar_caixa(db, usuario.id, dados)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error
    # Fora do try: falha ao montar a resposta já é depois da gravação, não é recusa.
    return TurnoCaixaResponse.model_validate(turno)


@router.get(
    "/relatorio/{turno_id}",
    response_model=TurnoCaixaResponse,
    dependencies=[Depends(exigir_gerente)],
)
def relatorio_turno(turno_id: int, db: DbSession) -> TurnoCaixaResponse:
    turno = caixa_service.buscar_turno_por_id(db, turno_id)
    if not turno:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Turno de caixa não encontrado.",
        )
    return TurnoCaixaResponse.model_validate(turno)


@router.get(
    "/abertos",
    response_model=list[TurnoCaixaResponse],
    dependencies=[Depends(exigir_gerente)],
)
def listar_caixas_abertos(db: DbSession) -> list[TurnoCaixaResponse]:
    return [TurnoCaixaResponse.model_validate(t) for t in caixa_service.listar_abertos(db)]


@router.post(
    "/{turno_id}/fechar",
    response_model=TurnoCaixaResponse,
    dependencies=[Depends(exigir_gerente)],
)
def fechar_caixa_de_operador(
    turno_id: int,
    dados: FechamentoCaixaCreate,
    db: DbSession,
    usuario: UsuarioAtual,
) -> TurnoCaixaResponse:
    try:
        turno = caixa_service.fechar_caixa(db, usuario.id, dados, turno_id=turno_id)
    except ValueError as error:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    # Fora do try: falha ao montar a resposta já é depois da gravação, não é recusa.
    return TurnoCaixaResponse.model_validate(turno)
