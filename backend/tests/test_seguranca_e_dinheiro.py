from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

import jwt
import pytest


def vender(client, itens, forma="PIX", **extra):
    dados = {"forma_pagamento": forma, "valor_pago": "0.00", "itens": itens, **extra}
    return client.post("/api/vendas", json=dados)


def estoque(client, produto_id):
    return Decimal(client.get(f"/api/produtos/{produto_id}").json() and next(
        i for i in client.get("/api/estoque").json() if i["id"] == produto_id
    )["estoque_atual"])


def token(client, usuario, senha):
    r = client.post("/api/auth/login", json={"username": usuario, "senha": senha})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.mark.parametrize("metodo,url", [
    ("get", "/api/produtos"), ("post", "/api/produtos"), ("patch", "/api/produtos/1"),
    ("get", "/api/vendas"), ("post", "/api/vendas"), ("get", "/api/vendas/resumo"),
    ("get", "/api/clientes"), ("get", "/api/clientes/1/extrato"), ("get", "/api/caixa/status"),
    ("get", "/api/caixa/relatorio/1"), ("get", "/api/promocoes"), ("post", "/api/pesagens"),
])
def test_anonimo_e_bloqueado(client, metodo, url):
    del client.headers["Authorization"]
    assert getattr(client, metodo)(url).status_code == 401


