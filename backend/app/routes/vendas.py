from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.models.venda import FormaPagamento
from app.models.usuario import Usuario
from app.routes.auth import exigir_gerente, obter_usuario_logado
from app.schemas.venda import (
    ResumoVendasResponse,
    VendaCancelamentoCreate,
    VendaCreate,
    VendaResponse,
)
from app.services import venda_service

router = APIRouter(
    prefix="/api/vendas",
    tags=["vendas"],
    dependencies=[Depends(obter_usuario_logado)],
)
DbSession = Annotated[Session, Depends(get_db)]
UsuarioAtual = Annotated[Usuario, Depends(obter_usuario_logado)]
SOMENTE_GERENTE = [Depends(exigir_gerente)]


@router.post("", response_model=VendaResponse, status_code=status.HTTP_201_CREATED)
def criar_venda(
    dados: VendaCreate,
    db: DbSession,
    usuario: UsuarioAtual,
) -> VendaResponse:
    try:
        venda = venda_service.registrar_venda(db, dados, usuario_id=usuario.id)
    except venda_service.PrecoDesatualizado as error:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    except venda_service.DescontoNaoAutorizado as error:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(error)) from error
    except ValueError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error
    # Fora do try: falha ao montar a resposta já é depois da gravação, não é recusa.
    return VendaResponse.model_validate(venda)


@router.get("/resumo", response_model=ResumoVendasResponse, dependencies=SOMENTE_GERENTE)
def resumo_vendas(
    db: DbSession,
    data_inicio: date | None = None,
    data_fim: date | None = None,
) -> ResumoVendasResponse:
    dados = venda_service.obter_resumo_vendas(
        db, data_inicio=data_inicio, data_fim=data_fim
    )
    return ResumoVendasResponse.model_validate(dados)


@router.get("", response_model=list[VendaResponse], dependencies=SOMENTE_GERENTE)
def listar_vendas(
    db: DbSession,
    data_inicio: date | None = None,
    data_fim: date | None = None,
    forma_pagamento: FormaPagamento | None = None,
    limite: Annotated[int, Query(ge=1, le=200)] = 100,
    codigo: Annotated[str | None, Query(max_length=20)] = None,
) -> list[VendaResponse]:
    vendas = venda_service.listar_vendas(
        db,
        data_inicio=data_inicio,
        data_fim=data_fim,
        forma_pagamento=forma_pagamento,
        limite=limite,
        codigo=codigo,
    )
    return [VendaResponse.model_validate(v) for v in vendas]


@router.get("/{venda_id}", response_model=VendaResponse, dependencies=SOMENTE_GERENTE)
def buscar_venda(venda_id: int, db: DbSession) -> VendaResponse:
    venda = venda_service.buscar_venda(db, venda_id)
    if not venda:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Venda não encontrada.",
        )
    return VendaResponse.model_validate(venda)


@router.post("/{venda_id}/cancelar", response_model=VendaResponse, dependencies=SOMENTE_GERENTE)
def cancelar_venda(
    venda_id: int,
    dados: VendaCancelamentoCreate,
    db: DbSession,
    usuario: UsuarioAtual,
) -> VendaResponse:
    try:
        venda = venda_service.cancelar_venda(
            db, venda_id=venda_id, usuario_id=usuario.id, motivo=dados.motivo
        )
    except ValueError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error
    # Fora do try: falha ao montar a resposta já é depois da gravação, não é recusa.
    return VendaResponse.model_validate(venda)


