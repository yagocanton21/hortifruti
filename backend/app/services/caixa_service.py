from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.caixa import (
    MovimentacaoCaixa,
    StatusTurnoCaixa,
    TipoMovimentacaoCaixa,
    TurnoCaixa,
)
from app.models.cliente import RegistroFiado
from app.models.venda import FormaPagamento, StatusVenda, Venda
from app.services import envio_service
from app.schemas.caixa import (
    AberturaCaixaCreate,
    FechamentoCaixaCreate,
    MovimentacaoCaixaCreate,
)

CASAS_DECIMAIS = Decimal("0.01")


def arredondar_moeda(valor: Decimal) -> Decimal:
    return valor.quantize(CASAS_DECIMAIS, rounding=ROUND_HALF_UP)


def obter_turno_aberto(db: Session, usuario_id: int) -> TurnoCaixa | None:
    """Caixa aberto do usuário. A linha fica travada até o fim da transação."""
    return db.scalar(
        select(TurnoCaixa)
        .where(
            TurnoCaixa.status == StatusTurnoCaixa.ABERTO,
            TurnoCaixa.usuario_abertura_id == usuario_id,
        )
        .with_for_update(key_share=True)
    )


def listar_abertos(db: Session) -> list[TurnoCaixa]:
    turnos = list(
        db.scalars(
            select(TurnoCaixa)
            .where(TurnoCaixa.status == StatusTurnoCaixa.ABERTO)
            .order_by(TurnoCaixa.id)
            .with_for_update(key_share=True)
        ).all()
    )
    for turno in turnos:
        recalcular_totais_turno(db, turno)
    db.commit()
    return turnos


def resolver_turno(db: Session, usuario_id: int, turno_id: int | None = None) -> TurnoCaixa | None:
    """Em qual caixa entra ou sai o dinheiro de uma operação feita fora do PDV.

    O caixa indicado; senão o do próprio usuário; senão o único aberto na loja.
    Com vários abertos e nenhum indicado, devolve None.
    """
    abertos = select(TurnoCaixa).where(TurnoCaixa.status == StatusTurnoCaixa.ABERTO)
    if turno_id is not None:
        turno = db.scalar(abertos.where(TurnoCaixa.id == turno_id).with_for_update(key_share=True))
        if not turno:
            raise ValueError("O caixa escolhido não está aberto.")
        return turno
    proprio = obter_turno_aberto(db, usuario_id)
    if proprio:
        return proprio
    turnos = list(db.scalars(abertos.limit(2).with_for_update(key_share=True)).all())
    return turnos[0] if len(turnos) == 1 else None


def recalcular_totais_turno(db: Session, turno: TurnoCaixa) -> None:
    # 1. Soma suprimentos e sangrias
    suprimentos = db.scalar(
        select(func.coalesce(func.sum(MovimentacaoCaixa.valor), Decimal("0.00")))
        .where(
            MovimentacaoCaixa.turno_id == turno.id,
            MovimentacaoCaixa.tipo == TipoMovimentacaoCaixa.SUPRIMENTO,
        )
    ) or Decimal("0.00")

    sangrias = db.scalar(
        select(func.coalesce(func.sum(MovimentacaoCaixa.valor), Decimal("0.00")))
        .where(
            MovimentacaoCaixa.turno_id == turno.id,
            MovimentacaoCaixa.tipo == TipoMovimentacaoCaixa.SANGRIA,
        )
    ) or Decimal("0.00")

    # 2. Soma vendas por forma de pagamento
    vendas_base = select(Venda).where(
        Venda.turno_id == turno.id,
        Venda.status == StatusVenda.FINALIZADA,
    )

    tot_dinheiro = db.scalar(
        select(func.coalesce(func.sum(Venda.total), Decimal("0.00"))).where(
            Venda.turno_id == turno.id,
            Venda.status == StatusVenda.FINALIZADA,
            Venda.forma_pagamento == FormaPagamento.DINHEIRO,
        )
    ) or Decimal("0.00")

    tot_pix = db.scalar(
        select(func.coalesce(func.sum(Venda.total), Decimal("0.00"))).where(
            Venda.turno_id == turno.id,
            Venda.status == StatusVenda.FINALIZADA,
            Venda.forma_pagamento == FormaPagamento.PIX,
        )
    ) or Decimal("0.00")

    tot_debito = db.scalar(
        select(func.coalesce(func.sum(Venda.total), Decimal("0.00"))).where(
            Venda.turno_id == turno.id,
            Venda.status == StatusVenda.FINALIZADA,
            Venda.forma_pagamento == FormaPagamento.CARTAO_DEBITO,
        )
    ) or Decimal("0.00")

    tot_credito = db.scalar(
        select(func.coalesce(func.sum(Venda.total), Decimal("0.00"))).where(
            Venda.turno_id == turno.id,
            Venda.status == StatusVenda.FINALIZADA,
            Venda.forma_pagamento == FormaPagamento.CARTAO_CREDITO,
        )
    ) or Decimal("0.00")

    turno.total_suprimentos = arredondar_moeda(suprimentos)
    turno.total_sangrias = arredondar_moeda(sangrias)
    turno.total_dinheiro = arredondar_moeda(tot_dinheiro)
    turno.total_pix = arredondar_moeda(tot_pix)
    turno.total_debito = arredondar_moeda(tot_debito)
    turno.total_credito = arredondar_moeda(tot_credito)

    recebido = dict(
        db.execute(
            select(RegistroFiado.forma_pagamento, func.sum(RegistroFiado.valor))
            .where(RegistroFiado.turno_id == turno.id)
            .group_by(RegistroFiado.forma_pagamento)
        ).all()
    )
    zero = Decimal("0.00")
    turno.total_fiado_pix = recebido.get("PIX", zero)
    turno.total_fiado_debito = recebido.get("CARTAO_DEBITO", zero)
    turno.total_fiado_credito = recebido.get("CARTAO_CREDITO", zero)

    turno.total_vendas = arredondar_moeda(
        tot_dinheiro + tot_pix + tot_debito + tot_credito
    )

    # Esperado na gaveta: Fundo Inicial + Vendas Dinheiro + Suprimentos - Sangrias
    turno.saldo_esperado_gaveta = arredondar_moeda(
        turno.saldo_inicial + turno.total_dinheiro + turno.total_suprimentos - turno.total_sangrias
    )