def test_token_com_segredo_antigo_publico_e_recusado(client):
    falso = jwt.encode(
        {"sub": "1", "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
        "hortifruti_super_secret_jwt_key_2026", algorithm="HS256",
    )
    r = client.get("/api/auth/usuarios", headers={"Authorization": f"Bearer {falso}"})
    assert r.status_code == 401


def test_operador_vende_mas_nao_muda_preco_nem_cancela(client, item):
    it = item("OP1", "10.00")
    operador = token(client, "caixa", "123")
    venda = client.post("/api/vendas", headers=operador,
                        json={"forma_pagamento": "PIX", "valor_pago": "0", "itens": [it]})
    assert venda.status_code == 201
    assert client.patch(f"/api/produtos/{it['produto_id']}", headers=operador,
                        json={"preco_atual": "0.01"}).status_code == 403
    assert client.post(f"/api/vendas/{venda.json()['id']}/cancelar", headers=operador,
                       json={"motivo": "teste"}).status_code == 403


def test_preco_forjado_e_recusado(client, item):
    it = item("PF1", "10.00")
    r = vender(client, [{**it, "preco_unitario": "0.01"}])
    assert r.status_code == 409
    assert client.get("/api/vendas").json() == []


def test_promocao_define_o_preco(client, item):
    it = item("PR1", "10.00")
    client.post("/api/promocoes", json={"nome": "Oferta", "produto_id": it["produto_id"], "preco_promocional": "7.00"})
    assert vender(client, [it]).status_code == 409
    r = vender(client, [{**it, "preco_unitario": "7.00"}])
    assert r.status_code == 201 and r.json()["total"] == "7.00"


def test_etiqueta_cobra_o_valor_impresso(client, item):
    it = item("ET1", "39.90", unidade="KG")
    r = vender(client, [{**it, "quantidade_ou_peso": "0.026", "valor_etiqueta": "1.02"}])
    assert r.status_code == 201, r.text
    assert r.json()["total"] == "1.02" and r.json()["valor_pago"] == "1.02"


def test_pix_com_desconto_nao_gera_troco(client, item):
    r = vender(client, [item("DE1", "10.00")], desconto="2.00", valor_pago="10.00").json()
    assert (r["total"], r["valor_pago"], r["troco"]) == ("8.00", "8.00", "0.00")


def test_fiado_acima_do_limite_nao_grava_nada(client, item):
    it = item("FI1", "10.00")
    antes = estoque(client, it["produto_id"])
    c = client.post("/api/clientes", json={"nome": "Limite Baixo", "limite_credito": "5.00"}).json()
    assert vender(client, [it], "FIADO", cliente_id=c["id"]).status_code == 422
    assert client.get("/api/vendas").json() == []
    assert estoque(client, it["produto_id"]) == antes


def test_fiado_no_pix_nao_entra_na_gaveta(client, item, caixa_aberto):
    c = client.post("/api/clientes", json={"nome": "Paga Pix"}).json()
    vender(client, [item("FP1", "10.00")], "FIADO", cliente_id=c["id"])
    r = client.post(f"/api/clientes/{c['id']}/pagamento", json={"valor": "10.00", "forma_pagamento": "PIX"})
    assert r.status_code == 200 and r.json()["saldo_posterior"] == "0.00"
    assert client.get("/api/caixa/status").json()["saldo_atual_gaveta"] == "100.00"


def test_dinheiro_de_fiado_exige_caixa_aberto(client, item):
    c = client.post("/api/clientes", json={"nome": "Sem Caixa"}).json()
    vender(client, [item("SC1", "10.00")], "FIADO", cliente_id=c["id"])
    client.post("/api/caixa/fechar", json={"saldo_informado_gaveta": "100.00"})
    operador = token(client, "caixa", "123")
    client.post("/api/caixa/fechar", json={"saldo_informado_gaveta": "100.00"}, headers=operador)
    r = client.post(f"/api/clientes/{c['id']}/pagamento", json={"valor": "10.00"})
    assert r.status_code == 400
    assert client.get(f"/api/clientes/{c['id']}").json()["saldo_devedor"] == "10.00"


def test_cancelar_fiado_ja_pago_vira_credito(client, item):
    c = client.post("/api/clientes", json={"nome": "Credito"}).json()
    venda = vender(client, [item("CR1", "10.00")], "FIADO", cliente_id=c["id"]).json()
    client.post(f"/api/clientes/{c['id']}/pagamento", json={"valor": "10.00", "forma_pagamento": "PIX"})
    client.post(f"/api/vendas/{venda['id']}/cancelar", json={"motivo": "devolveu"})
    assert client.get(f"/api/clientes/{c['id']}").json()["saldo_devedor"] == "-10.00"


def test_cancelar_dinheiro_de_turno_fechado_sai_do_caixa_atual(client, item, caixa_aberto):
    venda = vender(client, [item("TF1", "10.00")], "DINHEIRO", valor_pago="10.00").json()
    client.post("/api/caixa/fechar", json={"saldo_informado_gaveta": "110.00"})
    operador = token(client, "caixa", "123")  # sem nenhum caixa aberto na loja
    client.post("/api/caixa/fechar", json={"saldo_informado_gaveta": "100.00"}, headers=operador)
    url = f"/api/vendas/{venda['id']}/cancelar"
    assert client.post(url, json={"motivo": "devolveu"}).status_code == 400
    client.post("/api/caixa/abrir", json={"saldo_inicial": "50.00"})
    assert client.post(url, json={"motivo": "devolveu"}).status_code == 200
    assert client.get("/api/caixa/status").json()["saldo_atual_gaveta"] == "40.00"
    antigo = client.get(f"/api/caixa/relatorio/{caixa_aberto['id']}").json()
    assert antigo["total_dinheiro"] == "10.00" and antigo["diferenca_gaveta"] == "0.00"


def test_relatorio_inclui_o_dia_final(client, item):
    vender(client, [item("RL1", "10.00")])
    hoje = datetime.now(ZoneInfo("America/Sao_Paulo")).date().isoformat()
    filtro = {"data_inicio": hoje, "data_fim": hoje}
    assert client.get("/api/vendas/resumo", params=filtro).json()["total_vendas"] == 1
    assert len(client.get("/api/vendas", params=filtro).json()) == 1


def test_balanco_aceita_zero_mas_entrada_nao(client, item):
    pid = item("ZE1", "10.00")["produto_id"]
    mov = {"produto_id": pid, "quantidade": "0"}
    assert client.post("/api/estoque/movimentacao", json={**mov, "tipo": "AJUSTE"}).status_code == 201
    assert client.post("/api/estoque/movimentacao", json={**mov, "tipo": "ENTRADA"}).status_code == 422


def ean_valido(codigo):
    soma = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(codigo))
    return len(codigo) == 13 and soma % 10 == 0


