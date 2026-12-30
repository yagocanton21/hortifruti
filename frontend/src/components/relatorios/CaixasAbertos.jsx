import { useEffect, useState } from 'react'
import { fecharCaixaDeOperador, listarCaixasAbertos } from '../../services/api.js'
import { moeda } from '../../utils/formatters.js'

export default function CaixasAbertos() {
  const [caixas, setCaixas] = useState([])
  const [mensagem, setMensagem] = useState('')
  const [erro, setErro] = useState('')

  useEffect(() => {
    listarCaixasAbertos().then(setCaixas).catch((e) => setErro(e.message))
  }, [])

  async function fechar(caixa) {
    const texto = window.prompt(
      `Fechar o caixa de ${caixa.operador_nome}.\nQuanto há em dinheiro na gaveta? (R$)`,
    )
    if (texto === null) return
    const limpo = texto.trim().replace(',', '.')
    if (!/^\d+(\.\d{1,2})?$/.test(limpo)) {
      setErro('Informe o valor contado, ex: 250,00.')
      return
    }
    setErro('')
    try {
      const fechado = await fecharCaixaDeOperador(caixa.id, limpo, 'Fechado pelo gerente')
      setMensagem(
        `Caixa de ${fechado.operador_nome} fechado. Diferença: ${moeda.format(Number(fechado.diferenca_gaveta))}`,
      )
      setCaixas(await listarCaixasAbertos())
    } catch (e) {
      setErro(e.message)
    }
  }

  if (!erro && !mensagem && caixas.length === 0) return null

  return (
    <section className="panel" style={{ marginBottom: 24 }}>
      <h2>Caixas abertos agora</h2>
      {erro && <div className="alert error" role="alert">{erro}</div>}
      {mensagem && <p role="status">✅ {mensagem}</p>}
      <div className="table-scroll">
        <table style={{ width: '100%' }}>
          <thead>
            <tr><th>Operador</th><th>Aberto em</th><th>Vendido</th><th>Na gaveta</th><th></th></tr>
          </thead>
          <tbody>
            {caixas.map((c) => (
              <tr key={c.id}>
                <td>{c.operador_nome}</td>
                <td>{new Date(c.aberto_em).toLocaleString('pt-BR')}</td>
                <td>{moeda.format(Number(c.total_vendas))}</td>
                <td>{moeda.format(Number(c.saldo_esperado_gaveta))}</td>
                <td style={{ textAlign: 'right' }}>
                  <button type="button" className="button ghost sm" onClick={() => fechar(c)}>
                    Fechar
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
