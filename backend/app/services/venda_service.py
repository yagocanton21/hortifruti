from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.travas import TRAVA_LINHA
from app.config import get_settings
from app.models.caixa import StatusTurnoCaixa, TipoMovimentacaoCaixa, TurnoCaixa
from app.models.cliente import Cliente
from app.models.produto import Produto, UnidadeVenda
from app.models.usuario import PerfilUsuario, Usuario
from app.models.venda import FormaPagamento, ItemVenda, StatusVenda, Venda
from app.schemas.caixa import MovimentacaoCaixaCreate
from app.schemas.venda import ItemVendaCreate, VendaCreate
from app.services import auth_service, caixa_service, cliente_service, envio_service, estoque_service, promocao_service

CASAS_DECIMAIS = Decimal("0.01")


def arredondar_moeda(valor: Decimal) -> Decimal:
    return valor.quantize(CASAS_DECIMAIS, rounding=ROUND_HALF_UP)


TRAVA_NUMERO_VENDA = 74001


class PrecoDesatualizado(ValueError):
    """O preço mostrado na tela não é mais o preço vigente."""


def agora_local() -> datetime:
    return datetime.now(ZoneInfo(get_settings().fuso_horario))


def gerar_codigo_venda(db: Session) -> str:
    # Com vários caixas, um de cada vez numera; a trava solta no fim da transação.
    db.execute(select(func.pg_advisory_xact_lock(TRAVA_NUMERO_VENDA)))
    prefixo = f"V{agora_local():%Y%m%d}"
    total_hoje = db.scalar(
        select(func.count(Venda.id)).where(Venda.codigo_venda.like(f"{prefixo}%"))
    ) or 0
    return f"{prefixo}{total_hoje + 1:04d}"


def montar_item(db: Session, item: ItemVendaCreate) -> ItemVenda:
    """Monta o item usando apenas o cadastro como fonte de nome e preço."""
    produto = db.get(Produto, item.produto_id)
    if not produto or not produto.ativo:
        raise ValueError("Produto não encontrado ou inativo.")

    preco = promocao_service.obter_preco_promocional_ativo(db, produto.id)
    if preco is None:
        preco = produto.preco_atual
    if item.preco_unitario != preco:
        raise PrecoDesatualizado(f"O preço de {produto.nome} mudou para R$ {preco}. Confira a venda.")

    quantidade = item.quantidade_ou_peso
    if item.valor_etiqueta is not None:
        if produto.unidade_venda != UnidadeVenda.KG or preco <= 0:
            raise ValueError(f"{produto.nome} não aceita etiqueta de balança.")
        # O valor cobrado é o impresso na etiqueta; o peso é derivado dele.
        subtotal = item.valor_etiqueta
        quantidade = max(
            Decimal("0.001"), (subtotal / preco).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
        )
    else:
        if produto.unidade_venda == UnidadeVenda.UN and quantidade != quantidade.to_integral_value():
            raise ValueError(f"{produto.nome} é vendido por unidade inteira.")
        subtotal = arredondar_moeda(quantidade * preco)

    return ItemVenda(
        produto_id=produto.id,
        codigo_interno=produto.codigo_interno,
        nome=produto.nome,
        unidade_venda=produto.unidade_venda.value,
        quantidade_ou_peso=quantidade,
        preco_unitario=preco,
        subtotal=subtotal,
    )


class DescontoNaoAutorizado(ValueError):
    """Desconto acima do limite do operador e sem senha de gerente válida."""


def autorizar_desconto(
    db: Session, dados: VendaCreate, subtotal: Decimal, desconto: Decimal, usuario_id: int
) -> int | None:
    """Devolve o id do gerente que liberou, quando a liberação foi necessária."""
    usuario = db.get(Usuario, usuario_id)
    if usuario.perfil == PerfilUsuario.GERENTE:
        return None
    limite = arredondar_moeda(subtotal * usuario.desconto_maximo_percentual / 100)
    if desconto <= limite:
        return None

    mensagem = f"Desconto acima do seu limite de R$ {limite}. Peça a senha de um gerente."
    if not dados.autorizacao:
        raise DescontoNaoAutorizado(mensagem)
    try:
        gerente = auth_service.autenticar_usuario(
            db, dados.autorizacao.username.strip().lower(), dados.autorizacao.senha
        )
    except auth_service.LoginBloqueado as error:
        raise DescontoNaoAutorizado(str(error)) from error
    if not gerente or gerente.perfil != PerfilUsuario.GERENTE:
        raise DescontoNaoAutorizado("Usuário ou senha de gerente inválidos.")
    return gerente.id