def test_etiqueta_desconta_tara_e_gera_ean13(client, item):
    pid = item("1001", "10.00", unidade="KG")["produto_id"]
    emb = client.post("/api/embalagens", json={"nome": "Bandeja", "tara_kg": "0.020"}).json()
    r = client.post("/api/pesagens", json={
        "produto_id": pid, "peso_kg": "1.020", "embalagem_id": emb["id"],
        "lote": " L1 ", "origem": "Sítio Boa Vista", "validade": "2099-01-31",
    })
    assert r.status_code == 201, r.text
    p = r.json()
    assert (p["peso_kg"], p["tara_kg"], p["total"], p["lote"]) == ("1.000", "0.020", "10.00", "L1")
    assert ean_valido(p["codigo_barras"]) and p["codigo_barras"].startswith("210010010000")


def test_etiqueta_usa_preco_promocional(client, item):
    pid = item("1002", "10.00", unidade="KG")["produto_id"]
    client.post("/api/promocoes", json={"nome": "Feira", "produto_id": pid, "preco_promocional": "8.00"})
    p = client.post("/api/pesagens", json={"produto_id": pid, "peso_kg": "1.000"}).json()
    assert p["total"] == "8.00"


def test_etiqueta_recusa_tara_maior_que_peso_e_validade_vencida(client, item):
    pid = item("1003", "10.00", unidade="KG")["produto_id"]
    emb = client.post("/api/embalagens", json={"nome": "Caixa", "tara_kg": "0.500"}).json()
    base = {"produto_id": pid, "peso_kg": "0.400"}
    assert client.post("/api/pesagens", json={**base, "embalagem_id": emb["id"]}).status_code == 422
    assert client.post("/api/pesagens", json={**base, "validade": "2000-01-01"}).status_code == 422


def test_dados_da_loja_e_embalagens_somente_gerente(client):
    operador = token(client, "caixa", "123")
    assert client.put("/api/loja", json={"nome": "Loja"}, headers=operador).status_code == 403
    assert client.post("/api/embalagens", json={"nome": "X1", "tara_kg": "0.01"}, headers=operador).status_code == 403
    assert client.put("/api/loja", json={"nome": "Horta", "cnpj": "00.000.000/0001-00"}).status_code == 200
    assert client.get("/api/loja", headers=operador).json()["nome"] == "Horta"


def test_precos_em_lote_grava_tudo_e_registra_historico(client, item):
    a = item("LT1", "10.00")["produto_id"]
    b = item("LT2", "5.00")["produto_id"]
    r = client.post("/api/produtos/precos-em-lote", json={"itens": [
        {"produto_id": a, "preco_anterior": "10.00", "preco_novo": "11.50"},
        {"produto_id": b, "preco_anterior": "5.00", "preco_novo": "5.00"},
    ]})
    assert r.status_code == 200 and r.json() == {"alterados": 1}
    assert client.get(f"/api/produtos/{a}").json()["preco_atual"] == "11.50"
    assert client.get(f"/api/produtos/{a}/historico-precos").json()["total"] == 2
    assert client.get(f"/api/produtos/{b}/historico-precos").json()["total"] == 1


def test_precos_em_lote_e_tudo_ou_nada(client, item):
    a = item("LT3", "10.00")["produto_id"]
    b = item("LT4", "5.00")["produto_id"]
    r = client.post("/api/produtos/precos-em-lote", json={"itens": [
        {"produto_id": a, "preco_anterior": "10.00", "preco_novo": "12.00"},
        {"produto_id": b, "preco_anterior": "4.00", "preco_novo": "6.00"},
    ]})
    assert r.status_code == 409
    assert client.get(f"/api/produtos/{a}").json()["preco_atual"] == "10.00"


def test_precos_em_lote_somente_gerente_e_sem_preco_zero(client, item):
    a = item("LT5", "10.00")["produto_id"]
    lote = {"itens": [{"produto_id": a, "preco_anterior": "10.00", "preco_novo": "0"}]}
    assert client.post("/api/produtos/precos-em-lote", json=lote).status_code == 422
    lote["itens"][0]["preco_novo"] = "1.00"
    operador = token(client, "caixa", "123")
    assert client.post("/api/produtos/precos-em-lote", json=lote, headers=operador).status_code == 403


