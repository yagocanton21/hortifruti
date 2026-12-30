import hashlib

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.envio import Envio

TRAVA_ENVIO = 74002


class EnvioRepetido(ValueError):
    """A chave já foi usada em uma operação com outro conteúdo."""

    def __init__(self, registro_id: int):
        super().__init__("Este envio já foi gravado com outros dados. Confira antes de repetir.")
        self.registro_id = registro_id


def _resumo(operacao: str, usuario_id: int, dados: BaseModel) -> str:
    conteudo = dados.model_dump_json(exclude={"chave_envio", "autorizacao"})
    return hashlib.sha256(f"{operacao}:{usuario_id}:{conteudo}".encode()).hexdigest()


def ja_gravado(db: Session, operacao: str, usuario_id: int, dados: BaseModel) -> int | None:
    """Id do registro criado por um envio anterior igual, ou None se é novo.

    A trava dura até o fim da transação: dois pedidos iguais simultâneos entram um de cada vez.
    """
    if not dados.chave_envio:
        return None
    db.execute(select(func.pg_advisory_xact_lock(TRAVA_ENVIO, func.hashtext(dados.chave_envio))))
    envio = db.get(Envio, dados.chave_envio, populate_existing=True)
    if not envio:
        return None
    if envio.resumo != _resumo(operacao, usuario_id, dados):
        raise EnvioRepetido(envio.registro_id)
    return envio.registro_id


def anotar(db: Session, operacao: str, usuario_id: int, dados: BaseModel, registro_id: int) -> None:
    """Deve entrar no mesmo commit da operação."""
    if dados.chave_envio:
        db.add(Envio(chave=dados.chave_envio, resumo=_resumo(operacao, usuario_id, dados), registro_id=registro_id))
