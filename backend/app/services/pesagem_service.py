from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.etiqueta import Embalagem
from app.models.pesagem import Pesagem, StatusPesagem
from app.models.produto import Produto, UnidadeVenda
from app.schemas.pesagem import (
    CalculoPesagemRequest,
    CalculoPesagemResponse,
    PesagemResponse,
)
from app.services import promocao_service


CENTAVOS = Decimal("0.01")


def gerar_ean13(codigo_interno: str, total: Decimal) -> str | None:
    """Mesmo padrão lido pelo caixa: 2 + código (4) + valor em centavos (6) + 0 + dígito.

    Só é possível para código interno numérico de até 4 dígitos.
    """
    if not (codigo_interno.isascii() and codigo_interno.isdigit() and len(codigo_interno) <= 4):
        return None
    centavos = int(total * 100)
    if not 0 < centavos <= 999_999:
        return None
    base = f"2{codigo_interno.zfill(4)}{centavos:06d}0"
    soma = sum(int(digito) * (3 if posicao % 2 else 1) for posicao, digito in enumerate(base))
    return f"{base}{(10 - soma % 10) % 10}"


def calcular_pesagem(
    produto: Produto,
    peso_kg: Decimal,
    preco_kg: Decimal | None = None,
    embalagem: Embalagem | None = None,
) -> CalculoPesagemResponse:
    if not produto.ativo:
        raise ValueError("Produto inativo não pode ser usado em uma pesagem.")
    if produto.unidade_venda != UnidadeVenda.KG:
        raise ValueError("Somente produtos vendidos por KG podem ser pesados.")

    tara = embalagem.tara_kg if embalagem else Decimal("0.000")
    liquido = peso_kg - tara
    if liquido <= 0:
        raise ValueError("O peso precisa ser maior que a tara da embalagem.")

    preco = produto.preco_atual if preco_kg is None else preco_kg
    total = (liquido * preco).quantize(CENTAVOS, rounding=ROUND_HALF_UP)
    return CalculoPesagemResponse(
        produto_id=produto.id,
        codigo_interno=produto.codigo_interno,
        produto_nome=produto.nome,
        peso_kg=liquido,
        preco_kg=preco,
        total=total,
        tara_kg=tara,
        embalagem_nome=embalagem.nome if embalagem else None,
    )


def calcular_com_cadastro(
    db: Session, produto: Produto, dados: CalculoPesagemRequest
) -> CalculoPesagemResponse:
    """Aplica o preço vigente (com promoção) e a tara cadastrada."""
    embalagem = None
    if dados.embalagem_id is not None:
        embalagem = db.get(Embalagem, dados.embalagem_id)
        if not embalagem:
            raise ValueError("Embalagem não encontrada.")
    promocional = promocao_service.obter_preco_promocional_ativo(db, produto.id)
    return calcular_pesagem(produto, dados.peso_kg, promocional, embalagem)


def registrar_pesagem(
    db: Session,
    produto: Produto,
    dados: CalculoPesagemRequest,
) -> PesagemResponse:
    calculo = calcular_com_cadastro(db, produto, dados)
    hoje = datetime.now(ZoneInfo(get_settings().fuso_horario)).date()
    if dados.validade and dados.validade < hoje:
        raise ValueError("A validade não pode ser anterior a hoje.")

    textos = {
        campo: (getattr(dados, campo) or "").strip() or None
        for campo in ("lote", "origem", "conservacao")
    }
    pesagem = Pesagem(
        **calculo.model_dump(),
        **textos,
        validade=dados.validade,
        codigo_barras=gerar_ean13(calculo.codigo_interno, calculo.total),
    )
    db.add(pesagem)
    db.commit()
    db.refresh(pesagem)
    return PesagemResponse.model_validate(pesagem)


def buscar_pesagem(db: Session, pesagem_id: int) -> Pesagem | None:
    return db.get(Pesagem, pesagem_id)


def cancelar_pesagem(db: Session, pesagem: Pesagem) -> Pesagem:
    if pesagem.status != StatusPesagem.PENDENTE:
        raise ValueError("Somente uma pesagem pendente pode ser cancelada.")
    pesagem.status = StatusPesagem.CANCELADA
    db.commit()
    db.refresh(pesagem)
    return pesagem