def test_login_bloqueia_apos_cinco_erros_e_gerente_destrava(client):
    errado = {"username": "caixa", "senha": "errada"}
    for _ in range(5):
        assert client.post("/api/auth/login", json=errado).status_code == 401
    certo = {"username": "caixa", "senha": "123"}
    assert client.post("/api/auth/login", json=certo).status_code == 429
    uid = next(u["id"] for u in client.get("/api/auth/usuarios").json() if u["username"] == "caixa")
    client.patch(f"/api/auth/usuarios/{uid}", json={"senha": "novasenha"})
    assert client.post("/api/auth/login", json={"username": "caixa", "senha": "novasenha"}).status_code == 200


def test_desconto_acima_do_limite_exige_gerente(client, item):
    it = item("DL1", "100.00")
    operador = token(client, "caixa", "123")

    def tentar(desconto, **extra):
        return client.post("/api/vendas", headers=operador, json={
            "forma_pagamento": "PIX", "valor_pago": "0", "itens": [it], "desconto": desconto, **extra})

    assert tentar("5.00").status_code == 201  # dentro dos 5% padrão
    assert tentar("5.01").status_code == 403
    assert tentar("50.00", autorizacao={"username": "admin", "senha": "errada"}).status_code == 403
    assert tentar("50.00", autorizacao={"username": "caixa", "senha": "123"}).status_code == 403
    assert len(client.get("/api/vendas").json()) == 1
    r = tentar("50.00", autorizacao={"username": "admin", "senha": "admin"})
    assert r.status_code == 201 and r.json()["total"] == "50.00"


def test_gerente_nao_tem_limite_de_desconto(client, item):
    assert vender(client, [item("DL2", "10.00")], desconto="10.00").status_code == 201


def test_fiado_eletronico_aparece_no_fechamento(client, item, caixa_aberto):
    c = client.post("/api/clientes", json={"nome": "Fecha"}).json()
    vender(client, [item("FF1", "30.00")], "FIADO", cliente_id=c["id"])
    url = f"/api/clientes/{c['id']}/pagamento"
    client.post(url, json={"valor": "10.00", "forma_pagamento": "PIX"})
    client.post(url, json={"valor": "5.00", "forma_pagamento": "CARTAO_DEBITO"})
    client.post(url, json={"valor": "4.00"})
    turno = client.post("/api/caixa/fechar", json={"saldo_informado_gaveta": "104.00"}).json()
    assert (turno["total_fiado_pix"], turno["total_fiado_debito"], turno["total_fiado_credito"]) == ("10.00", "5.00", "0.00")
    assert turno["saldo_esperado_gaveta"] == "104.00"


def test_operador_pode_pesar(client, item):
    it = item("1009", "10.00", unidade="KG")
    r = client.post("/api/pesagens", headers=token(client, "caixa", "123"),
                    json={"produto_id": it["produto_id"], "peso_kg": "1.000"})
    assert r.status_code == 201


def test_cada_operador_tem_o_seu_caixa(client, item):
    it = item("MC1", "10.00")  # abre o caixa do gerente e o do operador
    operador = token(client, "caixa", "123")
    venda = {"forma_pagamento": "DINHEIRO", "valor_pago": "10.00", "itens": [it]}
    assert client.post("/api/vendas", json=venda, headers=operador).status_code == 201

    assert client.get("/api/caixa/status", headers=operador).json()["saldo_atual_gaveta"] == "110.00"
    assert client.get("/api/caixa/status").json()["saldo_atual_gaveta"] == "100.00"

    abertos = client.get("/api/caixa/abertos").json()
    assert sorted(t["total_dinheiro"] for t in abertos) == ["0.00", "10.00"]
    assert client.get("/api/caixa/abertos", headers=operador).status_code == 403
    assert client.post("/api/caixa/abrir", json={"saldo_inicial": "1.00"}, headers=operador).status_code == 400


def test_sem_caixa_proprio_nao_vende(client, item):
    it = item("MC2", "10.00")
    client.post("/api/caixa/fechar", json={"saldo_informado_gaveta": "100.00"})
    r = vender(client, [it])  # o do operador continua aberto, mas não é o do gerente
    assert r.status_code == 422 and "seu caixa" in r.json()["detail"]