def venda_ja_gravada(db: Session, dados: VendaCreate, usuario_id: int) -> Venda | None:
    try:
        venda_id = envio_service.ja_gravado(db, "venda", usuario_id, dados)
    except envio_service.EnvioRepetido as error:
        venda = db.get(Venda, error.registro_id)
        forma = venda.forma_pagamento.value.replace("_", " ")
        raise ValueError(
            f"Atenção: a venda {venda.codigo_venda} (R$ {venda.total}, {forma}) já tinha sido gravada. "
            "Use Cancelar Venda para limpar o carrinho. Se entraram itens novos, passe só eles."
        ) from error
    return db.get(Venda, venda_id) if venda_id else None


def registrar_venda(db: Session, dados: VendaCreate, usuario_id: int) -> Venda:
    """Grava venda, estoque e fiado em uma única transação: ou tudo, ou nada."""
    # Reenvio depois de a rede cair: devolve a venda já gravada, mesmo que o preço tenha mudado.
    if anterior := venda_ja_gravada(db, dados, usuario_id):
        return anterior
    itens_model = [montar_item(db, item) for item in dados.itens]
    subtotal = sum((item.subtotal for item in itens_model), Decimal("0.00"))

    desconto = arredondar_moeda(dados.desconto)
    if desconto > subtotal:
        raise ValueError("O desconto não pode ser maior que o subtotal da venda.")
    total = subtotal - desconto
    # Antes de qualquer gravação: a conferência de senha faz seu próprio commit.
    autorizado_por = autorizar_desconto(db, dados, subtotal, desconto, usuario_id)
    # A conferência de senha solta a trava do envio: confere de novo.
    if anterior := venda_ja_gravada(db, dados, usuario_id):
        return anterior

    troco = Decimal("0.00")
    if dados.forma_pagamento == FormaPagamento.FIADO:
        valor_pago = Decimal("0.00")
    elif dados.forma_pagamento == FormaPagamento.DINHEIRO:
        valor_pago = arredondar_moeda(dados.valor_pago)
        if valor_pago < total:
            raise ValueError(f"Valor pago (R$ {valor_pago}) é menor que o total da venda (R$ {total}).")
        troco = valor_pago - total
    else:
        # PIX e cartão cobram exatamente o total, sem troco.
        valor_pago = total

    turno_aberto = caixa_service.obter_turno_aberto(db, usuario_id)
    if not turno_aberto:
        raise ValueError("Abra o seu caixa antes de vender.")

    cliente = None
    if dados.forma_pagamento == FormaPagamento.FIADO:
        if not dados.cliente_id:
            raise ValueError("Para vendas na modalidade FIADO, é obrigatório selecionar um cliente cadastrado.")
        cliente = db.get(Cliente, dados.cliente_id, **TRAVA_LINHA)
        if not cliente:
            raise ValueError("Cliente informado não foi encontrado.")

    venda = Venda(
        codigo_venda=gerar_codigo_venda(db),
        subtotal=subtotal,
        desconto=desconto,
        total=total,
        forma_pagamento=dados.forma_pagamento,
        valor_pago=valor_pago,
        troco=troco,
        status=StatusVenda.FINALIZADA,
        usuario_id=usuario_id,
        desconto_autorizado_por_id=autorizado_por,
        turno_id=turno_aberto.id,
        cliente_id=cliente.id if cliente else None,
        itens=itens_model,
    )
    db.add(venda)
    db.flush()

    # Valida limite/cliente ativo; se falhar, nada é confirmado.
    if cliente:
        cliente_service.registrar_compra_fiado(db, cliente, venda.id, total)

    # Sempre na mesma ordem, para dois caixas não travarem um ao outro.
    for it in sorted(itens_model, key=lambda i: i.produto_id):
        estoque_service.registrar_baixa_venda(
            db=db,
            produto_id=it.produto_id,
            quantidade_ou_peso=it.quantidade_ou_peso,
            usuario_id=usuario_id,
            codigo_venda=venda.codigo_venda,
        )

    caixa_service.recalcular_totais_turno(db, turno_aberto)
    envio_service.anotar(db, "venda", usuario_id, dados, venda.id)

    db.commit()
    db.refresh(venda)
    return venda


