import logging
import secrets
from datetime import datetime, timedelta, timezone
import bcrypt
import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.usuario import PerfilUsuario, Usuario
from app.schemas.usuario import UsuarioCreate

settings = get_settings()
logger = logging.getLogger("uvicorn.error")


def gerar_hash_senha(senha: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(senha.encode("utf-8"), salt).decode("utf-8")


def verificar_senha(senha: str, senha_hash: str) -> bool:
    try:
        return bcrypt.checkpw(senha.encode("utf-8"), senha_hash.encode("utf-8"))
    except Exception:
        return False


def criar_token_acesso(usuario: Usuario) -> str:
    expiracao = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {
        "sub": str(usuario.id),
        "username": usuario.username,
        "perfil": usuario.perfil.value,
        "exp": expiracao,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decodificar_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError:
        return None


MAX_TENTATIVAS = 5
MINUTOS_BLOQUEIO = 5


class LoginBloqueado(Exception):
    pass


def autenticar_usuario(db: Session, username: str, senha: str) -> Usuario | None:
    """Confere a senha. Depois de várias falhas seguidas o usuário fica bloqueado."""
    stmt = (
        select(Usuario)
        .where(Usuario.username == username, Usuario.ativo.is_(True))
        .with_for_update()
    )
    usuario = db.execute(stmt).scalar_one_or_none()
    if not usuario:
        return None

    agora = datetime.now(timezone.utc)
    if usuario.bloqueado_ate and usuario.bloqueado_ate > agora:
        restante = int((usuario.bloqueado_ate - agora).total_seconds() // 60) + 1
        db.commit()
        raise LoginBloqueado(f"Muitas tentativas. Tente de novo em {restante} min.")

    if not verificar_senha(senha, usuario.senha_hash):
        usuario.tentativas_falhas += 1
        if usuario.tentativas_falhas >= MAX_TENTATIVAS:
            usuario.tentativas_falhas = 0
            usuario.bloqueado_ate = agora + timedelta(minutes=MINUTOS_BLOQUEIO)
            logger.warning("SEGURANCA: usuario '%s' bloqueado por excesso de tentativas.", usuario.username)
        db.commit()
        return None

    usuario.tentativas_falhas = 0
    usuario.bloqueado_ate = None
    db.commit()
    return usuario


def buscar_usuario_por_id(db: Session, usuario_id: int) -> Usuario | None:
    return db.get(Usuario, usuario_id)


def buscar_usuario_por_username(db: Session, username: str) -> Usuario | None:
    stmt = select(Usuario).where(Usuario.username == username)
    return db.execute(stmt).scalar_one_or_none()


def criar_usuario(db: Session, dados: UsuarioCreate) -> Usuario:
    usuario = Usuario(
        nome=dados.nome.strip(),
        username=dados.username.strip().lower(),
        senha_hash=gerar_hash_senha(dados.senha),
        perfil=dados.perfil,
        ativo=dados.ativo,
        desconto_maximo_percentual=dados.desconto_maximo_percentual,
    )
    db.add(usuario)
    db.commit()
    db.refresh(usuario)
    return usuario


def listar_usuarios(db: Session) -> list[Usuario]:
    return list(db.scalars(select(Usuario).order_by(Usuario.id.asc())).all())


def atualizar_usuario(db: Session, usuario_id: int, dados) -> Usuario | None:
    usuario = buscar_usuario_por_id(db, usuario_id)
    if not usuario:
        return None

    if dados.nome is not None:
        usuario.nome = dados.nome.strip()
    if dados.perfil is not None:
        usuario.perfil = dados.perfil
    if dados.ativo is not None:
        usuario.ativo = dados.ativo
    if dados.desconto_maximo_percentual is not None:
        usuario.desconto_maximo_percentual = dados.desconto_maximo_percentual
    if dados.senha is not None and dados.senha.strip():
        usuario.senha_hash = gerar_hash_senha(dados.senha.strip())
        # Trocar a senha também destrava o acesso.
        usuario.tentativas_falhas = 0
        usuario.bloqueado_ate = None

    db.commit()
    db.refresh(usuario)
    return usuario


def garantir_usuarios_iniciais(db: Session) -> None:
    """Cria o gerente no primeiro uso e avisa se ainda existirem senhas padrão."""
    admin = buscar_usuario_por_username(db, "admin")
    if not admin:
        senha = settings.admin_senha_inicial or secrets.token_urlsafe(9)
        criar_usuario(
            db,
            UsuarioCreate.model_construct(
                nome="Administrador Gerente",
                username="admin",
                senha=senha,
                perfil=PerfilUsuario.GERENTE,
                ativo=True,
            ),
        )
        if not settings.admin_senha_inicial:
            logger.warning("PRIMEIRO ACESSO -> usuario: admin | senha: %s (troque após entrar)", senha)

    if settings.operador_senha_inicial and not buscar_usuario_por_username(db, "caixa"):
        criar_usuario(
            db,
            UsuarioCreate.model_construct(
                nome="Operador Caixa",
                username="caixa",
                senha=settings.operador_senha_inicial,
                perfil=PerfilUsuario.OPERADOR,
                ativo=True,
            ),
        )

    for username, senha_padrao in (("admin", "admin"), ("caixa", "123")):
        usuario = buscar_usuario_por_username(db, username)
        if usuario and usuario.ativo and verificar_senha(senha_padrao, usuario.senha_hash):
            logger.warning("SEGURANCA: o usuario '%s' ainda usa a senha padrao. Troque agora.", username)