def obter_status_caixa(db: Session, usuario_id: int) -> dict:
    turno = obter_turno_aberto(db, usuario_id)
    if not turno:
        return {
            "aberto": False,
            "turno": None,
            "saldo_atual_gaveta": Decimal("0.00"),
            "total_clientes_atendidos": 0,
        }

    recalcular_totais_turno(db, turno)
    db.commit()

    total_clientes = db.scalar(
        select(func.count(Venda.id)).where(
            Venda.turno_id == turno.id,
            Venda.status == StatusVenda.FINALIZADA,
        )
    ) or 0

    return {
        "aberto": True,
        "turno": turno,
        "saldo_atual_gaveta": turno.saldo_esperado_gaveta,
        "total_clientes_atendidos": total_clientes,
    }


def abrir_caixa(db: Session, usuario_id: int, dados: AberturaCaixaCreate) -> TurnoCaixa:
    if obter_turno_aberto(db, usuario_id):
        raise ValueError("Você já tem um caixa aberto. Feche-o antes de abrir outro.")

    saldo_inicial = arredondar_moeda(dados.saldo_inicial)

    novo_turno = TurnoCaixa(
        usuario_abertura_id=usuario_id,
        status=StatusTurnoCaixa.ABERTO,
        saldo_inicial=saldo_inicial,
        saldo_esperado_gaveta=saldo_inicial,
    )
    db.add(novo_turno)
    db.commit()
    db.refresh(novo_turno)
    return novo_turno


def registrar_movimentacao(
    db: Session,
    usuario_id: int,
    dados: MovimentacaoCaixaCreate,
    confirmar: bool = True,
    turno: TurnoCaixa | None = None,
) -> MovimentacaoCaixa:
    if anterior := envio_service.ja_gravado(db, "caixa", usuario_id, dados):
        return db.get(MovimentacaoCaixa, anterior)

    turno = turno or obter_turno_aberto(db, usuario_id)
    if not turno:
        raise ValueError("Não há nenhum caixa aberto para registrar movimentação.")

    recalcular_totais_turno(db, turno)
    valor = arredondar_moeda(dados.valor)

    if dados.tipo == TipoMovimentacaoCaixa.SANGRIA:
        if valor > turno.saldo_esperado_gaveta:
            raise ValueError(
                f"Valor da sangria (R$ {valor}) é maior que o dinheiro disponível na gaveta (R$ {turno.saldo_esperado_gaveta})."
            )

    movimentacao = MovimentacaoCaixa(
        turno_id=turno.id,
        usuario_id=usuario_id,
        tipo=dados.tipo,
        valor=valor,
        motivo=dados.motivo.strip(),
    )
    db.add(movimentacao)
    db.flush()
    recalcular_totais_turno(db, turno)
    if not confirmar:
        db.flush()
        return movimentacao
    envio_service.anotar(db, "caixa", usuario_id, dados, movimentacao.id)
    db.commit()
    db.refresh(movimentacao)
    return movimentacao


def fechar_caixa(
    db: Session,
    usuario_id: int,
    dados: FechamentoCaixaCreate,
    turno_id: int | None = None,
) -> TurnoCaixa:
    """Fecha o próprio caixa ou, quando o gerente indica, o de outro operador."""
    turno = (
        resolver_turno(db, usuario_id, turno_id)
        if turno_id is not None
        else obter_turno_aberto(db, usuario_id)
    )
    if not turno:
        raise ValueError("Não há nenhum caixa aberto para fechar.")

    recalcular_totais_turno(db, turno)

    saldo_informado = arredondar_moeda(dados.saldo_informado_gaveta)
    diferenca = arredondar_moeda(saldo_informado - turno.saldo_esperado_gaveta)

    turno.status = StatusTurnoCaixa.FECHADO
    turno.usuario_fechamento_id = usuario_id
    turno.fechado_em = datetime.now(timezone.utc)
    turno.saldo_informado_gaveta = saldo_informado
    turno.diferenca_gaveta = diferenca
    turno.observacoes = dados.observacoes.strip() if dados.observacoes else None

    db.commit()
    db.refresh(turno)
    return turno


def buscar_turno_por_id(db: Session, turno_id: int) -> TurnoCaixa | None:
    return db.scalar(select(TurnoCaixa).where(TurnoCaixa.id == turno_id))