def cancelar_venda(
    db: Session, venda_id: int, usuario_id: int, motivo: str
) -> Venda:
    venda = db.get(Venda, venda_id, **TRAVA_LINHA)
    if not venda:
        raise ValueError("Venda não encontrada.")
    if venda.status == StatusVenda.CANCELADA:
        raise ValueError("Esta venda já se encontra cancelada.")

    venda.status = StatusVenda.CANCELADA
    venda.cancelada_em = datetime.now(timezone.utc)
    venda.motivo_cancelamento = motivo.strip()
    venda.usuario_cancelamento_id = usuario_id
    db.flush()

    # Trava o caixa antes de cliente e produtos, mesma ordem da venda.
    turno = (
        db.get(TurnoCaixa, venda.turno_id, **TRAVA_LINHA) if venda.turno_id else None
    )

    if venda.forma_pagamento == FormaPagamento.FIADO and venda.cliente_id:
        cliente_service.estornar_compra_fiado(db, venda.cliente_id, venda.id, venda.total)

    for it in sorted(venda.itens, key=lambda i: i.produto_id or 0):
        estoque_service.registrar_estorno_venda(
            db=db,
            produto_id=it.produto_id,
            quantidade_ou_peso=it.quantidade_ou_peso,
            usuario_id=usuario_id,
            codigo_venda=venda.codigo_venda,
        )

    if turno and turno.status == StatusTurnoCaixa.ABERTO:
        caixa_service.recalcular_totais_turno(db, turno)
    elif turno and venda.forma_pagamento == FormaPagamento.DINHEIRO and venda.total > 0:
        # Turno já conferido não muda: a devolução sai de um caixa de hoje.
        atual = caixa_service.resolver_turno(db, usuario_id)
        if not atual:
            raise ValueError("Abra o seu caixa para devolver o dinheiro desta venda.")
        caixa_service.registrar_movimentacao(
            db,
            usuario_id,
            MovimentacaoCaixaCreate(
                tipo=TipoMovimentacaoCaixa.SANGRIA,
                valor=venda.total,
                motivo=f"Devolução da venda cancelada {venda.codigo_venda}",
            ),
            confirmar=False,
            turno=atual,
        )

    db.commit()
    db.refresh(venda)
    return venda


def filtrar_periodo(stmt, data_inicio: date | None, data_fim: date | None):
    """Datas são dias inteiros no fuso da loja (o dia final é incluído)."""
    fuso = ZoneInfo(get_settings().fuso_horario)
    if data_inicio:
        stmt = stmt.where(Venda.criado_em >= datetime.combine(data_inicio, time.min, fuso))
    if data_fim:
        stmt = stmt.where(Venda.criado_em < datetime.combine(data_fim + timedelta(days=1), time.min, fuso))
    return stmt


def listar_vendas(
    db: Session,
    data_inicio: date | None = None,
    data_fim: date | None = None,
    forma_pagamento: FormaPagamento | None = None,
    limite: int = 100,
    codigo: str | None = None,
) -> list[Venda]:
    stmt = select(Venda).order_by(Venda.criado_em.desc(), Venda.id.desc())

    stmt = filtrar_periodo(stmt, data_inicio, data_fim)
    if codigo and codigo.strip():
        # O operador costuma ter só o final do número impresso no cupom.
        stmt = stmt.where(Venda.codigo_venda.ilike(f"%{codigo.strip()}"))
    if forma_pagamento:
        stmt = stmt.where(Venda.forma_pagamento == forma_pagamento)

    return list(db.scalars(stmt.limit(limite)).all())


def obter_resumo_vendas(
    db: Session,
    data_inicio: date | None = None,
    data_fim: date | None = None,
) -> dict:
    stmt_ativas = select(Venda).where(Venda.status == StatusVenda.FINALIZADA)
    stmt_canc = select(func.count(Venda.id)).where(Venda.status == StatusVenda.CANCELADA)

    stmt_ativas = filtrar_periodo(stmt_ativas, data_inicio, data_fim)
    stmt_canc = filtrar_periodo(stmt_canc, data_inicio, data_fim)

    vendas = list(db.scalars(stmt_ativas).all())
    total_canceladas = db.scalar(stmt_canc) or 0

    total_faturado = Decimal("0.00")
    total_descontos = Decimal("0.00")
    total_dinheiro = Decimal("0.00")
    total_pix = Decimal("0.00")
    total_debito = Decimal("0.00")
    total_credito = Decimal("0.00")
    total_fiado = Decimal("0.00")

    for v in vendas:
        total_faturado += v.total
        total_descontos += v.desconto
        if v.forma_pagamento == FormaPagamento.DINHEIRO:
            total_dinheiro += v.total
        elif v.forma_pagamento == FormaPagamento.PIX:
            total_pix += v.total
        elif v.forma_pagamento == FormaPagamento.CARTAO_DEBITO:
            total_debito += v.total
        elif v.forma_pagamento == FormaPagamento.CARTAO_CREDITO:
            total_credito += v.total
        elif v.forma_pagamento == FormaPagamento.FIADO:
            total_fiado += v.total

    total_vendas = len(vendas)
    ticket_medio = (
        arredondar_moeda(total_faturado / Decimal(total_vendas))
        if total_vendas > 0
        else Decimal("0.00")
    )

    return {
        "total_faturado": total_faturado,
        "total_vendas": total_vendas,
        "ticket_medio": ticket_medio,
        "total_dinheiro": total_dinheiro,
        "total_pix": total_pix,
        "total_debito": total_debito,
        "total_credito": total_credito,
        "total_fiado": total_fiado,
        "total_descontos": total_descontos,
        "total_canceladas": total_canceladas,
    }


def buscar_venda(db: Session, venda_id: int) -> Venda | None:
    return db.get(Venda, venda_id)