def test_gerente_fecha_caixa_de_operador(client, item):
    item("MC3", "10.00")
    operador = token(client, "caixa", "123")
    tid = client.get("/api/caixa/status", headers=operador).json()["turno"]["id"]
    url = f"/api/caixa/{tid}/fechar"
    assert client.post(url, json={"saldo_informado_gaveta": "90.00"}, headers=operador).status_code == 403
    r = client.post(url, json={"saldo_informado_gaveta": "90.00"})
    assert r.status_code == 200 and r.json()["diferenca_gaveta"] == "-10.00"
    assert client.get("/api/caixa/status", headers=operador).json()["aberto"] is False
    assert client.get("/api/caixa/status").json()["aberto"] is True


def test_fiado_em_dinheiro_escolhe_o_caixa_quando_ha_varios(client, item):
    it = item("MC4", "10.00")
    c = client.post("/api/clientes", json={"nome": "Varios"}).json()
    vender(client, [it], "FIADO", cliente_id=c["id"])
    operador = token(client, "caixa", "123")
    tid = client.get("/api/caixa/status", headers=operador).json()["turno"]["id"]
    client.post("/api/caixa/fechar", json={"saldo_informado_gaveta": "100.00"})
    client.post("/api/auth/usuarios", json={"nome": "Bia", "username": "bia", "senha": "senha123"})
    client.post("/api/caixa/abrir", json={"saldo_inicial": "20.00"}, headers=token(client, "bia", "senha123"))
    url = f"/api/clientes/{c['id']}/pagamento"
    assert client.post(url, json={"valor": "5.00"}).status_code == 400  # dois abertos, qual?
    assert client.post(url, json={"valor": "5.00", "turno_id": tid}).status_code == 200
    assert client.get("/api/caixa/status", headers=operador).json()["saldo_atual_gaveta"] == "105.00"


def _venda_com_chave(item, chave, **extra):
    return {"forma_pagamento": "PIX", "valor_pago": "0", "chave_envio": chave, "itens": [item], **extra}


def test_reenviar_a_mesma_venda_nao_grava_de_novo(client, item):
    venda = _venda_com_chave(item("REP1", "10.00"), "chave-venda-1")
    primeira = client.post("/api/vendas", json=venda).json()
    produto = client.get("/api/produtos", params={"pesquisa": "REP1"}).json()[0]
    # Mesmo que o preço mude entre a queda da rede e o reenvio.
    client.patch(f"/api/produtos/{produto['id']}", json={"preco_atual": "12.00"})

    segunda = client.post("/api/vendas", json=venda)

    assert segunda.status_code == 201
    assert segunda.json()["codigo_venda"] == primeira["codigo_venda"]
    assert len(client.get("/api/vendas").json()) == 1


def test_mesma_chave_com_carrinho_diferente_avisa_e_nao_grava(client, item):
    um = item("REP2", "10.00")
    primeira = client.post("/api/vendas", json=_venda_com_chave(um, "chave-venda-2")).json()

    resposta = client.post("/api/vendas", json=_venda_com_chave({**um, "quantidade_ou_peso": "2"}, "chave-venda-2"))

    assert resposta.status_code == 422
    assert primeira["codigo_venda"] in resposta.json()["detail"]
    assert len(client.get("/api/vendas").json()) == 1


def test_vendas_iguais_com_chaves_diferentes_sao_duas_vendas(client, item):
    um = item("REP3", "10.00")
    client.post("/api/vendas", json=_venda_com_chave(um, "chave-venda-3a"))
    client.post("/api/vendas", json=_venda_com_chave(um, "chave-venda-3b"))
    assert len(client.get("/api/vendas").json()) == 2


def test_reenviar_sangria_nao_retira_duas_vezes(client, caixa_aberto):
    sangria = {"tipo": "SANGRIA", "valor": "20.00", "motivo": "cofre", "chave_envio": "chave-sangria-1"}
    a = client.post("/api/caixa/movimentacoes", json=sangria).json()
    b = client.post("/api/caixa/movimentacoes", json=sangria).json()

    assert a["id"] == b["id"]
    assert client.get("/api/caixa/status").json()["saldo_atual_gaveta"] == "80.00"


