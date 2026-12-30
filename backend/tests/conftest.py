import os

# Precisa vir antes de importar a aplicação (as configurações são cacheadas).
for nome, valor in (
    ("JWT_SECRET", "segredo-exclusivo-dos-testes-0123456789"),
    ("ADMIN_SENHA_INICIAL", "admin"),
    ("OPERADOR_SENHA_INICIAL", "123"),
):
    # O Docker Compose define estas variáveis vazias; vazio também conta como ausente.
    os.environ[nome] = os.environ.get(nome) or valor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.database import engine, get_db
from app.main import app


@pytest.fixture
def db_session():
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(db_session: Session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        # Por padrão os testes usam o gerente logado; para testar anônimo, remova o header.
        token = test_client.post(
            "/api/auth/login", json={"username": "admin", "senha": "admin"}
        ).json()["access_token"]
        test_client.headers["Authorization"] = f"Bearer {token}"
        yield test_client
    app.dependency_overrides.clear()



@pytest.fixture
def item(client):
    """Cadastra o produto (se preciso) e devolve um item de venda."""

    def criar(codigo, preco, quantidade="1.000", unidade="UN"):
        # Vender exige caixa aberto: abre o do gerente e o do operador, se preciso.
        for usuario, senha in (("admin", "admin"), ("caixa", "123")):
            login = client.post("/api/auth/login", json={"username": usuario, "senha": senha})
            if login.status_code == 200:
                headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
                if not client.get("/api/caixa/status", headers=headers).json()["aberto"]:
                    client.post("/api/caixa/abrir", json={"saldo_inicial": "100.00"}, headers=headers)
        achados = client.get("/api/produtos", params={"pesquisa": codigo}).json()
        produto = next((p for p in achados if p["codigo_interno"] == codigo), None)
        if not produto:
            produto = client.post(
                "/api/produtos",
                json={"codigo_interno": codigo, "nome": f"Produto {codigo}",
                      "unidade_venda": unidade, "preco_atual": preco},
            ).json()
        return {"produto_id": produto["id"], "quantidade_ou_peso": quantidade, "preco_unitario": preco}

    return criar


@pytest.fixture
def caixa_aberto(client):
    resposta = client.post("/api/caixa/abrir", json={"saldo_inicial": "100.00"})
    assert resposta.status_code == 201, resposta.text
    return resposta.json()
