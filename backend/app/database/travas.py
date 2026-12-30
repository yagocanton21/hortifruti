"""Trava de linha usada antes de alterar estoque, saldo ou situação."""

# populate_existing: relê a linha depois de travar. Sem isso o SQLAlchemy mantém o valor lido
# antes e a alteração de outro caixa é sobrescrita.
# FOR NO KEY UPDATE (key_share): não colide com a chave estrangeira de quem grava itens da venda.
TRAVA_LINHA = {"with_for_update": {"key_share": True}, "populate_existing": True}