def test_reenviar_recebimento_de_fiado_nao_abate_duas_vezes(client, item):
    cliente = client.post("/api/clientes", json={"nome": "Maria"}).json()
    client.post("/api/vendas", json=_venda_com_chave(
        item("REP4", "10.00"), "chave-venda-4", forma_pagamento="FIADO", cliente_id=cliente["id"]))
    rota = f"/api/clientes/{cliente['id']}/pagamento"
    # Quitação total: o reenvio não pode falhar por "maior que a dívida".
    pagamento = {"valor": "10.00", "chave_envio": "chave-fiado-1"}

    a = client.post(rota, json=pagamento)
    b = client.post(rota, json=pagamento)

    assert (a.status_code, b.status_code) == (200, 200)
    assert a.json()["id"] == b.json()["id"]
    assert client.get(f"/api/clientes/{cliente['id']}").json()["saldo_devedor"] == "0.00"


def test_reenviar_entrada_de_estoque_nao_soma_duas_vezes(client, item):
    um = item("REP5", "10.00")
    entrada = {"produto_id": um["produto_id"], "tipo": "ENTRADA", "quantidade": "5",
               "motivo": "Ceasa", "chave_envio": "chave-estoque-1"}
    a = client.post("/api/estoque/movimentacao", json=entrada).json()
    b = client.post("/api/estoque/movimentacao", json=entrada).json()

    assert a["id"] == b["id"]
    assert b["estoque_posterior"] == a["estoque_posterior"]


def test_editar_promocao_permite_apagar_as_datas(client, item):
    um = item("PRM1", "10.00")
    promo = client.post("/api/promocoes", json={
        "nome": "Feira", "produto_id": um["produto_id"], "preco_promocional": "8.00",
        "data_fim": "2030-01-01T12:00:00Z"}).json()

    client.patch(f"/api/promocoes/{promo['id']}", json={"preco_promocional": "7.00"})
    assert client.get("/api/promocoes").json()[0]["data_fim"] is not None
    client.patch(f"/api/promocoes/{promo['id']}", json={"data_fim": None})

    assert client.get("/api/promocoes").json()[0]["data_fim"] is None


def test_baixa_de_estoque_rele_o_produto_depois_de_travar(client, item, db_session):
    """Outro caixa vende entre a leitura do produto e a trava: a baixa dele não pode sumir."""
    from sqlalchemy import text

    from app.models.produto import Produto
    from app.schemas.estoque import MovimentacaoEstoqueCreate
    from app.services import estoque_service

    pid = item("EST1", "10.00")["produto_id"]
    client.post("/api/estoque/movimentacao", json={"produto_id": pid, "tipo": "ENTRADA", "quantidade": "10"})
    lido_antes = db_session.get(Produto, pid)
    assert lido_antes.estoque_atual == 10
    # A baixa do outro caixa chega ao banco sem passar pelo objeto já carregado.
    db_session.connection().execute(text("update produtos set estoque_atual = 7 where id = :id"), {"id": pid})

    saida = MovimentacaoEstoqueCreate(produto_id=pid, tipo="PERDA", quantidade=2)
    movimentacao = estoque_service.registrar_movimentacao(db_session, saida)

    assert movimentacao.estoque_anterior == 7
    assert movimentacao.estoque_posterior == 5


def test_busca_venda_pelo_final_do_numero(client, item):
    um = item("BUS1", "10.00")
    a = client.post("/api/vendas", json=_venda_com_chave(um, "chave-busca-1")).json()
    client.post("/api/vendas", json=_venda_com_chave(um, "chave-busca-2"))
    achadas = client.get("/api/vendas", params={"codigo": a["codigo_venda"][-4:]}).json()
    assert [v["codigo_venda"] for v in achadas] == [a["codigo_venda"]]


def test_falha_depois_de_gravar_nao_vira_venda_recusada(client, item, monkeypatch):
    """O banco cai ao montar a resposta: não pode responder 422, que significa 'não vendeu'."""
    from app.schemas.venda import VendaResponse

    venda = _venda_com_chave(item("POS1", "10.00"), "chave-pos-1")

    def quebra(*_):
        VendaResponse.model_validate({})  # o mesmo erro de validação visto quando o banco caiu

    with monkeypatch.context() as remendo:
        remendo.setattr("app.routes.vendas.VendaResponse", type("R", (), {"model_validate": quebra}))
        try:
            status = client.post("/api/vendas", json=venda).status_code
        except Exception:
            status = 500  # o cliente de testes repassa o erro interno como exceção

    assert status == 500
    assert client.post("/api/vendas", json=venda).status_code == 201
    assert len(client.get("/api/vendas").json()) == 1
